#!/usr/bin/env python3
"""Exp 17a (OFAT Stage 1): Transport `"sse"` vs `"auto"` (`prototypes/pi-lean/` code +0 lines).

Strictly follows the `exp15` protocol (`workers=1`, interleaved AB/BA/AB on `GPT-6.2 medium`):
  1. `gh-ralph`                    (AB: auto -> sse)
  2. `tb-cython`                   (BA: sse -> auto)
  3. `better-auth-fix-api-key-run` (AB: auto -> sse)

Decomposes every trial with monotonic timestamps into:
  - `startup_s` (process spawn -> first assistant `message_start`)
  - `llm_ttft`, `llm_decode`, `llm_total`
  - `tools_total` (+ `tools_by_category`)
  - `inter_turn_gaps_total_s` & `inter_turn_gap_median_s` (between last activity of turn k and `message_start` of turn k+1)
  - `shutdown_s` (last JSON event -> process exit)
  - `startup_gaps_shutdown` (`duration_sec - (llm_total + tools_total)`)

Zero edits to `prototypes/pi-lean/` (`v1.5` stays strictly frozen). Cleans up ONLY per-task benchmark
Docker images (never `docker system prune -a`).
"""

from __future__ import annotations

import argparse
from dataclasses import replace as dc_replace
import json
import os
import signal
import statistics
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
from run_exp13_codex_vanilla_vs_pi_lean import MODEL_ID, MODEL_KEY
from run_exp15_interleaved_latency_audit import classify_shell_command
from run_opencode_vs_pi_lean import (
    HEADLESS_PREFIX,
    build_pi_cleanroom_command_and_env,
    parse_pi_json_ledger,
)

PROVIDER = "openai-codex"


