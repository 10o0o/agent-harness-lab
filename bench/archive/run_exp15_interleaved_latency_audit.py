#!/usr/bin/env python3
"""Exp 15: Interleaved (`workers=1`, AB/BA/AB) Latency & Raw Command Audit
between frozen `pi-lean v1.5` (`5b084b8`) and Stock `Codex CLI Vanilla (0.180.0)` on `GPT-6.2 medium`.

Eliminates time-of-day and concurrency confounders across the 3 common PASS tasks:
  1. `gh-ralph`                    (AB: pi-lean v1.5 -> codex-cli-vanilla)
  2. `tb-cython`                   (BA: codex-cli-vanilla -> pi-lean v1.5)
  3. `better-auth-fix-api-key-run` (AB: pi-lean v1.5 -> codex-cli-vanilla)

Captures line-by-line monotonic timestamps for every LLM turn and every executed shell/tool
command into `traces/<short>__<arm>.trace.json` so total runtime is decomposed cleanly into:
  - LLM time (TTFT + decode)
  - Tool time (test/verify shell commands vs non-test shell vs file/patch tools)
  - Startup / inter-turn / shutdown overhead

Zero edits to `prototypes/pi-lean/` (`v1.5` stays strictly frozen). Strict disk-safety checks and
immediate per-task Docker image cleanup (only benchmark images, never host containers).
"""

from __future__ import annotations

