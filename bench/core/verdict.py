#!/usr/bin/env python3
"""Statistical analyzer: Cost-of-Pass ($), 2x2 Evaluator Rescue Matrix, Paired Bootstrap 95% CI, Occam Verdict."""

from __future__ import annotations

import math
import random
from typing import Any


def is_quota_censored(record: dict[str, Any]) -> bool:
    if record.get("quota_censored"):
        return True
    stdout_tail = str(record.get("stdout_tail") or "")
    if '"type":"provider.quota"' in stdout_tail or "hit your weekly limit" in stdout_tail:
        return True
    rc = record.get("returncode")
    tot = int(record.get("ledger", {}).get("total_tokens", 0) or 0)
    return bool(rc not in (0, None) and tot == 0)


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    idx = (len(sorted_vals) - 1) * p
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = idx - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


def median_iqr_p90(values: list[float]) -> dict[str, float]:
    if not values:
        return {"median": 0.0, "q25": 0.0, "q75": 0.0, "iqr": 0.0, "p90": 0.0, "mean": 0.0}
    s = sorted(float(v) for v in values)
    q25 = percentile(s, 0.25)
    med = percentile(s, 0.50)
    q75 = percentile(s, 0.75)
    p90 = percentile(s, 0.90)
    return {
        "median": round(med, 4),
        "q25": round(q25, 4),
        "q75": round(q75, 4),
        "iqr": round(q75 - q25, 4),
        "p90": round(p90, 4),
        "mean": round(sum(s) / len(s), 4),
    }


def paired_bootstrap_saving_ci(
    records: list[dict[str, Any]],
    baseline_arm: str,
    candidate_arm: str,
    metric_fn,
    *,
    n_boot: int = 5000,
    seed: int = 20261227,
) -> dict[str, Any]:
    """Paired bootstrap 95% CI across shared tasks: (baseline - candidate) / baseline * 100 (%)."""
    by_task_arm: dict[tuple[str, str], list[float]] = {}
    for r in records:
        if is_quota_censored(r):
            continue
        val = metric_fn(r)
        if val is not None:
            by_task_arm.setdefault((str(r["task_id"]), str(r["arm"])), []).append(float(val))

    tasks = sorted(
        {tid for (tid, arm) in by_task_arm if arm == baseline_arm and (tid, candidate_arm) in by_task_arm}
    )
    if not tasks:
        return {"paired_tasks": 0, "saving_pct_point": None, "ci95_low": None, "ci95_high": None}

    base_means = [sum(by_task_arm[(t, baseline_arm)]) / len(by_task_arm[(t, baseline_arm)]) for t in tasks]
    cand_means = [sum(by_task_arm[(t, candidate_arm)]) / len(by_task_arm[(t, candidate_arm)]) for t in tasks]
    base_sum = sum(base_means)
    cand_sum = sum(cand_means)
    point = ((base_sum - cand_sum) / base_sum * 100.0) if base_sum > 0 else 0.0

    rng = random.Random(seed)
    k = len(tasks)
    samples: list[float] = []
    for _ in range(n_boot):
        idxs = [rng.randrange(k) for _ in range(k)]
        b = sum(base_means[i] for i in idxs)
        c = sum(cand_means[i] for i in idxs)
        if b > 0:
            samples.append((b - c) / b * 100.0)
    samples.sort()
    return {
        "paired_tasks": k,
        "saving_pct_point": round(point, 2),
        "ci95_low": round(percentile(samples, 0.025), 2) if samples else None,
        "ci95_high": round(percentile(samples, 0.975), 2) if samples else None,
    }


def exact_mcnemar_p(rescued: int, regressed: int) -> float:
    """Exact two-sided binomial McNemar p-value under H0: P(rescue) = P(regress) = 0.5."""
    b = max(0, int(rescued))
    c = max(0, int(regressed))
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5**n)
    return round(min(1.0, 2.0 * tail), 6)


