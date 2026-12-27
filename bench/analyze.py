#!/usr/bin/env python3
"""Statistical aggregator: Cost-of-Pass ($), Median/IQR, Paired Bootstrap 95% CI, and Markdown report."""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
from typing import Any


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
    mean = sum(s) / len(s)
    return {
        "median": round(med, 4),
        "q25": round(q25, 4),
        "q75": round(q75, 4),
        "iqr": round(q75 - q25, 4),
        "p90": round(p90, 4),
        "mean": round(mean, 4),
    }


def is_quota_censored(record: dict[str, Any]) -> bool:
    """Return True when the provider rejected the trial due to subscription quota exhaustion."""
    stdout_tail = str(record.get("stdout_tail") or "")
    if '"type":"provider.quota"' in stdout_tail or "hit your weekly limit" in stdout_tail:
        return True
    rc = record.get("returncode")
    tot = int(record.get("ledger", {}).get("total_tokens", 0) or 0)
    return bool(rc not in (0, None) and tot == 0)


def paired_bootstrap_saving_ci(
    records: list[dict[str, Any]],
    baseline_arm: str,
    candidate_arm: str,
    metric_fn,
    *,
    n_boot: int = 5000,
    seed: int = 20261227,
) -> dict[str, Any]:
    """Paired bootstrap 95% CI across shared tasks (excluding quota-censored trials)."""
    by_task_arm: dict[tuple[str, str], list[float]] = {}
    for r in records:
        if is_quota_censored(r):
            continue
        val = metric_fn(r)
        if val is not None:
            by_task_arm.setdefault((str(r["task_id"]), str(r["arm"])), []).append(float(val))

    tasks = sorted(
        {
            tid
            for (tid, arm) in by_task_arm
            if arm == baseline_arm and (tid, candidate_arm) in by_task_arm
        }
    )
    if not tasks:
        return {"paired_tasks": 0, "saving_pct_point": None, "ci95_low": None, "ci95_high": None}

    base_task_means = [sum(by_task_arm[(t, baseline_arm)]) / len(by_task_arm[(t, baseline_arm)]) for t in tasks]
    cand_task_means = [sum(by_task_arm[(t, candidate_arm)]) / len(by_task_arm[(t, candidate_arm)]) for t in tasks]

    base_sum = sum(base_task_means)
    cand_sum = sum(cand_task_means)
    point = ((base_sum - cand_sum) / base_sum * 100.0) if base_sum > 0 else 0.0

    rng = random.Random(seed)
    k = len(tasks)
    samples: list[float] = []
    for _ in range(n_boot):
        idxs = [rng.randrange(k) for _ in range(k)]
        b = sum(base_task_means[i] for i in idxs)
        c = sum(cand_task_means[i] for i in idxs)
        if b > 0:
            samples.append((b - c) / b * 100.0)
    samples.sort()
    return {
        "paired_tasks": k,
        "saving_pct_point": round(point, 2),
        "ci95_low": round(percentile(samples, 0.025), 2) if samples else None,
        "ci95_high": round(percentile(samples, 0.975), 2) if samples else None,
    }


