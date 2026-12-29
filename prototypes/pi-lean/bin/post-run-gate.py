#!/usr/bin/env python3
"""Deterministic `$0` Post-Run Workspace Hygiene Check (`pi-lean` headless runner helper).

Per Experiment 4 (`Trigger Recall 0.0%`), static LLM diff judges (`Gate 3`) are
dropped completely. Escalation to a frontier `Solo` session relies strictly on:
  1. Real test/build execution failure (`--last-test-rc != 0`) or timeout
  2. Empty changeset / `git diff --check` conflict markers
  3. Fatal syntax errors in modified `.py` / `.sh` / `.js` / `.mjs` files
  4. Untracked build artifact litter (`.o`, `.so`, `.pyc`, `.tmp`, ELF binaries)
"""

from __future__ import annotations

import argparse
import json
import py_compile
import subprocess
import sys
from pathlib import Path

ARTIFACT_SUFFIXES = (".o", ".so", ".pyc", ".pyo", ".tmp", ".bak", ".orig", ".swp")


def _run_git(repo: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        text=True,
        capture_output=True,
        check=False,
    )


def _is_elf_binary(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return fh.read(4) == b"\x7fELF"
    except OSError:
        return False


def evaluate_workspace(
    repo: Path,
    *,
    agent_rc: int = 0,
    timed_out: bool = False,
    last_test_rc: int | None = None,
    retried_once: bool = False,
) -> dict[str, object]:
    reasons: list[str] = []

    if timed_out:
        return {
            "verdict": "ESCALATE_SOLO",
            "reasons": ["tier1_timeout"],
            "changedFiles": 0,
        }

    if agent_rc != 0:
        reasons.append(f"agent_nonzero_exit:{agent_rc}")

    status_proc = _run_git(repo, ["status", "--porcelain"])
    if status_proc.returncode != 0:
        return {
            "verdict": "ESCALATE_SOLO",
            "reasons": ["git_status_failed"],
            "changedFiles": 0,
        }

    changed_paths: list[Path] = []
    untracked_litter: list[str] = []
    for raw_line in status_proc.stdout.splitlines():
        if len(raw_line) < 4:
            continue
        code = raw_line[:2]
        rel = raw_line[3:].strip().split(" -> ")[-1]
        full = repo / rel
        changed_paths.append(full)
        if code == "??":
            if rel.endswith(ARTIFACT_SUFFIXES) or (full.is_file() and _is_elf_binary(full)):
                untracked_litter.append(rel)

    if not changed_paths:
        reasons.append("empty_changeset")

    diff_check = _run_git(repo, ["diff", "--check"])
    if diff_check.returncode != 0:
        reasons.append("git_diff_check_failed")

    if untracked_litter:
        reasons.append(f"untracked_build_artifacts:{','.join(untracked_litter[:5])}")

    for path in changed_paths:
        if not path.is_file():
            continue
        if path.suffix == ".py":
            try:
                py_compile.compile(str(path), doraise=True)
            except py_compile.PyCompileError:
                reasons.append(f"python_syntax_error:{path.name}")
        elif path.suffix in (".sh", ".bash"):
            chk = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True, check=False)
            if chk.returncode != 0:
                reasons.append(f"bash_syntax_error:{path.name}")
        elif path.suffix in (".js", ".mjs", ".cjs"):
            chk = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True, check=False)
            if chk.returncode != 0:
                reasons.append(f"node_syntax_error:{path.name}")

    if last_test_rc is not None and last_test_rc != 0:
        reasons.append(f"failing_test_rc:{last_test_rc}")

    if reasons:
        verdict = "ESCALATE_SOLO" if retried_once else "RETRY_SAME"
    else:
        verdict = "PASS"

    return {
        "verdict": verdict,
        "reasons": reasons,
        "changedFiles": len(changed_paths),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="pi-lean $0 deterministic workspace gate (no static LLM judge)")
    parser.add_argument("workspace", nargs="?", default=".", help="Target git workspace")
    parser.add_argument("--agent-rc", type=int, default=0, help="Pi process exit code")
    parser.add_argument("--timed-out", action="store_true", help="Whether Tier-1 run timed out")
    parser.add_argument("--last-test-rc", type=int, default=None, help="Exit code of last test run, if tracked")
    parser.add_argument("--retried-once", action="store_true", help="Escalate to frontier Solo if already retried")
    args = parser.parse_args(argv)

    result = evaluate_workspace(
        Path(args.workspace).resolve(),
        agent_rc=args.agent_rc,
        timed_out=args.timed_out,
        last_test_rc=args.last_test_rc,
        retried_once=args.retried_once,
    )
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
