#!/usr/bin/env python3
"""Unified reusable multi-dataset & component-ablation A/B benchmark CLI (`bench/ab.py`)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from adapters import get_adapter, list_adapters
from adapters.base import BENCH_CACHE_ROOT, docker_info
from core.baekji_runner import DEFAULT_BAEKJI_BIN
from core.codex_runner import CODEX_BIN
from core.dsh_runner import DEFAULT_DSH_BIN
from core.ledger import load_price_sheet
from core.models import ArmConfig, ArmOverrides, ModelProfile, QuotaExhaustedError, TaskInstance, load_model_profiles
from core.overrides import OPENCODE_BIN, prepare_isolated_home
from core.pipeline import execute_arm_on_task
from core.verdict import render_suite_report, summarize_results

EXPERIMENTS_DIR = BENCH_DIR / "experiments"


def _default_dotfiles_repo() -> Path:
    return Path(os.environ.get("BENCH_DOTFILES_REPO", Path.home() / "workspace/config/dotfiles"))


DEFAULT_DOTFILES_REPO = _default_dotfiles_repo()


def load_suite_manifest(suite_ref: str) -> dict[str, Any]:
    cand = Path(suite_ref)
    if not cand.is_file():
        cand = EXPERIMENTS_DIR / (suite_ref if suite_ref.endswith(".json") else f"{suite_ref}.json")
    if not cand.is_file():
        avail = sorted(p.stem for p in EXPERIMENTS_DIR.glob("*.json"))
        raise FileNotFoundError(f"Unknown suite '{suite_ref}'. Available: {', '.join(avail)}")
    return json.loads(cand.read_text(encoding="utf-8"))


def build_latin_schedule(
    tasks: list[TaskInstance],
    arms: list[ArmConfig],
    reps: int,
) -> list[tuple[int, TaskInstance, ArmConfig]]:
    """Interleave arms in a Latin-Square rotation per (rep, task) block to neutralize time/cache drift."""
    schedule: list[tuple[int, TaskInstance, ArmConfig]] = []
    block_idx = 0
    for rep in range(1, reps + 1):
        for task in tasks:
            shift = block_idx % len(arms)
            rotated = arms[shift:] + arms[:shift]
            for arm in rotated:
                schedule.append((rep, task, arm))
            block_idx += 1
    return schedule


def _write_summary(
    out_dir: Path,
    records: list[dict[str, Any]],
    *,
    arm_order: list[str] | None,
    baseline_arm: str | None,
    title: str,
) -> dict[str, Any]:
    summary = summarize_results(records, arm_order=arm_order, baseline_arm=baseline_arm)
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(render_suite_report(summary, records, title=title), encoding="utf-8")
    return summary


def _execute_suite_run(
    *,
    suite_name: str,
    title: str,
    arms: list[ArmConfig],
    baseline_arm: str | None,
    dataset_name: str,
    preset: str,
    profile_name: str,
    reps: int,
    limit: int | None,
    task_ids: list[str] | None,
    max_cost_usd: float | None,
    out_dir: Path,
    dotfiles_repo: Path,
    dry_run: bool,
    resume_cmd_hint: str,
) -> int:
    profiles = load_model_profiles()
    if profile_name not in profiles:
        raise ValueError(f"Unknown model profile '{profile_name}'. Available: {', '.join(sorted(profiles))}")
    profile = profiles[profile_name]

    adapter = get_adapter(dataset_name)
    tasks = adapter.load_tasks(preset=preset, limit=limit, task_ids=task_ids)  # type: ignore[arg-type]
    if not tasks:
        print("No tasks selected.", file=sys.stderr)
        return 1

    schedule = build_latin_schedule(tasks, arms, reps)
    if dry_run:
        print(f"=== DRY RUN: {title} ===")
        print(f"Dataset: {dataset_name} (preset={preset}, tasks={len(tasks)}) | Profile: {profile.name} | Reps: {reps}")
        print(f"Output dir: {out_dir}")
        print("\nArms:")
        for a in arms:
            resolved = profile.resolve_role(a.model_ref)
            print(f"  - {a.name:28s} mode={a.execution_mode:9s} model={resolved:36s} source={a.overrides.source}")
        print(f"\nSchedule ({len(schedule)} trials, Latin-Square interleaved):")
        for idx, (rep, t, a) in enumerate(schedule, start=1):
            print(f"  [{idx:03d}/{len(schedule):03d}] rep={rep} tier=T{t.tier} task={t.task_id} arm={a.name}")
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    raw_jsonl = out_dir / "raw_runs.jsonl"
    records: list[dict[str, Any]] = []
    done_keys: set[tuple[int, str, str]] = set()
    spent_usd = 0.0

    if raw_jsonl.is_file():
        for line in raw_jsonl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                records.append(rec)
                done_keys.add((int(rec.get("rep", 1)), str(rec["task_id"]), str(rec["arm"])))
                spent_usd += float((rec.get("ledger") or {}).get("run_cost_usd", 0.0))

    price_sheet = load_price_sheet()
    work_parent = BENCH_CACHE_ROOT / "t"
    staging_cache = BENCH_CACHE_ROOT / "staging"
    work_parent.mkdir(parents=True, exist_ok=True)
    staging_cache.mkdir(parents=True, exist_ok=True)

    arm_order = [a.name for a in arms]
    total = len(schedule)

    for idx, (rep, task, arm) in enumerate(schedule, start=1):
        if (rep, task.task_id, arm.name) in done_keys:
            print(f"[{idx}/{total}] SKIP (done): rep={rep} {task.task_id} / {arm.name}", flush=True)
            continue

        if max_cost_usd is not None and spent_usd >= max_cost_usd:
            _write_summary(out_dir, records, arm_order=arm_order, baseline_arm=baseline_arm, title=title)
            ckpt = {
                "status": "PAUSED_BUDGET",
                "spent_usd": round(spent_usd, 4),
                "max_cost_usd": max_cost_usd,
                "completed_trials": len(records),
                "total_scheduled": total,
                "resume_command": resume_cmd_hint,
            }
            (out_dir / "checkpoint.json").write_text(json.dumps(ckpt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"\nPAUSED_BUDGET: spent ${spent_usd:.4f} >= cap ${max_cost_usd:.4f}. Resume with:\n  {resume_cmd_hint}", flush=True)
            return 3

        resolved_model = profile.resolve_role(arm.model_ref)
        print(
            f"[{idx}/{total}] rep={rep} tier=T{task.tier} task={task.task_id} arm={arm.name} ({arm.execution_mode}, {resolved_model}) ...",
            flush=True,
        )
        run_root = Path(tempfile.mkdtemp(prefix="r", dir=str(work_parent)))
        workspace = None
        try:
            trial_home = run_root / "home"
            prepare_isolated_home(arm, profile, trial_home, dotfiles_repo, staging_cache)
            workspace = adapter.prepare_workspace(task, run_root, trial_home)
            started_at = datetime.now(timezone.utc).isoformat()

            exec_res = execute_arm_on_task(
                arm=arm,
                profile=profile,
                task=task,
                run_root=run_root,
                trial_home=trial_home,
                workspace=workspace,
                price_sheet=price_sheet,
            )

            post_verdict = adapter.score_patch_or_workspace(task, exec_res["post_final_review_snapshot"], work_parent)
            pre_verdict = None
            if exec_res.get("pre_final_review_snapshot") is not None:
                pre_verdict = adapter.score_patch_or_workspace(task, exec_res["pre_final_review_snapshot"], work_parent)

            rec: dict[str, Any] = {
                "schemaVersion": 2,
                "started_at": started_at,
                "suite": suite_name,
                "dataset": dataset_name,
                "preset": preset,
                "model_profile": profile.name,
                "arm": arm.name,
                "execution_mode": exec_res["effective_mode"],
                "agent": arm.agent,
                "root_model": resolved_model,
                "source": arm.overrides.source,
                "task_id": task.task_id,
                "tier": task.tier,
                "category": task.category,
                "rep": rep,
                "duration_sec": exec_res["duration_sec"],
                "stage_durations_sec": exec_res["stage_durations_sec"],
                "returncode": exec_res["returncode"],
                "timed_out": exec_res["timed_out"],
                "stderr_tail": exec_res["stderr_tail"],
                "changed_files": list(exec_res["post_final_review_snapshot"].changed_files),
                "judge": post_verdict.to_dict(),
                "judge_pre_final_review": pre_verdict.to_dict() if pre_verdict is not None else None,
                "ledger": exec_res["ledger"],
            }
            records.append(rec)
            spent_usd += float(exec_res["ledger"]["run_cost_usd"])
            with raw_jsonl.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

            pre_tag = ""
            if pre_verdict is not None:
                pre_tag = f" | pre_eval={'PASS' if pre_verdict.passed else 'FAIL'}"
            lg = exec_res["ledger"]
            print(
                f"  -> {'PASS' if post_verdict.passed else 'FAIL'}{pre_tag} | "
                f"cost=${lg['run_cost_usd']:.4f} | time={exec_res['duration_sec']:.1f}s | "
                f"sessions={lg['session_count']} | offload={lg['offloaded_token_share_pct']:.1f}%",
                flush=True,
            )
        except QuotaExhaustedError as qerr:
            _write_summary(out_dir, records, arm_order=arm_order, baseline_arm=baseline_arm, title=title)
            ckpt = {
                "status": "PAUSED_QUOTA",
                "provider": qerr.provider_hint,
                "detail": qerr.detail,
                "failed_at": {"rep": rep, "task_id": task.task_id, "arm": arm.name},
                "completed_trials": len(records),
                "total_scheduled": total,
                "resume_command": resume_cmd_hint,
            }
            (out_dir / "checkpoint.json").write_text(json.dumps(ckpt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(
                f"\nPAUSED_QUOTA ({qerr.provider_hint}): 0-token failure NOT written to raw_runs.jsonl.\n"
                f"Detail: {qerr.detail[:220]}\nResume cleanly after quota reset:\n  {resume_cmd_hint}",
                flush=True,
            )
            return 2
        finally:
            if workspace is not None:
                workspace.cleanup()
            shutil.rmtree(run_root, ignore_errors=True)

    _write_summary(out_dir, records, arm_order=arm_order, baseline_arm=baseline_arm, title=title)
    print(f"\nCompleted {len(records)}/{total} trials -> {out_dir / 'summary.md'}", flush=True)
    return 0


def cmd_list(_args: argparse.Namespace) -> int:
    print("== Dataset Adapters ==")
    for name, desc, req_docker in list_adapters():
        tag = "[Docker]" if req_docker else "[Offline]"
        print(f"  - {name:12s} {tag:9s} {desc}")

    print("\n== Experiment Suites ==")
    for path in sorted(EXPERIMENTS_DIR.glob("*.json")):
        m = json.loads(path.read_text(encoding="utf-8"))
        arms = ", ".join(a["name"] for a in m.get("arms", []))
        print(f"  - {path.stem:26s} rec={m.get('recommended_dataset')}:{m.get('recommended_preset')} | arms=[{arms}]")

    print("\n== Model Profiles ==")
    for name, prof in load_model_profiles().items():
        print(f"  - {name:12s} {prof.description}")
        print(
            f"      plan={prof.frontier_plan} | orch={prof.frontier_orchestrator} | "
            f"build={prof.frontier_build} | worker={prof.worker_default} | eval={prof.evaluator_plan}/{prof.evaluator_final}"
        )
    return 0


def _resolve_binary_check(name: str, default_path: Path) -> tuple[bool, str]:
    found = shutil.which(name)
    if found:
        return True, found
    if default_path.is_file():
        return True, str(default_path)
    return False, f"not installed (optional; expected in PATH or {default_path})"


def cmd_doctor(args: argparse.Namespace) -> int:
    dotfiles_repo = args.dotfiles_repo or _default_dotfiles_repo()
    strict_local = bool(getattr(args, "strict_local", False))
    checks: list[dict[str, Any]] = []

    # Core required cleanroom tools
    checks.append(
        {
            "component": "bwrap",
            "ok": bool(shutil.which("bwrap")),
            "optional": False,
            "detail": str(shutil.which("bwrap") or "missing"),
        }
    )
    checks.append(
        {
            "component": "git",
            "ok": bool(shutil.which("git")),
            "optional": False,
            "detail": str(shutil.which("git") or "missing"),
        }
    )

    if args.check_docker:
        ok_d, ver_d = docker_info()
        checks.append({"component": "docker", "ok": ok_d, "optional": False, "detail": ver_d})

    # Optional harness binaries (pass if present, SKIP unless --strict-local)
    for bin_name, bin_default in (
        ("baekji", DEFAULT_BAEKJI_BIN),
        ("opencode", OPENCODE_BIN),
        ("codex", CODEX_BIN),
        ("dsh", DEFAULT_DSH_BIN),
    ):
        ok_b, detail_b = _resolve_binary_check(bin_name, bin_default)
        checks.append({"component": bin_name, "ok": ok_b, "optional": True, "detail": detail_b})

    # Optional local dotfiles repository & isolated-home override reconciliation
    has_dotfiles = (dotfiles_repo / ".git").exists()
    checks.append(
        {
            "component": "dotfiles_repo",
            "ok": has_dotfiles,
            "optional": True,
            "detail": str(dotfiles_repo) if has_dotfiles else f"not found (optional: {dotfiles_repo})",
        }
    )

    if has_dotfiles:
        # Verify isolated home reconciliation + overrides on ephemeral tmp (0 LLM tokens!)
        try:
            profiles = load_model_profiles()
            prof = profiles["no-claude"]
            with tempfile.TemporaryDirectory(prefix="ab-doctor-home-") as tmp:
                troot = Path(tmp)
                test_arm = ArmConfig(
                    name="doctor-smoke",
                    description="doctor isolated home check",
                    execution_mode="single",
                    agent="build",
                    model_ref="@worker_default",
                    overrides=ArmOverrides(mode="harness", source="HEAD", brake_agents=("build",), allow_explore=True),
                )
                prepare_isolated_home(test_arm, prof, troot / "home", dotfiles_repo, troot / "stage")
                pg = (troot / "home/.config/opencode/local-plugins/opencode-safety-guard/plan-guard.mjs").read_text(encoding="utf-8")
                home_ok = 'new Set(["build"])' in pg
                checks.append(
                    {
                        "component": "isolated_home_overrides",
                        "ok": home_ok,
                        "optional": False,
                        "detail": "reconcile + plan-guard/profile patch verified" if home_ok else "plan-guard override missing",
                    }
                )
        except Exception as exc:
            checks.append({"component": "isolated_home_overrides", "ok": False, "optional": False, "detail": str(exc)[:200]})
    else:
        checks.append(
            {
                "component": "isolated_home_overrides",
                "ok": False,
                "optional": True,
                "detail": "skipped (dotfiles_repo not found)",
            }
        )

    for name, _, _ in list_adapters():
        ad = get_adapter(name)
        res = ad.doctor_check(check_docker=args.check_docker)
        is_optional = bool(res.get("optional")) or (name == "git_history" and not res.get("ok"))
        checks.append(
            {
                "component": f"adapter:{name}",
                "ok": bool(res.get("ok")),
                "optional": is_optional,
                "detail": str(res.get("detail", "")),
            }
        )

    all_ok = True
    for c in checks:
        if c["ok"]:
            icon = "PASS"
        elif c["optional"] and not strict_local:
            icon = "SKIP"
        else:
            icon = "FAIL"
            all_ok = False
        print(f"[{icon}] {c['component']:24s} {c['detail']}")
    return 0 if all_ok else 1


def cmd_run(args: argparse.Namespace) -> int:
    manifest = load_suite_manifest(args.suite)
    dataset = args.dataset or str(manifest.get("recommended_dataset", "cleanroom"))
    preset = args.preset or str(manifest.get("recommended_preset", "quick"))
    arms = [ArmConfig.from_dict(a) for a in manifest["arms"]]
    if args.arms:
        wanted = [x.strip() for x in args.arms.split(",") if x.strip()]
        arms = [a for a in arms if a.name in wanted]
        if not arms:
            raise ValueError(f"No matching arms for --arms={args.arms}")

    task_ids = [x.strip() for x in args.tasks.split(",") if x.strip()] if args.tasks else None
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    out_dir = args.out_dir or (BENCH_DIR / "results" / f"{manifest['name']}-{dataset}-{preset}-{args.model_profile}-{today}")
    resume_cmd = (
        f"python3 bench/ab.py run --suite {args.suite} --dataset {dataset} --preset {preset} "
        f"--model-profile {args.model_profile} --reps {args.reps} --out-dir {out_dir}"
    )
    return _execute_suite_run(
        suite_name=str(manifest["name"]),
        title=str(manifest.get("title") or manifest["name"]),
        arms=arms,
        baseline_arm=manifest.get("baseline_arm"),
        dataset_name=dataset,
        preset=preset,
        profile_name=args.model_profile,
        reps=args.reps,
        limit=args.limit,
        task_ids=task_ids,
        max_cost_usd=args.max_cost_usd,
        out_dir=out_dir,
        dotfiles_repo=args.dotfiles_repo or _default_dotfiles_repo(),
        dry_run=args.dry_run,
        resume_cmd_hint=resume_cmd,
    )


def cmd_quick_diff(args: argparse.Namespace) -> int:
    """Compare current uncommitted `dotfiles` WORKTREE vs committed `HEAD` immediately before committing."""
    arms = [
        ArmConfig(
            name="dotfiles-head",
            description="현재 커밋된 dotfiles HEAD (기준선)",
            execution_mode=args.mode,
            agent="orchestrator" if args.mode == "pipeline" else "build",
            model_ref=args.model_role,
            is_baseline=True,
            overrides=ArmOverrides(mode="harness", source="HEAD", plan_review="off", final_review="policy"),
        ),
        ArmConfig(
            name="dotfiles-worktree",
            description="미커밋 로컬 dotfiles WORKTREE 수정본 (후보)",
            execution_mode=args.mode,
            agent="orchestrator" if args.mode == "pipeline" else "build",
            model_ref=args.model_role,
            overrides=ArmOverrides(mode="harness", source="WORKTREE", plan_review="off", final_review="policy"),
        ),
    ]
    today = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    out_dir = args.out_dir or (BENCH_DIR / "results" / f"quick-diff-{args.dataset}-{args.preset}-{today}")
    task_ids = [x.strip() for x in args.tasks.split(",") if x.strip()] if args.tasks else None
    resume_cmd = (
        f"python3 bench/ab.py quick-diff --dataset {args.dataset} --preset {args.preset} "
        f"--model-profile {args.model_profile} --mode {args.mode} --out-dir {out_dir}"
    )
    return _execute_suite_run(
        suite_name="quick-diff",
        title=f"로컬 WORKTREE vs HEAD 즉시 A/B ({args.dataset}:{args.preset})",
        arms=arms,
        baseline_arm="dotfiles-head",
        dataset_name=args.dataset,
        preset=args.preset,
        profile_name=args.model_profile,
        reps=args.reps,
        limit=args.limit,
        task_ids=task_ids,
        max_cost_usd=args.max_cost_usd,
        out_dir=out_dir,
        dotfiles_repo=args.dotfiles_repo or _default_dotfiles_repo(),
        dry_run=args.dry_run,
        resume_cmd_hint=resume_cmd,
    )


def cmd_report(args: argparse.Namespace) -> int:
    records = [
        json.loads(line)
        for line in args.raw_jsonl.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not records:
        print("Empty raw_runs.jsonl", file=sys.stderr)
        return 1
    seen_arms: list[str] = []
    for r in records:
        a = str(r["arm"])
        if a not in seen_arms:
            seen_arms.append(a)
    baseline = args.baseline or seen_arms[0]
    title = args.title or f"벤치마크 리포트 ({args.raw_jsonl.parent.name})"
    summary = summarize_results(records, arm_order=seen_arms, baseline_arm=baseline)
    md = render_suite_report(summary, records, title=title)
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (args.out_dir / "summary.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ab.py",
        description="Reusable multi-dataset & harness component-ablation A/B benchmark framework.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List available dataset adapters, suites, and model profiles")

    p_doc = sub.add_parser("doctor", help="Verify cleanroom dependencies, Docker, isolated home, and adapters (0 tokens)")
    p_doc.add_argument("--check-docker", action="store_true", help="Verify Docker daemon connectivity")
    p_doc.add_argument("--dotfiles-repo", type=Path, default=None)
    p_doc.add_argument(
        "--strict-local",
        action="store_true",
        help="Fail when optional local harness binaries or dotfiles_repo are absent",
    )

    p_run = sub.add_parser("run", help="Run a declarative experiment suite on any dataset adapter")
    p_run.add_argument("--suite", required=True, help="Suite name (e.g. suite1_explore_collab) or path to JSON manifest")
    p_run.add_argument("--dataset", default=None, help="Adapter: cleanroom | git_history | swebench | polyglot | tbench")
    p_run.add_argument("--preset", choices=["quick", "core", "full"], default="quick")
    p_run.add_argument("--model-profile", default="canonical", help="Profile from bench/profiles.json (canonical | no-claude)")
    p_run.add_argument("--arms", default=None, help="Comma-separated subset of arm names to run")
    p_run.add_argument("--tasks", default=None, help="Comma-separated task IDs")
    p_run.add_argument("--limit", type=int, default=None, help="Maximum number of tasks to execute")
    p_run.add_argument("--reps", type=int, default=1, help="Repetitions per (task, arm)")
    p_run.add_argument("--max-cost-usd", type=float, default=None, help="Stop cleanly with PAUSED_BUDGET above this USD")
    p_run.add_argument("--out-dir", type=Path, default=None)
    p_run.add_argument("--dotfiles-repo", type=Path, default=None)
    p_run.add_argument("--dry-run", action="store_true", help="Print resolved Latin-Square schedule without running LLMs")

    p_qd = sub.add_parser("quick-diff", help="A/B compare uncommitted local dotfiles WORKTREE vs HEAD")
    p_qd.add_argument("--dataset", default="cleanroom")
    p_qd.add_argument("--preset", choices=["quick", "core", "full"], default="quick")
    p_qd.add_argument("--model-profile", default="no-claude")
    p_qd.add_argument("--mode", choices=["single", "pipeline"], default="single")
    p_qd.add_argument("--model-role", default="@worker_default", help="Model role ref (@worker_default, @frontier_build, ...)")
    p_qd.add_argument("--tasks", default=None)
    p_qd.add_argument("--limit", type=int, default=None)
    p_qd.add_argument("--reps", type=int, default=1)
    p_qd.add_argument("--max-cost-usd", type=float, default=None)
    p_qd.add_argument("--out-dir", type=Path, default=None)
    p_qd.add_argument("--dotfiles-repo", type=Path, default=None)
    p_qd.add_argument("--dry-run", action="store_true")

    p_rep = sub.add_parser("report", help="Render Occam verdict & 2x2 report from any raw_runs.jsonl")
    p_rep.add_argument("raw_jsonl", type=Path)
    p_rep.add_argument("--baseline", default=None)
    p_rep.add_argument("--title", default=None)
    p_rep.add_argument("--out-dir", type=Path, default=None)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "list":
        return cmd_list(args)
    if args.command == "doctor":
        return cmd_doctor(args)
    if args.command == "run":
        return cmd_run(args)
    if args.command == "quick-diff":
        return cmd_quick_diff(args)
    if args.command == "report":
        return cmd_report(args)
    return 1


if __name__ == "__main__":
    sys.exit(main())
