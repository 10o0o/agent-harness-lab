#!/usr/bin/env python3
"""Official Senior SWE-bench adapter (`snorkel-ai/senior-swe-bench-v2026.06`, Harbor native verifiers)."""

from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path
from typing import Any, Literal

from adapters.base import (
    DATASETS_CACHE,
    SocketCommandBridge,
    docker_info,
    init_git_repo,
    write_bridge_shim,
)
from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle

SSB_REPO_URL = "https://github.com/snorkel-ai/senior-swe-bench-v2026.06.git"
DEFAULT_SSB_DIR = DATASETS_CACHE / "senior-swe-bench"

# 3 diverse real production repos (Python / TypeScript / Go) with deterministic native `/tests/verify/`
DEFAULT_QUICK_IDS = (
    "prefect-fix-task-run-recorder",      # Python (Prefect), 34L Dockerfile, pytest
    "better-auth-fix-api-key-run",        # TypeScript (Better-Auth), 69L Dockerfile, vitest
    "gitea-fix-diff-highlight-overlap",   # Go (Gitea), 87L Dockerfile, go test
)


def ensure_ssb_dataset(cache_dir: Path = DEFAULT_SSB_DIR) -> Path:
    if (cache_dir / "tasks").is_dir():
        return cache_dir
    cache_dir.parent.mkdir(parents=True, exist_ok=True)
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    subprocess.run(["git", "clone", "--depth=1", SSB_REPO_URL, str(cache_dir)], check=True, timeout=300)
    return cache_dir


def _load_ssb_task_dir(task_dir: Path) -> TaskInstance | None:
    toml_file = task_dir / "task.toml"
    inst_file = task_dir / "instruction.md"
    if not toml_file.is_file() or not inst_file.is_file():
        return None
    cfg = tomllib.loads(toml_file.read_text(encoding="utf-8"))
    meta = cfg.get("metadata") if isinstance(cfg.get("metadata"), dict) else {}
    ver_env = (cfg.get("verifier") or {}).get("env") or {}
    repo_name = str(ver_env.get("REPO_NAME") or meta.get("repo") or task_dir.name.split("-")[0])
    tags = [str(x) for x in (meta.get("tags") or [])]
    lang = "go" if "go" in tags or repo_name == "gitea" else ("typescript" if "typescript" in tags or repo_name == "better-auth" else "python")

    raw_inst = inst_file.read_text(encoding="utf-8").strip()
    prompt = (
        f"실제 프로덕션 오픈소스 저장소(`{repo_name}`)의 Senior SWE-bench 과제(`{task_dir.name}`)를 완수하라.\n"
        "- 현재 작업 디렉터리는 대상 저장소(`/repo/" + repo_name + "`)의 클린 체크아웃이다.\n"
        "- 컨테이너 내부 툴체인(pytest / pnpm / vitest / go test 등)으로 테스트·빌드를 실행하려면 "
        "`live-test-exec \"<명령>\"`을 사용하라(현재 작업 트리의 모든 수정 사항이 자동으로 컨테이너에 동기화된 뒤 실행된다).\n"
        "- 근본 원인을 진단하고 최소 범위로 수정한 뒤 기존/신규 테스트가 통과하도록 검증하라.\n\n"
        f"{raw_inst}\n"
    )
    return TaskInstance(
        task_id=task_dir.name,
        dataset="senior_swebench",
        tier=3,
        category=str(meta.get("segment") or "senior-swe"),
        title=f"[Senior-SWE] {repo_name}: {task_dir.name}",
        prompt=prompt,
        verify_cmd="git diff --check",
        timeout_sec=720,
        language=lang,
        metadata={
            "task_dir": str(task_dir),
            "repo_name": repo_name,
            "docker_image": f"senior-swe-bench/{task_dir.name}:bench",
            "container_repo_path": f"/repo/{repo_name}",
        },
    )


