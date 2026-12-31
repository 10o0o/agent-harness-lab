#!/usr/bin/env python3
"""Exp 20: Non-OpenAI Native Wires Benchmark (`OpenAiCompletions` & `AnthropicMessages`).

Evaluates Rust `ah` on low-cost non-OpenAI subscription paths (no Claude):
  - Track A (`opencode-go`, OpenAiCompletions wire):
      * `ah-go-deepseek` (`opencode-go/deepseek-v4.1-flash#high`) vs `pi-go-deepseek` (`pi-lean v1.5`)
        across 6 live-test tasks (`cr-ops-pack`, `cr-outbox-dlq`, `gh-plugin`, `gh-ralph`, `tb-cython`, `live-a2a-443`)
      * `ah-go-glm` (`opencode-go/glm-5.3-flash#high`) low-cost alternative across 4 representative tasks
      * `tb-feal-diff` third-party OpenAI refusal fallback verification (`ah-go-deepseek`, `ah-go-glm`)
  - Track B (`vercel`, AnthropicMessages wire):
      * `ah-vtp-deepseek` (`vercel/deepseek/deepseek-v4.1-flash-1214#high`) across 4 representative tasks + `tb-feal-diff`
      * `ah-vtp-glm` (`vercel/zai/glm-5.3-flash#high`) across 2 representative tasks

Uses identical `bwrap` cleanroom isolation, monotonic event trace decomposition, per-task concurrent
execution, resumable `results.json`, and per-task Docker image cleanup (never global prune).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace as dc_replace
import json
import os
import re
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
REPO_ROOT = BENCH_DIR.parent
for _p in (str(ARCHIVE_DIR), str(BENCH_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from adapters.base import BENCH_CACHE_ROOT
from adapters.tbench import TerminalBenchAdapter
from core.ledger import load_price_sheet
from core.models import TaskInstance, WorkspaceHandle
from core.snapshots import capture_workspace_snapshot
from run_exp7_frontier_pi_lean import load_task
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp15_interleaved_latency_audit import classify_shell_command
from run_exp18_rust_harness_vs_pi_and_codex import DEFAULT_RUST_BIN, run_rust_with_trace
from run_opencode_vs_pi_lean import (
    HEADLESS_PREFIX,
    build_pi_cleanroom_command_and_env,
    parse_pi_json_ledger,
)

# Arm definitions: name -> config
ARM_SPECS: dict[str, dict[str, Any]] = {
    "ah-go-deepseek": {
        "kind": "rust",
        "model_spec": "opencode-go/deepseek-v4.1-flash#high",
        "model_key": "opencode-go/deepseek-v4.1-flash",
        "async_bash": True,
        "shadow_verify": True,
        "wire": "openai-completions",
    },
    "pi-go-deepseek": {
        "kind": "pi",
        "provider": "opencode-go",
        "model_id": "deepseek-v4.1-flash",
        "thinking": "high",
        "model_key": "opencode-go/deepseek-v4.1-flash",
        "wire": "pi-lean-v1.5",
    },
    "ah-go-glm": {
        "kind": "rust",
        "model_spec": "opencode-go/glm-5.3-flash#high",
        "model_key": "opencode-go/glm-5.3-flash",
        "async_bash": True,
        "shadow_verify": True,
        "wire": "openai-completions",
    },
    "ah-vtp-deepseek": {
        "kind": "rust",
        "model_spec": "vercel/deepseek/deepseek-v4.1-flash-1214#high",
        "model_key": "vercel/deepseek/deepseek-v4.1-flash-1214",
        "async_bash": True,
        "shadow_verify": True,
        "wire": "anthropic-messages",
    },
    "ah-vtp-glm": {
        "kind": "rust",
        "model_spec": "vercel/zai/glm-5.3-flash#high",
        "model_key": "vercel/zai/glm-5.3-flash",
        "async_bash": True,
        "shadow_verify": True,
        "wire": "anthropic-messages",
    },
}

# (short, dataset, task_id)
TASK_REGISTRY: dict[str, tuple[str, str]] = {
    "cr-ops-pack": ("cleanroom", "t2-three-module-ops-pack"),
    "cr-outbox-dlq": ("cleanroom", "t3-outbox-lease-fencing-dlq"),
    "gh-plugin": ("git_history", "large-plugin-dir-packaging"),
    "gh-ralph": ("git_history", "large-ralph-ignored-exclude"),
    "tb-cython": ("tbench", "build-cython-ext"),
    "live-a2a-443": ("swebench_live", "a2aproject__a2a-python-443"),
    "tb-feal-diff": ("tbench", "feal-differential-cryptanalysis"),
}

TRACK_A_PLAN: list[tuple[str, list[str]]] = [
    ("cr-ops-pack", ["ah-go-deepseek", "pi-go-deepseek", "ah-go-glm"]),
    ("cr-outbox-dlq", ["ah-go-deepseek", "pi-go-deepseek"]),
    ("gh-plugin", ["ah-go-deepseek", "pi-go-deepseek"]),
    ("gh-ralph", ["ah-go-deepseek", "pi-go-deepseek", "ah-go-glm"]),
    ("tb-cython", ["ah-go-deepseek", "pi-go-deepseek", "ah-go-glm"]),
    ("live-a2a-443", ["ah-go-deepseek", "pi-go-deepseek", "ah-go-glm"]),
    ("tb-feal-diff", ["ah-go-deepseek", "ah-go-glm"]),
]

TRACK_B_PLAN: list[tuple[str, list[str]]] = [
    ("cr-ops-pack", ["ah-vtp-deepseek", "ah-vtp-glm"]),
    ("gh-ralph", ["ah-vtp-deepseek", "ah-vtp-glm"]),
    ("tb-cython", ["ah-vtp-deepseek"]),
    ("live-a2a-443", ["ah-vtp-deepseek"]),
    ("tb-feal-diff", ["ah-vtp-deepseek"]),
]


def run_pi_generic_with_trace(
    *,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
    provider: str,
    model_id: str,
    thinking: str,
    model_key: str,
    arm_name: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    prompt = HEADLESS_PREFIX + task.prompt
    cmd, env = build_pi_cleanroom_command_and_env(
        run_root=run_root,
        trial_home=trial_home,
        workspace=workspace,
        provider=provider,
        model_id=model_id,
        thinking=thinking,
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
                turns.append({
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
                cmd_str = str(targs.get("command") or "") if tname == "bash" else ""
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
    by_cat: dict[str, float] = {}
    cnt_cat: dict[str, int] = {}
    for te in tool_events:
        c = te["category"]
        by_cat[c] = round(by_cat.get(c, 0.0) + te["dur_s"], 3)
        cnt_cat[c] = cnt_cat.get(c, 0) + 1
    tot_tool = round(sum(te["dur_s"] for te in tool_events), 3)
    trace = {
        "arm": arm_name,
        "duration_sec": duration_sec,
        "breakdown_sec": {
            "llm_ttft": tot_ttft,
            "llm_decode": tot_dec,
            "llm_total": round(tot_ttft + tot_dec, 3),
            "tools_total": tot_tool,
            "tools_by_category": by_cat,
            "tool_counts_by_category": cnt_cat,
            "startup_gaps_shutdown": round(duration_sec - (tot_ttft + tot_dec + tot_tool), 3),
            "shadow_coalesced_count": 0,
            "async_detached_count": 0,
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


def load_exp20_task(
    adapters_cache: dict[str, Any], short: str, timeout_sec: int
) -> tuple[Any, TaskInstance]:
    ds, tid = TASK_REGISTRY[short]
    ad, t = load_task(adapters_cache, ds, tid)
    return ad, dc_replace(t, timeout_sec=timeout_sec)


def cleanup_task_image(dataset: str, adapter: Any, task: TaskInstance) -> None:
    """Remove ONLY the benchmark task's Docker image to keep host disk usage flat."""
    try:
        if hasattr(adapter, "cleanup_image"):
            adapter.cleanup_image(task)
            return
        if dataset == "tbench":
            slug = str(task.metadata.get("slug") or task.task_id)
            img = f"agent-bench-tbench-{re.sub(r'[^a-z0-9_.-]+', '-', slug.lower())}:latest"
            subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)
            subprocess.run(
                ["docker", "builder", "prune", "-f", "--filter", "until=1m"],
                capture_output=True,
                check=False,
            )
        elif dataset == "swebench_live":
            img = str(task.metadata.get("docker_image") or "")
            if img:
                subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)
    except Exception:
        pass


