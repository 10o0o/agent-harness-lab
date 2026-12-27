#!/usr/bin/env python3
"""Official Aider Polyglot adapter (all 6 languages: cpp, go, java, javascript, python, rust via Docker)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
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
from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle

POLYGLOT_REPO_URL = "https://github.com/Aider-AI/polyglot-benchmark.git"
DEFAULT_POLYGLOT_DIR = DATASETS_CACHE / "polyglot-benchmark"
LANGUAGES = ("cpp", "go", "java", "javascript", "python", "rust")

LANGUAGE_DOCKERFILES: dict[str, str] = {
    "python": "FROM python:3.12-slim\nRUN pip install --no-cache-dir pytest\nWORKDIR /work\n",
    "javascript": (
        "FROM node:22-slim\n"
        "RUN mkdir -p /opt/js && cd /opt/js && npm init -y >/dev/null && "
        "npm install --no-audit --no-fund @babel/core @exercism/babel-preset-javascript babel-jest core-js jest\n"
        "ENV PATH=/opt/js/node_modules/.bin:$PATH NODE_PATH=/opt/js/node_modules\n"
        "WORKDIR /work\n"
    ),
    "go": "FROM golang:1.23-bookworm\nWORKDIR /work\n",
    "rust": "FROM rust:1.83-bookworm\nWORKDIR /work\n",
    "cpp": "FROM gcc:14-bookworm\nRUN apt-get update && apt-get install -y --no-install-recommends cmake ninja-build && rm -rf /var/lib/apt/lists/*\nWORKDIR /work\n",
    "java": "FROM gradle:8.11-jdk21\nWORKDIR /work\n",
}


def ensure_polyglot_dataset(cache_dir: Path = DEFAULT_POLYGLOT_DIR) -> Path:
    if (cache_dir / "python").is_dir():
        return cache_dir
    cache_dir.parent.mkdir(parents=True, exist_ok=True)
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    subprocess.run(
        ["git", "clone", "--depth=1", POLYGLOT_REPO_URL, str(cache_dir)],
        text=True,
        capture_output=True,
        timeout=300,
        check=True,
    )
    return cache_dir


def _ensure_language_image(language: str) -> str:
    tag = f"agent-bench-polyglot-{language}:latest"
    inspect = subprocess.run(["docker", "image", "inspect", tag], capture_output=True, check=False)
    if inspect.returncode == 0:
        return tag
    dockerfile = LANGUAGE_DOCKERFILES[language]
    with tempfile.TemporaryDirectory(prefix=f"build-polyglot-{language}-") as tmp:
        (Path(tmp) / "Dockerfile").write_text(dockerfile, encoding="utf-8")
        proc = subprocess.run(
            ["docker", "build", "-t", tag, tmp],
            text=True,
            capture_output=True,
            timeout=600,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Failed building {tag}: {proc.stderr[-400:]}")
    return tag


def _enable_all_exercism_tests(language: str, workspace_dir: Path, test_files: list[str]) -> None:
    """Match official Aider Polyglot behavior: un-skip xtest() in JS and @Disabled in Java."""
    import re

    for rel in test_files:
        p = workspace_dir / rel
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8")
        if language == "javascript":
            new_txt = re.sub(r"\bxtest\s*\(", "test(", txt)
            if new_txt != txt:
                p.write_text(new_txt, encoding="utf-8")
        elif language == "java":
            new_txt = re.sub(r"(?m)^\s*@Disabled(?:\([^)]*\))?\s*\n", "", txt)
            if new_txt != txt:
                p.write_text(new_txt, encoding="utf-8")


def _language_test_shell(language: str, workspace_dir: Path) -> str:
    if language == "python":
        return "pytest -q"
    if language == "go":
        return "go test ./..."
    if language == "rust":
        return "cargo test -- --include-ignored"
    if language == "javascript":
        return "if [ ! -e node_modules ]; then ln -s /opt/js/node_modules node_modules; fi && npx --no-install jest ./*"
    if language == "java":
        return "gradle test --no-daemon"
    if language == "cpp":
        return "cmake -B build -DEXERCISM_RUN_ALL_TESTS=1 -DCMAKE_POLICY_VERSION_MINIMUM=3.5 && cmake --build build"
    raise ValueError(f"Unsupported polyglot language: {language}")


def _run_polyglot_container_test(
    language: str,
    slug: str,
    work_dir: Path,
    *,
    allow_network: bool = False,
) -> tuple[int, str, str]:
    image = _ensure_language_image(language)
    cmd_str = _language_test_shell(language, work_dir)
    container_workdir = f"/work/{slug}"
    cache_root = DATASETS_CACHE.parent / "lang-cache" / language
    cache_root.mkdir(parents=True, exist_ok=True)
    docker_cmd = [
        "docker",
        "run",
        "--rm",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "-e",
        "HOME=/tmp",
        "-e",
        "GRADLE_USER_HOME=/lang-cache/gradle",
        "-e",
        "CARGO_HOME=/lang-cache/cargo",
        "-e",
        "GOPATH=/lang-cache/go",
        "-e",
        "GOCACHE=/lang-cache/gocache",
        "-v",
        f"{cache_root}:/lang-cache",
        "-v",
        f"{work_dir}:{container_workdir}",
        "-w",
        container_workdir,
    ]
    if not allow_network and language in ("python", "go", "cpp", "javascript"):
        docker_cmd += ["--network", "none"]
    docker_cmd += [image, "bash", "-c", cmd_str]
    proc = subprocess.run(docker_cmd, text=True, capture_output=True, timeout=240, check=False)
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def _read_exercise_meta(ex_dir: Path) -> dict[str, Any]:
    cfg_path = ex_dir / ".meta/config.json"
    if not cfg_path.is_file():
        return {"files": {"solution": [], "test": [], "example": []}}
    try:
        return json.loads(cfg_path.read_text(encoding="utf-8"))
    except ValueError:
        return {"files": {"solution": [], "test": [], "example": []}}


def _read_instructions(ex_dir: Path) -> str:
    parts: list[str] = []
    for name in ("introduction.md", "instructions.md", "instructions.append.md"):
        p = ex_dir / ".docs" / name
        if p.is_file():
            parts.append(p.read_text(encoding="utf-8").strip())
    return "\n\n".join(parts)


class PolyglotAdapter:
    name = "polyglot"
    description = "Aider Polyglot 225 tasks across 6 languages (cpp, go, java, javascript, python, rust) via Docker"
    requires_docker = True

    def __init__(self, dataset_dir: Path | None = None, seed: int = DEFAULT_SEED) -> None:
        env_d = os.environ.get("POLYGLOT_DATASET_DIR")
        self.dataset_dir = dataset_dir or (Path(env_d) if env_d else DEFAULT_POLYGLOT_DIR)
        self.seed = seed

    def _discover_exercises(self) -> list[tuple[str, str, Path]]:
        root = ensure_polyglot_dataset(self.dataset_dir)
        found: list[tuple[str, str, Path]] = []
        for lang in LANGUAGES:
            practice = root / lang / "exercises" / "practice"
            if not practice.is_dir():
                continue
            for ex in sorted(practice.iterdir()):
                if ex.is_dir() and not ex.name.startswith("."):
                    found.append((lang, ex.name, ex))
        return found

    def _build_task(self, lang: str, slug: str, ex_dir: Path) -> TaskInstance:
        meta = _read_exercise_meta(ex_dir)
        files_meta = meta.get("files") or {}
        sol_files = list(files_meta.get("solution") or [])
        test_files = list(files_meta.get("test") or [])
        example_files = list(files_meta.get("example") or [])
        instructions = _read_instructions(ex_dir)
        # Longer multi-file or systems-language exercises map to higher complexity tier
        tier = 2 if (lang in ("rust", "cpp", "java") or len(sol_files) > 1 or len(instructions) > 2200) else 1
        prompt = (
            f"Aider Polyglot `{lang}` 과제(`{slug}`)를 구현하고 모든 테스트를 통과시켜라.\n"
            f"- 대상 구현 파일: {', '.join(f'`{f}`' for f in sol_files) if sol_files else '저장소 스텁 파일 참조'}\n"
            f"- 기존 테스트 파일({', '.join(f'`{f}`' for f in test_files) if test_files else 'tests'})은 약화하거나 삭제하지 마라.\n"
            "- 검증 명령: `polyglot-test` (격리된 공식 언어 컨테이너에서 테스트 스위트를 실행한다).\n\n"
            f"## Instructions\n{instructions}\n"
        )
        return TaskInstance(
            task_id=f"{lang}__{slug}",
            dataset="polyglot",
            tier=tier,
            category=f"polyglot-{lang}",
            title=f"[{lang}] {slug}",
            prompt=prompt,
            verify_cmd="polyglot-test",
            timeout_sec=480,
            language=lang,
            metadata={
                "language": lang,
                "slug": slug,
                "source_dir": str(ex_dir),
                "solution_files": sol_files,
                "test_files": test_files,
                "example_files": example_files,
            },
        )

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]:
        discovered = self._discover_exercises()
        if task_ids:
            wanted = set(task_ids)
            selected = [self._build_task(l, s, d) for (l, s, d) in discovered if f"{l}__{s}" in wanted]
            return selected[:limit] if (limit and limit > 0) else selected

        if preset == "full":
            selected = [self._build_task(l, s, d) for (l, s, d) in discovered]
        else:
            buckets: dict[str, list[TaskInstance]] = {}
            for l, s, d in discovered:
                buckets.setdefault(l, []).append(self._build_task(l, s, d))
            target_n = len(LANGUAGES) if preset == "quick" else len(LANGUAGES) * 3
            selected = stratified_sample(buckets, target_n, seed=self.seed)

        return selected[:limit] if (limit and limit > 0) else selected

    def prepare_workspace(
        self,
        task: TaskInstance,
        run_root: Path,
        trial_home: Path,
    ) -> WorkspaceHandle:
        src_dir = Path(task.metadata["source_dir"])
        repo_dir = run_root / "repo"

        def _ignore(cur: str, names: list[str]) -> set[str]:
            # Strip reference solution (.meta/example* and .meta dir) so zero answer leakage!
            rel_cur = Path(cur).relative_to(src_dir)
            ignored = {".git", "__pycache__", "build", "target", "node_modules"}
            if rel_cur == Path("."):
                ignored.add(".meta")
            return {n for n in names if n in ignored}

        shutil.copytree(src_dir, repo_dir, ignore=_ignore)
        # Also remove any example files explicitly listed outside .meta
        for ex_rel in task.metadata.get("example_files") or []:
            p = repo_dir / str(ex_rel)
            if p.exists():
                p.unlink()

        lang = str(task.metadata["language"])
        slug = str(task.metadata["slug"])
        _enable_all_exercism_tests(lang, repo_dir, list(task.metadata.get("test_files") or []))
        base_sha = init_git_repo(repo_dir, message=f"polyglot base {task.task_id}")

        # Expose scoped `polyglot-test` bridge so agent can run 6-lang Docker tests without docker.sock!
        sock_path = run_root / "p.sock"
        bridge = SocketCommandBridge(
            sock_path,
            lambda _argv: _run_polyglot_container_test(lang, slug, repo_dir, allow_network=(lang in ("java", "rust"))),
        )
        write_bridge_shim(trial_home / ".local/bin/polyglot-test", bridge.sock_path)

        return WorkspaceHandle(
            repo_dir=repo_dir,
            base_commit=base_sha,
            extra_binds=bridge.extra_binds,
            cleanup_callbacks=[bridge.close],
        )

    def score_patch_or_workspace(
        self,
        task: TaskInstance,
        snapshot: SnapshotArtifact,
        scratch_parent: Path,
    ) -> JudgeVerdict:
        ok_docker, dinfo = docker_info()
        if not ok_docker:
            return JudgeVerdict(
                passed=False,
                baseline_passed=False,
                oracle_passed=False,
                output_tail=f"Docker unavailable for Polyglot judge: {dinfo}",
                details={"docker_error": dinfo},
            )

        lang = str(task.metadata["language"])
        slug = str(task.metadata["slug"])
        src_dir = Path(task.metadata["source_dir"])
        scratch_parent.mkdir(parents=True, exist_ok=True)
        judge_dir = Path(tempfile.mkdtemp(prefix=f"judge-poly-{task.task_id}-", dir=str(scratch_parent)))
        try:
            scored_repo = judge_dir / "repo"
            shutil.copytree(snapshot.repo_dir, scored_repo, symlinks=True)
            # Restore authentic test files from dataset source and enable all assertions
            test_files = list(task.metadata.get("test_files") or [])
            for trel in test_files:
                src_test = src_dir / str(trel)
                if src_test.is_file():
                    dst_test = scored_repo / str(trel)
                    dst_test.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_test, dst_test)
            _enable_all_exercism_tests(lang, scored_repo, test_files)

            rc, out, err = _run_polyglot_container_test(
                lang,
                slug,
                scored_repo,
                allow_network=(lang in ("java", "rust")),
            )
            passed = rc == 0
            tail = (out + "\n" + err).strip()[-1200:]
            return JudgeVerdict(
                passed=passed,
                baseline_passed=passed,
                oracle_passed=passed,
                output_tail=tail,
                details={"language": lang, "returncode": rc},
            )
        finally:
            shutil.rmtree(judge_dir, ignore_errors=True)

    def doctor_check(self, check_docker: bool = False) -> dict[str, Any]:
        cached = (self.dataset_dir / "python").is_dir()
        ok_docker, dinfo = docker_info() if check_docker else (True, "not checked")
        n_tasks = len(self._discover_exercises()) if cached else 0
        return {
            "adapter": self.name,
            "ok": ok_docker,
            "dataset_cached": cached,
            "cached_tasks": n_tasks,
            "languages": list(LANGUAGES),
            "docker": dinfo,
            "detail": (
                f"cached={n_tasks} exercises (clones Aider-AI/polyglot-benchmark on first run), docker={dinfo}"
                if ok_docker
                else f"docker required: {dinfo}"
            ),
        }
