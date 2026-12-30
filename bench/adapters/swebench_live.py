#!/usr/bin/env python3
"""Official SWE-bench-Live adapter (`SWE-bench-Live/SWE-bench-Live`, recent post-cutoff PRs + Docker judge)."""

from __future__ import annotations

import json
import os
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
    DEFAULT_SEED,
    SocketCommandBridge,
    docker_info,
    init_git_repo,
    write_bridge_shim,
)
from adapters.swebench import _grade_swebench_output, _parse_json_list, _test_files_from_patch
from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle

DEFAULT_LIVE_TEST_CACHE = DATASETS_CACHE / "swebench_live_test_tail.jsonl"
DEFAULT_LIVE_FULL_CACHE = DATASETS_CACHE / "swebench_live_full_tail.jsonl"
DIFF_FILE_RE = re.compile(r"^diff --git a/(.+?) b/", re.MULTILINE)

# 4 diverse recent multi-file post-cutoff PRs (Aug 2025, 2–5 files, 641–2,276 P2P tests)
DEFAULT_QUICK_IDS = (
    "openai__openai-agents-python-1619",
    "a2aproject__a2a-python-443",
    "authlib__authlib-802",
    "privacyidea__privacyidea-4542",
)


def _fetch_tail_split(split: str, cache_path: Path, count: int = 25) -> Path:
    if cache_path.is_file() and cache_path.stat().st_size > 1000:
        return cache_path
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    meta_url = f"https://datasets-server.huggingface.co/rows?dataset=SWE-bench-Live%2FSWE-bench-Live&config=default&split={split}&offset=0&length=1"
    req = urllib.request.Request(meta_url, headers={"User-Agent": "agent-harness-lab/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        tot = int(json.loads(r.read().decode("utf-8"))["num_rows_total"])
    off = max(0, tot - count)
    url = f"https://datasets-server.huggingface.co/rows?dataset=SWE-bench-Live%2FSWE-bench-Live&config=default&split={split}&offset={off}&length={count}"
    req2 = urllib.request.Request(url, headers={"User-Agent": "agent-harness-lab/1.0"})
    with urllib.request.urlopen(req2, timeout=60) as r2:
        rows = [it["row"] for it in (json.loads(r2.read().decode("utf-8")).get("rows") or [])]
    cache_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n", encoding="utf-8")
    return cache_path


def _row_to_task(row: dict[str, Any]) -> TaskInstance:
    iid = str(row["instance_id"])
    repo = str(row.get("repo") or "unknown/repo")
    patch = str(row.get("patch") or "")
    test_patch = str(row.get("test_patch") or "")
    f2p = _parse_json_list(row.get("FAIL_TO_PASS"))
    p2p = _parse_json_list(row.get("PASS_TO_PASS"))
    test_cmds = _parse_json_list(row.get("test_cmds"))
    rebuild_cmds = _parse_json_list(row.get("rebuild_cmds"))
    n_files = max(1, len(set(DIFF_FILE_RE.findall(patch))))
    created = str(row.get("created_at") or "")[:10]
    stmt = str(row.get("problem_statement") or "").strip()

    prompt = (
        f"다음 오픈소스 저장소(`{repo}`)의 실제 최근 이슈(`{iid}`, {created})를 해결하라.\n"
        "- 저장소 코드를 직접 탐색해 원인을 특정하고, 요구사항을 충족하도록 최소 범위로 수정하라.\n"
        "- 기존 테스트 회귀가 없도록 검증하라(호스트에 의존성이 없으면 구문 검증·정적 추론으로 검증).\n\n"
        f"## Issue Description\n{stmt}\n"
    )
    return TaskInstance(
        task_id=iid,
        dataset="swebench_live",
        tier=2 if n_files <= 2 else 3,
        category=f"swebench-live-f{min(n_files, 5)}",
        title=f"[Live] {repo}: {iid}",
        prompt=prompt,
        verify_cmd="git diff --check",
        timeout_sec=1200,
        language="python",
        metadata={
            "instance_id": iid,
            "repo": repo,
            "created_at": created,
            "base_commit": str(row.get("base_commit") or ""),
            "docker_image": str(row.get("docker_image") or ""),
            "test_patch": test_patch,
            "fail_to_pass": f2p,
            "pass_to_pass": p2p,
            "test_cmds": test_cmds,
            "rebuild_cmds": rebuild_cmds,
            "gold_file_count": n_files,
        },
    )


def build_live_test_shell(test_cmds: list[str], rebuild_cmds: list[str], test_patch: str, f2p: list[str]) -> str:
    """Build container test command targeting modified test files when pytest is invoked on full tree."""
    parts: list[str] = []
    for rc in rebuild_cmds:
        if rc.strip():
            parts.append(rc.strip())
    raw_cmd = test_cmds[0].strip() if test_cmds else "pytest -rA"
    # Extract unique Python test files from F2P node IDs + test_patch so pytest never receives non-.py paths (e.g. .yaml)
    tfiles = sorted(
        {tf for tf in _test_files_from_patch(test_patch) if tf.endswith(".py")}
        | {t.split("::", 1)[0] for t in f2p if "::" in t and t.split("::", 1)[0].endswith(".py")}
    )
    if tfiles and "pytest" in raw_cmd:
        quoted = " ".join(shlex.quote(f) for f in tfiles)
        # Preserve env prefix / runner prefix (`export ... && uv run pytest` or `pytest`)
        if "&&" in raw_cmd:
            prefix, tail = raw_cmd.rsplit("&&", 1)
            runner = "uv run pytest" if "uv run pytest" in tail else "pytest"
            cmd = f"{prefix.strip()} && {runner} -rA --tb=short --color=no {quoted}"
        else:
            runner = "uv run pytest" if "uv run pytest" in raw_cmd else "pytest"
            cmd = f"{runner} -rA --tb=short --color=no {quoted}"
    else:
        cmd = raw_cmd
    parts.append(cmd)
    return " && ".join(parts)


class SWEBenchLiveAdapter:
    name = "swebench_live"
    description = "SWE-bench-Live (Microsoft RepoLaunch recent post-cutoff PRs + Docker judge)"
    requires_docker = True

    def __init__(self, seed: int = DEFAULT_SEED, *, enable_live_test_bridge: bool = False) -> None:
        self.seed = seed
        self.enable_live_test_bridge = enable_live_test_bridge

    def _load_all_cached(self) -> list[TaskInstance]:
        p1 = _fetch_tail_split("test", DEFAULT_LIVE_TEST_CACHE)
        p2 = _fetch_tail_split("full", DEFAULT_LIVE_FULL_CACHE)
        seen: set[str] = set()
        out: list[TaskInstance] = []
        for p in (p1, p2):
            for ln in p.read_text(encoding="utf-8").splitlines():
                if not ln.strip():
                    continue
                r = json.loads(ln)
                iid = str(r.get("instance_id") or "")
                if not iid or iid in seen or not r.get("docker_image"):
                    continue
                seen.add(iid)
                out.append(_row_to_task(r))
        return out

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]:
        all_tasks = self._load_all_cached()
        if task_ids:
            wanted = set(task_ids)
            selected = [t for t in all_tasks if t.task_id in wanted]
        elif preset == "quick":
            by_id = {t.task_id: t for t in all_tasks}
            selected = [by_id[i] for i in DEFAULT_QUICK_IDS if i in by_id]
        else:
            selected = sorted(all_tasks, key=lambda t: str(t.metadata.get("created_at", "")), reverse=True)
            if preset == "core":
                selected = selected[:12]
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
            raise RuntimeError(f"Docker is required for SWE-bench-Live: {dinfo}")

        image = str(task.metadata["docker_image"])
        if subprocess.run(["docker", "image", "inspect", image], capture_output=True, check=False).returncode != 0:
            pull = subprocess.run(["docker", "pull", "-q", image], text=True, capture_output=True, timeout=600, check=False)
            if pull.returncode != 0:
                raise RuntimeError(f"docker pull failed for {image}: {pull.stderr[-300:]}")

        create = subprocess.run(["docker", "create", image, "sleep", "1"], text=True, capture_output=True, timeout=60, check=True)
        cid = create.stdout.strip()
        repo_dir = run_root / "repo"
        if repo_dir.exists():
            shutil.rmtree(repo_dir)
        repo_dir.mkdir(parents=True, exist_ok=True)
        try:
            cp = subprocess.run(["docker", "cp", f"{cid}:/testbed/.", str(repo_dir)], text=True, capture_output=True, timeout=300, check=False)
            if cp.returncode != 0 or not any(repo_dir.iterdir()):
                raise RuntimeError(f"Failed copying /testbed from {image}: {cp.stderr[-300:]}")
        finally:
            subprocess.run(["docker", "rm", "-f", cid], capture_output=True, check=False)

        git_dir = repo_dir / ".git"
        if git_dir.exists():
            shutil.rmtree(git_dir)
        base_sha = init_git_repo(repo_dir, message=f"swebench-live base {task.task_id}")
        if not self.enable_live_test_bridge:
            return WorkspaceHandle(repo_dir=repo_dir, base_commit=base_sha)

        # Optional live container test bridge (zero hidden test_patch leakage; syncs host working tree into container /testbed)
        live_run = subprocess.run(
            ["docker", "run", "-d", "--rm", "--network=none", image, "sleep", "3600"],
            text=True,
            capture_output=True,
            timeout=60,
            check=True,
        )
        live_cid = live_run.stdout.strip()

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
            subprocess.run(
                ["docker", "exec", live_cid, "bash", "-c", "cd /testbed && git checkout -- . >/dev/null 2>&1 || true; git clean -fd >/dev/null 2>&1 || true"],
                capture_output=True,
                timeout=30,
                check=False,
            )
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
            tproc = subprocess.run(
                ["docker", "exec", live_cid, "bash", "-c", run_sh],
                text=True,
                capture_output=True,
                timeout=180,
                check=False,
            )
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
        ok_docker, ver_or_err = docker_info()
        if not ok_docker:
            return JudgeVerdict(
                passed=False,
                baseline_passed=False,
                oracle_passed=False,
                output_tail=f"Docker unavailable: {ver_or_err}",
                details={"docker_error": ver_or_err},
            )

        image = str(task.metadata["docker_image"])
        test_patch = str(task.metadata.get("test_patch") or "")
        f2p = list(task.metadata.get("fail_to_pass") or [])
        p2p = list(task.metadata.get("pass_to_pass") or [])
        test_cmds = list(task.metadata.get("test_cmds") or [])
        rebuild_cmds = list(task.metadata.get("rebuild_cmds") or [])
        test_cmd = build_live_test_shell(test_cmds, rebuild_cmds, test_patch, f2p)

        scratch_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="judge-live-", dir=str(scratch_parent)) as tmp:
            jdir = Path(tmp)
            (jdir / "model.patch").write_text(snapshot.patch_diff or "", encoding="utf-8")
            (jdir / "test.patch").write_text(test_patch, encoding="utf-8")

            test_files = _test_files_from_patch(test_patch)
            restore_line = (
                "git checkout -- " + " ".join(shlex.quote(tf) for tf in test_files) + " >/dev/null 2>&1 || true\n"
                if test_files
                else ""
            )

            eval_sh = jdir / "eval.sh"
            eval_sh.write_text(
                "#!/usr/bin/env bash\n"
                "set -uo pipefail\n"
                "cd /testbed\n"
                "git checkout -- . >/dev/null 2>&1 || true\n"
                "git clean -fd >/dev/null 2>&1 || true\n"
                "if [ -s /eval/model.patch ]; then\n"
                "  git apply -v /eval/model.patch || { echo 'MODEL_PATCH_APPLY_FAILED' >&2; exit 102; }\n"
                "fi\n"
                + restore_line
                + "if [ -s /eval/test.patch ]; then\n"
                "  git apply -v /eval/test.patch || { echo 'TEST_PATCH_APPLY_FAILED' >&2; exit 103; }\n"
                "fi\n"
                "source /opt/miniconda3/etc/profile.d/conda.sh 2>/dev/null || true\n"
                "conda activate testbed 2>/dev/null || true\n"
                "export PATH=\"/root/.local/bin:/opt/miniconda3/envs/testbed/bin:$PATH\"\n"
                f"{test_cmd}\n",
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
            # Match F2P strictly; for P2P only check those in the targeted test files to avoid false failure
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

    def doctor_check(self, check_docker: bool = False) -> dict[str, Any]:
        ok_docker, dinfo = docker_info() if check_docker else (True, "not checked")
        c1 = DEFAULT_LIVE_TEST_CACHE.is_file()
        c2 = DEFAULT_LIVE_FULL_CACHE.is_file()
        return {
            "adapter": self.name,
            "ok": ok_docker,
            "dataset_cached": bool(c1 or c2),
            "docker": dinfo,
            "detail": f"cached_test={c1}, cached_full={c2}, docker={dinfo}",
        }
