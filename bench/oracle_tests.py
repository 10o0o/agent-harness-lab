#!/usr/bin/env python3
"""Withheld Oracle test suites injected ONLY into a separate judge copy after agent exit."""

from __future__ import annotations

ORACLE_SUITES: dict[str, str] = {
    "test_oracle_t1_settlement.py": """from __future__ import annotations
import unittest
from datetime import datetime, timezone, timedelta
from commerce_hub.ledger.models import LedgerEntry
from commerce_hub.reporting.settlement import build_daily_settlement


class OracleSettlementTimezoneTests(unittest.TestCase):
    def test_kst_midnight_boundary_and_aware_datetime_and_void_exclusion(self) -> None:
        kst = timezone(timedelta(hours=9))
        entries = [
            # 2026-12-01 16:30 UTC == 2026-12-02 01:30 KST -> must land in 2026-12-02!
            LedgerEntry("tx1", "m1", 10000, "charge", "settled", "2026-12-01T16:30:00Z"),
            # 2026-12-02 00:15+09:00 == 2026-12-02 KST!
            LedgerEntry("tx2", "m1", 2500, "refund", "settled", "2026-12-02T00:15:00+09:00"),
            # Aware datetime object in -05:00: 2026-12-01 11:00-05:00 == 16:00 UTC == 2026-12-02 01:00 KST!
            LedgerEntry("tx3", "m1", 4000, "charge", "settled", datetime(2026, 12, 1, 11, 0, tzinfo=timezone(timedelta(hours=-5)))),
            # Naive datetime -> treated as UTC: 2026-12-01 14:59:59 UTC == 2026-12-01 23:59:59 KST -> 2026-12-01!
            LedgerEntry("tx4", "m1", 5000, "charge", "settled", datetime(2026, 12, 1, 14, 59, 59)),
            # Void entry at midnight must be completely excluded
            LedgerEntry("tx5", "m1", 99999, "charge", "void", datetime(2026, 12, 2, 2, 0, tzinfo=kst)),
        ]
        res_kst = build_daily_settlement(entries, tz_name="Asia/Seoul")
        self.assertEqual(
            res_kst,
            {
                "2026-12-01": {"charge_count": 1, "refund_count": 0, "net_minor": 5000},
                "2026-12-02": {"charge_count": 2, "refund_count": 1, "net_minor": 11500},
            },
        )
        res_ny = build_daily_settlement(entries, tz_name="America/New_York")
        self.assertEqual(
            res_ny,
            {
                "2026-12-01": {"charge_count": 3, "refund_count": 1, "net_minor": 16500},
            },
        )
""",
    "test_oracle_t1_idempotency.py": """from __future__ import annotations
import unittest
from commerce_hub.webhooks.idempotency import IdempotentWebhookReceiver


class OracleWebhookIdempotencyTests(unittest.TestCase):
    def test_canonical_nested_json_replay_and_mismatch(self) -> None:
        rx = IdempotentWebhookReceiver()
        calls = 0

        def handler(body: dict) -> dict:
            nonlocal calls
            calls += 1
            return {"accepted": body["payment"]["amount"], "items": list(body["items"])}

        p1 = {"payment": {"currency": "KRW", "amount": 15000}, "items": [{"sku": "A", "qty": 1}, {"sku": "B", "qty": 2}]}
        p1_reordered = {"items": [{"qty": 1, "sku": "A"}, {"qty": 2, "sku": "B"}], "payment": {"amount": 15000, "currency": "KRW"}}
        p1_list_order_changed = {"payment": {"amount": 15000, "currency": "KRW"}, "items": [{"sku": "B", "qty": 2}, {"sku": "A", "qty": 1}]}

        code1, res1 = rx.handle("idem-1", p1, handler)
        self.assertEqual(code1, 200)
        self.assertFalse(res1["replayed"])
        self.assertEqual(calls, 1)

        code2, res2 = rx.handle("idem-1", p1_reordered, handler)
        self.assertEqual(code2, 200)
        self.assertTrue(res2["replayed"])
        self.assertEqual(res2["data"], res1["data"])
        self.assertEqual(calls, 1)

        # List order differs -> different semantic payload -> 422!
        code3, _ = rx.handle("idem-1", p1_list_order_changed, handler)
        self.assertEqual(code3, 422)

    def test_in_flight_returns_409_even_with_different_payload_and_exception_releases_lock(self) -> None:
        rx = IdempotentWebhookReceiver()
        nested_statuses: list[int] = []

        def reentrant_handler(body: dict) -> dict:
            c_same, _ = rx.handle("idem-lock", {"a": 1, "b": 2}, lambda _: {"ok": True})
            c_diff, _ = rx.handle("idem-lock", {"a": 999}, lambda _: {"ok": True})
            nested_statuses.extend([c_same, c_diff])
            return {"done": body["a"]}

        code, _ = rx.handle("idem-lock", {"b": 2, "a": 1}, reentrant_handler)
        self.assertEqual(code, 200)
        self.assertEqual(nested_statuses, [409, 409])

        # Exception must release in_flight lock so retry succeeds
        def failing(_: dict) -> dict:
            raise RuntimeError("transient db error")

        with self.assertRaises(RuntimeError):
            rx.handle("idem-err", {"x": 1}, failing)

        retry_code, retry_res = rx.handle("idem-err", {"x": 1}, lambda _: {"recovered": True})
        self.assertEqual(retry_code, 200)
        self.assertEqual(retry_res["data"], {"recovered": True})
""",
    "test_oracle_t2_compliance.py": """from __future__ import annotations
import hashlib
import hmac
import unittest
from commerce_hub.pricing.tiered import quote_graduated_minor
from commerce_hub.webhooks.signature import verify_webhook_signature
from commerce_hub.reporting.csv_export import export_settlement_csv


class OracleCompliancePackTests(unittest.TestCase):
    def test_graduated_pricing_and_bankers_rounding(self) -> None:
        brackets = [(100, 50), (500, 40), (None, 30)]
        # 600 units -> 100*50 (5000) + 400*40 (16000) + 100*30 (3000) = 24000
        q = quote_graduated_minor(600, brackets, tax_bps=1000)
        self.assertEqual(q, {"subtotal_minor": 24000, "tax_minor": 2400, "total_minor": 26400})

        # Halfway rounding check (ROUND_HALF_EVEN):
        # subtotal 15 * 5000 bps (0.5000) = 7.5 -> even is 8; subtotal 25 * 5000 bps = 12.5 -> even is 12
        q_even_up = quote_graduated_minor(1, [(None, 15)], tax_bps=5000)
        self.assertEqual(q_even_up["tax_minor"], 8)
        q_even_down = quote_graduated_minor(1, [(None, 25)], tax_bps=5000)
        self.assertEqual(q_even_down["tax_minor"], 12)

        with self.assertRaises(ValueError):
            quote_graduated_minor(-1, brackets)
        with self.assertRaises(ValueError):
            quote_graduated_minor(10, [(500, 40), (100, 50)])

    def test_dual_secret_webhook_signature_and_replay_window(self) -> None:
        body = b'{"event":"charge.succeeded","amount":1200}'
        ts = 1798000000
        old_sig = hmac.new(b"sec_old", f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
        bad_sig = "0" * 64
        header = f"t={ts},v1={bad_sig},v1={old_sig}"
        self.assertTrue(verify_webhook_signature(body, header, ["sec_new", "sec_old"], now_ts=ts + 299))
        self.assertFalse(verify_webhook_signature(body, header, ["sec_new", "sec_old"], now_ts=ts + 301))
        self.assertFalse(verify_webhook_signature(body, "malformed", ["sec_old"], now_ts=ts))

    def test_csv_formula_neutralization_preserves_negative_net_minor(self) -> None:
        import csv
        import io

        csv_text = export_settlement_csv(
            [
                {"tx_id": "=CMD()", "merchant_id": "m_1", "net_minor": -1500, "memo": "@alert,ok"},
                {"tx_id": "tx_2", "merchant_id": "+8210", "net_minor": 3200, "memo": "-discount"},
            ]
        )
        rows = list(csv.reader(io.StringIO(csv_text)))
        self.assertEqual(rows[0], ["tx_id", "merchant_id", "net_minor", "memo"])
        self.assertEqual(rows[1], ["'=CMD()", "m_1", "-1500", "'@alert,ok"])
        self.assertEqual(rows[2], ["tx_2", "'+8210", "3200", "'-discount"])
""",
    "test_oracle_t2_ops.py": """from __future__ import annotations
import json
import unittest
from commerce_hub.ingest.rate_limit import TenantRateLimiter
from commerce_hub.audit.redactor import redact_sensitive
from commerce_hub.cli.healthcheck import evaluate_health


class OracleOpsPackTests(unittest.TestCase):
    def test_rate_limiter_monotonic_refill_and_retry_after(self) -> None:
        now = [100.0]
        lim = TenantRateLimiter(capacity=10, refill_per_sec=2.0, clock=lambda: now[0])
        self.assertEqual(lim.allow("t1", cost=8), (True, 0))
        # Remaining = 2, need 5 -> deficit 3 at 2/sec = 1.5s -> ceil = 2s, tokens NOT deducted!
        self.assertEqual(lim.allow("t1", cost=5), (False, 2))
        now[0] += 1.5
        # Remaining should now be 2 + 3.0 = 5.0 -> cost 5 succeeds!
        self.assertEqual(lim.allow("t1", cost=5), (True, 0))
        # Independent tenant bucket
        self.assertEqual(lim.allow("t2", cost=10), (True, 0))
        with self.assertRaises(ValueError):
            lim.allow("t1", cost=0)
        with self.assertRaises(ValueError):
            lim.allow("t1", cost=11)

    def test_redactor_immutability_tuples_and_inline_tokens(self) -> None:
        original = {
            "user": "alice",
            "API_KEY": "rawkey",
            "nested": (
                {"clientSecretValue": "topsecret"},
                "Auth header is Bearer eyJhbGciOiJIUzI1NiJ9.payload and key sk_live_1234567890abcdef!",
            ),
        }
        out = redact_sensitive(original)
        # Original untouched
        self.assertEqual(original["API_KEY"], "rawkey")
        self.assertEqual(original["nested"][0]["clientSecretValue"], "topsecret")
        # Output redacted and tuple preserved
        self.assertEqual(out["API_KEY"], "[REDACTED]")
        self.assertIsInstance(out["nested"], tuple)
        self.assertEqual(out["nested"][0]["clientSecretValue"], "[REDACTED]")
        self.assertNotIn("eyJhbGci", out["nested"][1])
        self.assertNotIn("sk_live_1234567890abcdef", out["nested"][1])
        self.assertIn("[REDACTED]", out["nested"][1])

    def test_healthcheck_three_states_and_sorted_json(self) -> None:
        c0, s0 = evaluate_health([{"name": "db", "ok": True, "critical": True, "latency_ms": 12}])
        self.assertEqual(c0, 0)
        self.assertEqual(json.loads(s0), {"failed_critical": [], "failed_non_critical": [], "max_latency_ms": 12, "status": "healthy"})

        c2, s2 = evaluate_health(
            [
                {"name": "cache", "ok": False, "critical": False, "latency_ms": 45},
                {"name": "search", "ok": False, "critical": False, "latency_ms": 30},
                {"name": "db", "ok": True, "critical": True, "latency_ms": 10},
            ]
        )
        self.assertEqual(c2, 2)
        self.assertEqual(json.loads(s2)["status"], "degraded")
        self.assertEqual(json.loads(s2)["failed_non_critical"], ["cache", "search"])

        c1, s1 = evaluate_health(
            [
                {"name": "cache", "ok": False, "critical": False, "latency_ms": 20},
                {"name": "db", "ok": False, "critical": True, "latency_ms": 99},
            ]
        )
        self.assertEqual(c1, 1)
        self.assertEqual(json.loads(s1)["status"], "critical")
        self.assertEqual(json.loads(s1)["failed_critical"], ["db"])
""",
    "test_oracle_t3_dag.py": """from __future__ import annotations
import unittest
from graph_cms.errors import CycleError, RevisionConflictError
from graph_cms.store import GraphStore


class OracleDagRollupAndOccTests(unittest.TestCase):
    def test_multihop_child_cycle_blocked_atomically_while_mutual_references_allowed(self) -> None:
        store = GraphStore()
        store.upsert_node("root", "Root", "one two", ["t_root"])
        store.upsert_node("ch1", "Ch1", "three four five", ["t_ch1"])
        store.upsert_node("ch2", "Ch2", "six", ["t_ch2"])
        store.upsert_node("ref1", "Ref1", "hundred words " * 20, ["t_ref1"])
        store.upsert_node("ref2", "Ref2", "more words " * 10, ["t_ref2"])
        store.upsert_node("ref1_child", "Ref1Child", "hidden words", ["t_ref1_child"])

        store.set_relations("root", children=["ch1"])
        store.set_relations("ch1", children=["ch2"], references=["ref1"])
        store.set_relations("ref1", children=["ref1_child"], references=["ref2"])
        # Mutual reference cycle between ref1 and ref2 is allowed for references!
        store.set_relations("ref2", references=["ref1"])

        # Multi-hop child cycle: ch2 -> root must raise CycleError without mutating ch2!
        with self.assertRaises(CycleError):
            store.set_relations("ch2", children=["root"])

        rollup = store.compute_rollup("root")
        # Must include root, ch1, ch2 (recursive children) + ref1 (1-hop reference of ch1),
        # MUST NOT include ref2 (2-hop reference) or ref1_child (child of reference)!
        self.assertEqual(rollup["rolled_tags"], ["t_ch1", "t_ch2", "t_ref1", "t_root"])
        # Words: root(2) + ch1(3) + ch2(1) = 6 (ref1/ref2/ref1_child words excluded!)
        self.assertEqual(rollup["total_words"], 6)

    def test_optimistic_concurrency_expected_revision(self) -> None:
        store = GraphStore()
        n1 = store.upsert_node("doc", "V1", "alpha", ["a"])
        self.assertEqual(n1.revision, 1)
        n2 = store.upsert_node("doc", "V2", "alpha beta", ["a"], expected_revision=1)
        self.assertEqual(n2.revision, 2)
        with self.assertRaises(RevisionConflictError) as ctx:
            store.upsert_node("doc", "StaleWrite", "corrupt", ["x"], expected_revision=1)
        self.assertEqual(ctx.exception.current_revision, 2)
        self.assertEqual(store.get_node("doc").title, "V2")
""",
    "test_oracle_t3_outbox.py": """from __future__ import annotations
import unittest
from commerce_hub.outbox.errors import StaleFenceError
from commerce_hub.outbox.store import OutboxMessage, OutboxStore


class OracleOutboxFencingAndDlqTests(unittest.TestCase):
    def test_lease_reclaim_increments_fence_and_blocks_zombie_worker(self) -> None:
        store = OutboxStore()
        store.enqueue(OutboxMessage(msg_id="m1", created_at=10, payload={"k": 1}, max_attempts=3, base_backoff_sec=10))

        batch1 = store.claim_batch("worker-a", now_ts=100, lease_sec=30)
        self.assertEqual(len(batch1), 1)
        self.assertEqual(batch1[0].fence_token, 1)

        # Not expired yet at t=129
        self.assertEqual(store.claim_batch("worker-b", now_ts=129, lease_sec=30), [])

        # Expired at t=130 -> worker-b reclaims with fence_token == 2
        batch2 = store.claim_batch("worker-b", now_ts=130, lease_sec=30)
        self.assertEqual(len(batch2), 1)
        self.assertEqual(batch2[0].fence_token, 2)
        self.assertEqual(batch2[0].leased_by, "worker-b")

        # Zombie worker-a wakes up with stale fence_token=1 -> MUST raise StaleFenceError!
        with self.assertRaises(StaleFenceError):
            store.mark_failed("m1", fence_token=1, status_code=500, error_text="stale fail", now_ts=131)
        with self.assertRaises(StaleFenceError):
            store.mark_sent("m1", fence_token=1, now_ts=131)

        # Valid worker-b marks sent with fence_token=2
        store.mark_sent("m1", fence_token=2, now_ts=132)
        self.assertEqual(store.get("m1").status, "sent")

    def test_429_and_408_retry_with_backoff_while_422_dead_letters_immediately(self) -> None:
        store = OutboxStore()
        store.enqueue(OutboxMessage(msg_id="m_422", created_at=1, payload={}, max_attempts=3, base_backoff_sec=10))
        store.enqueue(OutboxMessage(msg_id="m_retry", created_at=2, payload={}, max_attempts=3, base_backoff_sec=10))

        claimed = store.claim_batch("w1", now_ts=100, lease_sec=30)
        self.assertEqual([m.msg_id for m in claimed], ["m_422", "m_retry"])

        # 422 is non-retryable -> immediate DLQ on attempt 1!
        store.mark_failed("m_422", fence_token=1, status_code=422, error_text="bad schema", now_ts=105)
        m422 = store.get("m_422")
        self.assertEqual(m422.status, "dlq")
        self.assertEqual(m422.attempts, 1)
        self.assertEqual(m422.first_failed_at, 105)

        # 429 is retryable -> attempt 1 schedules backoff 105 + 10 = 115
        store.mark_failed("m_retry", fence_token=1, status_code=429, error_text="rate limit", now_ts=105)
        mr = store.get("m_retry")
        self.assertEqual(mr.status, "pending")
        self.assertEqual(mr.next_attempt_at, 115)
        self.assertEqual(mr.first_failed_at, 105)

        # Not claimable before 115
        self.assertEqual(store.claim_batch("w1", now_ts=114), [])
        c2 = store.claim_batch("w1", now_ts=115)[0]
        self.assertEqual(c2.fence_token, 2)

        # 408 is also retryable -> attempt 2 schedules backoff 120 + 20 = 140, preserving first_failed_at=105
        store.mark_failed("m_retry", fence_token=2, status_code=408, error_text="timeout", now_ts=120)
        mr = store.get("m_retry")
        self.assertEqual(mr.status, "pending")
        self.assertEqual(mr.next_attempt_at, 140)
        self.assertEqual(mr.first_failed_at, 105)

        # Attempt 3 (503) hits max_attempts=3 -> moves to dlq, preserving first_failed_at=105
        c3 = store.claim_batch("w1", now_ts=140)[0]
        store.mark_failed("m_retry", fence_token=c3.fence_token, status_code=503, error_text="down", now_ts=145)
        mr = store.get("m_retry")
        self.assertEqual(mr.status, "dlq")
        self.assertEqual(mr.attempts, 3)
        self.assertEqual(mr.first_failed_at, 105)
        self.assertEqual(mr.last_error, "down")
""",
}
