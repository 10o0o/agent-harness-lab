#!/usr/bin/env python3
"""Official SWE-bench Pro V2 adapter (`scaleapi/SWE-bench_Pro-os` Harbor tasks + `ghcr.io` Docker replay judge)."""

from __future__ import annotations

import json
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
    docker_info,
    init_git_repo,
    stratified_sample,
)
from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle

SWEBP_REPO_URL = "https://github.com/scaleapi/SWE-bench_Pro-os.git"
DEFAULT_SWEBP_DIR = DATASETS_CACHE / "SWE-bench_Pro-os"
DIFF_FILE_RE = re.compile(r"^diff --git a/(.+?) b/", re.MULTILINE)


def ensure_swebench_pro_repo(cache_dir: Path = DEFAULT_SWEBP_DIR) -> Path:
    if (cache_dir / "v2" / "tasks").is_dir() and (cache_dir / "v2" / "hard51_ids.txt").is_file():
        return cache_dir
    cache_dir.parent.mkdir(parents=True, exist_ok=True)
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    proc = subprocess.run(
        ["git", "clone", "--depth=1", SWEBP_REPO_URL, str(cache_dir)],
        text=True,
        capture_output=True,
        timeout=300,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Failed cloning SWE-bench_Pro-os: {proc.stderr[-300:]}")
    return cache_dir


def _repo_from_instance_id(instance_id: str) -> str:
    # instance_owner__repo-<sha>[-v<env>]
    body = instance_id[len("instance_") :] if instance_id.startswith("instance_") else instance_id
    if "__" not in body:
        return body
    owner, rest = body.split("__", 1)
    repo = re.split(r"-[0-9a-f]{40}", rest, maxsplit=1)[0]
    return f"{owner}/{repo}"


def _infer_language(repo: str, tests_config: dict[str, Any]) -> str:
    raw = str(tests_config.get("selected_test_files_to_run") or "")
    rlow = repo.lower()
    if any(k in rlow for k in ("ansible", "openlibrary", "qutebrowser")):
        return "python"
    if any(k in rlow for k in ("flipt", "teleport", "vuls", "navidrome")):
        return "go"
    if "tutanota" in rlow or ".ts" in raw:
        return "ts"
    if any(k in rlow for k in ("nodebb", "element-web", "webclients")) or ".js" in raw:
        return "js"
    return "unknown"


def _load_pro_task_dir(task_dir: Path, hard_ids: set[str]) -> TaskInstance | None:
    iid = task_dir.name
    toml_file = task_dir / "task.toml"
    inst_file = task_dir / "instruction.md"
    tests_dir = task_dir / "tests"
    if not (toml_file.is_file() and inst_file.is_file() and (tests_dir / "test.sh").is_file()):
        return None

    cfg = tomllib.loads(toml_file.read_text(encoding="utf-8"))
    env_cfg = cfg.get("environment") if isinstance(cfg.get("environment"), dict) else {}
    agent_cfg = cfg.get("agent") if isinstance(cfg.get("agent"), dict) else {}
    image = str(env_cfg.get("docker_image") or f"ghcr.io/scaleapi/swe-bench_pro-v2:{iid}")
    timeout = int(float(agent_cfg.get("timeout_sec") or 1800))

    tests_cfg_path = tests_dir / "config.json"
    tests_cfg: dict[str, Any] = {}
    if tests_cfg_path.is_file():
        try:
            tests_cfg = json.loads(tests_cfg_path.read_text(encoding="utf-8"))
        except ValueError:
            tests_cfg = {}

    repo = _repo_from_instance_id(iid)
    lang = _infer_language(repo, tests_cfg)
    is_hard = iid in hard_ids
    instruction = inst_file.read_text(encoding="utf-8").strip()
    gold_path = task_dir / "solution" / "gold_patch.diff"
    n_files = 1
    if gold_path.is_file():
        n_files = max(1, len(set(DIFF_FILE_RE.findall(gold_path.read_text(encoding="utf-8", errors="ignore")))))

    prompt = (
        f"다음 오픈소스 저장소(`{repo}`, 언어: `{lang}`)의 SWE-bench Pro V2 과제를 해결하라.\n"
        "- 저장소 코드를 직접 탐색해 원인을 특정하고, 요구사항과 인터페이스를 모두 충족하도록 수정하라.\n"
        "- 환경 의존 도구가 호스트에 없는 경우 정적 분석·구문 검증 및 가용 로컬 테스트로 검증하라.\n\n"
        f"{instruction}\n"
    )
    return TaskInstance(
        task_id=iid,
        dataset="swebench_pro",
        tier=3 if is_hard else 2,
        category=f"swebpro-{lang}-{'hard' if is_hard else 'std'}",
        title=f"[Pro{'-H' if is_hard else ''}] {repo}: {iid[:40]}",
        prompt=prompt,
        verify_cmd="git diff --check",
        timeout_sec=min(1800, max(600, timeout)),
        language=lang,
        metadata={
            "instance_id": iid,
            "repo": repo,
            "language": lang,
            "hard": is_hard,
            "gold_file_count": n_files,
            "docker_image": image,
            "task_dir": str(task_dir),
            "tests_dir": str(tests_dir),
        },
    )


class SWEBenchProAdapter:
    name = "swebench_pro"
    description = "SWE-bench Pro V2 (scaleapi/SWE-bench_Pro-os, 642 tasks / HARD-51, official GHCR Docker replay judge)"
    requires_docker = True

    def __init__(self, dataset_dir: Path | None = None, seed: int = DEFAULT_SEED) -> None:
        env_d = os.environ.get("SWEBENCH_PRO_DIR")
        self.dataset_dir = dataset_dir or (Path(env_d) if env_d else DEFAULT_SWEBP_DIR)
        self.seed = seed

    def _discover_tasks(self) -> tuple[list[TaskInstance], set[str]]:
        root = ensure_swebench_pro_repo(self.dataset_dir)
        hard_file = root / "v2" / "hard51_ids.txt"
        hard_ids = {ln.strip() for ln in hard_file.read_text(encoding="utf-8").splitlines() if ln.strip()}
        tasks_root = root / "v2" / "tasks"
        out: list[TaskInstance] = []
        for child in sorted(tasks_root.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            task = _load_pro_task_dir(child, hard_ids)
            if task is not None:
                out.append(task)
        return out, hard_ids

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]:
        all_tasks, _ = self._discover_tasks()
        if task_ids:
            wanted = set(task_ids)
            selected = [t for t in all_tasks if t.task_id in wanted]
            return selected[:limit] if (limit and limit > 0) else selected

        if preset == "full":
            selected = all_tasks
        else:
            # Default `quick` (4) and `core` (12) sample from official HARD-51 stratified by repo/language
            hard_tasks = [t for t in all_tasks if t.metadata.get("hard")]
            pool = hard_tasks or all_tasks
            buckets: dict[str, list[TaskInstance]] = {}
            for t in pool:
                buckets.setdefault(f"{t.language}:{t.metadata['repo']}", []).append(t)
            target_n = 4 if preset == "quick" else 12
            selected = stratified_sample(buckets, target_n, seed=self.seed)

        return selected[:limit] if (limit and limit > 0) else selected

    def prepare_workspace(
        self,
        task: TaskInstance,
        run_root: Path,
        trial_home: Path,
    ) -> WorkspaceHandle:
        _ = trial_home
        ok_docker, dinfo = docker_info()
        if not ok_docker:
            raise RuntimeError(f"Docker is required for SWE-bench Pro: {dinfo}")

        image = str(task.metadata["docker_image"])
        has = subprocess.run(["docker", "image", "inspect", image], capture_output=True, check=False).returncode == 0
        if not has:
            pull = subprocess.run(["docker", "pull", "-q", image], text=True, capture_output=True, timeout=600, check=False)
            if pull.returncode != 0:
                raise RuntimeError(f"docker pull failed for {image}: {pull.stderr[-300:]}")

        create = subprocess.run(
            ["docker", "create", image, "sleep", "1"],
            text=True,
            capture_output=True,
            timeout=60,
            check=True,
        )
        cid = create.stdout.strip()
        repo_dir = run_root / "repo"
        if repo_dir.exists():
            shutil.rmtree(repo_dir)
        repo_dir.mkdir(parents=True, exist_ok=True)
        try:
            copied = False
            for src_path in ("/app/.", "/testbed/."):
                cp = subprocess.run(
                    ["docker", "cp", f"{cid}:{src_path}", str(repo_dir)],
                    text=True,
                    capture_output=True,
                    timeout=300,
                    check=False,
                )
                if cp.returncode == 0 and any(repo_dir.iterdir()):
                    copied = True
                    break
            if not copied:
                raise RuntimeError(f"Failed copying /app or /testbed from {image}")
        finally:
            subprocess.run(["docker", "rm", "-f", cid], capture_output=True, check=False)

        # Preserve sanitised git checkout if present; otherwise initialise clean baseline repo
        if (repo_dir / ".git").exists():
            sha_proc = subprocess.run(
                ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
                text=True,
                capture_output=True,
                check=False,
            )
            base_sha = sha_proc.stdout.strip() if sha_proc.returncode == 0 else init_git_repo(repo_dir)
        else:
            base_sha = init_git_repo(repo_dir, message=f"swebench-pro base {task.task_id}")
        return WorkspaceHandle(repo_dir=repo_dir, base_commit=base_sha)

    def score_patch_or_workspace(
        self,
        task: TaskInstance,
        snapshot: SnapshotArtifact,
        scratch_parent: Path,
    ) -> JudgeVerdict:
        ok_docker, ver_or_err = docker_info()
        if not ok_docker:
            return JudgeVerdict(
                passed=False,
                baseline_passed=False,
                oracle_passed=False,
                output_tail=f"Docker unavailable for SWE-bench Pro evaluation: {ver_or_err}",
                details={"docker_error": ver_or_err},
            )

        image = str(task.metadata["docker_image"])
        tests_dir = Path(task.metadata["tests_dir"])
        scratch_parent.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory(prefix="judge-swebpro-", dir=str(scratch_parent)) as tmp:
            jdir = Path(tmp)
            eval_dir = jdir / "eval"
            logs_dir = jdir / "logs"
            eval_dir.mkdir(parents=True, exist_ok=True)
            logs_dir.mkdir(parents=True, exist_ok=True)
            logs_dir.chmod(0o777)

            model_patch_file = eval_dir / "model.patch"
            model_patch_file.write_text(snapshot.patch_diff or "", encoding="utf-8")

            replay_sh = eval_dir / "replay.sh"
            replay_sh.write_text(
                "#!/usr/bin/env bash\n"
                "set -uo pipefail\n"
                "cd /app 2>/dev/null || cd /testbed 2>/dev/null || { echo 'NO_REPO_DIR' >&2; exit 101; }\n"
                "rm -f .git/index.lock 2>/dev/null || true\n"
                "if [ -s /eval/model.patch ]; then\n"
                "  git apply --whitespace=nowarn -v /eval/model.patch || { echo 'MODEL_PATCH_APPLY_FAILED' >&2; exit 102; }\n"
                "fi\n"
                "bash /tests/test.sh\n",
                encoding="utf-8",
            )
            replay_sh.chmod(0o755)

            proc = subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "-v",
                    f"{eval_dir}:/eval:ro",
                    "-v",
                    f"{tests_dir}:/tests:ro",
                    "-v",
                    f"{logs_dir}:/logs/verifier",
                    image,
                    "bash",
                    "/eval/replay.sh",
                ],
                text=True,
                capture_output=True,
                timeout=600,
                check=False,
            )

            reward_file = logs_dir / "reward.txt"
            reward_txt = reward_file.read_text(encoding="utf-8").strip() if reward_file.is_file() else ""
            output_json = logs_dir / "output.json"
            parsed_tests = 0
            passed_tests = 0
            if output_json.is_file():
                try:
                    data = json.loads(output_json.read_text(encoding="utf-8"))
                    tests = data.get("tests") or []
                    parsed_tests = len(tests)
                    passed_tests = sum(1 for t in tests if t.get("status") == "PASSED")
                except ValueError:
                    pass

            if proc.returncode == 102:
                passed = False
                grade_mode = "patch_apply_failed"
            elif reward_txt in ("1", "1.0", "true"):
                passed = True
                grade_mode = "harbor_reward"
            elif reward_txt in ("0", "0.0", "false"):
                passed = False
                grade_mode = "harbor_reward"
            else:
                passed = proc.returncode == 0
                grade_mode = "exit_code"

            combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
            return JudgeVerdict(
                passed=passed,
                baseline_passed=passed,
                oracle_passed=passed,
                output_tail=combined[-1200:],
                details={
                    "docker_image": image,
                    "returncode": proc.returncode,
                    "reward": reward_txt or None,
                    "grade_mode": grade_mode,
                    "parsed_tests": parsed_tests,
                    "passed_tests": passed_tests,
                },
            )

    def doctor_check(self, check_docker: bool = False) -> dict[str, Any]:
        cached = (self.dataset_dir / "v2" / "tasks").is_dir()
        ok_docker, dinfo = docker_info() if check_docker else (True, "not checked")
        n_tasks, n_hard = (0, 0)
        if cached:
            tasks, hard_ids = self._discover_tasks()
            n_tasks, n_hard = len(tasks), len(hard_ids)
        return {
            "adapter": self.name,
            "ok": ok_docker,
            "dataset_cached": cached,
            "cached_tasks": n_tasks,
            "hard_tasks": n_hard,
            "docker": dinfo,
            "detail": (
                f"cached={n_tasks} tasks (hard={n_hard}), docker={dinfo}"
                if ok_docker
                else f"docker required: {dinfo}"
            ),
        }
