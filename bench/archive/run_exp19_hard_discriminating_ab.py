#!/usr/bin/env python3
"""Exp 19: Hard Discriminating 3-Arm Benchmark (`rust-sync` vs `rust-async-shadow` vs `codex-cli-vanilla`).

Targets genuinely hard, non-ceiling, cheat-free, 100% deterministic-verifier tasks across 3 axes:
  - Senior SWE-bench (real ambiguous production tickets, native `/tests/verify/`)
  - Terminal-Bench 2.0 Tier-3 Hard (systems/distributed/cryptanalysis, native container verifier)
  - FeatureBench ICLR 2026 Lv1/Lv2 (multi-file new feature implementation, Docker F2P+P2P pytest)

Runs all 3 arms concurrently per task (`--workers 3`) inside identical `bwrap` cleanrooms so
OpenAI server-side time-of-day variance is matched across arms, and cleans up each task's Docker
image immediately after its 3 arms finish (never touching host containers or running global prune).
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
from adapters.featurebench import FeatureBenchAdapter
from adapters.senior_swebench import SeniorSweBenchAdapter
from adapters.tbench import TerminalBenchAdapter
from core.ledger import load_price_sheet
from core.models import TaskInstance
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp13_codex_vanilla_vs_pi_lean import MODEL_ID, MODEL_KEY
from run_exp15_interleaved_latency_audit import run_codex_with_trace
from run_exp18_rust_harness_vs_pi_and_codex import DEFAULT_RUST_BIN, run_rust_with_trace

CORE6_SPECS: tuple[tuple[str, str, str], ...] = (
    ("ssb-prefect-rec", "senior_swebench", "prefect-fix-task-run-recorder"),
    ("ssb-ba-baseurl", "senior_swebench", "better-auth-fix-resolve-dynamic-baseurl"),
    ("tb-torch-pp", "tbench", "torch-pipeline-parallelism"),
    ("tb-feal-diff", "tbench", "feal-differential-cryptanalysis"),
    ("fb-xarray-chunks", "featurebench", "pydata__xarray.97f3a746.test_backends_chunks.fa55f68a.lv1"),
    ("fb-xarray-tree", "featurebench", "pydata__xarray.97f3a746.test_treenode.aa8ba777.lv2"),
)

RESERVE3_SPECS: tuple[tuple[str, str, str], ...] = (
    ("ssb-prefect-race", "senior_swebench", "prefect-fix-resolve-race-condition"),
    ("tb-git-web", "tbench", "configure-git-webserver"),
    ("tb-fix-ocaml-gc", "tbench", "fix-ocaml-gc"),
    ("tb-write-comp", "tbench", "write-compressor"),
    ("tb-llm-sched", "tbench", "llm-inference-batching-scheduler"),
    ("fb-pandas-iceberg", "featurebench", "pandas-dev__pandas.82fa2715.test_iceberg.85771c70.lv2"),
)

ALL_SPECS = CORE6_SPECS + RESERVE3_SPECS
DEFAULT_ARMS = ("rust-sync", "rust-async-shadow", "codex-cli-vanilla")


def cleanup_task_image(adapter_name: str, adapter: Any, task: TaskInstance) -> None:
    """Remove ONLY the benchmark task's Docker image to keep host disk usage flat (0 GB net)."""
    try:
        if hasattr(adapter, "cleanup_image"):
            adapter.cleanup_image(task)
            return
        if adapter_name == "featurebench":
            img = str(task.metadata.get("docker_image") or "")
            if img:
                subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)
        elif adapter_name == "tbench":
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


def format_judge_detail(judge: dict[str, Any]) -> str:
    det = judge.get("details") if isinstance(judge.get("details"), dict) else {}
    if "tests_passed" in det and "tests_total" in det:
        return f"verify {det['tests_passed']}/{det['tests_total']}"
    if "verify_passed" in det and "verify_total" in det:
        return f"verify {det['verify_passed']}/{det['verify_total']}"
    if "f2p_passed" in det:
        f2p = f"F2P {det.get('f2p_passed', 0)}/{det.get('f2p_passed', 0) + det.get('f2p_failed', 0)}"
        p2p = f"P2P {det.get('p2p_passed', 0)}/{det.get('p2p_passed', 0) + det.get('p2p_failed', 0)}"
        return f"{f2p}, {p2p}"
    if det.get("grade_mode"):
        return str(det["grade_mode"])
    if det.get("verifier_timeout"):
        return "verifier_timeout"
    if det.get("reward") is not None:
        return f"reward={det['reward']}"
    return f"rc={det.get('returncode', '?')}"


