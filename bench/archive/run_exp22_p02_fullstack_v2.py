#!/usr/bin/env python3
"""Exp 22 (P0-2): Fullstack Invariant Cleanroom v2 Benchmark (Docker 0 GB, 100% deterministic E2E oracles).

Compares 3 single-agent arms across 4 3-layer (SQLite + Python HTTP + Node ESM) invariant tasks:
  - `ah-flash`:          Rust `ah` (`opencode-go/deepseek-v4.1-flash#high`, `async_bash=true`, `shadow=false`)
  - `ah-gpt62`:          Rust `ah` (`openai-codex/gpt-6.2-sol#medium`, `async_bash=true`, `shadow=false`)
  - `codex-cli-vanilla`: Stock `Codex CLI 0.180.0` (`gpt-6.2-sol#medium`, overlap-aware breakdown)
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

from adapters import get_adapter
from adapters.base import BENCH_CACHE_ROOT
from core.ledger import load_price_sheet
from core.models import ArmConfig, ArmOverrides, load_model_profiles
from core.overrides import prepare_isolated_home
from run_exp15_interleaved_latency_audit import run_codex_with_trace
from run_exp18_rust_harness_vs_pi_and_codex import DEFAULT_RUST_BIN, run_rust_with_trace
from run_l1_micro_eval import DOTFILES_REPO, run_opencode_vanilla_with_trace

DEFAULT_ARMS = ("ah-flash", "ah-gpt62", "codex-cli-vanilla")


def write_summary(out_dir: Path, records: list[dict[str, Any]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 실험 22 (`P0-2`): 풀스택 3계층 불변식 클린룸 v2 (`ah-flash` · `ah-gpt62` · `codex-cli-vanilla`)",
        "",
        "| 과제 | 비교군 | 당락 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | `tok/s` | Async | 비용 |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in records:
        lg = r["ledger"]
        tb = r["trace_summary"]
        tok = lg.get("tokens") or {}
        llm_s = float(tb.get("llm_total", tb.get("llm_est_total", 0.0)))
        ovh = float(
            tb.get(
                "startup_gaps_shutdown",
                round(float(tb.get("startup", 0.0)) + float(tb.get("shutdown", 0.0)), 2),
            )
        )
        out_tot = int(tok.get("output", 0)) + int(tok.get("reasoning", 0))
        tps = float(tb.get("pure_non_overlap_tps", (out_tot / llm_s) if llm_s > 0 else 0.0))
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r.get("timed_out") else "FAIL")
        lines.append(
            f"| `{r['task_id']}` | `{r['arm']}` | {ok} | `{r['duration_sec']:.1f}s` | "
            f"`{llm_s:.1f}s` | `{float(tb.get('tools_total', 0.0)):.1f}s` | `{ovh:.2f}s` | "
            f"`{lg['parent_steps']}` | `{lg['parent_max_context_tokens']:,}` | `{tps:.1f}` | "
            f"`{tb.get('async_detached_count', 0)}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 22 (P0-2): Fullstack Invariant Cleanroom v2 benchmark.")
    parser.add_argument("--rust-bin", default=str(DEFAULT_RUST_BIN))
    parser.add_argument("--arms", default=",".join(DEFAULT_ARMS))
    parser.add_argument("--tasks", default="")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--timeout-sec", type=int, default=480)
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp22-p02-fullstack-v2"))
    args = parser.parse_args(argv)

    rust_bin = Path(args.rust_bin).resolve()
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    if any(a.startswith("ah-") for a in arms) and not rust_bin.is_file():
        print(f"Rust binary not found at {rust_bin}", file=sys.stderr)
        return 2

    adapter = get_adapter("fullstack_v2")
    tasks = adapter.load_tasks(preset="full")
    if args.tasks.strip():
        wanted = {t.strip() for t in args.tasks.split(",") if t.strip()}
        tasks = [t for t in tasks if t.task_id in wanted]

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
                done_keys = {(str(r.get("task_id")), str(r.get("arm"))) for r in records}
        except Exception:
            pass

    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    staging_cache = BENCH_CACHE_ROOT / "staging"
    staging_cache.mkdir(parents=True, exist_ok=True)
    if any(a.startswith("oc-") for a in arms):
        with tempfile.TemporaryDirectory(prefix="exp22-oc-warm-", dir=str(work_parent)) as wtd:
            profiles = load_model_profiles()
            prepare_isolated_home(
                ArmConfig(
                    name="opencode-vanilla",
                    description="Warm cache",
                    execution_mode="single",
                    agent="build",
                    model_ref="opencode-go/deepseek-v4.1-flash#high",
                    overrides=ArmOverrides(mode="vanilla"),
                ),
                profiles["openai-go"],
                Path(wtd) / "home",
                DOTFILES_REPO,
                staging_cache,
            )
    prepare_lock = threading.Lock()

    for base_task in tasks:
        task = dc_replace(base_task, timeout_sec=args.timeout_sec)
        pending = [a for a in arms if (task.task_id, a) not in done_keys]
        if not pending:
            print(f"[SKIP] {task.task_id} already completed", flush=True)
            continue
        print(f"\n=== EXP22 P0-2 {task.task_id} | pending={pending} ===", flush=True)

        def _run_one(arm_name: str) -> dict[str, Any]:
            with tempfile.TemporaryDirectory(
                prefix=f"exp22-{task.task_id[:10]}-{arm_name[:8]}-", dir=str(work_parent)
            ) as td:
                run_root = Path(td)
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                with prepare_lock:
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    if arm_name in {"ah-flash", "ah-flash-max"}:
                        effort = "max" if arm_name.endswith("-max") else "high"
                        ex, tr = run_rust_with_trace(
                            rust_bin=rust_bin,
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            model_spec=f"opencode-go/deepseek-v4.1-flash#{effort}",
                            model_key="opencode-go/deepseek-v4.1-flash",
                            arm_name=arm_name,
                            async_bash=True,
                            shadow_verify=False,
                            transport="auto",
                        )
                    elif arm_name in {"oc-flash", "oc-flash-max"}:
                        effort = "max" if arm_name.endswith("-max") else "high"
                        ex, tr = run_opencode_vanilla_with_trace(
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            model_spec=f"opencode-go/deepseek-v4.1-flash#{effort}",
                            model_key="opencode-go/deepseek-v4.1-flash",
                            staging_cache=staging_cache,
                        )
                    elif arm_name == "ah-gpt62":
                        ex, tr = run_rust_with_trace(
                            rust_bin=rust_bin,
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            model_spec="openai-codex/gpt-6.2-sol#medium",
                            model_key="openai-codex/gpt-6.2-sol",
                            arm_name=arm_name,
                            async_bash=True,
                            shadow_verify=False,
                            transport="auto",
                        )
                    elif arm_name == "codex-cli-vanilla":
                        ex, tr = run_codex_with_trace(
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                        )
                    else:
                        raise ValueError(f"Unknown arm: {arm_name}")
                    jr = adapter.score_patch_or_workspace(
                        task, ex["post_final_review_snapshot"], work_parent
                    )
                finally:
                    ws.cleanup()

            tpath = traces_dir / f"{task.task_id}__{arm_name}.trace.json"
            tpath.write_text(json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            lg = ex["ledger"]
            tb = tr["breakdown_sec"]
            rec = {
                "task_id": task.task_id,
                "dataset": "fullstack_v2",
                "arm": arm_name,
                "duration_sec": ex["duration_sec"],
                "returncode": ex["returncode"],
                "timed_out": ex["timed_out"],
                "stderr_tail": ex["stderr_tail"],
                "judge": {"passed": jr.passed, "details": jr.details, "output_tail": jr.output_tail[-600:]},
                "ledger": lg,
                "trace_summary": tb,
                "trace_file": str(tpath.relative_to(REPO_ROOT)),
            }
            print(
                f"  [{task.task_id} | {arm_name}] {'PASS' if jr.passed else 'FAIL'} "
                f"t={ex['duration_sec']:.1f}s steps={lg['parent_steps']} "
                f"peak={lg['parent_max_context_tokens']:,} cost=${lg['run_cost_usd']:.4f} "
                f"err={bool(ex['stderr_tail'].strip())}",
                flush=True,
            )
            return rec

        with ThreadPoolExecutor(max_workers=max(1, min(args.workers, len(pending)))) as pool:
            futs = [pool.submit(_run_one, a) for a in pending]
            for fut in as_completed(futs):
                rec = fut.result()
                records.append(rec)
                done_keys.add((rec["task_id"], rec["arm"]))
                write_summary(out_dir, records)

    write_summary(out_dir, records)
    print(f"\nDONE: {len(records)} total records -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
