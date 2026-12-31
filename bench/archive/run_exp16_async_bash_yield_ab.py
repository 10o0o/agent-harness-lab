#!/usr/bin/env python3
"""Exp 16: Opt-in Async Bash Yield (`PI_LEAN_ASYNC_BASH_YIELD=1`) Interleaved A/B Audit
across BOTH `GPT-6.2 medium` (`openai-codex`) AND `DeepSeek Flash high` (`opencode-go`).

Design:
  - Runs two independent provider streams in parallel (each stream is strictly `workers=1`
    interleaved AB/BA so there is ZERO intra-provider concurrency throttling):
      * Stream A (`openai-codex/gpt-6.2-sol`, `medium`, 6 runs):
          - `gh-ralph`                    (sync -> async-yield)
          - `tb-cython`                   (async-yield -> sync)
          - `better-auth-fix-api-key-run` (sync -> async-yield)
      * Stream B (`opencode-go/deepseek-v4.1-flash`, `high`, 4 runs):
          - `gh-ralph`                    (sync -> async-yield)
          - `tb-cython`                   (async-yield -> sync)
  - Shared `tb-cython` Docker image cleanup is reference-counted/locked so neither stream
    deletes an image while the other is using it, while still guaranteeing 0 GB net disk leak.
  - Collects explicit Async Yield Telemetry per trace:
      * `yield_count` (commands that crossed 12s and yielded a `session_id`)
      * `poll_count` (calls to `bash(session_id=...)`)
      * `overlap_calls` (independent tool calls executed WHILE a background job was active)
      * `tight_poll_bursts` (consecutive poll calls with zero concurrent work in between)
      * `premature_exit_active_jobs` (active yielded jobs still unfinished when agent stopped)
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace as dc_replace
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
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
from run_exp15_interleaved_latency_audit import classify_shell_command
from run_opencode_vs_pi_lean import (
    HEADLESS_PREFIX,
    build_pi_cleanroom_command_and_env,
    parse_pi_json_ledger,
)


def run_pi_with_async_telemetry(
    *,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
    provider: str,
    model_id: str,
    thinking: str,
    async_yield: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    prompt = HEADLESS_PREFIX + task.prompt
    extra_env = {"PI_LEAN_ASYNC_BASH_YIELD": "1"} if async_yield else {"PI_LEAN_ASYNC_BASH_YIELD": "0"}
    cmd, env = build_pi_cleanroom_command_and_env(
        run_root=run_root,
        trial_home=trial_home,
        workspace=workspace,
        provider=provider,
        model_id=model_id,
        thinking=thinking,
        prompt=prompt,
        vanilla=False,
        extra_env=extra_env,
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

    # Async yield telemetry counters
    active_bg_sessions: set[str] = set()
    yield_count = 0
    poll_count = 0
    kill_count = 0
    overlap_calls = 0
    tight_poll_bursts = 0
    last_call_was_poll = False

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
                        res = ev.get("result") if isinstance(ev.get("result"), dict) else {}
                        details = res.get("details") if isinstance(res.get("details"), dict) else {}
                        sid_arg = str(targs.get("session_id") or "").strip() if tname == "bash" else ""
                        action_arg = str(targs.get("action") or "wait").lower() if sid_arg else ""
                        status_det = str(details.get("status") or "")
                        sid_det = str(details.get("sessionId") or "")

                        is_poll = bool(sid_arg) and action_arg != "kill"
                        is_kill = bool(sid_arg) and action_arg == "kill"
                        if is_poll:
                            poll_count += 1
                            if last_call_was_poll:
                                tight_poll_bursts += 1
                            last_call_was_poll = True
                        elif is_kill:
                            kill_count += 1
                            last_call_was_poll = False
                        else:
                            if len(active_bg_sessions) > 0:
                                overlap_calls += 1
                            last_call_was_poll = False

                        if status_det == "running" and sid_det:
                            if sid_det not in active_bg_sessions:
                                yield_count += 1
                            active_bg_sessions.add(sid_det)
                        elif status_det == "done" and sid_det:
                            active_bg_sessions.discard(sid_det)

                        cmd_str = str(targs.get("command") or targs.get("cmd") or "") if tname == "bash" else ""
                        cat = (
                            "bash_poll" if is_poll
                            else "bash_kill" if is_kill
                            else (classify_shell_command(cmd_str) if tname == "bash" else tname)
                        )
                        tool_events.append({
                            "tool": tname,
                            "category": cat,
                            "start_s": round(st_s, 3),
                            "end_s": round(now, 3),
                            "dur_s": round(dt, 3),
                            "is_error": bool(ev.get("isError")),
                            "status": status_det or None,
                            "session_id": sid_det or sid_arg or None,
                            "exit_code": details.get("exitCode"),
                            "command": cmd_str[:400] if cmd_str else None,
                            "active_bg_after": len(active_bg_sessions),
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
    model_key = f"{provider}/{model_id}"
    ledger = parse_pi_json_ledger(stdout, price_sheet, model_key=model_key)
    snap = capture_workspace_snapshot(workspace, label="final")

    tot_ttft = round(sum(t["ttft_s"] for t in turns), 3)
    tot_dec = round(sum(t["decode_s"] for t in turns), 3)
    by_cat: dict[str, float] = {}
    for te in tool_events:
        c = te["category"]
        by_cat[c] = round(by_cat.get(c, 0.0) + te["dur_s"], 3)
    tot_tool = round(sum(te["dur_s"] for te in tool_events), 3)

    async_telemetry = {
        "async_yield_enabled": async_yield,
        "yield_count": yield_count,
        "poll_count": poll_count,
        "kill_count": kill_count,
        "overlap_calls": overlap_calls,
        "tight_poll_bursts": tight_poll_bursts,
        "premature_exit_active_jobs": len(active_bg_sessions),
    }
    trace = {
        "model_key": model_key,
        "async_yield": async_yield,
        "duration_sec": duration_sec,
        "breakdown_sec": {
            "llm_ttft": tot_ttft,
            "llm_decode": tot_dec,
            "llm_total": round(tot_ttft + tot_dec, 3),
            "tools_total": tot_tool,
            "tools_by_category": by_cat,
            "startup_gaps_shutdown": round(duration_sec - (tot_ttft + tot_dec + tot_tool), 3),
        },
        "async_telemetry": async_telemetry,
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


def write_exp16_outputs(out_dir: Path, records: list[dict[str, Any]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    records_sorted = sorted(records, key=lambda r: (r["model_group"], r["short"], r["arm"]))
    (out_dir / "results.json").write_text(json.dumps(records_sorted, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# 실험 16: 옵트인 비동기 `bash` Yield 파이프라이닝 교차 A/B (`GPT-6.2 medium` + `DeepSeek Flash high`)",
        "",
        "| 모델군 | 과제 | 비교군 | 당락 | 시간 | LLM | 도구 | 스텝 | 비용 | yield | poll | overlap | poll연타 | 미종료이탈 |",
        "| :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in records_sorted:
        lg = r["ledger"]
        tb = r.get("trace_summary") or {}
        at = r.get("async_telemetry") or {}
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        lines.append(
            f"| `{r['model_group']}` | `{r['short']}` | `{r['arm']}` | {ok} | `{r['duration_sec']:.1f}s` | "
            f"`{tb.get('llm_total', 0):.1f}s` | `{tb.get('tools_total', 0):.1f}s` | `{lg['parent_steps']}` | "
            f"`${lg['run_cost_usd']:.4f}` | `{at.get('yield_count', 0)}` | `{at.get('poll_count', 0)}` | "
            f"`{at.get('overlap_calls', 0)}` | `{at.get('tight_poll_bursts', 0)}` | `{at.get('premature_exit_active_jobs', 0)}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 16: Opt-in async bash yield interleaved A/B on GPT-6.2 + DeepSeek Flash.")
    parser.add_argument(
        "--out-dir",
        default=str(BENCH_DIR / "results/exp16-async-bash-yield-ab-20261229"),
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

    adapters_a: dict[str, Any] = {}
    gh_ad_a, gh_task = load_task(adapters_a, "git_history", "large-ralph-ignored-exclude")
    tb_ad_a, tb_task = load_task(adapters_a, "tbench", "build-cython-ext")
    ssb_ad = SeniorSweBenchAdapter()
    ba_task = {t.task_id: t for t in ssb_ad.load_tasks(preset="quick")}["better-auth-fix-api-key-run"]

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["model_group"]), str(r["short"]), str(r["arm"])) for r in records}
    write_lock = threading.Lock()
    tb_docker_lock = threading.Lock()

    # Stream A (GPT-6.2 medium, strictly workers=1 interleaved AB/BA/AB on openai-codex)
    stream_gpt62: list[tuple[str, Any, TaskInstance, list[tuple[str, bool]]]] = [
        ("gh-ralph", gh_ad_a, gh_task, [("v1.5-sync", False), ("v1.5-async-yield", True)]),
        ("tb-cython", tb_ad_a, tb_task, [("v1.5-async-yield", True), ("v1.5-sync", False)]),
        ("better-auth-fix-api-key-run", ssb_ad, ba_task, [("v1.5-sync", False), ("v1.5-async-yield", True)]),
    ]
    # Stream B (DeepSeek Flash high, strictly workers=1 interleaved AB/BA on opencode-go)
    stream_flash: list[tuple[str, Any, TaskInstance, list[tuple[str, bool]]]] = [
        ("gh-ralph", gh_ad_a, gh_task, [("v1.5-sync", False), ("v1.5-async-yield", True)]),
        ("tb-cython", tb_ad_a, tb_task, [("v1.5-async-yield", True), ("v1.5-sync", False)]),
    ]

    def run_stream(
        model_group: str,
        provider: str,
        model_id: str,
        thinking: str,
        schedule: list[tuple[str, Any, TaskInstance, list[tuple[str, bool]]]],
    ) -> None:
        for short, adapter, task, arms in schedule:
            needs_tb_lock = short == "tb-cython"
            try:
                for arm_label, async_flag in arms:
                    with write_lock:
                        if (model_group, short, arm_label) in done_keys:
                            print(f"[SKIP] {model_group} / {short} / {arm_label}", flush=True)
                            continue
                    if needs_tb_lock:
                        tb_docker_lock.acquire()
                    try:
                        root_gb, tmp_gb = check_disk_headroom(min_root_gb=25.0, min_tmp_gb=4.0)
                        print(f"[RUN] {model_group} | {short} | {arm_label} (disk: /={root_gb}GB, /tmp={tmp_gb}GB)", flush=True)
                        t0 = time.monotonic()
                        eff_task = dc_replace(task, timeout_sec=720)
                        with tempfile.TemporaryDirectory(prefix=f"exp16-{model_group[:4]}-{short[:8]}-", dir=str(work_parent)) as tmp_run:
                            run_root = Path(tmp_run)
                            trial_home = run_root / "home"
                            trial_home.mkdir(parents=True, exist_ok=True)
                            ws = adapter.prepare_workspace(task, run_root, trial_home)
                            try:
                                exec_res, trace = run_pi_with_async_telemetry(
                                    task=eff_task,
                                    run_root=run_root,
                                    trial_home=trial_home,
                                    workspace=ws,
                                    price_sheet=price_sheet,
                                    provider=provider,
                                    model_id=model_id,
                                    thinking=thinking,
                                    async_yield=async_flag,
                                )
                                verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
                            finally:
                                ws.cleanup()
                    finally:
                        if needs_tb_lock:
                            tb_docker_lock.release()

                    tag = f"{model_group}__{short}__{arm_label}"
                    (patch_dir / f"{tag}.patch").write_text(
                        exec_res["post_final_review_snapshot"].patch_diff or "",
                        encoding="utf-8",
                    )
                    (trace_dir / f"{tag}.trace.json").write_text(
                        json.dumps(trace, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    rec = {
                        "status": "done",
                        "rep": 1,
                        "model_group": model_group,
                        "short": short,
                        "task_id": task.task_id,
                        "dataset": task.dataset,
                        "arm": arm_label,
                        "async_yield": async_flag,
                        "duration_sec": exec_res["duration_sec"],
                        "wall_total_sec": round(time.monotonic() - t0, 3),
                        "returncode": exec_res["returncode"],
                        "timed_out": exec_res["timed_out"],
                        "changed_files": list(exec_res["post_final_review_snapshot"].changed_files),
                        "judge": verdict.to_dict(),
                        "ledger": exec_res["ledger"],
                        "trace_summary": trace["breakdown_sec"],
                        "async_telemetry": trace["async_telemetry"],
                    }
                    with write_lock:
                        records.append(rec)
                        done_keys.add((model_group, short, arm_label))
                        write_exp16_outputs(out_dir, records)
                    lg = rec["ledger"]
                    at = trace["async_telemetry"]
                    print(
                        f"  -> [{model_group} / {short} / {arm_label}] {'PASS' if verdict.passed else 'FAIL'} | "
                        f"dur={rec['duration_sec']:.1f}s | steps={lg['parent_steps']} | cost=${lg['run_cost_usd']:.4f} | "
                        f"yield={at['yield_count']} poll={at['poll_count']} overlap={at['overlap_calls']} "
                        f"bursts={at['tight_poll_bursts']} active_at_exit={at['premature_exit_active_jobs']}",
                        flush=True,
                    )
            finally:
                if short == "better-auth-fix-api-key-run" and hasattr(adapter, "cleanup_image"):
                    adapter.cleanup_image(task)

    t_all = time.monotonic()
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_gpt = pool.submit(run_stream, "gpt62-med", "openai-codex", "gpt-6.2-sol", "medium", stream_gpt62)
        f_fl = pool.submit(run_stream, "deepseek-flash", "opencode-go", "deepseek-v4.1-flash", "high", stream_flash)
        f_gpt.result()
        f_fl.result()

    # Clean up shared benchmark images after both streams complete
    if hasattr(tb_ad_a, "cleanup_image"):
        tb_ad_a.cleanup_image(tb_task)
    subprocess.run(["docker", "builder", "prune", "-f", "--filter", "until=1h"], capture_output=True, check=False)
    r_after, t_after = check_disk_headroom(min_root_gb=5.0, min_tmp_gb=1.0)
    print(f"[exp16] Completed {len(records)} runs in {time.monotonic() - t_all:.1f}s (disk: /={r_after}GB, /tmp={t_after}GB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