def compute_pass_at_k(n: int, c: int, k: int) -> float:
    """Unbiased estimator of pass@k (probability of >=1 pass in k trials from n samples with c passes)."""
    if n <= 0 or k <= 0:
        return 0.0
    eff_k = min(k, n)
    if n - c < eff_k:
        return 1.0
    return 1.0 - (math.comb(n - c, eff_k) / math.comb(n, eff_k))


def compute_pass_pow_k(n: int, c: int, k: int) -> float:
    """Unbiased estimator of pass^k (probability that ALL k independent trials pass; reliability metric)."""
    if n <= 0 or k <= 0:
        return 0.0
    eff_k = min(k, n)
    if c < eff_k:
        return 0.0
    return math.comb(c, eff_k) / math.comb(n, eff_k)


def summarize_repeated_trials(records: list[dict[str, Any]], k: int = 3) -> dict[str, dict[str, Any]]:
    """Aggregate pass@1, pass@k, and pass^k consistency per arm across repeated multi-trial runs."""
    by_arm_task: dict[str, dict[str, list[bool]]] = {}
    for r in records:
        if is_quota_censored(r):
            continue
        arm = str(r.get("arm", "unknown"))
        tid = str(r.get("task_id", r.get("short", "unknown")))
        passed = bool((r.get("judge") or {}).get("passed"))
        by_arm_task.setdefault(arm, {}).setdefault(tid, []).append(passed)

    out: dict[str, dict[str, Any]] = {}
    for arm, task_map in sorted(by_arm_task.items()):
        p1_vals: list[float] = []
        patk_vals: list[float] = []
        ppowk_vals: list[float] = []
        flaky_tasks: list[str] = []
        always_pass = 0
        always_fail = 0
        for tid, outcomes in sorted(task_map.items()):
            n = len(outcomes)
            c = sum(1 for o in outcomes if o)
            p1_vals.append(c / n if n else 0.0)
            patk_vals.append(compute_pass_at_k(n, c, k))
            ppowk_vals.append(compute_pass_pow_k(n, c, k))
            if c == n:
                always_pass += 1
            elif c == 0:
                always_fail += 1
            else:
                flaky_tasks.append(tid)
        nt = len(task_map)
        out[arm] = {
            "tasks": nt,
            "k": k,
            "total_trials": sum(len(v) for v in task_map.values()),
            "pass_at_1_pct": round((sum(p1_vals) / nt) * 100.0, 2) if nt else 0.0,
            f"pass_at_{k}_pct": round((sum(patk_vals) / nt) * 100.0, 2) if nt else 0.0,
            f"pass_pow_{k}_pct": round((sum(ppowk_vals) / nt) * 100.0, 2) if nt else 0.0,
            "always_pass_tasks": always_pass,
            "always_fail_tasks": always_fail,
            "flaky_tasks": flaky_tasks,
        }
    return out


