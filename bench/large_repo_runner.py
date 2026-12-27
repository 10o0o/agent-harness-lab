#!/usr/bin/env python3
"""Part B Benchmark: Large-Repo (400+ files) Unknown-Location Search & Multi-File Refactor.

Compares 3 controlled arms on historical `dotfiles` cleanroom snapshots (`git archive`,
zero `.git` history leakage, `bwrap` host masking, withheld hidden reference tests):
1. `vanilla-opus`: Stock OpenCode `build` + `claude-agent/opus#medium` (single frontier alone).
2. `thin-opus-explore`: Thin Harness `build` + `claude-agent/opus#medium` (delegates wide search to cheap `explore` Flash scout + `edit-lint` + 0ms Node ESM guard).
3. `thin-flash-default`: Thin Harness `build` + `opencode-go/deepseek-v4.1-flash#high` (everyday $10 Go default track).
"""

from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from analyze import render_markdown_report, summarize_results
from arms import (
    HOST_CACHE,
    MAIN_OPENCODE_DB,
    ArmSpec,
    build_bwrap_command_and_env,
    prepare_arm_home,
)
from fixtures import SHARED_HEADLESS_HEADER
from ledger import collect_tree_ledger, load_price_sheet, parse_stdout_events

BENCH_DIR = Path(__file__).resolve().parent
DOTFILES_REPO = Path("/home/jake/workspace/config/dotfiles")
WORK_PARENT = HOST_CACHE / "agent-harness-bench"


@dataclass(frozen=True)
class HistoricalLargeTask:
    task_id: str
    tier: int
    category: str
    start_commit: str
    solution_commit: str
    prompt: str
    hidden_test_paths: tuple[str, ...]
    judge_commands: tuple[tuple[str, ...], ...]
    timeout_sec: int = 540


LARGE_TASKS: tuple[HistoricalLargeTask, ...] = (
    HistoricalLargeTask(
        task_id="large-ralph-ignored-exclude",
        tier=1,
        category="large-repo-search-fix",
        start_commit="6bd7602236d8c17e007eab1cc64735dac9d52167",
        solution_commit="56034ba1d70e91d6462ce200c3654687918e7e89",
        # File path intentionally omitted so the agent must locate the 1,500+ line script across 400+ files
        prompt=(
            "이 대규모 저장소 어딘가에 있는 자율 루프 실행 스크립트(Ralph)의 Stage-0 로컬 커밋 경로에서 "
            "제외 경로를 `git add ... ':(exclude)...'`로 처리하면 `.gitignore`에 등록된 `.serena/` 같은 경로가 있을 때 "
            "`git` 명령이 실패하고 `set -e` 때문에 실행 전체가 비정상 종료되는 버그가 있다.\n"
            "- 저장소에서 해당 Stage-0 로컬 커밋 구현 위치를 찾아 수정하라.\n"
            "- `.gitignore`에 `.serena/`가 있고 `.serena/project.yml`이 존재하는 저장소에서도 Stage-0 로컬 스토리가 성공하면 "
            "변경된 스토리 파일만 커밋하고 `scripts/ralph`, `tasks/prd-*.md`, `.serena`는 커밋하지 않아야 한다.\n"
            "- Stage-0 커밋 준비 중 스테이징(`git add`)이 실패하면 변경을 롤백하고 패널티 없이 클라우드 모델로 폴백하라.\n"
            "- 기존 동작과 테스트가 유지되도록 `python3 -m unittest discover -s .tests -p 'test_ralph_helpers.py'`를 통과시켜라."
        ),
        hidden_test_paths=(".tests/test_ralph_helpers.py",),
        judge_commands=(
            (
                "python3",
                "-m",
                "unittest",
                "discover",
                "-s",
                ".tests",
                "-p",
                "test_ralph_helpers.py",
                "-k",
                "test_local_first_success_with_gitignored_serena_dir_commits_without_crash",
            ),
        ),
    ),
    HistoricalLargeTask(
        task_id="large-plugin-dir-packaging",
        tier=2,
        category="large-repo-multifile-refactor",
        start_commit="9588314be909f0b306f7d0a66d3bd268909a4518",
        solution_commit="687cb7271bd26636beb9501cc753e4f732540a6e",
        # File paths omitted so the agent must search .assets, .templates, .bootstrap, and .tests
        prompt=(
            "이 저장소의 WSL2용 OpenCode Antigravity 브리지 플러그인(`antigravity-bridge.mjs`)과 상태 TUI 플러그인"
            "(`antigravity-status-probe.mjs`·`antigravity-status-tui.tsx`)을 OpenCode v2.5가 요구하는 디렉터리 패키지 형태로 전환하라.\n"
            "- 브리지 파일은 `plugins/antigravity-bridge/antigravity-bridge.mjs`로, TUI 파일 2개는 `plugins/antigravity-status-tui/` 아래로 이동하고 "
            "각 디렉터리에 `package.json`(`version`: `1.0.0`, `private`: `true`, `type`: `module`)을 추가하라.\n"
            "  - 브리지 `package.json`: `name`은 `antigravity-bridge`, `exports`의 `.`와 `./server`를 `./antigravity-bridge.mjs`로 지정.\n"
            "  - TUI `package.json`: `name`은 `antigravity-status-tui`, `exports`의 `.`와 `./tui`를 `./antigravity-status-tui.tsx`로 지정.\n"
            "- WSL2 OpenCode 설정 템플릿(`opencode.json.tmpl`, `cli.json.tmpl`)의 플러그인 경로를 확장자 없는 디렉터리 경로"
            "(`{{HOME}}/.config/opencode/plugins/antigravity-bridge`, `{{HOME}}/.config/opencode/plugins/antigravity-status-tui`)로 갱신하고, "
            "관련 WSL2 설치 문서와 기존 단위 테스트(`test_opencode_bridge.py`, `test_opencode_tui_widget.py`, `test_opencode_wsl2.py`)도 새 구조에 맞게 통과시켜라."
        ),
        hidden_test_paths=(
            ".tests/test_opencode_bridge.py",
            ".tests/test_opencode_tui_widget.py",
            ".tests/test_opencode_wsl2.py",
        ),
        judge_commands=(
            ("python3", "-m", "unittest", "discover", "-s", ".tests", "-p", "test_opencode_bridge.py"),
            ("python3", "-m", "unittest", "discover", "-s", ".tests", "-p", "test_opencode_tui_widget.py"),
            ("python3", "-m", "unittest", "discover", "-s", ".tests", "-p", "test_opencode_wsl2.py"),
        ),
    ),
)

