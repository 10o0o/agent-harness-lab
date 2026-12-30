#!/usr/bin/env python3
"""P0-2 Fullstack Invariant Cleanroom v2 adapter (Docker 0 GB, Python + Node 3-layer E2E)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Literal

from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle
from fullstack_fixtures import FULLSTACK_TASKS, FullstackTask, build_fullstack_v2_repo
from fullstack_oracles import FULLSTACK_ORACLES

VERIFY_CMD = "python3 -m unittest discover -s tests -p 'test_*.py' && node --test frontend/*.test.mjs"


def _to_instance(t: FullstackTask) -> TaskInstance:
    return TaskInstance(
        task_id=t.task_id,
        dataset="fullstack_v2",
        tier=t.tier,
        category=t.category,
        title=t.title,
        prompt=t.prompt,
        verify_cmd=VERIFY_CMD,
        timeout_sec=t.timeout_sec,
        language="python+js",
        metadata={"oracle_key": t.oracle_key},
    )


class FullstackV2Adapter:
    name = "fullstack_v2"
    description = "Docker-free 3-layer Fullstack (SQLite + Python HTTP + Node ESM) invariant suite (4 tasks)"
    requires_docker = False

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]:
        items = [_to_instance(t) for t in FULLSTACK_TASKS]
        if task_ids:
            wanted = set(task_ids)
            items = [t for t in items if t.task_id in wanted]
        elif preset == "quick":
            items = items[:2]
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
        build_fullstack_v2_repo(repo_dir)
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
        judge_dir = Path(tempfile.mkdtemp(prefix=f"judge-fs2-{task.task_id[:12]}-", dir=str(scratch_parent)))
        try:
            scored_repo = judge_dir / "repo"
            fresh_ref = judge_dir / "ref"
            shutil.copytree(snapshot.repo_dir, scored_repo, symlinks=True)
            build_fullstack_v2_repo(fresh_ref)

            # Restore authentic baseline smoke tests so agent edits cannot weaken them.
            (scored_repo / "tests").mkdir(exist_ok=True)
            shutil.copy2(fresh_ref / "tests/test_baseline_smoke.py", scored_repo / "tests/test_baseline_smoke.py")
            shutil.copy2(fresh_ref / "frontend/baseline.test.mjs", scored_repo / "frontend/baseline.test.mjs")

            env = {
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "HOME": str(judge_dir),
                "LANG": "C.UTF-8",
                "LC_ALL": "C.UTF-8",
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            base_py = subprocess.run(
                ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", "test_baseline_smoke.py"],
                cwd=str(scored_repo),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
                check=False,
            )
            base_js = subprocess.run(
                ["node", "--test", "frontend/baseline.test.mjs"],
                cwd=str(scored_repo),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
                check=False,
            )
            oracle_key = str(task.metadata["oracle_key"])
            oracle_name = f"test_oracle_{oracle_key}.py"
            (scored_repo / "tests" / oracle_name).write_text(FULLSTACK_ORACLES[oracle_key], encoding="utf-8")
            oracle_proc = subprocess.run(
                ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", oracle_name],
                cwd=str(scored_repo),
                env=env,
                text=True,
                capture_output=True,
                timeout=60,
                check=False,
            )
            base_ok = base_py.returncode == 0 and base_js.returncode == 0
            oracle_ok = oracle_proc.returncode == 0
            tail = ((oracle_proc.stdout or "") + "\n" + (oracle_proc.stderr or "")).strip()[-1400:]
            return JudgeVerdict(
                passed=bool(base_ok and oracle_ok),
                baseline_passed=base_ok,
                oracle_passed=oracle_ok,
                output_tail=tail,
                details={
                    "oracle_key": oracle_key,
                    "base_py_rc": base_py.returncode,
                    "base_js_rc": base_js.returncode,
                    "oracle_rc": oracle_proc.returncode,
                },
            )
        finally:
            shutil.rmtree(judge_dir, ignore_errors=True)

    def doctor_check(self, check_docker: bool = False) -> dict[str, Any]:
        _ = check_docker
        with tempfile.TemporaryDirectory(prefix="doctor-fs2-") as tmp:
            root = Path(tmp)
            tasks = self.load_tasks("full")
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
                "tasks_available": len(FULLSTACK_TASKS),
                "detail": "baseline PASS + 3-layer hidden oracle RED verified" if ok else verdict.output_tail[:200],
            }