def summarize_results(records: list[dict[str, Any]], arm_order: list[str] | None = None) -> dict[str, Any]:
    present_arms = arm_order or sorted({str(r["arm"]) for r in records})
    arms_summary: dict[str, Any] = {}

    for arm in present_arms:
        all_arm_rows = [r for r in records if r.get("arm") == arm]
        if not all_arm_rows:
            continue
        censored_rows = [r for r in all_arm_rows if is_quota_censored(r)]
        rows = [r for r in all_arm_rows if not is_quota_censored(r)]
        if not rows:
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
        cost_of_pass = round(total_cost / pass_count, 6) if pass_count > 0 else None

        by_tier: dict[str, Any] = {}
        for tier in (1, 2, 3):
            t_rows = [r for r in rows if int(r.get("tier", 0)) == tier]
            if not t_rows:
                continue
            t_pass = sum(1 for r in t_rows if r.get("judge", {}).get("passed"))
            t_cost = sum(float(r["ledger"]["run_cost_usd"]) for r in t_rows)
            by_tier[f"tier_{tier}"] = {
                "runs": len(t_rows),
                "passed": t_pass,
                "pass_rate_pct": round(t_pass / len(t_rows) * 100.0, 1),
                "median_cost_usd": median_iqr_p90([float(r["ledger"]["run_cost_usd"]) for r in t_rows])["median"],
                "cost_of_pass_usd": round(t_cost / t_pass, 6) if t_pass > 0 else None,
                "median_wall_clock_sec": median_iqr_p90([float(r["duration_sec"]) for r in t_rows])["median"],
            }

        arms_summary[arm] = {
            "scheduled_runs": len(all_arm_rows),
            "quota_censored_runs": len(censored_rows),
            "runs": len(rows),
            "passed": pass_count,
            "pass_rate_pct": round(pass_count / len(rows) * 100.0, 1),
            "regressions": sum(1 for r in rows if not r.get("judge", {}).get("baseline_passed", True)),
            "total_cost_usd": total_cost,
            "cost_of_pass_usd": cost_of_pass,
            "run_cost_usd": median_iqr_p90(costs),
            "wall_clock_sec": median_iqr_p90(durations),
            "total_tokens": median_iqr_p90(tokens),
            "offloaded_token_share_pct": median_iqr_p90(offloads),
            "parent_max_context_tokens": median_iqr_p90(parent_peaks),
            "cache_hit_pct": median_iqr_p90(cache_hits),
            "total_tree_steps": median_iqr_p90(tree_steps),
            "by_tier": by_tier,
        }

    comparisons: dict[str, Any] = {}
    if "vanilla-frontier" in arms_summary and "thin-harness" in arms_summary:
        comparisons["thin_vs_vanilla_frontier"] = {
            "cost_saving_pct": paired_bootstrap_saving_ci(
                records, "vanilla-frontier", "thin-harness", lambda r: r["ledger"]["run_cost_usd"]
            ),
            "wall_clock_saving_pct": paired_bootstrap_saving_ci(
                records, "vanilla-frontier", "thin-harness", lambda r: r["duration_sec"]
            ),
            "parent_context_reduction_pct": paired_bootstrap_saving_ci(
                records, "vanilla-frontier", "thin-harness", lambda r: r["ledger"]["parent_max_context_tokens"]
            ),
        }
    if "heavy-harness" in arms_summary and "thin-harness" in arms_summary:
        comparisons["thin_vs_heavy_harness"] = {
            "cost_saving_pct": paired_bootstrap_saving_ci(
                records, "heavy-harness", "thin-harness", lambda r: r["ledger"]["run_cost_usd"]
            ),
            "wall_clock_saving_pct": paired_bootstrap_saving_ci(
                records, "heavy-harness", "thin-harness", lambda r: r["duration_sec"]
            ),
            "parent_context_reduction_pct": paired_bootstrap_saving_ci(
                records, "heavy-harness", "thin-harness", lambda r: r["ledger"]["parent_max_context_tokens"]
            ),
        }
    if "vanilla-opus" in arms_summary and "thin-opus-explore" in arms_summary:
        comparisons["thin_opus_explore_vs_vanilla_opus"] = {
            "cost_saving_pct": paired_bootstrap_saving_ci(
                records, "vanilla-opus", "thin-opus-explore", lambda r: r["ledger"]["run_cost_usd"]
            ),
            "wall_clock_saving_pct": paired_bootstrap_saving_ci(
                records, "vanilla-opus", "thin-opus-explore", lambda r: r["duration_sec"]
            ),
            "parent_context_reduction_pct": paired_bootstrap_saving_ci(
                records, "vanilla-opus", "thin-opus-explore", lambda r: r["ledger"]["parent_max_context_tokens"]
            ),
        }
    if "vanilla-opus" in arms_summary and "thin-flash-default" in arms_summary:
        comparisons["thin_flash_default_vs_vanilla_opus"] = {
            "cost_saving_pct": paired_bootstrap_saving_ci(
                records, "vanilla-opus", "thin-flash-default", lambda r: r["ledger"]["run_cost_usd"]
            ),
            "wall_clock_saving_pct": paired_bootstrap_saving_ci(
                records, "vanilla-opus", "thin-flash-default", lambda r: r["duration_sec"]
            ),
        }

    valid_count = sum(1 for r in records if not is_quota_censored(r))
    censored_count = len(records) - valid_count
    return {
        "arms": arms_summary,
        "comparisons": comparisons,
        "total_runs": len(records),
        "valid_runs": valid_count,
        "quota_censored_runs": censored_count,
    }


