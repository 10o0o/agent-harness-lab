#!/usr/bin/env python3
"""Unit tests for the Harbor `BaekjiAgent` adapter (`bench/harbor_baekji_agent.py`)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BENCH_DIR = Path(__file__).resolve().parent.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from harbor_baekji_agent import AGENT_LOG_FILENAME, AgentContext, BaekjiAgent, parse_baekji_jsonl_usage


class HarborBaekjiAgentTests(unittest.TestCase):
    def test_install_template_exists_and_uses_musl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent = BaekjiAgent(logs_dir=Path(tmp), model_name="opencode-go/deepseek-v4.1-flash#high")
            self.assertEqual(agent.name(), "baekji")
            tpl = agent.install_agent_template_path
            self.assertTrue(tpl.is_file())
            body = tpl.read_text(encoding="utf-8")
            self.assertIn("baekji-linux-x86_64-musl.tar.gz", body)
            self.assertIn("10o0o/baekji", body)

    def test_create_run_agent_commands_quotes_instruction_and_forwards_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
            os.environ, {"OPENCODE_API_KEY": "dummy-test-placeholder"}, clear=False
        ):
            agent = BaekjiAgent(logs_dir=Path(tmp), model_name="openai-codex/gpt-6.2-sol#medium")
            cmds = agent.create_run_agent_commands("Fix bug with 'quotes' and $VARS")
            self.assertEqual(len(cmds), 1)
            c = cmds[0]
            self.assertIn("baekji --mode json --approval full-auto", c.command)
            self.assertIn("--model 'openai-codex/gpt-6.2-sol#medium'", c.command)
            self.assertIn(f"/logs/agent/{AGENT_LOG_FILENAME}", c.command)
            self.assertEqual(c.env.get("OPENCODE_API_KEY"), "dummy-test-placeholder")
            self.assertNotIn("dummy-test-placeholder", c.command)

    def test_populate_context_post_run_parses_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            events = [
                {"type": "turn_start"},
                {
                    "type": "turn_end",
                    "message": {
                        "usage": {"input": 1800, "cacheRead": 600, "cacheWrite": 0, "output": 120, "reasoning": 80}
                    },
                },
                {
                    "type": "turn_end",
                    "message": {
                        "usage": {"input": 400, "cacheRead": 2600, "cacheWrite": 0, "output": 90, "reasoning": 40}
                    },
                },
            ]
            (log_dir / AGENT_LOG_FILENAME).write_text(
                "\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8"
            )
            agent = BaekjiAgent(logs_dir=log_dir, model_name="opencode-go/deepseek-v4.1-flash#high")
            ctx = AgentContext()
            agent.populate_context_post_run(ctx)
            self.assertEqual(ctx.n_input_tokens, 5400)
            self.assertEqual(ctx.n_cache_tokens, 3200)
            self.assertEqual(ctx.n_output_tokens, 330)
            self.assertEqual(ctx.metadata["steps"], 2)
            self.assertEqual(ctx.metadata["peak_context_tokens"], 3000)

    def test_parse_missing_file_returns_zeroes(self) -> None:
        res = parse_baekji_jsonl_usage(Path("/nonexistent/baekji.jsonl"))
        self.assertEqual(res["n_input_tokens"], 0)
        self.assertEqual(res["steps"], 0)


if __name__ == "__main__":
    unittest.main()