class SeniorSweBenchAdapter:
    name = "senior_swebench"
    description = "Snorkel AI / Princeton / UW-Madison Senior SWE-bench (2026.06, Harbor native verifiers)"
    requires_docker = True

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]:
        root = ensure_ssb_dataset() / "tasks"
        all_tasks: list[TaskInstance] = []
        for d in sorted(root.iterdir()):
            if not d.is_dir():
                continue
            # Restrict to pure deterministic native-verifier tasks (no external LLM judge needed)
            if not (d / "tests/verify").is_dir() or (d / "tests/validate/validation_spec.toml").is_file():
                continue
            t = _load_ssb_task_dir(d)
            if t is not None:
                all_tasks.append(t)
        if task_ids:
            wanted = set(task_ids)
            selected = [t for t in all_tasks if t.task_id in wanted]
        elif preset == "quick":
            by_id = {t.task_id: t for t in all_tasks}
            selected = [by_id[i] for i in DEFAULT_QUICK_IDS if i in by_id]
        else:
            selected = all_tasks[:8] if preset == "core" else all_tasks
        return selected[:limit] if (limit and limit > 0) else selected

    def ensure_image(self, task: TaskInstance) -> str:
        ok_docker, dinfo = docker_info()
        if not ok_docker:
            raise RuntimeError(f"Docker is required for Senior SWE-bench: {dinfo}")
        image = str(task.metadata["docker_image"])
        if subprocess.run(["docker", "image", "inspect", image], capture_output=True, check=False).returncode == 0:
            return image
        env_dir = Path(task.metadata["task_dir"]) / "environment"
        build = subprocess.run(
            ["docker", "build", "--label", "bench=senior-swebench", "-t", image, str(env_dir)],
            text=True,
            capture_output=True,
            timeout=1800,
            check=False,
        )
        if build.returncode != 0:
            raise RuntimeError(f"docker build failed for {task.task_id}: {(build.stderr or build.stdout)[-500:]}")
        return image

    def cleanup_image(self, task: TaskInstance) -> None:
        image = str(task.metadata.get("docker_image") or "")
        if image:
            subprocess.run(["docker", "rmi", "-f", image], capture_output=True, check=False)
        subprocess.run(["docker", "builder", "prune", "-f", "--filter", "until=1m"], capture_output=True, check=False)

    def prepare_workspace(
        self,
        task: TaskInstance,
        run_root: Path,
        trial_home: Path,
    ) -> WorkspaceHandle:
        image = self.ensure_image(task)
        crepo = str(task.metadata["container_repo_path"])
        repo_name = str(task.metadata["repo_name"])

        live_run = subprocess.run(
            ["docker", "run", "-d", "--rm", "--network=none", "-e", f"REPO_NAME={repo_name}", image, "sleep", "3600"],
            text=True,
            capture_output=True,
            timeout=60,
            check=True,
        )
        live_cid = live_run.stdout.strip()
        repo_dir = run_root / "repo"
        if repo_dir.exists():
            shutil.rmtree(repo_dir)
        repo_dir.mkdir(parents=True, exist_ok=True)

        try:
            # Export tracked files cleanly (zero node_modules / .venv bloat!)
            arch = subprocess.run(
                ["docker", "exec", live_cid, "git", "-C", crepo, "archive", "--format=tar", "HEAD"],
                capture_output=True,
                timeout=120,
                check=True,
            )
            subprocess.run(["tar", "-xf", "-", "-C", str(repo_dir)], input=arch.stdout, check=True)
        except Exception:
            subprocess.run(["docker", "rm", "-f", live_cid], capture_output=True, check=False)
            raise

        base_sha = init_git_repo(repo_dir, message=f"senior-swe base {task.task_id}")

        def _exec_live_test(argv: list[str]) -> tuple[int, str, str]:
            user_cmd = " ".join(argv).strip() or "git status"
            diff_proc = subprocess.run(["git", "-C", str(repo_dir), "diff", "--binary", base_sha], capture_output=True, timeout=30, check=False)
            untracked_proc = subprocess.run(["git", "-C", str(repo_dir), "ls-files", "--others", "--exclude-standard"], text=True, capture_output=True, timeout=15, check=False)
            subprocess.run(
                ["docker", "exec", live_cid, "bash", "-c", f"cd {shlex.quote(crepo)} && git checkout -- . >/dev/null 2>&1 || true; git clean -fd >/dev/null 2>&1 || true"],
                capture_output=True,
                timeout=30,
                check=False,
            )
            if diff_proc.stdout:
                subprocess.run(
                    ["docker", "exec", "-i", live_cid, "bash", "-c", f"cd {shlex.quote(crepo)} && git apply --whitespace=nowarn -"],
                    input=diff_proc.stdout,
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
            for rel_u in (untracked_proc.stdout or "").splitlines():
                rel_u = rel_u.strip()
                src_u = repo_dir / rel_u
                if rel_u and src_u.is_file() and not src_u.is_symlink():
                    parent_u = str(Path(crepo) / Path(rel_u).parent)
                    subprocess.run(["docker", "exec", live_cid, "mkdir", "-p", parent_u], capture_output=True, check=False)
                    subprocess.run(["docker", "cp", str(src_u), f"{live_cid}:{crepo}/{rel_u}"], capture_output=True, check=False)
            run_sh = f"cd {shlex.quote(crepo)} && export PATH=\"/usr/local/go/bin:/root/.local/bin:$PATH\"; {user_cmd}"
            tproc = subprocess.run(["docker", "exec", live_cid, "bash", "-c", run_sh], text=True, capture_output=True, timeout=240, check=False)
            return tproc.returncode, tproc.stdout or "", tproc.stderr or ""

        bridge = SocketCommandBridge(run_root / "live-test.sock", _exec_live_test)
        write_bridge_shim(trial_home / ".local/bin/live-test-exec", bridge.sock_path)
        return WorkspaceHandle(
            repo_dir=repo_dir,
            base_commit=base_sha,
            container_id=live_cid,
            extra_binds=bridge.extra_binds,
            cleanup_callbacks=[
                bridge.close,
                lambda: subprocess.run(["docker", "rm", "-f", live_cid], capture_output=True, check=False),
            ],
        )

    def score_patch_or_workspace(
        self,
        task: TaskInstance,
        snapshot: SnapshotArtifact,
        scratch_parent: Path,
    ) -> JudgeVerdict:
        image = str(task.metadata["docker_image"])
        crepo = str(task.metadata["container_repo_path"])
        repo_name = str(task.metadata["repo_name"])
        tests_dir = Path(task.metadata["task_dir"]) / "tests"

        scratch_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="judge-ssb-", dir=str(scratch_parent)) as tmp:
            jdir = Path(tmp)
            logs_dir = jdir / "logs"
            logs_dir.mkdir(parents=True, exist_ok=True)
            (jdir / "model.patch").write_text(snapshot.patch_diff or "", encoding="utf-8")

            eval_sh = jdir / "eval_ssb.sh"
            eval_sh.write_text(
                "#!/usr/bin/env bash\n"
                "set -uo pipefail\n"
                f"export REPO_NAME={shlex.quote(repo_name)}\n"
                f"export REPO_DIR={shlex.quote(crepo)}\n"
                "export PATH=\"/usr/local/go/bin:/root/.local/bin:$PATH\"\n"
                "mkdir -p /logs/verifier\n"
                f"cd {shlex.quote(crepo)}\n"
                "git checkout -- . >/dev/null 2>&1 || true\n"
                "git clean -fd >/dev/null 2>&1 || true\n"
                "if [ -s /eval/model.patch ]; then\n"
                "  git apply --whitespace=nowarn -v /eval/model.patch || { echo 'MODEL_PATCH_APPLY_FAILED' >&2; exit 102; }\n"
                "fi\n"
                "_SYS_PYTHON=\"$(readlink -f \"$(which python3 2>/dev/null || which python 2>/dev/null)\" 2>/dev/null || echo python3)\"\n"
                "VERIFIER_PKGS=('pytest>=7,<9' 'requests>=2.28,<3' 'jinja2>=3.1,<4' 'litellm>=1,<2' 'pydantic>=2,<3' 'unidiff>=0.7,<1' 'pygments>=2.17,<3' 'ast-grep-py>=0.30,<1' 'tomli>=2,<3')\n"
                "\"$_SYS_PYTHON\" -c 'import unidiff, jinja2, litellm, pydantic, pygments, requests, ast_grep_py' 2>/dev/null \\\n"
                "  || uv pip install --python \"$_SYS_PYTHON\" --system --break-system-packages -q \"${VERIFIER_PKGS[@]}\" 2>/dev/null \\\n"
                "  || \"$_SYS_PYTHON\" -m pip install --break-system-packages -q \"${VERIFIER_PKGS[@]}\" 2>/dev/null \\\n"
                "  || \"$_SYS_PYTHON\" -m pip install -q \"${VERIFIER_PKGS[@]}\" 2>/dev/null \\\n"
                "  || true\n"
                "if [ -f /tests/test-setup.sh ]; then source /tests/test-setup.sh; fi\n"
                "\"$_SYS_PYTHON\" /tests/run_verify.py\n",
                encoding="utf-8",
            )
            eval_sh.chmod(0o755)

            proc = subprocess.run(
                [
                    "docker", "run", "--rm",
                    "-v", f"{jdir}:/eval:ro",
                    "-v", f"{tests_dir}:/tests:ro",
                    "-v", f"{logs_dir}:/logs/verifier",
                    image,
                    "bash", "/eval/eval_ssb.sh",
                ],
                text=True,
                capture_output=True,
                timeout=600,
                check=False,
            )
            vres_file = logs_dir / "verifier_results.json"
            vdata: dict[str, Any] = {}
            if vres_file.is_file():
                try:
                    vdata = json.loads(vres_file.read_text(encoding="utf-8"))
                except Exception:
                    vdata = {}
            passed_cnt = int(vdata.get("passed") or 0)
            total_cnt = int(vdata.get("total") or 0)
            all_pass = bool(vdata.get("all_pass")) and total_cnt > 0
            runner_logs = []
            for lf in sorted(logs_dir.glob("runner_*.log")):
                runner_logs.append(lf.read_text(encoding="utf-8", errors="replace")[-1200:])
            combined = "\n".join(filter(None, [(proc.stdout or "")[-800:], (proc.stderr or "")[-800:], *runner_logs])).strip()
            return JudgeVerdict(
                passed=all_pass,
                baseline_passed=all_pass,
                oracle_passed=all_pass,
                output_tail=combined[-1600:],
                details={
                    "docker_image": image,
                    "returncode": proc.returncode,
                    "tests_passed": passed_cnt,
                    "tests_total": total_cnt,
                    "verifier_error": vdata.get("error"),
                },
            )
