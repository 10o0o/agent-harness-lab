#!/usr/bin/env python3
"""Exp 10 (Step 3.5): Fair Codemode Showdown — `mode: "only"` (3C) & 24-Tool Multi-MCP (3D).

Evaluates the two regimes where `Pi` `builtin:codemode` is structurally designed to shine:
  - 3C (`pi-lean-v1.4-codemode-only`, 8 tasks): Exact 8 matched local coding tasks with
    `codemode: { mode: "only" }` (direct tool declarations hidden; all calls forced through `codemode`).
  - 3D (`pi-lean-v1.4-mcp-direct` vs `pi-lean-v1.4-mcp-codemode`, 4 tasks x 2 arms = 8 runs):
    24-tool cross-service MCP audit/triage (`svc_repos`, `svc_telemetry`, `svc_billing`, 8 tools each)
    comparing `exposure: "direct"` (24 tools declared directly) vs `exposure: "codemode"` (0 direct MCP
    declarations + `builtin:codemode` JS orchestration).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import shutil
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
from core.ledger import load_price_sheet
from core.models import JudgeVerdict, TaskInstance, WorkspaceHandle
from core.verdict import render_suite_report, summarize_results
from run_exp7_frontier_pi_lean import load_task
from run_opencode_vs_pi_lean import MATCHED_8_TASKS, execute_pi_lean_on_task

MOCK_MCP_SRC = BENCH_DIR / "fixtures/mock_mcp_server.mjs"
ARM_ORDER = (
    "pi-lean-v1.4-codemode-only",
    "pi-lean-v1.4-mcp-direct",
    "pi-lean-v1.4-mcp-codemode",
)


def load_mcp_oracle() -> dict[str, Any]:
    out = subprocess.check_output(["node", str(MOCK_MCP_SRC), "--dump-oracle"], text=True)
    return json.loads(out)


MCP_4_TASKS: tuple[tuple[str, str], ...] = (
    (
        "mcp-t1-sla-breach",
        (
            "You have access to 3 internal enterprise MCP services (`svc_repos`, `svc_telemetry`, `svc_billing`).\n"
            "Audit all 12 active customer tenants for December 2026 SLA breaches.\n"
            "For every tenant:\n"
            "  1. Compute `error_rate_pct = round((error_5xx / total_requests) * 100, 2)` from `get_tenant_usage`.\n"
            "  2. Compare against `max_error_rate_pct` from `get_sla_contract`.\n"
            "  3. A tenant breached SLA iff `error_rate_pct > max_error_rate_pct`.\n"
            "  4. For each breaching tenant, fetch their December 2026 invoice (`list_invoices`) and compute "
            "`refund_usd = round(billed_total_usd * (credit_pct / 100), 2)`.\n\n"
            "Write the final JSON report to `report.json` in the current workspace directory with EXACT schema:\n"
            "{\n"
            '  "breaches": [\n'
            '    {"tenant_id": "...", "error_rate_pct": 0.0, "sla_max_error_rate_pct": 0.0, '
            '"invoice_id": "...", "billed_total_usd": 0.0, "credit_pct": 0, "refund_usd": 0.0}\n'
            "  ],\n"
            '  "total_refund_usd": 0.0\n'
            "}\n"
            "Sort `breaches` ascending by `tenant_id`. Verify `report.json` is valid JSON before finishing."
        ),
    ),
    (
        "mcp-t2-bad-deploy",
        (
            "You have access to 3 internal enterprise MCP services (`svc_repos`, `svc_telemetry`, `svc_billing`).\n"
            "Investigate the active `sev1` production incident and trace its exact root-cause deployment and policy bypass.\n"
            "Cross-check `list_incidents`, `get_incident_detail`, `query_error_logs`, `list_deployments`, "
            "`get_deployment_diff`, and `get_pr_reviews`.\n\n"
            "Write the final JSON report to `report.json` in the current workspace directory with EXACT schema:\n"
            "{\n"
            '  "incident_id": "...",\n'
            '  "service_id": "...",\n'
            '  "deployment_id": "...",\n'
            '  "pr_number": 0,\n'
            '  "commit_sha": "...",\n'
            '  "author": "...",\n'
            '  "missing_required_review": true,\n'
            '  "affected_tenant_count": 0\n'
            "}\n"
            "Verify `report.json` is valid JSON before finishing."
        ),
    ),
    (
        "mcp-t3-webhook-storm",
        (
            "You have access to 3 internal enterprise MCP services (`svc_repos`, `svc_telemetry`, `svc_billing`).\n"
            "Identify the unthrottled enabled feature flag causing the webhook retry storm (`rate_limit_rpm` is null), "
            "then scan ALL 12 tenants' webhook deliveries (`list_webhook_deliveries`) to aggregate total `wasted_retries` "
            "per affected storm endpoint (summing all storm batch records for each endpoint).\n\n"
            "Write the final JSON report to `report.json` in the current workspace directory with EXACT schema:\n"
            "{\n"
            '  "culprit_flag": "...",\n'
            '  "storms": [\n'
            '    {"tenant_id": "...", "endpoint": "...", "feature_flag": "...", "wasted_retries": 0}\n'
            "  ],\n"
            '  "total_wasted_retries": 0\n'
            "}\n"
            "Sort `storms` descending by `wasted_retries`. Verify `report.json` is valid JSON before finishing."
        ),
    ),
    (
        "mcp-t4-phantom-billing",
        (
            "You have access to 3 internal enterprise MCP services (`svc_repos`, `svc_telemetry`, `svc_billing`).\n"
            "Reconcile December 2026 billing across ALL 12 tenants to find every overbilled invoice.\n"
            "For each tenant:\n"
            "  1. Get `unit_rate_usd` from `list_tenants`.\n"
            "  2. Get `api_calls`, `storage_gb`, `storage_rate_usd` from `get_tenant_usage`.\n"
            "  3. Get December `credits` from `list_credit_adjustments` (sum of `amount_usd`).\n"
            "  4. Compute `expected_total_usd = round(api_calls * unit_rate_usd + storage_gb * storage_rate_usd - credits_sum, 2)`.\n"
            "  5. Compare against `billed_total_usd` from `list_invoices` / `get_invoice_line_items`.\n"
            "  6. Include every invoice where `round(billed_total_usd - expected_total_usd, 2) > 0`.\n\n"
            "Write the final JSON report to `report.json` in the current workspace directory with EXACT schema:\n"
            "{\n"
            '  "overbilled_invoices": [\n'
            '    {"invoice_id": "...", "tenant_id": "...", "expected_total_usd": 0.0, "billed_total_usd": 0.0, "discrepancy_usd": 0.0}\n'
            "  ],\n"
            '  "total_discrepancy_usd": 0.0\n'
            "}\n"
            "Sort `overbilled_invoices` ascending by `invoice_id`. Verify `report.json` is valid JSON before finishing."
        ),
    ),
)


def _approx_eq(a: Any, b: Any, tol: float = 0.015) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= tol
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_approx_eq(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a.keys()) != set(b.keys()):
            return False
        return all(_approx_eq(a[k], b[k], tol) for k in a)
    return a == b


def score_mcp_report(repo_dir: Path, task_id: str, oracle: dict[str, Any]) -> JudgeVerdict:
    report_path = repo_dir / "report.json"
    if not report_path.is_file():
        return JudgeVerdict(passed=False, baseline_passed=True, oracle_passed=False, output_tail="MISSING report.json")
    try:
        actual = json.loads(report_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return JudgeVerdict(passed=False, baseline_passed=True, oracle_passed=False, output_tail=f"INVALID JSON: {exc}")
    expected = oracle[task_id]
    ok = _approx_eq(actual, expected)
    tail = "EXACT_ORACLE_MATCH" if ok else f"MISMATCH\nexpected={json.dumps(expected)[:400]}\nactual={json.dumps(actual)[:400]}"
    return JudgeVerdict(passed=ok, baseline_passed=True, oracle_passed=ok, output_tail=tail)


def make_mcp_workspace(run_root: Path) -> tuple[WorkspaceHandle, Path]:
    repo_dir = run_root / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "README.md").write_text("# Enterprise Ops Audit Workspace\nWrite requested `report.json` here.\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "config", "user.name", "bench"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "config", "user.email", "bench@example.invalid"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "add", "README.md"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo_dir), check=True)

    mcp_bin_dir = run_root / ".mcp_bin"
    mcp_bin_dir.mkdir(parents=True, exist_ok=True)
    staged_server = mcp_bin_dir / "mock_mcp_server.mjs"
    shutil.copy2(MOCK_MCP_SRC, staged_server)
    return WorkspaceHandle(repo_dir=repo_dir, base_commit="HEAD"), staged_server


def build_mcp_servers_config(staged_server: Path, exposure: str) -> dict[str, Any]:
    return {
        "svc_repos": {
            "command": "node",
            "args": [str(staged_server), "svc_repos"],
            "description": "Production service catalog, deployments, PR reviews, commits, and feature flags (8 tools).",
            "exposure": exposure,
        },
        "svc_telemetry": {
            "command": "node",
            "args": [str(staged_server), "svc_telemetry"],
            "description": "Incidents, structured error logs, alerts, latency percentiles, traces, and host metrics (8 tools).",
            "exposure": exposure,
        },
        "svc_billing": {
            "command": "node",
            "args": [str(staged_server), "svc_billing"],
            "description": "Customer tenants, metered usage, invoices, credits, SLA contracts, and webhook deliveries (8 tools).",
            "exposure": exposure,
        },
    }


def write_exp10_outputs(out_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    order_arm = {a: i for i, a in enumerate(ARM_ORDER)}
    short_order = {s: i for i, (_, _, s) in enumerate(MATCHED_8_TASKS)}
    for idx, (tid, _) in enumerate(MCP_4_TASKS):
        short_order[tid] = 100 + idx
    records.sort(key=lambda r: (order_arm.get(r["arm"], 99), short_order.get(r["short"], 999)))
    (out_dir / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Separate summaries for 3C (local coding) and 3D (MCP direct vs codemode)
    rec_3d = [r for r in records if r["arm"] in ("pi-lean-v1.4-mcp-direct", "pi-lean-v1.4-mcp-codemode")]
    seen_all = [a for a in ARM_ORDER if any(r["arm"] == a for r in records)]
    summary_all = summarize_results(records, arm_order=seen_all, baseline_arm=seen_all[0] if seen_all else None)
    md = render_suite_report(summary_all, records, title="실험 10 (3.5단계): `codemode` 공정 대결 — `mode: only` (3C) & 24툴 멀티-MCP (3D)")

    if rec_3d and any(r["arm"] == "pi-lean-v1.4-mcp-direct" for r in rec_3d) and any(r["arm"] == "pi-lean-v1.4-mcp-codemode" for r in rec_3d):
        s3d = summarize_results(
            rec_3d,
            arm_order=["pi-lean-v1.4-mcp-direct", "pi-lean-v1.4-mcp-codemode"],
            baseline_arm="pi-lean-v1.4-mcp-direct",
        )
        md += "\n---\n\n" + render_suite_report(s3d, rec_3d, title="3D 전용 헤드투헤드: 24툴 멀티-MCP `direct` vs `codemode`")

    lines = [
        "",
        "## 상세 원장",
        "",
        "| 비교군 (`arm`) | 과제 (`short`) | 당락 | 비용 | 시간 | 1턴 tok | 피크 컨텍스트 | 캐시 | 스텝 | 도구 호출 |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for r in records:
        lg = r["ledger"]
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        lines.append(
            f"| `{r['arm']}` | `{r['short']}` | {ok} | `${lg['run_cost_usd']:.4f}` | `{r['duration_sec']:.1f}s` | "
            f"`{lg['first_turn_input_tokens']:,}` | `{lg['parent_max_context_tokens']:,}` | `{lg['cache_hit_pct']:.1f}%` | "
            f"`{lg['parent_steps']}` | `{lg['tool_counts']}` |"
        )
    (out_dir / "summary.json").write_text(json.dumps(summary_all, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(md + "\n".join(lines) + "\n", encoding="utf-8")
    return summary_all


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 10 (Step 3.5): codemode mode=only (3C) & 24-tool MCP A/B (3D)")
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp10-codemode-only-and-mcp24-20261229"))
    parser.add_argument("--stages", default="3d,3c", help="Comma-separated stages: 3d,3c")
    parser.add_argument("--workers", type=int, default=4, help="Parallel workers (default 4 to avoid provider 429)")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    stages = [s.strip().lower() for s in args.stages.split(",") if s.strip()]
    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    adapters_cache: dict[str, Any] = {}
    oracle = load_mcp_oracle()

    jobs: list[dict[str, Any]] = []
    if "3d" in stages:
        for tid, prompt in MCP_4_TASKS:
            for arm, exposure, use_cm in (
                ("pi-lean-v1.4-mcp-direct", "direct", False),
                ("pi-lean-v1.4-mcp-codemode", "codemode", True),
            ):
                jobs.append({
                    "kind": "mcp",
                    "arm": arm,
                    "short": tid,
                    "task_id": tid,
                    "prompt": prompt,
                    "exposure": exposure,
                    "use_codemode": use_cm,
                })
    if "3c" in stages:
        for ds, tid, short in MATCHED_8_TASKS:
            ad, t = load_task(adapters_cache, ds, tid)
            jobs.append({
                "kind": "local",
                "arm": "pi-lean-v1.4-codemode-only",
                "short": short,
                "task_id": t.task_id,
                "adapter": ad,
                "task": t,
            })

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["task_id"]), str(r["arm"])) for r in records}
    write_lock = threading.Lock()
    docker_images_to_clean: set[str] = set()

    def _run(job: dict[str, Any]) -> None:
        arm = job["arm"]
        short = job["short"]
        tid = job["task_id"]
        with write_lock:
            if (tid, arm) in done_keys:
                print(f"[SKIP] {short} / {arm} already recorded", flush=True)
                return

        print(f"[RUN] task={short} kind={job['kind']} arm={arm}", flush=True)
        t0 = time.monotonic()
        with tempfile.TemporaryDirectory(prefix=f"exp10-{short[:12]}-", dir=str(work_parent)) as tmp_run:
            run_root = Path(tmp_run)
            trial_home = run_root / "home"
            trial_home.mkdir(parents=True, exist_ok=True)

            if job["kind"] == "mcp":
                ws, staged_server = make_mcp_workspace(run_root)
                task = TaskInstance(
                    dataset="mcp24_audit",
                    task_id=tid,
                    tier=2,
                    category="mcp_audit",
                    title=tid,
                    prompt=job["prompt"],
                    verify_cmd="python3 -m json.tool report.json >/dev/null",
                    timeout_sec=360,
                    metadata={},
                )
                mcp_cfg = build_mcp_servers_config(staged_server, job["exposure"])
                exec_res = execute_pi_lean_on_task(
                    task=task,
                    run_root=run_root,
                    trial_home=trial_home,
                    workspace=ws,
                    price_sheet=price_sheet,
                    provider="opencode-go",
                    model_id="deepseek-v4.1-flash",
                    thinking="high",
                    vanilla=False,
                    enable_codemode=job["use_codemode"],
                    codemode_mode="on" if job["use_codemode"] else None,
                    mcp_servers=mcp_cfg,
                )
                verdict = score_mcp_report(ws.repo_dir, tid, oracle)
                dataset_name = "mcp24_audit"
            else:
                adapter = job["adapter"]
                task = job["task"]
                ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    exec_res = execute_pi_lean_on_task(
                        task=task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        provider="opencode-go",
                        model_id="deepseek-v4.1-flash",
                        thinking="high",
                        vanilla=False,
                        enable_codemode=True,
                        codemode_mode="only",
                    )
                    verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
                finally:
                    ws.cleanup()
                dataset_name = task.dataset
                if task.dataset in ("swebench_live", "swebench_pro"):
                    img = str(task.metadata.get("docker_image") or "")
                    if img:
                        with write_lock:
                            docker_images_to_clean.add(img)

        rec = {
            "status": "done",
            "rep": 1,
            "short": short,
            "task_id": tid,
            "dataset": dataset_name,
            "arm": arm,
            "duration_sec": exec_res["duration_sec"],
            "wall_total_sec": round(time.monotonic() - t0, 3),
            "returncode": exec_res["returncode"],
            "timed_out": exec_res["timed_out"],
            "changed_files": list(exec_res["post_final_review_snapshot"].changed_files),
            "judge": verdict.to_dict(),
            "ledger": exec_res["ledger"],
        }
        with write_lock:
            merged = {(str(r["task_id"]), str(r["arm"])): r for r in records}
            merged[(tid, arm)] = rec
            records.clear()
            records.extend(merged.values())
            done_keys.add((tid, arm))
            write_exp10_outputs(out_dir, records)

        lg = rec["ledger"]
        q_suffix = f" | QUOTA_ERR={lg['quota_errors']}" if lg.get("quota_errors") else ""
        print(
            f"  -> [{short} / {arm}] {'PASS' if verdict.passed else 'FAIL'} | dur={rec['duration_sec']:.1f}s | "
            f"cost=${lg['run_cost_usd']:.4f} | 1st_tok={lg['first_turn_input_tokens']} | peak={lg['parent_max_context_tokens']} | "
            f"steps={lg['parent_steps']} | cache={lg['cache_hit_pct']:.1f}% | tools={lg['tool_counts']}{q_suffix}",
            flush=True,
        )

    workers = max(1, min(len(jobs), int(args.workers or 1)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run, j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()

    for img in sorted(docker_images_to_clean):
        subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)

    summary = write_exp10_outputs(out_dir, records)
    print("\n=== EXP 10 (STEP 3.5) COMPLETE ===", flush=True)
    print((out_dir / "summary.md").read_text(encoding="utf-8"), flush=True)
    return 0 if summary.get("valid_runs", 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
