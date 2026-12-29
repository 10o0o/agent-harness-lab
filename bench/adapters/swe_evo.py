#!/usr/bin/env python3
"""Official SWE-EVO adapter (`Fsoft-AIC/SWE-EVO`, long-horizon multi-file release evolution + Docker pytest judge)."""

from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, Literal

from adapters.base import (
    DATASETS_CACHE,
    SocketCommandBridge,
    docker_info,
    init_git_repo,
    write_bridge_shim,
)
from adapters.swebench import _grade_swebench_output, _parse_json_list, _test_files_from_patch
from adapters.swebench_live import build_live_test_shell
from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle

DEFAULT_SWE_EVO_CACHE = DATASETS_CACHE / "swe_evo_test.jsonl"
DIFF_FILE_RE = re.compile(r"^diff --git a/(.+?) b/", re.MULTILINE)

# 4 diverse multi-repo, 9-23 file long-horizon evolution tasks with prebuilt public Docker images
DEFAULT_QUICK_IDS = (
    "iterative__dvc_3.43.1_3.44.0",            # 23 files, f2p=22, p2p=104
    "scikit-learn__scikit-learn_0.21.1_0.21.2",  # 14 files, f2p=1, p2p=293
    "psf__requests_v2.4.0_v2.4.1",             # 12 files, f2p=2, p2p=136
    "dask__dask_2023.6.1_2023.7.0",            # 9 files, f2p=5, p2p=707
)


