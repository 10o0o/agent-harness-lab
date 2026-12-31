#!/usr/bin/env python3
"""Exp 21b: Controlled Concurrent A/B Verification (`v1-baseline` flat 15s vs `v2-causal`
1.5s setup fast-detach + `[WAIT_BG]` 0-token kernel barrier + wrapper-aware `ShadowVerifier`).

Executes `v1-baseline` and `v2-causal` concurrently (`workers=2`) per task to cancel server
time-of-day throughput variance, and cleans up each task's benchmark Docker image right after scoring.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace as dc_replace
import json
import re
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
from adapters.senior_swebench import SeniorSweBenchAdapter
from adapters.tbench import TerminalBenchAdapter
from core.ledger import load_price_sheet
from core.models import TaskInstance
from run_exp7_frontier_pi_lean import load_task
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp18_rust_harness_vs_pi_and_codex import DEFAULT_RUST_BIN, run_rust_with_trace

DEFAULT_OUT_DIR = BENCH_DIR / "results/exp21b-causal-overlap-floor-ab"

# (label, dataset, task_id, model_spec, model_key)
EXPERIMENT_MATRIX: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "gh-ralph-flash",
        "git_history",
        "large-ralph-ignored-exclude",
        "opencode-go/deepseek-v4.1-flash#high",
        "opencode-go/deepseek-v4.1-flash",
    ),
    (
        "tb-torch-pp",
        "tbench",
        "torch-pipeline-parallelism",
        "openai-codex/gpt-6.2-sol#medium",
        "openai-codex/gpt-6.2-sol",
    ),
    (
        "tb-fix-ocaml-gc",
        "tbench",
        "fix-ocaml-gc",
        "openai-codex/gpt-6.2-sol#medium",
        "openai-codex/gpt-6.2-sol",
    ),
    (
        "ssb-prefect-race",
        "senior_swebench",
        "prefect-fix-resolve-race-condition",
        "openai-codex/gpt-6.2-sol#medium",
        "openai-codex/gpt-6.2-sol",
    ),
)


def cleanup_task_image(dataset: str, adapter: Any, task: TaskInstance) -> None:
    try:
        if hasattr(adapter, "cleanup_image"):
            adapter.cleanup_image(task)
            return
        if dataset == "tbench":
            slug = str(task.metadata.get("slug") or task.task_id)
            img = f"agent-bench-tbench-{re.sub(r'[^a-z0-9_.-]+', '-', slug.lower())}:latest"
            subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)
            subprocess.run(
                ["docker", "builder", "prune", "-f", "--filter", "until=1m"],
                capture_output=True,
                check=False,
            )
    except Exception:
        pass


def parse_extra_telemetry(session_path: Path | None) -> dict[str, int]:
    wait_bg_count = 0
    if session_path and session_path.is_file():
        for line in session_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "[WAIT_BG]" in line and '"assistant"' in line:
                wait_bg_count += 1
    return {"wait_bg_turns": wait_bg_count}


def write_summary(out_dir: Path, records: list[dict[str, Any]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 실험 21b (`exp21b`): 인과 분리 플로어(1.5s 설치 조기 분리) + `[WAIT_BG]` 0토큰 배리어 동시 A/B (`workers=2`)",
        "",
        "| 과제 | 출처 | 비교군 | 당락 | 총시간 | LLM | 포그라운드 도구 | 오버헤드(배리어포함) | 스텝 | `WAIT_BG` | Shadow(발사/합류) | Async분리 | 비용 |",
        "| :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: |",
    ]
    for r in records:
        lg = r["ledger"]
        tb = r["trace_summary"]
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r.get("timed_out") else "FAIL")
        sh_l = tb.get("shadow_launches", 0)
        sh_h = tb.get("shadow_coalesced_count", 0)
        lines.append(
            f"| `{r['short']}` | `{r['dataset']}` | `{r['arm']}` | {ok} | `{r['duration_sec']:.1f}s` | "
            f"`{tb.get('llm_total', 0.0):.1f}s` | `{tb.get('tools_total', 0.0):.1f}s` | "
            f"`{tb.get('startup_gaps_shutdown', 0.0):.2f}s` | `{lg['parent_steps']}` | "
            f"`{r.get('wait_bg_turns', 0)}` | `{sh_l}/{sh_h}` | "
            f"`{tb.get('async_detached_count', 0)}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--v1-bin", default=str(DEFAULT_RUST_BIN))
    parser.add_argument(
        "--v2-bin",
        required=True,
        help="Path to isolated v2-causal binary built outside the main workspace",
    )
    parser.add_argument("--tasks", default="")
    parser.add_argument("--timeout-sec", type=int, default=720)
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    args = parser.parse_args(argv)

    bins = {
        "v1-baseline": Path(args.v1_bin).resolve(),
        "v2-causal": Path(args.v2_bin).resolve(),
    }
    for k, bp in bins.items():
        if not bp.is_file():
            print(f"Missing binary for {k}: {bp}", file=sys.stderr)
            return 2

    out_dir = Path(args.out_dir).resolve()
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    price_sheet = load_price_sheet(BENCH_DIR / "price_sheet.json")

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

    wanted = {x.strip() for x in args.tasks.split(",") if x.strip()}
    ssb_ad = SeniorSweBenchAdapter()
    tb_ad = TerminalBenchAdapter()
    ssb_map = {t.task_id: t for t in ssb_ad.load_tasks(preset="full")}
    tb_map = {t.task_id: t for t in tb_ad.load_tasks(preset="full")}
    adapters_cache: dict[str, Any] = {}

    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    prepare_lock = threading.Lock()

    for short, ds, tid, model_spec, model_key in EXPERIMENT_MATRIX:
        if wanted and short not in wanted:
            continue
        arms_pending = [a for a in ("v1-baseline", "v2-causal") if (short, a) not in done_keys]
        if not arms_pending:
            print(f"[SKIP] {short} already completed", flush=True)
            continue

        check_disk_headroom(min_root_gb=25.0, min_tmp_gb=4.0)
        if ds == "senior_swebench":
            adapter, base_task = ssb_ad, ssb_map[tid]
        elif ds == "tbench":
            adapter, base_task = tb_ad, tb_map[tid]
        else:
            adapter, base_task = load_task(adapters_cache, ds, tid)
        task = dc_replace(base_task, timeout_sec=args.timeout_sec)
        print(f"\n=== EXP21B CAUSAL OVERLAP A/B: {short} ({ds}) | arms={arms_pending} ===", flush=True)

        def _run_arm(arm_name: str) -> dict[str, Any]:
            rbin = bins[arm_name]
            with tempfile.TemporaryDirectory(
                prefix=f"exp21b-{short[:10]}-{arm_name[:5]}-", dir=str(work_parent)
            ) as td:
                run_root = Path(td)
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                with prepare_lock:
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    ex, tr = run_rust_with_trace(
                        rust_bin=rbin,
                        task=task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        model_spec=model_spec,
                        model_key=model_key,
                        arm_name=arm_name,
                        async_bash=True,
                        shadow_verify=True,
                        transport="auto",
                    )
                    extra = parse_extra_telemetry(trial_home / "session.jsonl")
                    jr = adapter.score_patch_or_workspace(
                        task, ex["post_final_review_snapshot"], work_parent
                    )
                finally:
                    ws.cleanup()

            tpath = traces_dir / f"{short}__{arm_name}.trace.json"
            tpath.write_text(json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            try:
                rel_trace = str(tpath.relative_to(REPO_ROOT))
            except ValueError:
                rel_trace = str(tpath)
            lg = ex["ledger"]
            tb = tr["breakdown_sec"]
            rec = {
                "short": short,
                "dataset": ds,
                "task_id": tid,
                "arm": arm_name,
                "model_key": model_key,
                "duration_sec": ex["duration_sec"],
                "returncode": ex["returncode"],
                "timed_out": ex["timed_out"],
                "stderr_tail": ex["stderr_tail"],
                "judge": {"passed": jr.passed, "details": jr.details},
                "ledger": lg,
                "trace_summary": tb,
                "wait_bg_turns": extra["wait_bg_turns"],
                "trace_file": rel_trace,
            }
            print(
                f"  [{short} | {arm_name}] {'PASS' if jr.passed else 'FAIL'} "
                f"t={ex['duration_sec']:.1f}s llm={tb.get('llm_total',0):.1f}s "
                f"fg_tool={tb.get('tools_total',0):.1f}s ovh={tb.get('startup_gaps_shutdown',0):.2f}s "
                f"steps={lg['parent_steps']} wait_bg={extra['wait_bg_turns']} "
                f"sh={tb.get('shadow_launches',0)}/{tb.get('shadow_coalesced_count',0)} "
                f"async={tb.get('async_detached_count',0)} cost=${lg['run_cost_usd']:.4f}",
                flush=True,
            )
            return rec

        try:
            with ThreadPoolExecutor(max_workers=len(arms_pending)) as pool:
                futs = [pool.submit(_run_arm, a) for a in arms_pending]
                for fut in as_completed(futs):
                    rec = fut.result()
                    records.append(rec)
                    done_keys.add((rec["short"], rec["arm"]))
                    write_summary(out_dir, records)
        finally:
            if ds in ("tbench", "senior_swebench"):
                cleanup_task_image(ds, adapter, task)

    write_summary(out_dir, records)
    print(f"\nDONE: {len(records)} runs -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
