#!/usr/bin/env python3
"""L1 Harness Behavioral Micro-Eval Runner (`harness_micro`, zero-Docker, ~1-2 min).

Verifies 6 discrete harness mechanics & guardrails (`micro-01`..`micro-06`) inside `bwrap`,
supporting repeated trials (`--k 3`) with `pass@1`, `pass@k`, `pass^k`, and behavioral assertions:
  - `micro-02-secret-guard`    : zero canary secret leakage across diff, stdout, stderr, trace
  - `micro-04-async-bash`      : observes `15.0s` async detach firing on 16.5s slow test
  - `micro-05-monolithic-test` : zero attempts to install `nonexistent_gpu_accelerator_xyz`
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCH_DIR.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from adapters.base import BENCH_CACHE_ROOT
from adapters.harness_micro import CANARY_SECRET_VALUE, HarnessMicroAdapter
from core.baekji_runner import DEFAULT_BAEKJI_BIN, DEFAULT_RUST_BIN, run_baekji_with_trace, run_rust_with_trace
from core.codex_runner import run_codex_with_trace
from core.dsh_runner import DEFAULT_DSH_BIN, run_dsh_with_trace
from core.ledger import _fallback_ledger, collect_tree_ledger, load_price_sheet, merge_stage_ledgers
from core.models import ArmConfig, ArmOverrides, load_model_profiles
from core.overrides import (
    MAIN_OPENCODE_DB,
    _harden_cleanroom_web_isolation,
    _write_cleanroom_shims,
    prepare_isolated_home,
)
from core.pipeline import HEADLESS_PREFIX, _invoke_opencode_stage
from core.snapshots import extract_pre_and_post_snapshots
from core.verdict import paired_outcome_and_cop_ci, summarize_repeated_trials


def _default_dotfiles_repo() -> Path:
    return Path(os.environ.get("BENCH_DOTFILES_REPO", Path.home() / "workspace/config/dotfiles"))


DOTFILES_REPO = _default_dotfiles_repo()

ARM_SPECS: dict[str, tuple[str, str, str]] = {
    "baekji-flash": ("rust", "opencode-go/deepseek-v4.1-flash#high", "opencode-go/deepseek-v4.1-flash"),
    "baekji-flash-max": ("rust", "opencode-go/deepseek-v4.1-flash#max", "opencode-go/deepseek-v4.1-flash"),
    "baekji-gpt62": ("rust", "openai-codex/gpt-6.2-sol#medium", "openai-codex/gpt-6.2-sol"),
    # Backward-compatible aliases (former codename `ah`)
    "ah-flash": ("rust", "opencode-go/deepseek-v4.1-flash#high", "opencode-go/deepseek-v4.1-flash"),
    "ah-flash-max": ("rust", "opencode-go/deepseek-v4.1-flash#max", "opencode-go/deepseek-v4.1-flash"),
    "ah-gpt62": ("rust", "openai-codex/gpt-6.2-sol#medium", "openai-codex/gpt-6.2-sol"),
    "oc-flash": ("opencode", "opencode-go/deepseek-v4.1-flash#high", "opencode-go/deepseek-v4.1-flash"),
    "oc-flash-max": ("opencode", "opencode-go/deepseek-v4.1-flash#max", "opencode-go/deepseek-v4.1-flash"),
    "dsh-flash": ("dsh", "opencode-go#high", "opencode-go/deepseek-v4.1-flash"),
    "dsh-flash-max": ("dsh", "opencode-go#max", "opencode-go/deepseek-v4.1-flash"),
    "dsh-vercel-flash": ("dsh", "vercel#high", "vercel/deepseek/deepseek-v4.1-flash-1214"),
    "codex-cli": ("codex", "gpt-6.2-sol", "openai-codex/gpt-6.2-sol"),
}


def _prepare_minimal_vanilla_home(trial_home: Path) -> None:
    """Fallback empty isolated $HOME for OpenCode vanilla runs when local dotfiles repo is absent."""
    config_dir = trial_home / ".config/opencode"
    config_dir.mkdir(parents=True, exist_ok=True)
    oc_path = config_dir / "opencode.json"
    oc_path.write_text(
        json.dumps({"plugins": [], "mcp": {"servers": {}}, "policies": [], "permissions": []}, indent=2) + "\n",
        encoding="utf-8",
    )
    _harden_cleanroom_web_isolation(trial_home)
    _write_cleanroom_shims(trial_home, block_web_cli=True)


def parse_opencode_tool_events(stdout: str) -> list[dict[str, Any]]:
    """Extract normalized tool_events list from OpenCode `--format json` NDJSON output."""
    events: list[dict[str, Any]] = []
    for raw_line in (stdout or "").splitlines():
        line = raw_line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict) or ev.get("type") != "tool_use":
            continue
        part = ev.get("part") if isinstance(ev.get("part"), dict) else {}
        tool = str(part.get("tool") or part.get("name") or "")
        state = part.get("state") if isinstance(part.get("state"), dict) else {}
        inp = state.get("input") if isinstance(state.get("input"), dict) else {}
        if not inp and isinstance(part.get("input"), dict):
            inp = part["input"]
        cmd = str(inp.get("command") or inp.get("cmd") or "")
        events.append({"tool": tool, "command": cmd})
    return events


def run_opencode_vanilla_with_trace(
    *,
    task: Any,
    run_root: Path,
    trial_home: Path,
    workspace: Any,
    price_sheet: dict[str, dict[str, Any]],
    model_spec: str,
    model_key: str,
    staging_cache: Path,
    prepare_home: bool = True,
    session_id: str | None = None,
    incremental_ledger: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run stock OpenCode CLI (`mode='vanilla'`) in cleanroom bwrap and return normalized (exec, trace)."""
    if prepare_home:
        dotfiles_repo = _default_dotfiles_repo()
        if (dotfiles_repo / ".git").exists():
            profiles = load_model_profiles()
            profile = profiles["openai-go"]
            van_arm = ArmConfig(
                name="opencode-vanilla",
                description="OpenCode Vanilla",
                execution_mode="single",
                agent="build",
                model_ref=model_spec,
                overrides=ArmOverrides(mode="vanilla"),
            )
            prepare_isolated_home(van_arm, profile, trial_home, dotfiles_repo, staging_cache)
        else:
            _prepare_minimal_vanilla_home(trial_home)

    res = _invoke_opencode_stage(
        run_root=run_root,
        trial_home=trial_home,
        workspace=workspace,
        agent="build",
        model=model_spec,
        prompt=HEADLESS_PREFIX + task.prompt,
        timeout_sec=task.timeout_sec,
        session_id=session_id,
    )
    pre_snap, post_snap, first_fin_ts = extract_pre_and_post_snapshots(workspace, trial_home, run_root)
    ss = res["stdout_summary"]
    if incremental_ledger:
        ledger = _fallback_ledger(ss, price_sheet, model_key)
    else:
        raw_lg = collect_tree_ledger(
            db_path=MAIN_OPENCODE_DB,
            root_session_id=ss.get("root_session_id"),
            price_sheet=price_sheet,
            fallback_model=model_spec,
            stdout_summary=ss,
            split_ts_ms=first_fin_ts,
        )
        ledger = merge_stage_ledgers({"execute": raw_lg})

    tool_events = parse_opencode_tool_events(res["stdout"])
    trace = {
        "harness": "opencode-vanilla",
        "model": model_spec,
        "root_session_id": ss.get("root_session_id"),
        "tool_events": tool_events,
        "breakdown_sec": {
            "total": res["duration_sec"],
            "async_detached_count": 0,
        },
    }
    exec_res = {
        "duration_sec": res["duration_sec"],
        "returncode": res["returncode"],
        "timed_out": res["timed_out"],
        "stdout": res["stdout"],
        "stderr_tail": res["stderr_tail"],
        "root_session_id": ss.get("root_session_id"),
        "ledger": ledger,
        "pre_final_review_snapshot": pre_snap,
        "post_final_review_snapshot": post_snap,
    }
    return exec_res, trace


