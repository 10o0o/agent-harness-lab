#!/usr/bin/env python3
"""Exp 28: Hard-Tier DeepSeek A/B (`baekji` vs `opencode-vanilla`) with Automatic `#max` Retry on Failures.

Runs 3 genuinely hard, fair, 100% deterministic-verifier tasks across 3 official benchmarks:
  - `fb-xarray-chunks` (`FeatureBench` Lv1, neutral prompt — multi-file Python/Dask algorithmic alignment)
  - `tb-torch-pp` (`Terminal-Bench 2.0` Tier-3 Hard — PyTorch distributed pipeline parallelism)
  - `ssb-prefect-race` (`Senior SWE-bench` — production async race-condition investigate task)

For each task:
  1. Runs `ah-flash` (`baekji`, DeepSeek `#high`) and `oc-flash` (`opencode-vanilla`, DeepSeek `#high`) in parallel.
  2. If either arm FAILS at `#high` (and `--retry-failed-max` is enabled), immediately retries ONLY the
     failed arm(s) at `#max` (`ah-flash-max` / `oc-flash-max`) before cleaning up the task's Docker image.
  3. Immediately deletes ONLY that benchmark task's Docker image (never touching host containers or global prune).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace as dc_replace
import json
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
from adapters.tbench import TerminalBenchAdapter
from core.ledger import load_price_sheet
from core.models import ArmConfig, ArmOverrides, load_model_profiles
from core.overrides import prepare_isolated_home
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp18_rust_harness_vs_pi_and_codex import DEFAULT_RUST_BIN, run_rust_with_trace
from run_exp19_hard_discriminating_ab import ALL_SPECS, cleanup_task_image, format_judge_detail
from run_l1_micro_eval import DOTFILES_REPO, run_opencode_vanilla_with_trace

DEFAULT_SHORTS = ("fb-xarray-chunks", "tb-torch-pp", "ssb-prefect-race")
MODEL_KEY = "opencode-go/deepseek-v4.1-flash"


def write_summary(out_dir: Path, records: list[dict[str, Any]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 실험 28: Hard 티어 3과제 DeepSeek 정면 비교 (`baekji` vs `opencode-vanilla`, 실패 시 `#max` 재시도)",
        "",
        "| 과제 | 비교군 | 당락 | 판정 상세 | 총시간 | 스텝 | 피크 | Async | 비용 |",
        "| :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in records:
        lg = r["ledger"]
        tb = r["trace_summary"]
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r.get("timed_out") else "FAIL")
        lines.append(
            f"| `{r['short']}` | `{r['arm']}` | {ok} | `{format_judge_detail(r['judge'])}` | "
            f"`{r['duration_sec']:.1f}s` | `{lg['parent_steps']}` | `{lg['parent_max_context_tokens']:,}` | "
            f"`{tb.get('async_detached_count', 0)}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 28: Hard-tier DeepSeek baekji vs opencode-vanilla A/B.")
    parser.add_argument("--rust-bin", default=str(DEFAULT_RUST_BIN))
    parser.add_argument("--tasks", default=",".join(DEFAULT_SHORTS))
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--timeout-sec", type=int, default=720)
    parser.add_argument("--retry-failed-max", action="store_true", default=True)
    parser.add_argument("--no-retry-failed-max", action="store_false", dest="retry_failed_max")
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp28-hard-deepseek-ah-vs-oc"))
    args = parser.parse_args(argv)

    rust_bin = Path(args.rust_bin).resolve()
    if not rust_bin.is_file():
        print(f"Rust binary not found: {rust_bin}", file=sys.stderr)
        return 2

    spec_by_short = {s[0]: s for s in ALL_SPECS}
    wanted = [t.strip() for t in args.tasks.split(",") if t.strip()]
    selected = [spec_by_short[w] for w in wanted if w in spec_by_short]
    if not selected:
        print(f"No valid tasks selected from {wanted}", file=sys.stderr)
        return 2

    adapters = {
        "senior_swebench": SeniorSweBenchAdapter(),
        "tbench": TerminalBenchAdapter(),
        "featurebench": FeatureBenchAdapter(),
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

    with tempfile.TemporaryDirectory(prefix="exp28-oc-warm-", dir=str(work_parent)) as wtd:
        profiles = load_model_profiles()
        prepare_isolated_home(
            ArmConfig(
                name="opencode-vanilla",
                description="Warm cache",
                execution_mode="single",
                agent="build",
                model_ref=f"{MODEL_KEY}#high",
                overrides=ArmOverrides(mode="vanilla"),
            ),
            profiles["openai-go"],
            Path(wtd) / "home",
            DOTFILES_REPO,
            staging_cache,
        )

    prepare_lock = threading.Lock()

    for short, adapter_name, task_id in selected:
        check_disk_headroom(min_root_gb=6.0)
        adapter = adapters[adapter_name]
        tasks = adapter.load_tasks(preset="full", task_ids=[task_id])
        if not tasks:
            print(f"[ERROR] task not found: {adapter_name}/{task_id}", file=sys.stderr)
            continue
        task = dc_replace(tasks[0], timeout_sec=args.timeout_sec)

        def _run_one(arm_name: str) -> dict[str, Any]:
            effort = "max" if arm_name.endswith("-max") else "high"
            model_spec = f"{MODEL_KEY}#{effort}"
            with tempfile.TemporaryDirectory(
                prefix=f"exp28-{short[:10]}-{arm_name[:10]}-", dir=str(work_parent)
            ) as td:
                run_root = Path(td)
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                with prepare_lock:
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    if arm_name.startswith("ah-"):
                        ex, tr = run_rust_with_trace(
                            rust_bin=rust_bin,
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            model_spec=model_spec,
                            model_key=MODEL_KEY,
                            arm_name=arm_name,
                            async_bash=True,
                            shadow_verify=False,
                            transport="auto",
                        )
                    else:
                        ex, tr = run_opencode_vanilla_with_trace(
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            model_spec=model_spec,
                            model_key=MODEL_KEY,
                            staging_cache=staging_cache,
                        )
                    jr = adapter.score_patch_or_workspace(
                        task, ex["post_final_review_snapshot"], work_parent
                    )
                finally:
                    ws.cleanup()

            tpath = traces_dir / f"{short}__{arm_name}.trace.json"
            tpath.write_text(json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            lg = ex["ledger"]
            tb = tr["breakdown_sec"]
            rec = {
                "short": short,
                "task_id": task.task_id,
                "dataset": adapter_name,
                "arm": arm_name,
                "duration_sec": ex["duration_sec"],
                "returncode": ex["returncode"],
                "timed_out": ex["timed_out"],
                "stderr_tail": ex["stderr_tail"],
                "judge": {"passed": jr.passed, "details": jr.details, "output_tail": (jr.output_tail or "")[-800:]},
                "ledger": lg,
                "trace_summary": tb,
                "trace_file": str(tpath.relative_to(REPO_ROOT)),
            }
            print(
                f"  [{short:16s} | {arm_name:12s}] {'PASS' if jr.passed else 'FAIL'} "
                f"({format_judge_detail(rec['judge'])}) t={ex['duration_sec']:.1f}s "
                f"st={lg['parent_steps']} peak={lg['parent_max_context_tokens']:,} "
                f"async={tb.get('async_detached_count', 0)} cost=${lg['run_cost_usd']:.4f}",
                flush=True,
            )
            return rec

        try:
            # Stage 1: #high arms in parallel
            high_arms = [a for a in ("ah-flash", "oc-flash") if (short, a) not in done_keys]
            if high_arms:
                print(f"\n=== EXP28 HARD {short} (#high) | pending={high_arms} ===", flush=True)
                with ThreadPoolExecutor(max_workers=max(1, min(args.workers, len(high_arms)))) as pool:
                    futs = [pool.submit(_run_one, a) for a in high_arms]
                    for fut in as_completed(futs):
                        rec = fut.result()
                        records.append(rec)
                        done_keys.add((rec["short"], rec["arm"]))
                        write_summary(out_dir, records)

            # Stage 2: Automatic #max retry ONLY for arms that failed at #high
            if args.retry_failed_max:
                failed_high = [
                    r["arm"]
                    for r in records
                    if r["short"] == short and r["arm"] in {"ah-flash", "oc-flash"} and not r["judge"]["passed"]
                ]
                retry_arms = [f"{a}-max" for a in failed_high if (short, f"{a}-max") not in done_keys]
                if retry_arms:
                    print(f"\n=== EXP28 HARD {short} (#max RETRY for failed) | pending={retry_arms} ===", flush=True)
                    with ThreadPoolExecutor(max_workers=max(1, min(args.workers, len(retry_arms)))) as pool:
                        futs = [pool.submit(_run_one, a) for a in retry_arms]
                        for fut in as_completed(futs):
                            rec = fut.result()
                            records.append(rec)
                            done_keys.add((rec["short"], rec["arm"]))
                            write_summary(out_dir, records)
        finally:
            cleanup_task_image(adapter_name, adapter, task)

    write_summary(out_dir, records)
    print(f"\nDONE EXP28 HARD: {len(records)} records -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
