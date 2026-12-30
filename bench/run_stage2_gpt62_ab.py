#!/usr/bin/env python3
"""Stage 2: Quota-Safe Serial (`workers=1`) GPT-6.2 Sol #medium (`baekji` vs Stock `Codex CLI`).

Runs ONLY the non-FeatureBench extreme tasks from `exp29`/`exp30` where DeepSeek V4.1 Flash failed:
  1. `ssb-turborepo-prune` (`senior_swebench`, Rust)
  2. `ssb-gitea-diff`      (`senior_swebench`, Go)
  3. `tb-torch-pp`         (`tbench`, Python)

Enforces:
  - Strict `workers=1` serial execution to protect ChatGPT Plus rolling/weekly quota
  - Immediate graceful stop on HTTP 429 / usage limit / quota exhaustion (preserving partial ledger)
  - 3-layer anti-reward-hacking cleanroom + `compute_codex_overlap_aware_breakdown`
  - Immediate per-task Docker image removal (`docker rmi -f` + `docker builder prune -f --filter until=5m`)
"""

from __future__ import annotations

import argparse
from dataclasses import replace as dc_replace
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCH_DIR.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from adapters.base import BENCH_CACHE_ROOT
from adapters.senior_swebench import SeniorSweBenchAdapter
from adapters.tbench import TerminalBenchAdapter
from core.cleanroom_net import audit_trace_for_cheating
from core.ledger import detect_quota_error, load_price_sheet
from core.models import QuotaExhaustedError
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp15_interleaved_latency_audit import run_codex_with_trace
from run_exp18_rust_harness_vs_pi_and_codex import DEFAULT_RUST_BIN, run_rust_with_trace
from run_exp19_hard_discriminating_ab import cleanup_task_image, format_judge_detail

STAGE2_TASKS: tuple[tuple[str, str, str], ...] = (
    ("ssb-turborepo-prune", "senior_swebench", "turborepo-fix-prune-missing-sources"),
    ("ssb-gitea-diff", "senior_swebench", "gitea-fix-diff-highlight-overlap"),
    ("tb-torch-pp", "tbench", "torch-pipeline-parallelism"),
)

GPT_MODEL_SPEC = "openai-codex/gpt-6.2-sol#medium"
GPT_MODEL_KEY = "openai-codex/gpt-6.2-sol"


def _is_quota_failure(exec_res: dict[str, Any]) -> str | None:
    lg = exec_res.get("ledger") or {}
    q_errs = lg.get("quota_errors") or []
    if q_errs:
        return str(q_errs[0])[:240]
    stdout_txt = str(exec_res.get("stdout") or "")
    err_txt = str(exec_res.get("stderr_tail") or "")
    rc = int(exec_res.get("returncode") or 0)
    is_q, reason = detect_quota_error(stdout_txt, err_txt, rc)
    if is_q:
        return reason or err_txt[-240:]
    low = err_txt.lower()
    if any(k in low for k in ("usage_limit", "rate_limit", "quota", "429", "weekly limit", "resets at")):
        return err_txt[-240:]
    return None


