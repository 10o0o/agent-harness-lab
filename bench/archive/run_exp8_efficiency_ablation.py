#!/usr/bin/env python3
"""Exp 8: Pre-Step-3 Efficiency & Model-Affinity Ablation Matrix (`pi-lean v1.3`).

Locked `/grill-me` balanced matrix:
  - 8A (`pi-lean-v1.3-core`, Flash 8 tasks): Lever A (Pass-Quiet exit=0 test slice + Read `42\\t` tab
    format + final full-module regression line) vs `pi-lean-v1.2`.
  - 8B (`pi-lean-v1.3-dedup-read`, Flash 4 read-heavy tasks): Isolated Lever C (`PI_LEAN_DEDUP_READ=1`)
    on `gh-plugin`, `gh-ralph`, `live-a2a-443`, `live-authlib-802`.
  - 8C (`pi-lean-v1.3-codex-patch-med`, Codex GPT-6.2 medium 4 tasks): Lever A + Lever B (4-tool
    auto-swap `edit`+`write` -> `apply_patch`) on `gh-ralph`, `live-a2a-443`, `live-authlib-802`,
    `tb-cython`, directly comparing against `exp7` `pi-lean-v1.2-gpt62-solo` & `OpenCode frontier-S0`.
  - 8D (`pi-lean-v1.3-codex-patch-high`, Codex GPT-6.2 high targeted): Lever D calibration ONLY on
    specific tasks (`--shorts ...`, e.g. 1-2 tasks that failed in 8C).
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
from run_exp7_frontier_pi_lean import PART_A_TASKS, load_task
from run_opencode_vs_pi_lean import MATCHED_8_TASKS, execute_pi_lean_on_task

DEDUP_4_SHORTS = ("gh-plugin", "gh-ralph", "live-a2a-443", "live-authlib-802")
ARM_ORDER = (
    "pi-lean-v1.3-core",
    "pi-lean-v1.3-dedup-read",
    "pi-lean-v1.3-flash-apply-patch",
    "pi-lean-v1.3-codex-patch-med",
    "pi-lean-v1.3-codex-patch-high",
)


def write_exp8_outputs(out_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    order_arm = {a: i for i, a in enumerate(ARM_ORDER)}
    order_short = {s: i for i, (_, _, s) in enumerate(MATCHED_8_TASKS)}
    records.sort(key=lambda r: (order_arm.get(r["arm"], 99), order_short.get(r["short"], 99)))
    (out_dir / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    seen_arms = [a for a in ARM_ORDER if any(r["arm"] == a for r in records)]
    summary = summarize_results(records, arm_order=seen_arms, baseline_arm=seen_arms[0] if seen_arms else None)
    md = render_suite_report(summary, records, title="실험 8 (`pi-lean v1.3`): I/O 다이어트 · Codex `apply_patch` 스왑 · 중복 Read · 추론 강도 분해 검증")
    lines = [
        "",
        "## 3. 비교군 · 과제별 상세 원장",
        "",
        "| 비교군 (`arm`) | 과제 (`short`) | 당락 | 비용 | 시간 | 1턴 tok | 캐시 | 추론 tok | 최종검증 | 도구 호출 |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | :---: | :--- |",
    ]
    for r in records:
        lg = r["ledger"]
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        lines.append(
            f"| `{r['arm']}` | `{r['short']}` | {ok} | `${lg['run_cost_usd']:.4f}` | `{r['duration_sec']:.1f}s` | "
            f"`{lg['first_turn_input_tokens']:,}` | `{lg['cache_hit_pct']:.1f}%` | `{lg['tokens']['reasoning']:,}` | "
            f"`{lg['verify_calls_after_last_edit']}` | `{lg['tool_counts']}` |"
        )
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(md + "\n".join(lines) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 8: pi-lean v1.3 Efficiency & Model-Affinity Ablation")
    parser.add_argument(
        "--out-dir",
        default=str(BENCH_DIR / "results/exp8-v13-efficiency-and-codex-patch-20261229"),
    )
    parser.add_argument(
        "--stages",
        required=True,
        help="Comma-separated stages to run: 8a,8b,8c,8d",
    )
    parser.add_argument("--shorts", default=None, help="Optional comma-separated short task filter (required/recommended for 8d)")
    parser.add_argument("--workers", type=int, default=8, help="Parallel workers (default 8)")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    stages = [s.strip().lower() for s in args.stages.split(",") if s.strip()]
    short_filter = {s.strip() for s in args.shorts.split(",") if s.strip()} if args.shorts else None

    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    adapters_cache: dict[str, Any] = {}

    # (arm_name, provider, model_id, thinking, extra_env, adapter, task, short)
    jobs: list[tuple[str, str, str, str, dict[str, str], Any, TaskInstance, str]] = []

    def _add(arm: str, prov: str, mid: str, think: str, env_ov: dict[str, str], task_list: Any) -> None:
        for ds, tid, short in task_list:
            if short_filter and short not in short_filter:
                continue
            ad, t = load_task(adapters_cache, ds, tid)
            jobs.append((arm, prov, mid, think, env_ov, ad, t, short))

    if "8a" in stages:
        _add("pi-lean-v1.3-core", "opencode-go", "deepseek-v4.1-flash", "high", {"PI_LEAN_DEDUP_READ": "0"}, MATCHED_8_TASKS)
    if "8b" in stages:
        subset = [it for it in MATCHED_8_TASKS if it[2] in DEDUP_4_SHORTS]
        _add("pi-lean-v1.3-dedup-read", "opencode-go", "deepseek-v4.1-flash", "high", {"PI_LEAN_DEDUP_READ": "1"}, subset)
    if "8c" in stages:
        _add("pi-lean-v1.3-codex-patch-med", "openai-codex", "gpt-6.2-sol", "medium", {"PI_LEAN_DEDUP_READ": "0"}, PART_A_TASKS)
    if "8d" in stages:
        _add("pi-lean-v1.3-codex-patch-high", "openai-codex", "gpt-6.2-sol", "high", {"PI_LEAN_DEDUP_READ": "0"}, PART_A_TASKS)
    if "8e" in stages:
        _add(
            "pi-lean-v1.3-flash-apply-patch",
            "opencode-go",
            "deepseek-v4.1-flash",
            "high",
            {"PI_LEAN_DEDUP_READ": "1", "PI_LEAN_FORCE_APPLY_PATCH": "1"},
            MATCHED_8_TASKS,
        )

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["task_id"]), str(r["arm"])) for r in records}
    write_lock = threading.Lock()
    docker_images_to_clean: set[str] = set()

    def _run(job: tuple[str, str, str, str, dict[str, str], Any, TaskInstance, str]) -> None:
        arm, prov, mid, think, env_ov, adapter, task, short = job
        with write_lock:
            if (task.task_id, arm) in done_keys:
                print(f"[SKIP] {short} / {arm} already recorded", flush=True)
                return

        print(f"[RUN] task={short} ({task.dataset}) arm={arm} model={prov}/{mid}#{think}", flush=True)
        t0 = time.monotonic()
        with tempfile.TemporaryDirectory(prefix=f"exp8-{short}-{arm[-4:]}-", dir=str(work_parent)) as tmp_run:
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
                    provider=prov,
                    model_id=mid,
                    thinking=think,
                    vanilla=False,
                    extra_env=env_ov,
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
            "model_ref": f"{prov}/{mid}#{think}",
            "duration_sec": exec_res["duration_sec"],
            "wall_total_sec": round(time.monotonic() - t0, 3),
            "returncode": exec_res["returncode"],
            "timed_out": exec_res["timed_out"],
            "changed_files": list(exec_res["post_final_review_snapshot"].changed_files),
            "judge": verdict.to_dict(),
            "ledger": exec_res["ledger"],
        }
        with write_lock:
            if res_file.is_file():
                disk_recs = json.loads(res_file.read_text(encoding="utf-8"))
                merged = {(str(r["task_id"]), str(r["arm"])): r for r in disk_recs}
            else:
                merged = {}
            for r in records:
                merged[(str(r["task_id"]), str(r["arm"]))] = r
            merged[(task.task_id, arm)] = rec
            records.clear()
            records.extend(merged.values())
            done_keys.add((task.task_id, arm))
            write_exp8_outputs(out_dir, records)

        lg = rec["ledger"]
        print(
            f"  -> [{short} / {arm}] {'PASS' if verdict.passed else 'FAIL'} | dur={rec['duration_sec']:.1f}s | "
            f"cost=${lg['run_cost_usd']:.4f} | 1st_tok={lg['first_turn_input_tokens']} | cache={lg['cache_hit_pct']:.1f}% | "
            f"reas={lg['tokens']['reasoning']} | ver={lg['verify_calls_after_last_edit']} | tools={lg['tool_counts']}",
            flush=True,
        )

    workers = max(1, min(len(jobs), int(args.workers or 1)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run, j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()

    for img in sorted(docker_images_to_clean):
        subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)

    summary = write_exp8_outputs(out_dir, records)
    print("\n=== EXP 8 STAGE COMPLETE ===", flush=True)
    print((out_dir / "summary.md").read_text(encoding="utf-8"), flush=True)
    return 0 if summary.get("valid_runs", 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
