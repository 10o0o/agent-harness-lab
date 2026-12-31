#!/usr/bin/env python3
"""Head-to-Head Cleanroom Benchmark: `opencode-ultra-thin` vs `pi-lean-v1` (Matched 8 Live Tasks).

Guarantees 100% apples-to-apples fairness:
  1. Identical model & reasoning effort (`opencode-go/deepseek-v4.1-flash` @ `high`).
  2. Identical `bwrap` cleanroom isolation (read-only `/`, hidden host `$HOME` configs,
     blocked external web CLIs `curl`/`wget`/`gh`/`agy`, identical live test socket bridges).
  3. Identical `bench/price_sheet.json` billing math (`Pi` `usage.output` already includes
     `reasoning_tokens`, normalized to `non_reasoning_output + reasoning` so token totals
     and USD costs match OpenCode's `session_v2` accounting to 6 decimal places).
  4. Task-major Latin-Square interleaving + immediate workspace/container/image cleanup.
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
REPO_ROOT = BENCH_DIR.parent
for _p in (str(ARCHIVE_DIR), str(BENCH_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from adapters import get_adapter
from adapters.base import BENCH_CACHE_ROOT
from adapters.swebench_live import SWEBenchLiveAdapter
from core.ledger import _is_test_or_verify_shell, detect_quota_error, load_price_sheet
from core.models import ArmConfig, ArmOverrides, QuotaExhaustedError, TaskInstance, WorkspaceHandle, load_model_profiles
from core.overrides import BASE_PATH, HOST_CACHE, HOST_HOME, _hide_path, _write_cleanroom_shims, prepare_isolated_home
from core.pipeline import HEADLESS_PREFIX, execute_arm_on_task
from core.snapshots import capture_workspace_snapshot
from core.verdict import render_suite_report, summarize_results

DOTFILES_REPO = Path(os.environ.get("BENCH_DOTFILES_REPO", Path.home() / "workspace/config/dotfiles"))
PI_BIN = Path(shutil.which("pi") or (HOST_HOME / ".local/bin/pi"))
PI_HOST_AUTH = HOST_HOME / ".pi/agent/auth.json"
PI_LEAN_SRC = REPO_ROOT / "prototypes/pi-lean"

# Exact 8 live-execution multi-file / large-repo tasks from Experiment 2
MATCHED_8_TASKS: tuple[tuple[str, str, str], ...] = (
    ("cleanroom", "t2-three-module-ops-pack", "cr-ops-pack"),
    ("cleanroom", "t3-outbox-lease-fencing-dlq", "cr-outbox-dlq"),
    ("git_history", "large-plugin-dir-packaging", "gh-plugin"),
    ("git_history", "large-ralph-ignored-exclude", "gh-ralph"),
    ("tbench", "chess-best-move", "tb-chess"),
    ("tbench", "build-cython-ext", "tb-cython"),
    ("swebench_live", "a2aproject__a2a-python-443", "live-a2a-443"),
    ("swebench_live", "authlib__authlib-802", "live-authlib-802"),
)

LIVE_TEST_BRIDGE_NOTE = (
    "\n\n[실행 검증 환경 안내] `live-test-exec \"pytest -q --tb=short <경로>\"` 명령으로 "
    "컨테이너 내부 실제 테스트 스위트를 즉시 실행해 수정 사항을 검증할 수 있다.\n"
)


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
    """Parse `pi --mode json` JSONL stream into a `verdict.py`-compatible ledger dict."""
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

            # In `@earendil-works/pi-ai`, `usage.output` (`completion_tokens`) already includes `reasoning`.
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
            text_blob = "\n".join(
                str(c.get("text") or "") for c in content if isinstance(c, dict)
            )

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


def build_pi_cleanroom_command_and_env(
    *,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    provider: str,
    model_id: str,
    thinking: str,
    prompt: str,
    vanilla: bool = False,
    extra_env: dict[str, str] | None = None,
    enable_codemode: bool = False,
    codemode_mode: str | None = None,
    mcp_servers: dict[str, Any] | None = None,
    session_args: list[str] | None = None,
    read_only_plan: bool = False,
    transport: str | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Provision isolated `trial_home` and `bwrap` command for `pi-lean` or stock `pi-vanilla`."""
    pi_agent_dir = trial_home / ".pi/agent"
    pi_agent_dir.mkdir(parents=True, exist_ok=True)
    for sub in (".local/share", ".local/state", ".cache"):
        (trial_home / sub).mkdir(parents=True, exist_ok=True)

    _write_cleanroom_shims(trial_home, block_web_cli=True)

    staged_ext_dir = pi_agent_dir / "pi-lean"
    use_mcp = bool(mcp_servers)
    if not vanilla:
        # Stage `prototypes/pi-lean` inside `trial_home` because `HOST_HOME/workspace` is hidden in cleanroom bwrap.
        if staged_ext_dir.exists():
            shutil.rmtree(staged_ext_dir)
        shutil.copytree(PI_LEAN_SRC, staged_ext_dir)
        default_tools = ["read", "grep"] if read_only_plan else ["read", "bash", "grep", "apply_patch"]
        if enable_codemode and not read_only_plan:
            default_tools.append("codemode")
        settings_obj: dict[str, Any] = {
            "defaultProvider": provider,
            "defaultModel": model_id,
            "defaultThinkingLevel": thinking,
            "defaultTools": default_tools,
            "defaultProjectTrust": "always",
        }
        if not use_mcp:
            settings_obj["extensions"] = ["-builtin:mcp"]
        if enable_codemode and codemode_mode in ("on", "only"):
            settings_obj["codemode"] = {"mode": codemode_mode}
    else:
        settings_obj = {
            "defaultProvider": provider,
            "defaultModel": model_id,
            "defaultThinkingLevel": thinking,
            "defaultProjectTrust": "always",
        }
    if transport is not None:
        settings_obj["transport"] = transport
    (pi_agent_dir / "settings.json").write_text(json.dumps(settings_obj, indent=2) + "\n", encoding="utf-8")
    if use_mcp:
        (pi_agent_dir / "mcp.json").write_text(
            json.dumps({"mcpServers": mcp_servers}, indent=2) + "\n",
            encoding="utf-8",
        )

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

    if PI_HOST_AUTH.is_file():
        mount_auth = pi_agent_dir / "auth.json"
        mount_auth.touch()
        args += ["--bind", str(PI_HOST_AUTH), str(mount_auth)]

    for src_p, dst_p, writable in (workspace.extra_binds or []):
        if src_p.exists():
            args += ["--bind" if writable else "--ro-bind", str(src_p), str(dst_p)]

    env = {
        "PATH": os.pathsep.join([str(trial_home / ".local/bin"), str(PI_BIN.parent), BASE_PATH]),
        "HOME": str(trial_home),
        "PI_CODING_AGENT_DIR": str(pi_agent_dir),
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
    }
    if workspace.extra_env:
        env.update(workspace.extra_env)
    if extra_env:
        env.update(extra_env)

    if vanilla:
        pi_cmd = [
            str(PI_BIN),
            "--mode",
            "json",
            "--no-session",
            "--agent-dir",
            str(pi_agent_dir),
            "--provider",
            provider,
            "--model",
            model_id,
            "--thinking",
            thinking,
            "--no-mcp",
            "-ne",
            prompt,
        ]
    else:
        sess_flags = list(session_args) if session_args else ["--no-session"]
        pi_cmd = [
            str(PI_BIN),
            "--mode",
            "json",
            *sess_flags,
            "--agent-dir",
            str(pi_agent_dir),
            "--provider",
            provider,
            "--model",
            model_id,
            "--thinking",
            thinking,
            "-ne",
        ]
        if read_only_plan:
            pi_cmd += ["--tools", "read,grep"]
        if not use_mcp:
            pi_cmd.append("--no-mcp")
        if enable_codemode and not read_only_plan:
            pi_cmd += ["-e", "builtin:codemode"]
        if use_mcp:
            pi_cmd += ["-e", "builtin:mcp"]
        pi_cmd += ["-e", str(staged_ext_dir / "index.ts"), prompt]
    return args + pi_cmd, env


