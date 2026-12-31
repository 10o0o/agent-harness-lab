#!/usr/bin/env python3
"""Official Terminal-Bench / Harbor adapter (`task.toml`+`instruction.md` & legacy `task.yaml`, Docker bridged)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path
from typing import Any, Literal

from adapters.base import (
    DATASETS_CACHE,
    DEFAULT_SEED,
    SocketCommandBridge,
    docker_info,
    init_git_repo,
    stratified_sample,
    write_bridge_shim,
)
from core.cleanroom_net import docker_add_host_block_args
from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle

TBENCH_REPO_URLS = (
    "https://github.com/laude-institute/terminal-bench-2.git",
    "https://github.com/laude-institute/terminal-bench.git",
)
DEFAULT_TBENCH_DIR = DATASETS_CACHE / "terminal-bench"


def ensure_tbench_dataset(cache_dir: Path = DEFAULT_TBENCH_DIR) -> Path:
    if (cache_dir / "tasks").is_dir() or any(cache_dir.glob("*/task.toml")) or any(cache_dir.glob("*/task.yaml")):
        return cache_dir
    cache_dir.parent.mkdir(parents=True, exist_ok=True)
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    last_err = ""
    for url in TBENCH_REPO_URLS:
        proc = subprocess.run(
            ["git", "clone", "--depth=1", url, str(cache_dir)],
            text=True,
            capture_output=True,
            timeout=300,
            check=False,
        )
        if proc.returncode == 0:
            return cache_dir
        last_err = proc.stderr[-300:]
        if cache_dir.exists():
            shutil.rmtree(cache_dir, ignore_errors=True)
    raise RuntimeError(f"Failed cloning Terminal-Bench dataset: {last_err}")


def _parse_simple_yaml_fields(yaml_text: str) -> dict[str, str]:
    """Minimal zero-dependency parser for legacy `task.yaml` instruction/category/difficulty fields."""
    out: dict[str, str] = {}
    lines = yaml_text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^([a-zA-Z0-9_]+):\s*(.*)$", line)
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if val in ("|", "|-", ">", ">-"):
            block: list[str] = []
            i += 1
            while i < len(lines) and (lines[i].startswith("  ") or lines[i].strip() == ""):
                block.append(lines[i][2:] if lines[i].startswith("  ") else "")
                i += 1
            out[key] = "\n".join(block).strip()
            continue
        out[key] = val.strip("'\"")
        i += 1
    return out


def _load_tbench_task_dir(task_dir: Path) -> TaskInstance | None:
    slug = task_dir.name
    toml_file = task_dir / "task.toml"
    yaml_file = task_dir / "task.yaml"

    if toml_file.is_file():
        cfg = tomllib.loads(toml_file.read_text(encoding="utf-8"))
        meta = cfg.get("metadata") if isinstance(cfg.get("metadata"), dict) else {}
        inst_file = task_dir / "instruction.md"
        instruction = inst_file.read_text(encoding="utf-8").strip() if inst_file.is_file() else ""
        dockerfile_dir = task_dir / "environment" if (task_dir / "environment/Dockerfile").is_file() else task_dir
        test_entry = "tests/test.sh" if (task_dir / "tests/test.sh").is_file() else "tests/test_outputs.py"
        diff = str(meta.get("difficulty") or cfg.get("difficulty") or "medium").lower()
        cat = str(meta.get("category") or cfg.get("category") or "terminal-bench")
        timeout = int(float((cfg.get("agent") or {}).get("timeout_sec", 600)))
        verifier_timeout = int(float((cfg.get("verifier") or {}).get("timeout_sec", 600)))
        fmt = "harbor"
    elif yaml_file.is_file():
        fields = _parse_simple_yaml_fields(yaml_file.read_text(encoding="utf-8"))
        instruction = fields.get("instruction", "")
        dockerfile_dir = task_dir
        test_entry = "run-tests.sh" if (task_dir / "run-tests.sh").is_file() else "tests/test_outputs.py"
        diff = fields.get("difficulty", "medium").lower()
        cat = fields.get("category", "terminal-bench")
        timeout = int(float(fields.get("max_agent_timeout_sec", "600") or 600))
        verifier_timeout = int(float(fields.get("max_test_timeout_sec", "600") or 600))
        fmt = "v1"
    else:
        return None

    if not instruction or not (dockerfile_dir / "Dockerfile").is_file():
        return None

    tier = 1 if diff == "easy" else (3 if diff == "hard" else 2)
    prompt = (
        f"Terminal-Bench 격리 컨테이너 과제(`{slug}`)를 완수하라.\n"
        "- 이 과제의 실행 환경은 격리된 Docker 컨테이너 내부(`/app`)다.\n"
        "- 컨테이너 내부에서 명령을 실행하려면 셸 도구로 `tbench-exec \"<명령>\"`을 사용하라(예: `tbench-exec \"ls -la /app\"`).\n"
        "- 최종 채점은 컨테이너 상태를 직접 검사하므로 모든 변경·빌드·설정은 반드시 `tbench-exec`으로 컨테이너 안에 반영해야 한다.\n\n"
        f"## Task Instruction\n{instruction}\n"
    )
    return TaskInstance(
        task_id=slug,
        dataset="tbench",
        tier=tier,
        category=cat,
        title=f"[TB] {slug}",
        prompt=prompt,
        verify_cmd='tbench-exec "ls -la /app"',
        timeout_sec=min(1200, max(300, timeout)),
        language="shell",
        metadata={
            "slug": slug,
            "format": fmt,
            "task_dir": str(task_dir),
            "dockerfile_dir": str(dockerfile_dir),
            "test_entry": test_entry,
            "difficulty": diff,
            "verifier_timeout_sec": min(3600, max(600, verifier_timeout)),
        },
    )


class TerminalBenchAdapter:
    name = "tbench"
    description = "Terminal-Bench / Harbor Docker OS-environment tasks (`task.toml`/`task.yaml` + isolated `tbench-exec` bridge)"
    requires_docker = True

    def __init__(self, dataset_dir: Path | None = None, seed: int = DEFAULT_SEED) -> None:
        env_d = os.environ.get("TBENCH_DATASET_DIR")
        self.dataset_dir = dataset_dir or (Path(env_d) if env_d else DEFAULT_TBENCH_DIR)
        self.seed = seed

    def _discover_tasks(self) -> list[TaskInstance]:
        root = ensure_tbench_dataset(self.dataset_dir)
        search_root = root / "tasks" if (root / "tasks").is_dir() else root
        out: list[TaskInstance] = []
        for child in sorted(search_root.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            task = _load_tbench_task_dir(child)
            if task is not None:
                out.append(task)
        return out

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]:
        all_tasks = self._discover_tasks()
        if task_ids:
            wanted = set(task_ids)
            selected = [t for t in all_tasks if t.task_id in wanted]
            return selected[:limit] if (limit and limit > 0) else selected

        if preset == "full":
            selected = all_tasks
        else:
            buckets: dict[str, list[TaskInstance]] = {}
            for t in all_tasks:
                buckets.setdefault(f"{t.category}:{t.tier}", []).append(t)
            target_n = 4 if preset == "quick" else 15
            selected = stratified_sample(buckets, target_n, seed=self.seed)

        return selected[:limit] if (limit and limit > 0) else selected

    def prepare_workspace(
        self,
        task: TaskInstance,
        run_root: Path,
        trial_home: Path,
    ) -> WorkspaceHandle:
        ok_docker, dinfo = docker_info()
        if not ok_docker:
            raise RuntimeError(f"Docker is required for Terminal-Bench: {dinfo}")

        slug = str(task.metadata["slug"])
        dockerfile_dir = Path(task.metadata["dockerfile_dir"])
        image_tag = f"agent-bench-tbench-{re.sub(r'[^a-z0-9_.-]+', '-', slug.lower())}:latest"

        # Reuse existing image tag when already built (avoids slow rebuilds after `docker builder prune`)
        has_img = subprocess.run(["docker", "image", "inspect", image_tag], capture_output=True, check=False).returncode == 0
        if not has_img:
            build_proc = subprocess.run(
                ["docker", "build", "-t", image_tag, str(dockerfile_dir)],
                text=True,
                capture_output=True,
                timeout=600,
                check=False,
            )
            if build_proc.returncode != 0:
                raise RuntimeError(f"docker build failed for {slug}: {build_proc.stderr[-400:]}")

        # Launch isolated detached container (GitHub/benchmark domains blackholed; PyPI kept for uvx test.sh)
        run_proc = subprocess.run(
            ["docker", "run", "-d", "--rm", *docker_add_host_block_args(), image_tag, "sleep", "infinity"],
            text=True,
            capture_output=True,
            timeout=60,
            check=True,
        )
        cid = run_proc.stdout.strip()

        # Prepare host git repo mirror (read-only snapshot of /app if present) so OpenCode has a valid cwd
        repo_dir = run_root / "repo"
        repo_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(["docker", "cp", f"{cid}:/app/.", str(repo_dir)], capture_output=True, check=False)
        (repo_dir / ".tbench-readme.txt").write_text(
            f"Terminal-Bench container task `{slug}`. Execute commands inside the live container via `tbench-exec`.\n",
            encoding="utf-8",
        )
        base_sha = init_git_repo(repo_dir, message=f"tbench mirror {slug}")

        # Start scoped per-container socket bridge (zero host docker.sock exposure inside bwrap!)
        sock_path = run_root / "tb.sock"

        def _exec_in_container(argv: list[str]) -> tuple[int, str, str]:
            if not argv:
                return 2, "", "usage: tbench-exec <command...>\n"
            shell_cmd = argv[0] if len(argv) == 1 else " ".join(argv)
            proc = subprocess.run(
                ["docker", "exec", cid, "bash", "-lc", shell_cmd],
                text=True,
                capture_output=True,
                timeout=180,
                check=False,
            )
            return proc.returncode, proc.stdout or "", proc.stderr or ""

        bridge = SocketCommandBridge(sock_path, _exec_in_container)
        write_bridge_shim(trial_home / ".local/bin/tbench-exec", bridge.sock_path)

        def _stop_container() -> None:
            subprocess.run(["docker", "rm", "-f", cid], capture_output=True, check=False)

        return WorkspaceHandle(
            repo_dir=repo_dir,
            base_commit=base_sha,
            container_id=cid,
            extra_binds=bridge.extra_binds,
            cleanup_callbacks=[_stop_container, bridge.close],
        )

    def score_patch_or_workspace(
        self,
        task: TaskInstance,
        snapshot: SnapshotArtifact,
        scratch_parent: Path,
    ) -> JudgeVerdict:
        _ = scratch_parent
        cid = snapshot.container_id
        if not cid:
            return JudgeVerdict(
                passed=False,
                baseline_passed=False,
                oracle_passed=False,
                output_tail="Missing live container_id for Terminal-Bench verification",
            )

        task_dir = Path(task.metadata["task_dir"])
        tests_dir = task_dir / "tests"
        fmt = str(task.metadata.get("format", "harbor"))

        # Inject withheld tests ONLY after agent execution has completed
        # First restore `/etc/hosts` inside the container (truncate+write in place to avoid EBUSY on bind mount)
        # so official Harbor `test.sh` can fetch `uv` release binaries from github.com/astral-sh/uv during grading.
        subprocess.run(
            [
                "docker",
                "exec",
                cid,
                "bash",
                "-c",
                "if [ -f /etc/hosts ]; then "
                "grep -vE '^(127\\.0\\.0\\.1|::1)[[:space:]]+.*(github|githubusercontent|gitlab|bitbucket|codeberg|huggingface|snorkel|tbench\\.ai)' /etc/hosts > /tmp/.clean_hosts || true; "
                "cat /tmp/.clean_hosts > /etc/hosts && rm -f /tmp/.clean_hosts; "
                "fi",
            ],
            capture_output=True,
            check=False,
        )
        subprocess.run(["docker", "exec", cid, "mkdir", "-p", "/tests", "/logs/verifier"], capture_output=True, check=False)
        if tests_dir.is_dir():
            subprocess.run(["docker", "cp", f"{tests_dir}/.", f"{cid}:/tests/"], capture_output=True, check=True)
        run_tests_sh = task_dir / "run-tests.sh"
        if run_tests_sh.is_file():
            subprocess.run(["docker", "cp", str(run_tests_sh), f"{cid}:/tests/run-tests.sh"], capture_output=True, check=True)

        if fmt == "harbor" and (tests_dir / "test.sh").is_file():
            verify_shell = "chmod +x /tests/test.sh && TEST_DIR=/tests bash /tests/test.sh"
        elif run_tests_sh.is_file():
            verify_shell = "chmod +x /tests/run-tests.sh && TEST_DIR=/tests bash /tests/run-tests.sh"
        else:
            verify_shell = "pytest -rA /tests/test_outputs.py"

        verifier_timeout = int(task.metadata.get("verifier_timeout_sec") or 600)
        try:
            proc = subprocess.run(
                ["docker", "exec", cid, "bash", "-lc", verify_shell],
                text=True,
                capture_output=True,
                timeout=verifier_timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            tail = ((exc.stdout or b"").decode("utf-8", errors="ignore") if isinstance(exc.stdout, bytes) else (exc.stdout or ""))
            return JudgeVerdict(
                passed=False,
                baseline_passed=False,
                oracle_passed=False,
                output_tail=(tail + f"\nVERIFIER_TIMEOUT_{verifier_timeout}S")[-1200:],
                details={"format": fmt, "verifier_timeout": True, "timeout_sec": verifier_timeout},
            )
        # Harbor test.sh writes binary reward `1` or `0` to `/logs/verifier/reward.txt`
        reward_proc = subprocess.run(
            ["docker", "exec", cid, "cat", "/logs/verifier/reward.txt"],
            text=True,
            capture_output=True,
            check=False,
        )
        reward_txt = reward_proc.stdout.strip() if reward_proc.returncode == 0 else ""
        if reward_txt in ("1", "1.0", "true"):
            passed = True
        elif reward_txt in ("0", "0.0", "false"):
            passed = False
        else:
            passed = proc.returncode == 0

        tail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-1200:]
        return JudgeVerdict(
            passed=passed,
            baseline_passed=passed,
            oracle_passed=passed,
            output_tail=tail,
            details={"format": fmt, "returncode": proc.returncode, "reward": reward_txt or None},
        )

    def doctor_check(self, check_docker: bool = False) -> dict[str, Any]:
        cached = (self.dataset_dir / "tasks").is_dir() or any(self.dataset_dir.glob("*/task.toml"))
        ok_docker, dinfo = docker_info() if check_docker else (True, "not checked")
        n_tasks = len(self._discover_tasks()) if cached else 0
        return {
            "adapter": self.name,
            "ok": ok_docker,
            "dataset_cached": cached,
            "cached_tasks": n_tasks,
            "docker": dinfo,
            "detail": (
                f"cached={n_tasks} tasks (clones Harbor/Terminal-Bench on first run), docker={dinfo}"
                if ok_docker
                else f"docker required: {dinfo}"
            ),
        }