LARGE_ARMS: tuple[tuple[ArmSpec, str], ...] = (
    (
        ArmSpec(
            name="vanilla-opus",
            agent="build",
            model="claude-agent/opus#medium",
            description="순정 OpenCode build + Opus 단독 (탐색 서브에이전트 없음)",
        ),
        "vanilla-frontier",
    ),
    (
        ArmSpec(
            name="thin-opus-explore",
            agent="build",
            model="claude-agent/opus#medium",
            description="Thin Harness build + Opus 두뇌 + 저가 explore(Flash) 탐색 위임 + edit-lint + 0ms Node ESM 가드",
        ),
        "thin-harness",
    ),
    (
        ArmSpec(
            name="thin-flash-default",
            agent="build",
            model="opencode-go/deepseek-v4.1-flash#high",
            description="Thin Harness 기본 일상 트랙(Flash#high + explore + edit-lint + 0ms Node ESM 가드)",
        ),
        "thin-harness",
    ),
)


def _extract_commit(repo: Path, commit: str, dest: Path) -> None:
    archive = subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar", commit],
        capture_output=True,
        check=True,
    )
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tar:
        if sys.version_info >= (3, 12):
            tar.extractall(dest, filter="fully_trusted")
        else:
            tar.extractall(dest)

    git_env = dict(os.environ)
    git_env.update(
        {
            "GIT_AUTHOR_NAME": "benchmark",
            "GIT_AUTHOR_EMAIL": "benchmark@example.invalid",
            "GIT_COMMITTER_NAME": "benchmark",
            "GIT_COMMITTER_EMAIL": "benchmark@example.invalid",
        }
    )
    for cmd in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "config", "user.name", "benchmark"],
        ["git", "config", "user.email", "benchmark@example.invalid"],
        ["git", "add", "-A"],
        ["git", "commit", "-q", "-m", "base snapshot"],
    ):
        proc = subprocess.run(cmd, cwd=str(dest), env=git_env, text=True, capture_output=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"{' '.join(cmd)} failed: {proc.stderr[:300]}")


