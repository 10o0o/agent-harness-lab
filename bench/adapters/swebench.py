#!/usr/bin/env python3
"""Official SWE-bench Verified adapter (`princeton-nlp/SWE-bench_Verified` + Docker cleanroom judge)."""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Literal

from adapters.base import (
    DATASETS_CACHE,
    DEFAULT_SEED,
    GIT_MIRRORS_CACHE,
    docker_info,
    init_git_repo,
    stratified_sample,
)
from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle

HF_ROWS_URL = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=princeton-nlp%2FSWE-bench_Verified&config=default&split=test"
)
DEFAULT_CACHE_JSONL = DATASETS_CACHE / "swebench_verified.jsonl"
QUICK_PREFERRED_REPOS = ("pytest-dev/pytest", "django/django", "sympy/sympy", "psf/requests")
DIFF_FILE_RE = re.compile(r"^diff --git a/(.+?) b/", re.MULTILINE)


def swebench_docker_image(instance_id: str, namespace: str = "swebench") -> str:
    """Map `owner__repo-123` to official Docker Hub image `swebench/sweb.eval.x86_64.owner_1776_repo-123:latest`."""
    sanitized = instance_id.replace("__", "_1776_").lower()
    return f"{namespace}/sweb.eval.x86_64.{sanitized}:latest"


def _patch_file_count(patch_text: str) -> int:
    files = set(DIFF_FILE_RE.findall(patch_text or ""))
    return max(1, len(files))


def _parse_json_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x) for x in val]
    if isinstance(val, str) and val.strip():
        try:
            parsed = json.loads(val)
            if isinstance(parsed, list):
                return [str(x) for x in parsed]
        except ValueError:
            pass
    return []


def _test_files_from_patch(test_patch: str) -> list[str]:
    return sorted(set(DIFF_FILE_RE.findall(test_patch or "")))


def _repo_verify_hint(repo: str) -> str:
    if repo == "django/django":
        return "python3 tests/runtests.py <relevant_test_module>"
    if repo == "sympy/sympy":
        return "python3 -m pytest <relevant_test_file>"
    return "pytest <relevant_test_file>"


def _grade_swebench_output(
    repo: str,
    stdout: str,
    returncode: int,
    fail_to_pass: list[str],
    pass_to_pass: list[str],
) -> tuple[bool, dict[str, Any]]:
    """Grade container output using official SWE-bench FAIL_TO_PASS + PASS_TO_PASS matching.

    Avoids false failures from unrelated network-dependent tests (e.g. `psf/requests` httpbin tests
    under `--network none`) or skipped/flaky tests outside the instance's official grading set.
    """
    if returncode in (102, 103):  # MODEL_PATCH_APPLY_FAILED / TEST_PATCH_APPLY_FAILED
        return False, {"grade_mode": "patch_apply_failed"}
    if returncode == 0:
        return True, {"grade_mode": "exit_zero"}

    if repo not in ("django/django", "sympy/sympy") and fail_to_pass:
        # Pytest `-rA` prints `PASSED <node_id>` (optionally followed by ` - ...`).
        # Upstream SWE-bench's `parse_log_pytest` splits on whitespace (`line.split()[1]`), so
        # parametrized IDs containing spaces (e.g. `psf/requests` `[test-test-Basic dGVzdDp0ZXN0]`)
        # are stored truncated at the first space in `PASS_TO_PASS`. Record both forms.
        passed_set: set[str] = set()
        for line in stdout.splitlines():
            s = line.strip()
            if s.startswith("PASSED "):
                rest = s[len("PASSED ") :].strip()
                node = rest.split(" - ", 1)[0].strip()
                passed_set.add(node)
                if rest:
                    passed_set.add(rest.split()[0])
        if passed_set:
            f2p_ok = [t for t in fail_to_pass if t in passed_set]
            p2p_ok = [t for t in pass_to_pass if t in passed_set]
            all_f2p = len(f2p_ok) == len(fail_to_pass)
            all_p2p = len(p2p_ok) == len(pass_to_pass)
            return bool(all_f2p and all_p2p), {
                "grade_mode": "pytest_rA_exact",
                "fail_to_pass_passed": len(f2p_ok),
                "pass_to_pass_passed": len(p2p_ok),
            }
    return False, {"grade_mode": "nonzero_exit"}


