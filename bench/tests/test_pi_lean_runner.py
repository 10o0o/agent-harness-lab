#!/usr/bin/env python3
"""Unit tests for Pi JSONL ledger normalization (`parse_pi_json_ledger`) & exact price parity."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from core.ledger import load_price_sheet
from core.models import WorkspaceHandle
from run_opencode_vs_pi_lean import build_pi_cleanroom_command_and_env, parse_pi_json_ledger


class PiLeanLedgerTests(unittest.TestCase):
    def test_pi_usage_deduplicates_reasoning_from_completion_tokens_to_match_opencode(self) -> None:
        price_sheet = load_price_sheet()
        # Simulate exact token numbers from OpenCode exp2 flash-S0 trial 1:
        # uncached input = 19,183, non-reasoning output = 3,450, reasoning = 1,878
        # -> OpenAI completion_tokens (Pi `usage.output`) = 3,450 + 1,878 = 5,328
        # -> cacheRead = 78,080 -> totalTokens = 102,591 -> cost = $0.006308
        events = [
            {"type": "session", "version": 3, "id": "pi-test-1"},
            {
                "type": "message_end",
                "message": {
                    "role": "assistant",
                    "usage": {
                        "input": 1800,
                        "output": 1328,
                        "reasoning": 878,
                        "cacheRead": 0,
                        "cacheWrite": 0,
                        "totalTokens": 3128,
                    },
                },
            },
            {
                "type": "tool_execution_start",
                "toolCallId": "c1",
                "toolName": "edit",
                "args": {"path": "src/a.py"},
            },
            {
                "type": "tool_execution_end",
                "toolCallId": "c1",
                "toolName": "edit",
                "isError": False,
                "result": {"content": [{"type": "text", "text": "Edited src/a.py\n[fatal-syntax] E999"}]},
            },
            {
                "type": "tool_execution_start",
                "toolCallId": "c2",
                "toolName": "bash",
                "args": {"command": "pytest -q"},
            },
            {
                "type": "tool_execution_end",
                "toolCallId": "c2",
                "toolName": "bash",
                "isError": False,
                "result": {"content": [{"type": "text", "text": "[exit=0]\n2 passed"}], "details": {"exitCode": 0}},
            },
            {
                "type": "message_end",
                "message": {
                    "role": "assistant",
                    "usage": {
                        "input": 17383,
                        "output": 4000,
                        "reasoning": 1000,
                        "cacheRead": 78080,
                        "cacheWrite": 0,
                        "totalTokens": 99463,
                    },
                },
            },
        ]
        raw = "\n".join(json.dumps(e) for e in events) + "\n"
        lg = parse_pi_json_ledger(raw, price_sheet, model_key="opencode-go/deepseek-v4.1-flash")

        self.assertEqual(lg["first_turn_input_tokens"], 1800)
        self.assertEqual(lg["parent_steps"], 2)
        self.assertEqual(lg["tokens"], {"input": 19183, "output": 3450, "reasoning": 1878, "cache_read": 78080, "cache_write": 0})
        self.assertEqual(lg["total_tokens"], 102591)
        self.assertEqual(lg["run_cost_usd"], 0.006308)
        self.assertEqual(lg["edit_lint_triggers"], 1)
        self.assertEqual(lg["root_edit_calls"], 1)
        self.assertEqual(lg["parent_direct_test_runs"], 1)
        self.assertEqual(lg["verify_calls_after_last_edit"], 1)
        self.assertEqual(lg["last_verify_exit_code"], 0)

    def test_build_pi_cleanroom_command_supports_stock_pi_vanilla_vs_pi_lean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws = WorkspaceHandle(repo_dir=root, base_commit="HEAD")

            home_vanilla = root / "home_vanilla"
            home_vanilla.mkdir()
            cmd_v, _ = build_pi_cleanroom_command_and_env(
                run_root=root,
                trial_home=home_vanilla,
                workspace=ws,
                provider="opencode-go",
                model_id="deepseek-v4.1-flash",
                thinking="high",
                prompt="solve task",
                vanilla=True,
            )
            self.assertIn("-ne", cmd_v)
            self.assertIn("--no-mcp", cmd_v)
            self.assertNotIn("-e", cmd_v)
            self.assertNotIn("--tools", cmd_v)
            self.assertFalse((home_vanilla / ".pi/agent/pi-lean").exists())

            home_lean = root / "home_lean"
            home_lean.mkdir()
            cmd_l, _ = build_pi_cleanroom_command_and_env(
                run_root=root,
                trial_home=home_lean,
                workspace=ws,
                provider="opencode-go",
                model_id="deepseek-v4.1-flash",
                thinking="high",
                prompt="solve task",
                vanilla=False,
            )
            self.assertIn("-e", cmd_l)
            self.assertIn("--tools", cmd_l)
            self.assertTrue((home_lean / ".pi/agent/pi-lean/index.ts").is_file())


if __name__ == "__main__":
    unittest.main()