def render_markdown_report(summary: dict[str, Any], records: list[dict[str, Any]]) -> str:
    valid_n = summary.get("valid_runs", summary["total_runs"])
    cens_n = summary.get("quota_censored_runs", 0)
    cens_note = f" (유효 완료 **{valid_n}회**, 구독 주간 쿼터 소진 중도 차단 **{cens_n}회** 분리 제외)" if cens_n else ""
    lines = [
        "# 4군 통제 A/B 벤치마크 실측 보고서 (Cost-of-Pass · 속도 · 컨텍스트 위생)",
        "",
        f"- 총 스케줄 실행 횟수: **{summary['total_runs']}회**{cens_note} (호스트 단일 Trial 순차 격리 실행, `bwrap` 클린룸 + 숨김 Oracle 채점)",
        "- 비용 기준: `bench/price_sheet.json` (`2026-12-27` 공식 API 종량제 환산 단가 고정, `session_v2` 부모+자식 트리 전체 합산)",
        "",
        "## 1. 비교군 전체 집계 (유효 실행 기준 중앙값 및 사분위수 범위 IQR)",
        "",
        "| 비교군 (Arm) | 유효 통과율 (쿼터차단) | 과제당 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 (IQR) | 저가 오프로딩 비중 | 부모 피크 컨텍스트 | 캐시 적중률 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for arm, st in summary["arms"].items():
        cop = f"${st['cost_of_pass_usd']:.4f}" if st["cost_of_pass_usd"] is not None else "N/A"
        rc = st["run_cost_usd"]
        wc = st["wall_clock_sec"]
        q_c = st.get("quota_censored_runs", 0)
        q_str = f" (+쿼터차단 {q_c})" if q_c else ""
        lines.append(
            f"| `{arm}` | **{st['passed']}/{st['runs']} ({st['pass_rate_pct']}%)**{q_str} | "
            f"`${rc['median']:.4f}` (`±${rc['iqr']:.4f}`) | **{cop}** | "
            f"`{wc['median']:.1f}s` (`±{wc['iqr']:.1f}s`) | "
            f"`{st['offloaded_token_share_pct']['median']:.1f}%` | "
            f"`{int(st['parent_max_context_tokens']['median']):,}` tok | "
            f"`{st['cache_hit_pct']['median']:.1f}%` |"
        )

    if summary.get("comparisons"):
        lines.extend(["", "## 2. 대응 표본 부트스트랩 비교 (Paired Bootstrap 95% CI, 5,000회 재표집)", ""])
        for label, comp in summary["comparisons"].items():
            c_ci = comp["cost_saving_pct"]
            t_ci = comp["wall_clock_saving_pct"]
            lines.append(
                f"- **`{label}`**: 평균 환산 비용 변화 **`{c_ci['saving_pct_point']}%`** "
                f"(95% CI `[{c_ci['ci95_low']}%, {c_ci['ci95_high']}%]`), "
                f"소요 시간 변화 **`{t_ci['saving_pct_point']}%`** "
                f"(95% CI `[{t_ci['ci95_low']}%, {t_ci['ci95_high']}%]`)"
            )
            if "parent_context_reduction_pct" in comp:
                p_ci = comp["parent_context_reduction_pct"]
                lines.append(
                    f"  - 부모 세션 최대 컨텍스트 피크 절감률: **`{p_ci['saving_pct_point']}%`** "
                    f"(95% CI `[{p_ci['ci95_low']}%, {p_ci['ci95_high']}%]`)"
                )

    lines.extend(["", "## 3. 난이도 계층(Tier 1–3)별 통과율 · Cost-of-Pass · 속도", ""])
    lines.append("| 비교군 | 계층 | 통과 | Cost-of-Pass ($) | 비용 중앙값 ($) | 소요 시간 중앙값 (s) |")
    lines.append("| :--- | :--- | ---: | ---: | ---: | ---: |")
    tier_labels = {
        "tier_1": "Tier 1 (미지 위치 탐색+수정)",
        "tier_2": "Tier 2 (3모듈 직교 병렬 구현)",
        "tier_3": "Tier 3 (고위험 계약·경계 조건)",
    }
    for arm, st in summary["arms"].items():
        for tkey, tlabel in tier_labels.items():
            tb = st["by_tier"].get(tkey)
            if not tb:
                continue
            tcop = f"${tb['cost_of_pass_usd']:.4f}" if tb["cost_of_pass_usd"] is not None else "N/A"
            lines.append(
                f"| `{arm}` | {tlabel} | `{tb['passed']}/{tb['runs']}` | `{tcop}` | "
                f"`${tb['median_cost_usd']:.4f}` | `{tb['median_wall_clock_sec']:.1f}s` |"
            )

    lines.extend(["", "## 4. 개별 Trial 원장", ""])
    lines.append("| # | 과제 | 계층 | 비교군 | 통과 | 비용 ($) | 시간 (s) | 트리 세션(자식) | 오프로딩 (%) | 부모 피크 (tok) |")
    lines.append("| ---: | :--- | :---: | :--- | :---: | ---: | ---: | ---: | ---: | ---: |")
    for idx, r in enumerate(records, start=1):
        if is_quota_censored(r):
            passed_mark = "QUOTA_LIMIT"
        else:
            passed_mark = "PASS" if r.get("judge", {}).get("passed") else "FAIL"
        lg = r["ledger"]
        lines.append(
            f"| {idx} | `{r['task_id']}` | T{r['tier']} | `{r['arm']}` | **{passed_mark}** | "
            f"`${lg['run_cost_usd']:.4f}` | `{r['duration_sec']:.1f}` | "
            f"`{lg['session_count']} ({lg['child_session_count']})` | "
            f"`{lg['offloaded_token_share_pct']:.1f}%` | `{lg['parent_max_context_tokens']:,}` |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze raw_runs.jsonl and emit summary.json + summary.md")
    parser.add_argument("input_jsonl", type=Path)
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args()

    records = [
        json.loads(line)
        for line in args.input_jsonl.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    summary = summarize_results(records)
    out_dir = args.out_dir or args.input_jsonl.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = render_markdown_report(summary, records)
    (out_dir / "summary.md").write_text(md, encoding="utf-8")
    print(f"Wrote {out_dir / 'summary.json'} and {out_dir / 'summary.md'}")


if __name__ == "__main__":
    main()
