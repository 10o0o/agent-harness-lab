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
import shlex
import uuid
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

try:  # Prefer official Harbor >= 0.32 base classes when `harbor` is installed.
    from harbor.agents.installed.base import BaseInstalledAgent as _HarborBase
    from harbor.environments.base import BaseEnvironment
    from harbor.models.agent.context import AgentContext

    _HAS_HARBOR = True
except ImportError:  # Standalone typed stubs for host unit tests outside Harbor's venv.
    _HAS_HARBOR = False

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
            *args: Any,
            **kwargs: Any,
        ) -> None:
            self.logs_dir = Path(logs_dir)
            self.model_name = model_name
            self._version = version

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
)

AGENT_LOG_FILENAME = "baekji.jsonl"
AGENT_STDERR_FILENAME = "baekji.stderr.log"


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

    skip_model_parsing: bool = True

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
        max_steps = self._max_steps_arg or os.environ.get("BAEKJI_MAX_STEPS") or "120"
        return (
            'PROMPT_CONTENT="$(cat ' + shlex.quote(instruction_remote_path) + ')"; '
            "{ exec 4>&1; status=$(exec 3>&1; { "
            "baekji --mode json --approval full-auto "
            f"--model {shlex.quote(model_spec)} "
            f"--max-steps {shlex.quote(str(max_steps))} "
            '-p "$PROMPT_CONTENT" '
            f'2>{shlex.quote(stderr_remote_path)} 3>&- 4>&-; echo "$?" >&3; }} | '
            f"tee {shlex.quote(events_remote_path)} 3>&- >&4"
            ') || status=$?; exec 4>&-; '
            'if [ "${status:-1}" != 0 ]; then exit "${status:-1}"; fi; }'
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

    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        run_dir = PurePosixPath(f"/tmp/harbor-baekji-{uuid.uuid4().hex[:12]}")
        instruction_path = (run_dir / "instruction.txt").as_posix()
        logs_remote = getattr(self, "environment_logs_dir", PurePosixPath("/logs/agent"))
        events_path = (logs_remote / AGENT_LOG_FILENAME).as_posix()
        stderr_path = (logs_remote / AGENT_STDERR_FILENAME).as_posix()

        await self.exec_as_agent(
            environment,
            command=(
                f"mkdir -p -m 700 {shlex.quote(run_dir.as_posix())} && "
                f"mkdir -p {shlex.quote(logs_remote.as_posix())}"
            ),
        )
        if hasattr(self, "_upload_config_text"):
            await self._upload_config_text(
                environment,
                content=instruction,
                remote_path=instruction_path,
                filename="instruction.txt",
            )
        else:
            await self.exec_as_agent(
                environment,
                command=f"printf '%s' {shlex.quote(instruction)} > {shlex.quote(instruction_path)}",
            )

        cmd = self.build_run_command(instruction_path, events_path, stderr_path)
        env = self._collect_forwarded_env()
        await self.exec_as_agent(environment, command=cmd, env=env)
        self.populate_context_post_run(context)

    def populate_context_post_run(self, context: AgentContext) -> None:
        log_file = Path(self.logs_dir) / AGENT_LOG_FILENAME
        if not log_file.is_file():
            return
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
