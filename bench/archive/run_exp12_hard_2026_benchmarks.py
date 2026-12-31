#!/usr/bin/env python3
"""Exp 12: Latest Hard 2026 External Benchmarks (`SWE-EVO` + `Senior SWE-bench`) with Disk-Safe Parallelism.

Runs BOTH latest genuinely hard external benchmarks with strict disk-space guardrails:
  - Track A (`swe_evo`, 4 multi-file evolution tasks x 2 arms = 8 runs):
      `pi-lean-v1.4` vs `pi-vanilla` on `opencode-go/deepseek-v4.1-flash#high`.
  - Track B (`senior_swebench`, 3 real Python/TS/Go production repos x 2 arms = 6 runs):
      `pi-lean-v1.4-flash` (`deepseek-v4.1-flash#high`) vs `pi-lean-v1.4-gpt62` (`openai-codex/gpt-6.2-sol#medium`).

Disk Safety Protocol:
  1. Checks `>= 25 GB` free on `/` and `>= 4 GB` free on `/tmp` before every task pull/build.
  2. Runs at most `--task-workers 2` tasks concurrently; inside each task, BOTH arms share ONE Docker image
     and execute in parallel (2 tasks x 2 arms = 4 concurrent agent runs).
  3. Immediately calls `docker rmi -f` + build-cache prune in `finally:` right after BOTH arms of a task finish,
     keeping peak Docker disk footprint bounded to <= 2 task images (~4-8 GB) without touching user containers.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import shutil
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
from adapters.senior_swebench import SeniorSweBenchAdapter
from adapters.swe_evo import SweEvoAdapter
from core.ledger import load_price_sheet
from core.models import TaskInstance
from core.verdict import render_suite_report, summarize_results
from run_opencode_vs_pi_lean import execute_pi_lean_on_task

ARM_ORDER = (
    "pi-vanilla",
    "pi-lean-v1.4",
    "pi-lean-v1.4-flash",
    "pi-lean-v1.4-gpt62",
)


def check_disk_headroom(min_root_gb: float = 25.0, min_tmp_gb: float = 4.0) -> tuple[float, float]:
    root_free = shutil.disk_usage("/").free / (1024 ** 3)
    tmp_free = shutil.disk_usage("/tmp").free / (1024 ** 3)
    if root_free < min_root_gb:
        raise RuntimeError(f"Disk guard triggered: / has only {root_free:.1f} GB free (< {min_root_gb:.1f} GB)")
    if tmp_free < min_tmp_gb:
        raise RuntimeError(f"Disk guard triggered: /tmp has only {tmp_free:.1f} GB free (< {min_tmp_gb:.1f} GB)")
    return round(root_free, 1), round(tmp_free, 1)


def write_exp12_outputs(out_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    order_arm = {a: i for i, a in enumerate(ARM_ORDER)}
    records.sort(key=lambda r: (r["dataset"], order_arm.get(r["arm"], 99), r["task_id"]))
    (out_dir / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    seen_arms = [a for a in ARM_ORDER if any(r["arm"] == a for r in records)]
    summary_all = summarize_results(records, arm_order=seen_arms, baseline_arm=seen_arms[0] if seen_arms else None)
    md = render_suite_report(summary_all, records, title="실험 12: 2026 고난도 외부 벤치 (`SWE-EVO` + `Senior SWE-bench`) 실측 결산")

    for ds, title, a0, a1 in (
        ("swe_evo", "Track A — `SWE-EVO` (9–23파일 다중 파일 진화): `Pi Vanilla` vs `pi-lean v1.4`", "pi-vanilla", "pi-lean-v1.4"),
        ("senior_swebench", "Track B — `Senior SWE-bench` (Py/TS/Go 대형 모호 지시): `Flash` vs `GPT-6.2 medium`", "pi-lean-v1.4-flash", "pi-lean-v1.4-gpt62"),
    ):
        sub = [r for r in records if r["dataset"] == ds]
        if any(r["arm"] == a0 for r in sub) and any(r["arm"] == a1 for r in sub):
            ss = summarize_results(sub, arm_order=[a0, a1], baseline_arm=a0)
            md += "\n---\n\n" + render_suite_report(ss, sub, title=title)

    lines = [
        "",
        "## 상세 원장",
        "",
        "| 데이터셋 | 비교군 (`arm`) | 과제 (`task_id`) | 당락 | 세부 통과 | 비용 | 시간 | 1턴 tok | 피크 컨텍스트 | 도구 호출 |",
        "| :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | :--- |",
    ]
    for r in records:
        lg = r["ledger"]
        jd = r["judge"]
        det = jd.get("details") or {}
        ok = "**PASS**" if jd["passed"] else "FAIL"
        if r["dataset"] == "swe_evo":
            prog = f"f2p={det.get('fail_to_pass_passed', 0)}/{det.get('fail_to_pass_count', 0)}, p2p={det.get('pass_to_pass_passed', 0)}/{det.get('targeted_p2p_count', 0)}"
        else:
            prog = f"verify={det.get('tests_passed', 0)}/{det.get('tests_total', 0)}"
        lines.append(
            f"| `{r['dataset']}` | `{r['arm']}` | `{r['task_id']}` | {ok} | `{prog}` | "
            f"`${lg['run_cost_usd']:.4f}` | `{r['duration_sec']:.1f}s` | `{lg['first_turn_input_tokens']:,}` | "
            f"`{lg['parent_max_context_tokens']:,}` | `{lg['tool_counts']}` |"
        )
    (out_dir / "summary.json").write_text(json.dumps(summary_all, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(md + "\n".join(lines) + "\n", encoding="utf-8")
    return summary_all


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 12: SWE-EVO & Senior SWE-bench disk-safe parallel benchmark")
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp12-swe-evo-and-senior-swebench-20261229"))
    parser.add_argument("--tracks", default="swe_evo,senior_swebench", help="Comma-separated tracks: swe_evo,senior_swebench")
    parser.add_argument("--task-workers", type=int, default=2, help="Concurrent tasks (each runs 2 arms in parallel; peak <= 2 images)")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    tracks = [t.strip().lower() for t in args.tracks.split(",") if t.strip()]
    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)

    task_bundles: list[tuple[Any, TaskInstance, list[dict[str, Any]]]] = []
    if "swe_evo" in tracks:
        ad_evo = SweEvoAdapter(enable_live_test_bridge=True)
        for task in ad_evo.load_tasks(preset="quick"):
            task_bundles.append((
                ad_evo,
                task,
                [
                    {"arm": "pi-lean-v1.4", "provider": "opencode-go", "model_id": "deepseek-v4.1-flash", "thinking": "high", "vanilla": False},
                    {"arm": "pi-vanilla", "provider": "opencode-go", "model_id": "deepseek-v4.1-flash", "thinking": "high", "vanilla": True},
                ],
            ))
    if "senior_swebench" in tracks:
        ad_ssb = SeniorSweBenchAdapter()
        for task in ad_ssb.load_tasks(preset="quick"):
            task_bundles.append((
                ad_ssb,
                task,
                [
                    {"arm": "pi-lean-v1.4-flash", "provider": "opencode-go", "model_id": "deepseek-v4.1-flash", "thinking": "high", "vanilla": False},
                    {"arm": "pi-lean-v1.4-gpt62", "provider": "openai-codex", "model_id": "gpt-6.2-sol", "thinking": "medium", "vanilla": False},
                ],
            ))

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["task_id"]), str(r["arm"])) for r in records}
    write_lock = threading.Lock()
    docker_lock = threading.Lock()

    def _run_one_arm(adapter: Any, task: TaskInstance, spec: dict[str, Any]) -> None:
        arm = spec["arm"]
        with write_lock:
            if (task.task_id, arm) in done_keys:
                print(f"[SKIP] {task.task_id} / {arm} already recorded", flush=True)
                return

        print(f"[RUN] ds={task.dataset} task={task.task_id} arm={arm}", flush=True)
        t0 = time.monotonic()
        with tempfile.TemporaryDirectory(prefix=f"exp12-{task.task_id[:12]}-{arm[-5:]}-", dir=str(work_parent)) as tmp_run:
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
                    provider=spec["provider"],
                    model_id=spec["model_id"],
                    thinking=spec["thinking"],
                    vanilla=spec["vanilla"],
                )
                verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
            finally:
                ws.cleanup()

        patch_dir = out_dir / "patches"
        patch_dir.mkdir(parents=True, exist_ok=True)
        (patch_dir / f"{task.task_id}__{arm}.patch").write_text(
            exec_res["post_final_review_snapshot"].patch_diff or "",
            encoding="utf-8",
        )

        rec = {
            "status": "done",
            "rep": 1,
            "short": task.task_id,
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
            write_exp12_outputs(out_dir, records)

        lg = rec["ledger"]
        det = verdict.details or {}
        prog = (
            f"f2p={det.get('fail_to_pass_passed', 0)}/{det.get('fail_to_pass_count', 0)}, p2p={det.get('pass_to_pass_passed', 0)}/{det.get('targeted_p2p_count', 0)}"
            if task.dataset == "swe_evo"
            else f"verify={det.get('tests_passed', 0)}/{det.get('tests_total', 0)}"
        )
        q_suffix = f" | QUOTA_ERR={len(lg['quota_errors'])}" if lg.get("quota_errors") else ""
        print(
            f"  -> [{task.dataset} / {task.task_id} / {arm}] {'PASS' if verdict.passed else 'FAIL'} ({prog}) | "
            f"dur={rec['duration_sec']:.1f}s | cost=${lg['run_cost_usd']:.4f} | 1st={lg['first_turn_input_tokens']} | "
            f"peak={lg['parent_max_context_tokens']} | tools={lg['tool_counts']}{q_suffix}",
            flush=True,
        )

    def _run_task_bundle(bundle: tuple[Any, TaskInstance, list[dict[str, Any]]]) -> None:
        adapter, task, arm_specs = bundle
        pending = [s for s in arm_specs if (task.task_id, s["arm"]) not in done_keys]
        if not pending:
            print(f"[SKIP-BUNDLE] {task.dataset}/{task.task_id} all arms done", flush=True)
            return

        root_gb, tmp_gb = check_disk_headroom()
        print(f"[PREP-IMAGE] {task.dataset}/{task.task_id} (disk free: /={root_gb}GB, /tmp={tmp_gb}GB)", flush=True)
        try:
            adapter.ensure_image(task)
            with ThreadPoolExecutor(max_workers=len(pending)) as arm_pool:
                futs = [arm_pool.submit(_run_one_arm, adapter, task, sp) for sp in pending]
                for fut in as_completed(futs):
                    fut.result()
        finally:
            with docker_lock:
                adapter.cleanup_image(task)
            r_after, t_after = check_disk_headroom(min_root_gb=5.0, min_tmp_gb=1.0)
            print(f"[CLEAN-IMAGE] {task.dataset}/{task.task_id} removed (disk free: /={r_after}GB, /tmp={t_after}GB)", flush=True)

    task_workers = max(1, min(len(task_bundles), int(args.task_workers or 2)))
    with ThreadPoolExecutor(max_workers=task_workers) as task_pool:
        futs = [task_pool.submit(_run_task_bundle, b) for b in task_bundles]
        for fut in as_completed(futs):
            fut.result()

    summary = write_exp12_outputs(out_dir, records)
    print("\n=== EXP 12 (SWE-EVO + SENIOR SWE-BENCH) COMPLETE ===", flush=True)
    print((out_dir / "summary.md").read_text(encoding="utf-8"), flush=True)
    return 0 if summary.get("valid_runs", 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
