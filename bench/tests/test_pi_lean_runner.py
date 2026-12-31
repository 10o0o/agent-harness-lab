#!/usr/bin/env python3
"""Unit tests for Pi JSONL ledger normalization (`parse_pi_json_ledger`) & exact price parity."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1]
ARCHIVE_DIR = BENCH_DIR / "archive"
for _p in (str(ARCHIVE_DIR), str(BENCH_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.codex_runner import parse_codex_json_ledger
from core.ledger import load_price_sheet
from core.models import WorkspaceHandle
from run_exp7_frontier_pi_lean import extract_pi_conversation_digest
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
            self.assertNotIn("--tools", cmd_l)
            self.assertTrue((home_lean / ".pi/agent/pi-lean/index.ts").is_file())
            settings_l = json.loads((home_lean / ".pi/agent/settings.json").read_text(encoding="utf-8"))
            self.assertEqual(settings_l["defaultTools"], ["read", "bash", "grep", "apply_patch"])

            home_cm = root / "home_codemode"
            home_cm.mkdir()
            cmd_cm, _ = build_pi_cleanroom_command_and_env(
                run_root=root,
                trial_home=home_cm,
                workspace=ws,
                provider="opencode-go",
                model_id="deepseek-v4.1-flash",
                thinking="high",
                prompt="solve task",
                vanilla=False,
                enable_codemode=True,
            )
            self.assertIn("builtin:codemode", cmd_cm)
            settings_cm = json.loads((home_cm / ".pi/agent/settings.json").read_text(encoding="utf-8"))
            self.assertEqual(settings_cm["defaultTools"], ["read", "bash", "grep", "apply_patch", "codemode"])

            home_only = root / "home_only"
            home_only.mkdir()
            cmd_only, _ = build_pi_cleanroom_command_and_env(
                run_root=root,
                trial_home=home_only,
                workspace=ws,
                provider="opencode-go",
                model_id="deepseek-v4.1-flash",
                thinking="high",
                prompt="solve task",
                vanilla=False,
                enable_codemode=True,
                codemode_mode="only",
                mcp_servers={"svc_repos": {"command": "node", "args": ["s.mjs"], "exposure": "codemode"}},
            )
            self.assertNotIn("--no-mcp", cmd_only)
            self.assertIn("builtin:mcp", cmd_only)
            self.assertLess(cmd_only.index("builtin:codemode"), cmd_only.index("builtin:mcp"))
            settings_only = json.loads((home_only / ".pi/agent/settings.json").read_text(encoding="utf-8"))
            self.assertEqual(settings_only["codemode"], {"mode": "only"})
            self.assertTrue((home_only / ".pi/agent/mcp.json").is_file())

            home_plan = root / "home_plan"
            home_plan.mkdir()
            cmd_plan, _ = build_pi_cleanroom_command_and_env(
                run_root=root,
                trial_home=home_plan,
                workspace=ws,
                provider="opencode-go",
                model_id="deepseek-v4.1-flash",
                thinking="high",
                prompt="plan task",
                vanilla=False,
                session_args=["--session-id", "twin-1"],
                read_only_plan=True,
            )
            self.assertIn("--session-id", cmd_plan)
            self.assertIn("--tools", cmd_plan)
            self.assertIn("read,grep", cmd_plan)
            self.assertNotIn("--no-session", cmd_plan)

    def test_openai_codex_gpt62_pricing_and_handoff_digest(self) -> None:
        price_sheet = load_price_sheet()
        self.assertEqual(price_sheet["openai-codex/gpt-6.2-sol"], price_sheet["openai/gpt-6.2-sol"])
        ev = {
            "type": "message_end",
            "message": {
                "role": "assistant",
                "content": [{"type": "text", "text": "Checked authlib header validation in jose/jws.py"}],
                "usage": {"input": 2500, "output": 1000, "reasoning": 400, "cacheRead": 20000, "cacheWrite": 0},
            },
        }
        raw = json.dumps(ev) + "\n"
        lg = parse_pi_json_ledger(raw, price_sheet, model_key="openai-codex/gpt-6.2-sol")
        # 2500*2 + 1000*10 + 20000*0.10 = 5000 + 10000 + 2000 = 17000 / 1M = $0.017
        self.assertEqual(lg["run_cost_usd"], 0.017)
        digest = extract_pi_conversation_digest(raw, ["jose/jws.py"], "diff --git a/jose/jws.py b/jose/jws.py")
        self.assertIn("jose/jws.py", digest)
        self.assertIn("header validation", digest)

        err_ev = {
            "type": "message_end",
            "message": {
                "role": "assistant",
                "stopReason": "error",
                "errorMessage": "429 Too Many Requests",
                "usage": {"input": 0, "output": 0, "reasoning": 0, "cacheRead": 0, "cacheWrite": 0},
            },
        }
        lg_err = parse_pi_json_ledger(json.dumps(err_ev) + "\n", price_sheet, model_key="opencode-go/deepseek-v4.1-flash")
        self.assertEqual(lg_err["quota_errors"], ["429 Too Many Requests"])

    def test_codex_cli_json_ledger_deduplicates_cached_and_reasoning_tokens(self) -> None:
        price_sheet = load_price_sheet()
        events = [
            {"type": "thread.started", "thread_id": "t-1"},
            {"type": "item.completed", "item": {"type": "tool_call", "tool": "exec"}},
            {"type": "item.completed", "item": {"type": "file_change"}},
            {
                "type": "turn.completed",
                "usage": {
                    "input_tokens": 36256,
                    "cached_input_tokens": 28573,
                    "cache_write_input_tokens": 0,
                    "output_tokens": 1000,
                    "reasoning_output_tokens": 400,
                },
            },
        ]
        lg = parse_codex_json_ledger("\n".join(json.dumps(e) for e in events) + "\n", price_sheet)
        self.assertEqual(lg["tokens"], {"input": 7683, "output": 600, "reasoning": 400, "cache_read": 28573, "cache_write": 0})
        self.assertEqual(lg["tool_counts"], {"exec": 1, "file_change": 1})
        # 7683*2 + 1000*10 + 28573*0.10 = 15366 + 10000 + 2857.3 = 28223.3 / 1M = $0.028223
        self.assertEqual(lg["run_cost_usd"], 0.028223)

    def test_codex_overlap_aware_breakdown_does_not_inflate_tps_from_background_pty(self) -> None:
        from core.codex_runner import compute_codex_overlap_aware_breakdown

        # 100s run: startup=2s, shutdown=0s => active_wall=98s.
        # Steps 1..2 are pure non-overlapped (20s total, 800 output tokens => 40.0 tok/s).
        # Then a 70s background `unified_exec` PTY runs [22s, 92s] while Steps 3..5 generate
        # 2400 tokens concurrently (60s of LLM work inside the 70s PTY), followed by Step 6 (8s, 320 tokens).
        # Total output+reasoning = 3520 tokens => true LLM time = 88.0s, foreground tool wait = 10.0s,
        # background overlap = 60.0s (instead of naive 98 - 70 = 28s LLM / 125.7 tok/s!).
        sess_steps = [
            {"timestamp": "2026-12-30T00:00:12.000Z", "input": 3000, "cache_read": 0, "output": 400, "reasoning": 200},
            {"timestamp": "2026-12-30T00:00:22.000Z", "input": 3500, "cache_read": 2800, "output": 400, "reasoning": 200},
            {"timestamp": "2026-12-30T00:00:42.000Z", "input": 4000, "cache_read": 3400, "output": 800, "reasoning": 400},
            {"timestamp": "2026-12-30T00:01:02.000Z", "input": 4500, "cache_read": 3900, "output": 800, "reasoning": 400},
            {"timestamp": "2026-12-30T00:01:22.000Z", "input": 5000, "cache_read": 4400, "output": 800, "reasoning": 400},
            {"timestamp": "2026-12-30T00:01:40.000Z", "input": 5500, "cache_read": 4900, "output": 320, "reasoning": 120},
        ]
        tool_events = [
            {"tool": "command_execution", "category": "test_shell", "start_s": 22.0, "end_s": 92.0, "dur_s": 70.0},
        ]
        ledger = {"tokens": {"input": 4000, "cache_read": 19400, "output": 1800, "reasoning": 1720, "cache_write": 0}}
        bd = compute_codex_overlap_aware_breakdown(
            duration_sec=100.0,
            startup_s=2.0,
            shutdown_s=0.0,
            tool_events=tool_events,
            sess_steps=sess_steps,
            ledger=ledger,
        )
        self.assertAlmostEqual(bd["pure_non_overlap_tps"], 40.0, places=1)
        self.assertAlmostEqual(bd["llm_est_total"], 88.0, places=1)
        self.assertAlmostEqual(bd["tools_total"], 10.0, places=1)
        self.assertAlmostEqual(bd["tools_bg_overlap_est"], 60.0, places=1)
        self.assertEqual(bd["tools_pty_union"], 70.0)
        self.assertEqual(bd["pure_non_overlap_steps"], 2)
        self.assertEqual(bd["overlapped_steps"], 4)


if __name__ == "__main__":
    unittest.main()
