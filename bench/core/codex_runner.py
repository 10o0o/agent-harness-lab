#!/usr/bin/env python3
"""Cleanroom `bwrap` runner, JSONL ledger parser, and overlap-aware trace breakdown for Stock `Codex CLI`."""

from __future__ import annotations

from datetime import datetime
import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path
from typing import Any

from core.baekji_runner import compute_price_usd
from core.cleanroom_net import ANTI_CHEAT_GIT_ENV, bwrap_anti_cheat_args
from core.models import TaskInstance, WorkspaceHandle
from core.overrides import BASE_PATH, HOST_CACHE, HOST_HOME, _hide_path, _write_cleanroom_shims
from core.pipeline import HEADLESS_PREFIX
from core.runtime_hygiene import classify_shell_command
from core.snapshots import capture_workspace_snapshot

CODEX_BIN = Path(shutil.which("codex") or "/usr/local/bin/codex")
CODEX_HOST_AUTH = HOST_HOME / ".codex/auth.json"
CODEX_ARM = "codex-cli-vanilla"
MODEL_ID = "gpt-6.2-sol"
MODEL_KEY = "openai-codex/gpt-6.2-sol"


def parse_codex_json_ledger(
    stdout: str,
    price_sheet: dict[str, dict[str, Any]],
    *,
    model_key: str = MODEL_KEY,
    session_dir: Path | None = None,
) -> dict[str, Any]:
    """Normalize `codex exec --json` JSONL stream (plus optional session JSONL) to `verdict.py` ledger format."""
    agg = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    tool_counts: dict[str, int] = {}
    quota_errors: list[str] = []
    thread_id = "codex-ephemeral"
    steps = 0
    first_turn_in = 0
    max_ctx = 0
    saw_turn_usage = False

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
        if etype == "thread.started" and isinstance(ev.get("thread_id"), str):
            thread_id = ev["thread_id"]
        elif etype == "error" or etype == "turn.failed":
            msg = str(ev.get("message") or (ev.get("error") or {}).get("message") or ev)
            quota_errors.append(msg[:240])
        elif etype == "item.completed":
            item = ev.get("item")
            if not isinstance(item, dict):
                continue
            itype = str(item.get("type") or "")
            if itype == "tool_call":
                tname = str(item.get("tool") or "tool")
                tool_counts[tname] = tool_counts.get(tname, 0) + 1
            elif itype == "file_change":
                tool_counts["file_change"] = tool_counts.get("file_change", 0) + 1
            elif itype == "agent_message":
                steps += 1
        elif etype == "turn.completed":
            usage = ev.get("usage")
            if isinstance(usage, dict):
                saw_turn_usage = True
                raw_in = max(0, int(usage.get("input_tokens") or 0))
                cr = max(0, int(usage.get("cached_input_tokens") or 0))
                cw = max(0, int(usage.get("cache_write_input_tokens") or 0))
                raw_out = max(0, int(usage.get("output_tokens") or 0))
                reas = max(0, int(usage.get("reasoning_output_tokens") or 0))
                uncached_in = max(0, raw_in - cr)
                non_reas_out = max(0, raw_out - reas) if raw_out >= reas else raw_out
                agg["input"] += uncached_in
                agg["cache_read"] += cr
                agg["cache_write"] += cw
                agg["output"] += non_reas_out
                agg["reasoning"] += reas

    if session_dir and session_dir.is_dir():
        last_total: dict[str, int] | None = None
        step_count_from_sess = 0
        for sf in sorted(session_dir.rglob("*.jsonl")):
            try:
                for sline in sf.read_text(encoding="utf-8", errors="replace").splitlines():
                    if '"token_count"' not in sline:
                        continue
                    sev = json.loads(sline)
                    payload = sev.get("payload") if isinstance(sev, dict) else None
                    info = payload.get("info") if isinstance(payload, dict) else None
                    if not isinstance(info, dict):
                        continue
                    last_u = info.get("last_token_usage")
                    if isinstance(last_u, dict):
                        lin = max(0, int(last_u.get("input_tokens") or 0))
                        if lin > 0:
                            step_count_from_sess += 1
                            if first_turn_in == 0:
                                first_turn_in = lin
                            max_ctx = max(max_ctx, lin)
                    tot_u = info.get("total_token_usage")
                    if isinstance(tot_u, dict):
                        last_total = tot_u
            except Exception:
                continue
        if step_count_from_sess > 0:
            steps = step_count_from_sess
        if not saw_turn_usage and last_total:
            raw_in = max(0, int(last_total.get("input_tokens") or 0))
            cr = max(0, int(last_total.get("cached_input_tokens") or 0))
            raw_out = max(0, int(last_total.get("output_tokens") or 0))
            reas = max(0, int(last_total.get("reasoning_output_tokens") or 0))
            agg["input"] = max(0, raw_in - cr)
            agg["cache_read"] = cr
            agg["output"] = max(0, raw_out - reas) if raw_out >= reas else raw_out
            agg["reasoning"] = reas

    p_entry = price_sheet.get(model_key)
    cost_usd = round(compute_price_usd(agg, p_entry), 6) if p_entry else 0.0
    total_tokens = sum(agg.values())
    total_prompt = agg["input"] + agg["cache_read"] + agg["cache_write"]
    cache_hit_pct = round((agg["cache_read"] / total_prompt * 100.0), 2) if total_prompt > 0 else 0.0

    return {
        "source": "codex_cli_json",
        "session_count": 1,
        "child_session_count": 0,
        "agent_session_counts": {"codex-vanilla": 1},
        "parent_steps": steps,
        "total_tree_steps": steps,
        "first_turn_input_tokens": first_turn_in,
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
        "root_edit_calls": tool_counts.get("apply_patch", 0) + tool_counts.get("file_change", 0),
        "verify_calls_after_last_edit": 0,
        "last_verify_exit_code": None,
        "tokens": agg,
        "total_tokens": total_tokens,
        "frontier_tokens": total_tokens,
        "flash_tokens": 0,
        "offloaded_token_share_pct": 0.0,
        "cache_hit_pct": cache_hit_pct,
        "run_cost_usd": cost_usd,
        "frontier_cost_usd": cost_usd,
        "flash_cost_usd": 0.0,
        "pre_final_review_cost_usd": cost_usd,
        "final_review_incremental_cost_usd": 0.0,
        "stage_costs_usd": {"single": cost_usd},
        "unpriced_models": [] if p_entry else [model_key],
        "quota_errors": quota_errors,
        "tool_counts": dict(sorted(tool_counts.items())),
        "sessions": [
            {
                "session_id": thread_id,
                "is_root": True,
                "agent": "codex-vanilla",
                "model": model_key,
                "tier": "frontier",
                "steps": steps,
                "max_context_tokens": max_ctx,
                "tokens": agg,
                "total_tokens": total_tokens,
                "cost_usd": cost_usd,
            }
        ],
    }


