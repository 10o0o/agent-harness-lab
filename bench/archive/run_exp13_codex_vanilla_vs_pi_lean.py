#!/usr/bin/env python3
"""Exp 13: Stock `Codex CLI Vanilla (0.180.0)` vs `pi-lean v1.4` (`GPT-6.2 medium`) Head-to-Head.

Runs stock out-of-the-box `codex exec` (`--ignore-user-config --ignore-rules --web-search disabled
--model gpt-6.2-sol --effort medium`) inside the exact same `bwrap` cleanroom across BOTH sets:
  - Set A (4 matched Frontier tasks from `exp7`/`exp8`):
      `live-authlib-802`, `live-a2a-443`, `tb-cython`, `gh-ralph`
      (3-way comparison vs `pi-lean v1.4` and `OpenCode frontier-S0`).
  - Set B (3 `Senior SWE-bench` Py/TS/Go production tasks from `exp12`):
      `better-auth-fix-api-key-run`, `prefect-fix-task-run-recorder`, `gitea-fix-diff-highlight-overlap`
      (1:1 comparison vs `pi-lean v1.4`).

Strict disk-safety protocol: checks `>= 25 GB` free on `/` and `>= 4 GB` on `/tmp` before every task,
caps Docker concurrency, and immediately calls `docker rmi -f` + build-cache prune after each task.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import shutil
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
from core.cleanroom_net import ANTI_CHEAT_GIT_ENV, bwrap_anti_cheat_args
from core.ledger import load_price_sheet
from core.models import TaskInstance, WorkspaceHandle
from core.snapshots import capture_workspace_snapshot
from core.verdict import render_suite_report, summarize_results
from run_exp7_frontier_pi_lean import load_task
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_opencode_vs_pi_lean import (
    BASE_PATH,
    HEADLESS_PREFIX,
    HOST_CACHE,
    HOST_HOME,
    _hide_path,
    _write_cleanroom_shims,
    compute_price_usd,
)

CODEX_BIN = Path(shutil.which("codex") or "/usr/local/bin/codex")
CODEX_HOST_AUTH = HOST_HOME / ".codex/auth.json"
MODEL_ID = "gpt-6.2-sol"
MODEL_KEY = "openai-codex/gpt-6.2-sol"

SET_A_TASKS: tuple[tuple[str, str, str], ...] = (
    ("swebench_live", "authlib__authlib-802", "live-authlib-802"),
    ("swebench_live", "a2aproject__a2a-python-443", "live-a2a-443"),
    ("tbench", "build-cython-ext", "tb-cython"),
    ("git_history", "large-ralph-ignored-exclude", "gh-ralph"),
)

SET_B_IDS: tuple[str, ...] = (
    "better-auth-fix-api-key-run",
    "prefect-fix-task-run-recorder",
    "gitea-fix-diff-highlight-overlap",
)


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
                # OpenAI Responses API `input_tokens` includes `cached_input_tokens`, and `output_tokens` includes `reasoning_output_tokens`.
                uncached_in = max(0, raw_in - cr)
                non_reas_out = max(0, raw_out - reas) if raw_out >= reas else raw_out
                agg["input"] += uncached_in
                agg["cache_read"] += cr
                agg["cache_write"] += cw
                agg["output"] += non_reas_out
                agg["reasoning"] += reas

    # Inspect persisted Codex session JSONL (if present inside trial_home) for exact per-step peak context,
    # 1st-turn prefill, step count, and timeout-safe fallback usage when `turn.completed` never arrived.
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
        "USER": os.environ.get("USER", "jake"),
        "LOGNAME": os.environ.get("LOGNAME", os.environ.get("USER", "jake")),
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


def execute_codex_on_task(
    *,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
    timeout_override: int | None = None,
) -> dict[str, Any]:
    prompt = HEADLESS_PREFIX + task.prompt
    cmd, env = build_codex_cleanroom_command_and_env(
        run_root=run_root,
        trial_home=trial_home,
        workspace=workspace,
        prompt=prompt,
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
    timeout_sec = timeout_override or task.timeout_sec
    try:
        stdout, stderr = proc.communicate(timeout=timeout_sec)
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
    ledger = parse_codex_json_ledger(
        stdout or "",
        price_sheet,
        model_key=MODEL_KEY,
        session_dir=trial_home / ".codex/sessions",
    )
    snap = capture_workspace_snapshot(workspace, label="final")
    return {
        "duration_sec": duration_sec,
        "returncode": int(rc) if rc is not None else 1,
        "timed_out": timed_out,
        "stderr_tail": (stderr or "")[-800:],
        "ledger": ledger,
        "post_final_review_snapshot": snap,
    }


def write_exp13_outputs(out_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    records.sort(key=lambda r: (r["set_name"], r["short"]))
    (out_dir / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = summarize_results(records, arm_order=["codex-cli-vanilla"], baseline_arm="codex-cli-vanilla")
    md = render_suite_report(summary, records, title="실험 13: 순정 `Codex CLI Vanilla (0.180.0)` (`GPT-6.2 medium`) 7과제 실측")
    lines = [
        "",
        "## 상세 원장 (`codex-cli-vanilla`, `gpt-6.2-sol` / `medium`)",
        "",
        "| 세트 | 과제 (`short`) | 당락 | 세부 통과 | 비용 | 시간 | 1턴 tok | 피크 컨텍스트 | 캐시 | 스텝 | 도구 호출 |",
        "| :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for r in records:
        lg = r["ledger"]
        det = r["judge"].get("details") or {}
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        if r["dataset"] == "senior_swebench":
            prog = f"verify={det.get('tests_passed', 0)}/{det.get('tests_total', 0)}"
        elif r["dataset"] == "swebench_live":
            prog = f"f2p={det.get('fail_to_pass_passed', 0)}/{det.get('fail_to_pass_count', 0)}, p2p={det.get('pass_to_pass_passed', 0)}/{det.get('targeted_p2p_count', 0)}"
        else:
            prog = "PASS" if r["judge"]["passed"] else "FAIL"
        lines.append(
            f"| `{r['set_name']}` | `{r['short']}` | {ok} | `{prog}` | `${lg['run_cost_usd']:.4f}` | "
            f"`{r['duration_sec']:.1f}s` | `{lg['first_turn_input_tokens']:,}` | `{lg['parent_max_context_tokens']:,}` | "
            f"`{lg['cache_hit_pct']:.1f}%` | `{lg['parent_steps']}` | `{lg['tool_counts']}` |"
        )
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(md + "\n".join(lines) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 13: Stock Codex CLI Vanilla (GPT-6.2 medium) across Set A + Set B")
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp13-codex-vanilla-vs-pi-lean-20261229"))
    parser.add_argument("--sets", default="a,b", help="Comma-separated sets: a,b")
    parser.add_argument("--workers", type=int, default=2, help="Max concurrent tasks (default 2 for disk safety)")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    sets = [s.strip().lower() for s in args.sets.split(",") if s.strip()]
    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    adapters_cache: dict[str, Any] = {}

    jobs: list[tuple[str, Any, TaskInstance, str, int | None]] = []
    if "a" in sets:
        for ds, tid, short in SET_A_TASKS:
            ad, t = load_task(adapters_cache, ds, tid)
            jobs.append(("set_a_frontier4", ad, t, short, 720))
    if "b" in sets:
        ad_ssb = SeniorSweBenchAdapter()
        by_id = {t.task_id: t for t in ad_ssb.load_tasks(preset="quick")}
        for tid in SET_B_IDS:
            if tid in by_id:
                jobs.append(("set_b_senior3", ad_ssb, by_id[tid], tid, 720))

    res_file = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(res_file.read_text(encoding="utf-8")) if res_file.is_file() else []
    done_keys = {(str(r["task_id"]), str(r["arm"])) for r in records}
    write_lock = threading.Lock()
    docker_lock = threading.Lock()

    def _run(job: tuple[str, Any, TaskInstance, str, int | None]) -> None:
        set_name, adapter, task, short, timeout_ov = job
        arm = "codex-cli-vanilla"
        with write_lock:
            if (task.task_id, arm) in done_keys:
                print(f"[SKIP] {short} / {arm} already recorded", flush=True)
                return

        root_gb, tmp_gb = check_disk_headroom()
        print(f"[RUN] set={set_name} task={short} arm={arm} (disk: /={root_gb}GB, /tmp={tmp_gb}GB)", flush=True)
        t0 = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(prefix=f"exp13-{short[:12]}-", dir=str(work_parent)) as tmp_run:
                run_root = Path(tmp_run)
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    exec_res = execute_codex_on_task(
                        task=task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        timeout_override=timeout_ov,
                    )
                    verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
                finally:
                    ws.cleanup()

            patch_dir = out_dir / "patches"
            patch_dir.mkdir(parents=True, exist_ok=True)
            (patch_dir / f"{short}__codex-cli-vanilla.patch").write_text(
                exec_res["post_final_review_snapshot"].patch_diff or "",
                encoding="utf-8",
            )
        finally:
            with docker_lock:
                if hasattr(adapter, "cleanup_image"):
                    adapter.cleanup_image(task)
                elif task.dataset in ("swebench_live", "swebench_pro"):
                    img = str(task.metadata.get("docker_image") or "")
                    if img:
                        subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)
            r_after, t_after = check_disk_headroom(min_root_gb=5.0, min_tmp_gb=1.0)
            print(f"[CLEAN] {short} done (disk: /={r_after}GB, /tmp={t_after}GB)", flush=True)

        rec = {
            "status": "done",
            "rep": 1,
            "set_name": set_name,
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
        }
        with write_lock:
            merged = {(str(r["task_id"]), str(r["arm"])): r for r in records}
            merged[(task.task_id, arm)] = rec
            records.clear()
            records.extend(merged.values())
            done_keys.add((task.task_id, arm))
            write_exp13_outputs(out_dir, records)

        lg = rec["ledger"]
        det = verdict.details or {}
        prog = (
            f"verify={det.get('tests_passed', 0)}/{det.get('tests_total', 0)}"
            if task.dataset == "senior_swebench"
            else (
                f"f2p={det.get('fail_to_pass_passed', 0)}/{det.get('fail_to_pass_count', 0)}, p2p={det.get('pass_to_pass_passed', 0)}/{det.get('targeted_p2p_count', 0)}"
                if task.dataset == "swebench_live"
                else ("PASS" if verdict.passed else "FAIL")
            )
        )
        print(
            f"  -> [{set_name} / {short} / {arm}] {'PASS' if verdict.passed else 'FAIL'} ({prog}) | "
            f"dur={rec['duration_sec']:.1f}s | cost=${lg['run_cost_usd']:.4f} | 1st={lg['first_turn_input_tokens']} | "
            f"peak={lg['parent_max_context_tokens']} | cache={lg['cache_hit_pct']:.1f}% | steps={lg['parent_steps']} | tools={lg['tool_counts']}",
            flush=True,
        )

    workers = max(1, min(len(jobs), int(args.workers or 2)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run, j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()

    summary = write_exp13_outputs(out_dir, records)
    print("\n=== EXP 13 (CODEX CLI VANILLA) COMPLETE ===", flush=True)
    print((out_dir / "summary.md").read_text(encoding="utf-8"), flush=True)
    return 0 if summary.get("valid_runs", 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
