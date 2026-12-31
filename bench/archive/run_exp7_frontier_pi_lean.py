#!/usr/bin/env python3
"""Step 2 Benchmark: Frontier `GPT-6.2-sol#medium` × `pi-lean v1.2` + `Warm /handoff` vs `Clean Solo`.

Strict 6-Codex-run quota-efficient design comparing directly against existing on-disk OpenCode baselines:
  Part A (4 runs): `pi-lean-v1.2-gpt62-solo` on the exact 4 `exp2` `frontier-S0` tasks
      (`gh-ralph`, `live-a2a-443`, `live-authlib-802`, `tb-cython`).
  Part B (2 runs): `pi-lean-v1.2-warm-handoff` (`Flash` 1st attempt -> `Pi` `/handoff` summary ->
      clean workspace reset -> `openai-codex/gpt-6.2-sol#medium`) on 2 Flash-failure hard tasks
      (`live-authlib-802` and `openlib-py-2`), compared against Part A Clean Solo & `exp3` `B5` Clean Solo.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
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

from adapters import get_adapter
from adapters.base import BENCH_CACHE_ROOT
from adapters.swebench_live import SWEBenchLiveAdapter
from core.ledger import detect_quota_error, load_price_sheet
from core.models import QuotaExhaustedError, TaskInstance
from core.pipeline import HEADLESS_PREFIX
from core.verdict import render_suite_report, summarize_results
from run_opencode_vs_pi_lean import (
    LIVE_TEST_BRIDGE_NOTE,
    PI_BIN,
    build_pi_cleanroom_command_and_env,
    execute_pi_lean_on_task,
    parse_pi_json_ledger,
)

PART_A_TASKS: tuple[tuple[str, str, str], ...] = (
    ("git_history", "large-ralph-ignored-exclude", "gh-ralph"),
    ("swebench_live", "a2aproject__a2a-python-443", "live-a2a-443"),
    ("swebench_live", "authlib__authlib-802", "live-authlib-802"),
    ("tbench", "build-cython-ext", "tb-cython"),
)

PART_B_HANDOFF_TASKS: tuple[tuple[str, str, str], ...] = (
    ("swebench_live", "authlib__authlib-802", "live-authlib-802"),
    (
        "swebench_pro",
        "instance_internetarchive__openlibrary-b67138b316b1e9c11df8a4a8391fe5cc8e75ff9f-ve8c8d62a2b60610a3c4631f5f23ed866bada9818",
        "openlib-py-2",
    ),
)

# Verbatim system prompt from official `@earendil-works/pi-coding-agent/examples/extensions/handoff.ts`
PI_HANDOFF_SYSTEM_PROMPT = (
    "You are a context transfer assistant. Given a conversation history and the user's goal for a new thread, "
    "generate a focused prompt that:\n\n"
    "1. Summarizes relevant context from the conversation (decisions made, approaches taken, key findings, what failed)\n"
    "2. Lists any relevant files that were discussed or modified\n"
    "3. Clearly states the next task based on the user's goal\n"
    "4. Is self-contained - the new thread should be able to proceed without the old conversation\n\n"
    "Format your response as a prompt the user can send to start the new thread. Be concise (<= 350 words) "
    "but include all necessary context. Do not include any preamble like 'Here's the prompt' - just output the prompt itself."
)


def extract_pi_conversation_digest(stdout: str, changed_files: list[str], diff_text: str) -> str:
    """Serialize a Pi JSONL run into a compact transcript for Pi's `/handoff` summarizer."""
    tool_trace: list[str] = []
    assistant_texts: list[str] = []
    for raw in stdout.splitlines():
        line = raw.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        et = ev.get("type")
        if et == "tool_execution_start":
            tname = str(ev.get("toolName") or "")
            args = ev.get("args") if isinstance(ev.get("args"), dict) else {}
            brief = args.get("path") or args.get("command") or args.get("pattern") or ""
            tool_trace.append(f"- {tname}: {str(brief)[:140]}")
        elif et == "message_end":
            msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
            if msg.get("role") == "assistant" and isinstance(msg.get("content"), list):
                parts = [
                    str(blk.get("text", "")).strip()
                    for blk in msg["content"]
                    if isinstance(blk, dict) and blk.get("type") == "text" and blk.get("text")
                ]
                if parts:
                    assistant_texts.append("\n".join(parts))

    parts_out = ["### Tool Calls Observed (Previous Flash Attempt)"]
    parts_out.extend(tool_trace[:35] if tool_trace else ["- (none)"])
    if changed_files:
        parts_out.append("\n### Files Touched by Previous Attempt")
        parts_out.extend(f"- {f}" for f in changed_files[:20])
    if assistant_texts:
        parts_out.append("\n### Previous Assistant Summary / Final Output")
        parts_out.append("\n\n".join(assistant_texts[-2:])[:3500])
    if diff_text.strip():
        parts_out.append("\n### Attempted Patch Diff (Truncated)")
        parts_out.append(diff_text.strip()[:3000])
    return "\n".join(parts_out)