def build_codex_cleanroom_command_and_env(
    *,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    prompt: str,
    model_id: str = MODEL_ID,
    effort: str = "medium",
    resume_session_id: str | None = None,
) -> tuple[list[str], dict[str, str]]:
    codex_dir = trial_home / ".codex"
    codex_dir.mkdir(parents=True, exist_ok=True)
    for sub in (".local/share", ".local/state", ".cache", ".config"):
        (trial_home / sub).mkdir(parents=True, exist_ok=True)

    _write_cleanroom_shims(trial_home, block_web_cli=True)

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

    if CODEX_HOST_AUTH.is_file():
        mount_auth = codex_dir / "auth.json"
        mount_auth.touch()
        args += ["--bind", str(CODEX_HOST_AUTH), str(mount_auth)]

    args += bwrap_anti_cheat_args(trial_home)
    for src_p, dst_p, writable in (workspace.extra_binds or []):
        if src_p.exists():
            args += ["--bind" if writable else "--ro-bind", str(src_p), str(dst_p)]

    env = {
        "PATH": os.pathsep.join([str(trial_home / ".local/bin"), str(CODEX_BIN.parent), BASE_PATH]),
        "HOME": str(trial_home),
        "CODEX_HOME": str(codex_dir),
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

    if resume_session_id:
        codex_cmd = [
            str(CODEX_BIN),
            "exec",
            "resume",
            "--json",
            "--ignore-user-config",
            "--ignore-rules",
            "--web-search",
            "disabled",
            "--dangerously-bypass-approvals-and-sandbox",
            "--model",
            model_id,
            "--effort",
            effort,
            resume_session_id,
            prompt,
        ]
    else:
        codex_cmd = [
            str(CODEX_BIN),
            "exec",
            "--json",
            "--ignore-user-config",
            "--ignore-rules",
            "--web-search",
            "disabled",
            "--dangerously-bypass-approvals-and-sandbox",
            "-C",
            str(workspace.repo_dir),
            "--model",
            model_id,
            "--effort",
            effort,
            prompt,
        ]
    return args + codex_cmd, env


def compute_codex_overlap_aware_breakdown(
    *,
    duration_sec: float,
    startup_s: float,
    shutdown_s: float,
    tool_events: list[dict[str, Any]],
    sess_steps: list[dict[str, Any]],
    ledger: dict[str, Any],
) -> dict[str, Any]:
    """Decompose Codex CLI wall-clock runtime without subtracting background `unified_exec` PTY overlap."""
    by_cat: dict[str, float] = {}
    cnt_cat: dict[str, int] = {}
    intervals: list[tuple[float, float]] = []
    for te in tool_events:
        c = str(te.get("category") or "other_shell")
        dur_e = float(te.get("dur_s") or 0.0)
        by_cat[c] = round(by_cat.get(c, 0.0) + dur_e, 3)
        cnt_cat[c] = cnt_cat.get(c, 0) + 1
        st_e = float(te.get("start_s") or 0.0)
        en_e = float(te.get("end_s") or 0.0)
        if en_e > st_e:
            intervals.append((st_e, en_e))

    pty_raw_total = round(sum(float(te.get("dur_s") or 0.0) for te in tool_events), 3)
    intervals.sort()
    merged: list[tuple[float, float]] = []
    for st_e, en_e in intervals:
        if merged and st_e <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], en_e))
        else:
            merged.append((st_e, en_e))
    pty_union = round(sum(en_e - st_e for st_e, en_e in merged), 3)

    active_wall = max(0.0, round(duration_sec - startup_s - shutdown_s, 3))
    non_pty_wall = max(0.0, round(active_wall - pty_union, 3))
    tok = (ledger.get("tokens") or {}) if isinstance(ledger, dict) else {}
    total_outr = int(tok.get("output") or 0) + int(tok.get("reasoning") or 0)

    pure_dt = 0.0
    pure_tok = 0
    pure_steps = 0
    overlapped_steps = 0
    if sess_steps:
        try:
            t0_iso = datetime.fromisoformat(str(sess_steps[0]["timestamp"]).replace("Z", "+00:00")).timestamp()
            t_last_iso = datetime.fromisoformat(str(sess_steps[-1]["timestamp"]).replace("Z", "+00:00")).timestamp()
            offset = (duration_sec - shutdown_s) - (t_last_iso - t0_iso)
            prev = startup_s
            for s in sess_steps:
                ts = (
                    datetime.fromisoformat(str(s["timestamp"]).replace("Z", "+00:00")).timestamp() - t0_iso
                ) + offset
                dt = max(0.0, ts - prev)
                outr = int(s.get("output") or 0)
                ov = any(not (en_e <= prev + 0.05 or st_e >= ts - 0.05) for st_e, en_e in merged)
                if ov:
                    overlapped_steps += 1
                elif dt > 0.05:
                    pure_dt += dt
                    pure_tok += outr
                    pure_steps += 1
                prev = ts
        except (KeyError, ValueError, TypeError):
            pure_dt = 0.0
            pure_tok = 0

    if overlapped_steps == 0 or pure_dt <= 0.0 or pure_tok <= 0:
        llm_est = non_pty_wall
        fg_wait = round(max(0.0, active_wall - llm_est), 3)
        bg_overlap = round(max(0.0, pty_union - fg_wait), 3)
        pure_tps = round((total_outr / llm_est), 2) if llm_est > 0 else 0.0
    else:
        pure_tps_raw = pure_tok / pure_dt
        est_from_tps = total_outr / pure_tps_raw if pure_tps_raw > 0 else non_pty_wall
        llm_est = round(min(active_wall, max(non_pty_wall, est_from_tps)), 3)
        fg_wait = round(max(0.0, active_wall - llm_est), 3)
        bg_overlap = round(max(0.0, pty_union - fg_wait), 3)
        pure_tps = round(pure_tps_raw, 2)

    return {
        "startup": startup_s,
        "shutdown": shutdown_s,
        "llm_est_total": llm_est,
        "tools_total": fg_wait,
        "tools_pty_raw_total": pty_raw_total,
        "tools_pty_union": pty_union,
        "tools_bg_overlap_est": bg_overlap,
        "pure_non_overlap_tps": pure_tps,
        "pure_non_overlap_steps": pure_steps,
        "overlapped_steps": overlapped_steps,
        "tools_by_category": by_cat,
        "tool_counts_by_category": cnt_cat,
    }