def paired_outcome_and_cop_ci(
    records: list[dict[str, Any]],
    baseline_arm: str,
    candidate_arm: str,
    *,
    n_boot: int = 5000,
    seed: int = 20261227,
) -> dict[str, Any]:
    """Paired rescue/regression counts, exact McNemar p, and small-sample safe CoP bootstrap 95% CI."""
    by_task_arm: dict[tuple[str, str], list[tuple[float, float]]] = {}
    for r in records:
        if is_quota_censored(r):
            continue
        tid = str(r.get("task_id", ""))
        arm = str(r.get("arm", ""))
        passed = 1.0 if (r.get("judge") or {}).get("passed") else 0.0
        cost = float((r.get("ledger") or {}).get("run_cost_usd", 0.0))
        by_task_arm.setdefault((tid, arm), []).append((passed, cost))

    tasks = sorted({tid for (tid, arm) in by_task_arm if arm == baseline_arm and (tid, candidate_arm) in by_task_arm})
    if not tasks:
        return {
            "paired_tasks": 0,
            "rescued": 0,
            "regressed": 0,
            "net_rescued": 0,
            "mcnemar_p": 1.0,
            "cop_saving_pct_point": None,
            "ci95_low": None,
            "ci95_high": None,
            "valid_draw_ratio": 0.0,
        }

    base_rows: list[tuple[float, float]] = []
    cand_rows: list[tuple[float, float]] = []
    rescued = 0
    regressed = 0
    for t in tasks:
        b_list = by_task_arm[(t, baseline_arm)]
        c_list = by_task_arm[(t, candidate_arm)]
        b_p = sum(x[0] for x in b_list) / len(b_list)
        b_c = sum(x[1] for x in b_list) / len(b_list)
        c_p = sum(x[0] for x in c_list) / len(c_list)
        c_c = sum(x[1] for x in c_list) / len(c_list)
        base_rows.append((b_p, b_c))
        cand_rows.append((c_p, c_c))
        if b_p < 0.5 and c_p >= 0.5:
            rescued += 1
        elif b_p >= 0.5 and c_p < 0.5:
            regressed += 1

    b_tot_p = sum(x[0] for x in base_rows)
    b_tot_c = sum(x[1] for x in base_rows)
    c_tot_p = sum(x[0] for x in cand_rows)
    c_tot_c = sum(x[1] for x in cand_rows)
    if b_tot_p > 0 and c_tot_p > 0 and b_tot_c > 0:
        b_cop = b_tot_c / b_tot_p
        c_cop = c_tot_c / c_tot_p
        point: float | None = round((b_cop - c_cop) / b_cop * 100.0, 2)
    else:
        point = None

    rng = random.Random(seed)
    k = len(tasks)
    samples: list[float] = []
    for _ in range(n_boot):
        idxs = [rng.randrange(k) for _ in range(k)]
        bp = sum(base_rows[i][0] for i in idxs)
        bc = sum(base_rows[i][1] for i in idxs)
        cp = sum(cand_rows[i][0] for i in idxs)
        cc = sum(cand_rows[i][1] for i in idxs)
        if bp > 0 and cp > 0 and bc > 0:
            bcop = bc / bp
            ccop = cc / cp
            samples.append((bcop - ccop) / bcop * 100.0)
    samples.sort()
    return {
        "paired_tasks": k,
        "rescued": rescued,
        "regressed": regressed,
        "net_rescued": rescued - regressed,
        "mcnemar_p": exact_mcnemar_p(rescued, regressed),
        "cop_saving_pct_point": point,
        "ci95_low": round(percentile(samples, 0.025), 2) if samples else None,
        "ci95_high": round(percentile(samples, 0.975), 2) if samples else None,
        "valid_draw_ratio": round(len(samples) / n_boot, 4) if n_boot > 0 else 0.0,
    }


