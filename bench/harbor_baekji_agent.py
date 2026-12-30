#!/usr/bin/env python3
"""Official Harbor (`harbor-framework/harbor`) Installed-Agent Adapter for `baekji`.

Allows any third party to reproduce Terminal-Bench 2.0 and Senior SWE-bench evaluations
directly inside Harbor without using this repository's custom cleanroom runner:

    harbor run \\
      --dataset terminal-bench@2.0 \\
      --agent-import-path bench.harbor_baekji_agent:BaekjiAgent \\
      --model openai-codex/gpt-6.2-sol#medium

API keys are forwarded strictly via environment variables (`OPENAI_API_KEY`,
`ANTHROPIC_API_KEY`, `OPENCODE_API_KEY`, `AI_GATEWAY_API_KEY`, `DEEPSEEK_API_KEY`)
and never written to disk in plaintext.
"""

from __future__ import annotations

import json
import os
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:  # Prefer official Harbor base classes when `harbor` is installed.
    from harbor.agents.installed.base import BaseInstalledAgent as _HarborBase
    from harbor.agents.installed.base import ExecInput
    from harbor.models.agent.context import AgentContext
except ImportError:  # Fallback to `AbstractInstalledAgent` or standalone typed stubs.
    try:
        from harbor.agents.installed.base import AbstractInstalledAgent as _HarborBase  # type: ignore[attr-defined]
        from harbor.agents.installed.base import ExecInput
        from harbor.models.agent.context import AgentContext
    except ImportError:
        @dataclass
        class ExecInput:  # type: ignore[no-redef]
            command: str
            cwd: str | None = None
            env: dict[str, str] = field(default_factory=dict)
            timeout_sec: int | None = None

        @dataclass
        class AgentContext:  # type: ignore[no-redef]
            n_input_tokens: int | None = None
            n_cache_tokens: int | None = None
            n_output_tokens: int | None = None
            cost_usd: float | None = None
            metadata: dict[str, Any] = field(default_factory=dict)

        class _HarborBase:  # type: ignore[no-redef]
            def __init__(
                self,
                logs_dir: Path,
                model_name: str | None = None,
                *args: Any,
                **kwargs: Any,
            ) -> None:
                self.logs_dir = Path(logs_dir)
                self.model_name = model_name


FORWARDED_API_ENV_VARS: tuple[str, ...] = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENCODE_API_KEY",
    "AI_GATEWAY_API_KEY",
    "DEEPSEEK_API_KEY",
    "GEMINI_API_KEY",
)

AGENT_LOG_FILENAME = "baekji.jsonl"


def parse_baekji_jsonl_usage(jsonl_path: Path) -> dict[str, Any]:
    """Parse `baekji --mode json` NDJSON trajectory into Harbor token/step metrics."""
    input_tokens = 0
    cache_read_tokens = 0
    cache_write_tokens = 0
    output_tokens = 0
    reasoning_tokens = 0
    steps = 0
    peak_context = 0

    if not jsonl_path.is_file():
        return {
            "n_input_tokens": 0,
            "n_cache_tokens": 0,
            "n_output_tokens": 0,
            "steps": 0,
            "peak_context_tokens": 0,
        }

    for raw_line in jsonl_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        if ev.get("type") != "turn_end":
            continue
        msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
        usage = msg.get("usage") if isinstance(msg.get("usage"), dict) else ev.get("usage")
        if not isinstance(usage, dict):
            continue
        steps += 1
        inp = int(usage.get("input") or usage.get("input_tokens") or 0)
        cr = int(usage.get("cacheRead") or usage.get("cache_read") or 0)
        cw = int(usage.get("cacheWrite") or usage.get("cache_write") or 0)
        out = int(usage.get("output") or usage.get("output_tokens") or 0)
        reas = int(usage.get("reasoning") or usage.get("reasoning_tokens") or 0)
        input_tokens += inp
        cache_read_tokens += cr
        cache_write_tokens += cw
        output_tokens += out + reas
        reasoning_tokens += reas
        ctx = inp + cr + cw
        if ctx > peak_context:
            peak_context = ctx

    return {
        "n_input_tokens": input_tokens + cache_read_tokens + cache_write_tokens,
        "n_cache_tokens": cache_read_tokens,
        "n_output_tokens": output_tokens,
        "reasoning_tokens": reasoning_tokens,
        "steps": steps,
        "peak_context_tokens": peak_context,
    }


class BaekjiAgent(_HarborBase):
    """Harbor `BaseInstalledAgent` / `AbstractInstalledAgent` adapter for `10o0o/baekji`."""

    @staticmethod
    def name() -> str:
        return "baekji"

    def version(self) -> str:
        return getattr(self, "_version", None) or "latest"

    @property
    def _install_agent_template_path(self) -> Path:
        return Path(__file__).resolve().parent / "harbor" / "install_baekji.sh.j2"

    @property
    def install_agent_template_path(self) -> Path:
        return self._install_agent_template_path

    def create_run_agent_commands(self, instruction: str) -> list[ExecInput]:
        model_spec = self.model_name or os.environ.get("BAEKJI_MODEL") or "opencode-go/deepseek-v4.1-flash#high"
        max_steps = os.environ.get("BAEKJI_MAX_STEPS", "120")
        env: dict[str, str] = {"NO_COLOR": "1", "TERM": "dumb"}
        for var in FORWARDED_API_ENV_VARS:
            val = os.environ.get(var)
            if val:
                env[var] = val

        cmd = (
            f"baekji --mode json --approval full-auto "
            f"--model {shlex.quote(model_spec)} "
            f"--max-steps {shlex.quote(str(max_steps))} "
            f"-p {shlex.quote(instruction)} "
            f"2>/logs/agent/baekji.stderr.log | tee /logs/agent/{AGENT_LOG_FILENAME}"
        )
        return [ExecInput(command=cmd, env=env)]

    def populate_context_post_run(self, context: AgentContext) -> None:
        log_file = Path(self.logs_dir) / AGENT_LOG_FILENAME
        metrics = parse_baekji_jsonl_usage(log_file)
        context.n_input_tokens = metrics["n_input_tokens"]
        context.n_cache_tokens = metrics["n_cache_tokens"]
        context.n_output_tokens = metrics["n_output_tokens"]
        meta = dict(getattr(context, "metadata", None) or {})
        meta.update(
            {
                "harness": "baekji",
                "steps": metrics["steps"],
                "peak_context_tokens": metrics["peak_context_tokens"],
                "reasoning_tokens": metrics.get("reasoning_tokens", 0),
            }
        )
        context.metadata = meta
