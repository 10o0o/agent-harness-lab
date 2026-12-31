#!/usr/bin/env python3
"""Unit tests for the official Harbor `BaekjiAgent` adapter (`bench/harbor_baekji_agent.py`)."""

from __future__ import annotations

import asyncio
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


class _FakeEnv:
    default_user = None

    def __init__(self) -> None:
        self.uploads: list[tuple[Path, str]] = []
        self.execs: list[tuple[str, dict[str, str] | None]] = []

    async def upload_file(self, source_path: Path, target_path: str) -> None:
        self.uploads.append((Path(source_path), target_path))

    async def exec(self, command: str, env: dict[str, str] | None = None, **kwargs: object) -> object:
        self.execs.append((command, env))
        return type("Res", (), {"return_code": 0, "stdout": "baekji 0.0.1", "stderr": ""})()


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

    def test_install_with_local_binary_uploads_and_chmods(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_bin = Path(tmp) / "baekji"
            fake_bin.write_bytes(b"\x7fELF")
            agent = BaekjiAgent(logs_dir=Path(tmp), model_name="opencode-go/deepseek-v4.1-flash#high", local_bin=str(fake_bin))
            env = _FakeEnv()
            asyncio.run(agent.install(env))  # type: ignore[arg-type]
            self.assertEqual(len(env.uploads), 1)
            self.assertEqual(env.uploads[0][1], "/usr/local/bin/baekji")
            self.assertTrue(any("chmod 0755 /usr/local/bin/baekji" in c for c, _ in env.execs))

    def test_run_forwards_api_env_without_embedding_secret_in_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
            os.environ, {"OPENCODE_API_KEY": "dummy-test-placeholder"}, clear=False
        ):
            agent = BaekjiAgent(logs_dir=Path(tmp), model_name="openai-codex/gpt-6.2-sol#medium", max_steps=150)
            env = _FakeEnv()
            ctx = AgentContext()
            asyncio.run(agent.run("Fix bug with 'quotes' and $VARS", env, ctx))  # type: ignore[arg-type]
            run_calls = [(c, e) for c, e in env.execs if "baekji --mode json" in c]
            self.assertEqual(len(run_calls), 1)
            cmd, run_env = run_calls[0]
            self.assertIn("--model 'openai-codex/gpt-6.2-sol#medium'", cmd)
            self.assertIn("--max-steps 150", cmd)
            self.assertNotIn("dummy-test-placeholder", cmd)
            self.assertIsNotNone(run_env)
            self.assertEqual((run_env or {}).get("OPENCODE_API_KEY"), "dummy-test-placeholder")

    def test_populate_context_post_run_parses_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            events = [
                {"type": "turn_start"},
                {
                    "type": "message_end",
                    "message": {
                        "usage": {"input": 1800, "cacheRead": 600, "cacheWrite": 0, "output": 120, "reasoning": 80}
                    },
                },
                {
                    "type": "message_end",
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
