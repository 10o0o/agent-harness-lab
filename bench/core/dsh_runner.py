#!/usr/bin/env python3
"""Cleanroom `bwrap` runner and JSON telemetry parser for DeepSeek Harness (`@deepseek-ai/dsh`).

Supports both OpenCode Go (`opencode-go/deepseek-v4.1-flash`) and Vercel AI Gateway
(`vercel/deepseek/deepseek-v4.1-flash-1214`) with automatic `OpenCode Go -> Vercel`
quota fallback while keeping API keys strictly in child-process memory (never written to disk).
"""

from __future__ import annotations

import json
import os
import signal
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from core.cleanroom_net import ANTI_CHEAT_GIT_ENV, bwrap_anti_cheat_args
from core.ledger import compute_token_cost_usd, detect_quota_error
from core.models import QuotaExhaustedError, TaskInstance, WorkspaceHandle
from core.overrides import BASE_PATH, HOST_CACHE, HOST_HOME, _hide_path, _write_cleanroom_shims
from core.snapshots import extract_pre_and_post_snapshots

DEFAULT_DSH_BIN = Path(shutil.which("dsh") or (HOST_HOME / ".local/bin/dsh"))

PROVIDER_ROUTES: dict[str, dict[str, str]] = {
    "opencode-go": {
        "dsh_provider": "opencode-go",
        "model_id": "deepseek-v4.1-flash",
        "price_key": "opencode-go/deepseek-v4.1-flash",
        "env_var": "OPENCODE_API_KEY",
    },
    "vercel": {
        "dsh_provider": "vercel-gateway",
        "model_id": "deepseek/deepseek-v4.1-flash-1214",
        "price_key": "vercel/deepseek/deepseek-v4.1-flash-1214",
        "env_var": "AI_GATEWAY_API_KEY",
    },
}


def load_host_api_keys() -> dict[str, str]:
    """Load non-logged API keys in memory from local baekji/agent-harness auth store or env."""
    keys: dict[str, str] = {}
    for cand in (
        HOST_HOME / ".config/baekji/auth.json",
        HOST_HOME / ".config/agent-harness/auth.json",
    ):
        if cand.is_file():
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
                ak = data.get("api_keys") or {}
                if isinstance(ak, dict):
                    for k, v in ak.items():
                        if isinstance(v, str) and v.strip() and k not in keys:
                            keys[str(k)] = v.strip()
            except Exception:
                pass
    if os.environ.get("OPENCODE_API_KEY"):
        keys.setdefault("opencode-go", os.environ["OPENCODE_API_KEY"].strip())
    if os.environ.get("AI_GATEWAY_API_KEY"):
        keys.setdefault("vercel", os.environ["AI_GATEWAY_API_KEY"].strip())
    return keys


def build_dsh_cleanroom_patch(
    *,
    default_provider: str = "opencode-go",
    reasoning: str = "high",
    disable_web: bool = True,
) -> str:
    """Generate a non-secret `dsh --patch` YAML pinning dual providers and cleanroom toggles."""
    route = PROVIDER_ROUTES[default_provider]
    effort = reasoning if reasoning in {"off", "low", "high", "max"} else "high"
    web_block = (
        "- id: tool-web\n"
        "  disabled: true\n"
        "- id: web-search-deepseek\n"
        "  disabled: true\n"
        "- id: web-fetch-http\n"
        "  disabled: true\n"
        if disable_web
        else ""
    )
    return (
        "- id: session-telemetry-otel\n"
        "  disabled: true\n"
        "- id: session-title-llm\n"
        "  disabled: true\n"
        f"{web_block}"
        "- id: llm-pi-ai\n"
        "  config:\n"
        "    providers:\n"
        "      opencode-go:\n"
        "        displayName: OpenCode Go\n"
        "        apiKeyEnv: OPENCODE_API_KEY\n"
        "        api: openai-completions\n"
        "        baseURL: https://opencode.ai/inference/go/openai/v1\n"
        "        compat:\n"
        "          thinkingFormat: deepseek\n"
        f"        reasoning: {effort}\n"
        "        models:\n"
        "          - id: deepseek-v4.1-flash\n"
        "            name: DeepSeek V4.1 Flash\n"
        "            contextWindow: 250000\n"
        "            maxTokens: 16384\n"
        "            reasoningEfforts:\n"
        "              off:\n"
        "              low: low\n"
        "              high: high\n"
        "              max: max\n"
        "      vercel-gateway:\n"
        "        displayName: Vercel AI Gateway\n"
        "        apiKeyEnv: AI_GATEWAY_API_KEY\n"
        "        api: anthropic-messages\n"
        "        baseURL: https://ai-gateway.vercel.sh\n"
        f"        reasoning: {effort}\n"
        "        models:\n"
        "          - id: deepseek/deepseek-v4.1-flash-1214\n"
        "            name: DeepSeek V4.1 Flash Vercel\n"
        "            contextWindow: 250000\n"
        "            maxTokens: 16384\n"
        "            reasoningEfforts:\n"
        "              off:\n"
        "              low: low\n"
        "              high: high\n"
        "              max: max\n"
        "- id: agent-default-model\n"
        "  config:\n"
        f"    provider: {route['dsh_provider']}\n"
        f"    model: {route['model_id']}\n"
    )


