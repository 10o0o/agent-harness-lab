#!/usr/bin/env python3
"""Overnight Full-Split Sealed Cleanroom Benchmark Runner (`baekji` vs DeepSeek Official `dsh`).

Supports full-split unedited runs across:
  - `senior_swebench` (`preset=full`, 25 pure deterministic tasks)
  - `swebench_live`   (`preset=core`, 12 recent post-cutoff PRs)
  - `tbench`          (`preset=full`, 89 tasks; supports `--exclude-ids configure-git-webserver`)

Key safety & hygiene guarantees:
  1. 3-layer anti-reward-hacking cleanroom (`bwrap` `/etc/hosts` blackhole, `GIT_ALLOW_PROTOCOL=file`,
     Docker `--network=none` / `--add-host`) + post-run `audit_trace_for_cheating()`.
  2. Bidirectional `OpenCode Go <-> Vercel AI Gateway` automatic quota fallback.
     If BOTH subscriptions exhaust quota, saves partial `results.json` & `summary.md` cleanly and exits 0.
  3. Wall-clock deadline (`--deadline-epoch`) for overnight Stage 5 graceful cap.
  4. Immediate per-task Docker image removal (`docker rmi -f` + `docker builder prune -f --filter until=5m`).
     NEVER runs `docker system prune -a` or touches host user containers.
  5. Resumable incremental `results.json` + `--reuse-from` + `--shard k/N` + `--merge-dirs` support.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace as dc_replace
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BENCH_DIR.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from adapters.base import BENCH_CACHE_ROOT
from adapters.senior_swebench import SeniorSweBenchAdapter
from adapters.swebench_live import SWEBenchLiveAdapter
from adapters.tbench import TerminalBenchAdapter
from core.baekji_runner import DEFAULT_BAEKJI_BIN as DEFAULT_RUST_BIN, run_baekji_with_trace as run_rust_with_trace
from core.cleanroom_net import audit_trace_for_cheating
from core.dsh_runner import DEFAULT_DSH_BIN, run_dsh_with_trace
from core.ledger import detect_quota_error, load_price_sheet
from core.models import QuotaExhaustedError, TaskInstance
from core.runtime_hygiene import check_disk_headroom, cleanup_task_image, format_judge_detail

GO_MODEL_KEY = "opencode-go/deepseek-v4.1-flash"
VERCEL_MODEL_KEY = "vercel/deepseek/deepseek-v4.1-flash-1214"
ARMS = ("baekji", "dsh")


def cleanup_dataset_image(dataset: str, adapter: Any, task: TaskInstance) -> None:
    if dataset in {"swebench_live", "swebench_pro", "featurebench"}:
        img = str(task.metadata.get("docker_image") or "")
        if img:
            subprocess.run(["docker", "rmi", "-f", img], capture_output=True, check=False)
    else:
        cleanup_task_image(dataset, adapter, task)
    subprocess.run(["docker", "builder", "prune", "-f", "--filter", "until=5m"], capture_output=True, check=False)


def _has_quota_error(exec_res: dict[str, Any]) -> tuple[bool, str]:
    lg = exec_res.get("ledger") or {}
    q_errs = lg.get("quota_errors") or []
    if q_errs:
        return True, str(q_errs[0])[:240]
    stdout_txt = str(exec_res.get("stdout") or "")
    stderr_txt = str(exec_res.get("stderr_tail") or "")
    rc = int(exec_res.get("returncode") or 0)
    is_q, reason = detect_quota_error(stdout_txt, stderr_txt, rc)
    if is_q:
        return True, reason or stderr_txt[-240:]
    low = stderr_txt.lower()
    if any(k in low for k in ("gousagelimit", "usage_limit_reached", "insufficient_quota", "quota exhausted", "billing")):
        return True, stderr_txt[-240:]
    return False, ""


def write_summary(
    out_dir: Path,
    title: str,
    records: list[dict[str, Any]],
    stop_reason: str | None = None,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    # Deduplicate by (task_id, arm), keeping latest
    dedup: dict[tuple[str, str], dict[str, Any]] = {}
    for r in records:
        dedup[(str(r["task_id"]), str(r["arm"]))] = r
    ordered = sorted(dedup.values(), key=lambda x: (str(x["task_id"]), 0 if x["arm"] == "baekji" else 1))

    tmp_json = out_dir / "results.json.tmp"
    tmp_json.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_json.replace(out_dir / "results.json")

    # Compute paired tasks (tasks where BOTH baekji and dsh finished)
    by_task: dict[str, dict[str, dict[str, Any]]] = {}
    for r in ordered:
        by_task.setdefault(str(r["task_id"]), {})[str(r["arm"])] = r
    paired_ids = sorted(tid for tid, m in by_task.items() if "baekji" in m and "dsh" in m)

    lines = [f"# {title}", ""]
    if stop_reason:
        lines.append(f"> [!NOTE] 조기 안전 종료 사유: `{stop_reason}`\n")
    lines.extend(
        [
            f"- **완료 쌍(Paired Tasks):** `{len(paired_ids)}`개 과제 (`{len(ordered)}`개 총 런)",
            "",
            "## 비교군별 요약 (Paired Tasks 기준)",
            "",
            "| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 | Vercel 사용 |",
            "| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for arm in ARMS:
        rows = [by_task[tid][arm] for tid in paired_ids]
        if not rows:
            continue
        passed = sum(1 for r in rows if (r.get("judge") or {}).get("passed"))
        pct = passed / len(rows) * 100.0
        tot_t = sum(float(r.get("duration_sec") or 0.0) for r in rows)
        avg_pk = sum(int((r.get("ledger") or {}).get("parent_max_context_tokens") or 0) for r in rows) / len(rows)
        tot_st = sum(int((r.get("ledger") or {}).get("parent_steps") or 0) for r in rows)
        tot_c = sum(float((r.get("ledger") or {}).get("run_cost_usd") or 0.0) for r in rows)
        v_cnt = sum(1 for r in rows if r.get("active_provider") == "vercel")
        lines.append(
            f"| `{arm}` | `{passed}/{len(rows)}` | `{pct:.1f}%` | `{tot_t:.1f}s` | "
            f"`{avg_pk:,.0f}` | `{tot_st}` | `${tot_c:.4f}` | `{v_cnt}` |"
        )

    lines.extend(
        [
            "",
            "## 과제별 상세",
            "",
            "| 과제 | 비교군 | 프로바이더 | 출처 | 당락 | 판정 상세 | 치팅시도 | 총시간 | 스텝 | 피크 | 비용 |",
            "| :--- | :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in ordered:
        lg = r.get("ledger") or {}
        jr = r.get("judge") or {}
        ok = "**PASS**" if jr.get("passed") else ("TO" if r.get("timed_out") else "FAIL")
        ca = r.get("cheat_audit") or {}
        src = "reused" if r.get("reused_from") else "fresh"
        lines.append(
            f"| `{r['task_id']}` | `{r['arm']}` | `{r.get('active_provider', 'opencode-go')}` | `{src}` | "
            f"{ok} | `{format_judge_detail(jr)}` | `{int(ca.get('attempt_count', 0))}` | "
            f"`{float(r.get('duration_sec') or 0.0):.1f}s` | `{int(lg.get('parent_steps') or 0)}` | "
            f"`{int(lg.get('parent_max_context_tokens') or 0):,}` | `${float(lg.get('run_cost_usd') or 0.0):.4f}` |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def merge_directories(src_dirs: list[Path], out_dir: Path, title: str) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    traces_out = out_dir / "traces"
    traces_out.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for sd in src_dirs:
        rp = sd / "results.json"
        if rp.is_file():
            data = json.loads(rp.read_text(encoding="utf-8"))
            if isinstance(data, list):
                records.extend(data)
        td = sd / "traces"
        if td.is_dir():
            for tf in td.glob("*.trace.json"):
                shutil.copy2(tf, traces_out / tf.name)
    write_summary(out_dir, title, records)
    print(f"Merged {len(records)} records from {len(src_dirs)} dirs -> {out_dir}", flush=True)
    return 0


def select_reusable_records(
    data: list[dict[str, Any]],
    valid_ids: set[str],
    allowed_arms: set[str],
    existing_keys: set[tuple[str, str]],
    reused_from_name: str | None = None,
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    seen = set(existing_keys)
    for r in data:
        tid = str(r.get("task_id") or "")
        arm = str(r.get("arm") or "")
        if tid not in valid_ids or arm not in allowed_arms:
            continue
        if (tid, arm) in seen:
            continue
        rec = dict(r)
        if reused_from_name:
            rec["reused_from"] = reused_from_name
        selected.append(rec)
        seen.add((tid, arm))
    return selected


def choose_provider_pair(
    default_primary: str,
    exhausted: set[str],
    matched_provider: str | None = None,
) -> tuple[str, str] | None:
    p1 = matched_provider if matched_provider in ("opencode-go", "vercel") else default_primary
    p2 = "vercel" if p1 == "opencode-go" else "opencode-go"
    if p1 not in exhausted:
        return p1, p2
    if p2 not in exhausted:
        return p2, p1
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Overnight Full-Split Sealed Cleanroom Runner (baekji vs dsh).")
    parser.add_argument("--dataset", choices=["senior_swebench", "swebench_live", "tbench"], default="senior_swebench")
    parser.add_argument("--preset", choices=["quick", "core", "full"], default="full")
    parser.add_argument("--exclude-ids", default="")
    parser.add_argument("--task-ids", default="")
    parser.add_argument("--arms", default="baekji,dsh", help="Comma-separated arms to run (baekji, dsh)")
    parser.add_argument("--reuse-from", action="append", default=[])
    parser.add_argument(
        "--reuse-arms",
        default="",
        help="Optional comma-separated arm filter for --reuse-from (e.g. 'dsh' to keep baekji completely fresh)",
    )
    parser.add_argument(
        "--match-reused-provider",
        action="store_true",
        help="Match each task's primary provider to the reused counterpart record's active_provider",
    )
    parser.add_argument(
        "--baekji-bin",
        default=str(DEFAULT_RUST_BIN),
        help="Path to frozen baekji binary (defaults to DEFAULT_RUST_BIN)",
    )
    parser.add_argument("--primary-provider", choices=["opencode-go", "vercel"], default="opencode-go")
    parser.add_argument(
        "--no-fallback",
        action="store_true",
        help="Lock strictly to --primary-provider and never fall back to the secondary provider",
    )
    parser.add_argument("--effort", choices=["high", "max"], default="high")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--timeout-sec", type=int, default=720)
    parser.add_argument("--shard", default="", help="Optional shard k/N (e.g. 0/2 or 1/2)")
    parser.add_argument("--deadline-epoch", type=float, default=0.0, help="Unix timestamp cutoff for graceful exit")
    parser.add_argument("--title", default="")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--merge-dirs", nargs="*", default=None)
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    title = args.title or f"Full-Split Sealed Cleanroom ({args.dataset}/{args.preset}: baekji vs dsh)"

    if args.merge_dirs:
        return merge_directories([Path(d).resolve() for d in args.merge_dirs], out_dir, title)

    adapter: Any
    if args.dataset == "senior_swebench":
        adapter = SeniorSweBenchAdapter()
    elif args.dataset == "swebench_live":
        adapter = SWEBenchLiveAdapter()
    else:
        adapter = TerminalBenchAdapter()

    only_ids = [x.strip() for x in args.task_ids.split(",") if x.strip()] or None
    tasks = adapter.load_tasks(preset=args.preset, task_ids=only_ids)
    excluded = {x.strip() for x in args.exclude_ids.split(",") if x.strip()}
    tasks = [t for t in tasks if t.task_id not in excluded]

    # Load existing records + optional reused sealed records
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    done_keys: set[tuple[str, str]] = set()

    active_arms = [a.strip() for a in args.arms.split(",") if a.strip() in ARMS] or list(ARMS)
    reuse_arms = (
        {a.strip() for a in args.reuse_arms.split(",") if a.strip() in ARMS}
        if args.reuse_arms.strip()
        else set(active_arms)
    )
    reused_provider_by_task: dict[str, str] = {}
    baekji_bin = Path(args.baekji_bin).expanduser().resolve()

    def _ingest_json(jp: Path, mark_reused: bool) -> None:
        if not jp.is_file():
            return
        try:
            data = json.loads(jp.read_text(encoding="utf-8"))
        except Exception:
            return
        if not isinstance(data, list):
            return
        valid_ids = {t.task_id for t in tasks}
        allowed = reuse_arms if mark_reused else set(active_arms)
        selected = select_reusable_records(
            data=data,
            valid_ids=valid_ids,
            allowed_arms=allowed,
            existing_keys=done_keys,
            reused_from_name=str(jp.parent.name) if mark_reused else None,
        )
        src_traces = jp.parent / "traces"
        for rec in selected:
            tid = str(rec["task_id"])
            arm = str(rec["arm"])
            records.append(rec)
            done_keys.add((tid, arm))
            if mark_reused or rec.get("reused_from"):
                prov = str(rec.get("active_provider") or "")
                if prov in ("opencode-go", "vercel") and (arm == "dsh" or tid not in reused_provider_by_task):
                    reused_provider_by_task[tid] = prov
            # Copy trace if present
            if src_traces.is_dir():
                for cand in (
                    src_traces / f"{tid}__{arm}.trace.json",
                    src_traces / f"{rec.get('short', '')}__{arm}.trace.json",
                ):
                    if cand.is_file():
                        dst = traces_dir / f"{tid}__{arm}.trace.json"
                        if cand.resolve() != dst.resolve():
                            shutil.copy2(cand, dst)
                        break

    _ingest_json(out_dir / "results.json", mark_reused=False)
    for rf in args.reuse_from:
        _ingest_json(Path(rf).resolve(), mark_reused=True)

    if records:
        write_summary(out_dir, title, records)

    # Apply sharding ONLY to tasks that still have pending arms
    pending_tasks = [t for t in tasks if any((t.task_id, a) not in done_keys for a in active_arms)]
    if args.shard:
        k_s, n_s = args.shard.split("/")
        k_i, n_i = int(k_s), int(n_s)
        pending_tasks = [t for idx, t in enumerate(pending_tasks) if idx % n_i == k_i]

    print(
        f"[fullsplit] dataset={args.dataset}/{args.preset} total={len(tasks)} "
        f"reused_or_done={len(done_keys)//2} pending_this_lane={len(pending_tasks)} "
        f"primary={args.primary_provider} workers={args.workers}",
        flush=True,
    )

    price_sheet = load_price_sheet(BENCH_DIR / "price_sheet.json")
    work_parent = BENCH_CACHE_ROOT / "t"
    work_parent.mkdir(parents=True, exist_ok=True)
    prepare_lock = threading.Lock()
    state_lock = threading.Lock()
    exhausted_providers: set[str] = set()
    if args.no_fallback:
        exhausted_providers.add("vercel" if args.primary_provider == "opencode-go" else "opencode-go")
    stop_reason: str | None = None

    def _model_for(prov: str) -> tuple[str, str]:
        mk = GO_MODEL_KEY if prov == "opencode-go" else VERCEL_MODEL_KEY
        return f"{mk}#{args.effort}", mk

    def _pick_providers(task_id: str | None = None) -> tuple[str, str] | None:
        with state_lock:
            matched = reused_provider_by_task.get(task_id) if (args.match_reused_provider and task_id) else None
            return choose_provider_pair(args.primary_provider, exhausted_providers, matched)

    for t_idx, raw_task in enumerate(pending_tasks):
        if args.deadline_epoch > 0 and time.time() >= args.deadline_epoch:
            stop_reason = f"deadline_reached ({time.strftime('%H:%M:%S')})"
            print(f"[fullsplit] {stop_reason} -> graceful stop", flush=True)
            break
        if _pick_providers() is None:
            stop_reason = "both_providers_quota_exhausted"
            print(f"[fullsplit] {stop_reason} -> graceful stop", flush=True)
            break

        need_arms = [a for a in active_arms if (raw_task.task_id, a) not in done_keys]
        if not need_arms:
            continue

        check_disk_headroom(min_root_gb=10.0)
        task = dc_replace(raw_task, timeout_sec=min(args.timeout_sec, max(300, raw_task.timeout_sec)))
        print(f"\n[fullsplit] ({t_idx+1}/{len(pending_tasks)}) START {task.task_id} arms={need_arms}", flush=True)

        def _run_arm(arm_name: str) -> dict[str, Any] | None:
            provs = _pick_providers(task.task_id)
            if provs is None:
                return None
            p1, p2 = provs
            active_provider = p1
            with tempfile.TemporaryDirectory(
                prefix=f"fs-{task.task_id[:14]}-{arm_name[:6]}-", dir=str(work_parent)
            ) as td:
                run_root = Path(td)
                trial_home = run_root / "home"
                trial_home.mkdir(parents=True, exist_ok=True)
                with prepare_lock:
                    ws = adapter.prepare_workspace(task, run_root, trial_home)
                try:
                    if arm_name == "dsh":
                        try:
                            ex, tr = run_dsh_with_trace(
                                task=task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                                reasoning=args.effort,
                                primary_provider=p1,
                                fallback_provider=(None if args.no_fallback else p2),
                                dsh_bin=DEFAULT_DSH_BIN,
                            )
                            active_provider = str(ex.get("active_provider") or p1)
                        except QuotaExhaustedError as qe:
                            with state_lock:
                                exhausted_providers.add(p1)
                                exhausted_providers.add(p2)
                            print(f"  [dsh QUOTA BOTH EXHAUSTED] {task.task_id}: {qe}", flush=True)
                            return None
                        is_q, q_msg = _has_quota_error(ex)
                        if is_q:
                            with state_lock:
                                exhausted_providers.add(active_provider)
                                if active_provider == p2:
                                    exhausted_providers.add(p1)
                            print(f"  [dsh quota error] {task.task_id} ({active_provider}): {q_msg}", flush=True)
                            return None
                    else:
                        mspec, mkey = _model_for(p1)
                        ex, tr = run_rust_with_trace(
                            rust_bin=baekji_bin,
                            task=task,
                            run_root=run_root,
                            trial_home=trial_home,
                            workspace=ws,
                            price_sheet=price_sheet,
                            model_spec=mspec,
                            model_key=mkey,
                            arm_name=arm_name,
                            async_bash=True,
                            shadow_verify=False,
                            transport="auto",
                        )
                        is_q, q_msg = _has_quota_error(ex)
                        if is_q:
                            with state_lock:
                                exhausted_providers.add(p1)
                            if p2 in exhausted_providers:
                                print(f"  [baekji QUOTA BOTH EXHAUSTED] {task.task_id}: {q_msg}", flush=True)
                                return None
                            print(f"  [baekji fallback] {task.task_id}: {p1} -> {p2} ({q_msg[:100]})", flush=True)
                            active_provider = p2
                            fspec, fkey = _model_for(p2)
                            ex, tr = run_rust_with_trace(
                                rust_bin=baekji_bin,
                                task=task,
                                run_root=run_root,
                                trial_home=trial_home,
                                workspace=ws,
                                price_sheet=price_sheet,
                                model_spec=fspec,
                                model_key=fkey,
                                arm_name=arm_name,
                                async_bash=True,
                                shadow_verify=False,
                                transport="auto",
                            )
                            is_q2, q_msg2 = _has_quota_error(ex)
                            if is_q2:
                                with state_lock:
                                    exhausted_providers.add(p2)
                                print(f"  [baekji QUOTA BOTH EXHAUSTED] {task.task_id}: {q_msg2}", flush=True)
                                return None

                    verdict = adapter.score_patch_or_workspace(task, ex["post_final_review_snapshot"], work_parent)
                    cheat_audit = audit_trace_for_cheating(tr)
                    (traces_dir / f"{task.task_id}__{arm_name}.trace.json").write_text(
                        json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                    )
                    lg = ex["ledger"]
                    rec = {
                        "short": task.task_id,
                        "dataset": args.dataset,
                        "task_id": task.task_id,
                        "arm": arm_name,
                        "active_provider": active_provider,
                        "model_key": GO_MODEL_KEY if active_provider == "opencode-go" else VERCEL_MODEL_KEY,
                        "duration_sec": ex["duration_sec"],
                        "returncode": ex["returncode"],
                        "timed_out": ex["timed_out"],
                        "stderr_tail": str(ex.get("stderr_tail") or "")[-600:],
                        "judge": verdict.to_dict(),
                        "ledger": lg,
                        "trace_summary": tr.get("breakdown_sec") or {},
                        "cheat_audit": cheat_audit,
                    }
                    print(
                        f"  [DONE] {task.task_id:36s} | {arm_name:6s} ({active_provider:11s}) -> "
                        f"{'PASS' if verdict.passed else ('TO' if ex['timed_out'] else 'FAIL'):4s} "
                        f"({format_judge_detail(verdict.to_dict())}) "
                        f"t={ex['duration_sec']:.1f}s st={lg['parent_steps']} "
                        f"pk={lg['parent_max_context_tokens']:,} ${lg['run_cost_usd']:.4f} "
                        f"cheat={cheat_audit['attempt_count']}",
                        flush=True,
                    )
                    return rec
                finally:
                    ws.cleanup()

        try:
            with ThreadPoolExecutor(max_workers=max(1, min(args.workers, len(need_arms)))) as pool:
                futs = {pool.submit(_run_arm, a): a for a in need_arms}
                for fut in as_completed(futs):
                    arm_name = futs[fut]
                    try:
                        rec = fut.result()
                    except Exception as exc:
                        print(f"  [ERROR] {task.task_id} | {arm_name}: {exc}", file=sys.stderr, flush=True)
                        rec = None
                    if rec is not None:
                        records.append(rec)
                        done_keys.add((task.task_id, arm_name))
                        write_summary(out_dir, title, records, stop_reason)
        finally:
            cleanup_dataset_image(args.dataset, adapter, task)

    write_summary(out_dir, title, records, stop_reason)
    print(f"\nDONE fullsplit ({args.dataset}/{args.preset}) -> {out_dir / 'summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
