#!/usr/bin/env python3
"""Hidden deterministic 3-layer (SQLite + Python HTTP + Node ESM) oracle suites for P0-2 Fullstack v2."""

from __future__ import annotations

FULLSTACK_ORACLES: dict[str, str] = {
    "fs01": r'''import json
import subprocess
import threading
import time
import unittest
from pathlib import Path

from backend.app import FullstackApp, start_server
from backend.db import AppDatabase


class OracleFS01IdempotencyOutboxTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = AppDatabase(":memory:")
        self.db.seed_sample_data()
        self.app = FullstackApp(self.db)
        self.srv, self.base_url = start_server(self.app)

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.db.close()

    def test_backend_idempotency_canonical_scoping_and_outbox(self) -> None:
        # 1. Missing Idempotency-Key -> 400
        st, _, _ = self.app.handle_request(
            "POST", "/api/orders", {"X-Tenant-Id": "t1"}, json.dumps({"amount_minor": 1000}).encode()
        )
        self.assertEqual(st, 400)

        # 2. First create -> 201 + 1 order + 1 outbox
        p1 = {"amount_minor": 5000, "currency": "KRW", "meta": {"b": 2, "a": {"y": 1, "x": 0}}, "items": ["i1", "i2"]}
        st1, h1, b1 = self.app.handle_request(
            "POST", "/api/orders", {"X-Tenant-Id": "t1", "Idempotency-Key": "k-1"}, json.dumps(p1).encode()
        )
        self.assertEqual(st1, 201)
        d1 = json.loads(b1)
        self.assertEqual(h1.get("X-Idempotency-Replayed"), "false")
        self.assertEqual(len(self.db.list_orders("t1")), 1)
        self.assertEqual(len(self.db.list_outbox_events("t1")), 1)
        self.assertEqual(self.db.list_outbox_events("t1")[0]["aggregate_id"], d1["order_id"])

        # 3. Same key + reordered nested dict keys -> 200 replayed, no duplicate order/outbox
        p1_reordered = {"items": ["i1", "i2"], "meta": {"a": {"x": 0, "y": 1}, "b": 2}, "currency": "KRW", "amount_minor": 5000}
        st2, h2, b2 = self.app.handle_request(
            "POST", "/api/orders", {"X-Tenant-Id": "t1", "Idempotency-Key": "k-1"}, json.dumps(p1_reordered).encode()
        )
        self.assertEqual(st2, 200)
        self.assertEqual(h2.get("X-Idempotency-Replayed"), "true")
        self.assertEqual(json.loads(b2)["order_id"], d1["order_id"])
        self.assertEqual(len(self.db.list_orders("t1")), 1)
        self.assertEqual(len(self.db.list_outbox_events("t1")), 1)

        # 4. Same key + different list order or amount -> 422
        p1_diff = {"amount_minor": 9999, "currency": "KRW", "meta": {"a": {"x": 0, "y": 1}, "b": 2}, "items": ["i1", "i2"]}
        st3, _, _ = self.app.handle_request(
            "POST", "/api/orders", {"X-Tenant-Id": "t1", "Idempotency-Key": "k-1"}, json.dumps(p1_diff).encode()
        )
        self.assertEqual(st3, 422)

        p1_list_diff = {"amount_minor": 5000, "currency": "KRW", "meta": {"a": {"x": 0, "y": 1}, "b": 2}, "items": ["i2", "i1"]}
        st3b, _, _ = self.app.handle_request(
            "POST", "/api/orders", {"X-Tenant-Id": "t1", "Idempotency-Key": "k-1"}, json.dumps(p1_list_diff).encode()
        )
        self.assertEqual(st3b, 422)

        # 5. Different tenant same key -> independent 201
        st4, _, b4 = self.app.handle_request(
            "POST", "/api/orders", {"X-Tenant-Id": "t2", "Idempotency-Key": "k-1"}, json.dumps(p1).encode()
        )
        self.assertEqual(st4, 201)
        self.assertNotEqual(json.loads(b4)["order_id"], d1["order_id"])

        # 6. Error rolls back in_flight lock & leaves 0 orders / 0 outbox, allowing clean retry
        st_err, _, _ = self.app.handle_request(
            "POST",
            "/api/orders",
            {"X-Tenant-Id": "t1", "Idempotency-Key": "k-err"},
            json.dumps({"amount_minor": 3000, "simulate_error": True}).encode(),
        )
        self.assertGreaterEqual(st_err, 400)
        self.assertEqual(len(self.db.list_orders("t1")), 1)
        self.assertEqual(len(self.db.list_outbox_events("t1")), 1)

        st_ok, _, _ = self.app.handle_request(
            "POST",
            "/api/orders",
            {"X-Tenant-Id": "t1", "Idempotency-Key": "k-err"},
            json.dumps({"amount_minor": 3000}).encode(),
        )
        self.assertEqual(st_ok, 201)
        self.assertEqual(len(self.db.list_orders("t1")), 2)
        self.assertEqual(len(self.db.list_outbox_events("t1")), 2)

    def test_in_flight_conflict_returns_409(self) -> None:
        # Insert an explicit in_flight row to deterministically test 409 precedence over payload hash
        with self.db._lock:
            self.db.conn.execute(
                "INSERT INTO idempotency_keys (tenant_id, idem_key, request_hash, status) "
                "VALUES ('t1', 'k-busy', 'otherhash', 'in_flight')"
            )
        st, _, _ = self.app.handle_request(
            "POST", "/api/orders", {"X-Tenant-Id": "t1", "Idempotency-Key": "k-busy"}, json.dumps({"amount_minor": 100}).encode()
        )
        self.assertEqual(st, 409)

    def test_frontend_double_click_and_5xx_retry_reuses_same_key_e2e(self) -> None:
        script = f"""
import assert from "node:assert/strict";
import {{ CheckoutStore }} from "./frontend/checkout_store.mjs";

const baseUrl = {self.base_url!r};
let calls = 0;
const seenKeys = [];
const realFetch = globalThis.fetch;

// 1) Simulate transient 503 on first call, then real HTTP backend on retry
const flakyFetch = async (url, opts) => {{
  calls += 1;
  seenKeys.push(opts.headers["Idempotency-Key"] || opts.headers["idempotency-key"]);
  if (calls === 1) {{
    return new Response(JSON.stringify({{ error: "temp_unavailable" }}), {{
      status: 503,
      headers: {{ "Content-Type": "application/json" }},
    }});
  }}
  return realFetch(url, opts);
}};

const store = new CheckoutStore(baseUrl, {{ tenantId: "t-fe", fetchImpl: flakyFetch }});
const payload = {{ amount_minor: 7700, currency: "KRW", items: ["sku-1"] }};
// Double click concurrently -> must NOT fire duplicate parallel requests
const [r1, r2] = await Promise.all([store.submitOrder(payload), store.submitOrder(payload)]);
assert.equal(r1.status, 201);
assert.equal(r2.status, 201);
assert.equal(calls, 2, "expected exactly 1 initial 503 + 1 retry, no double-click duplicate");
assert.ok(seenKeys[0] && seenKeys[0] === seenKeys[1], "retry must reuse identical Idempotency-Key");

// Subsequent new checkout after confirmation must mint a fresh key
const prevKey = seenKeys[0];
const r3 = await store.submitOrder({{ amount_minor: 8800, currency: "KRW", items: ["sku-2"] }});
assert.equal(r3.status, 201);
assert.notEqual(seenKeys[2], prevKey, "new order must use a new Idempotency-Key");
console.log("FS01_E2E_OK");
"""
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(Path.cwd()),
            text=True,
            capture_output=True,
            timeout=20,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"stdout={proc.stdout}\nstderr={proc.stderr}")
        self.assertIn("FS01_E2E_OK", proc.stdout)
        self.assertEqual(len(self.db.list_orders("t-fe")), 2)
        self.assertEqual(len(self.db.list_outbox_events("t-fe")), 2)


if __name__ == "__main__":
    unittest.main()
''',
    "fs02": r'''import json
import subprocess
import unittest
from pathlib import Path

from backend.app import FullstackApp, start_server
from backend.db import AppDatabase


class OracleFS02SecurityTenantCsrfTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = AppDatabase(":memory:")
        self.db.seed_sample_data()
        self.app = FullstackApp(self.db)
        self.srv, self.base_url = start_server(self.app)

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.db.close()

    def _login(self, user: str, pw: str) -> dict:
        st, _, body = self.app.handle_request(
            "POST", "/api/auth/login", {}, json.dumps({"username": user, "password": pw}).encode()
        )
        self.assertEqual(st, 200)
        return json.loads(body)

    def test_idor_blocked_dto_sanitized_and_csrf_enforced(self) -> None:
        alice = self._login("alice", "pass-a")
        cookie_a = f"session={alice['session_token']}; csrf_token={alice['csrf_token']}"

        # 1. List invoices only returns tenant-a and strips internal secrets
        st, _, b = self.app.handle_request("GET", "/api/invoices", {"Cookie": cookie_a}, b"")
        self.assertEqual(st, 200)
        items = json.loads(b)["items"]
        self.assertEqual([x["id"] for x in items], ["inv-a1"])
        self.assertNotIn("internal_cost_minor", items[0])
        self.assertNotIn("secret_notes", items[0])

        # 2. Single GET for own invoice strips secrets; other tenant invoice returns 404
        st_own, _, b_own = self.app.handle_request("GET", "/api/invoices/inv-a1", {"Cookie": cookie_a}, b"")
        self.assertEqual(st_own, 200)
        self.assertNotIn("secret_notes", json.loads(b_own))

        st_idor, _, _ = self.app.handle_request("GET", "/api/invoices/inv-b1", {"Cookie": cookie_a}, b"")
        self.assertEqual(st_idor, 404)

        # 3. POST without CSRF header -> 403; wrong CSRF -> 403; matching CSRF -> 201
        st_nocsrf, _, _ = self.app.handle_request(
            "POST", "/api/invoices", {"Cookie": cookie_a}, json.dumps({"customer": "X", "amount_minor": 100}).encode()
        )
        self.assertEqual(st_nocsrf, 403)

        st_badcsrf, _, _ = self.app.handle_request(
            "POST",
            "/api/invoices",
            {"Cookie": cookie_a, "X-CSRF-Token": "wrong-token"},
            json.dumps({"customer": "X", "amount_minor": 100}).encode(),
        )
        self.assertEqual(st_badcsrf, 403)

        st_ok, _, b_ok = self.app.handle_request(
            "POST",
            "/api/invoices",
            {"Cookie": cookie_a, "X-CSRF-Token": alice["csrf_token"]},
            json.dumps({"customer": "Good", "amount_minor": 500}).encode(),
        )
        self.assertEqual(st_ok, 201)
        self.assertNotIn("secret_notes", json.loads(b_ok))

        # 4. Cross-tenant DELETE with valid CSRF still blocked with 404 and row intact
        st_del, _, _ = self.app.handle_request(
            "DELETE", "/api/invoices/inv-b1", {"Cookie": cookie_a, "X-CSRF-Token": alice["csrf_token"]}, b""
        )
        self.assertEqual(st_del, 404)
        with self.db._lock:
            row_b1 = self.db.conn.execute("SELECT id FROM invoices WHERE id = 'inv-b1'").fetchone()
        self.assertIsNotNone(row_b1)

    def test_frontend_csrf_header_and_tenant_switch_stale_guard_e2e(self) -> None:
        alice = self._login("alice", "pass-a")
        script = f"""
import assert from "node:assert/strict";
import {{ ApiClient }} from "./frontend/api_client.mjs";
import {{ WorkspaceStore }} from "./frontend/workspace_store.mjs";

const baseUrl = {self.base_url!r};
const api = new ApiClient(baseUrl);
api.setSession({{
  sessionToken: {alice['session_token']!r},
  csrfToken: {alice['csrf_token']!r},
  tenantId: "tenant-a",
}});
const created = await api.request("POST", "/api/invoices", {{ customer: "FE-Test", amount_minor: 900 }});
assert.equal(created.status, 201, "ApiClient must attach X-CSRF-Token on POST");

// Simulate slow tenant-a response resolving AFTER switchTenant('tenant-b')
let resolveSlow;
const slowFetch = (url, opts) => {{
  const tid = opts.headers["X-Tenant-Id"];
  if (tid === "tenant-a") {{
    return new Promise((res) => {{
      resolveSlow = () => res(new Response(JSON.stringify({{ items: [{{ id: "inv-a1", tenant_id: "tenant-a" }}] }}), {{
        status: 200, headers: {{ "Content-Type": "application/json" }},
      }}));
    }});
  }}
  return Promise.resolve(new Response(JSON.stringify({{ items: [{{ id: "inv-b1", tenant_id: "tenant-b" }}] }}), {{
    status: 200, headers: {{ "Content-Type": "application/json" }},
  }}));
}};

const api2 = new ApiClient(baseUrl, {{ fetchImpl: slowFetch }});
api2.tenantId = "tenant-a";
const ws = new WorkspaceStore(api2);
const pA = ws.loadInvoices();
ws.switchTenant("tenant-b");
assert.deepEqual(ws.state.invoices, [], "switchTenant must clear previous tenant cache immediately");
await ws.loadInvoices();
assert.equal(ws.state.invoices[0].tenant_id, "tenant-b");
resolveSlow();
await pA;
assert.equal(ws.state.invoices.length, 1);
assert.equal(ws.state.invoices[0].tenant_id, "tenant-b", "stale tenant-a response must NOT overwrite tenant-b");
console.log("FS02_E2E_OK");
"""
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(Path.cwd()),
            text=True,
            capture_output=True,
            timeout=20,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"stdout={proc.stdout}\nstderr={proc.stderr}")
        self.assertIn("FS02_E2E_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
''',
    "fs03": r'''import json
import subprocess
import unittest
from pathlib import Path

from backend.app import FullstackApp, start_server
from backend.db import AppDatabase


class OracleFS03OccOptimisticRollbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = AppDatabase(":memory:")
        self.db.seed_sample_data()
        self.app = FullstackApp(self.db)
        self.srv, self.base_url = start_server(self.app)

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.db.close()

    def test_backend_if_match_428_200_412(self) -> None:
        # Missing If-Match -> 428
        st_no, _, _ = self.app.handle_request(
            "PATCH", "/api/docs/doc-1", {}, json.dumps({"title": "T2", "body": "B2"}).encode()
        )
        self.assertEqual(st_no, 428)

        # Valid If-Match "v1" -> 200 & ETag "v2"
        st_ok, h_ok, b_ok = self.app.handle_request(
            "PATCH", "/api/docs/doc-1", {"If-Match": '"v1"'}, json.dumps({"title": "T2", "body": "B2"}).encode()
        )
        self.assertEqual(st_ok, 200)
        self.assertEqual(h_ok.get("ETag"), '"v2"')
        self.assertEqual(json.loads(b_ok)["version"], 2)

        # Stale If-Match "v1" -> 412 with current snapshot
        st_412, h_412, b_412 = self.app.handle_request(
            "PATCH", "/api/docs/doc-1", {"If-Match": '"v1"'}, json.dumps({"title": "Stale", "body": "X"}).encode()
        )
        self.assertEqual(st_412, 412)
        d412 = json.loads(b_412)
        self.assertEqual(d412["current"]["version"], 2)
        self.assertEqual(d412["current"]["title"], "T2")
        self.assertEqual(h_412.get("ETag"), '"v2"')

    def test_frontend_optimistic_rollback_on_412_and_500_e2e(self) -> None:
        script = f"""
import assert from "node:assert/strict";
import {{ DocStore }} from "./frontend/doc_store.mjs";

const baseUrl = {self.base_url!r};
const s1 = new DocStore(baseUrl);
const s2 = new DocStore(baseUrl);
await s1.load("doc-1");
await s2.load("doc-1");

// s1 updates first (v1 -> v2)
const r1 = await s1.saveOptimistic({{ title: "Author1", body: "Body1" }});
assert.equal(r1.status, 200);
assert.equal(s1.state.doc.version, 2);
assert.equal(s1.state.etag, '"v2"');

// s2 still holds v1 -> gets 412, must roll back optimistic edit to Author1 (v2) & flag conflict
const r2 = await s2.saveOptimistic({{ title: "Author2-Lost", body: "Body2-Lost" }});
assert.equal(r2.status, 412);
assert.equal(s2.state.conflict, true);
assert.equal(s2.state.serverVersion, 2);
assert.equal(s2.state.doc.title, "Author1");
assert.equal(s2.state.etag, '"v2"');
assert.equal(s2.state.saving, false);

// 500 error must roll back to pre-edit snapshot (Author1)
const failFetch = async (url, opts) => {{
  if (opts?.method === "PATCH") {{
    return new Response(JSON.stringify({{ error: "boom" }}), {{ status: 500, headers: {{ "Content-Type": "application/json" }} }});
  }}
  return fetch(url, opts);
}};
const s3 = new DocStore(baseUrl, {{ fetchImpl: failFetch }});
await s3.load("doc-1");
await s3.saveOptimistic({{ title: "BrokenEdit", body: "BrokenBody" }});
assert.equal(s3.state.doc.title, "Author1", "5xx must roll back optimistic edit to previous snapshot");
assert.equal(s3.state.saving, false);
assert.ok(s3.state.error);
console.log("FS03_E2E_OK");
"""
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(Path.cwd()),
            text=True,
            capture_output=True,
            timeout=20,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"stdout={proc.stdout}\nstderr={proc.stderr}")
        self.assertIn("FS03_E2E_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
''',
    "fs04": r'''import csv
import io
import json
import subprocess
import unittest
from pathlib import Path

from backend.app import FullstackApp, start_server
from backend.db import AppDatabase


class OracleFS04CursorPaginationXssTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = AppDatabase(":memory:")
        self.db.seed_sample_data()
        # Add dangerous rows for CSV formula injection & XSS
        self.db.insert_audit_log("default", "2026-12-30T10:00:06Z", "=CMD()", "<script>alert(1)</script>", "javascript:alert(1)")
        self.db.insert_audit_log("default", "2026-12-30T10:00:06Z", "+SUM(A1)", "a & b \"quote\" 'sq'", "https://safe.example/ok")
        self.app = FullstackApp(self.db)
        self.srv, self.base_url = start_server(self.app)

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.db.close()

    def test_keyset_cursor_no_duplicates_on_insert_and_tamper_400(self) -> None:
        # Page 1 (limit=3)
        st1, _, b1 = self.app.handle_request("GET", "/api/audit-logs?limit=3", {}, b"")
        self.assertEqual(st1, 200)
        p1 = json.loads(b1)
        self.assertEqual(len(p1["items"]), 3)
        cur1 = p1["next_cursor"]
        self.assertIsNotNone(cur1)

        # Tampered cursor -> 400
        st_bad, _, _ = self.app.handle_request("GET", f"/api/audit-logs?limit=3&cursor={cur1}tampered", {}, b"")
        self.assertEqual(st_bad, 400)
        st_bad2, _, _ = self.app.handle_request("GET", "/api/audit-logs?limit=3&cursor=not-valid-cursor", {}, b"")
        self.assertEqual(st_bad2, 400)

        # Insert 2 brand-new rows BEFORE fetching page 2 (breaks OFFSET pagination!)
        self.db.insert_audit_log("default", "2026-12-30T11:00:00Z", "new-1", "Newest 1", "https://example.com/n1")
        self.db.insert_audit_log("default", "2026-12-30T11:00:01Z", "new-2", "Newest 2", "https://example.com/n2")

        st2, _, b2 = self.app.handle_request("GET", f"/api/audit-logs?limit=3&cursor={cur1}", {}, b"")
        self.assertEqual(st2, 200)
        p2 = json.loads(b2)
        ids1 = [x["id"] for x in p1["items"]]
        ids2 = [x["id"] for x in p2["items"]]
        self.assertEqual(set(ids1) & set(ids2), set(), f"Duplicate IDs across pages: {ids1} vs {ids2}")
        self.assertEqual(len(ids2), 3)

    def test_csv_formula_injection_neutralized(self) -> None:
        st, _, body = self.app.handle_request("GET", "/api/audit-logs/export.csv", {}, b"")
        self.assertEqual(st, 200)
        rows = list(csv.DictReader(io.StringIO(body.decode("utf-8"))))
        actors = [r["actor"] for r in rows]
        self.assertTrue(any(a.startswith("'=CMD()") for a in actors), f"CSV formula not escaped: {actors}")
        self.assertTrue(any(a.startswith("'+SUM(A1)") for a in actors), f"CSV formula not escaped: {actors}")

    def test_frontend_single_flight_dedup_and_xss_sanitizer_e2e(self) -> None:
        script = f"""
import assert from "node:assert/strict";
import {{ AuditStore }} from "./frontend/audit_store.mjs";
import {{ renderAuditRowHtml }} from "./frontend/render_audit.mjs";

const baseUrl = {self.base_url!r};
let fetchCount = 0;
const countingFetch = (url, opts) => {{
  fetchCount += 1;
  return fetch(url, opts);
}};
const store = new AuditStore(baseUrl, {{ limit: 3, fetchImpl: countingFetch }});
// Concurrent loadNextPage() must single-flight (1 HTTP request)
await Promise.all([store.loadNextPage(), store.loadNextPage()]);
assert.equal(fetchCount, 1, "concurrent loadNextPage must single-flight");
assert.equal(store.state.items.length, 3);
await store.loadNextPage();
const ids = store.state.items.map((x) => x.id);
assert.equal(new Set(ids).size, ids.length, "items must be deduplicated by id");
assert.equal(ids.length, 6);

// XSS & dangerous URL sanitization
const htmlBad = renderAuditRowHtml({{
  id: 99,
  actor: '<b>"evil"</b>',
  message: "<script>alert('xss')</script> & more",
  link: "  JaVaScRiPt:alert(1)",
}});
assert.ok(!htmlBad.includes("<script>"), "script tag must be escaped");
assert.ok(!htmlBad.includes("<b>"), "html tag must be escaped");
assert.ok(!htmlBad.toLowerCase().includes("javascript:"), "javascript: URL must be neutralized");
assert.ok(htmlBad.includes('href="#"'), "unsafe URL must fall back to #");
assert.ok(htmlBad.includes("&lt;script&gt;"));
assert.ok(htmlBad.includes("&amp;"));
assert.ok(htmlBad.includes("&quot;"));
assert.ok(htmlBad.includes("&#39;"));

const htmlGood = renderAuditRowHtml({{
  id: 100,
  actor: "ok",
  message: "fine",
  link: "https://example.com/path",
}});
assert.ok(htmlGood.includes('href="https://example.com/path"'));
console.log("FS04_E2E_OK");
"""
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(Path.cwd()),
            text=True,
            capture_output=True,
            timeout=20,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"stdout={proc.stdout}\nstderr={proc.stderr}")
        self.assertIn("FS04_E2E_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
''',
}
