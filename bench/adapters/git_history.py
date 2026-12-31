#!/usr/bin/env python3
"""Historical Git repository regression adapter (default: 400+ file `dotfiles` commits, extensible via JSON manifest)."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any, Literal

from adapters.base import init_git_repo
from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle

def _default_dotfiles_repo() -> Path:
    return Path(os.environ.get("BENCH_DOTFILES_REPO", Path.home() / "workspace/config/dotfiles"))


DEFAULT_DOTFILES_REPO = _default_dotfiles_repo()

BUILTIN_TASKS: tuple[dict[str, Any], ...] = (
    {
        "task_id": "large-ralph-ignored-exclude",
        "tier": 1,
        "category": "large-repo-search-fix",
        "title": "400+ 파일 저장소 Ralph Stage-0 gitignore 제외 경로 버그 추적 및 수정",
        "repo_path": str(DEFAULT_DOTFILES_REPO),
        "start_commit": "6bd7602236d8c17e007eab1cc64735dac9d52167",
        "solution_commit": "56034ba1d70e91d6462ce200c3654687918e7e89",
        "verify_cmd": "python3 -m unittest discover -s .tests -p 'test_ralph_helpers.py'",
        "timeout_sec": 540,
        "prompt": (
            "이 대규모 저장소 어딘가에 있는 자율 루프 실행 스크립트(Ralph)의 Stage-0 로컬 커밋 경로에서 "
            "제외 경로를 `git add ... ':(exclude)...'`로 처리하면 `.gitignore`에 등록된 `.serena/` 같은 경로가 있을 때 "
            "`git` 명령이 실패하고 `set -e` 때문에 실행 전체가 비정상 종료되는 버그가 있다.\n"
            "- 저장소에서 해당 Stage-0 로컬 커밋 구현 위치를 찾아 수정하라.\n"
            "- `.gitignore`에 `.serena/`가 있고 `.serena/project.yml`이 존재하는 저장소에서도 Stage-0 로컬 스토리가 성공하면 "
            "변경된 스토리 파일만 커밋하고 `scripts/ralph`, `tasks/prd-*.md`, `.serena`는 커밋하지 않아야 한다.\n"
            "- Stage-0 커밋 준비 중 스테이징(`git add`)이 실패하면 변경을 롤백하고 패널티 없이 클라우드 모델로 폴백하라.\n"
            "- 기존 동작과 테스트가 유지되도록 `python3 -m unittest discover -s .tests -p 'test_ralph_helpers.py'`를 통과시켜라."
        ),
        "restore_test_prefix": ".tests/",
        "hidden_test_paths": [".tests/test_ralph_helpers.py"],
        "judge_commands": [
            [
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
            ]
        ],
    },
    {
        "task_id": "large-plugin-dir-packaging",
        "tier": 2,
        "category": "large-repo-multifile-refactor",
        "title": "400+ 파일 저장소 OpenCode 플러그인 디렉터리 패키징 다중 파일 리팩터링",
        "repo_path": str(DEFAULT_DOTFILES_REPO),
        "start_commit": "9588314be909f0b306f7d0a66d3bd268909a4518",
        "solution_commit": "687cb7271bd26636beb9501cc753e4f732540a6e",
        "verify_cmd": "python3 -m unittest discover -s .tests -p 'test_opencode_*.py'",
        "timeout_sec": 540,
        "prompt": (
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
        "restore_test_prefix": ".tests/",
        "hidden_test_paths": [
            ".tests/test_opencode_bridge.py",
            ".tests/test_opencode_tui_widget.py",
            ".tests/test_opencode_wsl2.py",
        ],
        "judge_commands": [
            ["python3", "-m", "unittest", "discover", "-s", ".tests", "-p", "test_opencode_bridge.py"],
            ["python3", "-m", "unittest", "discover", "-s", ".tests", "-p", "test_opencode_tui_widget.py"],
            ["python3", "-m", "unittest", "discover", "-s", ".tests", "-p", "test_opencode_wsl2.py"],
        ],
    },
)


def _extract_archive(repo: Path, commit: str, dest: Path) -> str:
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
    return init_git_repo(dest, message=f"base snapshot ({commit[:12]})")


def _git_bytes(repo: Path, commit: str, rel_path: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo), "show", f"{commit}:{rel_path}"],
        capture_output=True,
        check=True,
    ).stdout


class GitHistoryAdapter:
    name = "git_history"
    description = "400+ file real Git commit snapshots (`git archive` cleanroom, supports custom GIT_HISTORY_MANIFEST)"
    requires_docker = False

    def __init__(self, manifest_path: Path | None = None) -> None:
        env_path = os.environ.get("GIT_HISTORY_MANIFEST")
        self.manifest_path = manifest_path or (Path(env_path) if env_path else None)

    def _raw_entries(self) -> list[dict[str, Any]]:
        if self.manifest_path and self.manifest_path.is_file():
            raw = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return list(raw.get("tasks") or [])
            if isinstance(raw, list):
                return list(raw)
        repo_path = str(_default_dotfiles_repo())
        return [{**x, "repo_path": repo_path} for x in BUILTIN_TASKS]

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]:
        items: list[TaskInstance] = []
        for entry in self._raw_entries():
            items.append(
                TaskInstance(
                    task_id=str(entry["task_id"]),
                    dataset="git_history",
                    tier=int(entry.get("tier", 2)),
                    category=str(entry.get("category", "git-history")),
                    title=str(entry.get("title", entry["task_id"])),
                    prompt=str(entry["prompt"]),
                    verify_cmd=str(entry.get("verify_cmd", "pytest")),
                    timeout_sec=int(entry.get("timeout_sec", 540)),
                    language=str(entry.get("language", "python")),
                    metadata={
                        "repo_path": str(entry["repo_path"]),
                        "start_commit": str(entry["start_commit"]),
                        "solution_commit": str(entry["solution_commit"]),
                        "restore_test_prefix": str(entry.get("restore_test_prefix", ".tests/")),
                        "hidden_test_paths": list(entry.get("hidden_test_paths") or []),
                        "judge_commands": [list(c) for c in (entry.get("judge_commands") or [])],
                    },
                )
            )
        if task_ids:
            wanted = set(task_ids)
            items = [t for t in items if t.task_id in wanted]
        elif preset == "quick":
            items = items[:1]
        if limit is not None and limit > 0:
            items = items[:limit]
        return items

    def prepare_workspace(
        self,
        task: TaskInstance,
        run_root: Path,
        trial_home: Path,
    ) -> WorkspaceHandle:
        _ = trial_home
        src_repo = Path(task.metadata["repo_path"])
        repo_dir = run_root / "repo"
        base_sha = _extract_archive(src_repo, str(task.metadata["start_commit"]), repo_dir)
        return WorkspaceHandle(repo_dir=repo_dir, base_commit=base_sha)

    def score_patch_or_workspace(
        self,
        task: TaskInstance,
        snapshot: SnapshotArtifact,
        scratch_parent: Path,
    ) -> JudgeVerdict:
        src_repo = Path(task.metadata["repo_path"])
        start_commit = str(task.metadata["start_commit"])
        solution_commit = str(task.metadata["solution_commit"])
        restore_prefix = str(task.metadata.get("restore_test_prefix") or "")

        scratch_parent.mkdir(parents=True, exist_ok=True)
        judge_dir = Path(tempfile.mkdtemp(prefix=f"judge-githist-{task.task_id}-", dir=str(scratch_parent)))
        try:
            scored_repo = judge_dir / "repo"
            judge_home = judge_dir / "home"
            (judge_home / ".local/bin").mkdir(parents=True)
            shim = judge_home / ".local/bin/agy"
            shim.write_text("#!/usr/bin/env bash\nexit 127\n", encoding="utf-8")
            shim.chmod(0o755)

            shutil.copytree(snapshot.repo_dir, scored_repo, symlinks=True)

            if restore_prefix:
                prefix_dir = scored_repo / restore_prefix.rstrip("/")
                if prefix_dir.exists():
                    shutil.rmtree(prefix_dir)
                listing = subprocess.run(
                    ["git", "-C", str(src_repo), "ls-tree", "-r", "--name-only", start_commit, restore_prefix],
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
                    target.write_bytes(_git_bytes(src_repo, start_commit, rel))

            for hrel in task.metadata.get("hidden_test_paths") or []:
                target = scored_repo / str(hrel)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(_git_bytes(src_repo, solution_commit, str(hrel)))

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
            for cmd in task.metadata.get("judge_commands") or []:
                proc = subprocess.run(
                    [str(x) for x in cmd],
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
            return JudgeVerdict(
                passed=all_ok,
                baseline_passed=all_ok,
                oracle_passed=all_ok,
                output_tail="\n---\n".join(outputs)[-1200:],
                details={"start_commit": start_commit[:12], "solution_commit": solution_commit[:12]},
            )
        finally:
            shutil.rmtree(judge_dir, ignore_errors=True)

    def doctor_check(self, check_docker: bool = False) -> dict[str, Any]:
        _ = check_docker
        tasks = self.load_tasks("full")
        missing = []
        for t in tasks:
            rp = Path(t.metadata["repo_path"])
            if not (rp / ".git").exists():
                missing.append(str(rp))
        is_optional = not bool(self.manifest_path and self.manifest_path.is_file())
        return {
            "adapter": self.name,
            "ok": not missing and bool(tasks),
            "optional": is_optional,
            "tasks_available": len(tasks),
            "detail": (
                "source repo commits accessible"
                if not missing
                else f"optional local repo missing ({', '.join(sorted(set(missing)))}; set GIT_HISTORY_MANIFEST or BENCH_DOTFILES_REPO)"
            ),
        }
