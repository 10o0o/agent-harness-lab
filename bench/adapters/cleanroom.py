#!/usr/bin/env python3
"""Cleanroom 35-file multi-package offline regression adapter (wraps `fixtures.py` & `oracle_tests.py`)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Literal

from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle
from fixtures import TASKS, BenchmarkTask, build_cleanroom_repo, get_oracle_test_source

QUICK_IDS = (
    "t1-kst-settlement-rollover",
    "t2-three-module-compliance-pack",
    "t3-dag-rollup-1hop-and-occ",
)
VERIFY_CMD = "python3 -m unittest discover -s tests -p 'test_*.py'"


def _to_instance(t: BenchmarkTask) -> TaskInstance:
    return TaskInstance(
        task_id=t.task_id,
        dataset="cleanroom",
        tier=t.tier,
        category=t.category,
        title=t.title,
        prompt=t.prompt,
        verify_cmd=VERIFY_CMD,
        timeout_sec=t.timeout_sec,
        language="python",
        metadata={"oracle_test_name": t.oracle_test_name},
    )


class CleanroomAdapter:
    name = "cleanroom"
    description = "35-file offline Python monorepo (3 complexity tiers × 2 tasks, hidden Oracle suites)"
    requires_docker = False

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]:
        items = [_to_instance(t) for t in TASKS]
        if task_ids:
            wanted = set(task_ids)
            items = [t for t in items if t.task_id in wanted]
        elif preset == "quick":
            wanted = set(QUICK_IDS)
            items = [t for t in items if t.task_id in wanted]
        if limit is not None and limit > 0:
            items = items[:limit]
        return items

    def prepare_workspace(
        self,
        task: TaskInstance,
        run_root: Path,
        trial_home: Path,
    ) -> WorkspaceHandle:
        _ = (task, trial_home)
        repo_dir = run_root / "repo"
        build_cleanroom_repo(repo_dir)
        base_sha = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            text=True,
            capture_output=True,
            check=True,
        ).stdout.strip()
        return WorkspaceHandle(repo_dir=repo_dir, base_commit=base_sha)

    def score_patch_or_workspace(
        self,
        task: TaskInstance,
        snapshot: SnapshotArtifact,
        scratch_parent: Path,
    ) -> JudgeVerdict:
        scratch_parent.mkdir(parents=True, exist_ok=True)
        judge_dir = Path(tempfile.mkdtemp(prefix=f"judge-clean-{task.task_id}-", dir=str(scratch_parent)))
        try:
            scored_repo = judge_dir / "repo"
            fresh_ref = judge_dir / "ref"
            shutil.copytree(snapshot.repo_dir, scored_repo, symlinks=True)
            build_cleanroom_repo(fresh_ref)

            # Restore authentic baseline smoke test so agent edits cannot weaken regression checks
            (scored_repo / "tests").mkdir(exist_ok=True)
            shutil.copy2(fresh_ref / "tests/test_baseline_smoke.py", scored_repo / "tests/test_baseline_smoke.py")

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
            oracle_name = str(task.metadata["oracle_test_name"])
            oracle_path = scored_repo / "tests" / oracle_name
            oracle_path.write_text(get_oracle_test_source(oracle_name), encoding="utf-8")
            oracle_proc = subprocess.run(
                ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", oracle_name],
                cwd=str(scored_repo),
                env=env,
                text=True,
                capture_output=True,
                timeout=60,
                check=False,
            )
            base_ok = base_proc.returncode == 0
            oracle_ok = oracle_proc.returncode == 0
            tail = ((oracle_proc.stdout or "") + "\n" + (oracle_proc.stderr or "")).strip()[-1200:]
            return JudgeVerdict(
                passed=bool(base_ok and oracle_ok),
                baseline_passed=base_ok,
                oracle_passed=oracle_ok,
                output_tail=tail,
                details={"oracle_test_name": oracle_name},
            )
        finally:
            shutil.rmtree(judge_dir, ignore_errors=True)

    def doctor_check(self, check_docker: bool = False) -> dict[str, Any]:
        _ = check_docker
        with tempfile.TemporaryDirectory(prefix="doctor-cleanroom-") as tmp:
            root = Path(tmp)
            tasks = self.load_tasks("quick")
            ws = self.prepare_workspace(tasks[0], root / "run", root / "home")
            snap = SnapshotArtifact(
                label="initial",
                repo_dir=ws.repo_dir,
                commit_sha=ws.base_commit,
                patch_diff="",
                changed_files=(),
            )
            verdict = self.score_patch_or_workspace(tasks[0], snap, root)
            ok = verdict.baseline_passed and not verdict.oracle_passed
            return {
                "adapter": self.name,
                "ok": ok,
                "tasks_available": len(TASKS),
                "detail": "baseline PASS + hidden oracle RED verified" if ok else verdict.output_tail[:200],
            }
