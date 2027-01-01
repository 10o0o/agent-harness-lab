#!/usr/bin/env python3
"""Official Harbor (`harbor-framework/harbor >= 0.32`) Installed-Agent Adapter for `baekji`.

Allows any third party to reproduce Terminal-Bench 2.0 and Senior SWE-bench evaluations
directly inside Harbor without using this repository's custom cleanroom runner:

    # From official GitHub Releases (once published):
    PYTHONPATH=. harbor run \\
      --dataset terminal-bench@2.0 \\
      --agent bench.harbor_baekji_agent:BaekjiAgent \\
      --model opencode-go/deepseek-v4.1-flash#high

    # Pre-release / local static musl binary staging:
    PYTHONPATH=. BAEKJI_LOCAL_BIN=../baekji/target-musl/x86_64-unknown-linux-musl/release/baekji \\
      harbor run \\
      --path ~/.cache/agent-harness-bench/datasets/terminal-bench \\
      -i break-filter-js-from-html \\
      --agent bench.harbor_baekji_agent:BaekjiAgent \\
      --model opencode-go/deepseek-v4.1-flash#high

API keys are forwarded strictly via per-exec environment variables (`OPENAI_API_KEY`,
`ANTHROPIC_API_KEY`, `OPENCODE_API_KEY`, `AI_GATEWAY_API_KEY`, `DEEPSEEK_API_KEY`,
`OPENROUTER_API_KEY`, `GEMINI_API_KEY`) and are never written to disk in plaintext.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import uuid
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

try:  # Prefer official Harbor >= 0.32 base classes when `harbor` is installed.
    from harbor.agents.capabilities import AgentCapabilities
    from harbor.agents.installed.base import (
        ApiConnectionClosedError,
        ApiInternalServerError,
        ApiRateLimitError,
        ApiUsageLimitError,
        BaseInstalledAgent as _HarborBase,
        ErrorPattern,
        NetworkConnectionError,
    )
    from harbor.environments.base import BaseEnvironment
    from harbor.models.agent.context import AgentContext

    _HAS_HARBOR = True
except ImportError:  # Standalone typed stubs for host unit tests outside Harbor's venv.
    _HAS_HARBOR = False
    ErrorPattern = None  # type: ignore[assignment]
    ApiRateLimitError = None  # type: ignore[assignment]
    ApiUsageLimitError = None  # type: ignore[assignment]
    ApiInternalServerError = None  # type: ignore[assignment]
    ApiConnectionClosedError = None  # type: ignore[assignment]
    NetworkConnectionError = None  # type: ignore[assignment]

    @dataclass(frozen=True)
    class AgentCapabilities:  # type: ignore[no-redef]
        atif: bool = False
        skills: bool = False
        mcp_servers: bool = False

    class BaseEnvironment:  # type: ignore[no-redef]
        default_user: str | None = None

        async def upload_file(self, source_path: Path, target_path: str) -> None: ...
        async def exec(self, command: str, **kwargs: Any) -> Any: ...

    @dataclass
    class AgentContext:  # type: ignore[no-redef]
        n_input_tokens: int | None = None
        n_cache_tokens: int | None = None
        n_output_tokens: int | None = None
        cost_usd: float | None = None
        metadata: dict[str, Any] = field(default_factory=dict)

    class _HarborBase:  # type: ignore[no-redef]
        environment_logs_dir: PurePosixPath = PurePosixPath("/logs/agent")

        def __init__(
            self,
            logs_dir: Path,
            model_name: str | None = None,
            version: str | None = None,
            mcp_servers: list[Any] | None = None,
            skills_dir: str | None = None,
            *args: Any,
            **kwargs: Any,
        ) -> None:
            self.logs_dir = Path(logs_dir)
            self.model_name = model_name
            self._version = version
            self.mcp_servers: list[Any] = list(mcp_servers or [])
            self.skills_dir: str | None = skills_dir

        async def exec_as_root(
            self, environment: Any, command: str, **kwargs: Any
        ) -> Any:
            return await environment.exec(command=command, user="root", **kwargs)

        async def exec_as_agent(
            self, environment: Any, command: str, **kwargs: Any
        ) -> Any:
            return await environment.exec(command=command, **kwargs)


FORWARDED_API_ENV_VARS: tuple[str, ...] = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENCODE_API_KEY",
    "AI_GATEWAY_API_KEY",
    "DEEPSEEK_API_KEY",
    "OPENROUTER_API_KEY",
    "GEMINI_API_KEY",
    "ZAI_API_KEY",
    "KIMI_API_KEY",
    "MINIMAX_API_KEY",
    "FIREWORKS_API_KEY",
    "CEREBRAS_API_KEY",
)

AGENT_LOG_FILENAME = "baekji.jsonl"
AGENT_STDERR_FILENAME = "baekji.stderr.log"
TRAJECTORY_FILENAME = "trajectory.json"

_BG_RUNNING_RE = re.compile(r"^\[bg-(\d+)\s+running\b")
_BG_EXIT_RE = re.compile(r"^\[bg-(\d+)\s+exit=(-?\d+)\b")
_BG_SECTION_SPLIT_RE = re.compile(r"(?=(?:^|\n\n)\[bg-\d+\s+exit=)")


def _tool_result_text(result: Any) -> str | None:
    if result is None:
        return None
    if isinstance(result, str):
        return result
    if isinstance(result, list):
        parts = [
            str(item["text"])
            for item in result
            if isinstance(item, dict) and isinstance(item.get("text"), str)
        ]
        if parts:
            return "\n".join(parts)
    if isinstance(result, dict):
        content = result.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = [
                str(item["text"])
                for item in content
                if isinstance(item, dict) and isinstance(item.get("text"), str)
            ]
            if parts:
                return "\n".join(parts)
    return json.dumps(result, ensure_ascii=False)


def convert_baekji_jsonl_to_atif(
    jsonl_path: Path,
    *,
    agent_name: str = "baekji",
    agent_version: str = "unknown",
    model_name: str | None = None,
    instruction: str | None = None,
) -> dict[str, Any] | None:
    """Convert `baekji --mode json` NDJSON events into an ATIF-v1.7 trajectory dict."""
    if not jsonl_path.is_file():
        return None

    events: list[dict[str, Any]] = []
    for raw_line in jsonl_path.read_text(encoding="utf-8", errors="replace").split("\n"):
        line = raw_line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict):
            events.append(ev)

    if not events:
        return None

    session_id = "baekji-session"
    resolved_model = model_name
    steps: list[dict[str, Any]] = []
    tool_step_by_call_id: dict[str, dict[str, Any]] = {}
    bg_call_ids: dict[int, str] = {}
    total_prompt = 0
    total_completion = 0
    total_cached = 0
    total_reasoning = 0
    peak_context = 0
    agent_end_usage: dict[str, Any] | None = None

    if instruction:
        steps.append(
            {
                "step_id": 1,
                "source": "user",
                "message": instruction,
            }
        )

    for ev in events:
        etype = ev.get("type")
        if etype == "session":
            if isinstance(ev.get("id"), str) and ev["id"].strip():
                session_id = ev["id"].strip()
            if not resolved_model and isinstance(ev.get("model"), str):
                prov = ev.get("provider")
                resolved_model = f"{prov}/{ev['model']}" if isinstance(prov, str) and prov else ev["model"]
        elif etype == "message_start":
            msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
            if msg.get("role") == "custom" and msg.get("customType") == "ah-bg-bash":
                notice_text = _tool_result_text(msg.get("content")) or ""
                if not notice_text:
                    continue
                details = msg.get("details") if isinstance(msg.get("details"), dict) else {}
                raw_bg_ids = details.get("bgIds")
                raw_exit_codes = details.get("exitCodes")
                exit_by_bg_id: dict[int, int] = {}
                if isinstance(raw_bg_ids, list) and isinstance(raw_exit_codes, list):
                    for bg_raw, code_raw in zip(raw_bg_ids, raw_exit_codes):
                        if (
                            isinstance(bg_raw, int)
                            and not isinstance(bg_raw, bool)
                            and isinstance(code_raw, int)
                            and not isinstance(code_raw, bool)
                        ):
                            exit_by_bg_id[bg_raw] = code_raw
                sections = [c.strip() for c in _BG_SECTION_SPLIT_RE.split(notice_text) if c.strip()]
                for section in sections:
                    m_exit = _BG_EXIT_RE.match(section)
                    step_extra: dict[str, Any] = {"custom_type": "ah-bg-bash"}
                    if m_exit is not None:
                        bg_id = int(m_exit.group(1))
                        exit_code = exit_by_bg_id.get(bg_id, int(m_exit.group(2)))
                        step_extra["background_job_id"] = bg_id
                        step_extra["exit_code"] = exit_code
                        if exit_code != 0:
                            step_extra["is_error"] = True
                        origin_call_id = bg_call_ids.get(bg_id)
                        if origin_call_id:
                            step_extra["origin_tool_call_id"] = origin_call_id
                    steps.append(
                        {
                            "step_id": len(steps) + 1,
                            "source": "system",
                            "message": section,
                            "extra": step_extra,
                        }
                    )
        elif etype in {"message_end", "turn_end"}:
            msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
            if msg and msg.get("role") not in (None, "assistant"):
                continue
            content = msg.get("content") if isinstance(msg.get("content"), list) else []
            text_parts: list[str] = []
            reasoning_parts: list[str] = []
            tool_calls: list[dict[str, Any]] = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "text" and isinstance(block.get("text"), str):
                    text_parts.append(block["text"])
                elif btype == "thinking" and isinstance(block.get("thinking"), str):
                    reasoning_parts.append(block["thinking"])
                elif btype in {"toolCall", "tool_call", "tool_use"}:
                    call_id = str(block.get("id") or "")
                    fn_name = str(block.get("name") or "")
                    raw_args = block.get("arguments")
                    if raw_args is None and block.get("raw_input") is not None:
                        raw_args = {"raw_input": block["raw_input"]}
                    args_dict = raw_args if isinstance(raw_args, dict) else {"value": raw_args}
                    if call_id or fn_name:
                        tool_calls.append(
                            {
                                "tool_call_id": call_id,
                                "function_name": fn_name,
                                "arguments": args_dict,
                            }
                        )

            usage = msg.get("usage") if isinstance(msg.get("usage"), dict) else ev.get("usage")
            step_metrics: dict[str, Any] | None = None
            if isinstance(usage, dict):
                inp = int(usage.get("input") or usage.get("input_tokens") or 0)
                cr = int(usage.get("cacheRead") or usage.get("cache_read") or 0)
                cw = int(usage.get("cacheWrite") or usage.get("cache_write") or 0)
                out = int(usage.get("output") or usage.get("output_tokens") or 0)
                reas = int(usage.get("reasoning") or usage.get("reasoning_tokens") or 0)
                prompt_tok = inp + cr + cw
                comp_tok = out + reas
                total_prompt += prompt_tok
                total_completion += comp_tok
                total_cached += cr
                total_reasoning += reas
                if prompt_tok > peak_context:
                    peak_context = prompt_tok
                extra_m: dict[str, Any] = {}
                if reas > 0:
                    extra_m["reasoning_tokens"] = reas
                if cw > 0:
                    extra_m["cache_write_tokens"] = cw
                step_metrics = {
                    "prompt_tokens": prompt_tok,
                    "completion_tokens": comp_tok,
                    "cached_tokens": cr,
                }
                if extra_m:
                    step_metrics["extra"] = extra_m

            step: dict[str, Any] = {
                "step_id": len(steps) + 1,
                "source": "agent",
                "message": "\n".join(text_parts),
            }
            if resolved_model:
                step["model_name"] = resolved_model
            if reasoning_parts:
                step["reasoning_content"] = "\n".join(reasoning_parts)
            if tool_calls:
                step["tool_calls"] = tool_calls
                for tc in tool_calls:
                    if tc["tool_call_id"]:
                        tool_step_by_call_id[tc["tool_call_id"]] = step
            if step_metrics is not None:
                step["metrics"] = step_metrics
            stop_reason = msg.get("stopReason") or msg.get("stop_reason")
            if isinstance(stop_reason, str) and stop_reason:
                step["extra"] = {"stop_reason": stop_reason}
            steps.append(step)
        elif etype == "tool_execution_end":
            call_id = str(ev.get("toolCallId") or ev.get("tool_call_id") or "")
            target_step = tool_step_by_call_id.get(call_id)
            if target_step is None and steps and steps[-1].get("source") == "agent":
                target_step = steps[-1]
            if target_step is not None:
                obs = target_step.setdefault("observation", {"results": []})
                res_text = _tool_result_text(ev.get("result"))
                if res_text is not None:
                    m_bg = _BG_RUNNING_RE.match(res_text.lstrip())
                    if m_bg is not None:
                        bg_call_ids[int(m_bg.group(1))] = call_id
                res_entry: dict[str, Any] = {
                    "source_call_id": call_id or None,
                    "content": res_text,
                }
                if ev.get("isError") is True or ev.get("is_error") is True:
                    res_entry["extra"] = {"is_error": True}
                obs["results"].append(res_entry)
        elif etype == "agent_end" and isinstance(ev.get("usage"), dict):
            agent_end_usage = ev["usage"]

    if not any(s.get("source") == "agent" for s in steps):
        return None

    if total_prompt == 0 and total_completion == 0 and agent_end_usage is not None:
        inp = int(agent_end_usage.get("input") or 0)
        cr = int(agent_end_usage.get("cache_read") or agent_end_usage.get("cacheRead") or 0)
        cw = int(agent_end_usage.get("cache_write") or agent_end_usage.get("cacheWrite") or 0)
        out = int(agent_end_usage.get("output") or 0)
        reas = int(agent_end_usage.get("reasoning") or 0)
        total_prompt = inp + cr + cw
        total_completion = out + reas
        total_cached = cr
        total_reasoning = reas

    final_metrics: dict[str, Any] = {
        "total_steps": len(steps),
        "total_prompt_tokens": total_prompt,
        "total_completion_tokens": total_completion,
        "total_cached_tokens": total_cached,
    }
    final_extra: dict[str, Any] = {}
    if total_reasoning > 0:
        final_extra["reasoning_tokens"] = total_reasoning
    if peak_context > 0:
        final_extra["peak_context_tokens"] = peak_context
    if final_extra:
        final_metrics["extra"] = final_extra

    return {
        "schema_version": "ATIF-v1.7",
        "session_id": session_id,
        "agent": {
            "name": agent_name,
            "version": agent_version or "unknown",
            "model_name": resolved_model,
        },
        "steps": steps,
        "final_metrics": final_metrics,
    }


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
            "reasoning_tokens": 0,
            "steps": 0,
            "peak_context_tokens": 0,
        }

    for raw_line in jsonl_path.read_text(encoding="utf-8", errors="ignore").split("\n"):
        line = raw_line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        etype = ev.get("type")
        if etype not in {"message_end", "turn_end"}:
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


def _render_install_script(template_path: Path, version: str | None) -> str:
    raw = template_path.read_text(encoding="utf-8")
    ver = version if (version and version.strip()) else "latest"
    return raw.replace("{{ version | default('latest') }}", ver)


class BaekjiAgent(_HarborBase):
    """Official Harbor `BaseInstalledAgent` adapter for `10o0o/baekji`."""

    capabilities = AgentCapabilities(
        atif=True,
        skills=True,
        mcp_servers=True,
    )
    skip_model_parsing: bool = True
    if _HAS_HARBOR:
        ERROR_PATTERNS = [
            ErrorPattern(
                r"GoUsageLimit|usage_limit_reached|insufficient_quota|quota\s+exhausted",
                ApiUsageLimitError,
            ),
            ErrorPattern(
                r"HTTP\s+429|rate[_ ]?limit|too\s+many\s+requests",
                ApiRateLimitError,
            ),
            ErrorPattern(
                r"HTTP\s+50[0234]|internal\s+server\s+error",
                ApiInternalServerError,
            ),
            ErrorPattern(
                r"connection\s+closed|connection\s+reset|unexpected\s+eof|stream\s+closed",
                ApiConnectionClosedError,
            ),
            ErrorPattern(
                r"error\s+sending\s+request|dns\s+error|timed\s+out",
                NetworkConnectionError,
            ),
            *_HarborBase.ERROR_PATTERNS,
        ]

    def __init__(
        self,
        logs_dir: Path,
        model_name: str | None = None,
        *args: Any,
        local_bin: str | None = None,
        max_steps: int | str | None = None,
        **kwargs: Any,
    ) -> None:
        self._local_bin_arg = local_bin
        self._max_steps_arg = str(max_steps) if max_steps is not None else None
        self._last_instruction: str | None = None
        super().__init__(logs_dir, model_name=model_name, *args, **kwargs)

    @staticmethod
    def name() -> str:
        return "baekji"

    def version(self) -> str:
        return getattr(self, "_version", None) or "latest"

    @property
    def install_agent_template_path(self) -> Path:
        return Path(__file__).resolve().parent / "harbor" / "install_baekji.sh.j2"

    def _resolve_local_binary(self) -> Path | None:
        cand = self._local_bin_arg or os.environ.get("BAEKJI_LOCAL_BIN")
        if cand:
            p = Path(cand).expanduser().resolve()
            if p.is_file():
                return p
            raise FileNotFoundError(f"Requested BAEKJI_LOCAL_BIN / local_bin not found: {p}")
        return None

    def _resolve_auth_json_path(self) -> Path | None:
        explicit = os.environ.get("BAEKJI_AUTH_JSON_PATH", "").strip()
        if explicit:
            p = Path(explicit).expanduser().resolve()
            if p.is_file():
                return p
            raise FileNotFoundError(f"Requested BAEKJI_AUTH_JSON_PATH not found: {p}")
        force = os.environ.get("BAEKJI_FORCE_AUTH_JSON", "").strip().lower()
        if force in {"1", "true", "yes"}:
            p = (Path.home() / ".config" / "baekji" / "auth.json").resolve()
            if p.is_file():
                return p
            raise FileNotFoundError(f"BAEKJI_FORCE_AUTH_JSON enabled but not found: {p}")
        return None

    def _collect_forwarded_env(self) -> dict[str, str]:
        env: dict[str, str] = {"NO_COLOR": "1", "TERM": "dumb"}
        for var in FORWARDED_API_ENV_VARS:
            val = os.environ.get(var)
            if val:
                env[var] = val
        return env

    def build_run_command(
        self,
        instruction_remote_path: str,
        events_remote_path: str,
        stderr_remote_path: str,
    ) -> str:
        model_spec = self.model_name or os.environ.get("BAEKJI_MODEL") or "opencode-go/deepseek-v4.1-flash#high"
        raw_max_steps = (
            self._max_steps_arg
            if self._max_steps_arg is not None
            else os.environ.get("BAEKJI_MAX_STEPS")
        )
        max_steps_str = str(raw_max_steps).strip() if raw_max_steps is not None else ""
        max_steps_flag = (
            f"--max-steps {shlex.quote(max_steps_str)} "
            if max_steps_str and max_steps_str != "0"
            else ""
        )
        return (
            'if [ -f ".baekji/hooks.yaml" ] || [ -f ".ah/hooks.yaml" ]; then '
            "echo 'baekji: refusing to execute untrusted workspace hooks.yaml during benchmark run' >&2; "
            "exit 1; fi; "
            'PROMPT_CONTENT="$(cat ' + shlex.quote(instruction_remote_path) + ')"; '
            "{ exec 4>&1; status=$(exec 3>&1; { "
            "baekji --mode json --approval full-auto --no-hooks "
            f"--model {shlex.quote(model_spec)} "
            f"{max_steps_flag}"
            '--prompt="$PROMPT_CONTENT" '
            f'2>{shlex.quote(stderr_remote_path)} 3>&- 4>&-; echo "$?" >&3; }} | '
            f"tee {shlex.quote(events_remote_path)} 3>&- >&4"
            ') || status=$?; exec 4>&-; '
            f'if [ "${{status:-1}}" != 0 ]; then '
            f'[ -s {shlex.quote(stderr_remote_path)} ] && cat {shlex.quote(stderr_remote_path)} >&2; '
            'exit "${status:-1}"; fi; }'
        )

    async def install(self, environment: BaseEnvironment) -> None:
        local_bin = self._resolve_local_binary()
        if local_bin is not None:
            await environment.upload_file(local_bin, "/usr/local/bin/baekji")
            await self.exec_as_root(
                environment,
                command="chmod 0755 /usr/local/bin/baekji && /usr/local/bin/baekji --version",
            )
            return

        script = _render_install_script(self.install_agent_template_path, getattr(self, "_version", None))
        remote_script = f"/tmp/install-baekji-{uuid.uuid4().hex[:8]}.sh"
        if hasattr(self, "_upload_config_text"):
            await self._upload_config_text(
                environment,
                content=script,
                remote_path=remote_script,
                filename="install_baekji.sh",
            )
        else:
            await self.exec_as_root(
                environment,
                command=f"cat <<'__BAEKJI_INSTALL__' > {shlex.quote(remote_script)}\n{script}\n__BAEKJI_INSTALL__",
            )
        await self.exec_as_root(
            environment,
            command=f"chmod 0755 {shlex.quote(remote_script)} && bash {shlex.quote(remote_script)} && rm -f {shlex.quote(remote_script)}",
        )

    def _format_effective_instruction(
        self,
        instruction: str,
        *,
        staged_skills_dir: str | None = None,
    ) -> str:
        """Append task skills / MCP endpoint summaries ONLY when present (0 extra tokens otherwise)."""
        out = instruction
        skills_dir = getattr(self, "skills_dir", None)
        if skills_dir:
            shown_path = staged_skills_dir or skills_dir
            out += (
                f"\n\nSkills:\nTask skills are available in `{shown_path}` "
                f"(source: `{skills_dir}`). Read relevant skill files when needed."
            )
        mcp_servers = getattr(self, "mcp_servers", None) or []
        if mcp_servers:
            lines = ["\n\nMCP Servers:", "The following MCP servers are available for this task."]
            for srv in mcp_servers:
                if isinstance(srv, dict):
                    name = str(srv.get("name") or "mcp")
                    transport = str(srv.get("transport") or "http")
                    command = str(srv.get("command") or "")
                    args = srv.get("args") or []
                    url = str(srv.get("url") or "")
                else:
                    name = str(getattr(srv, "name", None) or "mcp")
                    transport = str(getattr(srv, "transport", None) or "http")
                    command = str(getattr(srv, "command", None) or "")
                    args = getattr(srv, "args", None) or []
                    url = str(getattr(srv, "url", None) or "")
                if transport == "stdio":
                    args_str = " ".join(str(a) for a in args)
                    cmd_str = f"{command} {args_str}".strip()
                    lines.append(f"- {name}: stdio transport, command: {cmd_str}")
                else:
                    lines.append(f"- {name}: {transport} transport, url: {url}")
            out += "\n".join(lines) + "\n"
        return out

    async def _probe_agent_identity(
        self, environment: BaseEnvironment
    ) -> tuple[str | None, str | None, bool]:
        """Return `(uid:gid, home_dir, home_writable)` for the container's default agent user."""
        probe_cmd = (
            'uid=$(id -u 2>/dev/null || true); '
            'gid=$(id -g 2>/dev/null || true); '
            'h="${HOME:-}"; '
            'if [ -n "$h" ] && [ -d "$h" ] && [ -w "$h" ]; then hw=1; else hw=0; fi; '
            'printf "%s\\t%s\\t%s\\t%s\\n" "$uid" "$gid" "$h" "$hw"'
        )
        res = await self.exec_as_agent(environment, command=probe_cmd)
        stdout = (getattr(res, "stdout", None) or "").strip()
        if not stdout:
            return None, None, False
        line = stdout.splitlines()[-1]
        parts = line.split("\t")
        if len(parts) < 4:
            return None, None, False
        uid, gid, home_dir, hw = (p.strip() for p in parts[:4])
        uid_gid = f"{uid}:{gid}" if uid.isdigit() and gid.isdigit() else None
        return uid_gid, (home_dir or None), (hw == "1")

    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        run_dir = PurePosixPath(f"/tmp/harbor-baekji-{uuid.uuid4().hex[:12]}")
        xdg_config = (run_dir / "xdg").as_posix()
        isolated_home = (run_dir / "home").as_posix()
        instruction_path = (run_dir / "instruction.txt").as_posix()
        logs_remote = getattr(self, "environment_logs_dir", PurePosixPath("/logs/agent"))
        events_path = (logs_remote / AGENT_LOG_FILENAME).as_posix()
        stderr_path = (logs_remote / AGENT_STDERR_FILENAME).as_posix()

        uid_gid, detected_home, home_writable = await self._probe_agent_identity(environment)
        effective_home = detected_home if (home_writable and detected_home) else isolated_home

        mkdir_targets = [run_dir.as_posix(), xdg_config]
        if effective_home == isolated_home:
            mkdir_targets.append(isolated_home)
        setup_parts = [
            "mkdir -p -m 700 " + " ".join(shlex.quote(p) for p in mkdir_targets),
            f"mkdir -p {shlex.quote(logs_remote.as_posix())}",
        ]

        staged_skills_dir: str | None = None
        skills_dir = getattr(self, "skills_dir", None)
        if skills_dir:
            staged_skills_dir = (PurePosixPath(effective_home) / ".agents" / "skills").as_posix()
            setup_parts.append(
                f"mkdir -p {shlex.quote(staged_skills_dir)} && "
                f"(cp -r {shlex.quote(skills_dir)}/. {shlex.quote(staged_skills_dir)}/ 2>/dev/null || true)"
            )

        if uid_gid:
            chown_targets = [run_dir.as_posix(), logs_remote.as_posix()]
            if staged_skills_dir and not staged_skills_dir.startswith(run_dir.as_posix() + "/"):
                chown_targets.append(staged_skills_dir)
            setup_parts.append(
                f"chown -R {shlex.quote(uid_gid)} " + " ".join(shlex.quote(p) for p in chown_targets)
            )
        await self.exec_as_root(environment, command=" && ".join(setup_parts))

        effective_instruction = self._format_effective_instruction(
            instruction,
            staged_skills_dir=staged_skills_dir,
        )
        self._last_instruction = effective_instruction

        if hasattr(self, "_upload_config_text"):
            await self._upload_config_text(
                environment,
                content=effective_instruction,
                remote_path=instruction_path,
                filename="instruction.txt",
            )
            if uid_gid:
                await self.exec_as_root(
                    environment,
                    command=f"chown {shlex.quote(uid_gid)} {shlex.quote(instruction_path)}",
                )
        else:
            await self.exec_as_agent(
                environment,
                command=f"printf '%s' {shlex.quote(effective_instruction)} > {shlex.quote(instruction_path)}",
            )

        cmd = self.build_run_command(instruction_path, events_path, stderr_path)
        env = self._collect_forwarded_env()
        env["XDG_CONFIG_HOME"] = xdg_config
        if effective_home == isolated_home:
            env["HOME"] = isolated_home

        auth_path = self._resolve_auth_json_path()
        remote_auth_path = (run_dir / "auth.json").as_posix()
        if auth_path is not None:
            await environment.upload_file(auth_path, remote_auth_path)
            auth_perm_cmd = f"chmod 600 {shlex.quote(remote_auth_path)}"
            if uid_gid:
                auth_perm_cmd = f"chown {shlex.quote(uid_gid)} {shlex.quote(remote_auth_path)} && " + auth_perm_cmd
            await self.exec_as_root(environment, command=auth_perm_cmd)
            env["BAEKJI_AUTH_PATH"] = remote_auth_path

        try:
            await self.exec_as_agent(environment, command=cmd, env=env)
        finally:
            try:
                await self.exec_as_root(
                    environment,
                    command=f"rm -rf {shlex.quote(run_dir.as_posix())}",
                )
            except Exception:
                pass
        self.populate_context_post_run(context)

    def populate_context_post_run(self, context: AgentContext) -> None:
        log_file = Path(self.logs_dir) / AGENT_LOG_FILENAME
        if not log_file.is_file():
            return
        atif = convert_baekji_jsonl_to_atif(
            log_file,
            agent_name=self.name(),
            agent_version=self.version(),
            model_name=self.model_name,
            instruction=self._last_instruction,
        )
        if atif is not None:
            (Path(self.logs_dir) / TRAJECTORY_FILENAME).write_text(
                json.dumps(atif, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        metrics = parse_baekji_jsonl_usage(log_file)
        if metrics["n_input_tokens"] > 0:
            context.n_input_tokens = metrics["n_input_tokens"]
        if metrics["n_cache_tokens"] > 0:
            context.n_cache_tokens = metrics["n_cache_tokens"]
        if metrics["n_output_tokens"] > 0:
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
