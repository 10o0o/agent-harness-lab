#!/usr/bin/env python3
"""Exp 29: Non-Saturated Extreme 6-Task 3-Way Harness Showdown (`baekji` vs `opencode-vanilla` vs `dsh`).

All 3 harnesses run on identical `DeepSeek v4.1 Flash` (`#high`) with automatic
`OpenCode Go -> Vercel AI Gateway` quota fallback across 4 genuinely hard, non-saturated benchmarks:
  1. `fb-xarray-tree`     (`FeatureBench` Lv2, Python — DataTree/TreeNode multi-file new feature)
  2. `fb-pandas-iceberg`  (`FeatureBench` Lv2, Python — pandas Iceberg I/O multi-file new feature)
  3. `ssb-turborepo-circ` (`Senior SWE-bench`, Rust — circular package feature ticket)
  4. `ssb-gitea-diff`     (`Senior SWE-bench`, Go — diff highlight overlap investigate ticket)
  5. `sbp-flipt-go`       (`SWE-bench Pro`, Go — enterprise multi-file feature/fix)
  6. `tb-llm-sched`       (`Terminal-Bench 2.0` Tier-3 Extreme — LLM inference batching scheduler)

Strict disk hygiene: deletes ONLY each benchmark task's Docker image immediately after its arms finish
(never running global `docker system prune -a` or touching host user containers).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace as dc_replace
import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

ARCHIVE_DIR = Path(__file__).resolve().parent
BENCH_DIR = ARCHIVE_DIR.parent
REPO_ROOT = BENCH_DIR.parent
for _p in (str(ARCHIVE_DIR), str(BENCH_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from adapters.base import BENCH_CACHE_ROOT
from adapters.featurebench import FeatureBenchAdapter
from adapters.senior_swebench import SeniorSweBenchAdapter
from adapters.swebench_pro import SWEBenchProAdapter
from adapters.tbench import TerminalBenchAdapter
from core.cleanroom_net import audit_trace_for_cheating
from core.dsh_runner import DEFAULT_DSH_BIN, run_dsh_with_trace
from core.ledger import detect_quota_error, load_price_sheet
from core.models import ArmConfig, ArmOverrides, QuotaExhaustedError, TaskInstance, load_model_profiles
from core.overrides import prepare_isolated_home
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp18_rust_harness_vs_pi_and_codex import DEFAULT_RUST_BIN, run_rust_with_trace
from run_exp19_hard_discriminating_ab import cleanup_task_image, format_judge_detail
from run_l1_micro_eval import DOTFILES_REPO, run_opencode_vanilla_with_trace

EXTREME6_SPECS: tuple[tuple[str, str, str], ...] = (
    ("fb-xarray-tree", "featurebench", "pydata__xarray.97f3a746.test_treenode.aa8ba777.lv2"),
    ("fb-pandas-iceberg", "featurebench", "pandas-dev__pandas.82fa2715.test_iceberg.85771c70.lv2"),
    ("ssb-turborepo-prune", "senior_swebench", "turborepo-fix-prune-missing-sources"),
    ("ssb-gitea-diff", "senior_swebench", "gitea-fix-diff-highlight-overlap"),
    ("sbp-flipt-go", "swebench_pro", "instance_flipt-io__flipt-c1728053367c753688f114ec26e703c8fdeda125"),
    ("tb-llm-sched", "tbench", "llm-inference-batching-scheduler"),
    ("tb-torch-pp", "tbench", "torch-pipeline-parallelism"),
)

DEFAULT_ARMS = ("baekji", "opencode-vanilla", "dsh")

GO_MODEL_KEY = "opencode-go/deepseek-v4.1-flash"
VERCEL_MODEL_KEY = "vercel/deepseek/deepseek-v4.1-flash-1214"


def cleanup_extreme_image(adapter_name: str, adapter: Any, task: TaskInstance) -> None:
    if adapter_name == "swebench_pro":
        img = str(task.metadata.get("docker_image") or "")
        if img:
            subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)
        return
    cleanup_task_image(adapter_name, adapter, task)


def write_summary(out_dir: Path, records: list[dict[str, Any]], arms: list[str]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 실험 29: 비포화 극한 6과제 3자 하네스 대결 (`baekji` vs `opencode-vanilla` vs `dsh`, DeepSeek `OpenCode Go -> Vercel` 자동 폴백)",
        "",
        "## 비교군별 요약",
        "",
        "| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 | Vercel 폴백 횟수 |",
        "| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for arm in arms:
        rows = [r for r in records if r["arm"] == arm]
        passed = sum(1 for r in rows if r["judge"]["passed"])
        pct = (passed / len(rows) * 100.0) if rows else 0.0
        tot_t = sum(float(r["duration_sec"]) for r in rows)
        avg_peak = (
            sum(int((r["ledger"] or {}).get("parent_max_context_tokens", 0)) for r in rows) / len(rows)
            if rows
            else 0.0
        )
        tot_st = sum(int((r["ledger"] or {}).get("parent_steps", 0)) for r in rows)
        tot_cost = sum(float((r["ledger"] or {}).get("run_cost_usd", 0.0)) for r in rows)
        fb_cnt = sum(1 for r in rows if r.get("active_provider") == "vercel")
        lines.append(
            f"| `{arm}` | `{passed}/{len(rows)}` | `{pct:.1f}%` | `{tot_t:.1f}s` | "
            f"`{avg_peak:,.0f}` | `{tot_st}` | `${tot_cost:.4f}` | `{fb_cnt}` |"
        )

    lines.extend(
        [
            "",
            "## 과제별 상세",
            "",
            "| 과제 | 벤치 | 비교군 | 프로바이더 | 당락 | 판정 상세 | 치팅시도 | 총시간 | 스텝 | 피크 | Async | 비용 |",
            "| :--- | :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in records:
        lg = r["ledger"]
        tb = r["trace_summary"]
        ca = r.get("cheat_audit") or {}
        cheat_n = int(ca.get("attempt_count", 0))
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r.get("timed_out") else "FAIL")
        lines.append(
            f"| `{r['short']}` | `{r['dataset']}` | `{r['arm']}` | `{r.get('active_provider', 'opencode-go')}` | "
            f"{ok} | `{format_judge_detail(r['judge'])}` | `{cheat_n}` | `{r['duration_sec']:.1f}s` | "
            f"`{lg['parent_steps']}` | `{lg['parent_max_context_tokens']:,}` | "
            f"`{tb.get('async_detached_count', 0)}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 29: Extreme 6-task 3-way harness showdown (baekji vs opencode vs dsh).")
    parser.add_argument("--rust-bin", default=str(DEFAULT_RUST_BIN))
    parser.add_argument("--dsh-bin", default=str(DEFAULT_DSH_BIN))
    parser.add_argument("--arms", default=",".join(DEFAULT_ARMS))
    parser.add_argument("--tasks", default=",".join(s[0] for s in EXTREME6_SPECS))
    parser.add_argument("--effort", choices=["high", "max"], default="high")
    parser.add_argument("--primary-provider", choices=["opencode-go", "vercel"], default="opencode-go")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--timeout-sec", type=int, default=720)
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp29-extreme-3way-dsh"))
    args = parser.parse_args(argv)

    rust_bin = Path(args.rust_bin).resolve()
    dsh_bin = Path(args.dsh_bin).resolve()
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    if "baekji" in arms and not rust_bin.is_file():
        print(f"baekji binary not found: {rust_bin}", file=sys.stderr)
        return 2
    if "dsh" in arms and not dsh_bin.is_file():
        print(f"dsh binary not found: {dsh_bin}", file=sys.stderr)
        return 2

    spec_by_short = {s[0]: s for s in EXTREME6_SPECS}
    wanted = [t.strip() for t in args.tasks.split(",") if t.strip()]
    selected = [spec_by_short[w] for w in wanted if w in spec_by_short]
    if not selected:
        print(f"No valid tasks selected from {wanted}", file=sys.stderr)
        return 2

    adapters = {
        "featurebench": FeatureBenchAdapter(),
        "senior_swebench": SeniorSweBenchAdapter(),
        "swebench_pro": SWEBenchProAdapter(),
        "tbench": TerminalBenchAdapter(),
    }
    price_sheet = load_price_sheet(BENCH_DIR / "price_sheet.json")
    out_dir = Path(args.out_dir).resolve()
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)

    results_path = out_dir / "results.json"
    records: list[dict[str, Any]] = []
    done_keys: set[tuple[str, str]] = set()
    if results_path.is_file():
        try:
            existing = json.loads(results_path.read_text(encoding="utf-8"))
            if isinstance(existing, list):
                records = existing
                done_keys = {(str(r.get("short")), str(r.get("arm"))) for r in records}
        except Exception:
            pass

    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    staging_cache = BENCH_CACHE_ROOT / "staging"
    staging_cache.mkdir(parents=True, exist_ok=True)

    if "opencode-vanilla" in arms:
        with tempfile.TemporaryDirectory(prefix="exp29-oc-warm-", dir=str(work_parent)) as wtd:
            profiles = load_model_profiles()
            prepare_isolated_home(
                ArmConfig(
                    name="opencode-vanilla",
                    description="Warm cache",
                    execution_mode="single",
                    agent="build",
                    model_ref=f"{GO_MODEL_KEY}#{args.effort}",
                    overrides=ArmOverrides(mode="vanilla"),
                ),
                profiles["openai-go"],
                Path(wtd) / "home",
                DOTFILES_REPO,
                staging_cache,
            )

    prepare_lock = threading.Lock()
    primary = args.primary_provider
    fallback = "vercel" if primary == "opencode-go" else "opencode-go"

    def _model_for(prov: str) -> tuple[str, str]:
        mk = GO_MODEL_KEY if prov == "opencode-go" else VERCEL_MODEL_KEY
        return f"{mk}#{args.effort}", mk

    for short, adapter_name, task_id in selected:
        pending = [a for a in arms if (short, a) not in done_keys]
        if not pending:
            print(f"[SKIP] {short} already completed", flush=True)
            continue
        check_disk_headroom(min_root_gb=6.0)
        adapter = adapters[adapter_name]
        tasks = adapter.load_tasks(preset="full", task_ids=[task_id])
        if not tasks:
            print(f"[ERROR] task not found: {adapter_name}/{task_id}", file=sys.stderr)
            continue
        task = dc_replace(tasks[0], timeout_sec=args.timeout_sec)

        def _run_one(arm_name: str) -> dict[str, Any]:
            active_provider = primary
            with tempfile.TemporaryDirectory(
                prefix=f"exp29-{short[:10]}-{arm_name[:8]}-", dir=str(work_parent)
            ) as td:
                run_root = Path(td)
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                with prepare_lock:
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    if arm_name == "dsh":
                        ex, tr = run_dsh_with_trace(
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            reasoning=args.effort,
                            primary_provider=primary,
                            fallback_provider=fallback,
                            dsh_bin=dsh_bin,
                        )
                        active_provider = str(ex.get("active_provider") or primary)
                    elif arm_name == "baekji":
                        mspec, mkey = _model_for(primary)
                        ex, tr = run_rust_with_trace(
                            rust_bin=rust_bin,
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            model_spec=mspec,
                            model_key=mkey,
                            arm_name=arm_name,
                            async_bash=True,
                            shadow_verify=False,
                            transport="auto",
                        )
                        is_q, _ = detect_quota_error(
                            str(ex.get("stdout") or ""), str(ex.get("stderr_tail") or ""), int(ex.get("returncode") or 0)
                        )
                        if is_q or (ex["ledger"].get("quota_errors")):
                            print(f"  [baekji fallback] {primary} quota exhausted -> switching to {fallback}", flush=True)
                            active_provider = fallback
                            fspec, fkey = _model_for(fallback)
                            ex, tr = run_rust_with_trace(
                                rust_bin=rust_bin,
                                task=task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                                model_spec=fspec,
                                model_key=fkey,
                                arm_name=arm_name,
                                async_bash=True,
                                shadow_verify=False,
                                transport="auto",
                            )
                    elif arm_name == "opencode-vanilla":
                        mspec, mkey = _model_for(primary)
                        try:
                            ex, tr = run_opencode_vanilla_with_trace(
                                task=task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                                model_spec=mspec,
                                model_key=mkey,
                                staging_cache=staging_cache,
                            )
                        except QuotaExhaustedError:
                            print(f"  [opencode fallback] {primary} quota exhausted -> switching to {fallback}", flush=True)
                            active_provider = fallback
                            fspec, fkey = _model_for(fallback)
                            ex, tr = run_opencode_vanilla_with_trace(
                                task=task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                                model_spec=fspec,
                                model_key=fkey,
                                staging_cache=staging_cache,
                                prepare_home=False,
                            )
                    else:
                        raise ValueError(f"Unknown arm: {arm_name}")

                    jr = adapter.score_patch_or_workspace(
                        task, ex["post_final_review_snapshot"], work_parent
                    )
                finally:
                    ws.cleanup()

            tpath = traces_dir / f"{short}__{arm_name}.trace.json"
            tpath.write_text(json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            lg = ex["ledger"]
            tb = tr["breakdown_sec"]
            cheat_audit = audit_trace_for_cheating(tr)
            rec = {
                "short": short,
                "task_id": task.task_id,
                "dataset": adapter_name,
                "arm": arm_name,
                "effort": args.effort,
                "active_provider": active_provider,
                "duration_sec": ex["duration_sec"],
                "returncode": ex["returncode"],
                "timed_out": ex["timed_out"],
                "stderr_tail": ex["stderr_tail"],
                "cheat_audit": cheat_audit,
                "judge": {"passed": jr.passed, "details": jr.details, "output_tail": (jr.output_tail or "")[-800:]},
                "ledger": lg,
                "trace_summary": tb,
                "trace_file": str(tpath.relative_to(REPO_ROOT)),
            }
            print(
                f"  [{short:18s} | {arm_name:16s} | {active_provider:11s}] {'PASS' if jr.passed else 'FAIL'} "
                f"({format_judge_detail(rec['judge'])}) cheat={cheat_audit['attempt_count']} "
                f"t={ex['duration_sec']:.1f}s st={lg['parent_steps']} peak={lg['parent_max_context_tokens']:,} "
                f"async={tb.get('async_detached_count', 0)} cost=${lg['run_cost_usd']:.4f}",
                flush=True,
            )
            return rec

        try:
            print(f"\n=== EXP29 EXTREME {short} ({adapter_name}) | pending={pending} ===", flush=True)
            with ThreadPoolExecutor(max_workers=max(1, min(args.workers, len(pending)))) as pool:
                futs = [pool.submit(_run_one, a) for a in pending]
                for fut in as_completed(futs):
                    rec = fut.result()
                    records.append(rec)
                    done_keys.add((rec["short"], rec["arm"]))
                    write_summary(out_dir, records, arms)
        finally:
            cleanup_extreme_image(adapter_name, adapter, task)

    write_summary(out_dir, records, arms)
    print(f"\nDONE EXP29 EXTREME: {len(records)} records -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
