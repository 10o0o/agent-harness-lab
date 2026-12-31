#!/usr/bin/env python3
"""Exp 14: `pi-lean v1.5` (`GPT-6.2 medium`) 7-Task Re-Benchmark vs `Codex CLI Vanilla (0.180.0)`.

Re-runs the exact 7 tasks from `exp13` (`Set A`: `live-authlib-802`, `live-a2a-443`, `tb-cython`,
`gh-ralph`; `Set B`: `Senior SWE-bench` `better-auth`, `prefect`, `gitea`) on `pi-lean v1.5`:
  - `bash-runner.mjs`: immediate `child.stdin.end()` EOF (eliminates 300s stdin-reader hangs) + `120s` default timeout
  - `apply_patch`: Pi-native OpenAI Lark Grammar (`constrainedSampling`) + implicit-hunk & 4-pass fuzzy matcher
  - `<pi_lean_rules>`: parallel batch inspection + minimal-diff/existing-signature preservation

Uses the exact same disk-safe cleanroom (`BENCH_CACHE_ROOT / "t"`), incremental `results.json`
checkpointing, per-task `model.patch` archiving, and immediate per-task Docker image cleanup as `exp13`.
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
import time
import traceback
from pathlib import Path
from typing import Any

ARCHIVE_DIR = Path(__file__).resolve().parent
BENCH_DIR = ARCHIVE_DIR.parent
for _p in (str(ARCHIVE_DIR), str(BENCH_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from adapters.base import BENCH_CACHE_ROOT
from adapters.senior_swebench import SeniorSweBenchAdapter
from core.ledger import load_price_sheet
from core.models import TaskInstance
from core.verdict import render_suite_report, summarize_results
from run_exp7_frontier_pi_lean import load_task
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp13_codex_vanilla_vs_pi_lean import MODEL_ID, SET_A_TASKS, SET_B_IDS
from run_opencode_vs_pi_lean import execute_pi_lean_on_task

PROVIDER = "openai-codex"
ARM_NAME = "pi-lean-v1.5-gpt62"


def write_exp14_outputs(out_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    records.sort(key=lambda r: (r["set_name"], r["short"]))
    (out_dir / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = summarize_results(records, arm_order=[ARM_NAME], baseline_arm=ARM_NAME)
    md = render_suite_report(
        summary,
        records,
        title="실험 14: `pi-lean v1.5` (`GPT-6.2 medium`) 7과제 재실측 (vs 순정 `Codex CLI Vanilla`)",
    )
    lines = [
        "",
        "## 상세 원장 (`pi-lean-v1.5-gpt62`, `gpt-6.2-sol` / `medium`)",
        "",
        "| 세트 | 과제 (`short`) | 당락 | 세부 통과 | 타임아웃 | 비용 | 시간 | 1턴 tok | 피크 컨텍스트 | 캐시 | 스텝 | 도구 호출 |",
        "| :--- | :--- | :---: | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for r in records:
        lg = r["ledger"]
        det = r["judge"].get("details") or {}
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        to_str = "TIMEOUT" if r["timed_out"] else "-"
        if r["dataset"] == "senior_swebench":
            prog = f"verify={det.get('tests_passed', 0)}/{det.get('tests_total', 0)}"
        elif r["dataset"] == "swebench_live":
            prog = f"f2p={det.get('fail_to_pass_passed', 0)}/{det.get('fail_to_pass_count', 0)}, p2p={det.get('pass_to_pass_passed', 0)}/{det.get('targeted_p2p_count', 0)}"
        else:
            prog = "PASS" if r["judge"]["passed"] else "FAIL"
        lines.append(
            f"| `{r['set_name']}` | `{r['short']}` | {ok} | `{prog}` | `{to_str}` | `${lg['run_cost_usd']:.4f}` | "
            f"`{r['duration_sec']:.1f}s` | `{lg['first_turn_input_tokens']:,}` | `{lg['parent_max_context_tokens']:,}` | "
            f"`{lg['cache_hit_pct']:.1f}%` | `{lg['parent_steps']}` | `{lg['tool_counts']}` |"
        )
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(md + "\n".join(lines) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 14: pi-lean v1.5 (GPT-6.2 medium) 7-task re-benchmark.")
    parser.add_argument(
        "--out-dir",
        default=str(BENCH_DIR / "results/exp14-pi-lean-v15-vs-codex-20261229"),
    )
    parser.add_argument("--sets", default="a,b", help="Comma-separated sets: a,b")
    parser.add_argument("--workers", type=int, default=4, help="Max concurrent tasks (default 4)")
    parser.add_argument("--docker-workers", type=int, default=3, help="Max concurrent Docker tasks (default 3)")
    parser.add_argument("--only", nargs="*", default=None, help="Optional subset of short names or task_ids")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    sets = [s.strip().lower() for s in args.sets.split(",") if s.strip()]
    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    adapters_cache: dict[str, Any] = {}

    jobs: list[tuple[str, Any, TaskInstance, str, int | None]] = []
    if "a" in sets:
        for ds, tid, short in SET_A_TASKS:
            ad, t = load_task(adapters_cache, ds, tid)
            jobs.append(("set_a_frontier4", ad, t, short, 720))
    if "b" in sets:
        ad_ssb = SeniorSweBenchAdapter()
        by_id = {t.task_id: t for t in ad_ssb.load_tasks(preset="quick")}
        for tid in SET_B_IDS:
            if tid in by_id:
                jobs.append(("set_b_senior3", ad_ssb, by_id[tid], tid, 720))

    if args.only:
        wanted = set(args.only)
        jobs = [j for j in jobs if j[3] in wanted or j[2].task_id in wanted]

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["task_id"]), str(r["arm"])) for r in records}
    write_lock = threading.Lock()
    docker_lock = threading.Lock()
    docker_sem = threading.Semaphore(max(1, args.docker_workers))

    def _run(job: tuple[str, Any, TaskInstance, str, int | None]) -> None:
        set_name, adapter, task, short, timeout_ov = job
        with write_lock:
            if (task.task_id, ARM_NAME) in done_keys:
                print(f"[SKIP] {short} / {ARM_NAME} already recorded", flush=True)
                return

        needs_docker = bool(getattr(adapter, "requires_docker", False))
        if needs_docker:
            docker_sem.acquire()
        t0 = time.monotonic()
        try:
            root_gb, tmp_gb = check_disk_headroom(min_root_gb=25.0, min_tmp_gb=4.0)
            print(f"[RUN] set={set_name} task={short} arm={ARM_NAME} (disk: /={root_gb}GB, /tmp={tmp_gb}GB)", flush=True)
            with tempfile.TemporaryDirectory(prefix=f"exp14-{short[:12]}-", dir=str(work_parent)) as tmp_run:
                run_root = Path(tmp_run)
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    eff_task = dc_replace(task, timeout_sec=timeout_ov) if (timeout_ov and timeout_ov > 0) else task
                    exec_res = execute_pi_lean_on_task(
                        task=eff_task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        provider=PROVIDER,
                        model_id=MODEL_ID,
                        thinking="medium",
                        vanilla=False,
                    )
                    verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
                finally:
                    ws.cleanup()

            patch_dir = out_dir / "patches"
            patch_dir.mkdir(parents=True, exist_ok=True)
            (patch_dir / f"{short}__{ARM_NAME}.patch").write_text(
                exec_res["post_final_review_snapshot"].patch_diff or "",
                encoding="utf-8",
            )
        finally:
            if needs_docker:
                with docker_lock:
                    if hasattr(adapter, "cleanup_image"):
                        adapter.cleanup_image(task)
                    elif task.dataset in ("swebench_live", "swebench_pro"):
                        img = str(task.metadata.get("docker_image") or "")
                        if img:
                            subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)
                docker_sem.release()
            r_after, t_after = check_disk_headroom(min_root_gb=5.0, min_tmp_gb=1.0)
            print(f"[CLEAN] {short} done (disk: /={r_after}GB, /tmp={t_after}GB)", flush=True)

        rec = {
            "status": "done",
            "rep": 1,
            "set_name": set_name,
            "short": short,
            "task_id": task.task_id,
            "dataset": task.dataset,
            "arm": ARM_NAME,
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
            merged[(task.task_id, ARM_NAME)] = rec
            records.clear()
            records.extend(merged.values())
            done_keys.add((task.task_id, ARM_NAME))
            write_exp14_outputs(out_dir, records)

        lg = rec["ledger"]
        det = verdict.details or {}
        prog = (
            f"verify={det.get('tests_passed', 0)}/{det.get('tests_total', 0)}"
            if task.dataset == "senior_swebench"
            else (
                f"f2p={det.get('fail_to_pass_passed', 0)}/{det.get('fail_to_pass_count', 0)}, p2p={det.get('pass_to_pass_passed', 0)}/{det.get('targeted_p2p_count', 0)}"
                if task.dataset == "swebench_live"
                else ("PASS" if verdict.passed else "FAIL")
            )
        )
        print(
            f"  -> [{set_name} / {short} / {ARM_NAME}] {'PASS' if verdict.passed else 'FAIL'} ({prog}) | "
            f"to={rec['timed_out']} | dur={rec['duration_sec']:.1f}s | cost=${lg['run_cost_usd']:.4f} | "
            f"1st={lg['first_turn_input_tokens']} | peak={lg['parent_max_context_tokens']} | "
            f"cache={lg['cache_hit_pct']:.1f}% | steps={lg['parent_steps']} | tools={lg['tool_counts']}",
            flush=True,
        )

    print(f"[exp14] Launching {len(jobs)} tasks on {ARM_NAME} (workers={args.workers}, docker_workers={args.docker_workers})", flush=True)
    t_all = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [pool.submit(_run, j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()

    subprocess.run(["docker", "builder", "prune", "-f", "--filter", "until=1h"], capture_output=True, check=False)
    print(f"[exp14] Finished {len(records)} records in {time.monotonic() - t_all:.1f}s -> {out_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
