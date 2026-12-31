#!/usr/bin/env python3
"""Exp 23: Rust Target Workload Mini-Validation (3 tasks x 3 arms = 9 runs, 100% deterministic Docker judge).

Reuses existing official adapters with zero new fixtures:
  1. `tbench`   / `polyglot-rust-c`          (Tier-3 Hard: blank-slate Rust+C FFI/polyglot build & cleanup)
  2. `polyglot` / `rust__doubly-linked-list` (unsafe pointer/ownership cursor invariants, `cargo test -- --include-ignored`)
  3. `polyglot` / `rust__react`              (callback closure lifetimes & reactive dependency graph propagation)

Compares 3 single-agent arms concurrently per task (`--workers 3`) inside identical `bwrap` cleanrooms:
  - `ah-flash`:          Rust `ah` (`opencode-go/deepseek-v4.1-flash#high`, `async_bash=true`, `shadow_verify=false`)
  - `ah-gpt62`:          Rust `ah` (`openai-codex/gpt-6.2-sol#medium`, `async_bash=true`, `shadow_verify=false`)
  - `codex-cli-vanilla`: Stock `Codex CLI 0.180.0` (`gpt-6.2-sol#medium`, overlap-aware breakdown)

Cleans ONLY the two benchmark images built for this run (`agent-bench-tbench-polyglot-rust-c:latest`
and `agent-bench-polyglot-rust:latest`) immediately after their tasks finish (never global prune).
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

from adapters import get_adapter
from adapters.base import BENCH_CACHE_ROOT
from adapters.polyglot import _ensure_language_image
from core.ledger import load_price_sheet
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp15_interleaved_latency_audit import run_codex_with_trace
from run_exp18_rust_harness_vs_pi_and_codex import DEFAULT_RUST_BIN, run_rust_with_trace

TASK_SPECS: tuple[tuple[str, str, str], ...] = (
    ("tb-polyglot-rust-c", "tbench", "polyglot-rust-c"),
    ("pg-rust-dll", "polyglot", "rust__doubly-linked-list"),
    ("pg-rust-react", "polyglot", "rust__react"),
)
DEFAULT_ARMS = ("ah-flash", "ah-gpt62", "codex-cli-vanilla")


def remove_single_image(tag: str) -> None:
    try:
        subprocess.run(["docker", "rmi", "-f", tag], capture_output=True, check=False)
    except Exception:
        pass


def write_summary(out_dir: Path, records: list[dict[str, Any]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 실험 23: Rust 타깃 워크로드 미니 검증 (`ah-flash` · `ah-gpt62` · `codex-cli-vanilla`, 9런)",
        "",
        "| 과제 | 출처 | 비교군 | 당락 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | `tok/s` | Async | 비용 |",
        "| :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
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
            f"| `{r['short']}` | `{r['dataset']}` | `{r['arm']}` | {ok} | `{r['duration_sec']:.1f}s` | "
            f"`{llm_s:.1f}s` | `{float(tb.get('tools_total', 0.0)):.1f}s` | `{ovh:.2f}s` | "
            f"`{lg['parent_steps']}` | `{lg['parent_max_context_tokens']:,}` | `{tps:.1f}` | "
            f"`{tb.get('async_detached_count', 0)}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 23: Rust target workload mini-validation (9 runs).")
    parser.add_argument("--rust-bin", default=str(DEFAULT_RUST_BIN))
    parser.add_argument("--arms", default=",".join(DEFAULT_ARMS))
    parser.add_argument("--tasks", default="")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--timeout-sec", type=int, default=720)
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp23-rust-target-validation"))
    args = parser.parse_args(argv)

    rust_bin = Path(args.rust_bin).resolve()
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    if any(a.startswith("ah-") for a in arms) and not rust_bin.is_file():
        print(f"Rust binary not found at {rust_bin}", file=sys.stderr)
        return 2

    specs = TASK_SPECS
    if args.tasks.strip():
        wanted = {t.strip() for t in args.tasks.split(",") if t.strip()}
        specs = tuple(s for s in TASK_SPECS if s[0] in wanted or s[2] in wanted)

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

    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    prepare_lock = threading.Lock()
    adapters = {
        "tbench": get_adapter("tbench"),
        "polyglot": get_adapter("polyglot"),
    }
    tb_index = {t.task_id: t for t in adapters["tbench"].load_tasks(preset="full")}
    pg_index = {
        t.task_id: t
        for t in adapters["polyglot"].load_tasks(
            preset="full", task_ids=["rust__doubly-linked-list", "rust__react"]
        )
    }

    polyglot_image_used = False
    try:
        for short, ds, tid in specs:
            pending = [a for a in arms if (short, a) not in done_keys]
            if not pending:
                print(f"[SKIP] {short} already completed", flush=True)
                continue

            check_disk_headroom(min_root_gb=25.0, min_tmp_gb=4.0)
            adapter = adapters[ds]
            base_task = tb_index[tid] if ds == "tbench" else pg_index[tid]
            task = dc_replace(base_task, timeout_sec=args.timeout_sec)

            if ds == "polyglot" and not polyglot_image_used:
                print("[PREWARM] Ensuring agent-bench-polyglot-rust:latest image...", flush=True)
                _ensure_language_image("rust")
                polyglot_image_used = True

            print(f"\n=== EXP23 {short} ({ds}/{tid}) | pending={pending} ===", flush=True)

            def _run_one(arm_name: str) -> dict[str, Any]:
                with tempfile.TemporaryDirectory(
                    prefix=f"exp23-{short[:10]}-{arm_name[:8]}-", dir=str(work_parent)
                ) as td:
                    run_root = Path(td)
                    trial_home = run_root / "home"
                    trial_home.mkdir(parents=True, exist_ok=True)
                    with prepare_lock:
                        ws = adapter.prepare_workspace(task, run_root, trial_home)
                    try:
                        if arm_name == "ah-flash":
                            ex, tr = run_rust_with_trace(
                                rust_bin=rust_bin,
                                task=task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                                model_spec="opencode-go/deepseek-v4.1-flash#high",
                                model_key="opencode-go/deepseek-v4.1-flash",
                                arm_name=arm_name,
                                async_bash=True,
                                shadow_verify=False,
                                transport="auto",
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

                tpath = traces_dir / f"{short}__{arm_name}.trace.json"
                tpath.write_text(json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                lg = ex["ledger"]
                tb = tr["breakdown_sec"]
                rec = {
                    "short": short,
                    "dataset": ds,
                    "task_id": tid,
                    "arm": arm_name,
                    "duration_sec": ex["duration_sec"],
                    "returncode": ex["returncode"],
                    "timed_out": ex["timed_out"],
                    "stderr_tail": ex["stderr_tail"],
                    "judge": {
                        "passed": jr.passed,
                        "details": jr.details,
                        "output_tail": (jr.output_tail or "")[-600:],
                    },
                    "ledger": lg,
                    "trace_summary": tb,
                    "trace_file": str(tpath.relative_to(REPO_ROOT)),
                }
                print(
                    f"  [{short} | {arm_name}] {'PASS' if jr.passed else 'FAIL'} "
                    f"t={ex['duration_sec']:.1f}s steps={lg['parent_steps']} "
                    f"peak={lg['parent_max_context_tokens']:,} async={tb.get('async_detached_count', 0)} "
                    f"cost=${lg['run_cost_usd']:.4f} err={bool(ex['stderr_tail'].strip())}",
                    flush=True,
                )
                return rec

            try:
                with ThreadPoolExecutor(max_workers=max(1, min(args.workers, len(pending)))) as pool:
                    futs = [pool.submit(_run_one, a) for a in pending]
                    for fut in as_completed(futs):
                        rec = fut.result()
                        records.append(rec)
                        done_keys.add((rec["short"], rec["arm"]))
                        write_summary(out_dir, records)
            finally:
                if ds == "tbench":
                    remove_single_image("agent-bench-tbench-polyglot-rust-c:latest")
    finally:
        if polyglot_image_used:
            remove_single_image("agent-bench-polyglot-rust:latest")

    write_summary(out_dir, records)
    print(f"\nDONE: {len(records)} total records -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
