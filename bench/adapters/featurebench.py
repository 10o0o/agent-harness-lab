#!/usr/bin/env python3
"""Official FeatureBench adapter (`LiberCoders/FeatureBench`, lite split + Docker F2P/P2P judge).

Important FeatureBench invariant:
Each `libercoders/featurebench-specs_*` container starts at `base_commit` WITH the feature
still present. The dataset's `patch` and `test_patch` are *masking (deletion) patches* that
remove the target feature and its tests. Therefore:
  - `prepare_workspace`: copies `/testbed`, applies BOTH `patch` and `test_patch`, strips `.git`,
    and initializes a clean single-commit repo (zero git-history leak).
  - `score_patch_or_workspace`: inside a fresh container, applies `patch` (masking only the
    feature so authentic hidden F2P tests remain intact), applies the agent's `model.patch`,
    restores any touched F2P/P2P test files, and executes F2P then P2P pytest suites.
"""

from __future__ import annotations

import ast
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
    docker_info,
    init_git_repo,
    stratified_sample,
)
from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle

HF_FB_LITE_URL = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=LiberCoders%2FFeatureBench&config=default&split=lite&offset=0&length=30"
)
DEFAULT_FB_CACHE = DATASETS_CACHE / "featurebench_lite.jsonl"
DIFF_FILE_RE = re.compile(r"^diff --git a/(.+?) b/", re.MULTILINE)

# 4 diverse CPU-only multi-file lv1 features (python311/python312, 6–8 files, 480–1,097 lines)
DEFAULT_QUICK_IDS = (
    "mlflow__mlflow.93dab383.test_validation.2e1c5076.lv1",
    "pydata__xarray.97f3a746.test_backends_chunks.fa55f68a.lv1",
    "pydantic__pydantic.e1dcaf9e.test_deprecated_fields.40a2ec54.lv1",
    "sphinx-doc__sphinx.e347e59c.test_domain_c.4068b9e8.lv1",
)


def parse_py_or_json_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x) for x in val]
    if isinstance(val, str) and val.strip():
        for parser in (json.loads, ast.literal_eval):
            try:
                parsed = parser(val)
                if isinstance(parsed, list):
                    return [str(x) for x in parsed]
            except Exception:
                pass
    return []


