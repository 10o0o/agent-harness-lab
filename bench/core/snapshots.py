#!/usr/bin/env python3
"""Pre-final-review and post-final-review workspace snapshot extraction."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from core.models import SnapshotArtifact, WorkspaceHandle


def _git_stdout(repo_dir: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    return proc.stdout if proc.returncode == 0 else ""


def read_first_finalize_marker(trial_home: Path) -> dict[str, Any] | None:
    marker = trial_home / ".local/state/opencode/delegation-gate/first_finalize.json"
    if not marker.is_file():
        return None
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except ValueError:
        return None


def capture_workspace_snapshot(
    workspace: WorkspaceHandle,
    label: str = "final",
    *,
    commit_sha: str | None = None,
    export_dir: Path | None = None,
) -> SnapshotArtifact:
    """Capture a git diff patch (relative to base_commit) and optional clean tree copy."""
    repo_dir = workspace.repo_dir
    base = workspace.base_commit

    if commit_sha:
        patch_diff = _git_stdout(repo_dir, "diff", f"{base}..{commit_sha}")
        changed = tuple(
            line.strip()
            for line in _git_stdout(repo_dir, "diff", "--name-only", f"{base}..{commit_sha}").splitlines()
            if line.strip()
        )
        snap_repo = repo_dir
        if export_dir is not None:
            if export_dir.exists():
                shutil.rmtree(export_dir)
            export_dir.mkdir(parents=True, exist_ok=True)
            archive = subprocess.run(
                ["git", "-C", str(repo_dir), "archive", "--format=tar", commit_sha],
                capture_output=True,
                check=False,
            )
            if archive.returncode == 0:
                import io
                import sys
                import tarfile

                with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tar:
                    if sys.version_info >= (3, 12):
                        tar.extractall(export_dir, filter="fully_trusted")
                    else:
                        tar.extractall(export_dir)
                snap_repo = export_dir
        return SnapshotArtifact(
            label=label,
            repo_dir=snap_repo,
            commit_sha=commit_sha,
            patch_diff=patch_diff,
            changed_files=changed,
            container_id=workspace.container_id,
        )

    # Capture current working tree + committed changes relative to base_commit,
    # including newly created untracked non-ignored files without mutating `.git/index`.
    tracked_changed = [
        line.strip()
        for line in _git_stdout(repo_dir, "diff", "--name-only", base).splitlines()
        if line.strip()
    ]
    untracked = [
        line.strip()
        for line in _git_stdout(repo_dir, "ls-files", "--others", "--exclude-standard").splitlines()
        if line.strip() and "__pycache__" not in line and not line.endswith(".pyc")
    ]
    if untracked:
        import os
        import tempfile

        git_index = repo_dir / ".git" / "index"
        with tempfile.TemporaryDirectory(prefix="snap-idx-") as tmp_dir:
            tmp_index = Path(tmp_dir) / "index"
            if git_index.is_file():
                shutil.copy2(git_index, tmp_index)
            env = dict(os.environ)
            env["GIT_INDEX_FILE"] = str(tmp_index)
            subprocess.run(
                ["git", "-C", str(repo_dir), "add", "-N", "--", *untracked],
                env=env,
                capture_output=True,
                timeout=30,
                check=False,
            )
            diff_proc = subprocess.run(
                ["git", "-C", str(repo_dir), "diff", base],
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
                check=False,
            )
            patch_diff = diff_proc.stdout if diff_proc.returncode == 0 else _git_stdout(repo_dir, "diff", base)
    else:
        patch_diff = _git_stdout(repo_dir, "diff", base)
    changed = tuple(sorted(set(tracked_changed + untracked)))
    head_sha = _git_stdout(repo_dir, "rev-parse", "HEAD").strip() or None
    return SnapshotArtifact(
        label=label,
        repo_dir=repo_dir,
        commit_sha=head_sha,
        patch_diff=patch_diff,
        changed_files=changed,
        container_id=workspace.container_id,
    )


def extract_pre_and_post_snapshots(
    workspace: WorkspaceHandle,
    trial_home: Path,
    run_root: Path,
) -> tuple[SnapshotArtifact | None, SnapshotArtifact, int | None]:
    """Return `(pre_final_review_snapshot, post_final_review_snapshot, first_finalize_ts_ms)`."""
    post_snap = capture_workspace_snapshot(workspace, label="post_final_review")
    marker = read_first_finalize_marker(trial_home)
    if not marker or not marker.get("head"):
        return None, post_snap, None

    pre_head = str(marker["head"])
    ts_ms = int(marker["ts_ms"]) if marker.get("ts_ms") is not None else None
    pre_export = run_root / "pre_final_review_tree"
    pre_snap = capture_workspace_snapshot(
        workspace,
        label="pre_final_review",
        commit_sha=pre_head,
        export_dir=pre_export,
    )
    return pre_snap, post_snap, ts_ms
