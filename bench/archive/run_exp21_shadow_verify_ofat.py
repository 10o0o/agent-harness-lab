#!/usr/bin/env python3
"""Exp 21: ShadowVerifier Single-Factor OFAT A/B (`shadow-off` vs `shadow-on` / `shadow-v2-on`).

Holds `async_bash=True` constant and isolates `ShadowVerifier` across heavy-test TDD workloads:
  - Flash (`opencode-go/deepseek-v4.1-flash#high`): `gh-ralph`, `gh-plugin`, `live-a2a-443`, `live-authlib-802`
  - Frontier (`openai-codex/gpt-6.2-sol#medium`): `gh-ralph`, `live-authlib-802`

Measures exact `shadow_launches`, `shadow_coalesced_count` (hit/launch ratio), wall-clock time,
tool wait time, step count, pass rate, and cost (`$0` extra token invariant).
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
from core.ledger import load_price_sheet
from core.models import TaskInstance
from run_exp7_frontier_pi_lean import load_task
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp18_rust_harness_vs_pi_and_codex import DEFAULT_RUST_BIN, run_rust_with_trace

TASK_REGISTRY: dict[str, tuple[str, str]] = {
    "gh-ralph": ("git_history", "large-ralph-ignored-exclude"),
    "gh-plugin": ("git_history", "large-plugin-dir-packaging"),
    "live-a2a-443": ("swebench_live", "a2aproject__a2a-python-443"),
    "live-authlib-802": ("swebench_live", "authlib__authlib-802"),
}

MODEL_PROFILES: dict[str, tuple[str, str]] = {
    "flash": ("opencode-go/deepseek-v4.1-flash#high", "opencode-go/deepseek-v4.1-flash"),
    "gpt62": ("openai-codex/gpt-6.2-sol#medium", "openai-codex/gpt-6.2-sol"),
}

STAGE1_PLAN: list[tuple[str, str, list[str]]] = [
    ("flash", "gh-ralph", ["shadow-off", "shadow-on"]),
    ("flash", "gh-plugin", ["shadow-off", "shadow-on"]),
    ("flash", "live-a2a-443", ["shadow-off", "shadow-on"]),
    ("flash", "live-authlib-802", ["shadow-off", "shadow-on"]),
    ("gpt62", "gh-ralph", ["shadow-off", "shadow-on"]),
    ("gpt62", "live-authlib-802", ["shadow-off", "shadow-on"]),
]

STAGE2_PLAN: list[tuple[str, str, list[str]]] = [
    ("flash", "gh-ralph", ["shadow-v2-on"]),
    ("flash", "gh-plugin", ["shadow-v2-on"]),
    ("flash", "live-a2a-443", ["shadow-v2-on"]),
    ("flash", "live-authlib-802", ["shadow-v2-on"]),
    ("gpt62", "gh-ralph", ["shadow-v2-on"]),
    ("gpt62", "live-authlib-802", ["shadow-v2-on"]),
]


def cleanup_task_image(dataset: str, adapter: Any, task: TaskInstance) -> None:
    try:
        if hasattr(adapter, "cleanup_image"):
            adapter.cleanup_image(task)
            return
        if dataset == "swebench_live":
            img = str(task.metadata.get("docker_image") or "")
            if img:
                subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)
    except Exception:
        pass


def write_summary(out_dir: Path, records: list[dict[str, Any]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 실험 21: `ShadowVerifier` 단일 변인 OFAT A/B (`async_bash=true` 고정)",
        "",
        "| 모델 | 과제 | 출처 | 비교군 | 당락 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | Shadow발사 | Shadow합류 | Async | 비용 |",
        "| :--- | :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in records:
        lg = r["ledger"]
        tb = r["trace_summary"]
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r.get("timed_out") else "FAIL")
        lines.append(
            f"| `{r['model_tag']}` | `{r['short']}` | `{r['dataset']}` | `{r['arm']}` | {ok} | "
            f"`{r['duration_sec']:.1f}s` | `{tb.get('llm_total', 0.0):.1f}s` | "
            f"`{tb.get('tools_total', 0.0):.1f}s` | `{tb.get('startup_gaps_shutdown', 0.0):.2f}s` | "
            f"`{lg['parent_steps']}` | `{tb.get('shadow_launches', 0)}` | "
            f"`{tb.get('shadow_coalesced_count', 0)}` | `{tb.get('async_detached_count', 0)}` | "
            f"`${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 21: ShadowVerifier OFAT A/B.")
    parser.add_argument("--rust-bin", default=str(DEFAULT_RUST_BIN))
    parser.add_argument("--stage", choices=("stage1", "stage2"), default="stage1")
    parser.add_argument("--tasks", default="")
    parser.add_argument("--models", default="")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--timeout-sec", type=int, default=600)
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp21-shadow-verify-ofat"))
    args = parser.parse_args(argv)

    rust_bin = Path(args.rust_bin).resolve()
    if not rust_bin.is_file():
        print(f"Rust binary not found at {rust_bin}", file=sys.stderr)
        return 2

    plan = STAGE1_PLAN if args.stage == "stage1" else STAGE2_PLAN
    task_filter = {x.strip() for x in args.tasks.split(",") if x.strip()}
    model_filter = {x.strip() for x in args.models.split(",") if x.strip()}

    out_dir = Path(args.out_dir).resolve()
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    price_sheet = load_price_sheet(BENCH_DIR / "price_sheet.json")

    results_path = out_dir / "results.json"
    records: list[dict[str, Any]] = []
    done_keys: set[tuple[str, str, str]] = set()
    if results_path.is_file():
        try:
            existing = json.loads(results_path.read_text(encoding="utf-8"))
            if isinstance(existing, list):
                records = existing
                done_keys = {
                    (str(r.get("model_tag")), str(r.get("short")), str(r.get("arm")))
                    for r in records
                }
        except Exception:
            pass

    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    prepare_lock = threading.Lock()
    adapters_cache: dict[str, Any] = {}

    # Group tasks so swebench_live images are pulled once per task_id even across models.
    grouped: dict[str, list[tuple[str, str]]] = {}
    for mtag, short, arms in plan:
        if task_filter and short not in task_filter:
            continue
        if model_filter and mtag not in model_filter:
            continue
        for arm in arms:
            if (mtag, short, arm) not in done_keys:
                grouped.setdefault(short, []).append((mtag, arm))

    for short, pairs in grouped.items():
        check_disk_headroom(min_root_gb=25.0, min_tmp_gb=4.0)
        ds, tid = TASK_REGISTRY[short]
        print(f"\n=== EXP21 TASK {short} ({ds}) | pending={pairs} ===", flush=True)
        adapter, base_task = load_task(adapters_cache, ds, tid)
        task = dc_replace(base_task, timeout_sec=args.timeout_sec)

        def _run_one(mtag: str, arm_name: str) -> dict[str, Any]:
            model_spec, model_key = MODEL_PROFILES[mtag]
            shadow_on = arm_name != "shadow-off"
            with tempfile.TemporaryDirectory(
                prefix=f"exp21-{short[:8]}-{mtag}-{arm_name[:8]}-", dir=str(work_parent)
            ) as td:
                run_root = Path(td)
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                with prepare_lock:
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    ex, tr = run_rust_with_trace(
                        rust_bin=rust_bin,
                        task=task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        model_spec=model_spec,
                        model_key=model_key,
                        arm_name=arm_name,
                        async_bash=True,
                        shadow_verify=shadow_on,
                        transport="auto",
                    )
                    jr = adapter.score_patch_or_workspace(
                        task, ex["post_final_review_snapshot"], work_parent
                    )
                finally:
                    ws.cleanup()

            tpath = traces_dir / f"{mtag}__{short}__{arm_name}.trace.json"
            tpath.write_text(json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            lg = ex["ledger"]
            tb = tr["breakdown_sec"]
            rec = {
                "stage": args.stage,
                "model_tag": mtag,
                "model_key": model_key,
                "short": short,
                "dataset": ds,
                "task_id": task.task_id,
                "arm": arm_name,
                "duration_sec": ex["duration_sec"],
                "returncode": ex["returncode"],
                "timed_out": ex["timed_out"],
                "stderr_tail": ex["stderr_tail"],
                "judge": {"passed": jr.passed, "details": jr.details},
                "ledger": lg,
                "trace_summary": tb,
                "trace_file": str(tpath.relative_to(REPO_ROOT)),
            }
            print(
                f"  [{mtag} | {short} | {arm_name}] {'PASS' if jr.passed else 'FAIL'} "
                f"t={ex['duration_sec']:.1f}s llm={tb.get('llm_total', 0):.1f}s "
                f"tool={tb.get('tools_total', 0):.1f}s steps={lg['parent_steps']} "
                f"sh_launch={tb.get('shadow_launches', 0)} sh_hit={tb.get('shadow_coalesced_count', 0)} "
                f"async={tb.get('async_detached_count', 0)} cost=${lg['run_cost_usd']:.4f} "
                f"err={bool(ex['stderr_tail'].strip())}",
                flush=True,
            )
            return rec

        try:
            # Run per-model pairs sequentially or concurrently up to --workers.
            with ThreadPoolExecutor(max_workers=max(1, min(args.workers, len(pairs)))) as pool:
                futs = [pool.submit(_run_one, m, a) for m, a in pairs]
                for fut in as_completed(futs):
                    rec = fut.result()
                    records.append(rec)
                    done_keys.add((rec["model_tag"], rec["short"], rec["arm"]))
                    write_summary(out_dir, records)
        finally:
            if ds == "swebench_live":
                cleanup_task_image(ds, adapter, task)

    write_summary(out_dir, records)
    print(f"\nDONE: {len(records)} total records -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