def run_pi_transport_trial(
    *,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
    transport: str,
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
    inter_turn_gaps: list[float] = []
    step = 0
    llm_t0: float | None = None
    first_delta_t: float | None = None
    first_msg_start_s: float | None = None
    last_event_s: float = 0.0
    last_activity_end_s: float | None = None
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
                    last_event_s = now
                    et = ev.get("type")
                    if et == "message_start" and (ev.get("message") or {}).get("role") == "assistant":
                        step += 1
                        if first_msg_start_s is None:
                            first_msg_start_s = now
                        elif last_activity_end_s is not None:
                            inter_turn_gaps.append(round(max(0.0, now - last_activity_end_s), 4))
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
                        last_activity_end_s = now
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
                            "command": cmd_str[:400] if cmd_str else None,
                        })
                        last_activity_end_s = now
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
    for te in tool_events:
        c = te["category"]
        by_cat[c] = round(by_cat.get(c, 0.0) + te["dur_s"], 3)
    tot_tool = round(sum(te["dur_s"] for te in tool_events), 3)
    startup_s = round(first_msg_start_s or 0.0, 3)
    shutdown_s = round(max(0.0, duration_sec - last_event_s), 3)
    gaps_sum_s = round(sum(inter_turn_gaps), 3)
    gaps_med_s = round(statistics.median(inter_turn_gaps), 4) if inter_turn_gaps else 0.0

    trace = {
        "arm": f"v1.5-transport-{transport}",
        "transport": transport,
        "duration_sec": duration_sec,
        "breakdown_sec": {
            "startup_s": startup_s,
            "llm_ttft": tot_ttft,
            "llm_decode": tot_dec,
            "llm_total": round(tot_ttft + tot_dec, 3),
            "tools_total": tot_tool,
            "tools_by_category": by_cat,
            "inter_turn_gaps_total_s": gaps_sum_s,
            "inter_turn_gap_median_s": gaps_med_s,
            "shutdown_s": shutdown_s,
            "startup_gaps_shutdown": round(duration_sec - (tot_ttft + tot_dec + tot_tool), 3),
        },
        "inter_turn_gaps_s": inter_turn_gaps,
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
    records_sorted = sorted(records, key=lambda r: (r["short"], r["transport"]))
    (out_dir / "results.json").write_text(json.dumps(records_sorted, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# 실험 17a (OFAT 1단계): `transport: \"sse\"` vs `\"auto\"` (`GPT-6.2 medium`, `workers=1` 교차)",
        "",
        "| 과제 | 전송 | 당락 | 총시간 | LLM(TTFT+Dec) | 도구 | Startup | Gap합(중앙) | Shutdown | 고정오버헤드 | 스텝 | 비용 | 피크 |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in records_sorted:
        lg = r["ledger"]
        tb = r["trace_summary"]
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        lines.append(
            f"| `{r['short']}` | `{r['transport']}` | {ok} | `{r['duration_sec']:.1f}s` | "
            f"`{tb['llm_total']:.1f}s` (`{tb['llm_ttft']:.1f}+{tb['llm_decode']:.1f}`) | `{tb['tools_total']:.1f}s` | "
            f"`{tb['startup_s']:.2f}s` | `{tb['inter_turn_gaps_total_s']:.2f}s` (`{tb['inter_turn_gap_median_s']:.3f}s`) | "
            f"`{tb['shutdown_s']:.2f}s` | `{tb['startup_gaps_shutdown']:.2f}s` | `{lg['parent_steps']}` | "
            f"`${lg['run_cost_usd']:.4f}` | `{lg.get('parent_max_context_tokens', 0):,}` |"
        )

    for tr in ("auto", "sse"):
        sub = [r for r in records_sorted if r["transport"] == tr]
        if sub:
            tot_t = sum(r["duration_sec"] for r in sub)
            tot_llm = sum(r["trace_summary"]["llm_total"] for r in sub)
            tot_tool = sum(r["trace_summary"]["tools_total"] for r in sub)
            tot_ovh = sum(r["trace_summary"]["startup_gaps_shutdown"] for r in sub)
            tot_shut = sum(r["trace_summary"]["shutdown_s"] for r in sub)
            tot_gap = sum(r["trace_summary"]["inter_turn_gaps_total_s"] for r in sub)
            tot_cost = sum(r["ledger"]["run_cost_usd"] for r in sub)
            tot_steps = sum(r["ledger"]["parent_steps"] for r in sub)
            passed = sum(1 for r in sub if r["judge"]["passed"])
            lines.append(
                f"| **합계 ({len(sub)}건)** | **`{tr}`** | **{passed}/{len(sub)}** | **`{tot_t:.1f}s`** | "
                f"`{tot_llm:.1f}s` | `{tot_tool:.1f}s` | — | `{tot_gap:.2f}s` | `{tot_shut:.2f}s` | "
                f"**`{tot_ovh:.2f}s`** | **`{tot_steps}`** | **`${tot_cost:.4f}`** | — |"
            )

    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 17a (OFAT Stage 1): transport sse vs auto interleaved A/B.")
    parser.add_argument(
        "--out-dir",
        default=str(BENCH_DIR / "results/exp17a-transport-sse-ab-20261229"),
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

    schedule: list[tuple[str, Any, TaskInstance, list[str]]] = [
        ("gh-ralph", gh_ad, gh_task, ["auto", "sse"]),
        ("tb-cython", tb_ad, tb_task, ["sse", "auto"]),
        ("better-auth-fix-api-key-run", ssb_ad, ba_task, ["auto", "sse"]),
    ]

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["short"]), str(r["transport"])) for r in records}

    t_all = time.monotonic()
    for short, adapter, task, transports in schedule:
        try:
            for tr in transports:
                if (short, tr) in done_keys:
                    print(f"[SKIP] {short} / transport={tr}", flush=True)
                    continue
                root_gb, tmp_gb = check_disk_headroom(min_root_gb=25.0, min_tmp_gb=4.0)
                print(f"[RUN] {short} | transport={tr} (disk: /={root_gb}GB, /tmp={tmp_gb}GB)", flush=True)
                t0 = time.monotonic()
                eff_task = dc_replace(task, timeout_sec=720)
                with tempfile.TemporaryDirectory(prefix=f"exp17a-{short[:8]}-{tr}-", dir=str(work_parent)) as tmp_run:
                    run_root = Path(tmp_run)
                    trial_home = run_root / "home"
                    trial_home.mkdir(parents=True, exist_ok=True)
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                    try:
                        exec_res, trace = run_pi_transport_trial(
                            task=eff_task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            transport=tr,
                        )
                        verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
                    finally:
                        ws.cleanup()

                tag = f"{short}__transport-{tr}"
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
                    "short": short,
                    "task_id": task.task_id,
                    "dataset": task.dataset,
                    "arm": f"v1.5-transport-{tr}",
                    "transport": tr,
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
                done_keys.add((short, tr))
                write_outputs(out_dir, records)
                lg = rec["ledger"]
                tb = trace["breakdown_sec"]
                print(
                    f"  -> [{short} / {tr}] {'PASS' if verdict.passed else 'FAIL'} | "
                    f"dur={rec['duration_sec']:.1f}s (llm={tb['llm_total']:.1f}s tool={tb['tools_total']:.1f}s "
                    f"ovh={tb['startup_gaps_shutdown']:.2f}s gap_med={tb['inter_turn_gap_median_s']:.3f}s shut={tb['shutdown_s']:.2f}s) | "
                    f"steps={lg['parent_steps']} | cost=${lg['run_cost_usd']:.4f}",
                    flush=True,
                )
        finally:
            if hasattr(adapter, "cleanup_image"):
                adapter.cleanup_image(task)

    subprocess.run(["docker", "builder", "prune", "-f", "--filter", "until=1h"], capture_output=True, check=False)
    r_after, t_after = check_disk_headroom(min_root_gb=5.0, min_tmp_gb=1.0)
    print(f"[exp17a] Completed {len(records)} runs in {time.monotonic() - t_all:.1f}s (disk: /={r_after}GB, /tmp={t_after}GB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