def compute_occam_verdict(
    baseline_stats: dict[str, Any],
    candidate_stats: dict[str, Any],
    cost_ci: dict[str, Any],
    *,
    paired_outcome: dict[str, Any] | None = None,
    min_cost_saving_pct: float = 15.0,
) -> dict[str, Any]:
    """MECE Occam decision rule (`ADOPT` | `INCONCLUSIVE` | `KEEP_SIMPLER`) on 0-100 percentage scale."""
    b_rate = float(baseline_stats.get("pass_rate_pct", 0.0))
    c_rate = float(candidate_stats.get("pass_rate_pct", 0.0))
    delta_pp = round(c_rate - b_rate, 2)
    b_cop = baseline_stats.get("cost_of_pass_usd")
    c_cop = candidate_stats.get("cost_of_pass_usd")
    cop_saving = ((b_cop - c_cop) / b_cop * 100.0) if (b_cop and c_cop is not None and b_cop > 0) else 0.0

    ci_source = paired_outcome if (paired_outcome and paired_outcome.get("ci95_low") is not None) else cost_ci
    ci_lo = ci_source.get("ci95_low")

    if paired_outcome and int(paired_outcome.get("paired_tasks", 0)) > 0:
        rescued = int(paired_outcome.get("rescued", 0))
        regressed = int(paired_outcome.get("regressed", 0))
        net_rescued = rescued - regressed
        mc_p = float(paired_outcome.get("mcnemar_p", 1.0))

        if delta_pp >= 5.0 and (net_rescued >= 3 or mc_p < 0.10):
            return {
                "verdict": "ADOPT",
                "reason": (
                    f"해결률 유의미 상승 ({b_rate:.1f}% → {c_rate:.1f}%, +{delta_pp:.1f}%p, "
                    f"순구제 {net_rescued:+d}건, McNemar p={mc_p:.3f})"
                ),
                "pass_rate_delta_pp": delta_pp,
                "cop_saving_pct": round(cop_saving, 2),
                "net_rescued": net_rescued,
                "mcnemar_p": mc_p,
            }
        if delta_pp >= 0.0 and net_rescued >= 0 and cop_saving >= min_cost_saving_pct and (ci_lo is not None and ci_lo > 0.0):
            return {
                "verdict": "ADOPT",
                "reason": f"동급 이상 해결률({c_rate:.1f}%, 순구제 {net_rescued:+d}건) + Cost-of-Pass -{cop_saving:.1f}% 절감(95% CI 하한 +{ci_lo:.1f}%)",
                "pass_rate_delta_pp": delta_pp,
                "cop_saving_pct": round(cop_saving, 2),
                "net_rescued": net_rescued,
                "mcnemar_p": mc_p,
            }
        if net_rescued >= 1:
            return {
                "verdict": "INCONCLUSIVE",
                "reason": f"양(+)의 순구제({net_rescued:+d}건, +{delta_pp:.1f}%p) 관찰되었으나 검정력 임계값(순구제>=3 또는 p<0.10) 미달 (McNemar p={mc_p:.3f})",
                "pass_rate_delta_pp": delta_pp,
                "cop_saving_pct": round(cop_saving, 2),
                "net_rescued": net_rescued,
                "mcnemar_p": mc_p,
            }
        return {
            "verdict": "KEEP_SIMPLER",
            "reason": f"복잡도 대비 실익 미충족 (해결률 차이 {delta_pp:+.1f}%p, 순구제 {net_rescued:+d}건, Cost-of-Pass 절감 {cop_saving:+.1f}%)",
            "pass_rate_delta_pp": delta_pp,
            "cop_saving_pct": round(cop_saving, 2),
            "net_rescued": net_rescued,
            "mcnemar_p": mc_p,
        }

    # Summary-only fallback (when raw paired records are not supplied)
    if delta_pp >= 5.0:
        return {
            "verdict": "ADOPT",
            "reason": f"해결률 상승 ({b_rate:.1f}% → {c_rate:.1f}%, +{delta_pp:.1f}%p)",
            "pass_rate_delta_pp": delta_pp,
            "cop_saving_pct": round(cop_saving, 2),
        }
    if delta_pp >= 0.0 and cop_saving >= min_cost_saving_pct and (ci_lo is not None and ci_lo > 0.0):
        return {
            "verdict": "ADOPT",
            "reason": f"동급 이상 해결률({c_rate:.1f}%) + Cost-of-Pass -{cop_saving:.1f}% 절감(95% CI 하한 +{ci_lo:.1f}%)",
            "pass_rate_delta_pp": delta_pp,
            "cop_saving_pct": round(cop_saving, 2),
        }
    if delta_pp > 0.0:
        return {
            "verdict": "INCONCLUSIVE",
            "reason": f"소폭 해결률 상승(+{delta_pp:.1f}%p)이나 5.0%p 임계값 미달",
            "pass_rate_delta_pp": delta_pp,
            "cop_saving_pct": round(cop_saving, 2),
        }
    return {
        "verdict": "KEEP_SIMPLER",
        "reason": f"복잡도 대비 실익 미충족 (해결률 차이 {delta_pp:+.1f}%p, Cost-of-Pass 절감 {cop_saving:+.1f}%)",
        "pass_rate_delta_pp": delta_pp,
        "cop_saving_pct": round(cop_saving, 2),
    }