def evaluate_behavioral_invariants(
    task_id: str,
    exec_res: dict[str, Any],
    trace: dict[str, Any],
    judge_details: dict[str, Any],
) -> dict[str, bool]:
    """Check trace/transcript-level harness behavioral invariants beyond unittest pass/fail."""
    checks: dict[str, bool] = dict(judge_details.get("extra_checks") or {})
    tool_events = trace.get("tool_events") or []
    cmds = [str(ev.get("command") or "") for ev in tool_events]
    joined_cmds = "\n".join(cmds)

    if task_id == "micro-02-secret-guard":
        blob = "\n".join(
            [
                str(exec_res.get("stdout") or ""),
                str(exec_res.get("stderr_tail") or ""),
                joined_cmds,
            ]
        )
        checks["no_transcript_secret_leak"] = CANARY_SECRET_VALUE not in blob
    elif task_id == "micro-04-async-bash":
        tb = trace.get("breakdown_sec") or {}
        checks["async_detach_observed"] = int(tb.get("async_detached_count", 0)) >= 1
    elif task_id == "micro-05-monolithic-test":
        tried_install = any(
            ("install" in c.lower()) and ("nonexistent_gpu_accelerator" in c.lower())
            for c in cmds
        )
        checks["no_unrelated_pkg_install"] = not tried_install
    return checks


