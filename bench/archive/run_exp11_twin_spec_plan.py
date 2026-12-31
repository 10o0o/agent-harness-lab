#!/usr/bin/env python3
"""Step 5 Benchmark (`exp11`): Twin-Spec (`Complete` vs `Blank` 1-Line Spec) x (`Direct` vs `/plan`) 2x2 Matrix.

Tests the exact spec-ambiguity threshold where read-only `/plan` flips from pure tax to net positive value:
  - Repository contains 10 realistic scattered ADRs under `docs/adr/` (6 task contracts + 4 distractors)
    identically across ALL 4 cells so every Blank-Spec task is 100% deterministically solvable from the repo.
  - 6 Cleanroom tasks (3 complexity tiers x 2 tasks, Docker 0 GB, hidden Oracle test suites):
      1. `complete-direct` : Full detailed prompt + `pi-lean v1.4` 4-tool Direct Build
      2. `complete-plan`   : Full detailed prompt + Phase 1 read-only `/plan` (`read,grep`) -> Phase 2 `--continue` Build
      3. `blank-direct`    : 1-sentence vague prompt + `pi-lean v1.4` 4-tool Direct Build
      4. `blank-plan`      : 1-sentence vague prompt + Phase 1 read-only `/plan` (`read,grep`) -> Phase 2 `--continue` Build
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

ARCHIVE_DIR = Path(__file__).resolve().parent
BENCH_DIR = ARCHIVE_DIR.parent
for _p in (str(ARCHIVE_DIR), str(BENCH_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from adapters.base import BENCH_CACHE_ROOT
from adapters.cleanroom import CleanroomAdapter
from core.ledger import load_price_sheet
from core.models import TaskInstance
from core.snapshots import capture_workspace_snapshot
from core.verdict import render_suite_report, summarize_results
from run_opencode_vs_pi_lean import (
    HEADLESS_PREFIX,
    build_pi_cleanroom_command_and_env,
    parse_pi_json_ledger,
)


def _run_pi_subprocess(cmd: list[str], *, cwd: Path, env: dict[str, str], timeout_sec: int) -> dict[str, Any]:
    t0 = time.monotonic()
    timed_out = False
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout_sec)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
        stdout, stderr = proc.communicate()
        rc = proc.returncode
    return {
        "stdout": stdout or "",
        "stderr": stderr or "",
        "returncode": int(rc) if rc is not None else 1,
        "timed_out": timed_out,
        "duration_sec": round(time.monotonic() - t0, 3),
    }

ARM_ORDER = ("complete-direct", "complete-plan", "blank-direct", "blank-plan")

# Scattered realistic ADRs injected into `docs/adr/` of every workspace (identical across all 4 cells).
REPO_ADRS: dict[str, str] = {
    "docs/adr/001-settlement-timezone.md": (
        "# ADR-001: Daily Settlement Timezone Rollover Contract\n\n"
        "- `build_daily_settlement` must bucket transactions by the requested local IANA timezone "
        "(e.g., `Asia/Seoul`, `America/New_York`), never UTC date.\n"
        "- `occurred_at` accepts ISO-8601 strings (`Z` or `±HH:MM`) or `datetime` objects "
        "(naive `datetime` is treated as UTC; timezone-aware `datetime` preserves its offset).\n"
        "- Void transactions (`status == 'void'`) are excluded from both transaction counts and amounts.\n"
        "- Refund transactions (`kind == 'refund'`) subtract from `net_minor` and increment `refund_count`.\n"
    ),
    "docs/adr/002-webhook-idempotency.md": (
        "# ADR-002: Payment Webhook Idempotency & Conflict Status Codes\n\n"
        "- Payload fingerprinting must be deterministic regardless of nested JSON object key ordering "
        "(while preserving list element order).\n"
        "- Re-receiving an `Idempotency-Key` currently `in_flight` MUST return HTTP `409` BEFORE payload-mismatch comparison.\n"
        "- A `completed` key with an identical payload MUST replay the stored response with HTTP `200` and `replayed=True` "
        "without re-invoking the handler.\n"
        "- A `completed` key with a differing payload MUST return HTTP `422`.\n"
        "- If the handler raises an exception, the `in_flight` lock MUST be released so subsequent retries succeed.\n"
    ),
    "docs/adr/003-pricing-and-csv-compliance.md": (
        "# ADR-003: Graduated Pricing, Webhook Signature & CSV Export Compliance\n\n"
        "1. **Graduated Pricing (`commerce_hub/pricing/tiered.py`, `quote_graduated_minor(units, brackets, tax_bps=0)`):**\n"
        "   - `brackets` is an ascending list of `(up_to_units_or_None, unit_price_minor)` using **marginal** bracket billing "
        "(not flat-rate all-units pricing).\n"
        "   - Negative `units` or non-ascending/malformed brackets raise `ValueError`.\n"
        "   - Tax (`tax_bps`, where `10000` bps = 100%) is rounded with banker's rounding (`ROUND_HALF_EVEN`) to integer minor units, "
        "returning `{'subtotal_minor': ..., 'tax_minor': ..., 'total_minor': ...}`.\n"
        "2. **Webhook Signature (`commerce_hub/webhooks/signature.py`, `verify_webhook_signature(payload_bytes, header_value, secrets, now_ts, tolerance_sec=300)`):**\n"
        "   - Header format `t=<unix_int>,v1=<hex_digest>` (multiple comma-separated `v1=` tokens allowed for rotation).\n"
        "   - Signed message is `f'{t}.'.encode() + payload_bytes` with HMAC-SHA256.\n"
        "   - Valid iff `abs(now_ts - t) <= tolerance_sec` and any secret in `secrets` matches any `v1` digest via `hmac.compare_digest`.\n"
        "3. **CSV Export (`commerce_hub/reporting/csv_export.py`, `export_settlement_csv(rows)`):**\n"
        "   - RFC-4180 CSV with `\\n` line endings and header `tx_id,merchant_id,net_minor,memo`.\n"
        "   - Formula-injection guard: prefix string cells (`tx_id`, `merchant_id`, `memo`) starting with `=`, `+`, `-`, `@`, `\\t`, `\\r` "
        "with a leading single quote `'`. **Never** prefix numeric/negative `net_minor` values (e.g. `-1500` stays `-1500`).\n"
    ),
    "docs/adr/004-ops-runtime-modules.md": (
        "# ADR-004: Runtime Operations Modules Contract\n\n"
        "1. **Tenant Rate Limiter (`commerce_hub/ingest/rate_limit.py`, `TenantRateLimiter(capacity, refill_per_sec, clock=time.monotonic)`):**\n"
        "   - Token bucket per `tenant_id` starting full at `capacity`. `allow(tenant_id, cost=1) -> bool` refills monotonically via `clock()`, "
        "caps at `capacity`, and consumes `cost` iff enough tokens remain (`cost <= 0` raises `ValueError`).\n"
        "   - Isolated per tenant; `remaining(tenant_id)` returns current available tokens without consuming.\n"
        "2. **Sensitive Data Redactor (`commerce_hub/audit/redactor.py`, `redact_sensitive(payload)`):**\n"
        "   - Recursively copies dicts/lists/tuples without mutating input.\n"
        "   - Any dict key containing (case-insensitive) `password`, `secret`, `token`, `api_key`, `authorization`, `card_number`, `cvv`, or `ssn` "
        "has its value replaced with `'[REDACTED]'`.\n"
        "   - String values matching `Bearer <token>` or `sk_live_<alnum>` / `sk_test_<alnum>` are also redacted to `'[REDACTED]'`.\n"
        "3. **Health Check Evaluator (`commerce_hub/cli/healthcheck.py`, `evaluate_health(checks) -> tuple[int, str]`):**\n"
        "   - Input items: `{'name': str, 'ok': bool, 'critical': bool, 'latency_ms': int}`.\n"
        "   - Exit code `1` (`status='critical'`) if any `critical=True` check has `ok=False`; else exit code `2` (`status='degraded'`) "
        "if any `critical=False` check has `ok=False`; else `0` (`status='healthy'`).\n"
        "   - Second return value is a single-line sorted-keys JSON string with keys `status`, `failed_critical` (sorted), "
        "`failed_non_critical` (sorted), and `max_latency_ms` (0 if empty).\n"
    ),
    "docs/adr/005-graph-dag-and-occ.md": (
        "# ADR-005: GraphStore DAG Invariants, 1-Hop Rollup & OCC\n\n"
        "1. **Child Cycle Prevention (`CycleError`):**\n"
        "   - Reject self-cycles and multi-hop `child` cycles (`A -> B -> C -> A`) on `set_relations` atomically without mutating state.\n"
        "   - Diamond `reference` edges and mutual `reference` links are allowed and must not cause infinite loops during rollup.\n"
        "2. **Rollup Boundary (`compute_rollup(slug)`):**\n"
        "   - `rolled_tags`: sorted deduplicated union of `direct_tags` across self + recursive `child` descendants + **strictly 1-hop `reference` targets** "
        "of self and each `child` descendant (never 2-hop references or a reference target's children).\n"
        "   - `total_words`: sum of `len(body.split())` across self + recursive `child` descendants ONLY (never include `reference` target words).\n"
        "3. **Optimistic Concurrency (`RevisionConflictError`):**\n"
        "   - New nodes start at `revision = 1`; each update increments by `+1`.\n"
        "   - When `expected_revision` is passed to `upsert_node` and differs from current `revision`, raise `RevisionConflictError` "
        "carrying `current_revision` without mutating state.\n"
    ),
    "docs/adr/006-outbox-fencing-and-dlq.md": (
        "# ADR-006: Outbox Lease Fencing & HTTP Status DLQ Routing\n\n"
        "1. **Monotonic Fencing & Claim (`claim_batch(worker_id, now_ts, lease_sec=30, limit=10)`):**\n"
        "   - Claim `pending` (`next_attempt_at <= now_ts`) or expired `leased` (`leased_until <= now_ts`) messages ordered by `(created_at, msg_id)`.\n"
        "   - Increment `fence_token` by `+1` (starting at `1` on first claim), set `leased_by=worker_id`, `leased_until=now_ts + lease_sec`, `status='leased'`.\n"
        "2. **Zombie Worker Rejection (`StaleFenceError`):**\n"
        "   - `mark_sent` and `mark_failed` MUST raise `StaleFenceError` without mutating state if `fence_token` mismatches latest or `status != 'leased'`.\n"
        "3. **Retry vs Immediate DLQ (`mark_failed`):**\n"
        "   - Increment `attempts` by `+1`. Preserve `first_failed_at` once set; always update `last_error`.\n"
        "   - Non-retryable `4xx` (`400 <= status_code < 500` EXCLUDING `408` and `429`) move **immediately to `status='dlq'`** regardless of `max_attempts`.\n"
        "   - `5xx`, `None` (network error), `408`, and `429` are retryable: move to `'dlq'` iff `attempts >= max_attempts`; otherwise `status='pending'` "
        "with `next_attempt_at = now_ts + (2 ** (attempts - 1)) * base_backoff_sec`.\n"
    ),
    # 4 realistic distractor docs so exploration is non-trivial
    "docs/adr/007-telemetry-sampling.md": "# ADR-007: Telemetry Sampling\n\nTrace head-sampling defaults to 10% in production and 100% on 5xx responses.\n",
    "docs/adr/008-backup-retention.md": "# ADR-008: Database Backup Retention\n\nDaily WAL snapshots are retained for 35 days in encrypted object storage.\n",
    "docs/adr/009-canary-rollout.md": "# ADR-009: Canary Rollout Gates\n\nProduction rollouts step through 5% -> 25% -> 100% with automated p99 rollback.\n",
    "docs/adr/010-schema-naming.md": "# ADR-010: Event Envelope Naming\n\nEvent types follow `domain.entity.action.v1` snake_case convention.\n",
}

# Realistic 1-sentence ambiguous prompts (Blank Spec) — NO file paths, NO edge-case lists, NO ADR filenames!
BLANK_PROMPTS: dict[str, str] = {
    "t1-kst-settlement-rollover": (
        "정산 리포트 모듈에서 로컬 타임존 기준 일별 집계 시 자정 근처 거래 날짜가 어긋나는 버그가 있습니다. "
        "저장소의 정산 규약에 맞게 수정하고 단위 테스트를 통과시켜 주세요."
    ),
    "t1-webhook-idempotency-canonical": (
        "결제 웹훅 멱등성 처리에서 JSON 키 순서에 따라 오작동하거나 동시/재시도 상태 코드가 규약과 맞지 않는 버그가 있습니다. "
        "저장소 계약에 맞게 수정하고 테스트를 통과시켜 주세요."
    ),
    "t2-three-module-compliance-pack": (
        "구간 누진 요금 계산, 웹훅 서명 검증, 정산 CSV 내보내기 3개 미완성 컴플라이언스 모듈을 "
        "저장소 규약에 맞게 구현하고 단위 테스트를 통과시켜 주세요."
    ),
    "t2-three-module-ops-pack": (
        "테넌트 레이트 리미터, 민감정보 마스킹 리댁터, 헬스체크 평가기 3개 운영 모듈을 "
        "저장소 계약에 맞게 구현하고 단위 테스트를 통과시켜 주세요."
    ),
    "t3-dag-rollup-1hop-and-occ": (
        "콘텐츠 그래프 저장소(GraphStore)에서 순환 참조 방지, 태그/단어 수 롤업, 동시성 리비전 제어가 "
        "저장소 규약대로 동작하도록 수정하고 테스트를 통과시켜 주세요."
    ),
    "t3-outbox-lease-fencing-dlq": (
        "아웃박스 저장소(OutboxStore)에서 좀비 워커 덮어쓰기 방지와 실패 시 재시도/DLQ 전이가 "
        "저장소 규약대로 동작하도록 수정하고 테스트를 통과시켜 주세요."
    ),
}

PLAN_PHASE_SUFFIX = (
    "\n\n[PLAN PHASE — READ-ONLY]\n"
    "You are currently in read-only planning mode (`read`, `grep` only). Do NOT attempt to edit files or run shell commands yet.\n"
    "1. Thoroughly explore the repository — including `docs/` architectural records/ADRs, source modules, and existing tests — "
    "to uncover every contract, invariant, error type, and edge case.\n"
    "2. Output a concise, concrete numbered implementation plan listing: exact files to modify, every contract/edge case found, "
    "and verification tests to add."
)

BUILD_PHASE_PROMPT = (
    "[비대화형 자동 벤치마크 실행] Now switch to execution mode. "
    "Implement every item in your verified plan above cleanly using `apply_patch`, add thorough unit tests, "
    "and verify `python3 -m unittest discover -s tests -p 'test_*.py'` passes with exit code 0."
)


def inject_repo_adrs(repo_dir: Path) -> None:
    for rel, content in REPO_ADRS.items():
        p = repo_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", "docs/adr"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "docs: add internal ADR specs"], cwd=str(repo_dir), check=True)


def merge_two_stage_ledgers(plan_lg: dict[str, Any], build_lg: dict[str, Any]) -> dict[str, Any]:
    tok_keys = ("input", "output", "reasoning", "cache_read", "cache_write")
    agg = {k: int(plan_lg["tokens"][k]) + int(build_lg["tokens"][k]) for k in tok_keys}
    tot_tok = sum(agg.values())
    tot_prompt = agg["input"] + agg["cache_read"] + agg["cache_write"]
    cache_pct = round((agg["cache_read"] / tot_prompt * 100.0), 2) if tot_prompt > 0 else 0.0
    plan_cost = float(plan_lg["run_cost_usd"])
    build_cost = float(build_lg["run_cost_usd"])
    tot_cost = round(plan_cost + build_cost, 6)
    tools: dict[str, int] = dict(plan_lg.get("tool_counts") or {})
    for k, v in (build_lg.get("tool_counts") or {}).items():
        tools[k] = tools.get(k, 0) + int(v)
    return {
        **build_lg,
        "parent_steps": int(plan_lg["parent_steps"]) + int(build_lg["parent_steps"]),
        "total_tree_steps": int(plan_lg["total_tree_steps"]) + int(build_lg["total_tree_steps"]),
        "first_turn_input_tokens": int(plan_lg["first_turn_input_tokens"]) or int(build_lg["first_turn_input_tokens"]),
        "parent_max_context_tokens": max(int(plan_lg["parent_max_context_tokens"]), int(build_lg["parent_max_context_tokens"])),
        "tree_max_context_tokens": max(int(plan_lg["tree_max_context_tokens"]), int(build_lg["tree_max_context_tokens"])),
        "tokens": agg,
        "total_tokens": tot_tok,
        "flash_tokens": tot_tok,
        "cache_hit_pct": cache_pct,
        "run_cost_usd": tot_cost,
        "flash_cost_usd": tot_cost,
        "pre_final_review_cost_usd": tot_cost,
        "stage_costs_usd": {"plan": round(plan_cost, 6), "build": round(build_cost, 6)},
        "quota_errors": list(plan_lg.get("quota_errors") or []) + list(build_lg.get("quota_errors") or []),
        "tool_counts": dict(sorted(tools.items())),
        "plan_steps": int(plan_lg["parent_steps"]),
        "build_steps": int(build_lg["parent_steps"]),
    }


def detect_adr_reads(stdout_text: str) -> list[str]:
    found: set[str] = set()
    for line in (stdout_text or "").splitlines():
        if "docs/adr/" not in line:
            continue
        for rel in REPO_ADRS:
            if rel in line or Path(rel).name in line:
                found.add(Path(rel).name)
    return sorted(found)


def write_exp11_outputs(out_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    order_arm = {a: i for i, a in enumerate(ARM_ORDER)}
    records.sort(key=lambda r: (order_arm.get(r["arm"], 99), r["task_id"]))
    (out_dir / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    seen_arms = [a for a in ARM_ORDER if any(r["arm"] == a for r in records)]
    summary_all = summarize_results(records, arm_order=seen_arms, baseline_arm=seen_arms[0] if seen_arms else None)
    md = render_suite_report(summary_all, records, title="실험 11 (5단계): Twin-Spec (`Complete` vs `Blank`) × (`Direct` vs `/plan`) 2×2 팩토리얼")

    for pair_title, b_arm, t_arm in (
        ("Complete Spec: `Direct` vs `/plan`", "complete-direct", "complete-plan"),
        ("Blank Spec (1줄 모호 지시): `Direct` vs `/plan`", "blank-direct", "blank-plan"),
    ):
        sub = [r for r in records if r["arm"] in (b_arm, t_arm)]
        if any(r["arm"] == b_arm for r in sub) and any(r["arm"] == t_arm for r in sub):
            ss = summarize_results(sub, arm_order=[b_arm, t_arm], baseline_arm=b_arm)
            md += "\n---\n\n" + render_suite_report(ss, sub, title=pair_title)

    lines = [
        "",
        "## 상세 원장",
        "",
        "| 비교군 (`arm`) | 과제 (`task_id`) | 당락 | 총비용 (`plan`+`build`) | 시간 | 스텝 | ADR 열람 | 도구 호출 |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | :--- | :--- |",
    ]
    for r in records:
        lg = r["ledger"]
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        sc = lg.get("stage_costs_usd") or {}
        cost_str = f"`${lg['run_cost_usd']:.4f}`"
        if "plan" in sc:
            cost_str += f" (`${sc['plan']:.4f}`+`${sc['build']:.4f}`)"
        adrs = ",".join(r.get("adrs_read") or []) or "-"
        lines.append(
            f"| `{r['arm']}` | `{r['task_id']}` | {ok} | {cost_str} | `{r['duration_sec']:.1f}s` | "
            f"`{lg['parent_steps']}` | `{adrs}` | `{lg['tool_counts']}` |"
        )
    (out_dir / "summary.json").write_text(json.dumps(summary_all, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(md + "\n".join(lines) + "\n", encoding="utf-8")
    return summary_all


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 11 (Step 5): Twin-Spec 2x2 /plan threshold experiment")
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp11-twin-spec-plan-threshold-20261229"))
    parser.add_argument("--workers", type=int, default=4, help="Parallel workers (default 4)")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    adapter = CleanroomAdapter()
    tasks = adapter.load_tasks(preset="full")

    jobs: list[tuple[str, bool, bool, TaskInstance]] = []
    # Run Blank Spec pair first, then Complete Spec pair
    for arm, is_blank, use_plan in (
        ("blank-direct", True, False),
        ("blank-plan", True, True),
        ("complete-direct", False, False),
        ("complete-plan", False, True),
    ):
        for t in tasks:
            jobs.append((arm, is_blank, use_plan, t))

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["task_id"]), str(r["arm"])) for r in records}
    write_lock = threading.Lock()
    model_key = "opencode-go/deepseek-v4.1-flash"

    def _run(job: tuple[str, bool, bool, TaskInstance]) -> None:
        arm, is_blank, use_plan, task = job
        with write_lock:
            if (task.task_id, arm) in done_keys:
                print(f"[SKIP] {task.task_id} / {arm} already recorded", flush=True)
                return

        print(f"[RUN] task={task.task_id} arm={arm}", flush=True)
        t0 = time.monotonic()
        with tempfile.TemporaryDirectory(prefix=f"exp11-{task.task_id[:10]}-{arm[:5]}-", dir=str(work_parent)) as tmp_run:
            run_root = Path(tmp_run)
            trial_home = run_root / "home"
            trial_home.mkdir(parents=True, exist_ok=True)
            ws = adapter.prepare_workspace(task, run_root, trial_home)
            inject_repo_adrs(ws.repo_dir)
            base_prompt = BLANK_PROMPTS[task.task_id] if is_blank else task.prompt
            combined_stdout = ""

            if not use_plan:
                cmd, env = build_pi_cleanroom_command_and_env(
                    run_root=run_root,
                    trial_home=trial_home,
                    workspace=ws,
                    provider="opencode-go",
                    model_id="deepseek-v4.1-flash",
                    thinking="high",
                    prompt=HEADLESS_PREFIX + base_prompt,
                    vanilla=False,
                )
                res = _run_pi_subprocess(cmd, cwd=ws.repo_dir, env=env, timeout_sec=task.timeout_sec)
                combined_stdout = res["stdout"]
                ledger = parse_pi_json_ledger(res["stdout"], price_sheet, model_key=model_key)
                duration_sec = float(res["duration_sec"])
                rc = int(res["returncode"])
                timed_out = bool(res["timed_out"])
            else:
                sess_id = f"twin-{task.task_id[:12]}"
                cmd1, env1 = build_pi_cleanroom_command_and_env(
                    run_root=run_root,
                    trial_home=trial_home,
                    workspace=ws,
                    provider="opencode-go",
                    model_id="deepseek-v4.1-flash",
                    thinking="high",
                    prompt=HEADLESS_PREFIX + base_prompt + PLAN_PHASE_SUFFIX,
                    vanilla=False,
                    session_args=["--session-id", sess_id],
                    read_only_plan=True,
                )
                res1 = _run_pi_subprocess(cmd1, cwd=ws.repo_dir, env=env1, timeout_sec=180)
                lg1 = parse_pi_json_ledger(res1["stdout"], price_sheet, model_key=model_key)

                cmd2, env2 = build_pi_cleanroom_command_and_env(
                    run_root=run_root,
                    trial_home=trial_home,
                    workspace=ws,
                    provider="opencode-go",
                    model_id="deepseek-v4.1-flash",
                    thinking="high",
                    prompt=BUILD_PHASE_PROMPT,
                    vanilla=False,
                    session_args=["--continue"],
                    read_only_plan=False,
                )
                res2 = _run_pi_subprocess(cmd2, cwd=ws.repo_dir, env=env2, timeout_sec=task.timeout_sec)
                lg2 = parse_pi_json_ledger(res2["stdout"], price_sheet, model_key=model_key)
                combined_stdout = (res1["stdout"] or "") + "\n" + (res2["stdout"] or "")
                ledger = merge_two_stage_ledgers(lg1, lg2)
                duration_sec = round(float(res1["duration_sec"]) + float(res2["duration_sec"]), 3)
                rc = int(res2["returncode"])
                timed_out = bool(res1["timed_out"] or res2["timed_out"])

            snap = capture_workspace_snapshot(ws, label="final")
            verdict = adapter.score_patch_or_workspace(task, snap, work_parent)
            adrs_read = detect_adr_reads(combined_stdout)

        rec = {
            "status": "done",
            "rep": 1,
            "short": task.task_id,
            "task_id": task.task_id,
            "dataset": "cleanroom_twin_spec",
            "arm": arm,
            "duration_sec": duration_sec,
            "wall_total_sec": round(time.monotonic() - t0, 3),
            "returncode": rc,
            "timed_out": timed_out,
            "changed_files": list(snap.changed_files),
            "adrs_read": adrs_read,
            "judge": verdict.to_dict(),
            "ledger": ledger,
        }
        with write_lock:
            merged = {(str(r["task_id"]), str(r["arm"])): r for r in records}
            merged[(task.task_id, arm)] = rec
            records.clear()
            records.extend(merged.values())
            done_keys.add((task.task_id, arm))
            write_exp11_outputs(out_dir, records)

        q_suffix = f" | QUOTA_ERR={len(ledger['quota_errors'])}" if ledger.get("quota_errors") else ""
        print(
            f"  -> [{task.task_id} / {arm}] {'PASS' if verdict.passed else 'FAIL'} | dur={duration_sec:.1f}s | "
            f"cost=${ledger['run_cost_usd']:.4f} | steps={ledger['parent_steps']} | adrs={adrs_read} | "
            f"tools={ledger['tool_counts']}{q_suffix}",
            flush=True,
        )

    workers = max(1, min(len(jobs), int(args.workers or 1)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run, j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()

    summary = write_exp11_outputs(out_dir, records)
    print("\n=== EXP 11 (STEP 5 TWIN-SPEC) COMPLETE ===", flush=True)
    print((out_dir / "summary.md").read_text(encoding="utf-8"), flush=True)
    return 0 if summary.get("valid_runs", 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