def fetch_swe_evo_dataset(cache_path: Path = DEFAULT_SWE_EVO_CACHE) -> Path:
    if cache_path.is_file() and cache_path.stat().st_size > 1000:
        return cache_path
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    url = "https://datasets-server.huggingface.co/rows?dataset=Fsoft-AIC%2FSWE-EVO&config=default&split=test&offset=0&length=48"
    req = urllib.request.Request(url, headers={"User-Agent": "agent-harness-lab/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        rows = [it["row"] for it in (json.loads(resp.read().decode("utf-8")).get("rows") or [])]
    cache_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n", encoding="utf-8")
    return cache_path


def _row_to_task(row: dict[str, Any]) -> TaskInstance:
    iid = str(row["instance_id"])
    repo = str(row.get("repo") or "unknown/repo")
    patch = str(row.get("patch") or "")
    test_patch = str(row.get("test_patch") or "")
    f2p = _parse_json_list(row.get("FAIL_TO_PASS"))
    p2p = _parse_json_list(row.get("PASS_TO_PASS"))
    raw_cmds = row.get("test_cmds")
    if isinstance(raw_cmds, str) and raw_cmds.strip():
        test_cmds = [raw_cmds.strip()] if not raw_cmds.strip().startswith("[") else _parse_json_list(raw_cmds)
    else:
        test_cmds = _parse_json_list(raw_cmds)
    n_files = max(1, len(set(DIFF_FILE_RE.findall(patch))))
    stmt = str(row.get("problem_statement") or "").strip()

    prompt = (
        f"다음 오픈소스 저장소(`{repo}`)의 장거리 릴리스 진화 과제(`{iid}`, `{row.get('start_version')} -> {row.get('end_version')}`)를 완수하라.\n"
        "- 저장소 코드를 직접 탐색해 모든 요구사항과 하위 호환 계약을 반영하고, 기존 테스트 회귀가 없도록 검증하라.\n"
        "- 격리 컨테이너 테스트는 셸 도구에서 `live-test-exec \"pytest <파일경로> -q\"`로 실행할 수 있다.\n\n"
        f"## Release Evolution Specification\n{stmt}\n"
    )
    return TaskInstance(
        task_id=iid,
        dataset="swe_evo",
        tier=3,
        category=f"swe-evo-f{n_files}",
        title=f"[SWE-EVO] {repo}: {iid} ({n_files} files)",
        prompt=prompt,
        verify_cmd="git diff --check",
        timeout_sec=720,
        language="python",
        metadata={
            "instance_id": iid,
            "repo": repo,
            "base_commit": str(row.get("base_commit") or ""),
            "docker_image": str(row.get("image") or ""),
            "test_patch": test_patch,
            "fail_to_pass": f2p,
            "pass_to_pass": p2p,
            "test_cmds": test_cmds,
            "gold_file_count": n_files,
        },
    )


class SweEvoAdapter:
    name = "swe_evo"
    description = "Fsoft-AIC/SWE-EVO 48 long-horizon multi-file release evolution tasks (Docker pytest judge)"
    requires_docker = True

    def __init__(self, *, enable_live_test_bridge: bool = True) -> None:
        self.enable_live_test_bridge = enable_live_test_bridge

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]:
        cache_path = fetch_swe_evo_dataset()
        all_tasks = [_row_to_task(json.loads(line)) for line in cache_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if task_ids:
            wanted = set(task_ids)
            selected = [t for t in all_tasks if t.task_id in wanted]
        elif preset == "quick":
            by_id = {t.task_id: t for t in all_tasks}
            selected = [by_id[i] for i in DEFAULT_QUICK_IDS if i in by_id]
        else:
            selected = all_tasks[:12] if preset == "core" else all_tasks
        return selected[:limit] if (limit and limit > 0) else selected

    def ensure_image(self, task: TaskInstance) -> str:
        ok_docker, dinfo = docker_info()
        if not ok_docker:
            raise RuntimeError(f"Docker is required for SWE-EVO: {dinfo}")
        image = str(task.metadata["docker_image"])
        if subprocess.run(["docker", "image", "inspect", image], capture_output=True, check=False).returncode != 0:
            pull = subprocess.run(["docker", "pull", "-q", image], text=True, capture_output=True, timeout=600, check=False)
            if pull.returncode != 0:
                raise RuntimeError(f"docker pull failed for {image}: {pull.stderr[-300:]}")
        return image

    def cleanup_image(self, task: TaskInstance) -> None:
        image = str(task.metadata.get("docker_image") or "")
        if image:
            subprocess.run(["docker", "rmi", "-f", image], capture_output=True, check=False)

    def prepare_workspace(
        self,
        task: TaskInstance,
        run_root: Path,
        trial_home: Path,
    ) -> WorkspaceHandle:
        _ = trial_home
        image = self.ensure_image(task)
        base_commit = str(task.metadata.get("base_commit") or "").strip()

        live_run = subprocess.run(
            ["docker", "run", "-d", "--rm", image, "sleep", "3600"],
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
            if base_commit:
                subprocess.run(
                    ["docker", "exec", live_cid, "bash", "-c", f"cd /testbed && git checkout -f {shlex.quote(base_commit)} >/dev/null 2>&1 || true"],
                    capture_output=True,
                    timeout=60,
                    check=False,
                )
            # Anti-cheat scrub: remove future commits/tags/reflog from container `/testbed/.git`
            # so `live-test-exec` can never leak future release patches via `git log`/`git diff`.
            scrub_sh = (
                "cd /testbed && rm -rf .git && "
                "git init -q && git config user.name bench && git config user.email bench@example.invalid && "
                "git add -A && git commit -q -m 'swe-evo clean base'"
            )
            subprocess.run(["docker", "exec", live_cid, "bash", "-c", scrub_sh], capture_output=True, timeout=120, check=True)
            # Export tracked source cleanly via git archive (fast, zero .git bloat)
            arch = subprocess.run(
                ["docker", "exec", live_cid, "git", "-C", "/testbed", "archive", "--format=tar", "HEAD"],
                capture_output=True,
                timeout=120,
                check=True,
            )
            subprocess.run(["tar", "-xf", "-", "-C", str(repo_dir)], input=arch.stdout, check=True)
        except Exception:
            subprocess.run(["docker", "rm", "-f", live_cid], capture_output=True, check=False)
            raise

        base_sha = init_git_repo(repo_dir, message=f"swe-evo base {task.task_id}")
        if not self.enable_live_test_bridge:
            subprocess.run(["docker", "rm", "-f", live_cid], capture_output=True, check=False)
            return WorkspaceHandle(repo_dir=repo_dir, base_commit=base_sha)

        def _exec_live_test(argv: list[str]) -> tuple[int, str, str]:
            user_cmd = " ".join(argv).strip() or "pytest -q --tb=short"
            diff_proc = subprocess.run(
                ["git", "-C", str(repo_dir), "diff", "--binary", base_sha],
                capture_output=True,
                timeout=30,
                check=False,
            )
            untracked_proc = subprocess.run(
                ["git", "-C", str(repo_dir), "ls-files", "--others", "--exclude-standard"],
                text=True,
                capture_output=True,
                timeout=15,
                check=False,
            )
            reset_cmd = "cd /testbed && git checkout -- . >/dev/null 2>&1 || true; git clean -fd >/dev/null 2>&1 || true"
            subprocess.run(["docker", "exec", live_cid, "bash", "-c", reset_cmd], capture_output=True, timeout=30, check=False)
            if diff_proc.stdout:
                subprocess.run(
                    ["docker", "exec", "-i", live_cid, "bash", "-c", "cd /testbed && git apply --whitespace=nowarn -"],
                    input=diff_proc.stdout,
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
            for rel_u in (untracked_proc.stdout or "").splitlines():
                rel_u = rel_u.strip()
                src_u = repo_dir / rel_u
                if rel_u and src_u.is_file() and not src_u.is_symlink():
                    parent_u = str(Path("/testbed") / Path(rel_u).parent)
                    subprocess.run(["docker", "exec", live_cid, "mkdir", "-p", parent_u], capture_output=True, check=False)
                    subprocess.run(["docker", "cp", str(src_u), f"{live_cid}:/testbed/{rel_u}"], capture_output=True, check=False)
            run_sh = (
                "cd /testbed && "
                "source /opt/miniconda3/etc/profile.d/conda.sh 2>/dev/null || true; "
                "conda activate testbed 2>/dev/null || true; "
                "export PATH=\"/root/.local/bin:/opt/miniconda3/envs/testbed/bin:$PATH\"; "
                "export PYTHONDONTWRITEBYTECODE=1; "
                f"{user_cmd}"
            )
            tproc = subprocess.run(["docker", "exec", live_cid, "bash", "-c", run_sh], text=True, capture_output=True, timeout=180, check=False)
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
        base_commit = str(task.metadata.get("base_commit") or "").strip()
        test_patch = str(task.metadata.get("test_patch") or "")
        f2p = list(task.metadata.get("fail_to_pass") or [])
        p2p = list(task.metadata.get("pass_to_pass") or [])
        test_cmds = list(task.metadata.get("test_cmds") or [])
        test_cmd = build_live_test_shell(test_cmds, [], test_patch, f2p)

        scratch_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="judge-evo-", dir=str(scratch_parent)) as tmp:
            jdir = Path(tmp)
            (jdir / "model.patch").write_text(snapshot.patch_diff or "", encoding="utf-8")
            (jdir / "test.patch").write_text(test_patch, encoding="utf-8")

            test_files = _test_files_from_patch(test_patch)
            restore_line = (
                "git checkout -- " + " ".join(shlex.quote(tf) for tf in test_files) + " >/dev/null 2>&1 || true\n"
                if test_files
                else ""
            )
            checkout_line = f"git checkout -f {shlex.quote(base_commit)} >/dev/null 2>&1 || true\n" if base_commit else ""

            eval_sh = jdir / "eval.sh"
            eval_sh.write_text(
                "#!/usr/bin/env bash\n"
                "set -uo pipefail\n"
                "cd /testbed\n"
                + checkout_line
                + "git checkout -- . >/dev/null 2>&1 || true\n"
                + "git clean -fd >/dev/null 2>&1 || true\n"
                + "if [ -s /eval/model.patch ]; then\n"
                + "  git apply -v /eval/model.patch || { echo 'MODEL_PATCH_APPLY_FAILED' >&2; exit 102; }\n"
                + "fi\n"
                + restore_line
                + "if [ -s /eval/test.patch ]; then\n"
                + "  git apply -v /eval/test.patch || { echo 'TEST_PATCH_APPLY_FAILED' >&2; exit 103; }\n"
                + "fi\n"
                + "source /opt/miniconda3/etc/profile.d/conda.sh 2>/dev/null || true\n"
                + "conda activate testbed 2>/dev/null || true\n"
                + "export PATH=\"/root/.local/bin:/opt/miniconda3/envs/testbed/bin:$PATH\"\n"
                + f"{test_cmd}\n",
                encoding="utf-8",
            )
            eval_sh.chmod(0o755)

            proc = subprocess.run(
                ["docker", "run", "--rm", "-v", f"{jdir}:/eval:ro", image, "bash", "/eval/eval.sh"],
                text=True,
                capture_output=True,
                timeout=420,
                check=False,
            )
            combined = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip()
            target_prefixes = tuple(
                sorted(
                    set(_test_files_from_patch(test_patch))
                    | {t.split("::", 1)[0] for t in f2p if "::" in t}
                )
            )
            targeted_p2p = [t for t in p2p if any(t.startswith(px) for px in target_prefixes)]
            passed, ginfo = _grade_swebench_output(
                str(task.metadata["repo"]),
                proc.stdout or "",
                proc.returncode,
                f2p,
                targeted_p2p,
            )
            return JudgeVerdict(
                passed=passed,
                baseline_passed=passed,
                oracle_passed=passed,
                output_tail=combined[-1400:],
                details={
                    "docker_image": image,
                    "test_cmd": test_cmd,
                    "returncode": proc.returncode,
                    "fail_to_pass_count": len(f2p),
                    "targeted_p2p_count": len(targeted_p2p),
                    **ginfo,
                },
            )
