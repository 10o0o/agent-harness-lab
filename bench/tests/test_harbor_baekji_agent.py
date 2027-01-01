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

from harbor_baekji_agent import (
    AGENT_LOG_FILENAME,
    TRAJECTORY_FILENAME,
    AgentContext,
    BaekjiAgent,
    convert_baekji_jsonl_to_atif,
    parse_baekji_jsonl_usage,
)


class _FakeEnv:
    default_user = None

    def __init__(self, *, probe_stdout: str = "0\t0\t/root\t1\n") -> None:
        self.probe_stdout = probe_stdout
        self.uploads: list[tuple[Path, str]] = []
        self.execs: list[tuple[str, dict[str, str] | None]] = []

    async def upload_file(self, source_path: Path, target_path: str) -> None:
        self.uploads.append((Path(source_path), target_path))

    async def exec(self, command: str, env: dict[str, str] | None = None, **kwargs: object) -> object:
        self.execs.append((command, env))
        out = self.probe_stdout if "id -u" in command else "baekji 0.0.7"
        return type("Res", (), {"return_code": 0, "stdout": out, "stderr": ""})()


class HarborBaekjiAgentTests(unittest.TestCase):
    def test_install_template_exists_and_uses_musl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent = BaekjiAgent(logs_dir=Path(tmp), model_name="opencode-go/deepseek-v4.1-flash#high")
            self.assertEqual(agent.name(), "baekji")
            tpl = agent.install_agent_template_path
            self.assertTrue(tpl.is_file())
            body = tpl.read_text(encoding="utf-8")
            self.assertIn("baekji-linux-x86_64-musl.tar.gz", body)
            self.assertIn("baekji-linux-aarch64-musl.tar.gz", body)
            self.assertIn("10o0o/baekji", body)
            self.assertNotIn("|| true", body)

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
            self.assertIn("--no-hooks", cmd)
            self.assertIn("--model 'openai-codex/gpt-6.2-sol#medium'", cmd)
            self.assertIn("--max-steps 150", cmd)
            self.assertIn('--prompt="$PROMPT_CONTENT"', cmd)
            self.assertIn(".baekji/hooks.yaml", cmd)
            self.assertNotIn("dummy-test-placeholder", cmd)
            self.assertIsNotNone(run_env)
            self.assertEqual((run_env or {}).get("OPENCODE_API_KEY"), "dummy-test-placeholder")
            self.assertIn("XDG_CONFIG_HOME", run_env or {})

    def test_run_defaults_to_unlimited_steps_when_not_specified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
            os.environ, {"BAEKJI_MAX_STEPS": ""}, clear=False
        ):
            agent = BaekjiAgent(logs_dir=Path(tmp), model_name="openai-codex/gpt-6.3-astra#high")
            cmd = agent.build_run_command("/tmp/inst.txt", "/logs/events.jsonl", "/logs/err.log")
            self.assertNotIn("--max-steps", cmd)

            agent_zero = BaekjiAgent(logs_dir=Path(tmp), model_name="openai-codex/gpt-6.3-astra#high", max_steps=0)
            cmd_zero = agent_zero.build_run_command("/tmp/inst.txt", "/logs/events.jsonl", "/logs/err.log")
            self.assertNotIn("--max-steps", cmd_zero)

    def test_run_uploads_and_cleans_up_auth_json_when_configured(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_auth = Path(tmp) / "auth.json"
            fake_auth.write_text('{"openai_codex": null}\n', encoding="utf-8")
            with mock.patch.dict(os.environ, {"BAEKJI_AUTH_JSON_PATH": str(fake_auth)}, clear=False):
                agent = BaekjiAgent(logs_dir=Path(tmp), model_name="openai-codex/gpt-6.2-sol#medium")
                env = _FakeEnv()
                ctx = AgentContext()
                asyncio.run(agent.run("Solve task", env, ctx))  # type: ignore[arg-type]
                self.assertEqual(len(env.uploads), 1)
                self.assertTrue(env.uploads[0][1].endswith("/auth.json"))
                self.assertTrue(any("chmod 600" in c for c, _ in env.execs))
                self.assertTrue(any("rm -rf /tmp/harbor-baekji-" in c for c, _ in env.execs))
                run_calls = [(c, e) for c, e in env.execs if "baekji --mode json" in c]
                self.assertEqual(len(run_calls), 1)
                self.assertEqual((run_calls[0][1] or {}).get("BAEKJI_AUTH_PATH"), env.uploads[0][1])

    def test_capabilities_declare_atif_skills_and_mcp_servers(self) -> None:
        self.assertTrue(BaekjiAgent.capabilities.atif)
        self.assertTrue(BaekjiAgent.capabilities.skills)
        self.assertTrue(BaekjiAgent.capabilities.mcp_servers)

    def test_run_nonroot_nobody_chowns_and_isolates_unwritable_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_auth = Path(tmp) / "auth.json"
            fake_auth.write_text('{"openai_codex": null}\n', encoding="utf-8")
            with mock.patch.dict(os.environ, {"BAEKJI_AUTH_JSON_PATH": str(fake_auth)}, clear=False):
                agent = BaekjiAgent(logs_dir=Path(tmp), model_name="openai-codex/gpt-6.3-astra#high")
                env = _FakeEnv(probe_stdout="65534\t65534\t/nonexistent\t0\n")
                ctx = AgentContext()
                asyncio.run(agent.run("Solve replay task", env, ctx))  # type: ignore[arg-type]
                self.assertTrue(any("chown -R 65534:65534" in c and "/logs/agent" in c for c, _ in env.execs))
                self.assertTrue(any("chown 65534:65534" in c and "chmod 600" in c for c, _ in env.execs))
                run_calls = [(c, e) for c, e in env.execs if "baekji --mode json" in c]
                self.assertEqual(len(run_calls), 1)
                run_env = run_calls[0][1] or {}
                self.assertTrue(str(run_env.get("HOME", "")).endswith("/home"))
                # Zero extra tokens when neither skills_dir nor mcp_servers is configured
                self.assertEqual(agent._last_instruction, "Solve replay task")

    def test_run_stages_skills_and_appends_mcp_only_when_configured(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mcp = [
                {"name": "claims", "transport": "streamable-http", "url": "http://mcp:8000/mcp"},
                {"name": "local-tool", "transport": "stdio", "command": "uvx", "args": ["tool-mcp"]},
            ]
            agent = BaekjiAgent(
                logs_dir=Path(tmp),
                model_name="openai-codex/gpt-6.3-astra#high",
                skills_dir="/task/skills",
                mcp_servers=mcp,
            )
            env = _FakeEnv(probe_stdout="1000\t1000\t/home/agent\t1\n")
            ctx = AgentContext()
            asyncio.run(agent.run("Process claims", env, ctx))  # type: ignore[arg-type]
            self.assertTrue(any("/home/agent/.agents/skills" in c and "/task/skills" in c for c, _ in env.execs))
            self.assertIn("/home/agent/.agents/skills", agent._last_instruction or "")
            self.assertIn("MCP Servers:", agent._last_instruction or "")
            self.assertIn("claims: streamable-http transport, url: http://mcp:8000/mcp", agent._last_instruction or "")
            self.assertIn("local-tool: stdio transport, command: uvx tool-mcp", agent._last_instruction or "")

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

    def test_populate_context_writes_atif_v17_trajectory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            events = [
                {
                    "type": "session",
                    "id": "sess-123",
                    "cwd": "/app",
                    "model": "deepseek-v4.1-flash",
                    "provider": "opencode-go",
                },
                {
                    "type": "message_end",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {"type": "thinking", "thinking": "Inspecting main.rs"},
                            {"type": "text", "text": "Let me read the file."},
                            {
                                "type": "toolCall",
                                "id": "call_1",
                                "name": "read",
                                "arguments": {"path": "src/main.rs"},
                            },
                        ],
                        "usage": {
                            "input": 1000,
                            "cacheRead": 500,
                            "cacheWrite": 0,
                            "output": 80,
                            "reasoning": 40,
                        },
                        "stopReason": "toolUse",
                    },
                },
                {
                    "type": "tool_execution_end",
                    "toolCallId": "call_1",
                    "toolName": "read",
                    "isError": False,
                    "result": {"content": "fn main() {}"},
                },
                {
                    "type": "message_end",
                    "message": {
                        "role": "assistant",
                        "content": [{"type": "text", "text": "All fixed."}],
                        "usage": {
                            "input": 300,
                            "cacheRead": 1400,
                            "cacheWrite": 0,
                            "output": 20,
                            "reasoning": 0,
                        },
                        "stopReason": "stop",
                    },
                },
            ]
            (log_dir / AGENT_LOG_FILENAME).write_text(
                "\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8"
            )
            agent = BaekjiAgent(logs_dir=log_dir, model_name="opencode-go/deepseek-v4.1-flash#high")
            agent._last_instruction = "Fix the compile error"
            ctx = AgentContext()
            agent.populate_context_post_run(ctx)

            traj_path = log_dir / TRAJECTORY_FILENAME
            self.assertTrue(traj_path.is_file())
            traj = json.loads(traj_path.read_text(encoding="utf-8"))
            self.assertEqual(traj["schema_version"], "ATIF-v1.7")
            self.assertEqual(traj["session_id"], "sess-123")
            self.assertEqual(len(traj["steps"]), 3)
            self.assertEqual(traj["steps"][0]["source"], "user")
            self.assertEqual(traj["steps"][1]["reasoning_content"], "Inspecting main.rs")
            self.assertEqual(traj["steps"][1]["tool_calls"][0]["function_name"], "read")
            self.assertEqual(traj["steps"][1]["observation"]["results"][0]["source_call_id"], "call_1")
            self.assertEqual(traj["final_metrics"]["total_prompt_tokens"], 3200)
            self.assertEqual(traj["final_metrics"]["total_completion_tokens"], 140)
            self.assertEqual(traj["final_metrics"]["total_cached_tokens"], 1900)
            self.assertIsNone(convert_baekji_jsonl_to_atif(Path("/nonexistent/none.jsonl")))

    def test_atif_preserves_unicode_separators_and_bg_bash_completion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            events = [
                {"type": "session", "id": "sess-bg", "cwd": "/app", "model": "gpt-5"},
                {
                    "type": "message_end",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {"type": "text", "text": "Part 1\u2028Part 2"},
                            {"type": "toolCall", "id": "call_bg", "name": "bash", "arguments": {"command": "cargo test"}},
                        ],
                        "usage": {"input": 500, "cacheRead": 0, "cacheWrite": 0, "output": 40, "reasoning": 0},
                    },
                },
                {
                    "type": "tool_execution_end",
                    "toolCallId": "call_bg",
                    "toolName": "bash",
                    "isError": False,
                    "result": {"content": "[bg-1 running (>15.0s)] $ cargo test\ncompiling..."},
                },
                {
                    "type": "message_end",
                    "message": {
                        "role": "assistant",
                        "content": [{"type": "text", "text": "Checking src/lib.rs while tests run."}],
                        "usage": {"input": 600, "cacheRead": 0, "cacheWrite": 0, "output": 20, "reasoning": 0},
                    },
                },
                {
                    "type": "message_start",
                    "message": {
                        "role": "custom",
                        "customType": "ah-bg-bash",
                        "content": [{"type": "text", "text": "[bg-1 exit=1 (18.4s)] $ cargo test\ntest failed"}],
                        "details": {"source": "turn_end", "bgIds": [1], "exitCodes": [1]},
                    },
                },
            ]
            (log_dir / AGENT_LOG_FILENAME).write_text(
                "\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n", encoding="utf-8"
            )
            traj = convert_baekji_jsonl_to_atif(log_dir / AGENT_LOG_FILENAME, model_name="openai/gpt-5")
            self.assertIsNotNone(traj)
            assert traj is not None
            self.assertEqual(len(traj["steps"]), 3)
            self.assertEqual(traj["steps"][0]["message"], "Part 1\u2028Part 2")
            self.assertEqual(len(traj["steps"][0]["observation"]["results"]), 1)
            self.assertEqual(traj["steps"][1]["source"], "agent")
            self.assertEqual(traj["steps"][2]["source"], "system")
            self.assertEqual(
                traj["steps"][2]["extra"],
                {
                    "custom_type": "ah-bg-bash",
                    "background_job_id": 1,
                    "exit_code": 1,
                    "is_error": True,
                    "origin_tool_call_id": "call_bg",
                },
            )


if __name__ == "__main__":
    unittest.main()
