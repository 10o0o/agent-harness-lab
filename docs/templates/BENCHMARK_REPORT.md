# [EXP-NN] Benchmark Report: Title

> **Template usage:** Record final quantitative results (`Estimate` in Eval Cards terminology) using standardized tables and mandatory failure forensics. Link the corresponding setup brief ([EXPERIMENT_BRIEF.md](EXPERIMENT_BRIEF.md)) and raw ledger (`bench/results/<dir>/summary.md`).

---

## 1. Run Summary

- **Experiment ID:** `EXP-NN` (`YYYY-MM-DD`)
- **Final Verdict:** `KEEP` \| `ADOPT` \| `DROP` \| `PARITY`
- **Total Trials:** `N` new trials (Cumulative repository total: `T`)
- **Ledger & Raw Traces:** `bench/results/<exp-dir>/summary.md` (`results.json`, `traces/`)
- **Reproduce:** `python3 bench/...`
- **Disk & Anti-Cheat Status:** `0` leaked Docker images · `0` unblocked cheating attempts (`audit_trace_for_cheating`)

---

## 2. Headline Scorecard (Paired Tasks)

> **Sign convention:** Always report `Δ%` relative to the baseline arm (negative `%` is better for Wall Time, Peak Context, and Cost; positive `%p` is better for Pass Rate).

| Suite / Split | Paired Tasks (Runs) | Arm A (`baekji`) Pass | Arm B (Baseline) Pass | Exact McNemar `p` | Wall Time (A vs B, Δ%) | Avg Peak Context (A vs B, Δ%) | Total Cost (A vs B, Δ%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `<suite-name>` | `N` (`2N`) | `x/N (xx.x%)` | `y/N (yy.y%)` | `1.000` | `...s` vs `...s` (`-x.x%`) | `...` vs `...` (`-y.y%`) | `$...` vs `$...` (`-z.z%`) |
| **Total / Pooled** | **`N` (`2N`)** | **`x/N (xx.x%)`** | **`y/N (yy.y%)`** | — | **`...s` vs `...s` (`-x.x%`)** | **`...` vs `...` (`-y.y%`)** | **`$...` vs `$...` (`-z.z%`)** |

---

## 3. Repeatability (`pass@k` / `pass^k`) & Multi-Turn (If Applicable)

| Arm | Raw Pass (`N × k`) | Completed (Excl. Infra 429/Err) | `pass@k` | `pass^k` | Avg Peak Context | KV-Cache Hit Rate |
| :--- | :---: | :---: | :---: | :---: | ---: | ---: |
| `baekji` | `x/M` | `x/M` | `100.0%` | `100.0%` | `... tok` | `xx.x%` |
| `<baseline>` | `y/M` | `y/M'` (`e` infra errors) | `...%` | `...%` | `... tok` | `xx.x%` |

---

## 4. System Footprint & 1-Turn Prompt Tax (If Applicable)

| Harness | Version | Stack | Cold Start (Median / p95) | Peak RSS | Install Size | 1-Turn Input Tokens |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| `baekji` | `vX.Y.Z` | Native Rust (ELF) | `x.x ms` / `y.y ms` | `x.x MB` | `xx.x MB` | `x,xxx tok` |
| `<baseline>` | `vA.B.C` | `<runtime>` | `x.x ms` / `y.y ms` | `x.x MB` | `xx.x MB` | `x,xxx tok` |

---

## 5. Single-Variable Ablation Verdict (If Applicable)

| Component / Change | Verdict | Pass Rate Δ | Wall Time Δ | Cost-of-Pass Δ | 95% Bootstrap CI | Evidence |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `<component>` | `KEEP` / `DROP` | `+0.0%p` | `-x.x%` | `-y.y%` | `[a%, b%]` | `<ledger>` |

---

## 6. Honest Limitations, Failure Forensics & Infrastructure Fixes

> **Required section:** Never omit where the tested harness lost, hit a ceiling, or required a harness/benchmark bugfix.

1. **Where Arm A (`baekji`) won exclusively:**
   - `<task-id>`: root cause (e.g., cleaner context budget, async bash overlap, or 429 retry recovery).
2. **Where Baseline won or both arms failed (Model Ceiling vs Harness Cap):**
   - `<task-id>`: exact failure taxonomy (`FAIL` vs `TIMEOUT` vs `--max-steps` cap vs `HTTP 429` infra error).
3. **Benchmark Infrastructure Issues Found & Patched Mid-Campaign:**
   - `<issue>` → fixed in `<file>` (commit `<sha>`) and re-measured cleanly (if applicable).
4. **Actionable Engineering Next Steps:**
   - Concrete parameter or architecture change to test in the next OFAT experiment.