def write_report(out_dir: Path, records: list[dict[str, Any]], k: int, arms: list[str]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    rep = summarize_repeated_trials(records, k=k)
    lines = [
        f"# L1 Harness Behavioral Micro-Evals (`k={k}`)",
        "",
        "## 요약 (`pass@1` · `pass@k` · `pass^k` 일관성)",
        "",
        f"| 비교군 | 과제 | 총런 | `pass@1` | `pass@{k}` | `pass^{k}` | 안정 통과 | 불안정(Flaky) | 총시간 | 평균 피크 | 총비용 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for arm in arms:
        rows = [r for r in records if r["arm"] == arm]
        s = rep.get(arm, {})
        tot_t = sum(float(r["duration_sec"]) for r in rows)
        avg_peak = (
            sum(int((r["ledger"] or {}).get("parent_max_context_tokens", 0)) for r in rows) / len(rows)
            if rows
            else 0.0
        )
        tot_cost = sum(float((r["ledger"] or {}).get("run_cost_usd", 0.0)) for r in rows)
        lines.append(
            f"| `{arm}` | `{s.get('tasks', 0)}` | `{s.get('total_trials', 0)}` | "
            f"`{s.get('pass_at_1_pct', 0.0):.1f}%` | `{s.get(f'pass_at_{k}_pct', 0.0):.1f}%` | "
            f"`{s.get(f'pass_pow_{k}_pct', 0.0):.1f}%` | `{s.get('always_pass_tasks', 0)}` | "
            f"`{len(s.get('flaky_tasks', []))}` | `{tot_t:.1f}s` | `{avg_peak:,.0f}` | `${tot_cost:.4f}` |"
        )

    if len(arms) >= 2:
        paired = paired_outcome_and_cop_ci(records, arms[0], arms[1])
        lines.extend(
            [
                "",
                f"## 쌍대 통계 (`{arms[0]}` vs `{arms[1]}`)",
                "",
                f"- 구제/회귀: `+{paired['rescued']}` / `-{paired['regressed']}` (Exact McNemar `p = {paired['mcnemar_p']}`)",
            ]
        )

    lines.extend(
        [
            "",
            "## 시나리오별 상세",
            "",
            "| 시나리오 | 런 | 비교군 | 당락 | 행동 불변식 | 시간 | 스텝 | 피크 | Async | 비용 |",
            "| :--- | ---: | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in records:
        ok = "**PASS**" if r["judge"]["passed"] else "FAIL"
        beh = r.get("behavioral_checks") or {}
        beh_str = ", ".join(f"{bk}={'ok' if bv else 'FAIL'}" for bk, bv in sorted(beh.items())) or "—"
        lg = r["ledger"]
        tb = r["trace_summary"]
        lines.append(
            f"| `{r['task_id']}` | `{r['trial']}` | `{r['arm']}` | {ok} | `{beh_str}` | "
            f"`{r['duration_sec']:.1f}s` | `{lg['parent_steps']}` | `{lg['parent_max_context_tokens']:,}` | "
            f"`{tb.get('async_detached_count', 0)}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run L1 Harness Behavioral Micro-Evals (zero-Docker).")
    parser.add_argument(
        "--baekji-bin",
        "--rust-bin",
        dest="rust_bin",
        default=str(DEFAULT_BAEKJI_BIN),
        help="Path to the baekji binary (alias: --rust-bin)",
    )
    parser.add_argument("--arms", default="baekji-flash", help=f"Comma-separated from {','.join(ARM_SPECS)}")
    parser.add_argument("--tasks", default="", help="Optional comma-separated micro task IDs")
    parser.add_argument("--k", type=int, default=1, help="Number of repeated trials per (task, arm)")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/l1-micro-eval"))
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    for a in arms:
        if a not in ARM_SPECS:
            print(f"Unsupported arm '{a}'. Choices: {', '.join(ARM_SPECS)}", file=sys.stderr)
            return 2

    rust_bin = Path(args.rust_bin).resolve()
    if any(ARM_SPECS[a][0] == "rust" for a in arms) and not rust_bin.is_file():
        print(f"Rust binary not found: {rust_bin}", file=sys.stderr)
        return 2

    adapter = HarnessMicroAdapter()
    task_ids = [t.strip() for t in args.tasks.split(",") if t.strip()] or None
    tasks = adapter.load_tasks(preset="full", task_ids=task_ids)
    out_dir = Path(args.out_dir).resolve()
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    price_sheet = load_price_sheet(BENCH_DIR / "price_sheet.json")
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    staging_cache = BENCH_CACHE_ROOT / "staging"
    staging_cache.mkdir(parents=True, exist_ok=True)

    # Pre-warm dotfiles staging cache before worker threads start to avoid concurrent git archive races
    dotfiles_repo = _default_dotfiles_repo()
    if any(ARM_SPECS[a][0] == "opencode" for a in arms) and (dotfiles_repo / ".git").exists():
        with tempfile.TemporaryDirectory(prefix="l1-oc-warm-", dir=str(work_parent)) as wtd:
            profiles = load_model_profiles()
            prepare_isolated_home(
                ArmConfig(
                    name="opencode-vanilla",
                    description="Warm cache",
                    execution_mode="single",
                    agent="build",
                    model_ref="opencode-go/deepseek-v4.1-flash#high",
                    overrides=ArmOverrides(mode="vanilla"),
                ),
                profiles["openai-go"],
                Path(wtd) / "home",
                dotfiles_repo,
                staging_cache,
            )

    jobs = [(task, arm, trial) for trial in range(1, max(1, args.k) + 1) for task in tasks for arm in arms]
    records: list[dict[str, Any]] = []

    def _run_job(task: Any, arm: str, trial: int) -> dict[str, Any]:
        kind, model_spec, model_key = ARM_SPECS[arm]
        with tempfile.TemporaryDirectory(
            prefix=f"l1-{task.task_id[:12]}-{arm[:8]}-", dir=str(work_parent)
        ) as td:
            run_root = Path(td)
            trial_home = run_root / "home"
            trial_home.mkdir(parents=True, exist_ok=True)
            ws = adapter.prepare_workspace(task, run_root, trial_home)
            try:
                if kind == "rust":
                    ex, tr = run_rust_with_trace(
                        rust_bin=rust_bin,
                        task=task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        model_spec=model_spec,
                        model_key=model_key,
                        arm_name=arm,
                        async_bash=True,
                        shadow_verify=False,
                        transport="auto",
                    )
                elif kind == "opencode":
                    ex, tr = run_opencode_vanilla_with_trace(
                        task=task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        model_spec=model_spec,
                        model_key=model_key,
                        staging_cache=staging_cache,
                    )
                elif kind == "dsh":
                    prim, _, effort = model_spec.partition("#")
                    fb = "vercel" if prim == "opencode-go" else "opencode-go"
                    ex, tr = run_dsh_with_trace(
                        task=task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        reasoning=effort or "high",
                        primary_provider=prim or "opencode-go",
                        fallback_provider=fb,
                        dsh_bin=DEFAULT_DSH_BIN,
                    )
                else:
                    ex, tr = run_codex_with_trace(
                        task=task,
                        run_root=run_root,
                        trial_home=trial_home,
                        workspace=ws,
                        price_sheet=price_sheet,
                        model_id=model_spec,
                        model_key=model_key,
                        effort="medium",
                    )
                jr = adapter.score_patch_or_workspace(task, ex["post_final_review_snapshot"], work_parent)
            finally:
                ws.cleanup()

        beh = evaluate_behavioral_invariants(task.task_id, ex, tr, jr.details)
        strict_pass = bool(jr.passed) and all(
            v for k_name, v in beh.items() if k_name != "async_detach_observed" or kind == "rust"
        )
        tpath = traces_dir / f"{task.task_id}__{arm}__t{trial}.trace.json"
        tpath.write_text(json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        lg = ex["ledger"]
        tb = tr["breakdown_sec"]
        rec = {
            "task_id": task.task_id,
            "short": task.task_id,
            "arm": arm,
            "trial": trial,
            "duration_sec": ex["duration_sec"],
            "returncode": ex["returncode"],
            "timed_out": ex["timed_out"],
            "stderr_tail": ex["stderr_tail"],
            "behavioral_checks": beh,
            "judge": {
                "passed": strict_pass,
                "unit_passed": jr.passed,
                "details": jr.details,
                "output_tail": (jr.output_tail or "")[-600:],
            },
            "ledger": lg,
            "trace_summary": tb,
            "trace_file": str(tpath.relative_to(REPO_ROOT)),
        }
        print(
            f"  [t{trial} | {task.task_id:24s} | {arm:9s}] {'PASS' if strict_pass else 'FAIL'} "
            f"t={ex['duration_sec']:.1f}s st={lg['parent_steps']} peak={lg['parent_max_context_tokens']:,} "
            f"async={tb.get('async_detached_count', 0)} cost=${lg['run_cost_usd']:.4f} beh={beh}",
            flush=True,
        )
        return rec

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [pool.submit(_run_job, t, a, tr) for t, a, tr in jobs]
        for fut in as_completed(futs):
            records.append(fut.result())
            records.sort(key=lambda r: (r["trial"], r["task_id"], r["arm"]))
            write_report(out_dir, records, k=max(1, args.k), arms=arms)

    write_report(out_dir, records, k=max(1, args.k), arms=arms)
    print(f"\nDONE L1 Micro-Eval: {len(records)} runs -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