def generate_pi_handoff_prompt(
    *,
    run_root: Path,
    trial_home: Path,
    workspace: Any,
    task_prompt: str,
    conversation_digest: str,
    price_sheet: dict[str, dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    """Run Pi's official `/handoff` summarizer prompt via `deepseek-v4.1-flash` (`--no-tools`)."""
    user_msg = (
        f"## Conversation History\n\n{conversation_digest}\n\n"
        f"## User's Goal for New Thread\n\n"
        f"The previous fast-model attempt did not fully pass verification. "
        f"Transfer key file locations, findings, and dead ends cleanly so a stronger frontier model "
        f"starting from a clean repository can solve the original task:\n{task_prompt[:1200]}"
    )
    cmd, env = build_pi_cleanroom_command_and_env(
        run_root=run_root,
        trial_home=trial_home,
        workspace=workspace,
        provider="opencode-go",
        model_id="deepseek-v4.1-flash",
        thinking="low",
        prompt=user_msg,
        vanilla=True,
    )
    # Replace final prompt with `--no-tools --system-prompt <PI_HANDOFF_SYSTEM_PROMPT> <user_msg>`
    cmd = cmd[:-1] + ["--no-tools", "--system-prompt", PI_HANDOFF_SYSTEM_PROMPT, user_msg]
    proc = subprocess.run(cmd, cwd=str(workspace.repo_dir), env=env, text=True, capture_output=True, timeout=120, check=False)
    ledger = parse_pi_json_ledger(proc.stdout or "", price_sheet, model_key="opencode-go/deepseek-v4.1-flash")

    handoff_text = ""
    for raw in (proc.stdout or "").splitlines():
        line = raw.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "message_end":
            msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
            if msg.get("role") == "assistant" and isinstance(msg.get("content"), list):
                chunks = [
                    str(b.get("text", "")).strip()
                    for b in msg["content"]
                    if isinstance(b, dict) and b.get("type") == "text" and b.get("text")
                ]
                if chunks:
                    handoff_text = "\n".join(chunks)

    if not handoff_text.strip():
        handoff_text = conversation_digest[:2200]
    return handoff_text.strip(), ledger


def execute_pi_custom_prompt(
    *,
    task: TaskInstance,
    prompt_override: str,
    run_root: Path,
    trial_home: Path,
    workspace: Any,
    price_sheet: dict[str, dict[str, Any]],
    provider: str,
    model_id: str,
    thinking: str,
) -> tuple[dict[str, Any], str]:
    """Run `pi-lean v1.2` with an explicit prompt and return `(exec_res, raw_stdout)`."""
    cmd, env = build_pi_cleanroom_command_and_env(
        run_root=run_root,
        trial_home=trial_home,
        workspace=workspace,
        provider=provider,
        model_id=model_id,
        thinking=thinking,
        prompt=prompt_override,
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
    is_quota, detail = detect_quota_error(stdout or "", stderr or "", rc)
    if is_quota:
        raise QuotaExhaustedError(provider_hint=provider, detail=detail)

    from core.snapshots import capture_workspace_snapshot

    model_key = f"{provider}/{model_id}"
    ledger = parse_pi_json_ledger(stdout or "", price_sheet, model_key=model_key)
    post_snap = capture_workspace_snapshot(workspace, label="final")
    return (
        {
            "duration_sec": duration_sec,
            "returncode": rc,
            "timed_out": timed_out,
            "stderr_tail": (stderr or "")[-800:],
            "ledger": ledger,
            "post_final_review_snapshot": post_snap,
        },
        stdout or "",
    )


def load_task(adapters_cache: dict[str, Any], ds_name: str, tid: str) -> tuple[Any, TaskInstance]:
    if ds_name not in adapters_cache:
        adapters_cache[ds_name] = (
            SWEBenchLiveAdapter(enable_live_test_bridge=True)
            if ds_name == "swebench_live"
            else get_adapter(ds_name)
        )
    ad = adapters_cache[ds_name]
    tasks = ad.load_tasks(preset="full", task_ids=[tid])
    if not tasks:
        raise RuntimeError(f"Could not load task '{tid}' from dataset '{ds_name}'")
    task = tasks[0]
    if ds_name == "swebench_live" and "live-test-exec" not in task.prompt:
        task = TaskInstance(
            task_id=task.task_id,
            dataset=task.dataset,
            tier=task.tier,
            category=task.category,
            title=task.title,
            prompt=task.prompt + LIVE_TEST_BRIDGE_NOTE,
            verify_cmd=task.verify_cmd,
            timeout_sec=task.timeout_sec,
            language=task.language,
            metadata=task.metadata,
        )
    return ad, task


def write_exp7_outputs(out_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    seen_arms = [a for a in ("pi-lean-v1.2-gpt62-solo", "pi-lean-v1.2-warm-handoff") if any(r["arm"] == a for r in records)]
    summary = summarize_results(records, arm_order=seen_arms, baseline_arm=seen_arms[0] if seen_arms else None)
    md = render_suite_report(summary, records, title="실험 7 (2단계): 프론티어 GPT-6.2 × pi-lean v1.2 Solo & Warm /handoff 승격 검증")
    lines = [
        "",
        "## 3. 과제별 상세 원장 (Part A Solo & Part B Warm /handoff)",
        "",
        "| 비교군 (`arm`) | 과제 (`short`) | 당락 | Frontier 비용 | 총합 비용(Flash+Handoff 포함) | 소요 시간 | 1턴 tok | 캐시 | 도구 호출 |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for r in records:
        lg = r["ledger"]
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        tot_e2e = float(r.get("e2e_cost_usd", lg["run_cost_usd"]))
        lines.append(
            f"| `{r['arm']}` | `{r['short']}` | {ok} | `${lg['run_cost_usd']:.4f}` | `${tot_e2e:.4f}` | "
            f"`{r['duration_sec']:.1f}s` | `{lg['first_turn_input_tokens']:,}` | `{lg['cache_hit_pct']:.1f}%` | `{lg['tool_counts']}` |"
        )
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(md + "\n".join(lines) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Step 2: Frontier GPT-6.2 × pi-lean v1.2 + Warm /handoff")
    parser.add_argument(
        "--out-dir",
        default=str(BENCH_DIR / "results/exp7-frontier-pi-lean-and-handoff-20261229"),
    )
    parser.add_argument("--workers", type=int, default=4, help="Parallel worker count (default 4)")
    parser.add_argument("--part", choices=("all", "a", "b"), default="all")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)

    adapters_cache: dict[str, Any] = {}
    schedule: list[tuple[str, Any, TaskInstance, str]] = []
    if args.part in ("all", "a"):
        for ds, tid, short in PART_A_TASKS:
            ad, t = load_task(adapters_cache, ds, tid)
            schedule.append(("pi-lean-v1.2-gpt62-solo", ad, t, short))
    if args.part in ("all", "b"):
        for ds, tid, short in PART_B_HANDOFF_TASKS:
            ad, t = load_task(adapters_cache, ds, tid)
            schedule.append(("pi-lean-v1.2-warm-handoff", ad, t, short))

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["task_id"]), str(r["arm"])) for r in records}
    write_lock = threading.Lock()
    docker_images_to_clean: set[str] = set()

    def _run_job(job: tuple[str, Any, TaskInstance, str]) -> None:
        arm_name, adapter, task, short = job
        with write_lock:
            if (task.task_id, arm_name) in done_keys:
                print(f"[SKIP] {short} / {arm_name} already recorded", flush=True)
                return

        print(f"[RUN] task={short} ({task.dataset}) arm={arm_name}", flush=True)
        t_wall0 = time.monotonic()
        stage1_meta: dict[str, Any] = {}
        e2e_cost = 0.0

        with tempfile.TemporaryDirectory(prefix=f"exp7-{short}-{arm_name[-4:]}-", dir=str(work_parent)) as tmp_run:
            run_root = Path(tmp_run)
            if arm_name == "pi-lean-v1.2-gpt62-solo":
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    exec_res = execute_pi_lean_on_task(
                        task=task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        provider="openai-codex",
                        model_id="gpt-6.2-sol",
                        thinking="medium",
                        vanilla=False,
                    )
                    verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
                    e2e_cost = float(exec_res["ledger"]["run_cost_usd"])
                finally:
                    ws.cleanup()
            else:
                # Stage 1: Flash attempt on clean workspace
                s1_root = run_root / "s1"
                s1_home = s1_root / "home"
                s1_home.mkdir(parents=True, exist_ok=True)
                ws1 = adapter.prepare_workspace(task, s1_root, s1_home)
                try:
                    s1_res, s1_stdout = execute_pi_custom_prompt(
                        task=task,
                        prompt_override=HEADLESS_PREFIX + task.prompt,
                        run_root=s1_root,
                        trial_home=s1_home,
                        workspace=ws1,
                        price_sheet=price_sheet,
                        provider="opencode-go",
                        model_id="deepseek-v4.1-flash",
                        thinking="high",
                    )
                    s1_snap = s1_res["post_final_review_snapshot"]
                    digest = extract_pi_conversation_digest(
                        s1_stdout, list(s1_snap.changed_files), s1_snap.patch_diff or ""
                    )
                    handoff_text, handoff_ledger = generate_pi_handoff_prompt(
                        run_root=s1_root,
                        trial_home=s1_home,
                        workspace=ws1,
                        task_prompt=task.prompt,
                        conversation_digest=digest,
                        price_sheet=price_sheet,
                    )
                finally:
                    ws1.cleanup()

                # Stage 2: Clean workspace reset + GPT-6.2-sol#medium with `/handoff` context
                s2_root = run_root / "s2"
                s2_home = s2_root / "home"
                s2_home.mkdir(parents=True, exist_ok=True)
                ws2 = adapter.prepare_workspace(task, s2_root, s2_home)
                try:
                    warm_prompt = (
                        f"{HEADLESS_PREFIX}"
                        f"[Handoff Context from Previous Fast-Model Attempt]\n"
                        f"{handoff_text}\n\n"
                        f"[Original Task Requirements]\n"
                        f"{task.prompt}"
                    )
                    exec_res, _ = execute_pi_custom_prompt(
                        task=task,
                        prompt_override=warm_prompt,
                        run_root=s2_root,
                        trial_home=s2_home,
                        workspace=ws2,
                        price_sheet=price_sheet,
                        provider="openai-codex",
                        model_id="gpt-6.2-sol",
                        thinking="medium",
                    )
                    verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
                finally:
                    ws2.cleanup()

                s1_cost = float(s1_res["ledger"]["run_cost_usd"])
                h_cost = float(handoff_ledger["run_cost_usd"])
                s2_cost = float(exec_res["ledger"]["run_cost_usd"])
                e2e_cost = round(s1_cost + h_cost + s2_cost, 6)
                stage1_meta = {
                    "flash_cost_usd": s1_cost,
                    "flash_duration_sec": s1_res["duration_sec"],
                    "handoff_cost_usd": h_cost,
                    "handoff_chars": len(handoff_text),
                    "handoff_preview": handoff_text[:600],
                }

        if task.dataset in ("swebench_live", "swebench_pro"):
            img = str(task.metadata.get("docker_image") or "")
            if img:
                with write_lock:
                    docker_images_to_clean.add(img)

        rec = {
            "status": "done",
            "rep": 1,
            "short": short,
            "task_id": task.task_id,
            "dataset": task.dataset,
            "arm": arm_name,
            "duration_sec": exec_res["duration_sec"],
            "wall_total_sec": round(time.monotonic() - t_wall0, 3),
            "returncode": exec_res["returncode"],
            "timed_out": exec_res["timed_out"],
            "changed_files": list(exec_res["post_final_review_snapshot"].changed_files),
            "e2e_cost_usd": e2e_cost,
            "stage1_meta": stage1_meta,
            "judge": verdict.to_dict(),
            "ledger": exec_res["ledger"],
        }
        with write_lock:
            merged_map = {(str(r["task_id"]), str(r["arm"])): r for r in records}
            merged_map[(task.task_id, arm_name)] = rec
            records.clear()
            records.extend(merged_map.values())
            done_keys.add((task.task_id, arm_name))
            write_exp7_outputs(out_dir, records)

        lg = rec["ledger"]
        print(
            f"  -> [{short} / {arm_name}] {'PASS' if verdict.passed else 'FAIL'} | dur={rec['duration_sec']:.1f}s | "
            f"frontier=${lg['run_cost_usd']:.4f} | e2e=${e2e_cost:.4f} | 1st_tok={lg['first_turn_input_tokens']} | "
            f"cache={lg['cache_hit_pct']:.1f}% | tools={lg['tool_counts']}",
            flush=True,
        )

    workers = max(1, min(len(schedule), int(args.workers or 1)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run_job, job) for job in schedule]
        for fut in as_completed(futs):
            fut.result()

    for img in sorted(docker_images_to_clean):
        subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)

    summary = write_exp7_outputs(out_dir, records)
    print("\n=== EXP 7 COMPLETE ===", flush=True)
    print((out_dir / "summary.md").read_text(encoding="utf-8"), flush=True)
    return 0 if summary.get("valid_runs", 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