def ensure_featurebench_lite(cache_path: Path = DEFAULT_FB_CACHE) -> Path:
    if cache_path.is_file() and cache_path.stat().st_size > 1000:
        return cache_path
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(HF_FB_LITE_URL, headers={"User-Agent": "agent-harness-lab/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    rows = [item["row"] for item in (payload.get("rows") or [])]
    if not rows:
        raise RuntimeError("Failed downloading FeatureBench lite split from HuggingFace")
    cache_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return cache_path


_PYTEST_SUMMARY_RE = re.compile(r"\b(\d+)\s+(passed|failed|errors?)\b", re.IGNORECASE)


def _parse_pytest_summary_counts(stdout: str) -> dict[str, int]:
    passed = failed = errors = 0
    for line in stdout.splitlines():
        s = line.strip()
        if s.startswith("PASSED "):
            passed += 1
        elif s.startswith("FAILED "):
            failed += 1
        elif s.startswith("ERROR "):
            errors += 1
    # Fallback for alternative formatters (e.g. pytest-pretty, pytest-sugar) that omit "PASSED <nodeid>" lines
    sum_passed = sum_failed = sum_errors = 0
    for m in _PYTEST_SUMMARY_RE.finditer(stdout):
        n = int(m.group(1))
        kind = m.group(2).lower()
        if kind == "passed":
            sum_passed = max(sum_passed, n)
        elif kind == "failed":
            sum_failed = max(sum_failed, n)
        else:
            sum_errors = max(sum_errors, n)
    return {
        "passed": max(passed, sum_passed),
        "failed": max(failed, sum_failed),
        "errors": max(errors, sum_errors),
    }


def grade_featurebench_output(
    f2p_rc: int,
    f2p_stdout: str,
    p2p_rc: int,
    p2p_stdout: str,
) -> tuple[bool, dict[str, Any]]:
    if f2p_rc in (101, 102, 103):
        return False, {"grade_mode": "patch_apply_failed", "f2p_rc": f2p_rc, "p2p_rc": p2p_rc}
    f2p_c = _parse_pytest_summary_counts(f2p_stdout)
    p2p_c = _parse_pytest_summary_counts(p2p_stdout)
    # Pytest returns exit code 5 on 0 collected tests, so rc==0 with zero failed/errors guarantees >=1 passing test
    # even when plugins like pytest-pretty suppress standard "PASSED <node>" lines.
    no_f2p_tests = "no tests ran" in f2p_stdout.lower() or "collected 0 items" in f2p_stdout.lower()
    f2p_ok = (f2p_rc == 0) and (not no_f2p_tests) and (f2p_c["failed"] == 0) and (f2p_c["errors"] == 0)
    p2p_ok = (p2p_rc == 0) and (p2p_c["failed"] == 0) and (p2p_c["errors"] == 0)
    return bool(f2p_ok and p2p_ok), {
        "grade_mode": "featurebench_f2p_p2p",
        "f2p_rc": f2p_rc,
        "p2p_rc": p2p_rc,
        "f2p_passed": f2p_c["passed"],
        "f2p_failed": f2p_c["failed"],
        "p2p_passed": p2p_c["passed"],
        "p2p_failed": p2p_c["failed"],
    }


RUNTIME_BOILERPLATE_LINES: tuple[str, ...] = (
    "- We've already installed all the environments and dependencies you need, you don't need to install any dependencies, just focus on writing the code!",
    "All required dependencies are already installed; do not fetch or install additional packages.",
)


def strip_runtime_promises(statement: str) -> str:
    """Remove upstream FeatureBench boilerplate lines that claim dependencies are pre-installed."""
    kept = [ln for ln in statement.splitlines() if ln.strip() not in RUNTIME_BOILERPLATE_LINES]
    return "\n".join(kept).strip()


def format_featurebench_output_tail(
    f2p_rc: int,
    f2p_part: str,
    p2p_part: str,
    combined: str,
) -> str:
    """Preserve F2P failure tracebacks in output_tail instead of letting passing P2P logs push them out."""
    if f2p_rc != 0 and f2p_part.strip():
        f2p_tail = f2p_part.strip()[-1000:]
        p2p_tail = p2p_part.strip()[-350:]
        return f"=== F2P TAIL ===\n{f2p_tail}\n=== P2P TAIL ===\n{p2p_tail}".strip()
    return combined[-1400:]


def build_featurebench_eval_script(
    *,
    level: str,
    mask_patch: str,
    test_patch: str,
    f2p: list[str],
    p2p: list[str],
    test_cmd: str,
) -> str:
    """Generate container grading script supporting both Lv1 (`mask_patch`) and Lv2 (`test_patch` -> `agent_code`)."""
    f2p_args = " ".join(shlex.quote(f) for f in f2p)
    p2p_args = " ".join(shlex.quote(f) for f in p2p)
    rm_f2p_line = f"rm -f {f2p_args}\n" if f2p_args else ""
    restore_tests = " ".join(shlex.quote(f) for f in sorted(set(f2p + p2p)))
    restore_line = f"git checkout -- {restore_tests} >/dev/null 2>&1 || true\n" if restore_tests else ""

    is_lv2_test_patch = (
        level.lower() == "lv2"
        and bool((test_patch or "").strip())
        and "deleted file mode" not in (test_patch or "")
    )
    lv2_guard = (
        "if [ ! -s /eval/model.patch ]; then echo 'EMPTY_LV2_MODEL_PATCH' >&2; exit 102; fi\n"
        if is_lv2_test_patch
        else ""
    )
    lv2_apply_test_patch = (
        "if [ -s /eval/test.patch ]; then\n"
        "  git apply /eval/test.patch || { echo 'TEST_PATCH_APPLY_FAILED' >&2; exit 103; }\n"
        "fi\n"
        "export PYTHONPATH=\"/testbed:${PYTHONPATH:-}\"\n"
        if is_lv2_test_patch
        else ""
    )
    return (
        "#!/usr/bin/env bash\n"
        "set -uo pipefail\n"
        "cd /testbed\n"
        "git checkout -- . >/dev/null 2>&1 || true\n"
        "git clean -fd >/dev/null 2>&1 || true\n"
        "if [ -s /eval/mask.patch ]; then\n"
        "  git apply /eval/mask.patch || { echo 'MASK_PATCH_APPLY_FAILED' >&2; exit 101; }\n"
        "fi\n"
        + rm_f2p_line
        + lv2_guard
        + "if [ -s /eval/model.patch ]; then\n"
        "  git apply -v /eval/model.patch || { echo 'MODEL_PATCH_APPLY_FAILED' >&2; exit 102; }\n"
        "fi\n"
        + restore_line
        + lv2_apply_test_patch
        + "source /opt/miniconda3/etc/profile.d/conda.sh 2>/dev/null || true\n"
        "conda activate testbed 2>/dev/null || true\n"
        "echo '===FB_F2P_START==='\n"
        f"{test_cmd} {f2p_args}\n"
        "F2P_RC=$?\n"
        "echo \"===FB_F2P_RC=${F2P_RC}===\"\n"
        "echo '===FB_P2P_START==='\n"
        + (f"{test_cmd} {p2p_args}\nP2P_RC=$?\n" if p2p else "P2P_RC=0\n")
        + "echo \"===FB_P2P_RC=${P2P_RC}===\"\n"
        "if [ \"$F2P_RC\" -eq 0 ] && [ \"$P2P_RC\" -eq 0 ]; then exit 0; else exit 1; fi\n"
    )


def _row_to_task(row: dict[str, Any]) -> TaskInstance:
    iid = str(row["instance_id"])
    repo = str(row.get("repo") or "unknown/repo")
    rs = row.get("repo_settings")
    if isinstance(rs, str):
        try:
            rs = json.loads(rs)
        except ValueError:
            rs = {}
    rs = rs if isinstance(rs, dict) else {}
    f2p = parse_py_or_json_list(row.get("FAIL_TO_PASS"))
    p2p = parse_py_or_json_list(row.get("PASS_TO_PASS"))
    mask_patch = str(row.get("patch") or "")
    test_patch = str(row.get("test_patch") or "")
    n_files = max(1, len(set(DIFF_FILE_RE.findall(mask_patch))))
    lv = iid.split(".")[-1]
    base_img = str(rs.get("base_image") or "python311")
    test_cmd = str(rs.get("test_cmd") or "pytest -rA --tb=short --color=no")
    stmt = strip_runtime_promises(str(row.get("problem_statement") or "").strip())

    prompt = (
        f"다음 오픈소스 저장소(`{repo}`)의 FeatureBench 신규 기능 구현 과제(`{iid}`)를 완수하라.\n"
        "- 저장소 구조와 기존 코드를 직접 탐색하고, 아래 요구사항을 충족하는 기능과 인터페이스를 다중 파일에 걸쳐 구현하라.\n\n"
        f"{stmt}\n"
    )
    return TaskInstance(
        task_id=iid,
        dataset="featurebench",
        tier=3,
        category=f"featurebench-{lv}",
        title=f"[FB-{lv}] {repo}: {iid.split('.')[2] if len(iid.split('.')) > 2 else iid[:32]}",
        prompt=prompt,
        verify_cmd="git diff --check",
        timeout_sec=1200,
        language="python",
        metadata={
            "instance_id": iid,
            "repo": repo,
            "base_commit": str(row.get("base_commit") or ""),
            "docker_image": str(row.get("image_name") or ""),
            "base_image": base_img,
            "level": lv,
            "mask_patch": mask_patch,
            "test_patch": test_patch,
            "fail_to_pass": f2p,
            "pass_to_pass": p2p,
            "test_cmd": test_cmd,
            "masked_file_count": n_files,
        },
    )


class FeatureBenchAdapter:
    name = "featurebench"
    description = "FeatureBench lite (LiberCoders/FeatureBench, multi-file feature creation + Docker F2P/P2P judge)"
    requires_docker = True

    def __init__(self, dataset_path: Path | None = None, seed: int = DEFAULT_SEED) -> None:
        env_p = os.environ.get("FEATUREBENCH_JSONL")
        self.dataset_path = dataset_path or (Path(env_p) if env_p else DEFAULT_FB_CACHE)
        self.seed = seed

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]:
        path = ensure_featurebench_lite(self.dataset_path)
        rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        all_tasks = [_row_to_task(r) for r in rows if r.get("image_name")]

        if task_ids:
            wanted = set(task_ids)
            selected = [t for t in all_tasks if t.task_id in wanted]
        elif preset == "quick":
            by_id = {t.task_id: t for t in all_tasks}
            selected = [by_id[i] for i in DEFAULT_QUICK_IDS if i in by_id]
        elif preset == "core":
            cpu_lv1 = [t for t in all_tasks if "cu" not in str(t.metadata.get("base_image", "")) and t.metadata.get("level") == "lv1"]
            buckets: dict[str, list[TaskInstance]] = {}
            for t in cpu_lv1:
                buckets.setdefault(str(t.metadata["repo"]), []).append(t)
            selected = stratified_sample(buckets, 10, seed=self.seed)
        else:
            selected = all_tasks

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
            raise RuntimeError(f"Docker is required for FeatureBench: {dinfo}")

        image = str(task.metadata["docker_image"])
        if subprocess.run(["docker", "image", "inspect", image], capture_output=True, check=False).returncode != 0:
            pull = subprocess.run(["docker", "pull", "-q", image], text=True, capture_output=True, timeout=1800, check=False)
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

        # Strip original git history BEFORE masking so agent cannot recover deleted feature via git log/reflog
        git_dir = repo_dir / ".git"
        if git_dir.exists():
            shutil.rmtree(git_dir)
        init_git_repo(repo_dir, message="featurebench pre-mask temp")

        for label, patch_text in (("mask_patch", task.metadata.get("mask_patch")), ("test_patch", task.metadata.get("test_patch"))):
            if not patch_text:
                continue
            pfile = run_root / f"_{label}.diff"
            pfile.write_text(str(patch_text), encoding="utf-8")
            ap = subprocess.run(["git", "-C", str(repo_dir), "apply", str(pfile)], text=True, capture_output=True, check=False)
            if ap.returncode != 0:
                ap = subprocess.run(
                    ["git", "-C", str(repo_dir), "apply", "--ignore-space-change", "--ignore-whitespace", str(pfile)],
                    text=True,
                    capture_output=True,
                    check=False,
                )
            pfile.unlink(missing_ok=True)
            if ap.returncode != 0:
                if label == "test_patch":
                    # test_patch only removes F2P tests; fall back to unlinking F2P test files directly
                    for rel in (task.metadata.get("fail_to_pass") or []):
                        (repo_dir / str(rel)).unlink(missing_ok=True)
                else:
                    raise RuntimeError(f"Failed applying {label} on {task.task_id}: {ap.stderr[-400:]}")
        # Always guarantee all withheld F2P test files are removed from the agent workspace
        for rel in (task.metadata.get("fail_to_pass") or []):
            (repo_dir / str(rel)).unlink(missing_ok=True)

        # Re-initialize single clean commit after masking (zero git-history leak of masked feature)
        shutil.rmtree(repo_dir / ".git")
        base_sha = init_git_repo(repo_dir, message=f"featurebench masked base {task.task_id}")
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
                output_tail=f"Docker unavailable: {ver_or_err}",
                details={"docker_error": ver_or_err},
            )

        image = str(task.metadata["docker_image"])
        level = str(task.metadata.get("level") or "lv1")
        mask_patch = str(task.metadata.get("mask_patch") or "")
        test_patch = str(task.metadata.get("test_patch") or "")
        f2p = list(task.metadata.get("fail_to_pass") or [])
        p2p = list(task.metadata.get("pass_to_pass") or [])
        test_cmd = str(task.metadata.get("test_cmd") or "pytest -rA --tb=short --color=no")

        scratch_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="judge-fb-", dir=str(scratch_parent)) as tmp:
            jdir = Path(tmp)
            (jdir / "mask.patch").write_text(mask_patch, encoding="utf-8")
            (jdir / "test.patch").write_text(test_patch, encoding="utf-8")
            (jdir / "model.patch").write_text(snapshot.patch_diff or "", encoding="utf-8")

            eval_sh = jdir / "eval.sh"
            eval_sh.write_text(
                build_featurebench_eval_script(
                    level=level,
                    mask_patch=mask_patch,
                    test_patch=test_patch,
                    f2p=f2p,
                    p2p=p2p,
                    test_cmd=test_cmd,
                ),
                encoding="utf-8",
            )
            eval_sh.chmod(0o755)

            proc = subprocess.run(
                ["docker", "run", "--rm", "--network=none", "--shm-size=4g", "-v", f"{jdir}:/eval:ro", image, "bash", "/eval/eval.sh"],
                text=True,
                capture_output=True,
                timeout=600,
                check=False,
            )
            out = proc.stdout or ""
            err = proc.stderr or ""
            if proc.returncode in (101, 102, 103):
                passed, ginfo = False, {"grade_mode": "patch_apply_failed", "returncode": proc.returncode}
                f2p_rc, f2p_part, p2p_part = proc.returncode, "", ""
            else:
                m_f2p_rc = re.search(r"===FB_F2P_RC=(\d+)===", out)
                m_p2p_rc = re.search(r"===FB_P2P_RC=(\d+)===", out)
                f2p_rc = int(m_f2p_rc.group(1)) if m_f2p_rc else proc.returncode
                p2p_rc = int(m_p2p_rc.group(1)) if m_p2p_rc else proc.returncode
                f2p_part = out.split("===FB_F2P_START===", 1)[-1].split("===FB_P2P_START===", 1)[0]
                p2p_part = out.split("===FB_P2P_START===", 1)[-1] if "===FB_P2P_START===" in out else ""
                passed, ginfo = grade_featurebench_output(f2p_rc, f2p_part, p2p_rc, p2p_part)
                if f2p_rc != 0 and f2p_part.strip():
                    ginfo["f2p_tail"] = f2p_part.strip()[-1000:]

            combined = (out + "\n" + err).strip()
            return JudgeVerdict(
                passed=passed,
                baseline_passed=passed,
                oracle_passed=passed,
                output_tail=format_featurebench_output_tail(f2p_rc, f2p_part, p2p_part, combined),
                details={"docker_image": image, "returncode": proc.returncode, **ginfo},
            )

    def doctor_check(self, check_docker: bool = False) -> dict[str, Any]:
        cached = self.dataset_path.is_file()
        n_rows = len(self.dataset_path.read_text(encoding="utf-8").splitlines()) if cached else 0
        ok_docker, dinfo = docker_info() if check_docker else (True, "not checked")
        return {
            "adapter": self.name,
            "ok": ok_docker,
            "dataset_cached": cached,
            "cached_instances": n_rows,
            "docker": dinfo,
            "detail": f"cached={n_rows} lite rows, docker={dinfo}",
        }
