#!/usr/bin/env python3
"""Multi-stage OpenCode cleanroom execution engine (`single` | `pipeline` | `two_track`)."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from pathlib import Path
from typing import Any

from core.ledger import collect_tree_ledger, detect_quota_error, merge_stage_ledgers, parse_stdout_events
from core.models import ArmConfig, ModelProfile, QuotaExhaustedError, TaskInstance, WorkspaceHandle
from core.overrides import MAIN_OPENCODE_DB, build_bwrap_command_and_env
from core.snapshots import extract_pre_and_post_snapshots

HEADLESS_PREFIX = (
    "[비대화형 자동 벤치마크 실행] 사용자에게 되묻지 말고(question 도구 호출 금지) "
    "요구사항과 저장소 코드를 근거로 끝까지 완수하라.\n\n"
)


def _invoke_opencode_stage(
    *,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    agent: str,
    model: str,
    prompt: str,
    timeout_sec: int,
    session_id: str | None = None,
) -> dict[str, Any]:
    cmd, env = build_bwrap_command_and_env(
        run_root=run_root,
        trial_home=trial_home,
        agent=agent,
        model=model,
        prompt=prompt,
        session_id=session_id,
        extra_binds=workspace.extra_binds,
        extra_env=workspace.extra_env,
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
    time.sleep(0.2)

    is_quota, detail = detect_quota_error(stdout or "", stderr or "", rc)
    if is_quota:
        raise QuotaExhaustedError(provider_hint=model.partition("/")[0], detail=detail)

    return {
        "duration_sec": duration_sec,
        "returncode": rc,
        "timed_out": timed_out,
        "stdout": stdout or "",
        "stderr_tail": (stderr or "")[-800:],
        "stdout_summary": parse_stdout_events(stdout or ""),
    }


def _patch_run_json_review(ticket_dir: Path, final_review_mode: str, default_verify: str) -> None:
    """Enforce Arm's `final_review` setting (`off` | `on` | `policy`) in generated run.json."""
    rj = ticket_dir / "run.json"
    if not rj.is_file():
        return
    try:
        cfg = json.loads(rj.read_text(encoding="utf-8"))
    except ValueError:
        return
    if not isinstance(cfg, dict):
        return
    if not cfg.get("finalVerify"):
        cfg["finalVerify"] = default_verify
    if final_review_mode == "on":
        cfg["review"] = True
    elif final_review_mode == "off":
        cfg["review"] = False
    rj.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _raise_if_tree_quota_exhausted(ledger: dict[str, Any]) -> None:
    qerrs = ledger.get("quota_errors") or []
    if not qerrs:
        return
    first = qerrs[0]
    provider = str(first.get("model") or "unknown").partition("/")[0]
    agent = str(first.get("agent") or "subagent")
    msg = str(first.get("message") or first.get("type") or "provider.quota")
    raise QuotaExhaustedError(provider_hint=f"{provider} ({agent})", detail=msg)