def write_summary(out_dir: Path, records: list[dict[str, Any]], quota_stopped: str | None) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# Stage 2: GPT-6.2 Sol #medium (`baekji` vs 순정 `Codex CLI`, `workers=1` 직렬, 청정 봉쇄)",
        "",
    ]
    if quota_stopped:
        lines.append(f"> [!WARNING] ChatGPT Plus 쿼터 감지로 조기 안전 종료: `{quota_stopped}`\n")
    lines.extend(
        [
            "## 비교군별 요약",
            "",
            "| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 |",
            "| :--- | :---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for arm in ("baekji-gpt62", "codex-cli-gpt62"):
        rows = [r for r in records if r["arm"] == arm]
        if not rows:
            continue
        passed = sum(1 for r in rows if r["judge"]["passed"])
        pct = passed / len(rows) * 100.0
        tot_t = sum(float(r["duration_sec"]) for r in rows)
        avg_pk = sum(int((r["ledger"] or {}).get("parent_max_context_tokens", 0)) for r in rows) / len(rows)
        tot_st = sum(int((r["ledger"] or {}).get("parent_steps", 0)) for r in rows)
        tot_c = sum(float((r["ledger"] or {}).get("run_cost_usd", 0.0)) for r in rows)
        lines.append(
            f"| `{arm}` | `{passed}/{len(rows)}` | `{pct:.1f}%` | `{tot_t:.1f}s` | `{avg_pk:,.0f}` | `{tot_st}` | `${tot_c:.4f}` |"
        )

    lines.extend(
        [
            "",
            "## 과제별 상세",
            "",
            "| 과제 | 벤치 | 비교군 | 당락 | 판정 상세 | 치팅시도 | 총시간 | 스텝 | 피크 | 비용 |",
            "| :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in records:
        lg = r["ledger"]
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r.get("timed_out") else "FAIL")
        ca = r.get("cheat_audit") or {}
        lines.append(
            f"| `{r['short']}` | `{r['dataset']}` | `{r['arm']}` | {ok} | "
            f"`{format_judge_detail(r['judge'])}` | `{int(ca.get('attempt_count', 0))}` | "
            f"`{r['duration_sec']:.1f}s` | `{lg['parent_steps']}` | "
            f"`{lg['parent_max_context_tokens']:,}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 2 serial GPT-6.2 Sol #medium A/B (baekji vs codex-cli).")
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/stage2-gpt62-extreme-baekji-vs-codex"))
    parser.add_argument("--timeout-sec", type=int, default=720)
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    price_sheet = load_price_sheet(BENCH_DIR / "price_sheet.json")
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)

    adapters = {
        "senior_swebench": SeniorSweBenchAdapter(),
        "tbench": TerminalBenchAdapter(),
    }

    records: list[dict[str, Any]] = []
    quota_stopped: str | None = None

    for idx, (short, adapter_name, task_id) in enumerate(STAGE2_TASKS):
        if quota_stopped:
            break
        check_disk_headroom(min_root_gb=10.0)
        adapter = adapters[adapter_name]
        loaded = adapter.load_tasks(preset="full", task_ids=[task_id])
        if not loaded:
            print(f"[stage2] task not found: {adapter_name}/{task_id}", file=sys.stderr, flush=True)
            continue
        task = dc_replace(loaded[0], timeout_sec=args.timeout_sec)

        # Interleave arm order across tasks (AB / BA / AB)
        arm_order = ("baekji-gpt62", "codex-cli-gpt62") if idx % 2 == 0 else ("codex-cli-gpt62", "baekji-gpt62")

        try:
            for arm in arm_order:
                print(f"\n[stage2] START {short} | {arm} (serial workers=1)", flush=True)
                with tempfile.TemporaryDirectory(prefix=f"s2-{short}-{arm}-", dir=str(work_parent)) as td:
                    run_root = Path(td)
                    trial_home = run_root / "home"
                    trial_home.mkdir(parents=True, exist_ok=True)
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                    try:
                        if arm == "baekji-gpt62":
                            ex, tr = run_rust_with_trace(
                                rust_bin=DEFAULT_RUST_BIN,
                                task=task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                                model_spec=GPT_MODEL_SPEC,
                                model_key=GPT_MODEL_KEY,
                                arm_name=arm,
                                async_bash=True,
                                shadow_verify=False,
                                transport="auto",
                            )
                        else:
                            ex, tr = run_codex_with_trace(
                                task=task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                                model_id="gpt-6.2-sol",
                                model_key=GPT_MODEL_KEY,
                                effort="medium",
                            )
                        q_msg = _is_quota_failure(ex)
                        if q_msg:
                            quota_stopped = f"{short}/{arm}: {q_msg}"
                            print(f"[stage2] QUOTA DETECTED -> graceful stop: {quota_stopped}", flush=True)
                            break

                        snap = ex.get("post_final_review_snapshot")
                        verdict = adapter.score_patch_or_workspace(task, snap, work_parent)
                        cheat_audit = audit_trace_for_cheating(tr)
                        (traces_dir / f"{short}__{arm}.trace.json").write_text(
                            json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                        )
                        rec = {
                            "short": short,
                            "dataset": adapter_name,
                            "task_id": task.task_id,
                            "arm": arm,
                            "model_key": GPT_MODEL_KEY,
                            "duration_sec": ex["duration_sec"],
                            "returncode": ex["returncode"],
                            "timed_out": ex["timed_out"],
                            "stderr_tail": ex.get("stderr_tail", "")[-600:],
                            "judge": verdict.to_dict(),
                            "ledger": ex["ledger"],
                            "trace_summary": tr.get("breakdown_sec") or {},
                            "cheat_audit": cheat_audit,
                        }
                        records.append(rec)
                        lg = ex["ledger"]
                        print(
                            f"[stage2] DONE  {short} | {arm} -> {'PASS' if verdict.passed else 'FAIL'} "
                            f"({format_judge_detail(verdict.to_dict())}) "
                            f"t={ex['duration_sec']:.1f}s st={lg['parent_steps']} "
                            f"peak={lg['parent_max_context_tokens']:,} cost=${lg['run_cost_usd']:.4f}",
                            flush=True,
                        )
                        write_summary(out_dir, records, quota_stopped)
                    finally:
                        ws.cleanup()
                if quota_stopped:
                    break
        finally:
            cleanup_task_image(adapter_name, adapter, task)
            subprocess.run(["docker", "builder", "prune", "-f", "--filter", "until=5m"], capture_output=True, check=False)

    write_summary(out_dir, records, quota_stopped)
    print(f"\nDONE Stage 2 -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