def _build_container_test_command(repo: str, fail_to_pass: list[str], pass_to_pass: list[str], test_patch: str) -> str:
    """Construct official test command executed inside SWE-bench container's `testbed` conda env."""
    if repo == "django/django":
        # Django tests in FAIL_TO_PASS look like "test_foo (module.tests.TestClass)"
        modules: list[str] = []
        seen: set[str] = set()
        for t in fail_to_pass + pass_to_pass[:20]:
            m = re.search(r"\(([^)]+)\)", t)
            if m:
                mod = m.group(1)
                parts = mod.split(".")
                # Convert module.tests.TestClass -> module.tests
                mod_name = ".".join(parts[:-1]) if len(parts) > 1 and parts[-1][:1].isupper() else mod
                if mod_name not in seen:
                    seen.add(mod_name)
                    modules.append(mod_name)
        if not modules:
            for tf in _test_files_from_patch(test_patch):
                if tf.startswith("tests/") and tf.endswith(".py"):
                    mod = tf[len("tests/") : -3].replace("/", ".")
                    if mod not in seen:
                        seen.add(mod)
                        modules.append(mod)
        mod_args = " ".join(modules[:12]) if modules else ""
        return f"./tests/runtests.py --verbosity 2 --parallel 1 {mod_args}".strip()

    # Pytest-based repositories (pytest, sympy, requests, sklearn, sphinx, astropy, matplotlib, flask, xarray, seaborn, pylint)
    test_targets = list(fail_to_pass)
    if not test_targets:
        test_targets = _test_files_from_patch(test_patch)
    # Also include test files from test_patch to verify PASS_TO_PASS without exceeding command length
    patch_files = _test_files_from_patch(test_patch)
    targets = patch_files if patch_files else test_targets
    quoted = " ".join(f"'{t}'" for t in targets[:15])
    if repo == "sympy/sympy":
        return f"PYTHONWARNINGS='ignore::UserWarning,ignore::SyntaxWarning' bin/test -C --verbose {quoted}"
    return f"pytest -rA --tb=short {quoted}"


