#!/usr/bin/env python3
"""Shared runtime hygiene, disk-guard, Docker image cleanup, and judge formatting helpers."""

from __future__ import annotations

import re
import shutil
import subprocess
from typing import Any

from core.models import TaskInstance

TEST_CMD_RE = re.compile(
    r"\b(?:pytest|py\.test|unittest|vitest|jest|pnpm\s+test|npm\s+test|yarn\s+test|bun\s+test|go\s+test|cargo\s+test)\b",
    re.I,
)
BUILD_CMD_RE = re.compile(
    r"\b(?:cython|setup\.py|pip\s+install|uv\s+(?:pip|sync|run)|python3?\s+setup\.py|gcc|clang|make\b|pnpm\s+(?:build|typecheck)|tsc\b)\b",
    re.I,
)


def classify_shell_command(cmd: str) -> str:
    if TEST_CMD_RE.search(cmd or ""):
        return "test_shell"
    if BUILD_CMD_RE.search(cmd or ""):
        return "build_shell"
    return "other_shell"


def check_disk_headroom(min_root_gb: float = 25.0, min_tmp_gb: float = 4.0) -> tuple[float, float]:
    """Verify `/` and `/tmp` free disk headroom before starting a Docker-backed benchmark task."""
    root_free = shutil.disk_usage("/").free / (1024 ** 3)
    tmp_free = shutil.disk_usage("/tmp").free / (1024 ** 3)
    if root_free < min_root_gb:
        raise RuntimeError(f"Disk guard triggered: / has only {root_free:.1f} GB free (< {min_root_gb:.1f} GB)")
    if tmp_free < min_tmp_gb:
        raise RuntimeError(f"Disk guard triggered: /tmp has only {tmp_free:.1f} GB free (< {min_tmp_gb:.1f} GB)")
    return round(root_free, 1), round(tmp_free, 1)


def cleanup_task_image(adapter_name: str, adapter: Any, task: TaskInstance) -> None:
    """Remove ONLY the benchmark task's Docker image to keep host disk usage flat (0 GB net)."""
    try:
        if hasattr(adapter, "cleanup_image"):
            adapter.cleanup_image(task)
            return
        if adapter_name in {"featurebench", "swebench_live", "swebench_pro"}:
            img = str(task.metadata.get("docker_image") or "")
            if img:
                subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)
        elif adapter_name == "tbench":
            slug = str(task.metadata.get("slug") or task.task_id)
            img = f"agent-bench-tbench-{re.sub(r'[^a-z0-9_.-]+', '-', slug.lower())}:latest"
            subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)
            subprocess.run(
                ["docker", "builder", "prune", "-f", "--filter", "until=1m"],
                capture_output=True,
                check=False,
            )
    except Exception:
        pass


def format_judge_detail(judge: dict[str, Any]) -> str:
    """Render a compact one-line human summary of a `JudgeVerdict` dict."""
    det = judge.get("details") if isinstance(judge.get("details"), dict) else {}
    if "tests_passed" in det and "tests_total" in det:
        return f"verify {det['tests_passed']}/{det['tests_total']}"
    if "verify_passed" in det and "verify_total" in det:
        return f"verify {det['verify_passed']}/{det['verify_total']}"
    if "f2p_passed" in det:
        f2p = f"F2P {det.get('f2p_passed', 0)}/{det.get('f2p_passed', 0) + det.get('f2p_failed', 0)}"
        p2p = f"P2P {det.get('p2p_passed', 0)}/{det.get('p2p_passed', 0) + det.get('p2p_failed', 0)}"
        return f"{f2p}, {p2p}"
    if det.get("grade_mode"):
        return str(det["grade_mode"])
    if det.get("verifier_timeout"):
        return "verifier_timeout"
    if det.get("reward") is not None:
        return f"reward={det['reward']}"
    return f"rc={det.get('returncode', '?')}"