def write_summary(out_dir: Path, records: list[dict[str, Any]], *, workers: int) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        f"# 실험 19: 고난도 변별 3자 대결 (`rust-sync` · `rust-async-shadow` · `codex-cli-vanilla`, `workers={workers}`)",
        "",
        "| 과제 | 출처 | 비교군 | 당락 | 세부채점 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | `tok/s` | Async | 비용 |",
        "| :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in records:
        lg = r["ledger"]
        tb = r["trace_summary"]
        tok = lg.get("tokens") or {}
        llm_s = float(tb.get("llm_total", tb.get("llm_est_total", 0.0)))
        ovh = float(tb.get("startup_gaps_shutdown", round(tb.get("startup", 0.0) + tb.get("shutdown", 0.0), 2)))
        out_tot = int(tok.get("output", 0)) + int(tok.get("reasoning", 0))
        tps = (out_tot / llm_s) if llm_s > 0 else 0.0
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r.get("timed_out") else "FAIL")
        det_str = format_judge_detail(r["judge"])
        lines.append(
            f"| `{r['short']}` | `{r['dataset']}` | `{r['arm']}` | {ok} | `{det_str}` | "
            f"`{r['duration_sec']:.1f}s` | `{llm_s:.1f}s` | `{tb.get('tools_total', 0.0):.1f}s` | "
            f"`{ovh:.2f}s` | `{lg['parent_steps']}` | `{lg['parent_max_context_tokens']:,}` | "
            f"`{tps:.1f}` | `{tb.get('async_detached_count', 0)}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 19: Hard discriminating 3-arm benchmark.")
    parser.add_argument("--rust-bin", default=str(DEFAULT_RUST_BIN))
    parser.add_argument("--model-spec", default=f"openai-codex/{MODEL_ID}#medium")
    parser.add_argument("--model-key", default=MODEL_KEY)
    parser.add_argument("--arms", default=",".join(DEFAULT_ARMS))
    parser.add_argument("--suite", choices=("core6", "expand9"), default="core6")
    parser.add_argument("--tasks", default="", help="Optional comma-separated short names overriding --suite")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--timeout-sec", type=int, default=900)
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp19-hard-discriminating-ab"))
    args = parser.parse_args(argv)

    rust_bin = Path(args.rust_bin).resolve()
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    if any(a.startswith("rust-") for a in arms) and not rust_bin.is_file():
        print(f"Rust binary not found at {rust_bin}", file=sys.stderr)
        return 2

    specs = CORE6_SPECS if args.suite == "core6" else ALL_SPECS
    if args.tasks.strip():
        wanted = {t.strip() for t in args.tasks.split(",") if t.strip()}
        specs = tuple(s for s in ALL_SPECS if s[0] in wanted)
    if not specs:
        print("No matching tasks selected.", file=sys.stderr)
        return 2

    ssb_ad = SeniorSweBenchAdapter()
    tb_ad = TerminalBenchAdapter()
    fb_ad = FeatureBenchAdapter()
    adapter_map: dict[str, Any] = {
        "senior_swebench": ssb_ad,
        "tbench": tb_ad,
        "featurebench": fb_ad,
    }
    task_index: dict[str, dict[str, TaskInstance]] = {
        "senior_swebench": {t.task_id: t for t in ssb_ad.load_tasks(preset="full")},
        "tbench": {t.task_id: t for t in tb_ad.load_tasks(preset="full")},
        "featurebench": {t.task_id: t for t in fb_ad.load_tasks(preset="full")},
    }

    resolved_tasks: list[tuple[str, str, Any, TaskInstance]] = []
    for short, dset, tid in specs:
        t = task_index[dset].get(tid)
        if t is None:
            raise KeyError(f"Task {tid} not found in adapter {dset}")
        resolved_tasks.append((short, dset, adapter_map[dset], t))

    out_dir = Path(args.out_dir).resolve()
    trace_dir = out_dir / "traces"
    trace_dir.mkdir(parents=True, exist_ok=True)
    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["short"]), str(r["arm"])) for r in records}
    results_lock = threading.Lock()
    task_rank = {s[0]: i for i, s in enumerate(ALL_SPECS)}
    arm_rank = {a: i for i, a in enumerate(arms)}
    max_workers = max(1, min(int(args.workers), len(arms)))

    def _run_one_arm(
        short: str,
        dset: str,
        adapter: Any,
        task: TaskInstance,
        arm: str,
        prepare_lock: threading.Lock,
    ) -> None:
        root_gb, tmp_gb = check_disk_headroom(min_root_gb=40.0, min_tmp_gb=4.0)
        print(f"[RUN] {short} ({dset}) | {arm} (disk: /={root_gb}GB, /tmp={tmp_gb}GB)", flush=True)
        eff_task = dc_replace(task, timeout_sec=max(int(args.timeout_sec), int(task.timeout_sec)))
        with tempfile.TemporaryDirectory(prefix=f"exp19-{short[:10]}-", dir=str(work_parent)) as tmp_run:
            run_root = Path(tmp_run)
            trial_home = run_root / "home"
            trial_home.mkdir(parents=True, exist_ok=True)
            with prepare_lock:
                ws = adapter.prepare_workspace(task, run_root, trial_home)
            try:
                if arm == "rust-sync":
                    exec_res, trace = run_rust_with_trace(
                        rust_bin=rust_bin,
                        task=eff_task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        model_spec=args.model_spec,
                        model_key=args.model_key,
                        arm_name=arm,
                        async_bash=False,
                        shadow_verify=False,
                    )
                elif arm == "rust-async-shadow":
                    exec_res, trace = run_rust_with_trace(
                        rust_bin=rust_bin,
                        task=eff_task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        model_spec=args.model_spec,
                        model_key=args.model_key,
                        arm_name=arm,
                        async_bash=True,
                        shadow_verify=True,
                    )
                elif arm == "codex-cli-vanilla":
                    exec_res, trace = run_codex_with_trace(
                        task=eff_task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                    )
                else:
                    raise ValueError(f"Unsupported arm: {arm}")
                verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
            finally:
                ws.cleanup()

        (trace_dir / f"{short}__{arm}.trace.json").write_text(
            json.dumps(trace, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        vdict = verdict.to_dict()
        rec = {
            "short": short,
            "dataset": dset,
            "task_id": task.task_id,
            "arm": arm,
            "duration_sec": exec_res["duration_sec"],
            "returncode": exec_res["returncode"],
            "timed_out": exec_res["timed_out"],
            "stderr_tail": exec_res.get("stderr_tail", ""),
            "judge": vdict,
            "ledger": exec_res["ledger"],
            "trace_summary": trace["breakdown_sec"],
        }
        status_str = "PASS" if verdict.passed else ("TO" if exec_res["timed_out"] else "FAIL")
        print(
            f"[DONE] {short} | {arm} | {status_str} ({format_judge_detail(vdict)}) | "
            f"{exec_res['duration_sec']:.1f}s | steps={exec_res['ledger'].get('parent_steps', 0)} | "
            f"cost=${exec_res['ledger'].get('run_cost_usd', 0.0):.4f}",
            flush=True,
        )
        with results_lock:
            records.append(rec)
            records.sort(key=lambda r: (task_rank.get(str(r["short"]), 99), arm_rank.get(str(r["arm"]), 99)))
            done_keys.add((short, arm))
            write_summary(out_dir, records, workers=max_workers)

    for idx, (short, dset, adapter, task) in enumerate(resolved_tasks):
        rotated = arms[idx % len(arms):] + arms[:idx % len(arms)]
        pending = [arm for arm in rotated if (short, arm) not in done_keys]
        if not pending:
            continue
        prepare_lock = threading.Lock()
        try:
            if max_workers == 1:
                for arm in pending:
                    _run_one_arm(short, dset, adapter, task, arm, prepare_lock)
            else:
                with ThreadPoolExecutor(max_workers=min(max_workers, len(pending))) as pool:
                    futs = {
                        pool.submit(_run_one_arm, short, dset, adapter, task, arm, prepare_lock): arm
                        for arm in pending
                    }
                    for fut in as_completed(futs):
                        fut.result()
        finally:
            cleanup_task_image(dset, adapter, task)

    subprocess.run(["docker", "builder", "prune", "-f", "--filter", "until=1h"], capture_output=True, check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
