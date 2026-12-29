#!/usr/bin/env python3
"""Exp 18: 4-Way Interleaved (`workers=1`) Benchmark Runner —
Rust `ah` (`rust-sync` vs `rust-async-shadow`) vs frozen `pi-lean v1.5` vs Stock `Codex CLI Vanilla`.

Directly reuses the `exp15` cleanroom protocol (`gh-ralph`, `tb-cython`, `better-auth-fix-api-key-run`),
monotonic event trace decomposition, Pi-compatible JSONL ledger parser, per-task Docker image cleanup,
and host disk headroom checks (`/` >= 25GB, `/tmp` >= 4GB).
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
import threading
import time
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCH_DIR.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from adapters.base import BENCH_CACHE_ROOT
from adapters.senior_swebench import SeniorSweBenchAdapter
from core.ledger import load_price_sheet
from core.models import TaskInstance, WorkspaceHandle
from core.snapshots import capture_workspace_snapshot
from run_exp7_frontier_pi_lean import load_task
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp13_codex_vanilla_vs_pi_lean import MODEL_ID, MODEL_KEY
from run_exp15_interleaved_latency_audit import classify_shell_command, run_codex_with_trace, run_pi_with_trace
from run_opencode_vs_pi_lean import HEADLESS_PREFIX, parse_pi_json_ledger

DEFAULT_RUST_BIN = REPO_ROOT / "target/release/ah"


def build_rust_command_and_env(
    *,
    rust_bin: Path,
    workspace: WorkspaceHandle,
    trial_home: Path,
    model_spec: str,
    prompt: str,
    async_bash: bool,
    shadow_verify: bool,
    transport: str = "auto",
) -> tuple[list[str], dict[str, str]]:
    session_file = trial_home / "session.jsonl"
    cmd = [
        str(rust_bin),
        "--mode",
        "json",
        "--cwd",
        str(workspace.repo_dir),
        "--config",
        str(REPO_ROOT / "configs/harness.yaml"),
        "--profiles",
        str(REPO_ROOT / "configs/profiles.yaml"),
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
        cmd.append("--no-async-bash")
    if not shadow_verify:
        cmd.append("--no-shadow-verify")

    env = os.environ.copy()
    # Keep host auth path explicit if configured; never copy secrets into repo.
    env.setdefault("AGENT_HARNESS_AUTH_PATH", str(Path.home() / ".config/agent-harness/auth.json"))
    return cmd, env


def run_rust_with_trace(
    *,
    rust_bin: Path,
    task: TaskInstance,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
    model_spec: str,
    model_key: str,
    arm_name: str,
    async_bash: bool,
    shadow_verify: bool,
    transport: str = "auto",
) -> tuple[dict[str, Any], dict[str, Any]]:
    prompt = HEADLESS_PREFIX + task.prompt
    cmd, env = build_rust_command_and_env(
        rust_bin=rust_bin,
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

    # Watchdog timer thread guarantees hard deadline enforcement even if stdout goes silent.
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
                    "shadow_coalesced": bool(details.get("shadowCoalesced")),
                    "status": details.get("status"),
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
            "shadow_coalesced_count": sum(1 for te in tool_events if te.get("shadow_coalesced")),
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


def write_summary(out_dir: Path, records: list[dict[str, Any]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 실험 18: Rust `ah` (`rust-sync` · `rust-async-shadow`) vs `pi-lean v1.5` vs `Codex CLI` (`workers=1` 교차)",
        "",
        "| 과제 | 비교군 | 당락 | 총시간 | LLM | 도구 | 고정오버헤드 | 스텝 | Shadow합류 | Async분리 | 비용 |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in records:
        lg = r["ledger"]
        tb = r["trace_summary"]
        llm_s = tb.get("llm_total", tb.get("llm_est_total", 0.0))
        ovh = tb.get("startup_gaps_shutdown", round(tb.get("startup", 0.0) + tb.get("shutdown", 0.0), 2))
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        lines.append(
            f"| `{r['short']}` | `{r['arm']}` | {ok} | `{r['duration_sec']:.1f}s` | "
            f"`{llm_s:.1f}s` | `{tb.get('tools_total', 0.0):.1f}s` | `{ovh:.2f}s` | "
            f"`{lg['parent_steps']}` | `{tb.get('shadow_coalesced_count', 0)}` | "
            f"`{tb.get('async_detached_count', 0)}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 18: Rust ah vs pi-lean v1.5 vs Codex CLI.")
    parser.add_argument("--rust-bin", default=str(DEFAULT_RUST_BIN))
    parser.add_argument("--model-spec", default=f"openai-codex/{MODEL_ID}#medium")
    parser.add_argument("--model-key", default=MODEL_KEY)
    parser.add_argument(
        "--arms",
        default="rust-sync,rust-async-shadow,pi-lean-v1.5,codex-cli-vanilla",
        help="Comma-separated arms to run",
    )
    parser.add_argument(
        "--tasks",
        default="gh-ralph,tb-cython,better-auth-fix-api-key-run",
        help="Comma-separated task short names to run",
    )
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp18-rust-harness-ab"))
    args = parser.parse_args(argv)

    rust_bin = Path(args.rust_bin).resolve()
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    wanted_tasks = [t.strip() for t in args.tasks.split(",") if t.strip()]
    if any(a.startswith("rust-") for a in arms) and not rust_bin.is_file():
        print(f"Rust binary not found at {rust_bin}. Run `cargo build --release -p harness-cli` first.", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir).resolve()
    trace_dir = out_dir / "traces"
    trace_dir.mkdir(parents=True, exist_ok=True)
    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)

    adapters: dict[str, Any] = {}
    gh_ad, gh_task = load_task(adapters, "git_history", "large-ralph-ignored-exclude")
    tb_ad, tb_task = load_task(adapters, "tbench", "build-cython-ext")
    ssb_ad = SeniorSweBenchAdapter()
    ba_task = {t.task_id: t for t in ssb_ad.load_tasks(preset="quick")}["better-auth-fix-api-key-run"]

    all_tasks = [
        ("gh-ralph", gh_ad, gh_task),
        ("tb-cython", tb_ad, tb_task),
        ("better-auth-fix-api-key-run", ssb_ad, ba_task),
    ]
    tasks = [entry for entry in all_tasks if entry[0] in wanted_tasks]
    if not tasks:
        print(f"No matching tasks in --tasks={args.tasks}", file=sys.stderr)
        return 2

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["short"]), str(r["arm"])) for r in records}

    for idx, (short, adapter, task) in enumerate(tasks):
        rotated = arms[idx % len(arms):] + arms[:idx % len(arms)]
        try:
            for arm in rotated:
                if (short, arm) in done_keys:
                    continue
                root_gb, tmp_gb = check_disk_headroom(min_root_gb=25.0, min_tmp_gb=4.0)
                print(f"[RUN] {short} | {arm} (disk: /={root_gb}GB, /tmp={tmp_gb}GB)", flush=True)
                eff_task = dc_replace(task, timeout_sec=720)
                with tempfile.TemporaryDirectory(prefix=f"exp18-{short[:8]}-", dir=str(work_parent)) as tmp_run:
                    run_root = Path(tmp_run)
                    trial_home = run_root / "home"
                    trial_home.mkdir(parents=True, exist_ok=True)
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                    try:
                        if arm == "rust-sync":
                            exec_res, trace = run_rust_with_trace(
                                rust_bin=rust_bin,
                                task=eff_task,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                                model_spec=args.model_spec,
                                model_key=args.model_key,
                                arm_name=arm,
                                async_bash=False,
                                shadow_verify=False,
                            )
                        elif arm == "rust-async-shadow":
                            exec_res, trace = run_rust_with_trace(
                                rust_bin=rust_bin,
                                task=eff_task,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                                model_spec=args.model_spec,
                                model_key=args.model_key,
                                arm_name=arm,
                                async_bash=True,
                                shadow_verify=True,
                            )
                        elif arm == "pi-lean-v1.5":
                            exec_res, trace = run_pi_with_trace(
                                task=eff_task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                            )
                        elif arm == "codex-cli-vanilla":
                            exec_res, trace = run_codex_with_trace(
                                task=eff_task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                            )
                        else:
                            raise ValueError(f"Unknown arm: {arm}")
                        verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
                    finally:
                        ws.cleanup()

                (trace_dir / f"{short}__{arm}.trace.json").write_text(
                    json.dumps(trace, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
                rec = {
                    "short": short,
                    "task_id": task.task_id,
                    "arm": arm,
                    "duration_sec": exec_res["duration_sec"],
                    "returncode": exec_res["returncode"],
                    "timed_out": exec_res["timed_out"],
                    "judge": verdict.to_dict(),
                    "ledger": exec_res["ledger"],
                    "trace_summary": trace["breakdown_sec"],
                }
                records.append(rec)
                done_keys.add((short, arm))
                write_summary(out_dir, records)
        finally:
            if hasattr(adapter, "cleanup_image"):
                adapter.cleanup_image(task)

    subprocess.run(["docker", "builder", "prune", "-f", "--filter", "until=1h"], capture_output=True, check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