def execute_pi_lean_on_task(
    *,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
    provider: str = "opencode-go",
    model_id: str = "deepseek-v4.1-flash",
    thinking: str = "high",
    vanilla: bool = False,
    extra_env: dict[str, str] | None = None,
    enable_codemode: bool = False,
    codemode_mode: str | None = None,
    mcp_servers: dict[str, Any] | None = None,
    session_args: list[str] | None = None,
    read_only_plan: bool = False,
) -> dict[str, Any]:
    prompt = HEADLESS_PREFIX + task.prompt
    cmd, env = build_pi_cleanroom_command_and_env(
        run_root=run_root,
        trial_home=trial_home,
        workspace=workspace,
        provider=provider,
        model_id=model_id,
        thinking=thinking,
        prompt=prompt,
        vanilla=vanilla,
        extra_env=extra_env,
        enable_codemode=enable_codemode,
        codemode_mode=codemode_mode,
        mcp_servers=mcp_servers,
        session_args=session_args,
        read_only_plan=read_only_plan,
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

    model_key = f"{provider}/{model_id}"
    ledger = parse_pi_json_ledger(stdout or "", price_sheet, model_key=model_key)
    post_snap = capture_workspace_snapshot(workspace, label="final")
    return {
        "duration_sec": duration_sec,
        "returncode": rc,
        "timed_out": timed_out,
        "stderr_tail": (stderr or "")[-800:],
        "ledger": ledger,
        "pre_final_review_snapshot": None,
        "post_final_review_snapshot": post_snap,
    }


def load_matched_8_tasks() -> list[tuple[Any, TaskInstance, str]]:
    loaded: list[tuple[Any, TaskInstance, str]] = []
    adapters_cache: dict[str, Any] = {}
    for ds_name, tid, short in MATCHED_8_TASKS:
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
        loaded.append((ad, task, short))
    return loaded


def write_head_to_head_outputs(out_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    seen_arms: list[str] = []
    for pref in ("opencode-ultra-thin", "pi-vanilla", "pi-lean-v1", "pi-lean-v1.1", "pi-lean-v1.2"):
        if any(r.get("arm") == pref for r in records):
            seen_arms.append(pref)
    for r in records:
        a = str(r.get("arm", ""))
        if a and a not in seen_arms:
            seen_arms.append(a)
    base_arm = "opencode-ultra-thin" if "opencode-ultra-thin" in seen_arms else (seen_arms[0] if seen_arms else None)
    title = "OpenCode Ultra-Thin vs pi-lean 동일 과제 클린룸 실측"
    summary = summarize_results(records, arm_order=seen_arms, baseline_arm=base_arm)

    md = render_suite_report(summary, records, title=title)
    header_cols = " | ".join(f"`{a}` (당락 · 비용 · 시간 · 1턴 tok · 캐시)" for a in seen_arms)
    sep_cols = " | ".join(":---" for _ in seen_arms)
    extra_lines = [
        "",
        "## 3. 1턴 초기 프롬프트 토큰 · 캐시 히트율 · 과제별 1:1 대조",
        "",
        f"| 과제 (`short`) | 데이터셋 | {header_cols} |",
        f"| :--- | :--- | {sep_cols} |",
    ]
    by_key = {(r["short"], r["arm"]): r for r in records}

    def _fmt(rec: dict[str, Any] | None) -> str:
        if not rec:
            return "*(미실행)*"
        ok = "**PASS**" if rec["judge"]["passed"] else "FAIL"
        lg = rec["ledger"]
        return (
            f"{ok} · `${lg['run_cost_usd']:.4f}` · `{rec['duration_sec']:.1f}s` · "
            f"1st `{lg['first_turn_input_tokens']:,}` tok · cache `{lg['cache_hit_pct']:.1f}%`"
        )

    present_shorts = {r["short"] for r in records}
    for ds_name, _tid, short in MATCHED_8_TASKS:
        if short not in present_shorts:
            continue
        row_cells = " | ".join(_fmt(by_key.get((short, a))) for a in seen_arms)
        extra_lines.append(f"| `{short}` | `{ds_name}` | {row_cells} |")

    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(md + "\n".join(extra_lines) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Head-to-head: OpenCode Ultra-Thin vs pi-lean v1")
    parser.add_argument(
        "--out-dir",
        default=str(BENCH_DIR / "results/exp6-opencode-ultrathin-vs-pi-lean-20261229"),
        help="Output results directory",
    )
    parser.add_argument("--limit", type=int, default=None, help="Optional task count cap for smoke runs")
    parser.add_argument("--shorts", default=None, help="Comma-separated short task names (e.g. gh-ralph,tb-chess,live-a2a-443)")
    parser.add_argument("--only-arm", default=None, help="Optional single arm name to run (e.g. pi-lean-v1.1)")
    parser.add_argument("--workers", type=int, default=1, help="Number of tasks to execute in parallel (default 1)")
    parser.add_argument("--dry-run", action="store_true", help="Print schedule and exit")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    items = load_matched_8_tasks()
    if args.shorts:
        wanted_shorts = {s.strip() for s in args.shorts.split(",") if s.strip()}
        items = [it for it in items if it[2] in wanted_shorts]
    if args.limit:
        items = items[: args.limit]

    oc_arm = ArmConfig(
        name="opencode-ultra-thin",
        description="OpenCode Ultra-Thin (09번 확정: AGENTS.md + fatal-edit-lint, 스킬·서브에이전트·hint·stuck 제거)",
        execution_mode="single",
        agent="build",
        model_ref="opencode-go/deepseek-v4.1-flash#high",
        overrides=ArmOverrides(
            mode="harness",
            source="WORKTREE",
            brake_agents=(),
            allow_explore=False,
            allow_general=False,
            delegation_hint=False,
            edit_lint=True,
            stuck_detector=False,
            preserve_runtime_limits=True,
            include_instructions=True,
            include_skills=False,
            include_subagent_schemas=False,
            allow_web=False,
        ),
        is_baseline=True,
    )

    if args.dry_run:
        print(f"=== DRY RUN: {len(items)} tasks × 2 arms = {len(items) * 2} trials ===")
        for i, (ad, t, short) in enumerate(items, start=1):
            order = ["opencode-ultra-thin", "pi-lean-v1"] if i % 2 == 1 else ["pi-lean-v1", "opencode-ultra-thin"]
            print(f"  [{i}/{len(items)}] {short:18s} ({ad.name:13s}) -> {order[0]} then {order[1]}")
        return 0

    profile = load_model_profiles()["openai-go"]
    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    staging_cache = BENCH_CACHE_ROOT / "staging"
    work_parent.mkdir(parents=True, exist_ok=True)
    staging_cache.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    done_keys: set[tuple[str, str]] = set()
    res_file = out_dir / "results.json"
    if res_file.is_file():
        records = json.loads(res_file.read_text(encoding="utf-8"))
        done_keys = {(str(r["task_id"]), str(r["arm"])) for r in records}

    write_lock = threading.Lock()

    def _run_task_item(idx_item: tuple[int, tuple[Any, TaskInstance, str]]) -> None:
        idx, (adapter, task, short) = idx_item
        if args.only_arm:
            arm_names = [args.only_arm]
        else:
            arm_names = ["opencode-ultra-thin", "pi-lean-v1"] if idx % 2 == 1 else ["pi-lean-v1", "opencode-ultra-thin"]
        for arm_name in arm_names:
            with write_lock:
                if (task.task_id, arm_name) in done_keys:
                    print(f"[SKIP] {short} / {arm_name} already recorded", flush=True)
                    continue

            print(f"[RUN] task={short} ({task.dataset}) arm={arm_name}", flush=True)
            t_wall0 = time.monotonic()
            with tempfile.TemporaryDirectory(prefix=f"h2h-{short}-{arm_name[:2]}-", dir=str(work_parent)) as tmp_run:
                run_root = Path(tmp_run)
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                if arm_name == "opencode-ultra-thin":
                    with write_lock:
                        prepare_isolated_home(oc_arm, profile, trial_home, DOTFILES_REPO, staging_cache)

                ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    if arm_name == "opencode-ultra-thin":
                        exec_res = execute_arm_on_task(
                            arm=oc_arm,
                            profile=profile,
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                        )
                    else:
                        exec_res = execute_pi_lean_on_task(
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            vanilla=(arm_name == "pi-vanilla"),
                        )
                    verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
                finally:
                    ws.cleanup()

            wall_total = round(time.monotonic() - t_wall0, 3)
            rec = {
                "status": "done",
                "rep": 1,
                "short": short,
                "task_id": task.task_id,
                "dataset": task.dataset,
                "arm": arm_name,
                "duration_sec": exec_res["duration_sec"],
                "wall_total_sec": wall_total,
                "returncode": exec_res["returncode"],
                "timed_out": exec_res["timed_out"],
                "changed_files": list(exec_res["post_final_review_snapshot"].changed_files),
                "judge": verdict.to_dict(),
                "ledger": exec_res["ledger"],
            }
            with write_lock:
                if res_file.is_file():
                    disk_recs = json.loads(res_file.read_text(encoding="utf-8"))
                    merged_map = {(str(r["task_id"]), str(r["arm"])): r for r in disk_recs}
                else:
                    merged_map = {}
                for r in records:
                    merged_map[(str(r["task_id"]), str(r["arm"]))] = r
                merged_map[(task.task_id, arm_name)] = rec
                records.clear()
                records.extend(merged_map.values())
                done_keys.add((task.task_id, arm_name))
                write_head_to_head_outputs(out_dir, records)

            lg = rec["ledger"]
            print(
                f"  -> [{short} / {arm_name}] {'PASS' if verdict.passed else 'FAIL'} | dur={rec['duration_sec']:.1f}s | "
                f"cost=${lg['run_cost_usd']:.4f} | 1st_tok={lg['first_turn_input_tokens']} | "
                f"cache={lg['cache_hit_pct']:.1f}% | steps={lg['total_tree_steps']} | tools={lg['tool_counts']}",
                flush=True,
            )

        if task.dataset == "swebench_live":
            img = str(task.metadata.get("docker_image") or "")
            if img:
                subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)

    workers = max(1, min(len(items), int(args.workers or 1)))
    if workers == 1:
        for pair in enumerate(items, start=1):
            _run_task_item(pair)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(_run_task_item, pair) for pair in enumerate(items, start=1)]
            for fut in as_completed(futs):
                fut.result()

    summary = write_head_to_head_outputs(out_dir, records)
    print("\n=== HEAD-TO-HEAD COMPLETE ===", flush=True)
    print((out_dir / "summary.md").read_text(encoding="utf-8"), flush=True)
    return 0 if summary.get("valid_runs", 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
