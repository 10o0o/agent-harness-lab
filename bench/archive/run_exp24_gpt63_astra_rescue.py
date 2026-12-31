#!/usr/bin/env python3
"""Exp 24: GPT-6.3 Astra Rescue Benchmark on all 4 tasks where GPT-6.2 medium failed unanimously in exp19.

Targets the 4 unanimous exp19 failures (100% deterministic container verifiers):
  1. `ssb-ba-baseurl`    (Senior SWE-bench, GPT-6.2 6/7)
  2. `ssb-prefect-rec`   (Senior SWE-bench, GPT-6.2 2/4)
  3. `tb-git-web`        (TB-2.0 Hard, GPT-6.2 0/1)
  4. `fb-xarray-chunks`  (FeatureBench Lv1, GPT-6.2 ah 11/18 / codex 9/18)

Compares 2 arms concurrently per task (`--workers 2`) inside identical `bwrap` cleanrooms:
  - `ah-astra`:          Rust `ah` (`openai-codex/gpt-6.3-astra#medium`, `async_bash=true`, `shadow_verify=false`)
  - `codex-cli-astra`:   Stock `Codex CLI 0.180.0` (`gpt-6.3-astra`, effort `medium`, overlap-aware breakdown)

Cleans ONLY each task's Docker image immediately after its 2 arms finish (never global prune).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace as dc_replace
import json
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

ARCHIVE_DIR = Path(__file__).resolve().parent
BENCH_DIR = ARCHIVE_DIR.parent
REPO_ROOT = BENCH_DIR.parent
for _p in (str(ARCHIVE_DIR), str(BENCH_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from adapters.base import BENCH_CACHE_ROOT
from adapters.featurebench import FeatureBenchAdapter
from adapters.senior_swebench import SeniorSweBenchAdapter
from adapters.tbench import TerminalBenchAdapter
from core.ledger import load_price_sheet
from core.models import TaskInstance
from run_exp12_hard_2026_benchmarks import check_disk_headroom
from run_exp15_interleaved_latency_audit import run_codex_with_trace
from run_exp18_rust_harness_vs_pi_and_codex import DEFAULT_RUST_BIN, run_rust_with_trace
from run_exp19_hard_discriminating_ab import cleanup_task_image, format_judge_detail

FAIL4_SPECS: tuple[tuple[str, str, str], ...] = (
    ("ssb-ba-baseurl", "senior_swebench", "better-auth-fix-resolve-dynamic-baseurl"),
    ("ssb-prefect-rec", "senior_swebench", "prefect-fix-task-run-recorder"),
    ("tb-git-web", "tbench", "configure-git-webserver"),
    ("fb-xarray-chunks", "featurebench", "pydata__xarray.97f3a746.test_backends_chunks.fa55f68a.lv1"),
)
DEFAULT_ARMS = ("ah-astra", "codex-cli-astra")
ASTRA_MODEL_ID = "gpt-6.3-astra"
ASTRA_MODEL_KEY = "openai-codex/gpt-6.3-astra"


def write_summary(
    out_dir: Path,
    records: list[dict[str, Any]],
    effort: str = "medium",
    model_id: str = ASTRA_MODEL_ID,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        f"# 실험 24: `{model_id}` (`#{effort}`) 구제 검증 — `exp19` `GPT-6.2` 전원 FAIL 4과제",
        "",
        "| 과제 | 출처 | 비교군 | 당락 | 세부채점 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | 추론토큰 | `tok/s` | Async | 비용 |",
        "| :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in records:
        lg = r["ledger"]
        tb = r["trace_summary"]
        tok = lg.get("tokens") or {}
        llm_s = float(tb.get("llm_total", tb.get("llm_est_total", 0.0)))
        ovh = float(
            tb.get(
                "startup_gaps_shutdown",
                round(float(tb.get("startup", 0.0)) + float(tb.get("shutdown", 0.0)), 2),
            )
        )
        reas_tok = int(tok.get("reasoning", 0))
        out_tot = int(tok.get("output", 0)) + reas_tok
        tps = float(tb.get("pure_non_overlap_tps", (out_tot / llm_s) if llm_s > 0 else 0.0))
        ok = "**PASS**" if r["judge"]["passed"] else ("TO" if r.get("timed_out") else "FAIL")
        det_str = format_judge_detail(r["judge"])
        lines.append(
            f"| `{r['short']}` | `{r['dataset']}` | `{r['arm']}` | {ok} | `{det_str}` | "
            f"`{r['duration_sec']:.1f}s` | `{llm_s:.1f}s` | `{float(tb.get('tools_total', 0.0)):.1f}s` | "
            f"`{ovh:.2f}s` | `{lg['parent_steps']}` | `{lg['parent_max_context_tokens']:,}` | "
            f"`{reas_tok:,}` | `{tps:.1f}` | `{tb.get('async_detached_count', 0)}` | `${lg['run_cost_usd']:.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exp 24: GPT-6.3 Astra rescue A/B on exp19 4 unanimous failures.")
    parser.add_argument("--rust-bin", default=str(DEFAULT_RUST_BIN))
    parser.add_argument("--model-id", default=ASTRA_MODEL_ID)
    parser.add_argument("--effort", default="medium")
    parser.add_argument("--arms", default=",".join(DEFAULT_ARMS))
    parser.add_argument("--tasks", default="")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--timeout-sec", type=int, default=900)
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results/exp24-gpt63-astra-rescue"))
    args = parser.parse_args(argv)

    rust_bin = Path(args.rust_bin).resolve()
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    if any(a.startswith("ah-") for a in arms) and not rust_bin.is_file():
        print(f"Rust binary not found at {rust_bin}", file=sys.stderr)
        return 2

    specs = FAIL4_SPECS
    if args.tasks.strip():
        wanted = {t.strip() for t in args.tasks.split(",") if t.strip()}
        specs = tuple(s for s in FAIL4_SPECS if s[0] in wanted or s[2] in wanted)

    ssb_ad = SeniorSweBenchAdapter()
    tb_ad = TerminalBenchAdapter()
    fb_ad = FeatureBenchAdapter()
    adapter_map: dict[str, Any] = {
        "senior_swebench": ssb_ad,
        "tbench": tb_ad,
        "featurebench": fb_ad,
    }
    task_index: dict[str, dict[str, TaskInstance]] = {
        "senior_swebench": {t.task_id: t for t in ssb_ad.load_tasks(preset="full")},
        "tbench": {t.task_id: t for t in tb_ad.load_tasks(preset="full")},
        "featurebench": {t.task_id: t for t in fb_ad.load_tasks(preset="full")},
    }

    out_dir = Path(args.out_dir).resolve()
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    price_sheet = load_price_sheet(BENCH_DIR / "price_sheet.json")
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)

    results_path = out_dir / "results.json"
    records: list[dict[str, Any]] = json.loads(results_path.read_text(encoding="utf-8")) if results_path.is_file() else []
    done_keys = {(str(r["short"]), str(r["arm"])) for r in records}
    prepare_lock = threading.Lock()
    model_id = str(args.model_id).strip()
    model_key = model_id if "/" in model_id else f"openai-codex/{model_id}"
    bare_model_id = model_id.split("/", 1)[-1]
    model_spec = f"{model_key}#{args.effort}"

    for short, ds, tid in specs:
        pending = [a for a in arms if (short, a) not in done_keys]
        if not pending:
            print(f"[SKIP] {short} already completed", flush=True)
            continue

        check_disk_headroom(min_root_gb=40.0, min_tmp_gb=4.0)
        adapter = adapter_map[ds]
        base_task = task_index[ds][tid]
        task = dc_replace(base_task, timeout_sec=max(int(args.timeout_sec), int(base_task.timeout_sec)))
        print(f"\n=== EXP24 {short} ({ds}) | model={model_spec} | pending={pending} ===", flush=True)

        def _run_one(arm_name: str) -> dict[str, Any]:
            with tempfile.TemporaryDirectory(
                prefix=f"exp24-{short[:10]}-{arm_name[:8]}-", dir=str(work_parent)
            ) as td:
                run_root = Path(td)
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                with prepare_lock:
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    if arm_name.startswith("ah-"):
                        ex, tr = run_rust_with_trace(
                            rust_bin=rust_bin,
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            model_spec=model_spec,
                            model_key=model_key,
                            arm_name=arm_name,
                            async_bash=True,
                            shadow_verify=False,
                            transport="auto",
                        )
                    elif arm_name.startswith("codex-cli"):
                        ex, tr = run_codex_with_trace(
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            model_id=bare_model_id,
                            model_key=model_key,
                            effort=args.effort,
                        )
                    else:
                        raise ValueError(f"Unsupported arm: {arm_name}")
                    jr = adapter.score_patch_or_workspace(
                        task, ex["post_final_review_snapshot"], work_parent
                    )
                finally:
                    ws.cleanup()

            tpath = traces_dir / f"{short}__{arm_name}.trace.json"
            tpath.write_text(json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            lg = ex["ledger"]
            tb = tr["breakdown_sec"]
            rec = {
                "short": short,
                "dataset": ds,
                "task_id": tid,
                "arm": arm_name,
                "model_spec": model_spec,
                "duration_sec": ex["duration_sec"],
                "returncode": ex["returncode"],
                "timed_out": ex["timed_out"],
                "stderr_tail": ex["stderr_tail"],
                "judge": {
                    "passed": jr.passed,
                    "details": jr.details,
                    "output_tail": (jr.output_tail or "")[-1600:],
                },
                "ledger": lg,
                "trace_summary": tb,
                "trace_file": str(tpath.relative_to(REPO_ROOT)),
            }
            det_str = format_judge_detail(rec["judge"])
            reas_tok = int((lg.get("tokens") or {}).get("reasoning", 0))
            print(
                f"  [{short} | {arm_name}] {'PASS' if jr.passed else 'FAIL'} ({det_str}) "
                f"t={ex['duration_sec']:.1f}s steps={lg['parent_steps']} "
                f"peak={lg['parent_max_context_tokens']:,} reas={reas_tok:,} async={tb.get('async_detached_count', 0)} "
                f"cost=${lg['run_cost_usd']:.4f} err={bool(ex['stderr_tail'].strip())}",
                flush=True,
            )
            return rec

        try:
            with ThreadPoolExecutor(max_workers=max(1, min(args.workers, len(pending)))) as pool:
                futs = [pool.submit(_run_one, a) for a in pending]
                for fut in as_completed(futs):
                    rec = fut.result()
                    records.append(rec)
                    done_keys.add((rec["short"], rec["arm"]))
                    write_summary(out_dir, records, effort=args.effort, model_id=bare_model_id)
        finally:
            cleanup_task_image(ds, adapter, task)

    write_summary(out_dir, records, effort=args.effort, model_id=bare_model_id)
    print(f"\nDONE: {len(records)} total records -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
