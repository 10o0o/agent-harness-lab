#!/usr/bin/env python3
"""Controlled 4-Arm OpenCode Harness Benchmark Runner (`agent-harness-lab/bench`).

Executes trials strictly sequentially (1 trial on host at a time) inside an
ephemeral `bwrap` cleanroom with Latin-Square interleaved arm ordering, hidden
Oracle test judging, and recursive SQLite `session_v2` tree cost accounting.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from analyze import render_markdown_report, summarize_results
from arms import (
    HEAVY_COMMIT_DEFAULT,
    HOST_CACHE,
    MAIN_OPENCODE_DB,
    ArmSpec,
    build_arm_specs,
    build_bwrap_command_and_env,
    prepare_arm_home,
)
from fixtures import (
    SHARED_HEADLESS_HEADER,
    BenchmarkTask,
    build_cleanroom_repo,
    get_oracle_test_source,
    get_tasks,
)
from ledger import collect_tree_ledger, load_price_sheet, parse_stdout_events

BENCH_DIR = Path(__file__).resolve().parent
DOTFILES_DEFAULT = Path("/home/jake/workspace/config/dotfiles")
WORK_PARENT = HOST_CACHE / "agent-harness-bench"


def judge_cleanroom_repo(agent_repo: Path, task: BenchmarkTask, scratch_parent: Path) -> dict[str, Any]:
    """Copy agent repo, restore original baseline smoke test, inject hidden Oracle suite, and score."""
    judge_dir = Path(tempfile.mkdtemp(prefix=f"judge-{task.task_id}-", dir=str(scratch_parent)))
    try:
        scored_repo = judge_dir / "repo"
        shutil.copytree(agent_repo, scored_repo, symlinks=True)

        # Always restore baseline smoke test from a fresh cleanroom template so an agent
        # cannot weaken or delete existing baseline assertions.
        clean_ref = judge_dir / "clean_ref"
        build_cleanroom_repo(clean_ref)
        shutil.copy2(clean_ref / "tests/test_baseline_smoke.py", scored_repo / "tests/test_baseline_smoke.py")

        env = {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": str(judge_dir),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1",
        }

        base_proc = subprocess.run(
            ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", "test_baseline_smoke.py"],
            cwd=str(scored_repo),
            env=env,
            text=True,
            capture_output=True,
            timeout=60,
            check=False,
        )
        baseline_passed = base_proc.returncode == 0

        oracle_path = scored_repo / "tests" / task.oracle_test_name
        oracle_path.write_text(get_oracle_test_source(task.oracle_test_name), encoding="utf-8")
        oracle_proc = subprocess.run(
            ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", task.oracle_test_name],
            cwd=str(scored_repo),
            env=env,
            text=True,
            capture_output=True,
            timeout=60,
            check=False,
        )
        oracle_passed = oracle_proc.returncode == 0

        diff_proc = subprocess.run(
            ["git", "status", "--short"],
            cwd=str(agent_repo),
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
        head_proc = subprocess.run(
            ["git", "log", "--oneline", "-n", "5"],
            cwd=str(agent_repo),
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )

        return {
            "passed": bool(baseline_passed and oracle_passed),
            "baseline_passed": baseline_passed,
            "oracle_passed": oracle_passed,
            "oracle_output_tail": ((oracle_proc.stdout or "") + "\n" + (oracle_proc.stderr or "")).strip()[-1200:],
            "git_status_short": (diff_proc.stdout or "").strip()[:600],
            "git_recent_commits": (head_proc.stdout or "").strip()[:600],
        }
    finally:
        shutil.rmtree(judge_dir, ignore_errors=True)


def run_single_trial(
    *,
    arm: ArmSpec,
    task: BenchmarkTask,
    rep: int,
    dotfiles_repo: Path,
    staging_cache: Path,
    price_sheet: dict[str, dict[str, Any]],
    heavy_commit: str,
) -> dict[str, Any]:
    WORK_PARENT.mkdir(parents=True, exist_ok=True)
    run_root = Path(tempfile.mkdtemp(prefix=f"trial-{arm.name}-{task.task_id}-r{rep}-", dir=str(WORK_PARENT)))
    try:
        trial_home = run_root / "home"
        repo_dir = run_root / "repo"
        prepare_arm_home(
            arm_name=arm.name,
            target_home=trial_home,
            dotfiles_repo=dotfiles_repo,
            staging_cache_dir=staging_cache,
            heavy_commit=heavy_commit,
        )
        build_cleanroom_repo(repo_dir)

        full_prompt = SHARED_HEADLESS_HEADER + task.prompt
        cmd, env = build_bwrap_command_and_env(
            run_root=run_root,
            trial_home=trial_home,
            arm=arm,
            full_prompt=full_prompt,
        )

        started_at = datetime.now(timezone.utc).isoformat()
        t0 = time.monotonic()
        timed_out = False
        proc = subprocess.Popen(
            cmd,
            cwd=str(repo_dir),
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            stdout, stderr = proc.communicate(timeout=task.timeout_sec)
            returncode = proc.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                proc.kill()
            stdout, stderr = proc.communicate()
            returncode = proc.returncode

        duration_sec = round(time.monotonic() - t0, 3)
        # Allow SQLite WAL flush moment before read-only query
        time.sleep(0.2)

        stdout_summary = parse_stdout_events(stdout or "")
        ledger = collect_tree_ledger(
            db_path=MAIN_OPENCODE_DB,
            root_session_id=stdout_summary.get("root_session_id"),
            price_sheet=price_sheet,
            fallback_model=arm.model,
            stdout_summary=stdout_summary,
        )
        judge = judge_cleanroom_repo(repo_dir, task, WORK_PARENT)

        return {
            "started_at": started_at,
            "arm": arm.name,
            "agent": arm.agent,
            "root_model": arm.model,
            "task_id": task.task_id,
            "tier": task.tier,
            "category": task.category,
            "rep": rep,
            "duration_sec": duration_sec,
            "returncode": returncode,
            "timed_out": timed_out,
            "stdout_tail": (stdout or "")[-800:] if returncode != 0 else "",
            "stderr_tail": (stderr or "")[-800:],
            "judge": judge,
            "ledger": ledger,
        }
    finally:
        shutil.rmtree(run_root, ignore_errors=True)


def build_latin_square_schedule(arms: list[ArmSpec], tasks: list[BenchmarkTask], reps: int) -> list[tuple[int, BenchmarkTask, ArmSpec]]:
    """Interleave arm execution order across tasks and reps to cancel time-of-day API jitter."""
    schedule: list[tuple[int, BenchmarkTask, ArmSpec]] = []
    n_arms = len(arms)
    block_idx = 0
    for rep in range(1, reps + 1):
        for task in tasks:
            shift = block_idx % max(n_arms, 1)
            rotated = arms[shift:] + arms[:shift]
            for arm in rotated:
                schedule.append((rep, task, arm))
            block_idx += 1
    return schedule


def run_dry_check(arms: list[ArmSpec], tasks: list[BenchmarkTask], dotfiles_repo: Path, heavy_commit: str) -> None:
    WORK_PARENT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="drycheck-", dir=str(WORK_PARENT)) as tmp:
        root = Path(tmp)
        staging = root / "staging"
        for arm in arms:
            thome = root / f"home-{arm.name}"
            prepare_arm_home(arm.name, thome, dotfiles_repo, staging, heavy_commit=heavy_commit)
            oc_json = thome / ".config/opencode/opencode.json"
            if not oc_json.is_file():
                raise RuntimeError(f"{arm.name}: missing opencode.json")
            print(f"[DRY-RUN] arm `{arm.name}` isolated home verified ({arm.agent} @ {arm.model})")

        repo = root / "sample-repo"
        build_cleanroom_repo(repo)
        file_count = sum(1 for p in repo.rglob("*") if p.is_file() and ".git/" not in str(p))
        print(f"[DRY-RUN] cleanroom fixture built ({file_count} tracked files)")
        for task in tasks:
            j = judge_cleanroom_repo(repo, task, root)
            if not j["baseline_passed"]:
                raise RuntimeError(f"{task.task_id}: baseline smoke test failed on clean snapshot")
            if j["oracle_passed"]:
                raise RuntimeError(f"{task.task_id}: hidden Oracle test unexpectedly passed on unedited snapshot!")
            print(f"[DRY-RUN] task `{task.task_id}` (Tier {task.tier}): baseline=PASS, unedited_oracle=FAIL (valid Red)")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run 4-Arm controlled OpenCode harness benchmark.")
    parser.add_argument(
        "--arms",
        default="vanilla-frontier,vanilla-flash,heavy-harness,thin-harness",
        help="Comma-separated arms to evaluate",
    )
    parser.add_argument("--tasks", default="all", help="Comma-separated task IDs or 'all'")
    parser.add_argument("--tiers", default="1,2,3", help="Comma-separated tiers (1,2,3)")
    parser.add_argument("--reps", type=int, default=1, help="Repetitions per (task, arm)")
    parser.add_argument("--frontier-model", default="claude-agent/sonnet#medium")
    parser.add_argument("--flash-model", default="opencode-go/deepseek-v4.1-flash#high")
    parser.add_argument("--dotfiles-repo", type=Path, default=DOTFILES_DEFAULT)
    parser.add_argument("--heavy-commit", default=HEAVY_COMMIT_DEFAULT)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    arm_map = build_arm_specs(
        frontier_model=args.frontier_model,
        flash_model=args.flash_model,
        heavy_commit=args.heavy_commit,
    )
    arm_names = [a.strip() for a in args.arms.split(",") if a.strip()]
    arms = [arm_map[name] for name in arm_names]

    tiers = {int(x.strip()) for x in args.tiers.split(",") if x.strip()}
    selected_ids = None if args.tasks == "all" else [t.strip() for t in args.tasks.split(",") if t.strip()]
    tasks = get_tasks(selected_ids=selected_ids, tiers=tiers)
    if not tasks:
        raise SystemExit("No tasks matched filter.")

    if args.dry_run:
        run_dry_check(arms, tasks, args.dotfiles_repo, args.heavy_commit)
        return 0

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = args.out_dir or (BENCH_DIR / "results" / f"run-{stamp}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_jsonl = out_dir / "raw_runs.jsonl"

    price_sheet = load_price_sheet()
    schedule = build_latin_square_schedule(arms, tasks, args.reps)
    staging_cache = WORK_PARENT / "staging-cache"
    staging_cache.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    completed_keys: set[tuple[int, str, str]] = set()
    if raw_jsonl.is_file():
        for existing_line in raw_jsonl.read_text(encoding="utf-8").splitlines():
            if not existing_line.strip():
                continue
            existing_rec = json.loads(existing_line)
            records.append(existing_rec)
            completed_keys.add(
                (int(existing_rec["rep"]), str(existing_rec["task_id"]), str(existing_rec["arm"]))
            )

    total = len(schedule)
    for idx, (rep, task, arm) in enumerate(schedule, start=1):
        if (rep, task.task_id, arm.name) in completed_keys:
            print(f"[{idx}/{total}] SKIP (already in raw_runs.jsonl): rep={rep} task={task.task_id} arm={arm.name}", flush=True)
            continue
        print(
            f"[{idx}/{total}] rep={rep} tier=T{task.tier} task={task.task_id} arm={arm.name} ({arm.agent} @ {arm.model}) ...",
            flush=True,
        )
        rec = run_single_trial(
            arm=arm,
            task=task,
            rep=rep,
            dotfiles_repo=args.dotfiles_repo,
            staging_cache=staging_cache,
            price_sheet=price_sheet,
            heavy_commit=args.heavy_commit,
        )
        records.append(rec)
        with raw_jsonl.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        lg = rec["ledger"]
        verdict = "PASS" if rec["judge"]["passed"] else "FAIL"
        print(
            f"  -> {verdict} | cost=${lg['run_cost_usd']:.4f} | time={rec['duration_sec']:.1f}s | "
            f"sessions={lg['session_count']} | offload={lg['offloaded_token_share_pct']:.1f}% | "
            f"peak_ctx={lg['parent_max_context_tokens']:,}",
            flush=True,
        )

    summary = summarize_results(records, arm_order=[a.name for a in arms])
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(render_markdown_report(summary, records), encoding="utf-8")
    print(f"\nCompleted {total} trials -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
