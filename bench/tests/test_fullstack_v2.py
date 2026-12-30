#!/usr/bin/env python3
"""Unit tests verifying P0-2 Fullstack Invariant Cleanroom v2 baseline PASS + 4/4 hidden oracle RED."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from adapters import get_adapter
from core.models import SnapshotArtifact
from fullstack_oracles import FULLSTACK_ORACLES


class FullstackV2AdapterTests(unittest.TestCase):
    def test_all_four_tasks_pass_baseline_and_fail_hidden_oracle_red(self) -> None:
        for key, src in FULLSTACK_ORACLES.items():
            compile(src, f"test_oracle_{key}.py", "exec")
        ad = get_adapter("fullstack_v2")
        tasks = ad.load_tasks(preset="full")
        self.assertEqual(len(tasks), 4)
        with tempfile.TemporaryDirectory(prefix="test-fs2-") as td:
            root = Path(td)
            for idx, task in enumerate(tasks):
                ws = ad.prepare_workspace(task, root / f"run-{idx}", root / f"home-{idx}")
                try:
                    snap = SnapshotArtifact(
                        label="initial",
                        repo_dir=ws.repo_dir,
                        commit_sha=ws.base_commit,
                        patch_diff="",
                        changed_files=(),
                    )
                    verdict = ad.score_patch_or_workspace(task, snap, root / "judge")
                    self.assertTrue(
                        verdict.baseline_passed,
                        msg=f"{task.task_id} baseline failed: {verdict.details} {verdict.output_tail}",
                    )
                    self.assertFalse(
                        verdict.oracle_passed,
                        msg=f"{task.task_id} hidden oracle unexpectedly passed on unmodified base",
                    )
                    self.assertNotIn("SyntaxError", verdict.output_tail)
                    self.assertNotIn("ImportError", verdict.output_tail)
                    self.assertIn("FAILED (failures=", verdict.output_tail)
                    self.assertFalse(verdict.passed)
                finally:
                    ws.cleanup()


if __name__ == "__main__":
    unittest.main()