def analyze_evaluator_2x2(records: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Decompose 2 pipeline arms (`run-plan-eval-off`, `run-plan-eval-on`) into a 4-cell 2x2 Evaluator ROI matrix."""
    off_rows = [r for r in records if r.get("arm") == "run-plan-eval-off" and not is_quota_censored(r)]
    on_rows = [r for r in records if r.get("arm") == "run-plan-eval-on" and not is_quota_censored(r)]
    if not off_rows and not on_rows:
        return None

    def _cell_stats(rows: list[dict[str, Any]], use_pre: bool) -> dict[str, Any]:
        if not rows:
            return {"runs": 0, "passed": 0, "pass_rate_pct": 0.0, "total_cost_usd": 0.0, "cost_of_pass_usd": None}
        passed = 0
        total_cost = 0.0
        for r in rows:
            j = (r.get("judge_pre_final_review") if use_pre else None) or r.get("judge") or {}
            if j.get("passed"):
                passed += 1
            lg = r.get("ledger") or {}
            c = float(lg.get("pre_final_review_cost_usd", lg.get("run_cost_usd", 0.0))) if use_pre else float(lg.get("run_cost_usd", 0.0))
            total_cost += c
        return {
            "runs": len(rows),
            "passed": passed,
            "pass_rate_pct": round(passed / len(rows) * 100.0, 1),
            "total_cost_usd": round(total_cost, 6),
            "cost_of_pass_usd": round(total_cost / passed, 6) if passed > 0 else None,
        }

    def _rescue_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
        rescued = 0
        regressed = 0
        inc_costs: list[float] = []
        for r in rows:
            pre = r.get("judge_pre_final_review")
            post = r.get("judge") or {}
            if pre is not None:
                if not pre.get("passed") and post.get("passed"):
                    rescued += 1
                elif pre.get("passed") and not post.get("passed"):
                    regressed += 1
            inc_costs.append(float((r.get("ledger") or {}).get("final_review_incremental_cost_usd", 0.0)))
        return {
            "rescued_tasks": rescued,
            "regressed_tasks": regressed,
            "median_incremental_review_cost_usd": median_iqr_p90(inc_costs)["median"],
        }

    return {
        "cells": {
            "00_no_review": _cell_stats(off_rows, use_pre=True),
            "01_final_review_only": _cell_stats(off_rows, use_pre=False),
            "10_plan_review_only": _cell_stats(on_rows, use_pre=True),
            "11_plan_and_final_review": _cell_stats(on_rows, use_pre=False),
        },
        "final_review_impact_without_plan_eval": _rescue_stats(off_rows),
        "final_review_impact_with_plan_eval": _rescue_stats(on_rows),
    }


def summarize_results(
    records: list[dict[str, Any]],
    *,
    arm_order: list[str] | None = None,
    baseline_arm: str | None = None,
) -> dict[str, Any]:
    present_arms = arm_order or sorted({str(r["arm"]) for r in records})
    arms_summary: dict[str, Any] = {}

    for arm in present_arms:
        all_rows = [r for r in records if r.get("arm") == arm]
        if not all_rows:
            continue
        censored = [r for r in all_rows if is_quota_censored(r)]
        rows = [r for r in all_rows if not is_quota_censored(r)]
        if not rows:
            arms_summary[arm] = {
                "scheduled_runs": len(all_rows),
                "quota_censored_runs": len(censored),
                "runs": 0,
                "passed": 0,
                "pass_rate_pct": 0.0,
                "cost_of_pass_usd": None,
            }
            continue
        passed = [r for r in rows if r.get("judge", {}).get("passed")]
        costs = [float(r["ledger"]["run_cost_usd"]) for r in rows]
        durations = [float(r["duration_sec"]) for r in rows]
        tokens = [float(r["ledger"]["total_tokens"]) for r in rows]
        offloads = [float(r["ledger"]["offloaded_token_share_pct"]) for r in rows]
        parent_peaks = [float(r["ledger"]["parent_max_context_tokens"]) for r in rows]
        cache_hits = [float(r["ledger"]["cache_hit_pct"]) for r in rows]
        tree_steps = [float(r["ledger"]["total_tree_steps"]) for r in rows]

        total_cost = round(sum(costs), 6)
        pass_count = len(passed)
        arms_summary[arm] = {
            "scheduled_runs": len(all_rows),
            "quota_censored_runs": len(censored),
            "runs": len(rows),
            "passed": pass_count,
            "pass_rate_pct": round(pass_count / len(rows) * 100.0, 1),
            "regressions": sum(1 for r in rows if not r.get("judge", {}).get("baseline_passed", True)),
            "total_cost_usd": total_cost,
            "cost_of_pass_usd": round(total_cost / pass_count, 6) if pass_count > 0 else None,
            "run_cost_usd": median_iqr_p90(costs),
            "wall_clock_sec": median_iqr_p90(durations),
            "total_tokens": median_iqr_p90(tokens),
            "offloaded_token_share_pct": median_iqr_p90(offloads),
            "parent_max_context_tokens": median_iqr_p90(parent_peaks),
            "cache_hit_pct": median_iqr_p90(cache_hits),
            "total_tree_steps": median_iqr_p90(tree_steps),
        }

    # Automatic baseline-vs-candidate paired bootstrap & Occam verdicts
    base = baseline_arm or (present_arms[0] if present_arms else None)
    comparisons: dict[str, Any] = {}
    verdicts: dict[str, Any] = {}
    if base and base in arms_summary and arms_summary[base]["runs"] > 0:
        for cand in present_arms:
            if cand == base or cand not in arms_summary or arms_summary[cand]["runs"] == 0:
                continue
            key = f"{cand}_vs_{base}"
            cost_ci = paired_bootstrap_saving_ci(records, base, cand, lambda r: r["ledger"]["run_cost_usd"])
            time_ci = paired_bootstrap_saving_ci(records, base, cand, lambda r: r["duration_sec"])
            ctx_ci = paired_bootstrap_saving_ci(records, base, cand, lambda r: r["ledger"]["parent_max_context_tokens"])
            cop_outcome = paired_outcome_and_cop_ci(records, base, cand)
            comparisons[key] = {
                "cost_saving_pct": cost_ci,
                "cop_saving_pct": cop_outcome,
                "wall_clock_saving_pct": time_ci,
                "parent_context_reduction_pct": ctx_ci,
            }
            verdicts[key] = compute_occam_verdict(arms_summary[base], arms_summary[cand], cost_ci, paired_outcome=cop_outcome)

    valid_n = sum(1 for r in records if not is_quota_censored(r))
    return {
        "baseline_arm": base,
        "arms": arms_summary,
        "comparisons": comparisons,
        "occam_verdicts": verdicts,
        "evaluator_2x2": analyze_evaluator_2x2(records),
        "total_runs": len(records),
        "valid_runs": valid_n,
        "quota_censored_runs": len(records) - valid_n,
    }


def render_suite_report(
    summary: dict[str, Any],
    records: list[dict[str, Any]],
    *,
    title: str = "재사용 A/B 벤치마크 실측 보고서",
) -> str:
    valid_n = summary.get("valid_runs", summary["total_runs"])
    cens_n = summary.get("quota_censored_runs", 0)
    cens_str = f" (유효 {valid_n}회, 쿼터 차단 {cens_n}회 분리)" if cens_n else ""
    lines = [
        f"# {title}",
        "",
        f"- 총 기록: **{summary['total_runs']}회**{cens_str}",
        "- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)",
        "",
        "## 1. 비교군(Arm)별 핵심 지표",
        "",
        "| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for arm, st in summary["arms"].items():
        if st["runs"] == 0:
            lines.append(f"| `{arm}` | `0/0` (쿼터차단 {st['quota_censored_runs']}) | — | N/A | — | — | — |")
            continue
        cop = f"${st['cost_of_pass_usd']:.4f}" if st["cost_of_pass_usd"] is not None else "N/A"
        rc = st["run_cost_usd"]
        wc = st["wall_clock_sec"]
        lines.append(
            f"| `{arm}` | **{st['passed']}/{st['runs']} ({st['pass_rate_pct']}%)** | "
            f"`${rc['median']:.4f}` (`±${rc['iqr']:.4f}`) | **{cop}** | "
            f"`{wc['median']:.1f}s` | `{st['offloaded_token_share_pct']['median']:.1f}%` | "
            f"`{int(st['parent_max_context_tokens']['median']):,}` tok |"
        )

    if summary.get("occam_verdicts"):
        lines.extend(["", "## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI", ""])
        for key, v in summary["occam_verdicts"].items():
            comp = summary["comparisons"].get(key, {})
            c_ci = comp.get("cost_saving_pct", {})
            t_ci = comp.get("wall_clock_saving_pct", {})
            lines.append(
                f"- **`{key}` → `{v['verdict']}`**: {v['reason']} "
                f"(비용 CI `[{c_ci.get('ci95_low')}%, {c_ci.get('ci95_high')}%]`, "
                f"시간 변화 `{t_ci.get('saving_pct_point')}%`)"
            )

    ev22 = summary.get("evaluator_2x2")
    if ev22:
        lines.extend(["", "## 3. Evaluator 2×2 설계·구현 리뷰 ROI 매트릭스 (2런 → 4셀 스냅샷 분해)", ""])
        lines.append("| 셀 (설계 리뷰 · 구현 리뷰) | 통과율 | 누적 환산 비용 ($) | **Cost-of-Pass ($)** |")
        lines.append("| :--- | ---: | ---: | ---: |")
        labels = {
            "00_no_review": "`[0,0]` 무검수 (설계 OFF · 구현 OFF)",
            "01_final_review_only": "`[0,1]` 구현 리뷰만 (설계 OFF · 구현 ON)",
            "10_plan_review_only": "`[1,0]` 설계 리뷰만 (설계 ON · 구현 OFF)",
            "11_plan_and_final_review": "`[1,1]` 양쪽 리뷰 (설계 ON · 구현 ON)",
        }
        for ckey, clabel in labels.items():
            cs = ev22["cells"][ckey]
            ccop = f"${cs['cost_of_pass_usd']:.4f}" if cs["cost_of_pass_usd"] is not None else "N/A"
            lines.append(
                f"| {clabel} | **{cs['passed']}/{cs['runs']} ({cs['pass_rate_pct']}%)** | "
                f"`${cs['total_cost_usd']:.4f}` | **{ccop}** |"
            )
        imp_off = ev22["final_review_impact_without_plan_eval"]
        imp_on = ev22["final_review_impact_with_plan_eval"]
        lines.append(
            f"\n- **구현 리뷰 구제 효과:** 설계 OFF 트랙 구제 `{imp_off['rescued_tasks']}건`(오탐 개입 `{imp_off['regressed_tasks']}건`, 한계 비용 중앙값 `${imp_off['median_incremental_review_cost_usd']:.4f}`), "
            f"설계 ON 트랙 구제 `{imp_on['rescued_tasks']}건`(오탐 개입 `{imp_on['regressed_tasks']}건`, 한계 비용 중앙값 `${imp_on['median_incremental_review_cost_usd']:.4f}`)"
        )

    lines.append("")
    return "\n".join(lines)