def parse_dsh_json_stream(
    stdout: str,
    price_sheet: dict[str, dict[str, Any]],
    model_key: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], str | None]:
    """Parse `dsh --profile headless --json` NDJSON into normalized (ledger, tool_events, session_id)."""
    totals = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    steps = 0
    max_ctx = 0
    first_in = 0
    session_id: str | None = None
    tool_counts: dict[str, int] = {}
    tool_events: list[dict[str, Any]] = []
    quota_errors: list[dict[str, Any]] = []

    for raw_line in (stdout or "").splitlines():
        line = raw_line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        etype = str(ev.get("type") or "")
        if etype == "session" and isinstance(ev.get("sessionId"), str):
            session_id = ev["sessionId"]
        elif etype == "tool_call":
            tname = str(ev.get("tool") or "")
            inp = ev.get("input") if isinstance(ev.get("input"), dict) else {}
            cmd = str(inp.get("command") or inp.get("cmd") or "")
            if tname:
                tool_counts[tname] = tool_counts.get(tname, 0) + 1
            tool_events.append({"tool": tname, "command": cmd})
        elif etype == "status" and ev.get("phase") == "step_end":
            steps += 1
            u = ev.get("usage") if isinstance(ev.get("usage"), dict) else {}
            inp = int(u.get("inputTokens") or u.get("input") or 0)
            out = int(u.get("outputTokens") or u.get("output") or 0)
            reas = int(u.get("reasoningTokens") or u.get("reasoning") or 0)
            cr = int(u.get("cacheReadTokens") or u.get("cacheRead") or 0)
            cw = int(u.get("cacheWriteTokens") or u.get("cacheWrite") or 0)
            totals["input"] += inp
            totals["output"] += out
            totals["reasoning"] += reas
            totals["cache_read"] += cr
            totals["cache_write"] += cw
            ctx = inp + cr + cw
            if first_in == 0 and ctx > 0:
                first_in = ctx
            if ctx > max_ctx:
                max_ctx = ctx
        elif etype in {"error", "final"}:
            reason = ev.get("reason")
            msg = json.dumps(reason, ensure_ascii=False) if isinstance(reason, dict) else str(ev.get("message") or "")
            low = msg.lower()
            if any(k in low for k in ("quota", "gousagelimit", "usage_limit_reached", "insufficient_quota", "billing")):
                quota_errors.append({"model": model_key, "message": msg[:300]})

    total_tokens = sum(totals.values())
    total_prompt = totals["input"] + totals["cache_read"] + totals["cache_write"]
    cache_hit_pct = round((totals["cache_read"] / total_prompt * 100.0), 2) if total_prompt > 0 else 0.0
    p_entry = price_sheet.get(model_key)
    cost = compute_token_cost_usd(totals, p_entry)
    tier = str((p_entry or {}).get("tier", "flash"))

    ledger = {
        "source": "dsh_json_stream",
        "root_session_id": session_id,
        "session_count": 1,
        "child_session_count": 0,
        "agent_session_counts": {"dsh": 1},
        "parent_steps": steps,
        "total_tree_steps": steps,
        "first_turn_input_tokens": first_in,
        "parent_max_context_tokens": max_ctx,
        "tree_max_context_tokens": max_ctx,
        "edit_lint_triggers": 0,
        "stuck_detector_triggers": 0,
        "delegation_hint_triggers": 0,
        "explore_calls": 0,
        "general_calls": 0,
        "subagent_followup_calls": 0,
        "post_delegate_direct_reads": 0,
        "post_delegate_bounded_reads": 0,
        "parent_direct_test_runs": 0,
        "subagent_test_runs": 0,
        "root_edit_calls": 0,
        "verify_calls_after_last_edit": 0,
        "last_verify_exit_code": None,
        "tokens": totals,
        "total_tokens": total_tokens,
        "frontier_tokens": 0 if tier == "flash" else total_tokens,
        "flash_tokens": total_tokens if tier == "flash" else 0,
        "offloaded_token_share_pct": 100.0 if (tier == "flash" and total_tokens > 0) else 0.0,
        "cache_hit_pct": cache_hit_pct,
        "run_cost_usd": cost,
        "frontier_cost_usd": 0.0 if tier == "flash" else cost,
        "flash_cost_usd": cost if tier == "flash" else 0.0,
        "pre_final_review_cost_usd": cost,
        "final_review_incremental_cost_usd": 0.0,
        "stage_costs_usd": {"single": cost},
        "unpriced_models": [] if p_entry else [model_key],
        "quota_errors": quota_errors,
        "tool_counts": dict(sorted(tool_counts.items())),
        "sessions": [
            {
                "session_id": session_id or "dsh-ephemeral",
                "is_root": True,
                "agent": "dsh",
                "model": model_key,
                "tier": tier,
                "steps": steps,
                "max_context_tokens": max_ctx,
                "tokens": totals,
                "total_tokens": total_tokens,
                "cost_usd": cost,
            }
        ],
    }
    return ledger, tool_events, session_id


