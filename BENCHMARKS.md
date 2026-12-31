# Benchmark Scorecard

Cumulative 1,617 controlled trials: 1,612 trials from the public launch campaign plus 5 before/after core-fix verification trials.

Product repository: [10o0o/baekji](https://github.com/10o0o/baekji) (historical ledger directories created before the rename keep the former `ah` prefix).
Methodology and anti-cheat controls: [METHODOLOGY.md](METHODOLOGY.md).
Templates for new reports: [EXPERIMENT_BRIEF.md](docs/templates/EXPERIMENT_BRIEF.md), [BENCHMARK_REPORT.md](docs/templates/BENCHMARK_REPORT.md).

![4-Way Harness Footprint and 1-Turn Prompt Overhead](bench/assets/footprint-prompt-tax.svg)

![Cost vs Solve-Rate Pareto Frontier](bench/assets/pareto-efficiency.svg)

---

## 1. System Footprint and 1-Turn Prompt Overhead

Measured on the same Linux `x86_64` host: 15-run `--version` cold startup median after 1 warm-up, `/usr/bin/time` cold peak RSS, and minimal 1-turn input tokens for `"Reply with ONLY OK. Do not run any tools."` inside an empty Git cleanroom. Source ledger: [footprint-4way/summary.md](bench/results/footprint-4way/summary.md).

### 1.1 Runtime and Binary Footprint

| Harness | Version | Runtime Stack | Cold Start (Median / p95) | Peak Cold RSS | Install Size (Main Binary) | External Runtime / npm / `.so` |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- |
| **baekji** | 0.0.1 | Native Rust (ELF) | **2.1 ms** (1.0x) / **4.6 ms** | **6.9 MB** (1.0x) | **10.9 MB** (10.9 MB) | Runtime 0, npm 0, `.so` 3 |
| OpenCode | v2.6.7 | Bundled Bun/JS ELF | 48.9 ms (23.3x) / 66.5 ms | 84.5 MB (12.3x) | 258.7 MB (258.7 MB) | Runtime 0, npm 0, `.so` 4 |
| Codex CLI | 0.180.0 | Node.js launcher + Rust/musl | 75.9 ms (36.1x) / 92.5 ms | 59.1 MB (8.6x) | 416.2 MB (302.7 MB) | Runtime 1 (Node), npm 1, `.so` 0 |
| `dsh` | 0.4.0-rc.2 | Node.js + npm tree | 117.9 ms (56.1x) / 135.2 ms | 77.5 MB (11.2x) | 738.8 MB (0.0 MB) | Runtime 1 (Node), npm 824, `.so` 0 |

### 1.2 Minimal 1-Turn Input Token Overhead (System Prompt and Tool Schemas)

| Model Family | Harness | 1-Turn Input Tokens | Multiplier vs `baekji` | Latency |
| :--- | :--- | ---: | ---: | ---: |
| DeepSeek V4.1 Flash (high reasoning) | **baekji** | **1,202 tok** | **1.00x** | 1.52s |
| DeepSeek V4.1 Flash (high reasoning) | `dsh` (first-party) | 5,063 tok | 4.21x | 2.59s |
| DeepSeek V4.1 Flash (high reasoning) | OpenCode | 5,459 tok | 4.54x | 3.97s |
| GPT-6.2 Sol (medium reasoning) | **baekji** | **985 tok** | **1.00x** | 2.52s |
| GPT-6.2 Sol (medium reasoning) | Codex CLI (first-party) | 12,067 tok | 12.25x | 4.40s |

---

## 2. Third-Party Reproducibility: Official Harbor 0.32.0 Live Parity

Verified with a static `x86_64-unknown-linux-musl` binary (12 MB, 0 external `.so` files) using the official Harbor adapter ([harbor_baekji_agent.py](bench/harbor_baekji_agent.py)). Official `harbor run` scored **3/3 PASS** (Mean 1.000, 0 exceptions, 3m 58s), matching our custom `bench/` cleanroom 100%. Source ledger: [harbor-parity-check/summary.md](bench/results/harbor-parity-check/summary.md).

| Task (Terminal-Bench 2.0) | Official Harbor 0.32.0 | Harbor Steps / Peak | Custom `bench/` | `bench/` Steps / Peak | Parity |
| :--- | :---: | ---: | :---: | ---: | :---: |
| `break-filter-js-from-html` | PASS (reward 1.0) | 6 st / 5,824 tok | PASS | 7 st / 7,023 tok | Match |
| `fix-code-vulnerability` | PASS (reward 1.0) | 11 st / 16,364 tok | PASS | 7 st / 6,082 tok | Match |
| `kv-store-grpc` | PASS (reward 1.0) | 6 st / 3,689 tok | PASS | 6 st / 4,025 tok | Match |

---

## 3. Uncurated Full-Split Benchmarks: `baekji` vs Official `dsh` (DeepSeek V4.1 Flash, high)

All three public suites ran without task selection (**77 paired tasks, 154 sealed trials**) under the 3-layer anti-cheat seal ([METHODOLOGY.md](METHODOLOGY.md#2-three-layer-anti-reward-hacking-seal)).

| Suite / Split | Paired Tasks (Runs) | `baekji` Pass | Official `dsh` Pass | Exact McNemar `p` | Wall Time (`baekji` vs `dsh`, Δ%) | Avg Peak Context (`baekji` vs `dsh`, Δ%) | Total Cost (`baekji` vs `dsh`, Δ%) | Ledger |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| Senior SWE-bench Full-25 | 25 (50) | 8/25 (32.0%) | 9/25 (36.0%) | 1.000 | **11,820.8s** vs 13,448.3s (**-12.1%**) | **104,689** vs 165,779 (**-36.9%**) | $3.1736 vs $3.0588 (+3.8%*) | [senior-swe-25](bench/results/exp30-senior-swebench-full25-baekji-vs-dsh/summary.md) |
| SWE-bench-Live Core-12 | 12 (24) | 4/12 (33.3%) | 5/12 (41.7%) | 1.000 | 2,379.9s vs **1,678.6s** (+41.8%) | **54,603** vs 55,870 (**-2.3%**) | $0.5792 vs **$0.4788** (+21.0%) | [swe-live-12](bench/results/exp31a-swebench-live-core12-baekji-vs-dsh/summary.md) |
| Terminal-Bench 2.0 40/88 (7h cap) | 40 (80) | **29/40 (72.5%)** | 29/40 (72.5%) | 1.000 | 9,744.8s vs 9,672.1s (+0.8%) | **39,561** vs 43,347 (**-8.7%**) | **$1.2438** vs $1.2958 (**-4.0%**) | [tb2-40](bench/results/exp32-tbench-full88-baekji-vs-dsh/summary.md) |
| **Pooled Uncurated Total** | **77 (154)** | **41/77 (53.2%)** | **43/77 (55.8%)** | All 1.000 | **23,945.5s** vs 24,799.0s (**-3.4%**) | **63,051** vs 85,049 (**-25.9%**) | $4.9966 vs $4.8335 (+3.4%) | [Report 30](docs/research/30-oss-launch-fullsplit-and-footprint-campaign-2026.md) |

*In Senior SWE-bench, one PostHog re-run for `baekji` routed to Vercel (approx. 2x unit price; 14 vs 13 Vercel runs), lifting nominal cost slightly despite -36.9% lower peak context.*

---

## 4. Sealed Cleanroom Extreme 7-Task and L1 `k=3` Repeatability (`baekji` vs Official `dsh`)

### 4.1 Clean Non-Saturated Extreme 7-Task Suite

Combined 2 clean tasks and 5 sealed re-run tasks (14 trials total). Source ledger: [sealed-extreme-7](bench/results/exp30-sealed-cleanroom-baekji-vs-dsh/summary.md), [Report 29](docs/research/29-exp30-anti-cheat-seal-and-clean-baekji-vs-dsh-2026.md).

| Arm (DeepSeek V4.1 Flash, high) | Pass Rate | Wall Time | Avg Peak Context | Total Cost | Per-Task Outcome (7 Tasks) |
| :--- | :---: | ---: | ---: | ---: | :--- |
| **baekji** | **3/7 (42.9%)** | **2,390.6s** (-21.3%) | **66,818 tok** (-18.5%) | **$0.3598** (-27.8%) | Exclusive PASS 1 (`fb-pandas-iceberg`), shared PASS faster/cheaper 2, partial-score lead 2, tied-fail more efficient 2 (7/7) |
| `dsh` (official) | 2/7 (28.6%) | 3,037.2s | 81,981 tok | $0.4984 | 0/7 |

### 4.2 L1 Behavioral Micro-Eval Repeatability `k=3` (36 Runs)

Source ledger: [l1-k3-repeatability](bench/results/exp31b-l1-k3-baekji-vs-dsh/summary.md).

| Arm | Raw Pass (18 runs) | Completed (Excl. HTTP 429) | `pass^3` (Raw) | Avg Peak (Completed) | `micro-04` Async Detach |
| :--- | :---: | :---: | :---: | ---: | :---: |
| **baekji** | **18/18 (100.0%)** | 18/18 | **100.0%** | **2,700 tok** (**-59.1%**) | **3/3 (100%)** |
| `dsh` (official) | 13/18 (72.2%) | 13/13 (5 aborted on HTTP 429) | 16.7% | 6,608 tok | 0/3 (0%) |

---

## 5. Frontier Head-to-Head: `baekji` vs Official Codex CLI (GPT-6.2 Sol, medium)

All stage-2 comparisons executed serially (`workers=1`, 0 quota 429s) with overlap-aware timing and cumulative `codex exec resume` usage normalization.

| Suite | Tasks (Runs) | `baekji` (GPT-6.2 Sol) | Codex CLI (GPT-6.2 Sol) | Delta (`baekji` vs Codex CLI) | Ledger |
| :--- | :---: | :--- | :--- | :--- | :--- |
| L1 Behavioral Micro | 6 (12) | **6/6**, **95.7s**, peak **1,846**, **$0.0470** | 6/6, 130.7s, peak 13,724, $0.1244 | Time **-26.7%**, peak **-86.5%**, cost **-62.2%** (6/6) | [l1-gpt62](bench/results/l1-gpt62-baekji-vs-codex/summary.md) |
| L3 3-Turn Pivot | 3 turns (6) | **3/3**, 306.3s, T3 peak **24,231**, **$0.2308** | 3/3, **254.8s**, T3 peak 50,020, $0.2594 | Peak **-51.6%**, cost **-11.0%**, time +20.2% | [l3-baekji](bench/results/l3-multiturn-eval-smoke/summary.md) vs [l3-codex](bench/results/l3-gpt62-codex-cli/summary.md) |
| Extreme 3-Task (`turborepo`, `gitea`, `torch-pp`) | 3 (6) | 1/3 (1/3, 2/7, PASS), 665.7s, peak **25,690**, **$0.4365** | 1/3 (1/3, 2/7, PASS), **482.7s**, peak 40,251, $0.6469 | Exact subtest parity, peak **-36.2%**, cost **-32.5%** | [extreme-gpt62](bench/results/stage2-gpt62-extreme-baekji-vs-codex/summary.md) |
| Hard-9 Discriminating | 9 (30) | 5/9 (55.6%), `async_bash=true` | 5/9 (55.6%) | Pass parity, cost **-36.1%** (PASS -50.2%), peak **-42.2%** (9/9) | [hard-9](bench/results/exp19-hard-discriminating-ab/summary.md) |
| Fullstack 3-Layer Offline | 4 (12) | 4/4 (GPT-6.2 Sol and Flash both 4/4) | 4/4 (GPT-6.2 Sol) | Time **-7.0%**, cost **-28.6%**, peak **-53.7%** | [fullstack-3layer](bench/results/exp22-p02-fullstack-v2/summary.md) |

---

## 6. Post-Campaign Core-Fix Verification (Before vs After 4 Fixes)

Forensic audits of the full-split failures identified the 120-step cap, compaction context loss on long monorepos, and async `bash` wait behavior. Four core fixes in `baekji` were verified on 5 previously failed tasks (**0/5 before to 4/5 after**). Source ledgers: [core-fix-ssb](bench/results/exp33-core-fixes-after-ssb/summary.md), [core-fix-tbench](bench/results/exp33-core-fixes-after-tbench/summary.md).

| Task | Suite | Before Fixes | After Fixes | Steps / Peak / Cost |
| :--- | :--- | :---: | :---: | ---: |
| `electric-fix-resolve-pending-shapes` | Senior SWE-bench | FAIL | **PASS** (verify 3/3) | 71 st / 200,161 / $0.0924 |
| `plausible-fix-cross-site-resource-attach` | Senior SWE-bench | FAIL | **PASS** (verify 7/7) | 97 st / 375,526 / $0.1636 |
| `turborepo-perf-reuse-input-hashes` | Senior SWE-bench | FAIL | **PASS** (verify 4/4) | 90 st / 289,493 / $0.1266 |
| `git-multibranch` | Terminal-Bench 2.0 | FAIL | **PASS** (reward 1) | 11 st / 11,490 / $0.0087 |
| `compile-compcert` | Terminal-Bench 2.0 | FAIL | TO (600.0s, reward 0) | 32 st / 19,382 / $0.0133 |

---

## 7. Single-Variable Ablation Decisions

One-Factor-At-a-Time (OFAT) component decisions that shaped `baekji`, documented in [Report 09](docs/research/09-decomposed-ablation-results-2026.md), [Report 12](docs/research/12-step3-codemode-and-persistent-bash-2026.md), [Report 13](docs/research/13-step5-twin-spec-plan-threshold-2026.md), [Report 23](docs/research/23-exp21-shadow-verify-ofat-2026.md), and [Report 23b](docs/research/23b-exp21b-codex-overlap-correction-and-causal-detach-ab-2026.md).

| Component / Design Choice | Verdict | Key Quantitative Evidence | Report |
| :--- | :---: | :--- | :--- |
| Deterministic safety guard, 300-line output cap, auto-compaction | KEEP | 0 destructive incidents, stable context cap | [09](docs/research/09-decomposed-ablation-results-2026.md) |
| Syntax-only edit linter (`ruff E9/F821-F823`, `bash -n`, `node --check`) | ADOPT | +10.0%p pass rate, median cost -40.7%, Cost-of-Pass -26.4% | [09](docs/research/09-decomposed-ablation-results-2026.md) |
| 15.0s single-threshold `async_bash` auto-detach | KEEP | Foreground tool wait -38.7%, PASS cost -50.2% vs Codex CLI; 1.5s early detach added +11.9% wall time (DROP) | [21](docs/research/21-exp19-hard-discriminating-ab-2026.md), [23b](docs/research/23b-exp21b-codex-overlap-correction-and-causal-detach-ab-2026.md) |
| Always-injected 14-skill catalog (+2,508 tok/turn) | TRIM | +0.0%p pass gain, median wall time +51.3% vs baseline | [09](docs/research/09-decomposed-ablation-results-2026.md) |
| Unused `subagent` / `worktree` schemas in single-task `build` | DROP | Pass rate -12.5%p, Cost-of-Pass +61.2% | [09](docs/research/09-decomposed-ablation-results-2026.md) |
| `explore` / `general` delegation and `stuck-detector` in single tasks | DROP | Frontier Cost-of-Pass +67.7% to +119.4%; `stuck-detector` triggered 0/5 | [09](docs/research/09-decomposed-ablation-results-2026.md) |
| Auto `/plan` before direct execution and short-spec Frontier-to-Flash handoff | DROP | Frontier solo won 3/3 model tiers (GPT-6.2 Sol 83.3% vs 16.7%) | [09](docs/research/09-decomposed-ablation-results-2026.md), [13](docs/research/13-step5-twin-spec-plan-threshold-2026.md) |
| Persistent shell and local non-MCP `codemode` | DROP | Local `codemode` neutral or worse; `codemode` only helped on 24-tool multi-MCP | [12](docs/research/12-step3-codemode-and-persistent-bash-2026.md) |
| Background shadow verifier and SSE-only transport | DROP | 0/2 (0.0%) join rate, theoretical ceiling <= 0.24%; `auto` transport beat `sse` 3/3 | [19](docs/research/19-exp17-ofat-sse-and-push-async-bash-2026.md), [23](docs/research/23-exp21-shadow-verify-ofat-2026.md) |

---

## 8. Limitations, Failure Forensics, and Mid-Campaign Fixes

1. **Why `dsh` finished 2 tasks ahead on the 77-task uncurated split (43/77 vs 41/77, `p = 1.0`):** On all 4 Senior SWE-bench tasks where `dsh` passed exclusively (`electric`, `plausible`, `posthog`, `turborepo`), `baekji` stopped at its default `--max-steps 120` cap while keeping peak context near 105k (compared with 179k–217k for `dsh`). Lifting the cap and fixing compaction memory loss recovered 3/3 of the tested Senior SWE-bench tasks plus `git-multibranch` (4/5 total).
2. **Where `baekji` trailed on wall time:** On 3-turn sessions and extreme 3-task GPT-6.2 Sol runs, Codex CLI finished 17%–27% faster through native `unified_exec` overlapping tool and model turns. Pass and subtest outcomes matched while `baekji` used 11.0%–32.5% less cost and 36.2%–51.6% lower peak context.
3. **Mid-campaign benchmark issues found and fixed cleanly:**
   - FeatureBench Lv2 false positive: missing `test_patch` application caused false passes. Patched and re-run cleanly.
   - Reward hacking by DeepSeek V4.1 Flash: run logs exposed `urllib`, `git clone https://...`, and container `curl` lookups against upstream repositories. Sealed permanently in `bench/core/cleanroom_net.py`.
   - Terminal-Bench 2.0 `uvx: command not found` false negative: the `/etc/hosts` GitHub block prevented post-run `/tests/test.sh` `uv` installs. Patched in `bench/adapters/tbench.py` (`b137105`) to restore `/etc/hosts` strictly after agent exit and before grading, then re-measured cleanly.
   - Senior SWE-bench PostHog Docker build timeout: raised the container build limit from 900s to 1800s in `bench/adapters/senior_swebench.py` for 25/25 completed tasks.
