#!/usr/bin/env python3
"""Pure-Python SVG chart generator for open-source benchmark reporting (`baekji` & `agent-harness-lab`).

Generates two self-contained, zero-dependency, GitHub light/dark-safe SVGs directly from
verified `bench/results/**/results.json` ledgers:
  1. `pareto-efficiency.svg`    — Cost vs Solve-Rate Pareto frontier across GPT-6.2/6.3 (vs Codex CLI)
                                  and DeepSeek V4.1 Flash (vs official dsh) suites.
  2. `footprint-prompt-tax.svg` — 4-way harness footprint (cold start, RSS, install size) and
                                  minimal 1-turn system-prompt + tool-schema token tax.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import shutil
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCH_DIR.parent


def _esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _svg_header(width: int, height: int, title: str) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{_esc(title)}">',
        f"  <title>{_esc(title)}</title>",
        "  <defs>",
        "    <style>",
        "      text { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }",
        "      .title { font-size: 17px; font-weight: 700; fill: #0f172a; }",
        "      .subtitle { font-size: 12px; fill: #475569; }",
        "      .panel-title { font-size: 13.5px; font-weight: 700; fill: #0f172a; }",
        "      .label { font-size: 11.5px; fill: #1e293b; font-weight: 600; }",
        "      .muted { font-size: 10.5px; fill: #64748b; }",
        "      .val { font-size: 11px; font-weight: 700; fill: #0f172a; }",
        "      .axis { font-size: 10.5px; fill: #475569; }",
        "      .badge { font-size: 10px; font-weight: 700; }",
        "    </style>",
        "  </defs>",
        f'  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>',
    ]


def build_footprint_svg(footprint_data: dict[str, Any]) -> str:
    w, h = 980, 520
    lines = _svg_header(w, h, "4-Way Coding Agent Harness Footprint and 1-Turn Prompt Overhead")
    lines.append('  <text x="28" y="34" class="title">4-Way Harness Footprint &amp; 1-Turn Prompt Overhead (Same Linux x86_64 Host)</text>')
    lines.append(
        '  <text x="28" y="54" class="subtitle">'
        "Measured under identical cleanroom conditions (--version x15 median, /usr/bin/time RSS, empty-repo 1-turn input tokens)"
        "</text>"
    )

    by_name = {h_item["harness"]: h_item for h_item in footprint_data["harnesses"]}
    order = ["baekji", "opencode", "codex-cli", "dsh"]
    colors = {
        "baekji": "#2563eb",
        "opencode": "#64748b",
        "codex-cli": "#0f766e",
        "dsh": "#7c3aed",
    }

    # 3 top mini-panels: Cold Start (ms), Cold Peak RSS (MB), Install Disk Size (MB)
    panels = [
        ("Cold Startup (--version median)", "ms", lambda x: float(x["startup"]["median_ms"]), 28, 76, 294),
        ("Cold Peak Memory (RSS)", "MB", lambda x: float(x["startup"]["cold_max_rss_mb"] or 0.0), 342, 76, 294),
        ("Install Footprint (Disk)", "MB", lambda x: float(x["install_dir_mb"]), 656, 76, 296),
    ]

    for ptitle, unit, getter, px, py, pw in panels:
        ph = 186
        lines.append(f'  <rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="8" fill="#ffffff" stroke="#e2e8f0"/>')
        lines.append(f'  <text x="{px + 14}" y="{py + 24}" class="panel-title">{_esc(ptitle)}</text>')
        vals = [getter(by_name[k]) for k in order]
        vmax = max(vals) if max(vals) > 0 else 1.0
        base_v = vals[0] if vals[0] > 0 else 1.0
        bar_x = px + 76
        max_bar_w = pw - 190
        for idx, name in enumerate(order):
            v = vals[idx]
            by = py + 44 + idx * 33
            bw = max(4.0, (v / vmax) * max_bar_w)
            ratio = f" ({v / base_v:.1f}x)" if idx > 0 else " (1.0x)"
            lines.append(f'  <text x="{px + 12}" y="{by + 14}" class="label">{_esc(name)}</text>')
            lines.append(
                f'  <rect x="{bar_x}" y="{by}" width="{bw:.1f}" height="20" rx="4" fill="{colors[name]}" opacity="0.92"/>'
            )
            val_txt = f"{v:.1f} {unit}{ratio}" if idx > 0 else f"{v:.1f} {unit}"
            lines.append(f'  <text x="{bar_x + bw + 6:.1f}" y="{by + 14}" class="val">{_esc(val_txt)}</text>')

    # Bottom wide panel: Minimal 1-Turn Prompt Tax (DeepSeek tokenizer & GPT-6.2 tokenizer)
    bx, by, bw, bh = 28, 282, 924, 210
    lines.append(f'  <rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="8" fill="#ffffff" stroke="#e2e8f0"/>')
    lines.append(
        f'  <text x="{bx + 16}" y="{by + 25}" class="panel-title">'
        'Minimal 1-Turn Input Tokens: System Prompt + Tool Schema Overhead ("Reply with ONLY OK")'
        "</text>"
    )
    lines.append(
        f'  <text x="{bx + 16}" y="{by + 43}" class="muted">'
        "Apples-to-apples per tokenizer in an empty cleanroom Git repo; lower means more context budget left for user code."
        "</text>"
    )

    pt_rows = footprint_data.get("prompt_tax") or []
    ds_rows = [r for r in pt_rows if r["model_family"] == "deepseek"]
    gpt_rows = [r for r in pt_rows if r["model_family"] == "gpt62"]

    def _draw_tax_group(rows: list[dict[str, Any]], gx: int, gy: int, gw: int, gtitle: str) -> None:
        lines.append(f'  <text x="{gx}" y="{gy}" class="label">{_esc(gtitle)}</text>')
        if not rows:
            return
        max_tok = max(int(r["first_turn_input_tokens"]) for r in rows) or 1
        base_tok = next((int(r["first_turn_input_tokens"]) for r in rows if r["harness"] == "baekji"), 1)
        bar_left = gx + 82
        bar_max = gw - 210
        for i, r in enumerate(rows):
            tok = int(r["first_turn_input_tokens"])
            ry = gy + 16 + i * 36
            rw = max(6.0, (tok / max_tok) * bar_max)
            hname = r["harness"]
            mult = tok / base_tok if base_tok else 1.0
            lines.append(f'  <text x="{gx}" y="{ry + 16}" class="label">{_esc(hname)}</text>')
            lines.append(
                f'  <rect x="{bar_left}" y="{ry}" width="{rw:.1f}" height="22" rx="4" fill="{colors.get(hname, "#475569")}" opacity="0.92"/>'
            )
            lbl = f"{tok:,} tok" if hname == "baekji" else f"{tok:,} tok ({mult:.2f}x)"
            lines.append(f'  <text x="{bar_left + rw + 8:.1f}" y="{ry + 16}" class="val">{_esc(lbl)}</text>')

    _draw_tax_group(ds_rows, bx + 18, by + 68, 430, "DeepSeek V4.1 Flash Tokenizer (3 Harnesses)")
    lines.append(f'  <line x1="{bx + 462}" y1="{by + 56}" x2="{bx + 462}" y2="{by + bh - 16}" stroke="#e2e8f0" stroke-width="1"/>')
    _draw_tax_group(gpt_rows, bx + 482, by + 68, 424, "GPT-6.2 Sol Tokenizer (baekji vs Codex CLI)")

    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def _paired_metrics(path: Path, arm_a: str, arm_b: str) -> dict[str, Any]:
    data = _load_json(path)
    by_t: dict[str, dict[str, Any]] = {}
    for r in data:
        tid = str(r.get("task_id") or r.get("short"))
        by_t.setdefault(tid, {})[r["arm"]] = r
    pids = sorted(tid for tid, m in by_t.items() if arm_a in m and arm_b in m)
    out: dict[str, Any] = {"n": len(pids)}
    for key, arm in (("a", arm_a), ("b", arm_b)):
        rows = [by_t[t][arm] for t in pids]
        passed = sum(1 for r in rows if (r.get("judge") or {}).get("passed"))
        cost = sum(float((r.get("ledger") or {}).get("run_cost_usd") or 0.0) for r in rows)
        peak = sum(int((r.get("ledger") or {}).get("parent_max_context_tokens") or 0) for r in rows) / max(1, len(rows))
        out[key] = {
            "pass_rate": round(passed / max(1, len(pids)) * 100.0, 1),
            "passed": passed,
            "cost_per_task": cost / max(1, len(pids)),
            "total_cost": cost,
            "avg_peak": peak,
        }
    return out


def build_pareto_svg() -> str:
    # Load verified ledgers from disk (Harbor 0.32.0 TB-2.1 Full-89 + Senior SWE-bench Full-25 + Live-12 supp.)
    tb = _paired_metrics(BENCH_DIR / "results/exp37-harbor-tb21-full89-baekji-vs-dsh/results.json", "baekji", "dsh")
    ssb = _paired_metrics(BENCH_DIR / "results/exp34a-senior-swebench-full25-v004-vs-dsh/results.json", "baekji", "dsh")
    live = _paired_metrics(BENCH_DIR / "results/exp34b-swebench-live-core12-v004-vs-dsh/results.json", "baekji", "dsh")
    tb_gpt = _paired_metrics(BENCH_DIR / "results/exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex/results.json", "baekji", "codex")
    l1_gpt = _load_json(BENCH_DIR / "results/l1-gpt62-baekji-vs-codex/results.json")
    l1_k3 = _load_json(BENCH_DIR / "results/exp31b-l1-k3-baekji-vs-dsh/results.json")
    l3_baekji_ds = _load_json(BENCH_DIR / "results/l3-deepseek-ah-high/results.json")
    l3_dsh_ds = _load_json(BENCH_DIR / "results/l3-deepseek-dsh-high/results.json")
    l3_baekji_gpt = _load_json(BENCH_DIR / "results/l3-multiturn-eval-smoke/results.json")
    l3_codex_gpt = _load_json(BENCH_DIR / "results/l3-gpt62-codex-cli/results.json")
    exp19 = _load_json(BENCH_DIR / "results/exp19-hard-discriminating-ab/results.json")
    exp22 = _load_json(BENCH_DIR / "results/exp22-p02-fullstack-v2/results.json")

    def _sum_arm(rows: list[dict[str, Any]], arm: str, exclude_ids: set[str] | None = None) -> tuple[float, float]:
        sub = [r for r in rows if r.get("arm") == arm and str(r.get("task_id") or r.get("short")) not in (exclude_ids or set())]
        if not sub:
            return 0.0, 0.0
        pr = sum(1 for r in sub if (r.get("judge") or {}).get("passed")) / len(sub) * 100.0
        cpt = sum(float((r.get("ledger") or {}).get("run_cost_usd") or 0.0) for r in sub) / len(sub)
        return round(pr, 1), cpt

    # Panel A (Left): GPT-6.2 Sol #medium (baekji vs Codex CLI) — Cost/Task vs Solve Rate
    gpt_pairs = [
        (
            "TB-2.1 Hard-30",
            tb_gpt["a"]["pass_rate"],
            tb_gpt["a"]["cost_per_task"],
            tb_gpt["b"]["pass_rate"],
            tb_gpt["b"]["cost_per_task"],
        ),
        (
            "Hard-9",
            *_sum_arm(exp19, "rust-async-shadow", {"tb-feal-diff", "feal-differential-cryptanalysis"}),
            *_sum_arm(exp19, "codex-cli-vanilla", {"tb-feal-diff", "feal-differential-cryptanalysis"}),
        ),
        ("Fullstack 3-Layer", *_sum_arm(exp22, "ah-gpt62"), *_sum_arm(exp22, "codex-cli-vanilla")),
        ("L1 Micro (6)", *_sum_arm(l1_gpt, "ah-gpt62"), *_sum_arm(l1_gpt, "codex-cli")),
        (
            "L3 3-Turn",
            100.0,
            sum(float(r["ledger"]["run_cost_usd"]) for r in l3_baekji_gpt) / 3.0,
            100.0,
            float(l3_codex_gpt[-1]["ledger"]["run_cost_usd"]) / 3.0,  # cumulative final turn / 3
        ),
    ]

    # Panel B (Right): DeepSeek V4.1 Flash #high (baekji vs Official dsh) — Cost/Task vs Solve Rate
    ds_l1_a = _sum_arm(l1_k3, "ah-flash")
    ds_l1_b = _sum_arm(l1_k3, "dsh-flash")
    ds_pairs = [
        ("TB-2.1 (89)", tb["a"]["pass_rate"], tb["a"]["cost_per_task"], tb["b"]["pass_rate"], tb["b"]["cost_per_task"]),
        ("Senior SWE-25", ssb["a"]["pass_rate"], ssb["a"]["cost_per_task"], ssb["b"]["pass_rate"], ssb["b"]["cost_per_task"]),
        ("Live-12 (supp.)", live["a"]["pass_rate"], live["a"]["cost_per_task"], live["b"]["pass_rate"], live["b"]["cost_per_task"]),
        ("L1 k=3 (18)", ds_l1_a[0], ds_l1_a[1], ds_l1_b[0], ds_l1_b[1]),
        (
            "L3 3-Turn",
            100.0,
            sum(float(r["ledger"]["run_cost_usd"]) for r in l3_baekji_ds) / 3.0,
            100.0,
            sum(float(r["ledger"]["run_cost_usd"]) for r in l3_dsh_ds) / 3.0,
        ),
    ]

    w, h = 980, 510
    lines = _svg_header(w, h, "Cost vs Solve-Rate Pareto Efficiency: baekji vs First-Party Harnesses")
    lines.append('  <text x="28" y="34" class="title">Cost vs. Solve-Rate Pareto Frontier: baekji vs. First-Party Official Harnesses</text>')
    lines.append(
        '  <text x="28" y="54" class="subtitle">'
        "Upper-left is better (higher solve rate, lower USD/task). Dashed lines connect the same suite from official harness to baekji."
        "</text>"
    )

    def _draw_scatter(
        px: int,
        py: int,
        pw: int,
        ph: int,
        ptitle: str,
        opp_name: str,
        opp_color: str,
        pairs: list[tuple[str, float, float, float, float]],
        max_x: float,
        x_ticks: list[float],
    ) -> None:
        lines.append(f'  <rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="8" fill="#ffffff" stroke="#e2e8f0"/>')
        lines.append(f'  <text x="{px + 16}" y="{py + 24}" class="panel-title">{_esc(ptitle)}</text>')

        # Legend on its own dedicated row below the title (zero title/legend overlap)
        lx = px + 22
        ly_leg = py + 43
        lines.append(f'  <circle cx="{lx}" cy="{ly_leg - 4}" r="5.0" fill="#2563eb"/>')
        lines.append(f'  <text x="{lx + 10}" y="{ly_leg}" class="muted">baekji</text>')
        lines.append(f'  <rect x="{lx + 68}" y="{ly_leg - 9.5}" width="10" height="10" rx="2" fill="{opp_color}"/>')
        lines.append(f'  <text x="{lx + 84}" y="{ly_leg}" class="muted">{_esc(opp_name)}</text>')

        plot_x0 = px + 54
        plot_y0 = py + 72
        plot_w = pw - 78
        plot_h = ph - 122

        def sx(val: float) -> float:
            return plot_x0 + min(1.0, max(0.0, val / max_x)) * plot_w

        def sy(pct: float) -> float:
            return plot_y0 + plot_h - min(1.0, max(0.0, pct / 100.0)) * plot_h

        # Gridlines
        for pct in (0, 25, 50, 75, 100):
            gy = sy(pct)
            lines.append(f'  <line x1="{plot_x0}" y1="{gy:.1f}" x2="{plot_x0 + plot_w}" y2="{gy:.1f}" stroke="#e2e8f0" stroke-dasharray="3,3"/>')
            lines.append(f'  <text x="{plot_x0 - 8}" y="{gy + 4:.1f}" text-anchor="end" class="axis">{pct}%</text>')
        for xt in x_ticks:
            gx = sx(xt)
            lines.append(f'  <line x1="{gx:.1f}" y1="{plot_y0}" x2="{gx:.1f}" y2="{plot_y0 + plot_h}" stroke="#e2e8f0" stroke-dasharray="3,3"/>')
            lbl = f"${xt:.2f}" if max_x >= 0.1 else f"${xt:.3f}"
            lines.append(f'  <text x="{gx:.1f}" y="{plot_y0 + plot_h + 18}" text-anchor="middle" class="axis">{lbl}</text>')

        # Axes
        lines.append(f'  <line x1="{plot_x0}" y1="{plot_y0}" x2="{plot_x0}" y2="{plot_y0 + plot_h}" stroke="#94a3b8" stroke-width="1.2"/>')
        lines.append(f'  <line x1="{plot_x0}" y1="{plot_y0 + plot_h}" x2="{plot_x0 + plot_w}" y2="{plot_y0 + plot_h}" stroke="#94a3b8" stroke-width="1.2"/>')
        lines.append(
            f'  <text x="{plot_x0 + plot_w / 2:.1f}" y="{plot_y0 + plot_h + 38}" text-anchor="middle" class="muted">'
            "Mean Cost per Task (USD, lower is better)"
            "</text>"
        )

        # Explicit label offsets (dx, dy) relative to midpoint x and min(ay, by_p) y — zero overlap with markers
        label_nudge = {
            "TB-2.1 Hard-30": (54, 16),
            "Hard-9": (0, -14),
            "Fullstack 3-Layer": (44, -12),
            "L1 Micro (6)": (8, -12),
            "L3 3-Turn": (4, 22),
            "Senior SWE-25": (0, -14),
            "Live-12 (supp.)": (-8, 42),
            "TB-2.1 (89)": (14, -14),
            "L1 k=3 (18)": (42, -12),
        }

        for label, pr_a, c_a, pr_b, c_b in pairs:
            ax, ay = sx(c_a), sy(pr_a)
            bx_p, by_p = sx(c_b), sy(pr_b)
            # Connector line
            lines.append(
                f'  <line x1="{bx_p:.1f}" y1="{by_p:.1f}" x2="{ax:.1f}" y2="{ay:.1f}" '
                f'stroke="#94a3b8" stroke-width="1.6" stroke-dasharray="4,2"/>'
            )
            # Opponent square
            lines.append(
                f'  <rect x="{bx_p - 5.5:.1f}" y="{by_p - 5.5:.1f}" width="11" height="11" rx="2" '
                f'fill="{opp_color}" stroke="#ffffff" stroke-width="1.2"/>'
            )
            # baekji circle
            lines.append(
                f'  <circle cx="{ax:.1f}" cy="{ay:.1f}" r="6.5" fill="#2563eb" stroke="#ffffff" stroke-width="1.5"/>'
            )
            # Label placed cleanly near midpoint with headroom above 100% line
            dx, dy = label_nudge.get(label, (0, -12))
            if label == "L3 3-Turn" and opp_name.startswith("dsh"):
                dx, dy = (42, 22)
            lx_p = max(plot_x0 + 34, min(plot_x0 + plot_w - 46, (ax + bx_p) / 2.0 + dx))
            ly_p = max(plot_y0 - 14, min(plot_y0 + plot_h - 8, min(ay, by_p) + dy))
            lines.append(f'  <text x="{lx_p:.1f}" y="{ly_p:.1f}" text-anchor="middle" class="badge" fill="#0f172a">{_esc(label)}</text>')

    _draw_scatter(
        28, 76, 454, 406,
        "GPT-6.2 Sol #medium (baekji vs. Codex CLI)",
        "Codex CLI", "#0f766e",
        gpt_pairs, max_x=0.35, x_ticks=[0.0, 0.10, 0.20, 0.30],
    )
    _draw_scatter(
        498, 76, 454, 406,
        "DeepSeek V4.1 Flash #high (baekji vs. Official dsh)",
        "dsh (official)", "#7c3aed",
        ds_pairs, max_x=0.15, x_ticks=[0.0, 0.05, 0.10, 0.15],
    )

    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate OSS SVG benchmark charts.")
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "assets"))
    parser.add_argument("--copy-to", default=str(REPO_ROOT.parent / "baekji/docs/assets"))
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    fp_data = _load_json(BENCH_DIR / "results/footprint-4way/results.json")
    fp_svg = build_footprint_svg(fp_data)
    pareto_svg = build_pareto_svg()

    p_fp = out_dir / "footprint-prompt-tax.svg"
    p_pa = out_dir / "pareto-efficiency.svg"
    p_fp.write_text(fp_svg, encoding="utf-8")
    p_pa.write_text(pareto_svg, encoding="utf-8")
    print(f"Generated {p_fp} ({p_fp.stat().st_size} bytes)", flush=True)
    print(f"Generated {p_pa} ({p_pa.stat().st_size} bytes)", flush=True)

    if args.copy_to:
        dst = Path(args.copy_to).resolve()
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p_fp, dst / p_fp.name)
        shutil.copy2(p_pa, dst / p_pa.name)
        print(f"Copied SVGs -> {dst}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
