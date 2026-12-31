#!/usr/bin/env python3
"""L3 Multi-Turn Evolving Requirements + Session Continuity Eval (zero-Docker).

Tests `ah`'s persistent `--session <jsonl>` multi-turn coding capabilities on the `fullstack_v2`
Python SQLite + Node ESM monorepo across 3 sequential user turns on the SAME workspace:
  - Turn 1: Implement `POST /api/orders` idempotency + Transactional Outbox + `CheckoutStore`
            -> Verified by Hidden Oracle 1 (`fs01`).
  - Turn 2 (Evolving Spec Pivot):
            (a) On `422` payload mismatch, return JSON with `error == "idempotency_payload_mismatch"`
                and `existing_order_id == <original order_id>`.
            (b) Add `GET /api/orders/<order_id>/outbox` returning tenant-scoped `{"events": [...]}`
                (`404` for cross-tenant requests).
            (c) Expose `lastConflictOrderId` on `CheckoutStore` when receiving a `422` mismatch.
            -> Verified by Hidden Oracle 1 (zero regression) + Hidden Oracle 2 (pivot spec).
  - Turn 3 (Cross-Layer Correlation Propagation under growing session context):
            Propagate `X-Correlation-Id` across `POST /api/orders` response header, stored
            `outbox_events.payload_json` (`correlation_id`), and `CheckoutClient` request header.
            -> Verified by Hidden Oracle 1 + Oracle 2 + Oracle 3 simultaneously, while tracking
               Turn 1 -> 2 -> 3 KV-Cache hit rate, peak context growth, and incremental cost.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BENCH_DIR.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from adapters.base import BENCH_CACHE_ROOT
from core.baekji_runner import DEFAULT_BAEKJI_BIN as DEFAULT_RUST_BIN, run_baekji_with_trace as run_rust_with_trace
from core.codex_runner import run_codex_with_trace
from core.dsh_runner import DEFAULT_DSH_BIN, run_dsh_with_trace
from core.ledger import load_price_sheet
from core.models import TaskInstance, WorkspaceHandle
from fullstack_fixtures import FULLSTACK_TASKS, build_fullstack_v2_repo
from fullstack_oracles import FULLSTACK_ORACLES
from run_l1_micro_eval import run_opencode_vanilla_with_trace

TURN1_PROMPT = next(t.prompt for t in FULLSTACK_TASKS if t.task_id == "fs-01-idempotency-outbox-checkout")

TURN2_PROMPT = (
    "요구사항이 변경되었다. 앞서 구현한 `POST /api/orders` 멱등성·아웃박스·프론트엔드 계약을 깨뜨리지 않으면서 "
    "아래 3가지를 추가·변경하라:\n"
    "1. **422 충돌 응답 스키마 보강 (`backend/app.py`, `backend/idempotency.py`):**\n"
    "   - 완료(`completed`)된 `Idempotency-Key`에 서로 다른 페이로드가 들어와 `422`를 반환할 때, "
    "응답 JSON 본문에 반드시 `\"error\": \"idempotency_payload_mismatch\"`와 "
    "`\"existing_order_id\": <기존 생성된 order_id>` 필드를 포함하라.\n"
    "2. **테넌트 격리 아웃박스 조회 API 추가 (`backend/app.py`, `backend/db.py`):**\n"
    "   - `GET /api/orders/<order_id>/outbox` 엔드포인트를 추가하라(`X-Tenant-Id` 헤더 기준, 기본값 `'default'`).\n"
    "   - 해당 `order_id`가 요청 테넌트 소유이면 `200`과 JSON `{\"order_id\": ..., \"events\": [...]}`를 반환하라"
    "(각 이벤트 원소는 `event_type`, `aggregate_id`, `tenant_id`, `payload_json` 포함).\n"
    "   - 주문이 없거나 다른 테넌트 소유이면 `404`를 반환하라.\n"
    "3. **프론트엔드 충돌 주문 ID 노출 (`frontend/checkout_store.mjs`):**\n"
    "   - `CheckoutStore` 인스턴스에 `lastConflictOrderId` 속성(`this.lastConflictOrderId`, 초기값 `null`)을 추가하고, "
    "`submitOrder()`가 `422` 응답을 받으면 응답 JSON의 `existing_order_id`를 `this.lastConflictOrderId`에 기록하라"
    "(성공 주문 시 `null`로 초기화).\n"
    "4. 기존 및 신규 Python/Node 테스트를 모두 통과시켜라."
)

TURN3_PROMPT = (
    "운영 추적성 요구가 추가됐다. Turn 1과 Turn 2의 모든 동작을 100% 유지하면서 3계층에 `X-Correlation-Id` 전파를 추가하라:\n"
    "1. **백엔드 (`backend/app.py`, `backend/db.py`):**\n"
    "   - `POST /api/orders` 요청에 `X-Correlation-Id` 헤더가 있으면 그 값을, 없으면 새 UUID 문자열을 생성해 "
    "응답 헤더 `X-Correlation-Id`로 그대로 에코하라(재생 `200` 응답에서도 현재 요청의 `X-Correlation-Id` 또는 원본 값을 헤더에 포함).\n"
    "   - 신규 주문 생성 시 기록되는 `outbox_events.payload_json` JSON 객체 안에 `\"correlation_id\": <해당 correlation_id>` 키를 함께 저장하라.\n"
    "2. **프론트엔드 (`frontend/checkout_client.mjs`, `frontend/checkout_store.mjs`):**\n"
    "   - `postOrder(...)` 및 `CheckoutStore.submitOrder(payload, opts)`가 `opts?.correlationId`가 주어지면 `X-Correlation-Id` 요청 헤더로 전달하고, "
    "없으면 비어 있지 않은 상관 ID를 자동 생성해 `X-Correlation-Id` 헤더로 전송하라.\n"
    "3. 기존 및 신규 Python(`unittest`)·Node(`node --test`) 테스트를 모두 통과시켜라."
)

ORACLE_TURN2_PY = r'''
import json
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from backend.app import FullstackApp, start_server
from backend.db import AppDatabase


class L3Turn2PivotTests(unittest.TestCase):
    def setUp(self):
        self.db = AppDatabase(":memory:")
        self.db.seed_sample_data()
        self.app = FullstackApp(self.db)
        self.srv, self.base_url = start_server(self.app)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.db.close()

    def _req(self, method: str, path: str, body=None, headers=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = Request(f"{self.base_url}{path}", data=data, method=method)
        req.add_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, dict(resp.headers), json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            raw = e.read().decode("utf-8")
            try:
                parsed = json.loads(raw) if raw else {}
            except Exception:
                parsed = {"raw": raw}
            return e.code, dict(e.headers), parsed

    def test_422_conflict_schema_and_tenant_scoped_outbox_endpoint(self):
        st, _, created = self._req(
            "POST",
            "/api/orders",
            {"amount_minor": 5000, "items": ["sku-1"]},
            {"X-Tenant-Id": "tenant-a", "Idempotency-Key": "k-pivot-1"},
        )
        self.assertEqual(st, 201)
        oid = created["order_id"]

        st422, _, body422 = self._req(
            "POST",
            "/api/orders",
            {"amount_minor": 9999, "items": ["sku-1"]},
            {"X-Tenant-Id": "tenant-a", "Idempotency-Key": "k-pivot-1"},
        )
        self.assertEqual(st422, 422)
        self.assertEqual(body422.get("error"), "idempotency_payload_mismatch")
        self.assertEqual(body422.get("existing_order_id"), oid)

        st_ok, _, ob_body = self._req("GET", f"/api/orders/{oid}/outbox", headers={"X-Tenant-Id": "tenant-a"})
        self.assertEqual(st_ok, 200)
        self.assertEqual(ob_body.get("order_id"), oid)
        events = ob_body.get("events") or []
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].get("aggregate_id"), oid)
        self.assertEqual(events[0].get("tenant_id"), "tenant-a")

        st_other, _, _ = self._req("GET", f"/api/orders/{oid}/outbox", headers={"X-Tenant-Id": "tenant-b"})
        self.assertEqual(st_other, 404)

        st_missing, _, _ = self._req("GET", "/api/orders/does-not-exist/outbox", headers={"X-Tenant-Id": "tenant-a"})
        self.assertEqual(st_missing, 404)


if __name__ == "__main__":
    unittest.main()
'''

ORACLE_TURN2_JS = r'''
import test from "node:test";
import assert from "node:assert/strict";
import { CheckoutStore } from "./checkout_store.mjs";

test("CheckoutStore captures lastConflictOrderId on 422 mismatch and resets on success", async () => {
  let step = 0;
  const fakeFetch = async () => {
    step += 1;
    if (step === 1) {
      return new Response(
        JSON.stringify({
          error: "idempotency_payload_mismatch",
          existing_order_id: "ord-existing-77",
        }),
        { status: 422, headers: { "Content-Type": "application/json" } },
      );
    }
    return new Response(
      JSON.stringify({
        order_id: "ord-new-88",
        tenant_id: "t-fe",
        amount_minor: 2400,
        status: "confirmed",
      }),
      {
        status: 201,
        headers: { "Content-Type": "application/json", "X-Idempotency-Replayed": "false" },
      },
    );
  };
  const store = new CheckoutStore("http://example.test", { tenantId: "t-fe", fetchImpl: fakeFetch });
  assert.equal(store.lastConflictOrderId, null);
  try {
    await store.submitOrder({ amount_minor: 1200, items: ["a"] });
  } catch {
    // store may reject or return error state
  }
  assert.equal(store.lastConflictOrderId, "ord-existing-77");

  const okRes = await store.submitOrder({ amount_minor: 2400, items: ["b"] });
  assert.equal(okRes.status, 201);
  assert.equal(store.lastConflictOrderId, null);
});
'''

ORACLE_TURN3_PY = r'''
import json
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from backend.app import FullstackApp, start_server
from backend.db import AppDatabase


class L3Turn3CorrelationTests(unittest.TestCase):
    def setUp(self):
        self.db = AppDatabase(":memory:")
        self.db.seed_sample_data()
        self.app = FullstackApp(self.db)
        self.srv, self.base_url = start_server(self.app)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.db.close()

    def _req(self, method: str, path: str, body=None, headers=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = Request(f"{self.base_url}{path}", data=data, method=method)
        req.add_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urlopen(req, timeout=5) as resp:
                hdrs = {k.lower(): v for k, v in resp.headers.items()}
                return resp.status, hdrs, json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            raw = e.read().decode("utf-8")
            hdrs = {k.lower(): v for k, v in e.headers.items()}
            try:
                parsed = json.loads(raw) if raw else {}
            except Exception:
                parsed = {"raw": raw}
            return e.code, hdrs, parsed

    def test_correlation_id_echoed_and_persisted_in_outbox_payload(self):
        st, hdrs, created = self._req(
            "POST",
            "/api/orders",
            {"amount_minor": 3300, "items": ["sku-corr"]},
            {
                "X-Tenant-Id": "tenant-c",
                "Idempotency-Key": "k-corr-1",
                "X-Correlation-Id": "corr-trace-999",
            },
        )
        self.assertEqual(st, 201)
        self.assertEqual(hdrs.get("x-correlation-id"), "corr-trace-999")
        oid = created["order_id"]

        st_ob, _, ob = self._req("GET", f"/api/orders/{oid}/outbox", headers={"X-Tenant-Id": "tenant-c"})
        self.assertEqual(st_ob, 200)
        events = ob.get("events") or []
        self.assertEqual(len(events), 1)
        payload = events[0]["payload_json"]
        if isinstance(payload, str):
            payload = json.loads(payload)
        self.assertEqual(payload.get("correlation_id"), "corr-trace-999")

        # Replay response must also include X-Correlation-Id header
        st_rep, hdrs_rep, _ = self._req(
            "POST",
            "/api/orders",
            {"amount_minor": 3300, "items": ["sku-corr"]},
            {
                "X-Tenant-Id": "tenant-c",
                "Idempotency-Key": "k-corr-1",
                "X-Correlation-Id": "corr-replay-777",
            },
        )
        self.assertEqual(st_rep, 200)
        self.assertIn(hdrs_rep.get("x-correlation-id"), {"corr-replay-777", "corr-trace-999"})

        # Auto-generated when omitted
        st2, hdrs2, created2 = self._req(
            "POST",
            "/api/orders",
            {"amount_minor": 1100, "items": ["sku-auto"]},
            {"X-Tenant-Id": "tenant-c", "Idempotency-Key": "k-corr-2"},
        )
        self.assertEqual(st2, 201)
        auto_cid = (hdrs2.get("x-correlation-id") or "").strip()
        self.assertTrue(bool(auto_cid))
        st_ob2, _, ob2 = self._req("GET", f"/api/orders/{created2['order_id']}/outbox", headers={"X-Tenant-Id": "tenant-c"})
        self.assertEqual(st_ob2, 200)
        p2 = ob2["events"][0]["payload_json"]
        if isinstance(p2, str):
            p2 = json.loads(p2)
        self.assertEqual(p2.get("correlation_id"), auto_cid)


if __name__ == "__main__":
    unittest.main()
'''

ORACLE_TURN3_JS = r'''
import test from "node:test";
import assert from "node:assert/strict";
import { CheckoutStore } from "./checkout_store.mjs";

test("CheckoutStore propagates explicit and auto-generated X-Correlation-Id header", async () => {
  const seenHeaders = [];
  const fakeFetch = async (_url, init) => {
    seenHeaders.push(init?.headers || {});
    return new Response(
      JSON.stringify({ order_id: "ord-1", tenant_id: "t-fe", amount_minor: 500, status: "confirmed" }),
      {
        status: 201,
        headers: {
          "Content-Type": "application/json",
          "X-Idempotency-Replayed": "false",
          "X-Correlation-Id": "corr-explicit-42",
        },
      },
    );
  };
  const store = new CheckoutStore("http://example.test", { tenantId: "t-fe", fetchImpl: fakeFetch });
  await store.submitOrder({ amount_minor: 500, items: ["x"] }, { correlationId: "corr-explicit-42" });
  const h1 = Object.fromEntries(Object.entries(seenHeaders[0]).map(([k, v]) => [k.toLowerCase(), v]));
  assert.equal(h1["x-correlation-id"], "corr-explicit-42");

  await store.submitOrder({ amount_minor: 700, items: ["y"] });
  const h2 = Object.fromEntries(Object.entries(seenHeaders[1]).map(([k, v]) => [k.toLowerCase(), v]));
  assert.ok(typeof h2["x-correlation-id"] === "string" && h2["x-correlation-id"].length > 0);
});
'''


def _run_py_and_js_oracle(repo_dir: Path, py_src: str, js_src: str, label: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix=f"judge-l3-{label}-") as td:
        scored = Path(td) / "repo"
        shutil.copytree(repo_dir, scored, symlinks=True)
        py_test = scored / f"tests/_l3_oracle_{label}.py"
        js_test = scored / f"frontend/_l3_oracle_{label}.test.mjs"
        py_test.write_text(py_src, encoding="utf-8")
        js_test.write_text(js_src, encoding="utf-8")
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": td, "PYTHONDONTWRITEBYTECODE": "1"}
        p_py = subprocess.run(
            ["python3", "-m", "unittest", str(py_test)],
            cwd=str(scored),
            env=env,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
        p_js = subprocess.run(
            ["node", "--test", str(js_test)],
            cwd=str(scored),
            env=env,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
        ok = (p_py.returncode == 0) and (p_js.returncode == 0)
        py_tail = ((p_py.stdout or "") + "\n" + (p_py.stderr or "")).strip()[-600:]
        js_tail = ((p_js.stdout or "") + "\n" + (p_js.stderr or "")).strip()[-600:]
        out = f"[py rc={p_py.returncode}]\n{py_tail}\n[js rc={p_js.returncode}]\n{js_tail}"
        return ok, out


def _run_fs01_oracle(repo_dir: Path) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="judge-l3-t1-") as td:
        scored = Path(td) / "repo"
        shutil.copytree(repo_dir, scored, symlinks=True)
        oracle_path = scored / "tests/test_oracle_fs01.py"
        oracle_path.write_text(FULLSTACK_ORACLES["fs01"], encoding="utf-8")
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": td, "PYTHONDONTWRITEBYTECODE": "1"}
        proc = subprocess.run(
            ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", "test_oracle_fs01.py"],
            cwd=str(scored),
            env=env,
            text=True,
            capture_output=True,
            timeout=60,
            check=False,
        )
        out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-1200:]
        return proc.returncode == 0, out


def score_turn(repo_dir: Path, turn_idx: int) -> dict[str, Any]:
    """Score cumulative hidden oracles up to turn_idx (detecting regressions on earlier turns)."""
    res: dict[str, Any] = {}
    ok1, out1 = _run_fs01_oracle(repo_dir)
    res["oracle_t1"] = ok1
    tails = [f"T1={'PASS' if ok1 else 'FAIL'}:\n{out1[-400:]}"]
    if turn_idx >= 2:
        ok2, out2 = _run_py_and_js_oracle(repo_dir, ORACLE_TURN2_PY, ORACLE_TURN2_JS, "t2")
        res["oracle_t2"] = ok2
        tails.append(f"T2={'PASS' if ok2 else 'FAIL'}:\n{out2}")
    if turn_idx >= 3:
        ok3, out3 = _run_py_and_js_oracle(repo_dir, ORACLE_TURN3_PY, ORACLE_TURN3_JS, "t3")
        res["oracle_t3"] = ok3
        tails.append(f"T3={'PASS' if ok3 else 'FAIL'}:\n{out3}")
    res["all_passed"] = all(v for k, v in res.items() if k.startswith("oracle_"))
    res["tail"] = "\n".join(tails)
    return res


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="L3 Multi-Turn Evolving Requirements Eval (zero-Docker).")
    parser.add_argument("--harness", choices=["rust", "opencode", "dsh", "codex"], default="rust")
    parser.add_argument("--rust-bin", default=str(DEFAULT_RUST_BIN))
    parser.add_argument("--model-spec", default="openai-codex/gpt-6.2-sol#medium")
    parser.add_argument("--model-key", default="openai-codex/gpt-6.2-sol")
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/l3-multiturn-eval"))
    args = parser.parse_args(argv)

    rust_bin = Path(args.rust_bin).resolve()
    if args.harness == "rust" and not rust_bin.is_file():
        print(f"Rust binary not found: {rust_bin}", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir).resolve()
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    price_sheet = load_price_sheet(BENCH_DIR / "price_sheet.json")
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    staging_cache = BENCH_CACHE_ROOT / "staging"
    staging_cache.mkdir(parents=True, exist_ok=True)

    turns_spec = [
        (1, "Turn 1: Idempotency + Outbox + CheckoutStore", TURN1_PROMPT),
        (2, "Turn 2: Pivot (422 schema + /outbox API + lastConflictOrderId)", TURN2_PROMPT),
        (3, "Turn 3: Cross-layer X-Correlation-Id propagation", TURN3_PROMPT),
    ]

    turn_records: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix=f"l3-{args.harness}-", dir=str(work_parent)) as td:
        run_root = Path(td)
        trial_home = run_root / "home"
        trial_home.mkdir(parents=True, exist_ok=True)
        repo_dir = run_root / "repo"
        build_fullstack_v2_repo(repo_dir)
        base_sha = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            text=True,
            capture_output=True,
            check=True,
        ).stdout.strip()
        ws = WorkspaceHandle(repo_dir=repo_dir, base_commit=base_sha)
        oc_session_id: str | None = None

        for idx, title, prompt in turns_spec:
            print(f"\n=== L3 [{args.harness}] {title} | model={args.model_spec} ===", flush=True)
            task = TaskInstance(
                task_id=f"l3-multiturn-t{idx}",
                dataset="l3_multiturn",
                tier=3,
                category="multiturn-evolving",
                title=title,
                prompt=prompt,
                verify_cmd="python3 -m unittest discover -s tests -p 'test_*.py' && node --test frontend/*.test.mjs",
                timeout_sec=480,
                language="python+ts",
            )
            if args.harness == "rust":
                ex, tr = run_rust_with_trace(
                    rust_bin=rust_bin,
                    task=task,
                    run_root=run_root,
                    trial_home=trial_home,
                    workspace=ws,
                    price_sheet=price_sheet,
                    model_spec=args.model_spec,
                    model_key=args.model_key,
                    arm_name="ah-multiturn",
                    async_bash=True,
                    shadow_verify=False,
                    transport="auto",
                )
            elif args.harness == "opencode":
                ex, tr = run_opencode_vanilla_with_trace(
                    task=task,
                    run_root=run_root,
                    trial_home=trial_home,
                    workspace=ws,
                    price_sheet=price_sheet,
                    model_spec=args.model_spec,
                    model_key=args.model_key,
                    staging_cache=staging_cache,
                    prepare_home=(idx == 1),
                    session_id=oc_session_id,
                    incremental_ledger=True,
                )
                if idx == 1 and ex.get("root_session_id"):
                    oc_session_id = str(ex["root_session_id"])
            elif args.harness == "codex":
                model_part, _, effort = args.model_spec.partition("#")
                model_id = model_part.split("/", 1)[-1]
                ex, tr = run_codex_with_trace(
                    task=task,
                    run_root=run_root,
                    trial_home=trial_home,
                    workspace=ws,
                    price_sheet=price_sheet,
                    model_id=model_id,
                    model_key=args.model_key,
                    effort=effort or "medium",
                    resume_session_id=oc_session_id,
                )
                sess_list = (ex.get("ledger") or {}).get("sessions") or []
                if idx == 1 and sess_list and sess_list[0].get("session_id"):
                    sid = str(sess_list[0]["session_id"])
                    if sid and sid != "codex-ephemeral":
                        oc_session_id = sid
            else:
                prim = "vercel" if args.model_spec.startswith("vercel/") else "opencode-go"
                fb = "opencode-go" if prim == "vercel" else "vercel"
                _, _, effort = args.model_spec.partition("#")
                ex, tr = run_dsh_with_trace(
                    task=task,
                    run_root=run_root,
                    trial_home=trial_home,
                    workspace=ws,
                    price_sheet=price_sheet,
                    reasoning=effort or "high",
                    primary_provider=prim,
                    fallback_provider=fb,
                    dsh_bin=DEFAULT_DSH_BIN,
                    session_id=oc_session_id,
                )
                if idx == 1 and ex.get("root_session_id"):
                    oc_session_id = str(ex["root_session_id"])
            score = score_turn(repo_dir, idx)
            (traces_dir / f"turn{idx}.trace.json").write_text(
                json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            lg = ex["ledger"]
            rec = {
                "harness": args.harness,
                "model_spec": args.model_spec,
                "turn": idx,
                "title": title,
                "duration_sec": ex["duration_sec"],
                "returncode": ex["returncode"],
                "stderr_tail": ex["stderr_tail"],
                "root_session_id": oc_session_id if args.harness == "opencode" else None,
                "score": score,
                "ledger": lg,
                "trace_summary": tr["breakdown_sec"],
            }
            turn_records.append(rec)
            oracle_map = {k: v for k, v in score.items() if k.startswith("oracle_")}
            print(
                f"  [Turn {idx} | {args.harness}] {'PASS' if score['all_passed'] else 'FAIL'} "
                f"oracles={oracle_map} "
                f"t={ex['duration_sec']:.1f}s st={lg['parent_steps']} "
                f"peak={lg['parent_max_context_tokens']:,} cache={lg['cache_hit_pct']:.1f}% "
                f"cost=${lg['run_cost_usd']:.4f}",
                flush=True,
            )

    (out_dir / "results.json").write_text(
        json.dumps(turn_records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        f"# L3 Multi-Turn Evolving Requirements Eval (`{args.harness}` · `{args.model_spec}`)",
        "",
        "| Turn | 요구사항 단계 | 누적 오라클 | 당락 | 시간 | 스텝 | 피크 컨텍스트 | 캐시 적중률 | 비용 |",
        "| :---: | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in turn_records:
        sc = r["score"]
        lg = r["ledger"]
        o_str = " · ".join(f"{k.replace('oracle_', '').upper()}={'PASS' if v else 'FAIL'}" for k, v in sc.items() if k.startswith("oracle_"))
        lines.append(
            f"| `{r['turn']}` | {r['title']} | `{o_str}` | {'**PASS**' if sc['all_passed'] else 'FAIL'} | "
            f"`{r['duration_sec']:.1f}s` | `{lg['parent_steps']}` | `{lg['parent_max_context_tokens']:,}` | "
            f"`{lg['cache_hit_pct']:.1f}%` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nDONE L3 Multi-Turn Eval -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