def run_codex_with_trace(
    *,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
    model_id: str = MODEL_ID,
    model_key: str = MODEL_KEY,
    effort: str = "medium",
    resume_session_id: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    prompt = HEADLESS_PREFIX + task.prompt
    cmd, env = build_codex_cleanroom_command_and_env(
        run_root=run_root,
        trial_home=trial_home,
        workspace=workspace,
        prompt=prompt,
        model_id=model_id,
        effort=effort,
        resume_session_id=resume_session_id,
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

    raw_lines: list[str] = []
    tool_events: list[dict[str, Any]] = []
    timeline: list[dict[str, Any]] = []
    started_items: dict[str, tuple[float, dict[str, Any]]] = {}
    turn_started_s: float | None = None
    last_event_s: float = 0.0

    assert proc.stdout is not None
    deadline = t0 + task.timeout_sec
    try:
        for ln in proc.stdout:
            now = time.monotonic() - t0
            raw_lines.append(ln)
            s = ln.strip()
            if s.startswith("{"):
                try:
                    ev = json.loads(s)
                except ValueError:
                    ev = None
                if isinstance(ev, dict):
                    et = ev.get("type")
                    if et == "turn.started":
                        turn_started_s = now
                        timeline.append({"ts": round(now, 3), "type": "turn.started"})
                    elif et == "item.started":
                        it = ev.get("item") if isinstance(ev.get("item"), dict) else {}
                        iid = str(it.get("id") or f"anon-{len(started_items)}")
                        started_items[iid] = (now, it)
                    elif et == "item.completed":
                        it = ev.get("item") if isinstance(ev.get("item"), dict) else {}
                        itype = str(it.get("type") or "")
                        iid = str(it.get("id") or "")
                        st_s, _ = started_items.pop(iid, (last_event_s, it))
                        dt = max(0.0, now - st_s)
                        if itype == "command_execution":
                            cmd_str = str(it.get("command") or "")
                            tool_events.append(
                                {
                                    "tool": "command_execution",
                                    "category": classify_shell_command(cmd_str),
                                    "start_s": round(st_s, 3),
                                    "end_s": round(now, 3),
                                    "dur_s": round(dt, 3),
                                    "exit_code": it.get("exit_code"),
                                    "command": cmd_str[:500],
                                }
                            )
                        elif itype == "file_change":
                            changes = it.get("changes") or []
                            paths = [c.get("path") for c in changes if isinstance(c, dict) and c.get("path")]
                            tool_events.append(
                                {
                                    "tool": "file_change",
                                    "category": "apply_patch",
                                    "start_s": round(st_s, 3),
                                    "end_s": round(now, 3),
                                    "dur_s": round(dt, 3),
                                    "paths": paths,
                                }
                            )
                        elif itype == "agent_message":
                            timeline.append(
                                {
                                    "ts": round(now, 3),
                                    "type": "agent_message",
                                    "dt_from_prev": round(now - last_event_s, 3),
                                    "text_head": str(it.get("text") or "")[:120],
                                }
                            )
                    elif et == "turn.completed":
                        timeline.append({"ts": round(now, 3), "type": "turn.completed", "usage": ev.get("usage")})
                    last_event_s = now
            if time.monotonic() > deadline:
                timed_out = True
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    proc.kill()
                break
        stderr = proc.stderr.read() if proc.stderr else ""
        rc = proc.wait(timeout=15)
    except Exception:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
        stderr = proc.stderr.read() if proc.stderr else ""
        rc = proc.wait()

    duration_sec = round(time.monotonic() - t0, 3)
    stdout = "".join(raw_lines)
    session_dir = trial_home / ".codex/sessions"
    ledger = parse_codex_json_ledger(stdout, price_sheet, model_key=model_key, session_dir=session_dir)
    snap = capture_workspace_snapshot(workspace, label="final")

    sess_steps: list[dict[str, Any]] = []
    if session_dir.is_dir():
        for sf in sorted(session_dir.rglob("*.jsonl")):
            for sline in sf.read_text(encoding="utf-8", errors="replace").splitlines():
                if '"token_count"' not in sline:
                    continue
                try:
                    sev = json.loads(sline)
                except ValueError:
                    continue
                info = ((sev.get("payload") or {}).get("info") or {}) if isinstance(sev, dict) else {}
                lu = info.get("last_token_usage")
                if isinstance(lu, dict) and (lu.get("input_tokens") or 0) > 0:
                    sess_steps.append(
                        {
                            "timestamp": sev.get("timestamp"),
                            "input": int(lu.get("input_tokens") or 0),
                            "cache_read": int(lu.get("cached_input_tokens") or 0),
                            "output": int(lu.get("output_tokens") or 0),
                            "reasoning": int(lu.get("reasoning_output_tokens") or 0),
                        }
                    )

    startup_s = round(turn_started_s or 0.0, 3)
    shutdown_s = round(max(0.0, duration_sec - last_event_s), 3)
    breakdown = compute_codex_overlap_aware_breakdown(
        duration_sec=duration_sec,
        startup_s=startup_s,
        shutdown_s=shutdown_s,
        tool_events=tool_events,
        sess_steps=sess_steps,
        ledger=ledger,
    )

    trace = {
        "arm": CODEX_ARM,
        "duration_sec": duration_sec,
        "breakdown_sec": breakdown,
        "session_steps": sess_steps,
        "timeline": timeline,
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
