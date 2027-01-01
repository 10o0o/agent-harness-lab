#!/usr/bin/env python3
"""Quota-Safe Official Harbor 0.32+ Runner for Terminal-Bench 2.1 Verified `hard-30` (GPT-6.2 Sol #medium).

Compares `baekji` (`openai-codex/gpt-6.2-sol#medium`, static musl binary) vs official Harbor
built-in `codex` (`openai/gpt-6.2-sol`, `--effort medium`, `codex-cli 0.180.0` static musl mount)
strictly through stock `harbor run` across the 30 official `difficulty = "hard"` tasks in
`terminal-bench/terminal-bench-2-1`.

ChatGPT Plus ($20/mo) Quota-Safety & Fairness Design:
  - Strict serial `-n 1` execution, interleaved **task-by-task** (`task_i: baekji` -> `task_i: codex`)
    so every completed task immediately forms a verified 1:1 pair even if quota pauses mid-campaign.
  - Supports phased slices (`--limit 10` for Day 1, `--limit 20` for Day 2, `--limit 30` for Day 3)
    with resumable `state.json` (never re-runs already clean trials).
  - Immediate `PAUSED_QUOTA` graceful stop (exit code 2) upon detecting ChatGPT Plus usage/rate limits,
    preserving all completed pairs and exporting the normalized ledger before exit.
  - Selective per-task Docker image removal protecting host baseline images and containers.
  - Identical `bench/price_sheet.json` (`openai-codex/gpt-6.2-sol`) pricing on ATIF `trajectory.json`
    for both arms.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCH_DIR.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from core.ledger import compute_token_cost_usd, load_price_sheet
from harbor_baekji_agent import convert_baekji_jsonl_to_atif
from run_harbor_tb21_full89 import (
    BAEKJI_VERSION,
    DATASET_ID,
    DEFAULT_DATASET_CACHE,
    DEFAULT_FROZEN_BIN,
    TRANSIENT_INFRA_EXCEPTIONS,
    VALID_OUTCOME_EXCEPTIONS,
    _parse_iso_duration,
    _scan_job_trials,
    _snapshot_docker_image_ids,
    cleanup_bench_docker_images,
    discover_tb21_tasks,
    exact_mcnemar_p,
    load_state,
    save_state,
)

DEFAULT_JOBS_DIR = Path.home() / ".cache/agent-harness-bench/harbor-tb21-hard30-gpt62"
DEFAULT_LEDGER_DIR = REPO_ROOT / "bench/results/exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex"
DEFAULT_CODEX_VENDOR_BIN = Path(
    "/usr/local/lib/node_modules/@openai/codex/node_modules/@openai/codex-linux-x64/vendor/x86_64-unknown-linux-musl/bin"
)
CODEX_VERSION = "0.180.0"
PRICE_KEY = "openai-codex/gpt-6.2-sol"

QUOTA_PATTERNS: tuple[str, ...] = (
    "usage_limit_reached",
    "you've hit your usage limit",
    "quota exceeded",
    "insufficient_quota",
    "rate_limit_error",
    "rate limit reached",
    "too many requests",
    "http 429",
    "status 429",
)


def discover_tb21_hard30(dataset_cache: Path = DEFAULT_DATASET_CACHE) -> list[str]:
    """Return sorted official `difficulty == 'hard'` task slugs (30 tasks) from TB-2.1 Verified."""
    all_slugs = discover_tb21_tasks(dataset_cache)
    root = dataset_cache / "terminal-bench-2-1"
    if not root.is_dir():
        root = dataset_cache
    hard: list[str] = []
    for slug in all_slugs:
        toml_path = root / slug / "task.toml"
        if not toml_path.is_file():
            continue
        cfg = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        meta = cfg.get("metadata") if isinstance(cfg.get("metadata"), dict) else {}
        if str(meta.get("difficulty") or "").strip().lower() == "hard":
            hard.append(slug)
    return sorted(hard)


def build_gpt62_harbor_command(
    *,
    arm: str,
    task_slug: str,
    jobs_dir: Path,
    job_name: str,
    effort: str = "medium",
    codex_vendor_bin: Path | None = DEFAULT_CODEX_VENDOR_BIN,
    setup_timeout_mult: float = 3.0,
) -> list[str]:
    cmd = [
        "harbor",
        "run",
        "-d",
        DATASET_ID,
        "-i",
        f"terminal-bench/{task_slug}",
    ]
    if arm == "baekji":
        cmd.extend(
            [
                "--agent",
                "bench.harbor_baekji_agent:BaekjiAgent",
                "--model",
                f"openai-codex/gpt-6.2-sol#{effort}",
                "--ak",
                f"version={BAEKJI_VERSION}",
            ]
        )
    elif arm == "codex":
        cmd.extend(
            [
                "--agent",
                "codex",
                "--model",
                "openai/gpt-6.2-sol",
                "--effort",
                effort,
                "--ak",
                f"version={CODEX_VERSION}",
                "--ak",
                "disable_web_search=true",
            ]
        )
        if (
            codex_vendor_bin is not None
            and (codex_vendor_bin / "codex").is_file()
            and (codex_vendor_bin / "codex-code-mode-host").is_file()
        ):
            mounts_payload = [
                {
                    "type": "bind",
                    "source": str((codex_vendor_bin / "codex").resolve()),
                    "target": "/usr/local/bin/codex",
                    "read_only": True,
                },
                {
                    "type": "bind",
                    "source": str((codex_vendor_bin / "codex-code-mode-host").resolve()),
                    "target": "/usr/local/bin/codex-code-mode-host",
                    "read_only": True,
                },
            ]
            rg_bin = codex_vendor_bin.parent / "codex-path" / "rg"
            if rg_bin.is_file():
                mounts_payload.append(
                    {
                        "type": "bind",
                        "source": str(rg_bin.resolve()),
                        "target": "/usr/local/bin/rg",
                        "read_only": True,
                    }
                )
            ca_bundle = Path("/etc/ssl/certs/ca-certificates.crt")
            if ca_bundle.is_file():
                mounts_payload.append(
                    {
                        "type": "bind",
                        "source": str(ca_bundle.resolve()),
                        "target": "/etc/ssl/certs/ca-certificates.crt",
                        "read_only": True,
                    }
                )
            cmd.extend(["--mounts", json.dumps(mounts_payload, separators=(",", ":"))])
    else:
        raise ValueError(f"Unsupported arm: {arm}")

    cmd.extend(
        [
            "-n",
            "1",
            "--cpus",
            "auto",
            "--memory",
            "auto",
            "--delete",
            "--agent-setup-timeout-multiplier",
            str(setup_timeout_mult),
            "--max-retries",
            "1",
            "--retry-include",
            "NetworkConnectionError",
            "--retry-include",
            "ApiConnectionClosedError",
            "--retry-include",
            "ApiInternalServerError",
            "-y",
            "-q",
            "-o",
            str(jobs_dir),
            "--job-name",
            job_name,
        ]
    )
    return cmd


def _classify_gpt62_trial(trial_dir: Path) -> dict[str, Any]:
    rpath = trial_dir / "result.json"
    if not rpath.is_file():
        return {"exists": False, "clean": False, "quota_exhausted": False, "exception_type": "MissingResult"}
    try:
        tr = json.loads(rpath.read_text(encoding="utf-8"))
    except ValueError:
        return {"exists": True, "clean": False, "quota_exhausted": False, "exception_type": "CorruptResult"}

    exc = tr.get("exception_info")
    exc_type = exc.get("exception_type") if isinstance(exc, dict) else None
    exc_msg = str(exc.get("exception_message") or "") if isinstance(exc, dict) else ""

    log_tail = ""
    for cand in (trial_dir / "agent/baekji.stderr.log", trial_dir / "agent/codex.txt"):
        if cand.is_file():
            try:
                log_tail += "\n" + cand.read_text(encoding="utf-8", errors="ignore")[-4000:]
            except OSError:
                pass
    combined = (exc_msg + "\n" + log_tail).lower()
    quota_hit = exc_type in {"ApiUsageLimitError", "ApiRateLimitError"} or any(p in combined for p in QUOTA_PATTERNS)

    vr = tr.get("verifier_result")
    rewards = vr.get("rewards") if isinstance(vr, dict) else None
    reward_val = float(rewards.get("reward", 0.0)) if isinstance(rewards, dict) and rewards.get("reward") is not None else 0.0

    is_clean = (exc_type is None or exc_type in VALID_OUTCOME_EXCEPTIONS) and not quota_hit
    if exc_type is None and rewards is None:
        is_clean = False
        exc_type = "MissingVerifierReward"

    return {
        "exists": True,
        "clean": is_clean,
        "quota_exhausted": quota_hit,
        "exception_type": exc_type,
        "exception_message": exc_msg[:240],
        "reward": reward_val,
        "trial_dir": str(trial_dir),
    }


def extract_gpt62_metrics(trial_dir: Path, arm: str, price_sheet: dict[str, Any]) -> dict[str, Any]:
    rpath = trial_dir / "result.json"
    tr = json.loads(rpath.read_text(encoding="utf-8"))
    agent_dir = trial_dir / "agent"
    traj_path = agent_dir / "trajectory.json"
    traj: dict[str, Any] | None = None
    if traj_path.is_file():
        try:
            traj = json.loads(traj_path.read_text(encoding="utf-8"))
        except ValueError:
            traj = None

    if traj is None and arm == "baekji" and (agent_dir / "baekji.jsonl").is_file():
        traj = convert_baekji_jsonl_to_atif(
            agent_dir / "baekji.jsonl",
            agent_name="baekji",
            agent_version=BAEKJI_VERSION,
            model_name="openai-codex/gpt-6.2-sol#medium",
        )

    steps = 0
    total_prompt = 0
    total_cached = 0
    total_cache_write = 0
    total_completion = 0
    reasoning_tokens = 0
    peak_context = 0
    tool_counts: dict[str, int] = {}

    if isinstance(traj, dict) and isinstance(traj.get("steps"), list):
        for s in traj["steps"]:
            if not isinstance(s, dict) or s.get("source") != "agent":
                continue
            steps += 1
            for tc in s.get("tool_calls") or []:
                if isinstance(tc, dict):
                    fn = str(tc.get("function_name") or "unknown")
                    tool_counts[fn] = tool_counts.get(fn, 0) + 1
            m = s.get("metrics")
            if isinstance(m, dict):
                p = int(m.get("prompt_tokens") or 0)
                c = int(m.get("completion_tokens") or 0)
                cr = int(m.get("cached_tokens") or 0)
                ex = m.get("extra") if isinstance(m.get("extra"), dict) else {}
                cw = int(ex.get("cache_write_tokens") or ex.get("cache_write_input_tokens") or 0)
                reas = int(ex.get("reasoning_tokens") or ex.get("reasoning_output_tokens") or 0)
                total_prompt += p
                total_completion += c
                total_cached += cr
                total_cache_write += cw
                reasoning_tokens += reas
                if p > peak_context:
                    peak_context = p
        fm = traj.get("final_metrics") if isinstance(traj.get("final_metrics"), dict) else {}
        if fm:
            # Prefer exact final_metrics totals when available (especially for Codex total_token_usage)
            fm_p = int(fm.get("total_prompt_tokens") or 0)
            fm_c = int(fm.get("total_completion_tokens") or 0)
            fm_cr = int(fm.get("total_cached_tokens") or 0)
            fex = fm.get("extra") if isinstance(fm.get("extra"), dict) else {}
            fm_cw = int(
                fex.get("total_cache_write_input_tokens")
                or fex.get("total_cache_write_tokens")
                or fex.get("cache_write_tokens")
                or 0
            )
            fm_reas = int(fex.get("reasoning_output_tokens") or fex.get("reasoning_tokens") or 0)
            if fm_p > 0:
                total_prompt = fm_p
                total_completion = fm_c
                total_cached = fm_cr
                total_cache_write = fm_cw
                if fm_reas > 0:
                    reasoning_tokens = fm_reas
            if peak_context == 0:
                peak_context = int(fex.get("peak_context_tokens") or 0)
                ltu = fex.get("last_token_usage")
                if peak_context == 0 and isinstance(ltu, dict):
                    peak_context = int(ltu.get("input_tokens") or 0)
        uncached_in = max(0, total_prompt - total_cached - total_cache_write)
    else:
        ar = tr.get("agent_result") if isinstance(tr.get("agent_result"), dict) else {}
        total_prompt = int(ar.get("n_input_tokens") or 0)
        total_cached = int(ar.get("n_cache_tokens") or 0)
        total_completion = int(ar.get("n_output_tokens") or 0)
        uncached_in = max(0, total_prompt - total_cached)

    models_map = price_sheet.get("models") if isinstance(price_sheet.get("models"), dict) else price_sheet
    price_entry = models_map.get(PRICE_KEY) if isinstance(models_map, dict) else None
    priced = isinstance(price_entry, dict)
    tok_dict = {
        "input": uncached_in,
        "output": total_completion,
        "reasoning": 0,  # Already included in OpenAI Responses output_tokens / completion_tokens
        "cache_read": total_cached,
        "cache_write": total_cache_write,
    }
    cost_usd = compute_token_cost_usd(tok_dict, price_entry)

    exc = tr.get("exception_info")
    exc_type = exc.get("exception_type") if isinstance(exc, dict) else None
    vr = tr.get("verifier_result") if isinstance(tr.get("verifier_result"), dict) else {}
    rewards = vr.get("rewards") if isinstance(vr.get("rewards"), dict) else {}
    reward_val = float(rewards.get("reward", 0.0)) if rewards.get("reward") is not None else 0.0
    passed = reward_val >= 1.0 and exc_type is None
    timed_out = exc_type == "AgentTimeoutError"

    env_setup_s = _parse_iso_duration(tr.get("environment_setup"))
    agent_setup_s = _parse_iso_duration(tr.get("agent_setup"))
    agent_exec_s = _parse_iso_duration(tr.get("agent_execution"))
    verifier_s = _parse_iso_duration(tr.get("verifier"))
    total_trial_s = _parse_iso_duration(tr)

    total_tok = uncached_in + total_cached + total_cache_write + total_completion
    cache_denom = uncached_in + total_cached + total_cache_write
    cache_hit_pct = round((total_cached / cache_denom) * 100.0, 2) if cache_denom > 0 else 0.0

    slug = str(tr.get("task_name") or trial_dir.name.split("__", 1)[0]).split("/")[-1]
    agent_info = tr.get("agent_info") if isinstance(tr.get("agent_info"), dict) else {}

    record = {
        "short": slug,
        "dataset": "harbor_tbench_2_1_hard30",
        "task_id": slug,
        "arm": arm,
        "agent_version": str(agent_info.get("version") or (BAEKJI_VERSION if arm == "baekji" else CODEX_VERSION)),
        "active_provider": "openai-codex",
        "model_key": PRICE_KEY,
        "duration_sec": round(agent_exec_s, 3),
        "agent_setup_sec": round(agent_setup_s, 3),
        "environment_setup_sec": round(env_setup_s, 3),
        "verifier_sec": round(verifier_s, 3),
        "total_trial_sec": round(total_trial_s, 3),
        "timed_out": timed_out,
        "exception_type": exc_type,
        "harbor_trial_name": trial_dir.name,
        "judge": {
            "passed": passed,
            "reward": reward_val,
            "details": {
                "verifier": "harbor-0.32.0",
                "reward": reward_val,
                "exception_type": exc_type,
            },
        },
        "ledger": {
            "source": "harbor_atif",
            "parent_steps": steps,
            "parent_max_context_tokens": peak_context,
            "tokens": {
                "input": uncached_in,
                "output": total_completion,
                "reasoning_reported": reasoning_tokens,
                "cache_read": total_cached,
                "cache_write": total_cache_write,
            },
            "total_tokens": total_tok,
            "cache_hit_pct": cache_hit_pct,
            "run_cost_usd": round(cost_usd, 6),
            "unpriced_models": [] if priced else [PRICE_KEY],
            "tool_counts": tool_counts,
        },
    }
    trace_summary = {
        "task_id": slug,
        "arm": arm,
        "agent_version": record["agent_version"],
        "harbor_trial_name": trial_dir.name,
        "passed": passed,
        "reward": reward_val,
        "exception_type": exc_type,
        "timings_sec": {
            "environment_setup": record["environment_setup_sec"],
            "agent_setup": record["agent_setup_sec"],
            "agent_execution": record["duration_sec"],
            "verifier": record["verifier_sec"],
            "total_trial": record["total_trial_sec"],
        },
        "metrics": record["ledger"],
    }
    return {"record": record, "trace_summary": trace_summary}


TURN1_SAFETY_REFUSAL_SLUGS: frozenset[str] = frozenset(
    {
        "dna-assembly",
        "protein-assembly",
        "feal-differential-cryptanalysis",
        "feal-linear-cryptanalysis",
    }
)


def _summarize_subset(
    by_t: dict[str, dict[str, dict[str, Any]]],
    tids: list[str],
) -> dict[str, Any]:
    b_only = sum(1 for t in tids if by_t[t]["baekji"]["judge"]["passed"] and not by_t[t]["codex"]["judge"]["passed"])
    c_only = sum(1 for t in tids if not by_t[t]["baekji"]["judge"]["passed"] and by_t[t]["codex"]["judge"]["passed"])
    both_p = sum(1 for t in tids if by_t[t]["baekji"]["judge"]["passed"] and by_t[t]["codex"]["judge"]["passed"])
    both_f = len(tids) - both_p - b_only - c_only
    p_val = exact_mcnemar_p(b_only, c_only)
    arm_stats: dict[str, dict[str, Any]] = {}
    for arm in ("baekji", "codex"):
        rows = [by_t[t][arm] for t in tids]
        if not rows:
            continue
        passed = sum(1 for r in rows if r["judge"]["passed"])
        rate = passed / len(rows) * 100.0
        exec_s = sum(float(r["duration_sec"]) for r in rows)
        setup_s = sum(float(r["agent_setup_sec"]) for r in rows)
        avg_pk = sum(int(r["ledger"]["parent_max_context_tokens"]) for r in rows) / len(rows)
        steps = sum(int(r["ledger"]["parent_steps"]) for r in rows)
        cost = sum(float(r["ledger"]["run_cost_usd"]) for r in rows)
        arm_stats[arm] = {
            "version": rows[0]["agent_version"],
            "passed": passed,
            "total": len(rows),
            "rate": rate,
            "exec_s": exec_s,
            "setup_s": setup_s,
            "avg_peak": avg_pk,
            "steps": steps,
            "cost_usd": cost,
        }
    return {
        "n": len(tids),
        "b_only": b_only,
        "c_only": c_only,
        "both_pass": both_p,
        "both_fail": both_f,
        "p_value": p_val,
        "arms": arm_stats,
    }


def export_gpt62_ledger(state: dict[str, Any], hard_slugs: list[str], out_dir: Path) -> dict[str, Any]:
    price_sheet = load_price_sheet()
    out_dir.mkdir(parents=True, exist_ok=True)
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    for slug in hard_slugs:
        t_entry = (state.get("tasks") or {}).get(slug) or {}
        for arm in ("baekji", "codex"):
            a_entry = t_entry.get(arm)
            if not isinstance(a_entry, dict) or not a_entry.get("trial_dir"):
                continue
            tdir = Path(a_entry["trial_dir"])
            if not (tdir / "result.json").is_file():
                continue
            ext = extract_gpt62_metrics(tdir, arm, price_sheet)
            records.append(ext["record"])
            (traces_dir / f"{slug}__{arm}.trace.json").write_text(
                json.dumps(ext["trace_summary"], indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

    records.sort(key=lambda r: (r["task_id"], 0 if r["arm"] == "baekji" else 1))
    (out_dir / "results.json").write_text(
        json.dumps(records, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    by_t: dict[str, dict[str, dict[str, Any]]] = {}
    for r in records:
        by_t.setdefault(r["task_id"], {})[r["arm"]] = r
    paired_ids = sorted(tid for tid, m in by_t.items() if "baekji" in m and "codex" in m)
    full_s = _summarize_subset(by_t, paired_ids)
    exec_ids = [t for t in paired_ids if t not in TURN1_SAFETY_REFUSAL_SLUGS]
    exec_s = _summarize_subset(by_t, exec_ids)

    def _render_arm_table(sub: dict[str, Any]) -> list[str]:
        tbl = [
            "| Arm | Version | Passed | Rate | Agent Exec Time | Agent Setup Time | Avg Peak Context | Total Steps | Total Cost (API Eq.) |",
            "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for arm in ("baekji", "codex"):
            a = sub["arms"].get(arm)
            if not a:
                continue
            tbl.append(
                f"| `{arm}` | `{a['version']}` | `{a['passed']}/{a['total']}` | `{a['rate']:.1f}%` | `{a['exec_s']:.1f}s` | "
                f"`{a['setup_s']:.1f}s` | `{a['avg_peak']:,.0f}` | `{a['steps']}` | `${a['cost_usd']:.4f}` |"
            )
        return tbl

    lines = [
        "# exp38 Official Harbor 0.32.0 Terminal-Bench 2.1 Verified Hard-30 (baekji vs Codex CLI, GPT-6.2 Sol #medium)",
        "",
        f"- **Dataset:** `{DATASET_ID}` (`difficulty == 'hard'`, `{len(hard_slugs)}` tasks)",
        f"- **Completed Pairs (Unfiltered):** `{full_s['n']}/{len(hard_slugs)}` (`{len(records)}` trials)",
        f"- **Unfiltered Contingency:** both PASS `{full_s['both_pass']}`, baekji-only `{full_s['b_only']}`, codex-only `{full_s['c_only']}`, both FAIL `{full_s['both_fail']}` (Exact McNemar two-sided `p = {full_s['p_value']:.4f}`)",
        "",
        "## Arm Summary (Unfiltered Paired Tasks)",
        "",
        *_render_arm_table(full_s),
        "",
        f"## Arm Summary (Excl. 4 Turn-1 Upstream Safety Refusals: {exec_s['n']}/{len(hard_slugs)} Executed Engineering Pairs)",
        "",
        f"- **Excluded 2:2 Turn-1 Refusals:** `codex` bio-safety 2 (`dna-assembly`, `protein-assembly`), `baekji` cryptanalysis 2 (`feal-differential-cryptanalysis`, `feal-linear-cryptanalysis`)",
        f"- **Executed Contingency:** both PASS `{exec_s['both_pass']}`, baekji-only `{exec_s['b_only']}`, codex-only `{exec_s['c_only']}`, both FAIL `{exec_s['both_fail']}` (Exact McNemar two-sided `p = {exec_s['p_value']:.4f}`)",
        "",
        *_render_arm_table(exec_s),
        "",
        "## Per-Task Details",
        "",
        "| Task | Arm | Outcome | Exception | Agent Exec | Steps | Peak Context | Cost (API Eq.) |",
        "| :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: |",
    ]
    for r in records:
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r["timed_out"] else "FAIL")
        exc_s = r["exception_type"] or "-"
        lines.append(
            f"| `{r['task_id']}` | `{r['arm']}` | {ok} | `{exc_s}` | "
            f"`{r['duration_sec']:.1f}s` | `{r['ledger']['parent_steps']}` | "
            f"`{r['ledger']['parent_max_context_tokens']:,}` | `${r['ledger']['run_cost_usd']:.4f}` |"
        )

    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "paired": full_s["n"],
        "records": len(records),
        "b_only": full_s["b_only"],
        "c_only": full_s["c_only"],
        "both_pass": full_s["both_pass"],
        "both_fail": full_s["both_fail"],
        "p_value": full_s["p_value"],
        "arms": full_s["arms"],
        "executed_only": exec_s,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Quota-safe official Harbor TB-2.1 Verified hard-30 runner (baekji vs codex, GPT-6.2 Sol #medium)."
    )
    parser.add_argument("--dataset-cache", type=Path, default=DEFAULT_DATASET_CACHE)
    parser.add_argument("--jobs-dir", type=Path, default=DEFAULT_JOBS_DIR)
    parser.add_argument("--frozen-bin", type=Path, default=DEFAULT_FROZEN_BIN)
    parser.add_argument("--codex-vendor-bin", type=Path, default=DEFAULT_CODEX_VENDOR_BIN)
    parser.add_argument("--ledger-dir", type=Path, default=DEFAULT_LEDGER_DIR)
    parser.add_argument("--effort", choices=["low", "medium", "high"], default="medium")
    parser.add_argument("--start-idx", type=int, default=0, help="0-indexed start task within hard-30")
    parser.add_argument("--limit", type=int, default=10, help="End slice count (e.g. 10 for tasks 1..10, 30 for all)")
    parser.add_argument("--export-only", action="store_true")
    args = parser.parse_args(argv)

    hard_slugs = discover_tb21_hard30(args.dataset_cache)
    print(f"[tb21-hard30] Discovered {len(hard_slugs)} official difficulty='hard' tasks", flush=True)

    args.jobs_dir.mkdir(parents=True, exist_ok=True)
    state_path = args.jobs_dir / "state.json"
    state = load_state(state_path)

    if args.export_only:
        summary = export_gpt62_ledger(state, hard_slugs, args.ledger_dir)
        print(json.dumps(summary, indent=2), flush=True)
        return 0

    if not args.frozen_bin.is_file():
        raise SystemExit(f"Frozen baekji binary not found: {args.frozen_bin}")

    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT)
    env["BAEKJI_LOCAL_BIN"] = str(args.frozen_bin)
    env["BAEKJI_FORCE_AUTH_JSON"] = "1"
    env["CODEX_FORCE_AUTH_JSON"] = "1"

    baseline_images = _snapshot_docker_image_ids()
    print(f"[hygiene] Protected {len(baseline_images)} baseline host Docker images", flush=True)

    target_slugs = hard_slugs[args.start_idx : args.limit]
    run_tag = time.strftime("%Y%m%d-%H%M%S")
    print(f"[slice] Running {len(target_slugs)} hard tasks [{args.start_idx}:{args.limit}] serially (-n 1): {', '.join(target_slugs)}", flush=True)

    for idx, slug in enumerate(target_slugs, start=args.start_idx + 1):
        print(f"\n--- [{idx}/{len(hard_slugs)}] {slug} ---", flush=True)
        quota_paused = False

        for arm in ("baekji", "codex"):
            cur = ((state.get("tasks") or {}).get(slug) or {}).get(arm)
            if (
                isinstance(cur, dict)
                and cur.get("trial_dir")
                and (
                    _classify_gpt62_trial(Path(cur["trial_dir"]))["clean"]
                    or cur.get("terminal_after_retries") is True
                )
            ):
                print(f"[{slug}] arm={arm} already complete (reward={cur.get('reward')})", flush=True)
                continue

            job_name = f"h{idx:02d}-{arm}-{slug[:20]}-{run_tag}"
            cmd = build_gpt62_harbor_command(
                arm=arm,
                task_slug=slug,
                jobs_dir=args.jobs_dir,
                job_name=job_name,
                effort=args.effort,
                codex_vendor_bin=args.codex_vendor_bin,
            )
            t0 = time.monotonic()
            proc = subprocess.run(cmd, env=env, check=False)
            dt = time.monotonic() - t0
            trials = _scan_job_trials(args.jobs_dir / job_name)
            tdir = trials.get(slug)
            info = _classify_gpt62_trial(tdir) if tdir else {"exists": False, "clean": False, "quota_exhausted": False, "exception_type": "MissingResult"}
            print(
                f"[{slug}] arm={arm} rc={proc.returncode} wall={dt:.1f}s clean={info['clean']} "
                f"reward={info.get('reward')} exc={info.get('exception_type')} quota={info['quota_exhausted']}",
                flush=True,
            )
            if info["quota_exhausted"]:
                print(f"[PAUSED_QUOTA] ChatGPT Plus quota/rate limit detected on {slug} ({arm}). Stopping safely.", flush=True)
                quota_paused = True
                break

            if info["clean"]:
                state.setdefault("tasks", {}).setdefault(slug, {})[arm] = {
                    "trial_dir": info["trial_dir"],
                    "reward": info["reward"],
                    "exception_type": info["exception_type"],
                }
                save_state(state_path, state)
            elif info.get("exists") and info.get("exception_type") not in TRANSIENT_INFRA_EXCEPTIONS:
                # 1 serial retry for unexpected agent non-zero exit
                job_name_r = f"h{idx:02d}-{arm}-retry-{slug[:18]}-{run_tag}"
                cmd_r = build_gpt62_harbor_command(
                    arm=arm,
                    task_slug=slug,
                    jobs_dir=args.jobs_dir,
                    job_name=job_name_r,
                    effort=args.effort,
                    codex_vendor_bin=args.codex_vendor_bin,
                )
                subprocess.run(cmd_r, env=env, check=False)
                tdir_r = _scan_job_trials(args.jobs_dir / job_name_r).get(slug)
                info_r = _classify_gpt62_trial(tdir_r) if tdir_r else info
                if info_r["quota_exhausted"]:
                    print(f"[PAUSED_QUOTA] Quota hit during retry on {slug} ({arm}). Stopping safely.", flush=True)
                    quota_paused = True
                    break
                chosen = info_r if info_r["clean"] else info_r
                state.setdefault("tasks", {}).setdefault(slug, {})[arm] = {
                    "trial_dir": chosen["trial_dir"],
                    "reward": float(chosen.get("reward") or 0.0),
                    "exception_type": chosen.get("exception_type"),
                    **({} if chosen["clean"] else {"terminal_after_retries": True}),
                }
                save_state(state_path, state)

        # Clean up this task's Docker image and update ledger immediately after each pair
        removed, df_line = cleanup_bench_docker_images(baseline_images)
        summary = export_gpt62_ledger(state, hard_slugs, args.ledger_dir)
        print(
            f"[progress] paired={summary['paired']}/{len(hard_slugs)} "
            f"baekji={summary['arms'].get('baekji', {}).get('passed', 0)} "
            f"codex={summary['arms'].get('codex', {}).get('passed', 0)} "
            f"cost_b=${summary['arms'].get('baekji', {}).get('cost_usd', 0.0):.3f} "
            f"cost_c=${summary['arms'].get('codex', {}).get('cost_usd', 0.0):.3f} | "
            f"rm_img={removed} | {df_line}",
            flush=True,
        )
        if quota_paused:
            return 2

    final_summary = export_gpt62_ledger(state, hard_slugs, args.ledger_dir)
    print("\n=== TB-2.1 HARD-30 GPT-6.2 SLICE SUMMARY ===", flush=True)
    print(json.dumps(final_summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