def build_dsh_cleanroom_command_and_env(
    *,
    dsh_bin: Path,
    run_root: Path,
    trial_home: Path,
    patch_file: Path,
    prompt: str,
    api_keys: dict[str, str],
    session_id: str | None = None,
    extra_binds: list[tuple[Path, Path, bool]] | None = None,
    extra_env: dict[str, str] | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Build bubblewrap cleanroom command for `@deepseek-ai/dsh --profile headless --json`."""
    for sub in (".dsh", ".local/bin", ".cache"):
        (trial_home / sub).mkdir(parents=True, exist_ok=True)
    _write_cleanroom_shims(trial_home, block_web_cli=True)

    args = [
        "bwrap",
        "--ro-bind", "/", "/",
        "--dev", "/dev",
        "--proc", "/proc",
        "--tmpfs", "/tmp",
    ]
    if HOST_CACHE.exists():
        args += ["--tmpfs", str(HOST_CACHE)]
    args += ["--bind", str(run_root), str(run_root)]

    hidden_dirs = [
        HOST_HOME / ".config",
        HOST_HOME / "workspace",
        HOST_HOME / ".local/state",
        HOST_HOME / ".local/share",
        HOST_HOME / ".agents",
        HOST_HOME / ".gemini",
        HOST_HOME / ".codex",
        HOST_HOME / ".claude",
        HOST_HOME / ".dsh",
        HOST_HOME / ".pi",
        HOST_HOME / ".serena",
        HOST_HOME / ".ssh",
        HOST_HOME / ".gnupg",
        HOST_HOME / ".aws",
        HOST_HOME / ".kube",
        HOST_HOME / ".docker",
        HOST_HOME / ".secrets",
        HOST_HOME / "templates",
    ]
    for hpath in hidden_dirs:
        _hide_path(args, hpath)
    for hist in (".bash_history", ".zsh_history", ".python_history"):
        hp = HOST_HOME / hist
        if hp.is_file():
            args += ["--ro-bind", "/dev/null", str(hp)]
    args += bwrap_anti_cheat_args(trial_home)
    for src_p, dst_p, writable in (extra_binds or []):
        if src_p.exists():
            args += ["--bind" if writable else "--ro-bind", str(src_p), str(dst_p)]

    env = {
        "PATH": os.pathsep.join([str(trial_home / ".local/bin"), str(HOST_HOME / ".local/bin"), BASE_PATH]),
        "HOME": str(trial_home),
        "DSH_HOME": str(trial_home / ".dsh"),
        "USER": os.environ.get("USER", "jake"),
        "LOGNAME": os.environ.get("LOGNAME", os.environ.get("USER", "jake")),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TERM": "dumb",
        "NO_COLOR": "1",
        "TMPDIR": "/tmp",
        "GIT_AUTHOR_NAME": "benchmark",
        "GIT_AUTHOR_EMAIL": "benchmark@example.invalid",
        "GIT_COMMITTER_NAME": "benchmark",
        "GIT_COMMITTER_EMAIL": "benchmark@example.invalid",
        **ANTI_CHEAT_GIT_ENV,
    }
    if api_keys.get("opencode-go"):
        env["OPENCODE_API_KEY"] = api_keys["opencode-go"]
    if api_keys.get("vercel"):
        env["AI_GATEWAY_API_KEY"] = api_keys["vercel"]
    if extra_env:
        env.update(extra_env)

    dsh_cmd = [
        str(dsh_bin),
        "--profile",
        "headless",
        "--patch",
        str(patch_file),
        "--json",
        "--permission-mode",
        "danger-full-access",
        "--approval-policy",
        "never",
    ]
    if session_id:
        dsh_cmd += ["--session-id", session_id]
    dsh_cmd.append(prompt)
    return args + dsh_cmd, env


def _run_dsh_single_route(
    *,
    dsh_bin: Path,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
    provider_name: str,
    reasoning: str,
    api_keys: dict[str, str],
    session_id: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    route = PROVIDER_ROUTES[provider_name]
    patch_file = run_root / f"dsh-patch-{provider_name}.yml"
    patch_file.write_text(
        build_dsh_cleanroom_patch(default_provider=provider_name, reasoning=reasoning, disable_web=True),
        encoding="utf-8",
    )
    cmd, env = build_dsh_cleanroom_command_and_env(
        dsh_bin=dsh_bin,
        run_root=run_root,
        trial_home=trial_home,
        patch_file=patch_file,
        prompt=task.prompt,
        api_keys=api_keys,
        session_id=session_id,
        extra_binds=workspace.extra_binds,
        extra_env=workspace.extra_env,
    )
    t0 = time.monotonic()
    timed_out = False
    proc = subprocess.Popen(
        cmd,
        cwd=str(workspace.repo_dir),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=task.timeout_sec)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
        stdout, stderr = proc.communicate()
        rc = proc.returncode
    duration_sec = round(time.monotonic() - t0, 3)

    is_quota, q_detail = detect_quota_error(stdout or "", stderr or "", rc)
    ledger, tool_events, sid = parse_dsh_json_stream(stdout or "", price_sheet, route["price_key"])
    if is_quota or ledger.get("quota_errors"):
        detail = q_detail or str((ledger.get("quota_errors") or [{}])[0].get("message") or "quota exhausted")
        raise QuotaExhaustedError(provider_hint=provider_name, detail=detail)

    pre_snap, post_snap, _ = extract_pre_and_post_snapshots(workspace, trial_home, run_root)
    trace = {
        "harness": "dsh",
        "provider": provider_name,
        "model": f"{route['price_key']}#{reasoning}",
        "root_session_id": sid,
        "tool_events": tool_events,
        "breakdown_sec": {
            "total": duration_sec,
            "async_detached_count": 0,
        },
    }
    exec_res = {
        "duration_sec": duration_sec,
        "returncode": rc,
        "timed_out": timed_out,
        "stdout": stdout or "",
        "stderr_tail": (stderr or "")[-800:],
        "root_session_id": sid,
        "active_provider": provider_name,
        "ledger": ledger,
        "pre_final_review_snapshot": pre_snap,
        "post_final_review_snapshot": post_snap,
    }
    return exec_res, trace


def run_dsh_with_trace(
    *,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
    reasoning: str = "high",
    primary_provider: str = "opencode-go",
    fallback_provider: str | None = "vercel",
    dsh_bin: Path = DEFAULT_DSH_BIN,
    session_id: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run `@deepseek-ai/dsh` on primary provider, automatically falling back on quota exhaustion."""
    api_keys = load_host_api_keys()
    try:
        return _run_dsh_single_route(
            dsh_bin=dsh_bin,
            task=task,
            run_root=run_root,
            trial_home=trial_home,
            workspace=workspace,
            price_sheet=price_sheet,
            provider_name=primary_provider,
            reasoning=reasoning,
            api_keys=api_keys,
            session_id=session_id,
        )
    except QuotaExhaustedError as exc:
        if not fallback_provider or fallback_provider == primary_provider:
            raise
        if not api_keys.get(fallback_provider):
            raise
        print(
            f"  [dsh fallback] {primary_provider} quota exhausted ({exc.detail[:90]}); "
            f"switching cleanly to {fallback_provider}",
            flush=True,
        )
        return _run_dsh_single_route(
            dsh_bin=dsh_bin,
            task=task,
            run_root=run_root,
            trial_home=trial_home,
            workspace=workspace,
            price_sheet=price_sheet,
            provider_name=fallback_provider,
            reasoning=reasoning,
            api_keys=api_keys,
            session_id=None,
        )
