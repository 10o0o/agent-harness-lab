#!/usr/bin/env python3
"""Official Harbor 0.32+ Interleaved Full-89 Runner & Ledger Exporter for Terminal-Bench 2.1 Verified.

Runs `baekji` (via `bench.harbor_baekji_agent:BaekjiAgent`) and official Harbor built-in
`deepseek-harness` (`@deepseek-ai/dsh@0.4.0-rc.2`) strictly through stock `harbor run`
across all 89 tasks of `terminal-bench/terminal-bench-2-1` in 9 alphabetical interleaved
batches (baekji batch -> dsh batch) with:
  - Resumable per-task state tracking (`state.json`)
  - Built-in Harbor transient retries (`--max-retries 3`)
  - Symmetric paired provider failover (`opencode-go` -> `vercel` for BOTH arms on a batch if
    OpenCode Go hits `ApiUsageLimitError`, keeping 100% provider parity across all 89 pairs)
  - Serial `-n 1` recovery pass for any residual infra/setup/rate-limit exceptions so
    unrecovered infra/429 errors = 0 across all 178 trials
  - Selective per-batch Docker image cleanup protecting host baseline images and containers
  - Normalized ledger exporter (`bench/results/exp37-harbor-tb21-full89-baekji-vs-dsh/`)
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
import os
import re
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

from core.dsh_runner import load_host_api_keys
from core.ledger import compute_token_cost_usd, load_price_sheet
from harbor_baekji_agent import convert_baekji_jsonl_to_atif

DATASET_ID = "terminal-bench/terminal-bench-2-1"
DEFAULT_DATASET_CACHE = Path.home() / ".cache/agent-harness-bench/datasets/terminal-bench-2-1"
DEFAULT_JOBS_DIR = Path.home() / ".cache/agent-harness-bench/harbor-tb21-full89"
DEFAULT_FROZEN_BIN = Path.home() / ".cache/agent-harness-bench/frozen/baekji-harbor-musl"
DEFAULT_DSH_BUNDLE = Path.home() / ".cache/agent-harness-bench/frozen/dsh-0.4.0-rc.2-bundle"
DEFAULT_DSH_SHIM = Path.home() / ".cache/agent-harness-bench/frozen/dsh-0.4.0-rc.2-shim"
DEFAULT_LEDGER_DIR = REPO_ROOT / "bench/results/exp37-harbor-tb21-full89-baekji-vs-dsh"

BAEKJI_VERSION = "0.0.6"
DSH_VERSION = "0.4.0-rc.2"

PROVIDER_CONFIGS: dict[str, dict[str, str]] = {
    "opencode-go": {
        "baekji_model": "opencode-go/deepseek-v4.1-flash#high",
        "dsh_model": "deepseek/deepseek-v4.1-flash",
        "dsh_base_url": "https://opencode.ai/inference/go/openai/v1",
        "dsh_api_key_name": "OPENCODE_API_KEY",
        "dsh_api_format": "openai_chat_completions",
        "price_key": "opencode-go/deepseek-v4.1-flash",
    },
    "vercel": {
        "baekji_model": "vercel/deepseek/deepseek-v4.1-flash-1214#high",
        "dsh_model": "vercel/deepseek/deepseek-v4.1-flash-1214",
        "dsh_base_url": "https://ai-gateway.vercel.sh",
        "dsh_api_key_name": "AI_GATEWAY_API_KEY",
        "dsh_api_format": "anthropic_messages",
        "price_key": "vercel/deepseek/deepseek-v4.1-flash-1214",
    },
}

RETRY_EXCEPTIONS: tuple[str, ...] = (
    "ApiRateLimitError",
    "NetworkConnectionError",
    "ApiConnectionClosedError",
    "ApiInternalServerError",
)

# Exceptions that represent valid scored benchmark outcomes rather than infra failure.
VALID_OUTCOME_EXCEPTIONS: frozenset[str] = frozenset({"AgentTimeoutError"})

# Exceptions indicating subscription/account quota exhaustion requiring paired provider failover.
QUOTA_EXCEPTION_TYPES: frozenset[str] = frozenset({"ApiUsageLimitError"})

# Infra/transient errors that must NOT be finalized as scored agent outcomes.
TRANSIENT_INFRA_EXCEPTIONS: frozenset[str] = frozenset(
    {
        "ApiUsageLimitError",
        "ApiRateLimitError",
        "NetworkConnectionError",
        "ApiConnectionClosedError",
        "ApiInternalServerError",
        "ApiOverloadedError",
        "AgentSetupTimeoutError",
        "EnvironmentStartTimeoutError",
        "MissingResult",
        "CorruptResult",
    }
)

PROTECTED_IMAGE_SUBSTRINGS: tuple[str, ...] = (
    "n8n",
    "postgres",
    "kant",
    "golang:1.22-alpine",
)


def discover_tb21_tasks(dataset_cache: Path = DEFAULT_DATASET_CACHE) -> list[str]:
    """Return sorted list of all 89 TB-2.1 task slugs, downloading task specs if needed."""
    root = dataset_cache / "terminal-bench-2-1"
    if not root.is_dir() or len(list(root.glob("*/task.toml"))) < 80:
        dataset_cache.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            ["harbor", "datasets", "download", DATASET_ID, "--output-dir", str(dataset_cache)],
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Failed to download {DATASET_ID} (exit {proc.returncode})")
    if not root.is_dir():
        root = dataset_cache
    slugs = sorted(p.parent.name for p in root.glob("*/task.toml"))
    if not slugs:
        raise RuntimeError(f"No task.toml files found under {dataset_cache}")
    return slugs


def partition_batches(items: list[str], num_batches: int = 9) -> list[list[str]]:
    """Split `items` into `num_batches` contiguous slices (approx 10 items each for 89 tasks)."""
    if num_batches <= 1:
        return [list(items)]
    n = len(items)
    base, rem = divmod(n, num_batches)
    out: list[list[str]] = []
    idx = 0
    for i in range(num_batches):
        size = base + (1 if i < rem else 0)
        if size > 0:
            out.append(items[idx : idx + size])
            idx += size
    return out


def _parse_iso_duration(block: dict[str, Any] | None) -> float:
    if not isinstance(block, dict):
        return 0.0
    s, e = block.get("started_at"), block.get("finished_at")
    if not isinstance(s, str) or not isinstance(e, str):
        return 0.0
    try:
        dt_s = datetime.fromisoformat(s.replace("Z", "+00:00"))
        dt_e = datetime.fromisoformat(e.replace("Z", "+00:00"))
        return max(0.0, (dt_e - dt_s).total_seconds())
    except ValueError:
        return 0.0


def _snapshot_docker_image_ids() -> set[str]:
    proc = subprocess.run(
        ["docker", "images", "--no-trunc", "--format", "{{.ID}}\t{{.Repository}}:{{.Tag}}"],
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return set()
    ids: set[str] = set()
    for line in proc.stdout.splitlines():
        parts = line.split("\t", 1)
        if len(parts) != 2:
            continue
        img_id, repo_tag = parts[0].strip(), parts[1].strip().lower()
        if any(tok in repo_tag for tok in ("alexgshaw/", "laude-institute/", "terminal-bench", "hb__")):
            continue
        if img_id:
            ids.add(img_id)
    return ids


def _running_container_image_ids() -> set[str]:
    proc = subprocess.run(
        ["docker", "ps", "--format", "{{.Image}}"],
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return set()
    refs = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    ids: set[str] = set()
    for ref in refs:
        insp = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{.Id}}", ref],
            text=True,
            capture_output=True,
            check=False,
        )
        if insp.returncode == 0 and insp.stdout.strip():
            ids.add(insp.stdout.strip())
    return ids


def cleanup_bench_docker_images(baseline_image_ids: set[str]) -> tuple[int, str]:
    """Remove only non-baseline, non-protected, unused benchmark Docker images + build cache."""
    in_use = _running_container_image_ids()
    protected = set(baseline_image_ids) | in_use

    proc = subprocess.run(
        ["docker", "images", "--no-trunc", "--format", "{{.ID}}\t{{.Repository}}:{{.Tag}}"],
        text=True,
        capture_output=True,
        check=False,
    )
    removed = 0
    if proc.returncode == 0:
        seen_ids: set[str] = set()
        for line in proc.stdout.splitlines():
            parts = line.split("\t", 1)
            if len(parts) != 2:
                continue
            img_id, repo_tag = parts[0].strip(), parts[1].strip()
            if not img_id or img_id in protected or img_id in seen_ids:
                continue
            low = repo_tag.lower()
            if any(tok in low for tok in PROTECTED_IMAGE_SUBSTRINGS):
                continue
            seen_ids.add(img_id)
            rm = subprocess.run(["docker", "rmi", "-f", img_id], capture_output=True, check=False)
            if rm.returncode == 0:
                removed += 1

    subprocess.run(
        ["docker", "builder", "prune", "-f", "--filter", "until=5m"],
        capture_output=True,
        check=False,
    )
    df = subprocess.run(["df", "-h", "/"], text=True, capture_output=True, check=False)
    df_line = df.stdout.splitlines()[-1] if df.stdout.splitlines() else ""
    return removed, df_line


def effective_batch_concurrency(
    batch_slugs: list[str],
    dataset_cache: Path,
    requested_n: int,
    mem_limit_mb: int = 16384,
) -> tuple[int, int]:
    """Return `(effective_n, top_k_mem_mb)` auto-throttling high-memory batches to `<= 2`."""
    root = dataset_cache / "terminal-bench-2-1"
    if not root.is_dir():
        root = dataset_cache
    mems: list[int] = []
    for slug in batch_slugs:
        toml_path = root / slug / "task.toml"
        mem = 2048
        if toml_path.is_file():
            try:
                cfg = tomllib.loads(toml_path.read_text(encoding="utf-8"))
                env_cfg = cfg.get("environment")
                if isinstance(env_cfg, dict) and env_cfg.get("memory_mb") is not None:
                    mem = int(env_cfg["memory_mb"])
            except Exception:
                pass
        mems.append(mem)
    mems.sort(reverse=True)
    top_k = sum(mems[: max(1, requested_n)])
    if requested_n > 2 and top_k > mem_limit_mb:
        return 2, top_k
    return requested_n, top_k


def build_harbor_command(
    *,
    arm: str,
    provider: str,
    task_slugs: list[str],
    jobs_dir: Path,
    job_name: str,
    n_concurrent: int,
    max_retries: int = 3,
    setup_timeout_mult: float = 3.0,
    dsh_bundle: Path | None = None,
    dsh_shim: Path | None = None,
) -> list[str]:
    cfg = PROVIDER_CONFIGS[provider]
    cmd = [
        "harbor",
        "run",
        "-d",
        DATASET_ID,
    ]
    for slug in task_slugs:
        cmd.extend(["-i", f"terminal-bench/{slug}"])

    if arm == "baekji":
        cmd.extend(
            [
                "--agent",
                "bench.harbor_baekji_agent:BaekjiAgent",
                "--model",
                cfg["baekji_model"],
                "--ak",
                f"version={BAEKJI_VERSION}",
            ]
        )
    elif arm == "dsh":
        cmd.extend(
            [
                "--agent",
                "deepseek-harness",
                "--model",
                cfg["dsh_model"],
                "--base-url",
                cfg["dsh_base_url"],
                "--api-key-name",
                cfg["dsh_api_key_name"],
                "--api-format",
                cfg["dsh_api_format"],
                "--effort",
                "high",
                "--ak",
                f"version={DSH_VERSION}",
                "--ak",
                "disable_web_search=true",
                "--ak",
                "enable_vision=true",
                "--ak",
                "context_window=250000",
                "--ak",
                "max_tokens=65536",
            ]
        )
        if dsh_bundle is not None and dsh_shim is not None and dsh_bundle.is_dir() and (dsh_shim / "bin/dsh").is_file():
            mounts_payload = [
                {
                    "type": "bind",
                    "source": str(dsh_bundle.resolve()),
                    "target": "/opt/harbor-dsh-bundle",
                    "read_only": True,
                },
                {
                    "type": "bind",
                    "source": str(dsh_shim.resolve()),
                    "target": "/root/.local/node",
                    "read_only": True,
                },
            ]
            cmd.extend(["--mounts", json.dumps(mounts_payload, separators=(",", ":"))])
    else:
        raise ValueError(f"Unsupported arm: {arm}")

    cmd.extend(
        [
            "-n",
            str(n_concurrent),
            "--cpus",
            "auto",
            "--memory",
            "auto",
            "--delete",
            "--agent-setup-timeout-multiplier",
            str(setup_timeout_mult),
            "--max-retries",
            str(max_retries),
        ]
    )
    for exc_name in RETRY_EXCEPTIONS:
        cmd.extend(["--retry-include", exc_name])
    cmd.extend(["-y", "-q", "-o", str(jobs_dir), "--job-name", job_name])
    return cmd


def _build_child_env(frozen_bin: Path) -> dict[str, str]:
    keys = load_host_api_keys()
    if not keys.get("opencode-go") and not keys.get("vercel"):
        raise RuntimeError("No OPENCODE_API_KEY or AI_GATEWAY_API_KEY available via load_host_api_keys()")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT)
    env["BAEKJI_LOCAL_BIN"] = str(frozen_bin)
    if keys.get("opencode-go"):
        env["OPENCODE_API_KEY"] = keys["opencode-go"]
    if keys.get("vercel"):
        env["AI_GATEWAY_API_KEY"] = keys["vercel"]
    return env


def _classify_trial(trial_dir: Path) -> dict[str, Any]:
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

    # Check exception message and agent logs for unrecovered quota exhaustion strings
    log_tail = ""
    for cand in (trial_dir / "agent/baekji.stderr.log", trial_dir / "agent/dsh-events.jsonl"):
        if cand.is_file():
            try:
                log_tail += "\n" + cand.read_text(encoding="utf-8", errors="ignore")[-4000:]
            except OSError:
                pass
    combined_err = (exc_msg + "\n" + log_tail).lower()
    quota_hit = exc_type in QUOTA_EXCEPTION_TYPES or any(
        k in combined_err for k in ("gousagelimit", "usage_limit_reached", "insufficient_quota", "quota exhausted")
    )
    vr = tr.get("verifier_result")
    rewards = vr.get("rewards") if isinstance(vr, dict) else None
    reward_val = float(rewards.get("reward", 0.0)) if isinstance(rewards, dict) and rewards.get("reward") is not None else 0.0

    # A trial is clean if exception_type is None OR AgentTimeoutError AND verifier finished (or timeout scored 0)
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


def _scan_job_trials(job_dir: Path) -> dict[str, Path]:
    """Map task slug -> latest trial dir inside a Harbor job directory."""
    found: dict[str, list[Path]] = {}
    if not job_dir.is_dir():
        return {}
    for rpath in sorted(job_dir.glob("*/result.json")):
        tdir = rpath.parent
        slug = tdir.name.split("__", 1)[0]
        try:
            tr = json.loads(rpath.read_text(encoding="utf-8"))
            tn = tr.get("task_name")
            if isinstance(tn, str) and tn.strip():
                slug = tn.strip().split("/")[-1]
        except Exception:
            pass
        found.setdefault(slug, []).append(tdir)
    # Pick best trial per slug (prefer clean, else latest mtime)
    out: dict[str, Path] = {}
    for slug, dirs in found.items():
        dirs_sorted = sorted(dirs, key=lambda d: d.stat().st_mtime)
        clean_dirs = [d for d in dirs_sorted if _classify_trial(d)["clean"]]
        out[slug] = clean_dirs[-1] if clean_dirs else dirs_sorted[-1]
    return out


def load_state(state_path: Path) -> dict[str, Any]:
    if state_path.is_file():
        try:
            return json.loads(state_path.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return {"tasks": {}, "batch_providers": {}}


def save_state(state_path: Path, state: dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(state_path)


def _probe_vercel_tps(frozen_bin: Path, env: dict[str, str]) -> float:
    """Quick 1-turn live probe on Vercel AI Gateway to log current decoding TPS."""
    t0 = time.monotonic()
    proc = subprocess.run(
        [
            str(frozen_bin),
            "--mode",
            "json",
            "--no-hooks",
            "--model",
            PROVIDER_CONFIGS["vercel"]["baekji_model"],
            "--max-steps",
            "1",
            "--prompt=Write a 400-word technical explanation of TCP congestion control in plain prose.",
        ],
        env=env,
        text=True,
        capture_output=True,
        timeout=120,
        check=False,
    )
    dt = max(0.1, time.monotonic() - t0)
    out_tok = 0
    for line in proc.stdout.splitlines():
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") in {"message_end", "turn_end"}:
            msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
            u = msg.get("usage") if isinstance(msg.get("usage"), dict) else ev.get("usage")
            if isinstance(u, dict):
                out_tok += int(u.get("output") or u.get("output_tokens") or 0) + int(
                    u.get("reasoning") or u.get("reasoning_tokens") or 0
                )
    return out_tok / dt if out_tok > 0 else 0.0


def _parse_dsh_events_fallback(events_path: Path) -> dict[str, Any]:
    """Fallback metrics parser directly from `dsh-events.jsonl` when `trajectory.json` is absent."""
    total_prompt = 0
    total_completion = 0
    total_cached = 0
    total_cache_write = 0
    peak_context = 0
    steps = 0
    reasoning_chars = 0
    tool_counts: dict[str, int] = {}

    if not events_path.is_file():
        return {
            "steps": 0,
            "input_tokens": 0,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
            "output_tokens": 0,
            "reasoning_tokens": 0,
            "reasoning_chars": 0,
            "peak_context_tokens": 0,
            "tool_counts": {},
        }

    for line in events_path.read_text(encoding="utf-8", errors="replace").split("\n"):
        s = line.strip()
        if not s.startswith("{"):
            continue
        try:
            ev = json.loads(s)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        etype = ev.get("type")
        if etype == "thinking" and isinstance(ev.get("text"), str):
            reasoning_chars += len(ev["text"])
        elif etype == "tool_call":
            fn = str(ev.get("tool") or ev.get("name") or "unknown")
            tool_counts[fn] = tool_counts.get(fn, 0) + 1
        elif etype == "status" and ev.get("phase") == "step_end":
            u = ev.get("usage")
            if isinstance(u, dict):
                steps += 1
                raw_in = int(u.get("inputTokens") or u.get("input") or 0)
                cr = int(u.get("cacheReadTokens") or u.get("cachedInputTokens") or u.get("cacheRead") or 0)
                cw = int(u.get("cacheWriteTokens") or u.get("cacheWrite") or 0)
                out = int(u.get("outputTokens") or u.get("output") or 0)
                prompt_tok = raw_in + cr + cw if ("inputTokens" in u or "input" in u) else max(raw_in, cr) + cw
                total_prompt += prompt_tok
                total_completion += out
                total_cached += cr
                total_cache_write += cw
                if prompt_tok > peak_context:
                    peak_context = prompt_tok

    uncached_in = max(0, total_prompt - total_cached - total_cache_write)
    return {
        "steps": steps,
        "input_tokens": uncached_in,
        "cache_read_tokens": total_cached,
        "cache_write_tokens": total_cache_write,
        "output_tokens": total_completion,
        "reasoning_tokens": 0,
        "reasoning_chars": reasoning_chars,
        "peak_context_tokens": peak_context,
        "tool_counts": tool_counts,
    }


def extract_trial_metrics(trial_dir: Path, arm: str, provider: str, price_sheet: dict[str, Any]) -> dict[str, Any]:
    """Extract normalized metrics and compact trace summary from a Harbor trial directory."""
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
            model_name=PROVIDER_CONFIGS[provider]["baekji_model"],
        )

    steps = 0
    total_prompt = 0
    total_cached = 0
    total_cache_write = 0
    total_completion = 0
    reasoning_tokens = 0
    reasoning_chars = 0
    peak_context = 0
    tool_counts: dict[str, int] = {}

    if isinstance(traj, dict) and isinstance(traj.get("steps"), list):
        for s in traj["steps"]:
            if not isinstance(s, dict):
                continue
            if s.get("source") == "agent":
                steps += 1
                rc = s.get("reasoning_content")
                if isinstance(rc, str):
                    reasoning_chars += len(rc)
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
                    cw = int(ex.get("cache_write_tokens") or 0)
                    reas = int(ex.get("reasoning_tokens") or 0)
                    total_prompt += p
                    total_completion += c
                    total_cached += cr
                    total_cache_write += cw
                    reasoning_tokens += reas
                    if p > peak_context:
                        peak_context = p
        fm = traj.get("final_metrics") if isinstance(traj.get("final_metrics"), dict) else {}
        if total_prompt == 0 and fm:
            total_prompt = int(fm.get("total_prompt_tokens") or 0)
            total_completion = int(fm.get("total_completion_tokens") or 0)
            total_cached = int(fm.get("total_cached_tokens") or 0)
            fex = fm.get("extra") if isinstance(fm.get("extra"), dict) else {}
            total_cache_write = int(fex.get("total_cache_write_tokens") or fex.get("cache_write_tokens") or 0)
            reasoning_tokens = int(fex.get("reasoning_tokens") or 0)
            if peak_context == 0:
                peak_context = int(fex.get("peak_context_tokens") or 0)
        uncached_in = max(0, total_prompt - total_cached - total_cache_write)
    elif arm == "dsh" and (agent_dir / "dsh-events.jsonl").is_file():
        fb = _parse_dsh_events_fallback(agent_dir / "dsh-events.jsonl")
        steps = fb["steps"]
        uncached_in = fb["input_tokens"]
        total_cached = fb["cache_read_tokens"]
        total_cache_write = fb["cache_write_tokens"]
        total_completion = fb["output_tokens"]
        reasoning_tokens = fb["reasoning_tokens"]
        reasoning_chars = fb["reasoning_chars"]
        peak_context = fb["peak_context_tokens"]
        tool_counts = fb["tool_counts"]
    else:
        ar = tr.get("agent_result") if isinstance(tr.get("agent_result"), dict) else {}
        total_prompt = int(ar.get("n_input_tokens") or 0)
        total_cached = int(ar.get("n_cache_tokens") or 0)
        total_completion = int(ar.get("n_output_tokens") or 0)
        uncached_in = max(0, total_prompt - total_cached)

    price_key = PROVIDER_CONFIGS[provider]["price_key"]
    models_map = price_sheet.get("models") if isinstance(price_sheet.get("models"), dict) else price_sheet
    price_entry = models_map.get(price_key) if isinstance(models_map, dict) else None
    priced = isinstance(price_entry, dict)
    tok_dict = {
        "input": uncached_in,
        "output": total_completion,
        "reasoning": 0,  # Already included in total_completion for both baekji & dsh ATIF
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
        "dataset": "harbor_tbench_2_1",
        "task_id": slug,
        "arm": arm,
        "agent_version": str(agent_info.get("version") or (BAEKJI_VERSION if arm == "baekji" else DSH_VERSION)),
        "active_provider": provider,
        "model_key": price_key,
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
                "reasoning_chars": reasoning_chars,
                "cache_read": total_cached,
                "cache_write": total_cache_write,
            },
            "total_tokens": total_tok,
            "cache_hit_pct": cache_hit_pct,
            "run_cost_usd": round(cost_usd, 6),
            "unpriced_models": [] if priced else [price_key],
            "tool_counts": tool_counts,
        },
    }

    trace_summary = {
        "task_id": slug,
        "arm": arm,
        "active_provider": provider,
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


def exact_mcnemar_p(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2**n)
    return min(1.0, 2.0 * tail)


def export_normalized_ledger(
    state: dict[str, Any],
    all_slugs: list[str],
    out_dir: Path,
) -> dict[str, Any]:
    """Build normalized `results.json`, `summary.md`, and compact `traces/*.trace.json`."""
    price_sheet = load_price_sheet()
    out_dir.mkdir(parents=True, exist_ok=True)
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    missing: list[tuple[str, str]] = []
    for slug in all_slugs:
        t_entry = (state.get("tasks") or {}).get(slug) or {}
        for arm in ("baekji", "dsh"):
            a_entry = t_entry.get(arm)
            if not isinstance(a_entry, dict) or not a_entry.get("trial_dir"):
                missing.append((slug, arm))
                continue
            tdir = Path(a_entry["trial_dir"])
            if not (tdir / "result.json").is_file():
                missing.append((slug, arm))
                continue
            provider = str(a_entry.get("provider") or "opencode-go")
            extracted = extract_trial_metrics(tdir, arm, provider, price_sheet)
            records.append(extracted["record"])
            (traces_dir / f"{slug}__{arm}.trace.json").write_text(
                json.dumps(extracted["trace_summary"], indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

    records.sort(key=lambda r: (r["task_id"], 0 if r["arm"] == "baekji" else 1))
    (out_dir / "results.json").write_text(
        json.dumps(records, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    by_task: dict[str, dict[str, dict[str, Any]]] = {}
    for r in records:
        by_task.setdefault(r["task_id"], {})[r["arm"]] = r
    paired_ids = sorted(tid for tid, m in by_task.items() if "baekji" in m and "dsh" in m)

    b_only = sum(
        1
        for tid in paired_ids
        if by_task[tid]["baekji"]["judge"]["passed"] and not by_task[tid]["dsh"]["judge"]["passed"]
    )
    d_only = sum(
        1
        for tid in paired_ids
        if not by_task[tid]["baekji"]["judge"]["passed"] and by_task[tid]["dsh"]["judge"]["passed"]
    )
    both_pass = sum(
        1
        for tid in paired_ids
        if by_task[tid]["baekji"]["judge"]["passed"] and by_task[tid]["dsh"]["judge"]["passed"]
    )
    both_fail = len(paired_ids) - both_pass - b_only - d_only
    p_val = exact_mcnemar_p(b_only, d_only)
    prov_match = sum(
        1
        for tid in paired_ids
        if by_task[tid]["baekji"]["active_provider"] == by_task[tid]["dsh"]["active_provider"]
    )

    lines = [
        "# exp37 Official Harbor 0.32.0 Terminal-Bench 2.1 Verified Full-89 (baekji vs dsh)",
        "",
        f"- **Dataset:** `{DATASET_ID}` (`{len(all_slugs)}` tasks)",
        f"- **Completed Pairs:** `{len(paired_ids)}/{len(all_slugs)}` (`{len(records)}` trials, missing=`{len(missing)}`)",
        f"- **Provider Parity:** `{prov_match}/{len(paired_ids)}` (`{(prov_match / len(paired_ids) * 100.0) if paired_ids else 0.0:.1f}%`)",
        f"- **Paired Contingency:** both PASS `{both_pass}`, baekji-only `{b_only}`, dsh-only `{d_only}`, both FAIL `{both_fail}` (Exact McNemar two-sided `p = {p_val:.4f}`)",
        "",
        "## Arm Summary (Paired Tasks)",
        "",
        "| Arm | Version | Passed | Rate | Agent Exec Time | Agent Setup Time | Total Trial Time | Avg Peak Context | Total Steps | Total Cost | Vercel Runs |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    arm_stats: dict[str, dict[str, Any]] = {}
    for arm in ("baekji", "dsh"):
        rows = [by_task[tid][arm] for tid in paired_ids]
        if not rows:
            continue
        passed = sum(1 for r in rows if r["judge"]["passed"])
        rate = passed / len(rows) * 100.0
        exec_s = sum(float(r["duration_sec"]) for r in rows)
        setup_s = sum(float(r["agent_setup_sec"]) for r in rows)
        tot_s = sum(float(r["total_trial_sec"]) for r in rows)
        avg_pk = sum(int(r["ledger"]["parent_max_context_tokens"]) for r in rows) / len(rows)
        tot_st = sum(int(r["ledger"]["parent_steps"]) for r in rows)
        tot_c = sum(float(r["ledger"]["run_cost_usd"]) for r in rows)
        v_cnt = sum(1 for r in rows if r["active_provider"] == "vercel")
        ver = rows[0]["agent_version"]
        arm_stats[arm] = {
            "passed": passed,
            "total": len(rows),
            "rate": rate,
            "exec_s": exec_s,
            "setup_s": setup_s,
            "total_s": tot_s,
            "avg_peak": avg_pk,
            "steps": tot_st,
            "cost_usd": tot_c,
            "vercel_runs": v_cnt,
        }
        lines.append(
            f"| `{arm}` | `{ver}` | `{passed}/{len(rows)}` | `{rate:.1f}%` | `{exec_s:.1f}s` | "
            f"`{setup_s:.1f}s` | `{tot_s:.1f}s` | `{avg_pk:,.0f}` | `{tot_st}` | `${tot_c:.4f}` | `{v_cnt}` |"
        )

    lines.extend(
        [
            "",
            "## Per-Task Details",
            "",
            "| Task | Arm | Provider | Outcome | Exception | Agent Exec | Agent Setup | Steps | Peak Context | Cost |",
            "| :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in records:
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r["timed_out"] else "FAIL")
        exc_s = r["exception_type"] or "-"
        lines.append(
            f"| `{r['task_id']}` | `{r['arm']}` | `{r['active_provider']}` | {ok} | `{exc_s}` | "
            f"`{r['duration_sec']:.1f}s` | `{r['agent_setup_sec']:.1f}s` | `{r['ledger']['parent_steps']}` | "
            f"`{r['ledger']['parent_max_context_tokens']:,}` | `${r['ledger']['run_cost_usd']:.4f}` |"
        )

    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "paired": len(paired_ids),
        "records": len(records),
        "missing": len(missing),
        "provider_match": prov_match,
        "b_only": b_only,
        "d_only": d_only,
        "both_pass": both_pass,
        "both_fail": both_fail,
        "p_value": p_val,
        "arms": arm_stats,
    }


def _run_harbor_subset(
    *,
    arm: str,
    provider: str,
    slugs: list[str],
    jobs_dir: Path,
    job_name: str,
    n_concurrent: int,
    env: dict[str, str],
    dsh_bundle: Path | None = None,
    dsh_shim: Path | None = None,
) -> tuple[int, dict[str, dict[str, Any]]]:
    cmd = build_harbor_command(
        arm=arm,
        provider=provider,
        task_slugs=slugs,
        jobs_dir=jobs_dir,
        job_name=job_name,
        n_concurrent=n_concurrent,
        dsh_bundle=dsh_bundle,
        dsh_shim=dsh_shim,
    )
    print(f"[harbor] START {job_name}: arm={arm} provider={provider} n={len(slugs)} conc={n_concurrent}", flush=True)
    t0 = time.monotonic()
    proc = subprocess.run(cmd, env=env, check=False)
    dt = time.monotonic() - t0
    trials = _scan_job_trials(jobs_dir / job_name)
    classified = {slug: _classify_trial(tdir) for slug, tdir in trials.items()}
    clean_cnt = sum(1 for v in classified.values() if v["clean"])
    pass_cnt = sum(1 for v in classified.values() if v["clean"] and v.get("reward", 0.0) >= 1.0 and v["exception_type"] is None)
    quota_cnt = sum(1 for v in classified.values() if v["quota_exhausted"])
    print(
        f"[harbor] END   {job_name}: rc={proc.returncode} wall={dt:.1f}s clean={clean_cnt}/{len(slugs)} pass={pass_cnt} quota={quota_cnt}",
        flush=True,
    )
    return proc.returncode, classified


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run official Harbor 0.32.0 Terminal-Bench 2.1 Verified Full-89 (baekji vs dsh) interleaved."
    )
    parser.add_argument("--dataset-cache", type=Path, default=DEFAULT_DATASET_CACHE)
    parser.add_argument("--jobs-dir", type=Path, default=DEFAULT_JOBS_DIR)
    parser.add_argument("--frozen-bin", type=Path, default=DEFAULT_FROZEN_BIN)
    parser.add_argument("--dsh-bundle", type=Path, default=DEFAULT_DSH_BUNDLE)
    parser.add_argument("--dsh-shim", type=Path, default=DEFAULT_DSH_SHIM)
    parser.add_argument("--no-dsh-prewarm", action="store_true", help="Disable read-only dsh bundle mounts")
    parser.add_argument("--ledger-dir", type=Path, default=DEFAULT_LEDGER_DIR)
    parser.add_argument("--n-concurrent", type=int, default=4)
    parser.add_argument("--mem-limit-mb", type=int, default=16384)
    parser.add_argument("--num-batches", type=int, default=9)
    parser.add_argument("--primary-provider", choices=["opencode-go", "vercel"], default="opencode-go")
    parser.add_argument("--start-batch", type=int, default=1, help="1-indexed batch to start from")
    parser.add_argument("--end-batch", type=int, default=0, help="1-indexed batch to stop at (0=all)")
    parser.add_argument("--export-only", action="store_true", help="Skip execution and only export normalized ledger")
    parser.add_argument("--recovery-rounds", type=int, default=2, help="Serial -n 1 recovery passes for infra errors")
    args = parser.parse_args(argv)

    if args.n_concurrent < 1 or args.n_concurrent > 4:
        raise SystemExit("--n-concurrent must be between 1 and 4")

    all_slugs = discover_tb21_tasks(args.dataset_cache)
    print(f"[tb21] Discovered {len(all_slugs)} tasks from {DATASET_ID}", flush=True)

    args.jobs_dir.mkdir(parents=True, exist_ok=True)
    state_path = args.jobs_dir / "state.json"
    state = load_state(state_path)

    if args.export_only:
        summary = export_normalized_ledger(state, all_slugs, args.ledger_dir)
        print(json.dumps(summary, indent=2), flush=True)
        return 0

    if not args.frozen_bin.is_file():
        raise SystemExit(f"Frozen baekji binary not found: {args.frozen_bin}")

    env = _build_child_env(args.frozen_bin)
    dsh_bundle = None if args.no_dsh_prewarm else args.dsh_bundle
    dsh_shim = None if args.no_dsh_prewarm else args.dsh_shim
    if dsh_bundle and dsh_shim and dsh_bundle.is_dir() and (dsh_shim / "bin/dsh").is_file():
        print(f"[prewarm] Enabled read-only dsh bundle mounts: {dsh_bundle} + {dsh_shim}", flush=True)
    else:
        dsh_bundle = None
        dsh_shim = None
        print("[prewarm] Disabled (dsh will install Node/npm inside each container)", flush=True)

    baseline_images = _snapshot_docker_image_ids()
    print(f"[hygiene] Snapshotted {len(baseline_images)} baseline host Docker images (protected)", flush=True)

    batches = partition_batches(all_slugs, args.num_batches)
    end_b = args.end_batch if args.end_batch > 0 else len(batches)
    active_provider = args.primary_provider
    run_tag = time.strftime("%Y%m%d-%H%M%S")

    for b_idx, batch_slugs in enumerate(batches, start=1):
        if b_idx < args.start_batch or b_idx > end_b:
            continue
        batch_key = f"b{b_idx:02d}"
        batch_prov = state.setdefault("batch_providers", {}).get(batch_key) or active_provider
        eff_conc, top_mem_mb = effective_batch_concurrency(
            batch_slugs, args.dataset_cache, args.n_concurrent, args.mem_limit_mb
        )
        print(
            f"\n==================== BATCH {b_idx}/{len(batches)} ({len(batch_slugs)} tasks, provider={batch_prov}, conc={eff_conc}, top_mem={top_mem_mb}MB) ====================",
            flush=True,
        )
        print(f"[batch {batch_key}] tasks: {', '.join(batch_slugs)}", flush=True)

        switched_to_vercel = False
        latest_attempts: dict[tuple[str, str], dict[str, Any]] = {}
        for attempt in range(2):
            state["batch_providers"][batch_key] = batch_prov
            save_state(state_path, state)
            quota_triggered = False

            for arm in ("baekji", "dsh"):
                pending: list[str] = []
                for slug in batch_slugs:
                    cur = ((state.get("tasks") or {}).get(slug) or {}).get(arm)
                    if (
                        isinstance(cur, dict)
                        and cur.get("provider") == batch_prov
                        and cur.get("trial_dir")
                        and (
                            _classify_trial(Path(cur["trial_dir"]))["clean"]
                            or cur.get("terminal_after_retries") is True
                        )
                    ):
                        continue
                    pending.append(slug)

                if not pending:
                    print(f"[batch {batch_key}] arm={arm} already complete ({len(batch_slugs)}/{len(batch_slugs)})", flush=True)
                    continue

                job_name = f"{batch_key}-{arm}-{batch_prov}-{run_tag}-a{attempt}"
                _, classified = _run_harbor_subset(
                    arm=arm,
                    provider=batch_prov,
                    slugs=pending,
                    jobs_dir=args.jobs_dir,
                    job_name=job_name,
                    n_concurrent=eff_conc,
                    env=env,
                    dsh_bundle=dsh_bundle,
                    dsh_shim=dsh_shim,
                )
                for slug, info in classified.items():
                    latest_attempts[(slug, arm)] = info
                    if info["quota_exhausted"]:
                        quota_triggered = True
                    if info["clean"]:
                        state.setdefault("tasks", {}).setdefault(slug, {})[arm] = {
                            "provider": batch_prov,
                            "trial_dir": info["trial_dir"],
                            "reward": info["reward"],
                            "exception_type": info["exception_type"],
                        }
                save_state(state_path, state)

                if quota_triggered and batch_prov == "opencode-go":
                    print(f"[quota] OpenCode Go ApiUsageLimitError detected in {batch_key} ({arm})!", flush=True)
                    break

            if quota_triggered and batch_prov == "opencode-go" and not switched_to_vercel:
                tps = _probe_vercel_tps(args.frozen_bin, env)
                print(f"[quota] Switching batch {batch_key} (BOTH arms) to vercel (live probe TPS={tps:.1f} tok/s)", flush=True)
                batch_prov = "vercel"
                active_provider = "vercel"
                switched_to_vercel = True
                latest_attempts.clear()
                # Clear opencode-go entries for this batch so BOTH arms run symmetrically on vercel
                for slug in batch_slugs:
                    for arm in ("baekji", "dsh"):
                        cur = ((state.get("tasks") or {}).get(slug) or {}).get(arm)
                        if isinstance(cur, dict) and cur.get("provider") != "vercel":
                            state["tasks"][slug].pop(arm, None)
                save_state(state_path, state)
                continue
            break

        # Immediate per-batch serial recovery for any infra/setup/429/non-zero failure in this batch
        for r_round in range(1, args.recovery_rounds + 1):
            missing_pairs: list[tuple[str, str]] = []
            for slug in batch_slugs:
                for arm in ("baekji", "dsh"):
                    cur = ((state.get("tasks") or {}).get(slug) or {}).get(arm)
                    if not (
                        isinstance(cur, dict)
                        and cur.get("provider") == batch_prov
                        and cur.get("trial_dir")
                        and (
                            _classify_trial(Path(cur["trial_dir"]))["clean"]
                            or cur.get("terminal_after_retries") is True
                        )
                    ):
                        missing_pairs.append((slug, arm))
            if not missing_pairs:
                break
            print(
                f"[recovery {batch_key} r{r_round}] Retrying {len(missing_pairs)} failed/missing trials serially (-n 1)",
                flush=True,
            )
            for slug, arm in missing_pairs:
                job_name = f"{batch_key}-rec{r_round}-{arm}-{slug[:20]}-{run_tag}"
                _, classified = _run_harbor_subset(
                    arm=arm,
                    provider=batch_prov,
                    slugs=[slug],
                    jobs_dir=args.jobs_dir,
                    job_name=job_name,
                    n_concurrent=1,
                    env=env,
                    dsh_bundle=dsh_bundle,
                    dsh_shim=dsh_shim,
                )
                info = classified.get(slug)
                if info:
                    latest_attempts[(slug, arm)] = info
                    if info["clean"]:
                        state.setdefault("tasks", {}).setdefault(slug, {})[arm] = {
                            "provider": batch_prov,
                            "trial_dir": info["trial_dir"],
                            "reward": info["reward"],
                            "exception_type": info["exception_type"],
                        }
                        save_state(state_path, state)

        # Finalize any persistent agent-side non-zero exit (non-infra/non-quota) after all retries
        # so 178/178 records are preserved with missing=0 and exact exception_type recorded.
        finalized_terminal = 0
        for slug in batch_slugs:
            for arm in ("baekji", "dsh"):
                cur = ((state.get("tasks") or {}).get(slug) or {}).get(arm)
                if isinstance(cur, dict) and cur.get("provider") == batch_prov and cur.get("trial_dir"):
                    continue
                info = latest_attempts.get((slug, arm))
                if (
                    info
                    and info.get("exists")
                    and info.get("trial_dir")
                    and not info.get("quota_exhausted")
                    and info.get("exception_type") not in TRANSIENT_INFRA_EXCEPTIONS
                ):
                    state.setdefault("tasks", {}).setdefault(slug, {})[arm] = {
                        "provider": batch_prov,
                        "trial_dir": info["trial_dir"],
                        "reward": float(info.get("reward") or 0.0),
                        "exception_type": info.get("exception_type"),
                        "terminal_after_retries": True,
                    }
                    finalized_terminal += 1
        if finalized_terminal:
            save_state(state_path, state)
            print(
                f"[finalize {batch_key}] Recorded {finalized_terminal} terminal agent-exit trial(s) after retries (missing=0 guard)",
                flush=True,
            )

        # Clean up benchmark Docker images after each batch and export incremental ledger
        removed, df_line = cleanup_bench_docker_images(baseline_images)
        print(f"[hygiene {batch_key}] Removed {removed} benchmark Docker images | disk: {df_line}", flush=True)
        summary = export_normalized_ledger(state, all_slugs, args.ledger_dir)
        print(
            f"[progress {batch_key}] paired={summary['paired']}/{len(all_slugs)} "
            f"baekji={summary['arms'].get('baekji', {}).get('passed', 0)} "
            f"dsh={summary['arms'].get('dsh', {}).get('passed', 0)} "
            f"prov_match={summary['provider_match']}/{summary['paired']}",
            flush=True,
        )

    final_summary = export_normalized_ledger(state, all_slugs, args.ledger_dir)
    print("\n=== FINAL HARBOR TB-2.1 FULL-89 SUMMARY ===", flush=True)
    print(json.dumps(final_summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
