#!/usr/bin/env python3
"""4-Way Harness Footprint & Minimal 1-Turn Prompt-Tax Benchmark.

Measures on the exact same machine for `baekji`, `codex-cli`, `dsh`, and `opencode`:
  1. Cold startup latency (`--version`, 15 runs after 1 warmup -> min / median / p95 / mean ms)
  2. Peak RSS memory (MB): cold `--version` peak RSS (5-run median) & live 1-turn active RSS
  3. Disk footprint (MB): primary binary size & full install directory size
  4. External runtime dependencies: dynamic shared libs (`ldd`) & Node/npm package counts
  5. Minimal 1-turn prompt tax (`"Reply with ONLY OK"` in an empty cleanroom git repo):
     - DeepSeek tokenizer apples-to-apples (`opencode-go/deepseek-v4.1-flash#high`): `baekji` vs `dsh` vs `opencode`
     - OpenAI tokenizer apples-to-apples (`gpt-6.2-sol#medium`): `baekji` vs `codex-cli`
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCH_DIR.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from core.dsh_runner import DEFAULT_DSH_BIN, run_dsh_with_trace
from core.ledger import load_price_sheet
from core.models import TaskInstance, WorkspaceHandle
from run_exp15_interleaved_latency_audit import run_codex_with_trace
from run_exp18_rust_harness_vs_pi_and_codex import DEFAULT_RUST_BIN, run_rust_with_trace
from run_l1_micro_eval import run_opencode_vanilla_with_trace

MINIMAL_PROMPT = "Reply with ONLY OK. Do not run any tools."


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    xs = sorted(values)
    idx = (len(xs) - 1) * (p / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return xs[lo]
    return xs[lo] + (xs[hi] - xs[lo]) * (idx - lo)


def _dir_size_bytes(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    if not path.is_dir():
        return 0
    out = subprocess.run(["du", "-sb", str(path)], capture_output=True, text=True, check=False)
    if out.returncode == 0 and out.stdout.strip():
        try:
            return int(out.stdout.strip().split()[0])
        except ValueError:
            pass
    total = 0
    for root, _, files in os.walk(path):
        for fn in files:
            fp = Path(root) / fn
            try:
                if not fp.is_symlink():
                    total += fp.stat().st_size
            except OSError:
                pass
    return total


def _count_ldd_libs(binary: Path) -> list[str]:
    out = subprocess.run(["ldd", str(binary)], capture_output=True, text=True, check=False)
    if out.returncode != 0:
        return []
    libs: list[str] = []
    for line in out.stdout.splitlines():
        s = line.strip()
        if not s or "linux-vdso" in s or "ld-linux" in s:
            continue
        tok = s.split()[0]
        if tok:
            libs.append(tok)
    return libs


def _measure_cold_startup(cmd: list[str], runs: int = 15) -> dict[str, Any]:
    # 1 warmup to avoid page-cache outlier bias while still measuring process spawn cold start
    warm = subprocess.run(cmd, capture_output=True, text=True, check=False)
    version_text = (warm.stdout or warm.stderr or "").strip().splitlines()[0] if (warm.stdout or warm.stderr) else ""
    times_ms: list[float] = []
    for _ in range(runs):
        t0 = time.perf_counter()
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        times_ms.append((time.perf_counter() - t0) * 1000.0)

    rss_kb_samples: list[int] = []
    time_bin = Path("/usr/bin/time")
    if time_bin.is_file():
        for _ in range(5):
            proc = subprocess.run(
                [str(time_bin), "-f", "%M", *cmd],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            lines = [ln.strip() for ln in (proc.stderr or "").splitlines() if ln.strip().isdigit()]
            if lines:
                rss_kb_samples.append(int(lines[-1]))

    return {
        "version": version_text,
        "runs": runs,
        "samples_ms": [round(x, 2) for x in times_ms],
        "min_ms": round(min(times_ms), 2),
        "median_ms": round(statistics.median(times_ms), 2),
        "p95_ms": round(_percentile(times_ms, 95.0), 2),
        "mean_ms": round(statistics.mean(times_ms), 2),
        "cold_max_rss_mb": round(statistics.median(rss_kb_samples) / 1024.0, 2) if rss_kb_samples else None,
    }


def inspect_harness_static(name: str) -> dict[str, Any]:
    if name == "baekji":
        p = Path(DEFAULT_RUST_BIN).resolve()
        libs = _count_ldd_libs(p)
        return {
            "harness": "baekji",
            "cmd": [str(p), "--version"],
            "resolved_path": str(p),
            "primary_binary_mb": round(p.stat().st_size / (1024 * 1024), 2),
            "install_dir_mb": round(p.stat().st_size / (1024 * 1024), 2),
            "runtime_stack": "Native Rust (ELF)",
            "external_runtime_count": 0,
            "external_runtimes": [],
            "dynamic_so_count": len(libs),
            "dynamic_so_libs": libs,
            "npm_package_count": 0,
        }
    if name == "opencode":
        p = Path(shutil.which("opencode") or (Path.home() / ".opencode/bin/opencode")).resolve()
        libs = _count_ldd_libs(p)
        return {
            "harness": "opencode",
            "cmd": [str(p), "--version"],
            "resolved_path": str(p),
            "primary_binary_mb": round(p.stat().st_size / (1024 * 1024), 2),
            "install_dir_mb": round(_dir_size_bytes(p.parent) / (1024 * 1024), 2),
            "runtime_stack": "Bundled Bun/JS ELF",
            "external_runtime_count": 0,
            "external_runtimes": [],
            "dynamic_so_count": len(libs),
            "dynamic_so_libs": libs,
            "npm_package_count": 0,
        }
    if name == "codex-cli":
        entry = Path(shutil.which("codex") or "/usr/local/bin/codex").resolve()
        pkg_root = entry.parent.parent
        native_candidates = list(pkg_root.rglob("bin/codex"))
        primary_mb = (
            round(native_candidates[0].stat().st_size / (1024 * 1024), 2)
            if native_candidates
            else round(entry.stat().st_size / (1024 * 1024), 2)
        )
        npm_pkgs = len(list((pkg_root / "node_modules").rglob("package.json"))) if (pkg_root / "node_modules").is_dir() else 0
        return {
            "harness": "codex-cli",
            "cmd": [str(entry), "--version"],
            "resolved_path": str(entry),
            "primary_binary_mb": primary_mb,
            "install_dir_mb": round(_dir_size_bytes(pkg_root) / (1024 * 1024), 2),
            "runtime_stack": "Node.js launcher + Rust/musl binary",
            "external_runtime_count": 1,
            "external_runtimes": ["node"],
            "dynamic_so_count": 0,
            "dynamic_so_libs": [],
            "npm_package_count": npm_pkgs,
        }
    if name == "dsh":
        entry = Path(DEFAULT_DSH_BIN).resolve()
        pkg_root = Path.home() / ".local/lib/dsh"
        if not pkg_root.is_dir():
            pkg_root = entry.parent.parent
        npm_pkgs = len(list((pkg_root / "node_modules").rglob("package.json"))) if (pkg_root / "node_modules").is_dir() else 0
        return {
            "harness": "dsh",
            "cmd": [str(entry), "--version"],
            "resolved_path": str(entry),
            "primary_binary_mb": round(entry.stat().st_size / (1024 * 1024), 4),
            "install_dir_mb": round(_dir_size_bytes(pkg_root) / (1024 * 1024), 2),
            "runtime_stack": "Node.js + npm dependency tree",
            "external_runtime_count": 1,
            "external_runtimes": ["node"],
            "dynamic_so_count": 0,
            "dynamic_so_libs": [],
            "npm_package_count": npm_pkgs,
        }
    raise ValueError(f"Unknown harness: {name}")


def _make_empty_git_workspace(root: Path) -> WorkspaceHandle:
    repo = root / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
    (repo / "README.md").write_text("# empty\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(repo), check=True)
    subprocess.run(
        ["git", "-c", "user.name=bench", "-c", "user.email=bench@example.invalid", "commit", "-q", "-m", "init"],
        cwd=str(repo),
        check=True,
    )
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(repo), text=True).strip()
    return WorkspaceHandle(repo_dir=repo, base_commit=sha)


def _extract_first_turn_tokens(ledger: dict[str, Any]) -> dict[str, Any]:
    tok = (ledger or {}).get("tokens") or {}
    first_in = int((ledger or {}).get("first_turn_input_tokens") or 0)
    peak = int((ledger or {}).get("parent_max_context_tokens") or 0)
    if first_in == 0:
        first_in = peak or (int(tok.get("input", 0)) + int(tok.get("cache_read", 0)) + int(tok.get("cache_write", 0)))
    return {
        "first_turn_input_tokens": first_in,
        "peak_context_tokens": peak or first_in,
        "steps": int((ledger or {}).get("parent_steps") or 0),
        "input_tokens": int(tok.get("input", 0)),
        "cache_read_tokens": int(tok.get("cache_read", 0)),
        "output_tokens": int(tok.get("output", 0)),
        "reasoning_tokens": int(tok.get("reasoning", 0)),
        "cost_usd": round(float((ledger or {}).get("run_cost_usd") or 0.0), 6),
    }


def measure_1turn_prompt_tax(
    harness: str,
    model_family: str,
    price_sheet: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    task = TaskInstance(
        task_id=f"footprint-1turn-{harness}-{model_family}",
        dataset="footprint",
        tier=1,
        category="footprint",
        title="Minimal 1-turn prompt tax",
        prompt=MINIMAL_PROMPT,
        verify_cmd="true",
        timeout_sec=120,
        metadata={},
    )
    with tempfile.TemporaryDirectory(prefix=f"footprint-{harness}-") as tmp:
        run_root = Path(tmp)
        ws = _make_empty_git_workspace(run_root / "ws")
        trial_home = run_root / "home"
        trial_home.mkdir(parents=True, exist_ok=True)
        staging = run_root / "staging"
        staging.mkdir(parents=True, exist_ok=True)

        if harness == "baekji" and model_family == "deepseek":
            # Try OpenCode Go first, fallback to Vercel if needed
            for spec, key in (
                ("opencode-go/deepseek-v4.1-flash#high", "opencode-go/deepseek-v4.1-flash"),
                ("vercel/deepseek/deepseek-v4.1-flash-1214#high", "vercel/deepseek/deepseek-v4.1-flash-1214"),
            ):
                exec_res, _ = run_rust_with_trace(
                    rust_bin=DEFAULT_RUST_BIN,
                    task=task,
                    run_root=run_root,
                    trial_home=trial_home,
                    workspace=ws,
                    price_sheet=price_sheet,
                    model_spec=spec,
                    model_key=key,
                    arm_name="baekji-deepseek",
                    async_bash=True,
                    shadow_verify=False,
                )
                stats = _extract_first_turn_tokens(exec_res["ledger"])
                if stats["first_turn_input_tokens"] > 0:
                    return {"harness": harness, "model_family": model_family, "model": spec, "duration_sec": round(exec_res["duration_sec"], 2), **stats}
            return {"harness": harness, "model_family": model_family, "error": "zero_tokens"}

        if harness == "dsh" and model_family == "deepseek":
            exec_res, _ = run_dsh_with_trace(
                dsh_bin=DEFAULT_DSH_BIN,
                task=task,
                run_root=run_root,
                trial_home=trial_home,
                workspace=ws,
                price_sheet=price_sheet,
                primary_provider="opencode-go",
                fallback_provider="vercel",
                reasoning="high",
            )
            stats = _extract_first_turn_tokens(exec_res["ledger"])
            return {
                "harness": harness,
                "model_family": model_family,
                "model": f"{exec_res.get('active_provider', 'opencode-go')}/deepseek-v4.1-flash#high",
                "duration_sec": round(exec_res["duration_sec"], 2),
                **stats,
            }

        if harness == "opencode" and model_family == "deepseek":
            exec_res, _ = run_opencode_vanilla_with_trace(
                task=task,
                run_root=run_root,
                trial_home=trial_home,
                workspace=ws,
                price_sheet=price_sheet,
                model_spec="opencode-go/deepseek-v4.1-flash#high",
                model_key="opencode-go/deepseek-v4.1-flash",
                staging_cache=staging,
                incremental_ledger=True,
            )
            stats = _extract_first_turn_tokens(exec_res["ledger"])
            return {
                "harness": harness,
                "model_family": model_family,
                "model": "opencode-go/deepseek-v4.1-flash#high",
                "duration_sec": round(exec_res["duration_sec"], 2),
                **stats,
            }

        if harness == "baekji" and model_family == "gpt62":
            exec_res, _ = run_rust_with_trace(
                rust_bin=DEFAULT_RUST_BIN,
                task=task,
                run_root=run_root,
                trial_home=trial_home,
                workspace=ws,
                price_sheet=price_sheet,
                model_spec="openai-codex/gpt-6.2-sol#medium",
                model_key="openai-codex/gpt-6.2-sol",
                arm_name="baekji-gpt62",
                async_bash=True,
                shadow_verify=False,
            )
            stats = _extract_first_turn_tokens(exec_res["ledger"])
            return {
                "harness": harness,
                "model_family": model_family,
                "model": "openai-codex/gpt-6.2-sol#medium",
                "duration_sec": round(exec_res["duration_sec"], 2),
                **stats,
            }

        if harness == "codex-cli" and model_family == "gpt62":
            exec_res, _ = run_codex_with_trace(
                task=task,
                run_root=run_root,
                trial_home=trial_home,
                workspace=ws,
                price_sheet=price_sheet,
            )
            stats = _extract_first_turn_tokens(exec_res["ledger"])
            return {
                "harness": harness,
                "model_family": model_family,
                "model": "openai-codex/gpt-6.2-sol#medium",
                "duration_sec": round(exec_res["duration_sec"], 2),
                **stats,
            }

    raise ValueError(f"Unsupported combo: {harness} / {model_family}")


def render_summary(payload: dict[str, Any]) -> str:
    lines = [
        "# 4대 코딩 에이전트 하네스 기초 체급 & 1턴 프롬프트 세금 실측 (`footprint-4way`)",
        "",
        f"- **측정 시각:** `{payload['measured_at']}`",
        f"- **측정 환경:** 동일 호스트 Linux x86_64, 콜드 기동 `--version` {payload['startup_runs']}회(워밍업 1회 제외), 1턴 프롬프트 `\"{MINIMAL_PROMPT}\"` (빈 Git 클린룸 저장소)",
        "",
        "## 1. 바이너리 · 기동 속도 · 메모리 · 의존성 비교",
        "",
        "| 하네스 | 버전 | 런타임 스택 | 콜드 기동 중앙값 | 콜드 기동 p95 | 콜드 최대 RSS | 설치 크기 (주 바이너리) | 외부 런타임 / npm 패키지 / 공유 라이브러리 |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |",
    ]
    for h in payload["harnesses"]:
        rss = f"`{h['startup']['cold_max_rss_mb']:.1f} MB`" if h["startup"]["cold_max_rss_mb"] is not None else "N/A"
        deps = f"외부 런타임 `{h['external_runtime_count']}` · npm `{h['npm_package_count']}` · `.so` `{h['dynamic_so_count']}`"
        lines.append(
            f"| **`{h['harness']}`** | `{h['startup']['version']}` | {h['runtime_stack']} | "
            f"`{h['startup']['median_ms']:.1f} ms` | `{h['startup']['p95_ms']:.1f} ms` | {rss} | "
            f"`{h['install_dir_mb']:.1f} MB` (`{h['primary_binary_mb']:.1f} MB`) | {deps} |"
        )

    lines.extend(
        [
            "",
            "## 2. 최소 1턴 입력 토큰 (시스템 프롬프트 + 도구 스키마 세금)",
            "",
            "| 토크나이저 / 모델 군 | 하네스 | 1턴 입력 토큰 | `baekji` 대비 배율 | 소요 시간 | 비용 |",
            "| :--- | :--- | ---: | ---: | ---: | ---: |",
        ]
    )
    by_fam: dict[str, list[dict[str, Any]]] = {}
    for row in payload["prompt_tax"]:
        by_fam.setdefault(row["model_family"], []).append(row)

    for fam, rows in by_fam.items():
        base = next((r["first_turn_input_tokens"] for r in rows if r["harness"] == "baekji" and r.get("first_turn_input_tokens")), 0)
        for r in rows:
            tok = int(r.get("first_turn_input_tokens") or 0)
            ratio = f"`{tok / base:.2f}x`" if (base > 0 and tok > 0) else "N/A"
            lines.append(
                f"| `{fam}` (`{r.get('model', '')}`) | **`{r['harness']}`** | `{tok:,}` tok | {ratio} | "
                f"`{r.get('duration_sec', 0.0):.2f}s` | `${r.get('cost_usd', 0.0):.5f}` |"
            )

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure 4-way harness footprint and 1-turn prompt tax.")
    parser.add_argument("--runs", type=int, default=15)
    parser.add_argument("--skip-live-tax", action="store_true")
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/footprint-4way"))
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    price_sheet = load_price_sheet()

    harnesses: list[dict[str, Any]] = []
    for name in ("baekji", "codex-cli", "dsh", "opencode"):
        info = inspect_harness_static(name)
        info["startup"] = _measure_cold_startup(info["cmd"], runs=args.runs)
        harnesses.append(info)
        print(
            f"[footprint] {name:10s} median={info['startup']['median_ms']:6.1f}ms "
            f"p95={info['startup']['p95_ms']:6.1f}ms rss={info['startup']['cold_max_rss_mb']}MB "
            f"disk={info['install_dir_mb']}MB",
            flush=True,
        )

    prompt_tax: list[dict[str, Any]] = []
    if not args.skip_live_tax:
        combos = [
            ("baekji", "deepseek"),
            ("dsh", "deepseek"),
            ("opencode", "deepseek"),
            ("baekji", "gpt62"),
            ("codex-cli", "gpt62"),
        ]
        for h_name, fam in combos:
            print(f"[prompt-tax] measuring {h_name} on {fam}...", flush=True)
            row = measure_1turn_prompt_tax(h_name, fam, price_sheet)
            prompt_tax.append(row)
            print(
                f"[prompt-tax] {h_name:10s} ({fam:8s}) first_in={row.get('first_turn_input_tokens', 0):,} tok "
                f"t={row.get('duration_sec', 0):.2f}s",
                flush=True,
            )

    payload = {
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "startup_runs": args.runs,
        "harnesses": harnesses,
        "prompt_tax": prompt_tax,
    }
    (out_dir / "results.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(render_summary(payload), encoding="utf-8")
    print(f"Saved footprint results to {out_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
