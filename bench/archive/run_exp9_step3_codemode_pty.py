#!/usr/bin/env python3
"""Step 3 Benchmark (`exp9`): Rust Harness Remaining 2 High-Leverage Mechanisms A/B on `pi-lean v1.4`.

Runs single-variable A/B on the exact 8 matched live tasks (`opencode-go/deepseek-v4.1-flash#high`)
on top of unified 4-tool `pi-lean v1.4` (`read`, `bash`, `grep`, `apply_patch` + dedup-read + pass-quiet):
  - 3A (`pi-lean-v1.4-codemode`): Enables Pi's built-in `builtin:codemode` (Script Mode / PTC).
  - 3B (`pi-lean-v1.4-persistent-bash`): Enables stateful `PersistentBashSession` (`PI_LEAN_PERSISTENT_BASH=1`).
Baseline on identical unified 4-tool `apply_patch` is already recorded in `exp8` (`pi-lean-v1.3-flash-apply-patch`).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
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
from core.models import TaskInstance
from core.verdict import render_suite_report, summarize_results
from run_exp7_frontier_pi_lean import load_task
from run_opencode_vs_pi_lean import MATCHED_8_TASKS, execute_pi_lean_on_task

ARM_ORDER = ("pi-lean-v1.4-codemode", "pi-lean-v1.4-persistent-bash")


def write_exp9_outputs(out_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    order_arm = {a: i for i, a in enumerate(ARM_ORDER)}
    order_short = {s: i for i, (_, _, s) in enumerate(MATCHED_8_TASKS)}
    records.sort(key=lambda r: (order_arm.get(r["arm"], 99), order_short.get(r["short"], 99)))
    (out_dir / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    seen_arms = [a for a in ARM_ORDER if any(r["arm"] == a for r in records)]
    summary = summarize_results(records, arm_order=seen_arms, baseline_arm=seen_arms[0] if seen_arms else None)
    md = render_suite_report(summary, records, title="실험 9 (3단계): Rust 하네스 잔여 2대 부품 (`codemode` Script Mode & `영속 셸`) 단일 변인 A/B")
    lines = [
        "",
        "## 3. 비교군 · 과제별 상세 원장",
        "",
        "| 비교군 (`arm`) | 과제 (`short`) | 당락 | 비용 | 시간 | 1턴 tok | 캐시 | 추론 tok | 도구 호출 |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for r in records:
        lg = r["ledger"]
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        lines.append(
            f"| `{r['arm']}` | `{r['short']}` | {ok} | `${lg['run_cost_usd']:.4f}` | `{r['duration_sec']:.1f}s` | "
            f"`{lg['first_turn_input_tokens']:,}` | `{lg['cache_hit_pct']:.1f}%` | `{lg['tokens']['reasoning']:,}` | `{lg['tool_counts']}` |"
        )
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(md + "\n".join(lines) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 9 (Step 3): codemode & persistent-bash A/B on pi-lean v1.4")
    parser.add_argument(
        "--out-dir",
        default=str(BENCH_DIR / "results/exp9-step3-codemode-and-persistent-bash-20261229"),
    )
    parser.add_argument("--stages", default="3a,3b", help="Comma-separated stages: 3a,3b")
    parser.add_argument("--workers", type=int, default=4, help="Parallel workers (default 4 to avoid provider 429)")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    stages = [s.strip().lower() for s in args.stages.split(",") if s.strip()]
    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    adapters_cache: dict[str, Any] = {}

    jobs: list[tuple[str, bool, dict[str, str], Any, TaskInstance, str]] = []
    if "3a" in stages:
        for ds, tid, short in MATCHED_8_TASKS:
            ad, t = load_task(adapters_cache, ds, tid)
            jobs.append(("pi-lean-v1.4-codemode", True, {"PI_LEAN_PERSISTENT_BASH": "0"}, ad, t, short))
    if "3b" in stages:
        for ds, tid, short in MATCHED_8_TASKS:
            ad, t = load_task(adapters_cache, ds, tid)
            jobs.append(("pi-lean-v1.4-persistent-bash", False, {"PI_LEAN_PERSISTENT_BASH": "1"}, ad, t, short))

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["task_id"]), str(r["arm"])) for r in records}
    write_lock = threading.Lock()
    docker_images_to_clean: set[str] = set()

    def _run(job: tuple[str, bool, dict[str, str], Any, TaskInstance, str]) -> None:
        arm, use_codemode, env_ov, adapter, task, short = job
        with write_lock:
            if (task.task_id, arm) in done_keys:
                print(f"[SKIP] {short} / {arm} already recorded", flush=True)
                return

        print(f"[RUN] task={short} ({task.dataset}) arm={arm}", flush=True)
        t0 = time.monotonic()
        with tempfile.TemporaryDirectory(prefix=f"exp9-{short}-{arm[-4:]}-", dir=str(work_parent)) as tmp_run:
            run_root = Path(tmp_run)
            trial_home = run_root / "home"
            trial_home.mkdir(parents=True, exist_ok=True)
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
                    extra_env=env_ov,
                    enable_codemode=use_codemode,
                )
                verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
            finally:
                ws.cleanup()

        if task.dataset in ("swebench_live", "swebench_pro"):
            img = str(task.metadata.get("docker_image") or "")
            if img:
                with write_lock:
                    docker_images_to_clean.add(img)

        rec = {
            "status": "done",
            "rep": 1,
            "short": short,
            "task_id": task.task_id,
            "dataset": task.dataset,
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
            merged[(task.task_id, arm)] = rec
            records.clear()
            records.extend(merged.values())
            done_keys.add((task.task_id, arm))
            write_exp9_outputs(out_dir, records)

        lg = rec["ledger"]
        q_suffix = f" | QUOTA_ERR={lg['quota_errors']}" if lg.get("quota_errors") else ""
        print(
            f"  -> [{short} / {arm}] {'PASS' if verdict.passed else 'FAIL'} | dur={rec['duration_sec']:.1f}s | "
            f"cost=${lg['run_cost_usd']:.4f} | 1st_tok={lg['first_turn_input_tokens']} | cache={lg['cache_hit_pct']:.1f}% | "
            f"reas={lg['tokens']['reasoning']} | tools={lg['tool_counts']}{q_suffix}",
            flush=True,
        )

    workers = max(1, min(len(jobs), int(args.workers or 1)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run, j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()

    for img in sorted(docker_images_to_clean):
        subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)

    summary = write_exp9_outputs(out_dir, records)
    print("\n=== EXP 9 (STEP 3) COMPLETE ===", flush=True)
    print((out_dir / "summary.md").read_text(encoding="utf-8"), flush=True)
    return 0 if summary.get("valid_runs", 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
