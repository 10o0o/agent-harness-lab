#!/usr/bin/env python3
"""Sequential multi-repetition orchestrator for Part A (4-Arm 6-Task) and Part B (Large-Repo 2-Task)."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Part A + Part B multi-rep controlled benchmarks sequentially.")
    parser.add_argument("--reps", type=int, default=3)
    args = parser.parse_args()

    part_a_cmd = [
        sys.executable,
        str(BENCH_DIR / "runner.py"),
        "--tasks",
        "all",
        "--reps",
        str(args.reps),
        "--out-dir",
        str(BENCH_DIR / "results" / "controlled-4arm-20261227"),
    ]
    print(f"=== Running Part A (--reps {args.reps}, target {24 * args.reps} trials) ===", flush=True)
    rc_a = subprocess.call(part_a_cmd)
    if rc_a != 0:
        return rc_a

    part_b_cmd = [
        sys.executable,
        str(BENCH_DIR / "large_repo_runner.py"),
        "--reps",
        str(args.reps),
        "--out-dir",
        str(BENCH_DIR / "results" / "large-repo-ablation-20261227"),
    ]
    print(f"\n=== Running Part B (--reps {args.reps}, target {6 * args.reps} trials) ===", flush=True)
    return subprocess.call(part_b_cmd)


if __name__ == "__main__":
    sys.exit(main())