def compute_cache_pct(tokens: dict[str, Any]) -> float:
    inp = int(tokens.get("input", 0) or 0)
    cr = int(tokens.get("cache_read", 0) or 0)
    cw = int(tokens.get("cache_write", 0) or 0)
    denom = inp + cr + cw
    return (100.0 * cr / denom) if denom > 0 else 0.0


def count_patch_stats(trace: dict[str, Any]) -> tuple[int, int]:
    total = 0
    errs = 0
    for te in trace.get("tool_events") or []:
        if te.get("tool") == "apply_patch":
            total += 1
            if te.get("is_error"):
                errs += 1
    return total, errs


def write_summary(out_dir: Path, records: list[dict[str, Any]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 실험 20: 비-OpenAI 2대 네이티브 와이어 실측 (`OpenAiCompletions` · `AnthropicMessages`)",
        "",
        "| 과제 | 출처 | 비교군 | 와이어 | 당락 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 1턴입력 | 피크 | 캐시% | 패치(오류) | Async | Shadow | `tok/s` | 비용 |",
        "| :--- | :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | ---: | ---: |",
    ]
    for r in records:
        lg = r["ledger"]
        tb = r["trace_summary"]
        tok = lg.get("tokens") or {}
        llm_s = float(tb.get("llm_total", 0.0))
        ovh = float(tb.get("startup_gaps_shutdown", 0.0))
        out_tot = int(tok.get("output", 0)) + int(tok.get("reasoning", 0))
        tps = (out_tot / llm_s) if llm_s > 0 else 0.0
        cache_pct = compute_cache_pct(tok)
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r.get("timed_out") else "FAIL")
        p_tot = int(r.get("patch_calls", 0))
        p_err = int(r.get("patch_errors", 0))
        lines.append(
            f"| `{r['short']}` | `{r['dataset']}` | `{r['arm']}` | `{r['wire']}` | {ok} | "
            f"`{r['duration_sec']:.1f}s` | `{llm_s:.1f}s` | `{tb.get('tools_total', 0.0):.1f}s` | "
            f"`{ovh:.2f}s` | `{lg['parent_steps']}` | `{lg.get('first_turn_input_tokens', 0):,}` | "
            f"`{lg['parent_max_context_tokens']:,}` | `{cache_pct:.1f}%` | `{p_tot}({p_err})` | "
            f"`{tb.get('async_detached_count', 0)}` | `{tb.get('shadow_coalesced_count', 0)}` | "
            f"`{tps:.1f}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 20: Non-OpenAI native wires benchmark.")
    parser.add_argument("--rust-bin", default=str(DEFAULT_RUST_BIN))
    parser.add_argument("--track", choices=("track_a", "track_b", "all"), default="track_a")
    parser.add_argument("--tasks", default="", help="Optional comma-separated short names filter")
    parser.add_argument("--arms", default="", help="Optional comma-separated arm names filter")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--timeout-sec", type=int, default=600)
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp20-non-openai-wires"))
    args = parser.parse_args(argv)

    rust_bin = Path(args.rust_bin).resolve()
    if not rust_bin.is_file():
        print(f"Rust binary not found at {rust_bin}", file=sys.stderr)
        return 2

    plan: list[tuple[str, list[str]]] = []
    if args.track in ("track_a", "all"):
        plan.extend(TRACK_A_PLAN)
    if args.track in ("track_b", "all"):
        merged: dict[str, list[str]] = {k: list(v) for k, v in plan}
        for short, arm_list in TRACK_B_PLAN:
            cur = merged.setdefault(short, [])
            for a in arm_list:
                if a not in cur:
                    cur.append(a)
        plan = list(merged.items())

    task_filter = {x.strip() for x in args.tasks.split(",") if x.strip()}
    arm_filter = {x.strip() for x in args.arms.split(",") if x.strip()}
    filtered_plan: list[tuple[str, list[str]]] = []
    for short, arm_list in plan:
        if task_filter and short not in task_filter:
            continue
        arms_use = [a for a in arm_list if (not arm_filter or a in arm_filter)]
        if arms_use:
            filtered_plan.append((short, arms_use))

    out_dir = Path(args.out_dir).resolve()
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    price_sheet = load_price_sheet(BENCH_DIR / "price_sheet.json")

    results_path = out_dir / "results.json"
    records: list[dict[str, Any]] = []
    done_keys: set[tuple[str, str]] = set()
    if results_path.is_file():
        try:
            existing = json.loads(results_path.read_text(encoding="utf-8"))
            if isinstance(existing, list):
                records = existing
                done_keys = {(str(r.get("short")), str(r.get("arm"))) for r in records}
        except Exception:
            pass

    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    prepare_lock = threading.Lock()
    adapters_cache: dict[str, Any] = {}
    for short, arm_list in filtered_plan:
        pending_arms = [a for a in arm_list if (short, a) not in done_keys]
        if not pending_arms:
            print(f"[SKIP] {short} already completed for {arm_list}", flush=True)
            continue

        check_disk_headroom(min_root_gb=25.0, min_tmp_gb=4.0)
        ds, _ = TASK_REGISTRY[short]
        print(f"\n=== EXP20 TASK {short} ({ds}) | pending={pending_arms} ===", flush=True)
        adapter, task = load_exp20_task(adapters_cache, short, args.timeout_sec)

        def _run_one(arm_name: str) -> dict[str, Any]:
            spec = ARM_SPECS[arm_name]
            with tempfile.TemporaryDirectory(prefix=f"exp20-{short[:10]}-{arm_name[:10]}-", dir=str(work_parent)) as td:
                run_root = Path(td)
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                with prepare_lock:
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    if spec["kind"] == "rust":
                        ex, tr = run_rust_with_trace(
                            rust_bin=rust_bin,
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            model_spec=spec["model_spec"],
                            model_key=spec["model_key"],
                            arm_name=arm_name,
                            async_bash=bool(spec["async_bash"]),
                            shadow_verify=bool(spec["shadow_verify"]),
                            transport="auto",
                        )
                    else:
                        ex, tr = run_pi_generic_with_trace(
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            provider=spec["provider"],
                            model_id=spec["model_id"],
                            thinking=spec["thinking"],
                            model_key=spec["model_key"],
                            arm_name=arm_name,
                        )
                    jr = adapter.score_patch_or_workspace(
                        task, ex["post_final_review_snapshot"], work_parent
                    )
                finally:
                    ws.cleanup()

            tpath = traces_dir / f"{short}__{arm_name}.trace.json"
            tpath.write_text(json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            p_tot, p_err = count_patch_stats(tr)
            lg = ex["ledger"]
            tb = tr["breakdown_sec"]
            rec = {
                "short": short,
                "dataset": ds,
                "task_id": task.task_id,
                "arm": arm_name,
                "wire": spec["wire"],
                "model_key": spec["model_key"],
                "duration_sec": ex["duration_sec"],
                "returncode": ex["returncode"],
                "timed_out": ex["timed_out"],
                "stderr_tail": ex["stderr_tail"],
                "judge": {"passed": jr.passed, "details": jr.details},
                "ledger": lg,
                "trace_summary": tb,
                "patch_calls": p_tot,
                "patch_errors": p_err,
                "trace_file": str(tpath.relative_to(REPO_ROOT)),
            }
            print(
                f"  [{short} | {arm_name}] {'PASS' if jr.passed else 'FAIL'} "
                f"t={ex['duration_sec']:.1f}s llm={tb.get('llm_total', 0):.1f}s tool={tb.get('tools_total', 0):.1f}s "
                f"ovh={tb.get('startup_gaps_shutdown', 0):.2f}s steps={lg['parent_steps']} "
                f"cache={compute_cache_pct(lg.get('tokens') or {}):.1f}% patch={p_tot}({p_err}) "
                f"cost=${lg['run_cost_usd']:.4f} err={bool(ex['stderr_tail'].strip())}",
                flush=True,
            )
            return rec

        try:
            max_w = max(1, min(args.workers, len(pending_arms)))
            with ThreadPoolExecutor(max_workers=max_w) as pool:
                futs = [pool.submit(_run_one, a) for a in pending_arms]
                for fut in as_completed(futs):
                    rec = fut.result()
                    records.append(rec)
                    done_keys.add((rec["short"], rec["arm"]))
                    write_summary(out_dir, records)
        finally:
            if ds in ("tbench", "swebench_live"):
                cleanup_task_image(ds, adapter, task)

    write_summary(out_dir, records)
    print(f"\nDONE: {len(records)} total records -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
