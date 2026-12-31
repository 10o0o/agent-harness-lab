#!/usr/bin/env python3
"""Exp 17b (OFAT Stage 2): Zero-Poll Event-Driven Push Async `bash` (`PI_LEAN_PUSH_ASYNC_BASH=1`)
Interleaved A/B (`workers=1`, AB/BA/AB) against Stage 1 winner base (`pi-lean v1.5`, `transport: "auto"`).

Design invariants tested:
  1. No `yield_ms` / `session_id` / `poll` in tool schema; harness enforces 15,000ms foreground floor.
  2. Commands crossing 15s auto-detach (`bg-N`) and push completion output via `pi.sendMessage(..., { deliverAs: "steer" })`.
  3. Single blocking join gate `bash({ wait_all: true })` + `agent_end` guard prevent headless premature exit,
     and `verifyState.unverifiedEdits` never resets until actual `exit=0` completion matching current `editSeq`.

Primary Gate (`GPT-6.2 medium`, `workers=1` interleaved AB/BA/AB):
  1. `gh-ralph`                    (AB: v1.5-sync -> v1.5-push-async)
  2. `tb-cython`                   (BA: v1.5-push-async -> v1.5-sync)
  3. `better-auth-fix-api-key-run` (AB: v1.5-sync -> v1.5-push-async)

Optional secondary non-inferiority gate (`--deepseek-only`, run ONLY if GPT-6.2 wins meaningfully on
both wall-clock time and cost): `opencode-go/deepseek-v4.1-flash` (`high`, `gh-ralph` + `tb-cython`).
"""

from __future__ import annotations

import argparse
from dataclasses import replace as dc_replace
import json
import os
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
from run_exp7_frontier_pi_lean import load_task
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp15_interleaved_latency_audit import classify_shell_command
from run_opencode_vs_pi_lean import (
    HEADLESS_PREFIX,
    build_pi_cleanroom_command_and_env,
    parse_pi_json_ledger,
)