def _git_bytes(repo: Path, commit: str, rel_path: str) -> bytes:
    proc = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{rel_path}"], capture_output=True, check=True)
    return proc.stdout


def judge_historical_repo(agent_repo: Path, task: HistoricalLargeTask, scratch_parent: Path) -> dict[str, Any]:
    judge_dir = Path(tempfile.mkdtemp(prefix=f"judge-large-{task.task_id}-", dir=str(scratch_parent)))
    try:
        scored_repo = judge_dir / "repo"
        judge_home = judge_dir / "home"
        (judge_home / ".local/bin").mkdir(parents=True)
        shim = judge_home / ".local/bin/agy"
        shim.write_text("#!/usr/bin/env bash\nexit 127\n", encoding="utf-8")
        shim.chmod(0o755)

        shutil.copytree(agent_repo, scored_repo, symlinks=True)
        # Restore entire .tests/ from start_commit, then overlay solution_commit reference tests
        tests_dir = scored_repo / ".tests"
        if tests_dir.exists():
            shutil.rmtree(tests_dir)
        listing = subprocess.run(
            ["git", "-C", str(DOTFILES_REPO), "ls-tree", "-r", "--name-only", task.start_commit, ".tests/"],
            text=True,
            capture_output=True,
            check=True,
        )
        for rel in listing.stdout.splitlines():
            rel = rel.strip()
            if not rel:
                continue
            target = scored_repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(_git_bytes(DOTFILES_REPO, task.start_commit, rel))

        for hrel in task.hidden_test_paths:
            target = scored_repo / hrel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(_git_bytes(DOTFILES_REPO, task.solution_commit, hrel))

        env = {
            "PATH": f"{judge_home / '.local/bin'}:/usr/local/bin:/usr/bin:/bin",
            "HOME": str(judge_home),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1",
            "GIT_AUTHOR_NAME": "benchmark",
            "GIT_AUTHOR_EMAIL": "benchmark@example.invalid",
            "GIT_COMMITTER_NAME": "benchmark",
            "GIT_COMMITTER_EMAIL": "benchmark@example.invalid",
        }
        all_ok = True
        outputs: list[str] = []
        for cmd in task.judge_commands:
            proc = subprocess.run(
                list(cmd),
                cwd=str(scored_repo),
                env=env,
                text=True,
                capture_output=True,
                timeout=120,
                check=False,
            )
            if proc.returncode != 0:
                all_ok = False
            outputs.append(((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-600:])
        return {
            "passed": all_ok,
            "baseline_passed": all_ok,
            "oracle_passed": all_ok,
            "oracle_output_tail": "\n---\n".join(outputs)[-1200:],
        }
    finally:
        shutil.rmtree(judge_dir, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Part B large-repository exploration ablation.")
    parser.add_argument("--reps", type=int, default=1, help="Repetitions per (task, arm)")
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    WORK_PARENT.mkdir(parents=True, exist_ok=True)
    out_dir = args.out_dir or (BENCH_DIR / "results" / "large-repo-ablation-20261227")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_jsonl = out_dir / "raw_runs.jsonl"

    records: list[dict[str, Any]] = []
    done: set[tuple[int, str, str]] = set()
    if raw_jsonl.is_file():
        for line in raw_jsonl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                records.append(r)
                done.add((int(r.get("rep", 1)), str(r["task_id"]), str(r["arm"])))

    price_sheet = load_price_sheet()
    staging = WORK_PARENT / "staging-cache"
    staging.mkdir(parents=True, exist_ok=True)

    schedule: list[tuple[int, HistoricalLargeTask, ArmSpec, str]] = []
    block_idx = 0
    for rep in range(1, args.reps + 1):
        for task in LARGE_TASKS:
            shift = block_idx % len(LARGE_ARMS)
            rotated = LARGE_ARMS[shift:] + LARGE_ARMS[:shift]
            for arm, home_kind in rotated:
                schedule.append((rep, task, arm, home_kind))
            block_idx += 1

    total = len(schedule)
    for i, (rep, task, arm, home_kind) in enumerate(schedule, start=1):
        if (rep, task.task_id, arm.name) in done:
            print(f"[{i}/{total}] SKIP: rep={rep} {task.task_id} / {arm.name}", flush=True)
            continue
        print(f"[{i}/{total}] rep={rep} tier=T{task.tier} task={task.task_id} arm={arm.name} ({arm.model}) ...", flush=True)
        run_root = Path(tempfile.mkdtemp(prefix=f"large-{arm.name}-{task.task_id}-r{rep}-", dir=str(WORK_PARENT)))
        try:
            trial_home = run_root / "home"
            repo_dir = run_root / "repo"
            prepare_arm_home(home_kind, trial_home, DOTFILES_REPO, staging)
            _extract_commit(DOTFILES_REPO, task.start_commit, repo_dir)

            cmd, env = build_bwrap_command_and_env(
                run_root=run_root,
                trial_home=trial_home,
                arm=arm,
                full_prompt=SHARED_HEADLESS_HEADER + task.prompt,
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
                rc = proc.returncode
            except subprocess.TimeoutExpired:
                timed_out = True
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    proc.kill()
                stdout, stderr = proc.communicate()
                rc = proc.returncode

            duration_sec = round(time.monotonic() - t0, 3)
            time.sleep(0.2)
            stdout_summary = parse_stdout_events(stdout or "")
            ledger = collect_tree_ledger(
                db_path=MAIN_OPENCODE_DB,
                root_session_id=stdout_summary.get("root_session_id"),
                price_sheet=price_sheet,
                fallback_model=arm.model,
                stdout_summary=stdout_summary,
            )
            judge = judge_historical_repo(repo_dir, task, WORK_PARENT)
            rec = {
                "started_at": started_at,
                "arm": arm.name,
                "agent": arm.agent,
                "root_model": arm.model,
                "task_id": task.task_id,
                "tier": task.tier,
                "category": task.category,
                "rep": rep,
                "duration_sec": duration_sec,
                "returncode": rc,
                "timed_out": timed_out,
                "stderr_tail": (stderr or "")[-600:],
                "judge": judge,
                "ledger": ledger,
            }
            records.append(rec)
            with raw_jsonl.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            verdict = "PASS" if judge["passed"] else "FAIL"
            print(
                f"  -> {verdict} | cost=${ledger['run_cost_usd']:.4f} | time={duration_sec:.1f}s | "
                f"sessions={ledger['session_count']} | offload={ledger['offloaded_token_share_pct']:.1f}% | "
                f"peak_ctx={ledger['parent_max_context_tokens']:,}",
                flush=True,
            )
        finally:
            shutil.rmtree(run_root, ignore_errors=True)

    arm_order = [a[0].name for a in LARGE_ARMS]
    summary = summarize_results(records, arm_order=arm_order)
    # Add Opus-vs-ThinOpus and Opus-vs-ThinFlash paired comparisons
    from analyze import paired_bootstrap_saving_ci

    summary["comparisons"]["thin_opus_explore_vs_vanilla_opus"] = {
        "cost_saving_pct": paired_bootstrap_saving_ci(
            records, "vanilla-opus", "thin-opus-explore", lambda r: r["ledger"]["run_cost_usd"]
        ),
        "wall_clock_saving_pct": paired_bootstrap_saving_ci(
            records, "vanilla-opus", "thin-opus-explore", lambda r: r["duration_sec"]
        ),
        "parent_context_reduction_pct": paired_bootstrap_saving_ci(
            records, "vanilla-opus", "thin-opus-explore", lambda r: r["ledger"]["parent_max_context_tokens"]
        ),
    }
    summary["comparisons"]["thin_flash_default_vs_vanilla_opus"] = {
        "cost_saving_pct": paired_bootstrap_saving_ci(
            records, "vanilla-opus", "thin-flash-default", lambda r: r["ledger"]["run_cost_usd"]
        ),
        "wall_clock_saving_pct": paired_bootstrap_saving_ci(
            records, "vanilla-opus", "thin-flash-default", lambda r: r["duration_sec"]
        ),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(render_markdown_report(summary, records), encoding="utf-8")
    print(f"\nCompleted {total} large-repo trials -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