def download_swebench_verified(cache_path: Path = DEFAULT_CACHE_JSONL) -> Path:
    """Download all 500 `princeton-nlp/SWE-bench_Verified` instances via HuggingFace Datasets Server API."""
    if cache_path.is_file() and cache_path.stat().st_size > 10_000:
        return cache_path
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    offset = 0
    page_size = 100
    while True:
        url = f"{HF_ROWS_URL}&offset={offset}&length={page_size}"
        req = urllib.request.Request(url, headers={"User-Agent": "agent-harness-lab/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        batch = payload.get("rows") or []
        if not batch:
            break
        for item in batch:
            r = item.get("row")
            if isinstance(r, dict) and r.get("instance_id"):
                rows.append(r)
        if len(batch) < page_size:
            break
        offset += page_size
    if not rows:
        raise RuntimeError("Failed to download SWE-bench Verified rows from HuggingFace Datasets Server")
    tmp = cache_path.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(cache_path)
    return cache_path


def _ensure_git_mirror(repo_slug: str, commit: str) -> Path:
    safe_name = repo_slug.replace("/", "__") + ".git"
    mirror = GIT_MIRRORS_CACHE / safe_name
    GIT_MIRRORS_CACHE.mkdir(parents=True, exist_ok=True)
    remote = f"https://github.com/{repo_slug}.git"
    if not mirror.exists():
        subprocess.run(
            ["git", "clone", "--bare", "--filter=blob:none", remote, str(mirror)],
            text=True,
            capture_output=True,
            timeout=600,
            check=True,
        )
    has_commit = subprocess.run(
        ["git", "-C", str(mirror), "cat-file", "-e", f"{commit}^{{commit}}"],
        capture_output=True,
        check=False,
    ).returncode == 0
    if not has_commit:
        subprocess.run(
            ["git", "-C", str(mirror), "fetch", "--depth=1", "origin", commit],
            text=True,
            capture_output=True,
            timeout=300,
            check=False,
        )
    return mirror


class SWEBenchAdapter:
    name = "swebench"
    description = "SWE-bench Verified (princeton-nlp/SWE-bench_Verified, 500 tasks, official Docker evaluation)"
    requires_docker = True

    def __init__(self, dataset_path: Path | None = None, seed: int = DEFAULT_SEED) -> None:
        env_p = os.environ.get("SWEBENCH_DATASET_PATH")
        self.dataset_path = dataset_path or (Path(env_p) if env_p else DEFAULT_CACHE_JSONL)
        self.seed = seed

    def _load_raw_rows(self) -> list[dict[str, Any]]:
        path = self.dataset_path
        if not path.is_file():
            path = download_swebench_verified(path)
        rows: list[dict[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
        return rows

    def _row_to_task(self, row: dict[str, Any]) -> TaskInstance:
        iid = str(row["instance_id"])
        repo = str(row["repo"])
        n_files = _patch_file_count(str(row.get("patch") or ""))
        tier = 1 if n_files <= 1 else (2 if n_files <= 3 else 3)
        problem = str(row.get("problem_statement") or "").strip()
        hints = str(row.get("hints_text") or "").strip()
        verify_hint = _repo_verify_hint(repo)
        prompt = (
            f"다음 오픈소스 저장소(`{repo}`)의 이슈를 조사하고 근본 원인을 수정하라.\n"
            f"- 저장소 코드를 직접 탐색해 원인을 특정하고, 필요한 최소 범위의 코드와 단위 테스트를 수정·추가하라.\n"
            f"- 테스트 실행 예시: `{verify_hint}` (환경 의존 패키지가 호스트에 없는 경우 정적 분석·구문 검증 및 가용 테스트로 검증하라).\n\n"
            f"## Issue (`{iid}`)\n{problem}\n"
        )
        if hints:
            prompt += f"\n## Additional Discussion Context\n{hints[:1200]}\n"
        return TaskInstance(
            task_id=iid,
            dataset="swebench",
            tier=tier,
            category=f"swebench-f{n_files}",
            title=f"{repo}: {iid}",
            prompt=prompt,
            verify_cmd=verify_hint,
            timeout_sec=600,
            language="python",
            metadata={
                "instance_id": iid,
                "repo": repo,
                "base_commit": str(row["base_commit"]),
                "test_patch": str(row.get("test_patch") or ""),
                "fail_to_pass": _parse_json_list(row.get("FAIL_TO_PASS")),
                "pass_to_pass": _parse_json_list(row.get("PASS_TO_PASS")),
                "gold_file_count": n_files,
                "docker_image": swebench_docker_image(iid),
                "version": str(row.get("version") or ""),
            },
        )

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]:
        rows = self._load_raw_rows()
        if task_ids:
            wanted = set(task_ids)
            selected = [self._row_to_task(r) for r in rows if str(r["instance_id"]) in wanted]
            return selected[:limit] if (limit and limit > 0) else selected

        all_tasks = [self._row_to_task(r) for r in rows]
        if preset == "full":
            selected = all_tasks
        elif preset == "quick":
            # Pick 4 tasks across pytest, django, sympy, requests (2 single-file, 2 multi-file when available)
            by_repo: dict[str, list[TaskInstance]] = {}
            for t in all_tasks:
                by_repo.setdefault(str(t.metadata["repo"]), []).append(t)
            picked: list[TaskInstance] = []
            for idx, repo in enumerate(QUICK_PREFERRED_REPOS):
                cand = by_repo.get(repo, [])
                if not cand:
                    continue
                want_multi = idx >= 2
                sub = [t for t in cand if (t.metadata["gold_file_count"] > 1) == want_multi] or cand
                sub.sort(key=lambda t: (len(t.prompt), t.task_id))
                picked.append(sub[0])
            if len(picked) < 4:
                rest = [t for t in all_tasks if t.task_id not in {p.task_id for p in picked}]
                picked.extend(stratified_sample({"rest": rest}, 4 - len(picked), seed=self.seed))
            selected = picked
        else:
            # `core`: 18 stratified instances (6 single-file + 6 2-3 files + 6 4+ files across repos)
            strata: dict[str, list[TaskInstance]] = {}
            for t in all_tasks:
                key = f"tier{t.tier}:{t.metadata['repo']}"
                strata.setdefault(key, []).append(t)
            for v in strata.values():
                v.sort(key=lambda x: x.task_id)
            selected = stratified_sample(strata, 18, seed=self.seed)

        return selected[:limit] if (limit and limit > 0) else selected

    def prepare_workspace(
        self,
        task: TaskInstance,
        run_root: Path,
        trial_home: Path,
    ) -> WorkspaceHandle:
        _ = trial_home
        repo_slug = str(task.metadata["repo"])
        base_commit = str(task.metadata["base_commit"])
        mirror = _ensure_git_mirror(repo_slug, base_commit)

        repo_dir = run_root / "repo"
        repo_dir.mkdir(parents=True, exist_ok=True)
        archive = subprocess.run(
            ["git", "-C", str(mirror), "archive", "--format=tar", base_commit],
            capture_output=True,
            check=True,
        )
        with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tar:
            if sys.version_info >= (3, 12):
                tar.extractall(repo_dir, filter="fully_trusted")
            else:
                tar.extractall(repo_dir)
        base_sha = init_git_repo(repo_dir, message=f"swebench base {task.task_id}")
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
                output_tail=f"Docker unavailable for SWE-bench evaluation: {ver_or_err}",
                details={"docker_error": ver_or_err},
            )

        image = str(task.metadata["docker_image"])
        test_patch = str(task.metadata.get("test_patch") or "")
        fail_to_pass = list(task.metadata.get("fail_to_pass") or [])
        pass_to_pass = list(task.metadata.get("pass_to_pass") or [])
        test_cmd = _build_container_test_command(str(task.metadata["repo"]), fail_to_pass, pass_to_pass, test_patch)

        scratch_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=f"judge-swe-{task.task_id}-", dir=str(scratch_parent)) as tmp:
            jdir = Path(tmp)
            model_patch_file = jdir / "model.patch"
            test_patch_file = jdir / "test.patch"
            eval_script = jdir / "eval.sh"
            model_patch_file.write_text(snapshot.patch_diff or "", encoding="utf-8")
            test_patch_file.write_text(test_patch, encoding="utf-8")

            test_files = _test_files_from_patch(test_patch)
            restore_test_cmd = ""
            if test_files:
                quoted_tf = " ".join(f"'{tf}'" for tf in test_files)
                restore_test_cmd = f"git checkout -- {quoted_tf} >/dev/null 2>&1 || true\n"

            eval_script.write_text(
                "#!/usr/bin/env bash\n"
                "set -uo pipefail\n"
                "cd /testbed\n"
                "git checkout -- . >/dev/null 2>&1 || true\n"
                "git clean -fd >/dev/null 2>&1 || true\n"
                "if [ -s /eval/model.patch ]; then\n"
                "  git apply -v /eval/model.patch || { echo 'MODEL_PATCH_APPLY_FAILED' >&2; exit 102; }\n"
                "fi\n"
                + restore_test_cmd
                + "if [ -s /eval/test.patch ]; then\n"
                "  git apply -v /eval/test.patch || { echo 'TEST_PATCH_APPLY_FAILED' >&2; exit 103; }\n"
                "fi\n"
                "source /opt/miniconda3/etc/profile.d/conda.sh 2>/dev/null || true\n"
                "conda activate testbed 2>/dev/null || true\n"
                f"{test_cmd}\n",
                encoding="utf-8",
            )
            eval_script.chmod(0o755)

            # Agent execution (`execute`) already ran fully web-isolated (`allow_web=False`).
            # Post-hoc official SWE-bench Docker judging matches upstream harness default bridge
            # networking so tests like `psf/requests` `TARPIT` (`10.255.255.1` ConnectTimeout)
            # do not fail with `ENETUNREACH` under `--network none`.
            proc = subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "-v",
                    f"{jdir}:/eval:ro",
                    image,
                    "bash",
                    "/eval/eval.sh",
                ],
                text=True,
                capture_output=True,
                timeout=360,
                check=False,
            )
            combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
            passed, grade_info = _grade_swebench_output(
                str(task.metadata["repo"]),
                proc.stdout or "",
                proc.returncode,
                fail_to_pass,
                pass_to_pass,
            )
            return JudgeVerdict(
                passed=passed,
                baseline_passed=passed,
                oracle_passed=passed,
                output_tail=combined[-1200:],
                details={
                    "docker_image": image,
                    "test_cmd": test_cmd,
                    "returncode": proc.returncode,
                    "fail_to_pass_count": len(fail_to_pass),
                    "pass_to_pass_count": len(pass_to_pass),
                    **grade_info,
                },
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
            "detail": (
                f"cached={n_rows} instances (auto-downloads 500 Verified rows on first run), docker={dinfo}"
                if ok_docker
                else f"docker required: {dinfo}"
            ),
        }