def run_pi_push_async_trial(
    *,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
    provider: str,
    model_id: str,
    thinking: str,
    push_async: bool,
    transport: str = "auto",
) -> tuple[dict[str, Any], dict[str, Any]]:
    prompt = HEADLESS_PREFIX + task.prompt
    extra_env = {"PI_LEAN_PUSH_ASYNC_BASH": "1"} if push_async else {"PI_LEAN_PUSH_ASYNC_BASH": "0"}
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

    raw_lines: list[str] = []
    turns: list[dict[str, Any]] = []
    tool_events: list[dict[str, Any]] = []
    push_events: list[dict[str, Any]] = []
    step = 0
    llm_t0: float | None = None
    first_delta_t: float | None = None
    tool_start_by_id: dict[str, tuple[float, str, dict[str, Any]]] = {}

    active_bg_ids: set[int] = set()
    detach_count = 0
    auto_push_count = 0
    agent_end_guard_count = 0
    wait_all_count = 0
    overlap_calls = 0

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
                    msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
                    if et == "message_start" and msg.get("role") == "custom" and msg.get("customType") == "pi-lean-bg-bash":
                        det = msg.get("details") if isinstance(msg.get("details"), dict) else {}
                        src = str(det.get("source") or "auto_push")
                        if src == "agent_end_guard":
                            agent_end_guard_count += 1
                            for bid in det.get("joinedBgIds") or []:
                                active_bg_ids.discard(int(bid))
                        else:
                            auto_push_count += 1
                            if det.get("bgId") is not None:
                                active_bg_ids.discard(int(det["bgId"]))
                        push_events.append({
                            "ts": round(now, 3),
                            "source": src,
                            "bg_id": det.get("bgId"),
                            "joined_bg_ids": det.get("joinedBgIds"),
                            "exit_code": det.get("exitCode"),
                            "elapsed_sec": det.get("elapsedSec"),
                        })
                    elif et == "message_start" and msg.get("role") == "assistant":
                        step += 1
                        llm_t0 = now
                        first_delta_t = None
                    elif et == "message_update" and llm_t0 is not None and first_delta_t is None:
                        first_delta_t = now
                    elif et == "message_end" and msg.get("role") == "assistant":
                        u = msg.get("usage") or {}
                        out_tok = int(u.get("output") or 0)
                        reas_tok = int(u.get("reasoning") or 0)
                        ttft = (first_delta_t - llm_t0) if (first_delta_t is not None and llm_t0 is not None) else 0.0
                        dec = (
                            (now - first_delta_t)
                            if first_delta_t is not None
                            else ((now - llm_t0) if llm_t0 is not None else 0.0)
                        )
                        tcs = [c.get("name") for c in (msg.get("content") or []) if isinstance(c, dict) and c.get("type") == "toolCall"]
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
                        status_det = str(details.get("status") or "")
                        is_wait_all = tname == "bash" and (targs.get("wait_all") is True or status_det == "joined")

                        if is_wait_all:
                            wait_all_count += 1
                            for bid in details.get("joinedBgIds") or []:
                                active_bg_ids.discard(int(bid))
                        else:
                            if len(active_bg_ids) > 0:
                                overlap_calls += 1

                        if status_det == "backgrounded" and details.get("bgId") is not None:
                            detach_count += 1
                            active_bg_ids.add(int(details["bgId"]))

                        cmd_str = str(targs.get("command") or targs.get("cmd") or "") if tname == "bash" else ""
                        cat = "bash_wait_all" if is_wait_all else (classify_shell_command(cmd_str) if tname == "bash" else tname)
                        tool_events.append({
                            "tool": tname,
                            "category": cat,
                            "start_s": round(st_s, 3),
                            "end_s": round(now, 3),
                            "dur_s": round(dt, 3),
                            "is_error": bool(ev.get("isError")),
                            "status": status_det or None,
                            "bg_id": details.get("bgId"),
                            "exit_code": details.get("exitCode"),
                            "command": cmd_str[:400] if cmd_str else None,
                            "active_bg_after": len(active_bg_ids),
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

    push_telemetry = {
        "push_async_enabled": push_async,
        "detach_count": detach_count,
        "auto_push_count": auto_push_count,
        "agent_end_guard_count": agent_end_guard_count,
        "wait_all_count": wait_all_count,
        "overlap_calls": overlap_calls,
        "premature_exit_active_jobs": len(active_bg_ids),
    }
    trace = {
        "model_key": model_key,
        "transport": transport,
        "push_async": push_async,
        "duration_sec": duration_sec,
        "breakdown_sec": {
            "llm_ttft": tot_ttft,
            "llm_decode": tot_dec,
            "llm_total": round(tot_ttft + tot_dec, 3),
            "tools_total": tot_tool,
            "tools_by_category": by_cat,
            "startup_gaps_shutdown": round(duration_sec - (tot_ttft + tot_dec + tot_tool), 3),
        },
        "push_telemetry": push_telemetry,
        "push_events": push_events,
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


def write_outputs(out_dir: Path, records: list[dict[str, Any]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    records_sorted = sorted(records, key=lambda r: (r["model_group"], r["short"], r["arm"]))
    (out_dir / "results.json").write_text(json.dumps(records_sorted, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# 실험 17b (OFAT 2단계): 무폴링 Event-Driven Push 비동기 `bash` 교차 A/B (`transport: \"auto\"` 베이스)",
        "",
        "| 모델군 | 과제 | 비교군 | 당락 | 시간 | LLM | 도구 | 스텝 | 비용 | detach(>15s) | auto_push | wait_all | end_guard | overlap | 미종료이탈 |",
        "| :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in records_sorted:
        lg = r["ledger"]
        tb = r["trace_summary"]
        pt = r["push_telemetry"]
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        lines.append(
            f"| `{r['model_group']}` | `{r['short']}` | `{r['arm']}` | {ok} | `{r['duration_sec']:.1f}s` | "
            f"`{tb['llm_total']:.1f}s` | `{tb['tools_total']:.1f}s` | `{lg['parent_steps']}` | "
            f"`${lg['run_cost_usd']:.4f}` | `{pt['detach_count']}` | `{pt['auto_push_count']}` | "
            f"`{pt['wait_all_count']}` | `{pt['agent_end_guard_count']}` | `{pt['overlap_calls']}` | `{pt['premature_exit_active_jobs']}` |"
        )

    for mg in sorted({r["model_group"] for r in records_sorted}):
        for arm in ("v1.5-sync", "v1.5-push-async"):
            sub = [r for r in records_sorted if r["model_group"] == mg and r["arm"] == arm]
            if sub:
                tot_t = sum(r["duration_sec"] for r in sub)
                tot_llm = sum(r["trace_summary"]["llm_total"] for r in sub)
                tot_tool = sum(r["trace_summary"]["tools_total"] for r in sub)
                tot_steps = sum(r["ledger"]["parent_steps"] for r in sub)
                tot_cost = sum(r["ledger"]["run_cost_usd"] for r in sub)
                tot_det = sum(r["push_telemetry"]["detach_count"] for r in sub)
                tot_push = sum(r["push_telemetry"]["auto_push_count"] for r in sub)
                tot_wait = sum(r["push_telemetry"]["wait_all_count"] for r in sub)
                tot_guard = sum(r["push_telemetry"]["agent_end_guard_count"] for r in sub)
                tot_ov = sum(r["push_telemetry"]["overlap_calls"] for r in sub)
                tot_prem = sum(r["push_telemetry"]["premature_exit_active_jobs"] for r in sub)
                passed = sum(1 for r in sub if r["judge"]["passed"])
                lines.append(
                    f"| **`{mg}` 합계** | **({len(sub)}건)** | **`{arm}`** | **{passed}/{len(sub)}** | **`{tot_t:.1f}s`** | "
                    f"`{tot_llm:.1f}s` | `{tot_tool:.1f}s` | **`{tot_steps}`** | **`${tot_cost:.4f}`** | "
                    f"`{tot_det}` | `{tot_push}` | `{tot_wait}` | `{tot_guard}` | `{tot_ov}` | `{tot_prem}` |"
                )

    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 17b (OFAT Stage 2): Event-driven push async bash interleaved A/B.")
    parser.add_argument(
        "--out-dir",
        default=str(BENCH_DIR / "results/exp17b-push-async-bash-ab-20261229"),
    )
    parser.add_argument("--transport", default="auto", choices=["auto", "sse"])
    parser.add_argument(
        "--deepseek-only",
        action="store_true",
        help="Run secondary DeepSeek Flash non-inferiority gate (only after GPT-6.2 wins).",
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

    adapters: dict[str, Any] = {}
    gh_ad, gh_task = load_task(adapters, "git_history", "large-ralph-ignored-exclude")
    tb_ad, tb_task = load_task(adapters, "tbench", "build-cython-ext")
    ssb_ad = SeniorSweBenchAdapter()
    ba_task = {t.task_id: t for t in ssb_ad.load_tasks(preset="quick")}["better-auth-fix-api-key-run"]

    if args.deepseek_only:
        model_group = "deepseek-flash"
        provider = "opencode-go"
        model_id = "deepseek-v4.1-flash"
        thinking = "high"
        schedule: list[tuple[str, Any, TaskInstance, list[tuple[str, bool]]]] = [
            ("gh-ralph", gh_ad, gh_task, [("v1.5-sync", False), ("v1.5-push-async", True)]),
            ("tb-cython", tb_ad, tb_task, [("v1.5-push-async", True), ("v1.5-sync", False)]),
        ]
    else:
        model_group = "gpt62-med"
        provider = "openai-codex"
        model_id = "gpt-6.2-sol"
        thinking = "medium"
        schedule = [
            ("gh-ralph", gh_ad, gh_task, [("v1.5-sync", False), ("v1.5-push-async", True)]),
            ("tb-cython", tb_ad, tb_task, [("v1.5-push-async", True), ("v1.5-sync", False)]),
            ("better-auth-fix-api-key-run", ssb_ad, ba_task, [("v1.5-sync", False), ("v1.5-push-async", True)]),
        ]

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["model_group"]), str(r["short"]), str(r["arm"])) for r in records}

    t_all = time.monotonic()
    for short, adapter, task, arms in schedule:
        try:
            for arm_label, push_flag in arms:
                if (model_group, short, arm_label) in done_keys:
                    print(f"[SKIP] {model_group} / {short} / {arm_label}", flush=True)
                    continue
                root_gb, tmp_gb = check_disk_headroom(min_root_gb=25.0, min_tmp_gb=4.0)
                print(f"[RUN] {model_group} | {short} | {arm_label} (disk: /={root_gb}GB, /tmp={tmp_gb}GB)", flush=True)
                t0 = time.monotonic()
                eff_task = dc_replace(task, timeout_sec=720)
                with tempfile.TemporaryDirectory(prefix=f"exp17b-{short[:8]}-", dir=str(work_parent)) as tmp_run:
                    run_root = Path(tmp_run)
                    trial_home = run_root / "home"
                    trial_home.mkdir(parents=True, exist_ok=True)
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                    try:
                        exec_res, trace = run_pi_push_async_trial(
                            task=eff_task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            provider=provider,
                            model_id=model_id,
                            thinking=thinking,
                            push_async=push_flag,
                            transport=args.transport,
                        )
                        verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
                    finally:
                        ws.cleanup()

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
                    "transport": args.transport,
                    "push_async": push_flag,
                    "duration_sec": exec_res["duration_sec"],
                    "wall_total_sec": round(time.monotonic() - t0, 3),
                    "returncode": exec_res["returncode"],
                    "timed_out": exec_res["timed_out"],
                    "changed_files": list(exec_res["post_final_review_snapshot"].changed_files),
                    "judge": verdict.to_dict(),
                    "ledger": exec_res["ledger"],
                    "trace_summary": trace["breakdown_sec"],
                    "push_telemetry": trace["push_telemetry"],
                }
                records.append(rec)
                done_keys.add((model_group, short, arm_label))
                write_outputs(out_dir, records)
                lg = rec["ledger"]
                pt = trace["push_telemetry"]
                print(
                    f"  -> [{model_group} / {short} / {arm_label}] {'PASS' if verdict.passed else 'FAIL'} | "
                    f"dur={rec['duration_sec']:.1f}s (llm={trace['breakdown_sec']['llm_total']:.1f}s tool={trace['breakdown_sec']['tools_total']:.1f}s) | "
                    f"steps={lg['parent_steps']} | cost=${lg['run_cost_usd']:.4f} | "
                    f"detach={pt['detach_count']} push={pt['auto_push_count']} wait_all={pt['wait_all_count']} "
                    f"guard={pt['agent_end_guard_count']} overlap={pt['overlap_calls']} active_at_exit={pt['premature_exit_active_jobs']}",
                    flush=True,
                )
        finally:
            if hasattr(adapter, "cleanup_image"):
                adapter.cleanup_image(task)

    subprocess.run(["docker", "builder", "prune", "-f", "--filter", "until=1h"], capture_output=True, check=False)
    r_after, t_after = check_disk_headroom(min_root_gb=5.0, min_tmp_gb=1.0)
    print(f"[exp17b] Completed {len(records)} runs in {time.monotonic() - t_all:.1f}s (disk: /={r_after}GB, /tmp={t_after}GB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