def _detect_plan_review_failure(trial_home: Path) -> tuple[bool, str]:
    """Read `delegation_gate.py` feature state JSONs (`repos/*/features/*.json`) for `planReview.verdict == 'fail'`."""
    gate_root = trial_home / ".local/state/opencode/delegation-gate"
    if not gate_root.is_dir():
        return False, ""
    candidates = sorted(gate_root.glob("repos/*/features/*.json")) + sorted(gate_root.rglob("state.json"))
    for sf in candidates:
        try:
            st = json.loads(sf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(st, dict):
            continue
        pr = st.get("planReview")
        if isinstance(pr, dict) and pr.get("verdict") == "fail":
            return True, str(pr.get("summary") or "").strip()
    return False, ""


def _extract_assistant_text(stdout: str, max_chars: int = 2000) -> str:
    """Extract clean assistant text from OpenCode `--format json` NDJSON output."""
    chunks: list[str] = []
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
        part = ev.get("part") if isinstance(ev.get("part"), dict) else {}
        if ev.get("type") == "text":
            txt = part.get("text") or ev.get("text")
            if isinstance(txt, str) and txt.strip():
                chunks.append(txt.strip())
    if chunks:
        joined = "\n\n".join(chunks)
        return joined[-max_chars:]
    return (stdout or "")[-max_chars:].strip()


def _find_plan_dir(trial_home: Path, feature_slug: str) -> Path | None:
    plan_root = trial_home / ".opencode/plan"
    if not plan_root.is_dir():
        return None
    for candidate in plan_root.rglob("run.json"):
        if candidate.parent.name == feature_slug:
            return candidate.parent
    for candidate in plan_root.rglob("run.json"):
        return candidate.parent
    return None


def execute_arm_on_task(
    *,
    arm: ArmConfig,
    profile: ModelProfile,
    task: TaskInstance,
    run_root: Path,
    trial_home: Path,
    workspace: WorkspaceHandle,
    price_sheet: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Run either single-stage, multi-stage pipeline, or 2-track policy on a prepared workspace."""
    eff_mode = arm.execution_mode
    if eff_mode == "two_track":
        # Everyday Tier 1 small single-scope tasks -> fast Flash build; Tier 2/3 -> full pipeline
        eff_mode = "single" if task.tier <= 1 else "pipeline"

    stage_ledgers: dict[str, dict[str, Any]] = {}
    stage_durations: dict[str, float] = {}
    total_duration = 0.0
    timed_out = False
    last_rc = 0
    stderr_tail = ""

    if eff_mode == "single":
        model = profile.resolve_role(arm.model_ref)
        agent = arm.agent
        extra_note = (
            "격리 worktree 게이트를 사용하는 경우 후보 상태에서 멈추지 말고 반드시 land까지 완료해 "
            "현재 브랜치에 반영한 뒤 종료하라.\n\n"
            if agent == "orchestrator"
            else ""
        )
        res = _invoke_opencode_stage(
            run_root=run_root,
            trial_home=trial_home,
            workspace=workspace,
            agent=agent,
            model=model,
            prompt=HEADLESS_PREFIX + extra_note + task.prompt,
            timeout_sec=task.timeout_sec,
        )
        total_duration = res["duration_sec"]
        stage_durations["execute"] = total_duration
        timed_out = res["timed_out"]
        last_rc = res["returncode"]
        stderr_tail = res["stderr_tail"]

        pre_snap, post_snap, first_fin_ts = extract_pre_and_post_snapshots(workspace, trial_home, run_root)
        stage_ledgers["execute"] = collect_tree_ledger(
            db_path=MAIN_OPENCODE_DB,
            root_session_id=res["stdout_summary"].get("root_session_id"),
            price_sheet=price_sheet,
            fallback_model=model,
            stdout_summary=res["stdout_summary"],
            split_ts_ms=first_fin_ts,
        )
        _raise_if_tree_quota_exhausted(stage_ledgers["execute"])
        merged = merge_stage_ledgers(stage_ledgers)
        return {
            "effective_mode": "single",
            "duration_sec": round(total_duration, 3),
            "stage_durations_sec": stage_durations,
            "returncode": last_rc,
            "timed_out": timed_out,
            "stderr_tail": stderr_tail,
            "ledger": merged,
            "pre_final_review_snapshot": pre_snap,
            "post_final_review_snapshot": post_snap,
        }

    # --- Multi-Stage Pipeline Mode: Stage 1 (plan) -> [Stage 1.5 (plan_eval)] -> Stage 2 (orchestrator) ---
    feature_slug = f"bench-{task.task_id}"[:48]
    plan_dir_rel = f"~/.opencode/plan/repo/{feature_slug}"
    plan_model = profile.frontier_plan
    plan_prompt = (
        HEADLESS_PREFIX
        + f"현재 저장소를 조사해 `{plan_dir_rel}/` 디렉터리에 아래 구현 명세와 티켓을 작성하라(코드는 수정하지 마라).\n"
        + f"1. `{plan_dir_rel}/spec.md`: 문제 원인(`file:line` 근거), 변경 설계, 경계 조건, 위협 모델.\n"
        + f"2. `{plan_dir_rel}/01-*.md` (필요 시 직교 모듈은 `02-*.md`, `03-*.md` 병렬 분할): "
        + "`What to build`, `Blocked by`, `Status: open`, `Tier`, `Risk`, `Scope`, `Protect: none`, `Red: none`, `Verify`, 완료 기준 필수.\n"
        + f"3. `{plan_dir_rel}/run.json`: `schemaVersion: 1`, `parallel: 3`, `finalVerify: {json.dumps(task.verify_cmd)}`.\n"
        + f"4. 작성 후 `python3 ~/.config/opencode/scripts/delegation_gate.py plan-check --repo {workspace.repo_dir} --ticket-dir {plan_dir_rel} --feature {feature_slug}`로 분할 점검을 통과시켜라.\n\n"
        + f"## 과제 요구사항\n{task.prompt}"
    )

    s1 = _invoke_opencode_stage(
        run_root=run_root,
        trial_home=trial_home,
        workspace=workspace,
        agent="plan",
        model=plan_model,
        prompt=plan_prompt,
        timeout_sec=max(240, task.timeout_sec // 2),
    )
    total_duration += s1["duration_sec"]
    stage_durations["plan"] = s1["duration_sec"]
    plan_sid = s1["stdout_summary"].get("root_session_id")
    stage_ledgers["plan"] = collect_tree_ledger(
        db_path=MAIN_OPENCODE_DB,
        root_session_id=plan_sid,
        price_sheet=price_sheet,
        fallback_model=plan_model,
        stdout_summary=s1["stdout_summary"],
    )
    _raise_if_tree_quota_exhausted(stage_ledgers["plan"])

    ticket_dir = _find_plan_dir(trial_home, feature_slug)
    if ticket_dir is not None:
        _patch_run_json_review(ticket_dir, arm.overrides.final_review, task.verify_cmd)

    # Stage 1.5: Optional Spec / Plan Evaluator Review (`plan_review == "on"`)
    if arm.overrides.plan_review == "on" and ticket_dir is not None and (ticket_dir / "spec.md").is_file():
        eval_plan_model = profile.evaluator_plan
        eval_plan_prompt = (
            HEADLESS_PREFIX
            + f"`{ticket_dir}/spec.md`와 티켓을 독립적으로 비평(Stage 1 Plan Review)하고 아래 명령으로 판정을 기록하라:\n"
            + f"`python3 ~/.config/opencode/scripts/delegation_gate.py review --repo {workspace.repo_dir} --feature {feature_slug} --ticket-dir {ticket_dir} --kind plan --verdict pass|fail --summary '<한 줄>'`\n"
            + "실제 저장소 코드와 대조해 누락된 경계 조건·모듈 경계·잘못된 가정이 있으면 `fail`로 구체적 수정점을 짚고, 구현 가능한 수준이면 `pass`를 기록하라."
        )
        s15 = _invoke_opencode_stage(
            run_root=run_root,
            trial_home=trial_home,
            workspace=workspace,
            agent="evaluator",
            model=eval_plan_model,
            prompt=eval_plan_prompt,
            timeout_sec=240,
        )
        total_duration += s15["duration_sec"]
        stage_durations["plan_eval"] = s15["duration_sec"]
        stage_ledgers["plan_eval"] = collect_tree_ledger(
            db_path=MAIN_OPENCODE_DB,
            root_session_id=s15["stdout_summary"].get("root_session_id"),
            price_sheet=price_sheet,
            fallback_model=eval_plan_model,
            stdout_summary=s15["stdout_summary"],
        )
        _raise_if_tree_quota_exhausted(stage_ledgers["plan_eval"])

        # If plan review recorded `fail`, resume Stage 1 plan session once (preserving KV cache!) to refine spec/tickets
        plan_failed, plan_fail_summary = _detect_plan_review_failure(trial_home)
        if plan_failed and plan_sid:
            eval_text = _extract_assistant_text(s15["stdout"])
            feedback = "\n\n".join(p for p in (plan_fail_summary, eval_text) if p)
            revise_prompt = (
                HEADLESS_PREFIX
                + f"설계 비평(`evaluator`)에서 `fail` 지적 사항이 나왔습니다. 지적을 반영해 `{ticket_dir}/spec.md`와 티켓을 1회 보완하고 "
                + f"`plan-check`를 다시 통과시킨 뒤 종료하세요.\n\n지적 요약:\n{feedback}"
            )
            s1_rev = _invoke_opencode_stage(
                run_root=run_root,
                trial_home=trial_home,
                workspace=workspace,
                agent="plan",
                model=plan_model,
                prompt=revise_prompt,
                timeout_sec=240,
                session_id=plan_sid,
            )
            total_duration += s1_rev["duration_sec"]
            stage_durations["plan_revise"] = s1_rev["duration_sec"]
            # Re-collect updated root plan tree (merge_stage_ledgers deduplicates by session_id)
            stage_ledgers["plan"] = collect_tree_ledger(
                db_path=MAIN_OPENCODE_DB,
                root_session_id=plan_sid,
                price_sheet=price_sheet,
                fallback_model=plan_model,
                stdout_summary=s1_rev["stdout_summary"],
            )
            _patch_run_json_review(ticket_dir, arm.overrides.final_review, task.verify_cmd)

    # Stage 2: Orchestrator `/run` execution
    orch_model = profile.frontier_orchestrator
    if ticket_dir is not None:
        orch_prompt = (
            HEADLESS_PREFIX
            + f"`{ticket_dir}`의 `spec.md`, 티켓, `run.json`을 바탕으로 Thin Gate 병렬 오케스트레이션을 실행하라.\n"
            + f"- 기능명: `{feature_slug}`, 저장소: `{workspace.repo_dir}`\n"
            + "- `plan-check` → `prepare-wave` → 병렬 `worker` 위임 → `integrate-wave` → `finalize` → (필요 시 `evaluator` 1회) → **`land`까지 반드시 완료**해 현재 브랜치에 반영한 뒤 종료하라.\n"
            + ("- 만약 이전 설계 비평 기록이 `stale` 또는 `fail`이면 `accept-plan`으로 승인 후 진행하라.\n" if arm.overrides.plan_review == "on" else "")
        )
    else:
        orch_prompt = (
            HEADLESS_PREFIX
            + "요구사항을 격리 worktree(`quick-start` 또는 티켓 분할 `/run`)로 구현하고 반드시 `land`까지 완료해 현재 브랜치에 반영한 뒤 종료하라.\n\n"
            + task.prompt
        )

    orch_timeout_sec = max(task.timeout_sec, 1080 if arm.overrides.final_review == "on" else 900)
    s2 = _invoke_opencode_stage(
        run_root=run_root,
        trial_home=trial_home,
        workspace=workspace,
        agent="orchestrator",
        model=orch_model,
        prompt=orch_prompt,
        timeout_sec=orch_timeout_sec,
    )
    total_duration += s2["duration_sec"]
    stage_durations["orchestrator"] = s2["duration_sec"]
    timed_out = s1["timed_out"] or s2["timed_out"]
    last_rc = s2["returncode"]
    stderr_tail = s2["stderr_tail"]

    pre_snap, post_snap, first_fin_ts = extract_pre_and_post_snapshots(workspace, trial_home, run_root)
    stage_ledgers["orchestrator"] = collect_tree_ledger(
        db_path=MAIN_OPENCODE_DB,
        root_session_id=s2["stdout_summary"].get("root_session_id"),
        price_sheet=price_sheet,
        fallback_model=orch_model,
        stdout_summary=s2["stdout_summary"],
        split_ts_ms=first_fin_ts,
    )
    _raise_if_tree_quota_exhausted(stage_ledgers["orchestrator"])

    merged = merge_stage_ledgers(stage_ledgers)
    return {
        "effective_mode": "pipeline",
        "duration_sec": round(total_duration, 3),
        "stage_durations_sec": stage_durations,
        "returncode": last_rc,
        "timed_out": timed_out,
        "stderr_tail": stderr_tail,
        "ledger": merged,
        "pre_final_review_snapshot": pre_snap,
        "post_final_review_snapshot": post_snap,
    }
