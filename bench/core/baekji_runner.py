#!/usr/bin/env python3
"""Cleanroom `bwrap` runner and Pi-compatible JSONL telemetry parser for `baekji` (formerly `ah`).

Provides canonical names (`DEFAULT_BAEKJI_BIN`, `build_baekji_command_and_env`,
`run_baekji_with_trace`) alongside backward-compatible aliases (`DEFAULT_RUST_BIN`,
`build_rust_command_and_env`, `run_rust_with_trace`).
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from core.cleanroom_net import ANTI_CHEAT_GIT_ENV, bwrap_anti_cheat_args
from core.ledger import _is_test_or_verify_shell
from core.models import TaskInstance, WorkspaceHandle
from core.overrides import BASE_PATH, HOST_CACHE, HOST_HOME, _hide_path, _write_cleanroom_shims
from core.pipeline import HEADLESS_PREFIX
from core.runtime_hygiene import classify_shell_command
from core.snapshots import capture_workspace_snapshot

REPO_ROOT = Path(__file__).resolve().parents[2]


def _resolve_default_baekji_bin() -> Path:
    found = shutil.which("baekji")
    if found:
        return Path(found)
    sibling = REPO_ROOT.parent / "baekji/target/release/baekji"
    if sibling.exists():
        return sibling
    return HOST_HOME / ".local/bin/baekji"


DEFAULT_BAEKJI_BIN = _resolve_default_baekji_bin()
DEFAULT_RUST_BIN = DEFAULT_BAEKJI_BIN  # Backward-compatible alias

BAEKJI_HOST_AUTH = (
    HOST_HOME / ".config/baekji/auth.json"
    if (HOST_HOME / ".config/baekji/auth.json").exists()
    else HOST_HOME / ".config/agent-harness/auth.json"
)
AH_HOST_AUTH = BAEKJI_HOST_AUTH


def compute_price_usd(tokens: dict[str, int], price_entry: dict[str, Any]) -> float:
    in_cost = tokens["input"] * float(price_entry.get("input", 0.0))
    out_cost = (tokens["output"] + tokens["reasoning"]) * float(price_entry.get("output", 0.0))
    cr_cost = tokens["cache_read"] * float(price_entry.get("cache_read", 0.0))
    cw_cost = tokens["cache_write"] * float(price_entry.get("cache_write", 0.0))
    return (in_cost + out_cost + cr_cost + cw_cost) / 1_000_000.0


def parse_pi_json_ledger(
    stdout: str,
    price_sheet: dict[str, dict[str, Any]],
    model_key: str = "opencode-go/deepseek-v4.1-flash",
) -> dict[str, Any]:
    """Parse `baekji --mode json` / `pi --mode json` JSONL stream into a normalized ledger dict."""
    agg = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    steps = 0
    first_turn_in = 0
    max_ctx = 0
    edit_lint_triggers = 0
    root_edit_calls = 0
    direct_test_runs = 0
    verify_after_last_edit = 0
    last_verify_rc: int | None = None
    tool_counts: dict[str, int] = {}
    tool_args_by_id: dict[str, dict[str, Any]] = {}
    quota_errors: list[str] = []
    session_id = "pi-ephemeral"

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

        etype = ev.get("type")
        if etype == "session" and isinstance(ev.get("id"), str):
            session_id = ev["id"]
        elif etype == "message_end":
            msg = ev.get("message")
            if not isinstance(msg, dict) or msg.get("role") != "assistant":
                continue
            stop_reason = str(msg.get("stopReason") or "")
            err_msg = str(msg.get("errorMessage") or "").strip()
            if stop_reason == "error" or err_msg:
                quota_errors.append(err_msg or f"stopReason={stop_reason}")
            usage = msg.get("usage")
            if not isinstance(usage, dict):
                continue
            inp = max(0, int(usage.get("input") or 0))
            raw_out = max(0, int(usage.get("output") or 0))
            reas = max(0, int(usage.get("reasoning") or 0))
            cr = max(0, int(usage.get("cacheRead") or 0))
            cw = max(0, int(usage.get("cacheWrite") or 0))
            tot_reported = int(usage.get("totalTokens") or 0)

            # In Pi/baekji JSONL, `usage.output` (`completion_tokens`) may include `reasoning`.
            if reas > 0 and raw_out >= reas and (tot_reported == 0 or tot_reported == inp + raw_out + cr + cw):
                non_reas_out = raw_out - reas
            else:
                non_reas_out = raw_out

            prompt_tok = inp + cr + cw
            if prompt_tok == 0 and raw_out == 0:
                continue

            steps += 1
            if first_turn_in == 0:
                first_turn_in = prompt_tok
            max_ctx = max(max_ctx, prompt_tok)

            agg["input"] += inp
            agg["output"] += non_reas_out
            agg["reasoning"] += reas
            agg["cache_read"] += cr
            agg["cache_write"] += cw

        elif etype == "tool_execution_start":
            tname = str(ev.get("toolName") or "")
            tcid = str(ev.get("toolCallId") or "")
            args = ev.get("args") if isinstance(ev.get("args"), dict) else {}
            if tname:
                tool_counts[tname] = tool_counts.get(tname, 0) + 1
            if tcid:
                tool_args_by_id[tcid] = args

        elif etype == "tool_execution_end":
            tname = str(ev.get("toolName") or "")
            tcid = str(ev.get("toolCallId") or "")
            args = tool_args_by_id.get(tcid, {})
            res = ev.get("result") if isinstance(ev.get("result"), dict) else {}
            details = res.get("details") if isinstance(res.get("details"), dict) else {}
            content = res.get("content") if isinstance(res.get("content"), list) else []
            text_blob = "\n".join(str(c.get("text") or "") for c in content if isinstance(c, dict))

            if "[fatal-syntax]" in text_blob:
                edit_lint_triggers += 1

            if tname in ("edit", "write", "apply_patch") and not ev.get("isError"):
                root_edit_calls += 1
                verify_after_last_edit = 0
                last_verify_rc = None
            elif tname == "bash":
                cmd_str = str(args.get("command") or args.get("cmd") or "")
                if _is_test_or_verify_shell(cmd_str, strict_suite_only=True):
                    direct_test_runs += 1
                if _is_test_or_verify_shell(cmd_str, strict_suite_only=False):
                    verify_after_last_edit += 1
                    rc_val = details.get("exitCode")
                    last_verify_rc = int(rc_val) if isinstance(rc_val, int) else (1 if ev.get("isError") else 0)

    p_entry = price_sheet.get(model_key)
    cost_usd = round(compute_price_usd(agg, p_entry), 6) if p_entry else 0.0
    tier = str((p_entry or {}).get("tier", "flash"))
    total_tokens = sum(agg.values())
    total_prompt = agg["input"] + agg["cache_read"] + agg["cache_write"]
    cache_hit_pct = round((agg["cache_read"] / total_prompt * 100.0), 2) if total_prompt > 0 else 0.0
    flash_tok = total_tokens if tier == "flash" else 0
    frontier_tok = 0 if tier == "flash" else total_tokens

    return {
        "source": "pi_json_stream",
        "session_count": 1,
        "child_session_count": 0,
        "agent_session_counts": {"pi-lean": 1},
        "parent_steps": steps,
        "total_tree_steps": steps,
        "first_turn_input_tokens": first_turn_in,
        "parent_max_context_tokens": max_ctx,
        "tree_max_context_tokens": max_ctx,
        "edit_lint_triggers": edit_lint_triggers,
        "stuck_detector_triggers": 0,
        "delegation_hint_triggers": 0,
        "explore_calls": 0,
        "general_calls": 0,
        "subagent_followup_calls": 0,
        "post_delegate_direct_reads": 0,
        "post_delegate_bounded_reads": 0,
        "parent_direct_test_runs": direct_test_runs,
        "subagent_test_runs": 0,
        "root_edit_calls": root_edit_calls,
        "verify_calls_after_last_edit": verify_after_last_edit,
        "last_verify_exit_code": last_verify_rc,
        "tokens": agg,
        "total_tokens": total_tokens,
        "frontier_tokens": frontier_tok,
        "flash_tokens": flash_tok,
        "offloaded_token_share_pct": round((flash_tok / total_tokens * 100.0), 2) if total_tokens > 0 else 0.0,
        "cache_hit_pct": cache_hit_pct,
        "run_cost_usd": cost_usd,
        "frontier_cost_usd": 0.0 if tier == "flash" else cost_usd,
        "flash_cost_usd": cost_usd if tier == "flash" else 0.0,
        "pre_final_review_cost_usd": cost_usd,
        "final_review_incremental_cost_usd": 0.0,
        "stage_costs_usd": {"single": cost_usd},
        "unpriced_models": [] if p_entry else [model_key],
        "quota_errors": quota_errors,
        "tool_counts": dict(sorted(tool_counts.items())),
        "sessions": [
            {
                "session_id": session_id,
                "is_root": True,
                "agent": "pi-lean",
                "model": model_key,
                "tier": tier,
                "steps": steps,
                "max_context_tokens": max_ctx,
                "tokens": agg,
                "total_tokens": total_tokens,
                "cost_usd": cost_usd,
            }
        ],
    }


def build_baekji_command_and_env(
    *,
    rust_bin: Path,
    run_root: Path,
    workspace: WorkspaceHandle,
    trial_home: Path,
    model_spec: str,
    prompt: str,
    async_bash: bool = True,
    shadow_verify: bool = False,
    transport: str = "auto",
) -> tuple[list[str], dict[str, str]]:
    """Provision cleanroom `bwrap` isolation for `baekji` matching `dsh` & `codex`."""
    ah_stage_dir = trial_home / ".ah"
    ah_cfg_dir = trial_home / ".config/agent-harness"
    ah_stage_dir.mkdir(parents=True, exist_ok=True)
    ah_cfg_dir.mkdir(parents=True, exist_ok=True)
    for sub in (".local/share", ".local/state", ".cache"):
        (trial_home / sub).mkdir(parents=True, exist_ok=True)

    _write_cleanroom_shims(trial_home, block_web_cli=True)

    staged_bin = ah_stage_dir / "ah"
    staged_harness_cfg = ah_stage_dir / "harness.yaml"
    staged_profiles_cfg = ah_stage_dir / "profiles.yaml"
    staged_bin.touch()
    staged_harness_cfg.touch()
    staged_profiles_cfg.touch()

    args = [
        "bwrap",
        "--die-with-parent",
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
        HOST_HOME / ".pi",
        HOST_HOME / ".local/state",
        HOST_HOME / ".local/share/dotfiles",
        HOST_HOME / ".local/share/agent-guard",
        HOST_HOME / ".local/share/keyrings",
        HOST_HOME / ".agents",
        HOST_HOME / ".gemini",
        HOST_HOME / ".codex",
        HOST_HOME / ".claude",
        HOST_HOME / ".omo",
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

    args += [
        "--ro-bind", str(rust_bin), str(staged_bin),
        "--ro-bind", str(REPO_ROOT / "configs/harness.yaml"), str(staged_harness_cfg),
        "--ro-bind", str(REPO_ROOT / "configs/profiles.yaml"), str(staged_profiles_cfg),
    ]

    mount_auth = ah_cfg_dir / "auth.json"
    if BAEKJI_HOST_AUTH.is_file():
        mount_auth.touch()
        args += ["--bind", str(BAEKJI_HOST_AUTH), str(mount_auth)]

    args += bwrap_anti_cheat_args(trial_home)
    for src_p, dst_p, writable in (workspace.extra_binds or []):
        if src_p.exists():
            args += ["--bind" if writable else "--ro-bind", str(src_p), str(dst_p)]

    session_file = trial_home / "session.jsonl"
    ah_cmd = [
        str(staged_bin),
        "--mode",
        "json",
        "--cwd",
        str(workspace.repo_dir),
        "--config",
        str(staged_harness_cfg),
        "--profiles",
        str(staged_profiles_cfg),
        "--session",
        str(session_file),
        "--model",
        model_spec,
        "--transport",
        transport,
        "-p",
        prompt,
    ]
    if not async_bash:
        ah_cmd.append("--no-async-bash")
    if not shadow_verify:
        ah_cmd.append("--no-shadow-verify")

    env = {
        "PATH": os.pathsep.join([str(trial_home / ".local/bin"), BASE_PATH]),
        "HOME": str(trial_home),
        "AGENT_HARNESS_AUTH_PATH": str(mount_auth),
        "USER": os.environ.get("USER", "bench"),
        "LOGNAME": os.environ.get("LOGNAME", os.environ.get("USER", "bench")),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TERM": "dumb",
        "NO_COLOR": "1",
        "XDG_CONFIG_HOME": str(trial_home / ".config"),
        "XDG_DATA_HOME": str(trial_home / ".local/share"),
        "XDG_STATE_HOME": str(trial_home / ".local/state"),
        "XDG_CACHE_HOME": str(trial_home / ".cache"),
        "TMPDIR": "/tmp",
        "GIT_AUTHOR_NAME": "benchmark",
        "GIT_AUTHOR_EMAIL": "benchmark@example.invalid",
        "GIT_COMMITTER_NAME": "benchmark",
        "GIT_COMMITTER_EMAIL": "benchmark@example.invalid",
        **ANTI_CHEAT_GIT_ENV,
    }
    if workspace.extra_env:
        env.update(workspace.extra_env)

    return args + ["--"] + ah_cmd, env


def run_baekji_with_trace(
    *,
    rust_bin: Path = DEFAULT_BAEKJI_BIN,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
    model_spec: str,
    model_key: str,
    arm_name: str = "baekji",
    async_bash: bool = True,
    shadow_verify: bool = False,
    transport: str = "auto",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run `baekji` in cleanroom `bwrap`, collecting monotonic per-turn and tool traces."""
    prompt = HEADLESS_PREFIX + task.prompt
    cmd, env = build_baekji_command_and_env(
        rust_bin=rust_bin,
        run_root=run_root,
        workspace=workspace,
        trial_home=trial_home,
        model_spec=model_spec,
        prompt=prompt,
        async_bash=async_bash,
        shadow_verify=shadow_verify,
        transport=transport,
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

    def _watchdog() -> None:
        nonlocal timed_out
        if proc.poll() is None:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                proc.kill()

    timer = threading.Timer(task.timeout_sec, _watchdog)
    timer.daemon = True
    timer.start()

    raw_lines: list[str] = []
    turns: list[dict[str, Any]] = []
    tool_events: list[dict[str, Any]] = []
    step = 0
    llm_t0: float | None = None
    first_delta_t: float | None = None
    tool_start_by_id: dict[str, tuple[float, str, dict[str, Any]]] = {}
    shadow_launches = 0
    shadow_coalesce_hits_reported = 0

    assert proc.stdout is not None
    try:
        for ln in proc.stdout:
            now = time.monotonic() - t0
            raw_lines.append(ln)
            s = ln.strip()
            if not s.startswith("{"):
                continue
            try:
                ev = json.loads(s)
            except ValueError:
                continue
            if not isinstance(ev, dict):
                continue
            et = ev.get("type")
            msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
            if et == "message_start" and msg.get("role") == "assistant":
                step += 1
                llm_t0 = now
                first_delta_t = None
            elif et == "message_update" and llm_t0 is not None and first_delta_t is None:
                first_delta_t = now
            elif et == "message_end" and msg.get("role") == "assistant":
                u = msg.get("usage") or {}
                ttft = (first_delta_t - llm_t0) if (first_delta_t is not None and llm_t0 is not None) else 0.0
                dec = (
                    (now - first_delta_t)
                    if first_delta_t is not None
                    else ((now - llm_t0) if llm_t0 is not None else 0.0)
                )
                tcs = [
                    c.get("name")
                    for c in (msg.get("content") or [])
                    if isinstance(c, dict) and c.get("type") == "toolCall"
                ]
                turns.append(
                    {
                        "step": step,
                        "start_s": round(llm_t0 or now, 3),
                        "end_s": round(now, 3),
                        "ttft_s": round(ttft, 3),
                        "decode_s": round(dec, 3),
                        "input": int(u.get("input") or 0),
                        "cache_read": int(u.get("cacheRead") or 0),
                        "output": int(u.get("output") or 0),
                        "reasoning": int(u.get("reasoning") or 0),
                        "tools": tcs,
                    }
                )
                llm_t0 = None
            elif et == "tool_execution_start":
                tcid = str(ev.get("toolCallId") or "")
                tname = str(ev.get("toolName") or "")
                targs = ev.get("args") if isinstance(ev.get("args"), dict) else {}
                tool_start_by_id[tcid] = (now, tname, targs)
            elif et == "tool_execution_end":
                tcid = str(ev.get("toolCallId") or "")
                st_s, tname, targs = tool_start_by_id.pop(tcid, (now, str(ev.get("toolName") or ""), {}))
                dt = max(0.0, now - st_s)
                cmd_str = str(targs.get("command") or "") if tname == "bash" else ""
                cat = classify_shell_command(cmd_str) if tname == "bash" else tname
                res = ev.get("result") if isinstance(ev.get("result"), dict) else {}
                details = res.get("details") if isinstance(res.get("details"), dict) else {}
                tool_events.append(
                    {
                        "tool": tname,
                        "category": cat,
                        "start_s": round(st_s, 3),
                        "end_s": round(now, 3),
                        "dur_s": round(dt, 3),
                        "is_error": bool(ev.get("isError")),
                        "exit_code": details.get("exitCode"),
                        "shadow_coalesced": bool(details.get("shadowCoalesced")),
                        "status": details.get("status"),
                        "command": cmd_str[:400] if cmd_str else None,
                    }
                )
            elif et == "agent_end":
                shadow_launches = int(ev.get("shadow_launches") or 0)
                shadow_coalesce_hits_reported = int(ev.get("shadow_coalesce_hits") or 0)
        stderr = proc.stderr.read() if proc.stderr else ""
        rc = proc.wait(timeout=15)
    finally:
        timer.cancel()

    duration_sec = round(time.monotonic() - t0, 3)
    stdout = "".join(raw_lines)
    ledger = parse_pi_json_ledger(stdout, price_sheet, model_key=model_key)
    snap = capture_workspace_snapshot(workspace, label="final")

    tot_ttft = round(sum(t["ttft_s"] for t in turns), 3)
    tot_dec = round(sum(t["decode_s"] for t in turns), 3)
    tot_tool = round(sum(te["dur_s"] for te in tool_events), 3)
    by_cat: dict[str, float] = {}
    for te in tool_events:
        c = te["category"]
        by_cat[c] = round(by_cat.get(c, 0.0) + te["dur_s"], 3)

    trace = {
        "arm": arm_name,
        "duration_sec": duration_sec,
        "breakdown_sec": {
            "llm_ttft": tot_ttft,
            "llm_decode": tot_dec,
            "llm_total": round(tot_ttft + tot_dec, 3),
            "tools_total": tot_tool,
            "tools_by_category": by_cat,
            "startup_gaps_shutdown": round(duration_sec - (tot_ttft + tot_dec + tot_tool), 3),
            "shadow_launches": shadow_launches,
            "shadow_coalesced_count": max(
                shadow_coalesce_hits_reported,
                sum(1 for te in tool_events if te.get("shadow_coalesced")),
            ),
            "async_detached_count": sum(1 for te in tool_events if te.get("status") == "backgrounded"),
        },
        "turns": turns,
        "tool_events": tool_events,
    }
    exec_res = {
        "duration_sec": duration_sec,
        "returncode": int(rc) if rc is not None else 1,
        "timed_out": timed_out,
        "stderr_tail": (stderr or "")[-800:],
        "ledger": ledger,
        "post_final_review_snapshot": snap,
    }
    return exec_res, trace


# Backward-compatible aliases
build_rust_command_and_env = build_baekji_command_and_env
run_rust_with_trace = run_baekji_with_trace
