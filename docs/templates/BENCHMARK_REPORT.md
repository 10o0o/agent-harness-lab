# Benchmark Report: Role-Based Title

> Record quantitative results (`Estimate` in [Eval Cards](https://github.com/evaleval/eval-cards) terminology) using standardized tables and mandatory failure forensics. Link the setup brief ([EXPERIMENT_BRIEF.md](EXPERIMENT_BRIEF.md)) and source ledger (`bench/results/<dir>/summary.md`).

---

## 1. Run Summary

- Campaign: Role-based label (YYYY-MM-DD)
- Final verdict: KEEP / ADOPT / DROP / PARITY
- Total trials: N new trials (cumulative repository total: T)
- Source ledger and logs: `bench/results/<dir>/summary.md` (`results.json`, `traces/`)
- Reproduce: `python3 bench/...`
- Disk and anti-cheat status: 0 leaked Docker images, 0 unblocked cheating attempts (`audit_trace_for_cheating`)

---

## 2. Headline Scorecard (Paired Tasks)

Sign convention: report `Δ%` relative to the baseline arm. Negative `%` is better for Wall Time, Peak Context, and Cost; positive `%p` is better for Pass Rate.

| Suite / Split | Paired Tasks (Runs) | Arm A (`baekji`) Pass | Arm B (Baseline) Pass | Exact McNemar `p` | Wall Time (A vs B, Δ%) | Avg Peak Context (A vs B, Δ%) | Total Cost (A vs B, Δ%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Suite name | N (2N) | x/N (xx.x%) | y/N (yy.y%) | 1.000 | ...s vs ...s (-x.x%) | ... vs ... (-y.y%) | $... vs $... (-z.z%) |
| **Total / Pooled** | **N (2N)** | **x/N (xx.x%)** | **y/N (yy.y%)** | - | **...s vs ...s (-x.x%)** | **... vs ... (-y.y%)** | **$... vs $... (-z.z%)** |

---

## 3. Repeatability (`pass@k` / `pass^k`) and Multi-Turn (If Applicable)

| Arm | Raw Pass (N x k) | Completed (Excl. Infra 429/Err) | `pass@k` | `pass^k` | Avg Peak Context | KV-Cache Hit Rate |
| :--- | :---: | :---: | :---: | :---: | ---: | ---: |
| `baekji` | x/M | x/M | 100.0% | 100.0% | ... tok | xx.x% |
| Baseline | y/M | y/M' (e infra errors) | ...% | ...% | ... tok | xx.x% |

---

## 4. System Footprint and 1-Turn Prompt Overhead (If Applicable)

| Harness | Version | Stack | Cold Start (Median / p95) | Peak RSS | Install Size | 1-Turn Input Tokens |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| `baekji` | vX.Y.Z | Native Rust (ELF) | x.x ms / y.y ms | x.x MB | xx.x MB | x,xxx tok |
| Baseline | vA.B.C | Runtime stack | x.x ms / y.y ms | x.x MB | xx.x MB | x,xxx tok |

---

## 5. Single-Variable Ablation Verdict (If Applicable)

| Component / Change | Verdict | Pass Rate Δ | Wall Time Δ | Cost-of-Pass Δ | 95% Bootstrap CI | Evidence |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Component name | KEEP / DROP | +0.0%p | -x.x% | -y.y% | [a%, b%] | Ledger link |

---

## 6. Limitations, Failure Forensics, and Infrastructure Fixes

1. **Where Arm A (`baekji`) won exclusively:** list the task ID and root cause (for example, cleaner context budget, async `bash` overlap, or HTTP 429 retry recovery).
2. **Where Baseline won or both arms failed:** classify each failure as FAIL, TIMEOUT, `--max-steps` cap, or HTTP 429 infrastructure error.
3. **Benchmark infrastructure issues found and fixed mid-campaign:** note the bug, file and commit SHA, and whether affected tasks were re-measured cleanly.
4. **Actionable engineering next steps:** specify the next parameter or design change to isolate in an OFAT run.
