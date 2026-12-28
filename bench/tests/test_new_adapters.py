#!/usr/bin/env python3
"""Unit tests for FeatureBench and SWE-bench-Live adapters."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from adapters import get_adapter, list_adapters
from adapters.featurebench import grade_featurebench_output, parse_py_or_json_list
from adapters.swebench_live import build_live_test_shell


class NewAdaptersTest(unittest.TestCase):
    def test_registry_contains_featurebench_and_swebench_live(self) -> None:
        names = {name for name, _, _ in list_adapters()}
        self.assertIn("featurebench", names)
        self.assertIn("swebench_live", names)
        self.assertEqual(get_adapter("featurebench").name, "featurebench")
        self.assertEqual(get_adapter("swebench_live").name, "swebench_live")

    def test_featurebench_list_parser_handles_python_and_json_literals(self) -> None:
        self.assertEqual(parse_py_or_json_list("['tests/a.py', 'tests/b.py']"), ["tests/a.py", "tests/b.py"])
        self.assertEqual(parse_py_or_json_list('["tests/c.py"]'), ["tests/c.py"])
        self.assertEqual(parse_py_or_json_list(["tests/d.py"]), ["tests/d.py"])
        self.assertEqual(parse_py_or_json_list(""), [])

    def test_featurebench_grader_requires_f2p_and_p2p_pass(self) -> None:
        ok, info = grade_featurebench_output(
            0,
            "PASSED tests/test_val.py::test_one\nPASSED tests/test_val.py::test_two\n",
            0,
            "PASSED tests/test_p2p.py::test_ok\n",
        )
        self.assertTrue(ok)
        self.assertEqual(info["f2p_passed"], 2)
        self.assertEqual(info["p2p_passed"], 1)

        # Reject empty F2P collection even with rc=0
        ok_empty, _ = grade_featurebench_output(0, "no tests ran\n", 0, "PASSED t::a\n")
        self.assertFalse(ok_empty)

        # Reject P2P regression
        ok_reg, _ = grade_featurebench_output(0, "PASSED t::a\n", 1, "FAILED t::b\n")
        self.assertFalse(ok_reg)

        # Accept pytest-pretty / pytest-sugar rc==0 output without "PASSED <nodeid>" lines
        ok_pretty, info_pretty = grade_featurebench_output(
            0,
            "   24 passed\n    1 skipped\n",
            0,
            "   112 passed\n    1 xfailed\n",
        )
        self.assertTrue(ok_pretty)
        self.assertEqual(info_pretty["f2p_passed"], 24)
        self.assertEqual(info_pretty["p2p_passed"], 112)

        # Reject pytest exit code 5 (no tests collected)
        ok_rc5, _ = grade_featurebench_output(5, "", 0, "10 passed\n")
        self.assertFalse(ok_rc5)

    def test_swebench_live_targeted_test_cmd_preserves_env_and_uv(self) -> None:
        cmd = build_live_test_shell(
            ["export OPENAI_API_KEY=fake-for-tests && uv run pytest -rA"],
            [],
            "diff --git a/tests/test_run_hooks.py b/tests/test_run_hooks.py\n",
            ["tests/test_run_hooks.py::test_a"],
        )
        self.assertIn("export OPENAI_API_KEY=fake-for-tests", cmd)
        self.assertIn("uv run pytest -rA --tb=short --color=no tests/test_run_hooks.py", cmd)


if __name__ == "__main__":
    unittest.main()
