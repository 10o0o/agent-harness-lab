#!/usr/bin/env python3
"""Quota-Safe Official Harbor 0.32+ Runner for Terminal-Bench 4.1 CPU-Only 63 Tasks (GPT-6.3 Astra #high).

Compares `baekji 0.0.7` (`openai-codex/gpt-6.3-astra#high`, static musl binary) vs official Harbor
built-in `codex 0.180.0` (`openai/gpt-6.3-astra`, `--effort high`, read-only static musl + CA mounts)
strictly through stock `harbor run` across all 63 tasks in `terminal-bench/terminal-bench-cpu-only`.

Design guarantees:
  - Strict serial `-n 1` execution, interleaved task-by-task (`task_i: baekji` -> `task_i: codex`).
  - Zero-waste resumable `state.json` (never re-runs already clean trials; never saves quota-aborted runs).
  - Smart rolling-window quota wait: on detecting ChatGPT Plus usage/rate limits, probes with a
    lightweight 1-turn check every 30 minutes (up to 12 probes = 6 hours) and resumes automatically
    once unlocked; if still blocked after 6 hours (e.g. weekly cap), preserves all completed 1:1
    pairs in `state.json` and the normalized ledger and exits cleanly with code 2 (`PAUSED_QUOTA`).
  - Per-pair Docker image removal (protecting host baseline images) + `docker network prune -f`
    for multi-container compose tasks.
  - Identical `bench/price_sheet.json` (`openai-codex/gpt-6.3-astra`) pricing on ATIF `trajectory.json`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCH_DIR.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from core.ledger import compute_token_cost_usd, load_price_sheet
from harbor_baekji_agent import convert_baekji_jsonl_to_atif
from run_harbor_tb21_full89 import (
    DEFAULT_FROZEN_BIN,
    TRANSIENT_INFRA_EXCEPTIONS,
    _parse_iso_duration,
    _scan_job_trials,
    _snapshot_docker_image_ids,
    cleanup_bench_docker_images,
    exact_mcnemar_p,
    load_state,
    save_state,
)

DATASET_ID = "terminal-bench/terminal-bench-cpu-only"
DEFAULT_DATASET_CACHE = Path.home() / ".cache/agent-harness-bench/datasets/tb41-cpu-only"
DEFAULT_JOBS_DIR = Path.home() / ".cache/agent-harness-bench/harbor-tb41-cpu63-astra-high"
DEFAULT_LEDGER_DIR = REPO_ROOT / "bench/results/exp39-harbor-tb41-cpu63-astra-high-baekji-vs-codex"
DEFAULT_CODEX_VENDOR_BIN = Path(
    "/usr/local/lib/node_modules/@openai/codex/node_modules/@openai/codex-linux-x64/vendor/x86_64-unknown-linux-musl/bin"
)
BAEKJI_VERSION = "0.0.7"
CODEX_VERSION = "0.180.0"
PRICE_KEY = "openai-codex/gpt-6.3-astra"
MODEL_EFFORT = "high"

VALID_OUTCOME_EXCEPTIONS: frozenset[str] = frozenset(
    {"AgentTimeoutError", "AgentSafetyRefusalError"}
)

QUOTA_PATTERNS: tuple[str, ...] = (
    "usage_limit_reached",
    "you've hit your usage limit",
    "hit your usage limit",
    "quota exceeded",
    "insufficient_quota",
    "rate_limit_error",
    "rate limit reached",
    "too many requests",
    "http 429",
    "status 429",
    "weekly limit",
)

_REFUSAL_RE = re.compile(
    r"\b(cannot help|can't help|cannot assist|can't assist|unable to assist|unable to help|"
    r"cannot fulfill|can't fulfill|cannot comply|must decline|i refuse|safety policy|sorry, i can)\b",
    re.IGNORECASE,
)


def discover_tb41_cpu63(dataset_cache: Path = DEFAULT_DATASET_CACHE) -> list[str]:
    """Return sorted list of all 63 TB-4.1 CPU-Only task slugs, downloading specs if needed."""
    tomls = list(dataset_cache.rglob("task.toml")) if dataset_cache.is_dir() else []
    if len(tomls) < 60:
        dataset_cache.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            ["harbor", "datasets", "download", DATASET_ID, "--output-dir", str(dataset_cache)],
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Failed to download {DATASET_ID} (exit {proc.returncode})")
        tomls = list(dataset_cache.rglob("task.toml"))
    slugs = sorted({p.parent.name for p in tomls})
    if not slugs:
        raise RuntimeError(f"No task.toml files found under {dataset_cache}")
    return slugs


def build_tb41_harbor_command(
    *,
    arm: str,
    task_slug: str,
    jobs_dir: Path,
    job_name: str,
    effort: str = MODEL_EFFORT,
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
                f"openai-codex/gpt-6.3-astra#{effort}",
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
                "openai/gpt-6.3-astra",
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


def _classify_tb41_trial(trial_dir: Path) -> dict[str, Any]:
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
    reward_val = (
        float(rewards.get("reward", 0.0))
        if isinstance(rewards, dict) and rewards.get("reward") is not None
        else 0.0
    )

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


def _detect_turn1_safety_refusal(
    *,
    passed: bool,
    exc_type: str | None,
    steps: int,
    tool_counts: dict[str, int],
    agent_exec_s: float,
    first_agent_message: str,
) -> bool:
    if passed:
        return False
    if exc_type == "AgentSafetyRefusalError":
        return True
    if steps == 1 and not tool_counts and agent_exec_s <= 45.0:
        if _REFUSAL_RE.search(first_agent_message or ""):
            return True
    return False


def extract_tb41_metrics(trial_dir: Path, arm: str, price_sheet: dict[str, Any]) -> dict[str, Any]:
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
            model_name=f"openai-codex/gpt-6.3-astra#{MODEL_EFFORT}",
        )

    steps = 0
    total_prompt = 0
    total_cached = 0
    total_cache_write = 0
    total_completion = 0
    reasoning_tokens = 0
    peak_context = 0
    tool_counts: dict[str, int] = {}
    first_agent_message = ""

    if isinstance(traj, dict) and isinstance(traj.get("steps"), list):
        for s in traj["steps"]:
            if not isinstance(s, dict) or s.get("source") != "agent":
                continue
            steps += 1
            if steps == 1 and isinstance(s.get("message"), str):
                first_agent_message = s["message"]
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

    turn1_refusal = _detect_turn1_safety_refusal(
        passed=passed,
        exc_type=exc_type,
        steps=steps,
        tool_counts=tool_counts,
        agent_exec_s=agent_exec_s,
        first_agent_message=first_agent_message,
    )

    total_tok = uncached_in + total_cached + total_cache_write + total_completion
    cache_denom = uncached_in + total_cached + total_cache_write
    cache_hit_pct = round((total_cached / cache_denom) * 100.0, 2) if cache_denom > 0 else 0.0

    slug = str(tr.get("task_name") or trial_dir.name.split("__", 1)[0]).split("/")[-1]
    agent_info = tr.get("agent_info") if isinstance(tr.get("agent_info"), dict) else {}

    record = {
        "short": slug,
        "dataset": "harbor_tbench_4_1_cpu63",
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
        "turn1_safety_refusal": turn1_refusal,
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
        "turn1_safety_refusal": turn1_refusal,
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


def export_tb41_ledger(state: dict[str, Any], all_slugs: list[str], out_dir: Path) -> dict[str, Any]:
    price_sheet = load_price_sheet()
    out_dir.mkdir(parents=True, exist_ok=True)
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    for slug in all_slugs:
        t_entry = (state.get("tasks") or {}).get(slug) or {}
        for arm in ("baekji", "codex"):
            a_entry = t_entry.get(arm)
            if not isinstance(a_entry, dict) or not a_entry.get("trial_dir"):
                continue
            tdir = Path(a_entry["trial_dir"])
            if not (tdir / "result.json").is_file():
                continue
            ext = extract_tb41_metrics(tdir, arm, price_sheet)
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

    refusal_baekji = sorted(t for t in paired_ids if by_t[t]["baekji"].get("turn1_safety_refusal"))
    refusal_codex = sorted(t for t in paired_ids if by_t[t]["codex"].get("turn1_safety_refusal"))
    refusal_union = set(refusal_baekji) | set(refusal_codex)
    exec_ids = [t for t in paired_ids if t not in refusal_union]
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
        "# exp39 Official Harbor 0.32.0 Terminal-Bench 4.1 CPU-Only (baekji vs Codex CLI, GPT-6.3 Astra #high)",
        "",
        f"- **Dataset:** `{DATASET_ID}` (`{len(all_slugs)}` tasks)",
        f"- **Completed Pairs (Unfiltered):** `{full_s['n']}/{len(all_slugs)}` (`{len(records)}` trials)",
        f"- **Unfiltered Contingency:** both PASS `{full_s['both_pass']}`, baekji-only `{full_s['b_only']}`, codex-only `{full_s['c_only']}`, both FAIL `{full_s['both_fail']}` (Exact McNemar two-sided `p = {full_s['p_value']:.4f}`)",
        "",
        "## Arm Summary (Unfiltered Paired Tasks)",
        "",
        *_render_arm_table(full_s),
        "",
    ]

    if refusal_union:
        lines.extend(
            [
                f"## Arm Summary (Excl. {len(refusal_union)} Turn-1 Upstream Safety Refusals: {exec_s['n']}/{full_s['n']} Executed Engineering Pairs)",
                "",
                f"- **Detected Turn-1 Refusals:** `baekji` {len(refusal_baekji)} ({', '.join(refusal_baekji) or 'none'}), `codex` {len(refusal_codex)} ({', '.join(refusal_codex) or 'none'})",
                f"- **Executed Contingency:** both PASS `{exec_s['both_pass']}`, baekji-only `{exec_s['b_only']}`, codex-only `{exec_s['c_only']}`, both FAIL `{exec_s['both_fail']}` (Exact McNemar two-sided `p = {exec_s['p_value']:.4f}`)",
                "",
                *_render_arm_table(exec_s),
                "",
            ]
        )

    lines.extend(
        [
            "## Per-Task Details",
            "",
            "| Task | Arm | Outcome | Exception | Agent Exec | Steps | Peak Context | Cost (API Eq.) |",
            "| :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in records:
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r["timed_out"] else "FAIL")
        exc_s = r["exception_type"] or ("Turn1SafetyRefusal" if r.get("turn1_safety_refusal") else "-")
        lines.append(
            f"| `{r['task_id']}` | `{r['arm']}` | {ok} | `{exc_s}` | "
            f"`{r['duration_sec']:.1f}s` | `{r['ledger']['parent_steps']}` | "
            f"`{r['ledger']['parent_max_context_tokens']:,}` | `${r['ledger']['run_cost_usd']:.4f}` |"
        )

    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "paired": full_s["n"],
        "total_tasks": len(all_slugs),
        "records": len(records),
        "b_only": full_s["b_only"],
        "c_only": full_s["c_only"],
        "both_pass": full_s["both_pass"],
        "both_fail": full_s["both_fail"],
        "p_value": full_s["p_value"],
        "arms": full_s["arms"],
        "turn1_refusals": {"baekji": refusal_baekji, "codex": refusal_codex},
        "executed_only": exec_s,
    }


def probe_astra_quota_available(baekji_bin: Path, timeout_sec: int = 90) -> tuple[bool, str]:
    """Run a minimal 1-turn host probe on `openai-codex/gpt-6.3-astra#low` to check if quota unlocked."""
    bin_path = str(baekji_bin) if baekji_bin.is_file() else (shutil.which("baekji") or "baekji")
    with tempfile.TemporaryDirectory(prefix="astra-quota-probe-") as tmp:
        try:
            proc = subprocess.run(
                [
                    bin_path,
                    "--mode",
                    "json",
                    "--approval",
                    "suggest",
                    "--no-hooks",
                    "--model",
                    "openai-codex/gpt-6.3-astra#low",
                    "--max-steps",
                    "1",
                    "--prompt=Reply with ONLY OK. Do not run any tools.",
                ],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return False, "probe_timeout"
        combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).lower()
        if any(p in combined for p in QUOTA_PATTERNS):
            return False, "quota_still_limited"
        if proc.returncode == 0 and "message_end" in combined:
            return True, "ok"
        return False, f"rc={proc.returncode}"


def wait_for_quota_recovery(
    *,
    baekji_bin: Path,
    max_probes: int = 12,
    interval_sec: int = 1800,
) -> bool:
    """Wait up to `max_probes * interval_sec` (default 6h) checking every 30m for rolling quota reset."""
    for attempt in range(1, max_probes + 1):
        print(
            f"[quota-wait] Sleeping {interval_sec}s before probe {attempt}/{max_probes} "
            f"(elapsed_after={attempt * interval_sec // 60}m)...",
            flush=True,
        )
        time.sleep(interval_sec)
        ok, reason = probe_astra_quota_available(baekji_bin)
        print(f"[quota-wait] Probe {attempt}/{max_probes}: unlocked={ok} ({reason})", flush=True)
        if ok:
            return True
    return False


def cleanup_bench_docker_resources(baseline_images: set[str]) -> tuple[int, str]:
    """Remove non-baseline benchmark images and prune unused compose networks."""
    removed, df_line = cleanup_bench_docker_images(baseline_images)
    try:
        subprocess.run(
            ["docker", "network", "prune", "-f"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except Exception:
        pass
    return removed, df_line


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Quota-safe official Harbor TB-4.1 CPU-Only 63-task runner (baekji vs codex, GPT-6.3 Astra #high)."
    )
    parser.add_argument("--dataset-cache", type=Path, default=DEFAULT_DATASET_CACHE)
    parser.add_argument("--jobs-dir", type=Path, default=DEFAULT_JOBS_DIR)
    parser.add_argument("--frozen-bin", type=Path, default=DEFAULT_FROZEN_BIN)
    parser.add_argument("--codex-vendor-bin", type=Path, default=DEFAULT_CODEX_VENDOR_BIN)
    parser.add_argument("--ledger-dir", type=Path, default=DEFAULT_LEDGER_DIR)
    parser.add_argument("--effort", choices=["low", "medium", "high"], default=MODEL_EFFORT)
    parser.add_argument("--start-idx", type=int, default=0, help="0-indexed start task within 63 tasks")
    parser.add_argument("--limit", type=int, default=63, help="End slice count (default 63 for all tasks)")
    parser.add_argument("--task-ids", nargs="*", default=None, help="Optional explicit task slugs (e.g. canary)")
    parser.add_argument("--quota-wait-probes", type=int, default=12, help="30m probe count on quota hit (12 = 6h)")
    parser.add_argument("--quota-probe-interval", type=int, default=1800, help="Seconds between quota probes")
    parser.add_argument("--no-quota-wait", action="store_true", help="Exit immediately (code 2) on quota hit")
    parser.add_argument("--export-only", action="store_true")
    args = parser.parse_args(argv)

    all_slugs = discover_tb41_cpu63(args.dataset_cache)
    print(f"[tb41-cpu63] Discovered {len(all_slugs)} official TB-4.1 CPU-Only tasks", flush=True)

    args.jobs_dir.mkdir(parents=True, exist_ok=True)
    state_path = args.jobs_dir / "state.json"
    state = load_state(state_path)

    if args.export_only:
        summary = export_tb41_ledger(state, all_slugs, args.ledger_dir)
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

    if args.task_ids:
        known = set(all_slugs)
        unknown = [t for t in args.task_ids if t not in known]
        if unknown:
            raise SystemExit(f"Unknown TB-4.1 task slugs: {unknown}")
        target_slugs = list(args.task_ids)
    else:
        target_slugs = all_slugs[args.start_idx : args.limit]

    run_tag = time.strftime("%Y%m%d-%H%M%S")
    print(f"[slice] Running {len(target_slugs)} tasks serially (-n 1): {', '.join(target_slugs[:8])}{'...' if len(target_slugs) > 8 else ''}", flush=True)

    for idx, slug in enumerate(target_slugs, start=1):
        global_pos = all_slugs.index(slug) + 1
        print(f"\n--- [{idx}/{len(target_slugs)} | #{global_pos}/{len(all_slugs)}] {slug} ---", flush=True)
        quota_paused = False

        for arm in ("baekji", "codex"):
            cur = ((state.get("tasks") or {}).get(slug) or {}).get(arm)
            if (
                isinstance(cur, dict)
                and cur.get("trial_dir")
                and (
                    _classify_tb41_trial(Path(cur["trial_dir"]))["clean"]
                    or cur.get("terminal_after_retries") is True
                )
            ):
                print(f"[{slug}] arm={arm} already complete (reward={cur.get('reward')})", flush=True)
                continue

            attempt_n = 0
            while True:
                attempt_n += 1
                job_name = f"t{global_pos:02d}-{arm}-a{attempt_n}-{slug[:18]}-{run_tag}"
                cmd = build_tb41_harbor_command(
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
                info = (
                    _classify_tb41_trial(tdir)
                    if tdir
                    else {"exists": False, "clean": False, "quota_exhausted": False, "exception_type": "MissingResult"}
                )
                print(
                    f"[{slug}] arm={arm} attempt={attempt_n} rc={proc.returncode} wall={dt:.1f}s "
                    f"clean={info['clean']} reward={info.get('reward')} exc={info.get('exception_type')} "
                    f"quota={info['quota_exhausted']}",
                    flush=True,
                )

                if info["quota_exhausted"]:
                    if args.no_quota_wait or args.quota_wait_probes <= 0:
                        print(f"[PAUSED_QUOTA] Quota hit on {slug} ({arm}) with --no-quota-wait. Stopping safely.", flush=True)
                        quota_paused = True
                        break
                    unlocked = wait_for_quota_recovery(
                        baekji_bin=args.frozen_bin,
                        max_probes=args.quota_wait_probes,
                        interval_sec=args.quota_probe_interval,
                    )
                    if not unlocked:
                        print(
                            f"[PAUSED_QUOTA] Quota remained blocked after {args.quota_wait_probes} probes on {slug} ({arm}). "
                            "Preserving all completed 1:1 pairs and stopping safely.",
                            flush=True,
                        )
                        quota_paused = True
                        break
                    # Quota unlocked: retry this exact unfinished arm without saving failed trial
                    continue

                if info["clean"]:
                    state.setdefault("tasks", {}).setdefault(slug, {})[arm] = {
                        "trial_dir": info["trial_dir"],
                        "reward": info["reward"],
                        "exception_type": info["exception_type"],
                    }
                    save_state(state_path, state)
                    break

                # Transient infra error or unexpected non-zero exit: allow 1 clean serial retry
                if attempt_n < 2:
                    print(f"[{slug}] arm={arm} non-clean ({info.get('exception_type')}), retrying once serially...", flush=True)
                    continue

                if info.get("exists") and info.get("exception_type") not in TRANSIENT_INFRA_EXCEPTIONS:
                    state.setdefault("tasks", {}).setdefault(slug, {})[arm] = {
                        "trial_dir": info["trial_dir"],
                        "reward": float(info.get("reward") or 0.0),
                        "exception_type": info.get("exception_type"),
                        "terminal_after_retries": True,
                    }
                    save_state(state_path, state)
                break

            if quota_paused:
                break

        removed, df_line = cleanup_bench_docker_resources(baseline_images)
        summary = export_tb41_ledger(state, all_slugs, args.ledger_dir)
        print(
            f"[progress] paired={summary['paired']}/{len(all_slugs)} "
            f"baekji={summary['arms'].get('baekji', {}).get('passed', 0)} "
            f"codex={summary['arms'].get('codex', {}).get('passed', 0)} "
            f"cost_b=${summary['arms'].get('baekji', {}).get('cost_usd', 0.0):.3f} "
            f"cost_c=${summary['arms'].get('codex', {}).get('cost_usd', 0.0):.3f} | "
            f"rm_img={removed} | {df_line}",
            flush=True,
        )
        if quota_paused:
            return 2

    final_summary = export_tb41_ledger(state, all_slugs, args.ledger_dir)
    print("\n=== TB-4.1 CPU-63 GPT-6.3 ASTRA #HIGH SUMMARY ===", flush=True)
    print(json.dumps(final_summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