import argparse
from dataclasses import replace as dc_replace
from datetime import datetime
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ARCHIVE_DIR = Path(__file__).resolve().parent
BENCH_DIR = ARCHIVE_DIR.parent
for _p in (str(ARCHIVE_DIR), str(BENCH_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from adapters.base import BENCH_CACHE_ROOT
from adapters.senior_swebench import SeniorSweBenchAdapter
from core.ledger import load_price_sheet
from core.models import TaskInstance, WorkspaceHandle
from core.snapshots import capture_workspace_snapshot
from core.verdict import render_suite_report, summarize_results
from run_exp7_frontier_pi_lean import load_task
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp13_codex_vanilla_vs_pi_lean import (
    MODEL_ID,
    MODEL_KEY,
    build_codex_cleanroom_command_and_env,
    parse_codex_json_ledger,
)
from run_opencode_vs_pi_lean import (
    HEADLESS_PREFIX,
    build_pi_cleanroom_command_and_env,
    parse_pi_json_ledger,
)

PROVIDER = "openai-codex"
PI_ARM = "pi-lean-v1.5-gpt62"
CODEX_ARM = "codex-cli-vanilla"

TEST_CMD_RE = re.compile(
    r"\b(?:pytest|py\.test|unittest|vitest|jest|pnpm\s+test|npm\s+test|yarn\s+test|bun\s+test|go\s+test|cargo\s+test)\b",
    re.I,
)
BUILD_CMD_RE = re.compile(
    r"\b(?:cython|setup\.py|pip\s+install|uv\s+(?:pip|sync|run)|python3?\s+setup\.py|gcc|clang|make\b|pnpm\s+(?:build|typecheck)|tsc\b)\b",
    re.I,
)


def classify_shell_command(cmd: str) -> str:
    if TEST_CMD_RE.search(cmd or ""):
        return "test_shell"
    if BUILD_CMD_RE.search(cmd or ""):
        return "build_shell"
    return "other_shell"


def run_pi_with_trace(
    *,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    prompt = HEADLESS_PREFIX + task.prompt
    cmd, env = build_pi_cleanroom_command_and_env(
        run_root=run_root,
        trial_home=trial_home,
        workspace=workspace,
        provider=PROVIDER,
        model_id=MODEL_ID,
        thinking="medium",
        prompt=prompt,
        vanilla=False,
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
    turns: list[dict[str, Any]] = []
    tool_events: list[dict[str, Any]] = []
    step = 0
    llm_t0: float | None = None
    first_delta_t: float | None = None
    tool_start_by_id: dict[str, tuple[float, str, dict[str, Any]]] = {}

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
                    if et == "message_start" and (ev.get("message") or {}).get("role") == "assistant":
                        step += 1
                        llm_t0 = now
                        first_delta_t = None
                    elif et == "message_update" and llm_t0 is not None and first_delta_t is None:
                        first_delta_t = now
                    elif et == "message_end" and (ev.get("message") or {}).get("role") == "assistant":
                        m = ev["message"]
                        u = m.get("usage") or {}
                        out_tok = int(u.get("output") or 0)
                        reas_tok = int(u.get("reasoning") or 0)
                        ttft = (first_delta_t - llm_t0) if (first_delta_t is not None and llm_t0 is not None) else 0.0
                        dec = (
                            (now - first_delta_t)
                            if first_delta_t is not None
                            else ((now - llm_t0) if llm_t0 is not None else 0.0)
                        )
                        tcs = [c.get("name") for c in (m.get("content") or []) if isinstance(c, dict) and c.get("type") == "toolCall"]
                        turns.append({
                            "step": step,
                            "start_s": round(llm_t0 or now, 3),
                            "end_s": round(now, 3),
                            "ttft_s": round(ttft, 3),
                            "decode_s": round(dec, 3),
                            "input": int(u.get("input") or 0),
                            "cache_read": int(u.get("cacheRead") or 0),
                            "output": out_tok,
                            "reasoning": reas_tok,
                            "tools": tcs,
                        })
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
                        cmd_str = str(targs.get("command") or targs.get("cmd") or "") if tname == "bash" else ""
                        path_str = str(targs.get("path") or targs.get("file_path") or "") if tname in ("read", "grep", "edit", "write") else ""
                        patch_len = len(str(targs.get("patch") or "")) if tname == "apply_patch" else 0
                        cat = classify_shell_command(cmd_str) if tname == "bash" else tname
                        res = ev.get("result") if isinstance(ev.get("result"), dict) else {}
                        details = res.get("details") if isinstance(res.get("details"), dict) else {}
                        tool_events.append({
                            "tool": tname,
                            "category": cat,
                            "start_s": round(st_s, 3),
                            "end_s": round(now, 3),
                            "dur_s": round(dt, 3),
                            "is_error": bool(ev.get("isError")),
                            "exit_code": details.get("exitCode"),
                            "command": cmd_str[:500] if cmd_str else None,
                            "path": path_str or None,
                            "offset": targs.get("offset"),
                            "limit": targs.get("limit"),
                            "patch_chars": patch_len or None,
                        })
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
    ledger = parse_pi_json_ledger(stdout, price_sheet, model_key=MODEL_KEY)
    snap = capture_workspace_snapshot(workspace, label="final")

    tot_ttft = round(sum(t["ttft_s"] for t in turns), 3)
    tot_dec = round(sum(t["decode_s"] for t in turns), 3)
    by_cat: dict[str, float] = {}
    cnt_cat: dict[str, int] = {}
    for te in tool_events:
        c = te["category"]
        by_cat[c] = round(by_cat.get(c, 0.0) + te["dur_s"], 3)
        cnt_cat[c] = cnt_cat.get(c, 0) + 1
    tot_tool = round(sum(te["dur_s"] for te in tool_events), 3)
    trace = {
        "arm": PI_ARM,
        "duration_sec": duration_sec,
        "breakdown_sec": {
            "llm_ttft": tot_ttft,
            "llm_decode": tot_dec,
            "llm_total": round(tot_ttft + tot_dec, 3),
            "tools_total": tot_tool,
            "tools_by_category": by_cat,
            "tool_counts_by_category": cnt_cat,
            "startup_gaps_shutdown": round(duration_sec - (tot_ttft + tot_dec + tot_tool), 3),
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
                            tool_events.append({
                                "tool": "command_execution",
                                "category": classify_shell_command(cmd_str),
                                "start_s": round(st_s, 3),
                                "end_s": round(now, 3),
                                "dur_s": round(dt, 3),
                                "exit_code": it.get("exit_code"),
                                "command": cmd_str[:500],
                            })
                        elif itype == "file_change":
                            changes = it.get("changes") or []
                            paths = [c.get("path") for c in changes if isinstance(c, dict) and c.get("path")]
                            tool_events.append({
                                "tool": "file_change",
                                "category": "apply_patch",
                                "start_s": round(st_s, 3),
                                "end_s": round(now, 3),
                                "dur_s": round(dt, 3),
                                "paths": paths,
                            })
                        elif itype == "agent_message":
                            timeline.append({
                                "ts": round(now, 3),
                                "type": "agent_message",
                                "dt_from_prev": round(now - last_event_s, 3),
                                "text_head": str(it.get("text") or "")[:120],
                            })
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

    # Also parse per-step token_count entries from persisted Codex session JSONL if present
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
                    sess_steps.append({
                        "timestamp": sev.get("timestamp"),
                        "input": int(lu.get("input_tokens") or 0),
                        "cache_read": int(lu.get("cached_input_tokens") or 0),
                        "output": int(lu.get("output_tokens") or 0),
                        "reasoning": int(lu.get("reasoning_output_tokens") or 0),
                    })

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


def compute_codex_overlap_aware_breakdown(
    *,
    duration_sec: float,
    startup_s: float,
    shutdown_s: float,
    tool_events: list[dict[str, Any]],
    sess_steps: list[dict[str, Any]],
    ledger: dict[str, Any],
) -> dict[str, Any]:
    """Decompose Codex CLI wall-clock runtime without subtracting background `unified_exec` PTY overlap.

    `codex exec --json` emits `item.started` when a `unified_exec` PTY spawns and `item.completed`
    only when the background process finally exits, even when multiple LLM turns ran concurrently
    inside that window. Subtracting raw PTY lifetimes from `duration_sec` under-counts LLM time and
    inflates `tok/s`. We measure pure non-overlapped step `tok/s` directly from `sess_steps` ISO
    timestamps and separate foreground tool wait (`tools_total`) from background PTY overlap.
    """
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
                # `s["output"]` comes from Responses API `output_tokens`, which already includes reasoning tokens.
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


def write_exp15_outputs(out_dir: Path, records: list[dict[str, Any]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = summarize_results(records, arm_order=[CODEX_ARM, PI_ARM], baseline_arm=CODEX_ARM)
    md = render_suite_report(
        summary,
        records,
        title="실험 15: `workers=1` 교차(AB/BA/AB) PASS 3과제 원시 명령·시간 분해 감사 (`pi-lean v1.5` vs 순정 `Codex CLI`)",
    )
    lines = [
        "",
        "## 교차 실행 시간 분해 원장 (`workers=1`, 동일 시간대 페어링)",
        "",
        "| 순서 | 과제 | 비교군 | 당락 | 총 시간 | LLM 시간 | 테스트 셸 | 빌드 셸 | 기타 도구 | 시작/종료·갭 | 스텝 | 출력+추론 tok | 비용 |",
        "| :---: | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in records:
        lg = r["ledger"]
        tb = (r.get("trace_summary") or {})
        by_cat = tb.get("tools_by_category") or {}
        llm_s = tb.get("llm_total", tb.get("llm_est_total", 0.0))
        test_s = by_cat.get("test_shell", 0.0)
        build_s = by_cat.get("build_shell", 0.0)
        other_s = round(tb.get("tools_total", 0.0) - test_s - build_s, 1)
        gap_s = tb.get("startup_gaps_shutdown", round((tb.get("startup", 0.0) + tb.get("shutdown", 0.0)), 1))
        T = lg["tokens"]
        tot_gen = T["output"] + T["reasoning"]
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        lines.append(
            f"| {r['run_order']} | `{r['short']}` | `{r['arm']}` | {ok} | `{r['duration_sec']:.1f}s` | "
            f"`{llm_s:.1f}s` | `{test_s:.1f}s` | `{build_s:.1f}s` | `{other_s:.1f}s` | `{gap_s:.1f}s` | "
            f"`{lg['parent_steps']}` | `{tot_gen:,}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(md + "\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 15: workers=1 interleaved latency & raw command audit.")
    parser.add_argument(
        "--out-dir",
        default=str(BENCH_DIR / "results/exp15-interleaved-latency-audit-20261229"),
    )
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir).resolve()
    trace_dir = out_dir / "traces"
    patch_dir = out_dir / "patches"
    trace_dir.mkdir(parents=True, exist_ok=True)
    patch_dir.mkdir(parents=True, exist_ok=True)

    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    adapters_cache: dict[str, Any] = {}

    gh_ad, gh_task = load_task(adapters_cache, "git_history", "large-ralph-ignored-exclude")
    tb_ad, tb_task = load_task(adapters_cache, "tbench", "build-cython-ext")
    ssb_ad = SeniorSweBenchAdapter()
    ba_task = {t.task_id: t for t in ssb_ad.load_tasks(preset="quick")}["better-auth-fix-api-key-run"]

    # Strictly interleaved AB / BA / AB schedule at workers=1
    schedule: list[tuple[str, Any, TaskInstance, tuple[str, str]]] = [
        ("gh-ralph", gh_ad, gh_task, (PI_ARM, CODEX_ARM)),
        ("tb-cython", tb_ad, tb_task, (CODEX_ARM, PI_ARM)),
        ("better-auth-fix-api-key-run", ssb_ad, ba_task, (PI_ARM, CODEX_ARM)),
    ]

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["short"]), str(r["arm"])) for r in records}

    run_order = len(records)
    t_all = time.monotonic()
    for short, adapter, task, arm_pair in schedule:
        try:
            for arm in arm_pair:
                if (short, arm) in done_keys:
                    print(f"[SKIP] {short} / {arm} already recorded", flush=True)
                    continue
                run_order += 1
                root_gb, tmp_gb = check_disk_headroom(min_root_gb=25.0, min_tmp_gb=4.0)
                print(f"[RUN #{run_order}] task={short} arm={arm} (workers=1, disk: /={root_gb}GB, /tmp={tmp_gb}GB)", flush=True)
                t0 = time.monotonic()
                eff_task = dc_replace(task, timeout_sec=720)
                with tempfile.TemporaryDirectory(prefix=f"exp15-{short[:10]}-", dir=str(work_parent)) as tmp_run:
                    run_root = Path(tmp_run)
                    trial_home = run_root / "home"
                    trial_home.mkdir(parents=True, exist_ok=True)
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                    try:
                        if arm == PI_ARM:
                            exec_res, trace = run_pi_with_trace(
                                task=eff_task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                            )
                        else:
                            exec_res, trace = run_codex_with_trace(
                                task=eff_task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                            )
                        verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
                    finally:
                        ws.cleanup()

                (patch_dir / f"{short}__{arm}.patch").write_text(
                    exec_res["post_final_review_snapshot"].patch_diff or "",
                    encoding="utf-8",
                )
                (trace_dir / f"{short}__{arm}.trace.json").write_text(
                    json.dumps(trace, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                rec = {
                    "run_order": run_order,
                    "status": "done",
                    "rep": 1,
                    "short": short,
                    "task_id": task.task_id,
                    "dataset": task.dataset,
                    "arm": arm,
                    "duration_sec": exec_res["duration_sec"],
                    "wall_total_sec": round(time.monotonic() - t0, 3),
                    "returncode": exec_res["returncode"],
                    "timed_out": exec_res["timed_out"],
                    "changed_files": list(exec_res["post_final_review_snapshot"].changed_files),
                    "judge": verdict.to_dict(),
                    "ledger": exec_res["ledger"],
                    "trace_summary": trace["breakdown_sec"],
                }
                records.append(rec)
                done_keys.add((short, arm))
                write_exp15_outputs(out_dir, records)
                lg = rec["ledger"]
                tb = trace["breakdown_sec"]
                print(
                    f"  -> [#{run_order} {short} / {arm}] {'PASS' if verdict.passed else 'FAIL'} | "
                    f"dur={rec['duration_sec']:.1f}s | llm={tb.get('llm_total', tb.get('llm_est_total', 0)):.1f}s | "
                    f"tools={tb.get('tools_total', 0):.1f}s ({tb.get('tools_by_category')}) | "
                    f"steps={lg['parent_steps']} | cost=${lg['run_cost_usd']:.4f}",
                    flush=True,
                )
        finally:
            if hasattr(adapter, "cleanup_image"):
                adapter.cleanup_image(task)
            r_after, t_after = check_disk_headroom(min_root_gb=5.0, min_tmp_gb=1.0)
            print(f"[CLEAN] pair {short} done (disk: /={r_after}GB, /tmp={t_after}GB)", flush=True)

    subprocess.run(["docker", "builder", "prune", "-f", "--filter", "until=1h"], capture_output=True, check=False)
    print(f"[exp15] Completed {len(records)} interleaved runs in {time.monotonic() - t_all:.1f}s -> {out_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
