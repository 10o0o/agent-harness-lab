# Benchmark Scorecard

Cumulative 1,694 controlled trials: 1,617 trials through the public launch and core-fix campaigns plus 77 single-binary `baekji` 0.0.4 uncurated full-split runs against sealed official `dsh`.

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
| **baekji** | 0.0.5 | Native Rust (ELF) | **1.9 ms** (1.0x) / **2.3 ms** | **5.3 MB** (1.0x) | **9.3 MB** (9.3 MB) | Runtime 0, npm 0, `.so` 3 |
| OpenCode | v2.6.7 | Bundled Bun/JS ELF | 48.0 ms (25.3x) / 49.9 ms | 84.4 MB (15.9x) | 258.7 MB (258.7 MB) | Runtime 0, npm 0, `.so` 4 |
| Codex CLI | 0.180.0 | Node.js launcher + Rust/musl | 77.9 ms (41.0x) / 81.3 ms | 59.1 MB (11.1x) | 416.2 MB (302.7 MB) | Runtime 1 (Node), npm 1, `.so` 0 |
| `dsh` | 0.4.0-rc.2 | Node.js + npm tree | 115.8 ms (60.9x) / 117.9 ms | 77.5 MB (14.6x) | 738.8 MB (0.0 MB) | Runtime 1 (Node), npm 824, `.so` 0 |

### 1.2 Minimal 1-Turn Input Token Overhead (System Prompt and Tool Schemas)

| Model Family | Harness | 1-Turn Input Tokens | Multiplier vs `baekji` | Latency |
| :--- | :--- | ---: | ---: | ---: |
| DeepSeek V4.1 Flash (high reasoning) | **baekji** | **1,345 tok** | **1.00x** | 1.26s |
| DeepSeek V4.1 Flash (high reasoning) | `dsh` (first-party) | 5,067 tok | 3.77x | 2.80s |
| DeepSeek V4.1 Flash (high reasoning) | OpenCode | 5,459 tok | 4.06x | 4.04s |
| GPT-6.2 Sol (medium reasoning) | **baekji** | **1,101 tok** | **1.00x** | 1.68s |
| GPT-6.2 Sol (medium reasoning) | Codex CLI (first-party) | 12,067 tok | 10.96x | 2.76s |

---

## 2. Third-Party Reproducibility: Official Harbor 0.32.0 Live Parity

Verified with a static `x86_64-unknown-linux-musl` binary (12 MB, 0 external `.so` files) using the official Harbor adapter ([harbor_baekji_agent.py](bench/harbor_baekji_agent.py)). Official `harbor run` scored **3/3 PASS** (Mean 1.000, 0 exceptions, 3m 58s), matching our custom `bench/` cleanroom 100%. Source ledger: [harbor-parity-check/summary.md](bench/results/harbor-parity-check/summary.md).

| Task (Terminal-Bench 2.0) | Official Harbor 0.32.0 | Harbor Steps / Peak | Custom `bench/` | `bench/` Steps / Peak | Parity |
| :--- | :---: | ---: | :---: | ---: | :---: |
| `break-filter-js-from-html` | PASS (reward 1.0) | 6 st / 5,824 tok | PASS | 7 st / 7,023 tok | Match |
| `fix-code-vulnerability` | PASS (reward 1.0) | 11 st / 16,364 tok | PASS | 7 st / 6,082 tok | Match |
| `kv-store-grpc` | PASS (reward 1.0) | 6 st / 3,689 tok | PASS | 6 st / 4,025 tok | Match |

---

## 3. Uncurated Full-Split Benchmarks: `baekji` 0.0.4 vs Official `dsh` (DeepSeek V4.1 Flash, high)

All three public suites ran without task selection (**77 paired tasks, 154 sealed trials**) using a single frozen `baekji` 0.0.4 binary (200-step default, 240k automatic compaction ceiling, synchronous `bash` `wait: true`) against sealed official `dsh` 0.4.0-rc.2 records under the identical 3-layer anti-cheat seal ([METHODOLOGY.md](METHODOLOGY.md#2-three-layer-anti-reward-hacking-seal)).

| Suite / Split | Paired Tasks (Runs) | `baekji` 0.0.4 Pass | Official `dsh` Pass | Exact McNemar `p` | Wall Time (`baekji` vs `dsh`, Δ%) | Avg Peak Context (`baekji` vs `dsh`, Δ%) | Total Cost (`baekji` vs `dsh`, Δ%) | Ledger |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| Senior SWE-bench Full-25 | 25 (50) | **11/25 (44.0%)** | 9/25 (36.0%) | 0.625 | 15,305.7s vs **13,448.3s** (+13.8%) | **141,246** vs 165,779 (**-14.8%**) | **$1.8433** vs $3.0588 (**-39.7%**) | [senior-swe-25](bench/results/exp34a-senior-swebench-full25-v004-vs-dsh/summary.md) |
| SWE-bench-Live Core-12 | 12 (24) | **6/12 (50.0%)** | 5/12 (41.7%) | 1.000 | 1,945.3s vs **1,678.6s** (+15.9%) | **49,299** vs 55,870 (**-11.8%**) | **$0.2221** vs $0.4788 (**-53.6%***) | [swe-live-12](bench/results/exp34b-swebench-live-core12-v004-vs-dsh/summary.md) |
| Terminal-Bench 2.0 40/88 (600s cap) | 40 (80) | 27/40 (67.5%) | **29/40 (72.5%)** | 0.727 | 13,156.4s vs **9,672.1s** (+36.0%) | **37,457** vs 43,347 (**-13.6%**) | **$0.9287** vs $1.2958 (**-28.3%**) | [tb2-40](bench/results/exp34c-tbench-prefix40-v004-vs-dsh/summary.md) |
| **Pooled Uncurated Total** | **77 (154)** | **44/77 (57.1%)** | **43/77 (55.8%)** | **1.000** | 30,407.5s vs **24,799.0s** (+22.6%) | **73,000** vs 85,049 (**-14.2%**) | **$2.9940** vs $4.8335 (**-38.1%**) | [Report 31](docs/research/31-exp34-v004-fullsplit77-single-binary-vs-dsh-2026.md) |

*Provider routing matched 73/77 tasks (94.8%): 25/25 (100%) on Senior SWE-bench and 40/40 (100%) on Terminal-Bench 2.0. On strictly 100%-provider-matched 65 tasks (Senior SWE-bench 25 + Terminal-Bench 2.0 40), total cost was **$2.7719** vs $4.3546 (**-36.3%**). On SWE-bench-Live, 4 tasks fell back from Vercel to OpenCode Go after a transient Vercel transport error. The earlier `baekji` 0.0.1 baseline (41/77 vs 43/77, peak -25.9%, time -3.4%) is preserved in [Report 30](docs/research/30-oss-launch-fullsplit-and-footprint-campaign-2026.md).*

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

## 5. Frontier Head-to-Head: `baekji` vs Official Codex CLI (GPT-6.2 Sol and GPT-6.3 Astra)

All GPT-6.2 Sol stage-2 comparisons executed serially (`workers=1`, 0 quota 429s) with overlap-aware timing and cumulative `codex exec resume` usage normalization. GPT-6.3 Astra rows cite strictly symmetric wire-effort runs only (excluding an earlier asymmetric wire-downgrade check).

| Suite | Tasks (Runs) | `baekji` | Codex CLI | Delta (`baekji` vs Codex CLI) | Ledger |
| :--- | :---: | :--- | :--- | :--- | :--- |
| L1 Behavioral Micro (GPT-6.2 Sol, medium) | 6 (12) | **6/6**, **95.7s**, peak **1,846**, **$0.0470** | 6/6, 130.7s, peak 13,724, $0.1244 | Time **-26.7%**, peak **-86.5%**, cost **-62.2%** (6/6) | [l1-gpt62](bench/results/l1-gpt62-baekji-vs-codex/summary.md) |
| L3 3-Turn Pivot (GPT-6.2 Sol, medium) | 3 turns (6) | **3/3**, 306.3s, T3 peak **24,231**, **$0.2308** | 3/3, **254.8s**, T3 peak 50,020, $0.2594 | Peak **-51.6%**, cost **-11.0%**, time +20.2% | [l3-baekji](bench/results/l3-multiturn-eval-smoke/summary.md) vs [l3-codex](bench/results/l3-gpt62-codex-cli/summary.md) |
| Extreme 3-Task (GPT-6.2 Sol, medium) | 3 (6) | 1/3 (1/3, 2/7, PASS), 665.7s, peak **25,690**, **$0.4365** | 1/3 (1/3, 2/7, PASS), **482.7s**, peak 40,251, $0.6469 | Exact subtest parity, peak **-36.2%**, cost **-32.5%** | [extreme-gpt62](bench/results/stage2-gpt62-extreme-baekji-vs-codex/summary.md) |
| Hard-9 Discriminating (GPT-6.2 Sol, medium) | 9 (30) | 5/9 (55.6%), `async_bash=true` | 5/9 (55.6%) | Pass parity, cost **-36.1%** (PASS -50.2%), peak **-42.2%** (9/9) | [hard-9](bench/results/exp19-hard-discriminating-ab/summary.md) |
| Fullstack 3-Layer Offline (GPT-6.2 Sol, medium) | 4 (12) | 4/4 (GPT-6.2 Sol and Flash both 4/4) | 4/4 (GPT-6.2 Sol) | Time **-7.0%**, cost **-28.6%**, peak **-53.7%** | [fullstack-3layer](bench/results/exp22-p02-fullstack-v2/summary.md) |
| GPT-6.3 Astra Hard-4 Rescue and Neutral xarray (medium, high) | 4 + 1 (18) | Medium 0/4 (exact subtest tie); neutral xarray high **18/18 PASS** | Medium 0/4; neutral xarray high **18/18 PASS** | Cost **-27.9% to -38.9%**, peak **-37.9% to -40.0%**, steps -19.3% to -32.7% | [astra-med](bench/results/exp24-gpt63-astra-rescue/summary.md), [astra-high](bench/results/exp24b-gpt63-astra-high-rescue/summary.md), [xarray-neutral](bench/results/exp24c-fb-xarray-neutral-high/summary.md) |
| GPT-6.3 Astra Extreme Long-Horizon (max, 25m, 32k–35k reasoning tok) | 1 (2) | 0/1 (2/4), 1,544.3s, 65 st, peak **82,395**, **$5.0881** | 0/1 (2/4), 1,513.1s, 132 st, peak 182,355, $10.1280 | Exact 2/4 parity, cost **-49.8%**, peak **-54.8%**, steps **-50.8%** | [astra-max](bench/results/exp27-prefect-astra-max/summary.md) |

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
| Automatic 3-tier model escalation (GPT-6.2 to GPT-6.3 Astra) | DROP | Cost rose 5.6x–7.4x while failing to break the senior root-cause ceiling (`ssb-prefect-rec` medium to max 0/12); keep manual `/model` and `/thinking` control only | [26](docs/research/26-exp24-gpt63-astra-rescue-ab-2026.md) |

---

## 8. Limitations, Failure Forensics, and Mid-Campaign Fixes

1. **Single-binary full-split rerun vs partial patching (41/77 to 44/77, pooled `p = 1.000`):** In the initial `baekji` 0.0.1 run (Report 30), all 4 Senior SWE-bench tasks solved exclusively by `dsh` (`electric`, `plausible`, `posthog`, `turborepo`) stopped at the old `--max-steps 120` cap and compaction amnesia bug. Rather than cherry-picking only the 4/5 patched tasks into the headline table, all 77 tasks were re-measured from scratch on a single frozen `baekji` 0.0.4 binary with the 240k automatic compaction ceiling (Report 31). Senior SWE-bench rose from 8/25 to 11/25 (recovering all 4 previously `dsh`-only tasks with max peak capped at 240,946 tokens), SWE-bench-Live rose from 4/12 to 6/12, and pooled cost fell -38.1% (-36.3% on 65 strictly provider-matched tasks).
2. **Where `baekji` trailed on wall time and Terminal-Bench 2.0 timeouts (trace-verified forensics):** Pooled wall time on the daytime 77-task `0.0.4` run was +22.6% higher than `dsh` (30,407.5s vs 24,799.0s), and Terminal-Bench 2.0 finished at 27/40 vs `dsh` 29/40 (`p = 0.727`, compared with a 29/40 tie during the nighttime `0.0.1` run). Raw trace audits separate three concrete causes rather than harness logic regressions:
   - **Daytime Vercel AI Gateway decoding slowdown (approx. 50% lower TPS):** Across Vercel-routed trials, aggregate decoding throughput dropped from **140.1 tok/s** in the nighttime runs (134.5 tok/s on Terminal-Bench 2.0; 142.8 tok/s across all 41 nighttime Vercel runs) to **70.4 tok/s** during the daytime rerun (69.4 tok/s on Terminal-Bench 2.0), while OpenCode Go stayed flat (190.4 vs 186.1 tok/s including reasoning). Every Vercel-lane 600s timeout spent under 80s in tools and over 475s–553s waiting on LLM streaming: `build-cython-ext` (tool 77.0s vs LLM 519.5s at 64.0 tok/s; passed in 235.6s at 169.8 tok/s at night), `code-from-image` (tool 41.4s vs LLM 553.2s at 63.2 tok/s), `dna-assembly` (tool 31.2s vs LLM 537.1s at 71.9 tok/s), `filter-js-from-html` (tool 29.3s vs LLM 522.8s at 64.8 tok/s), and `gpt2-codegolf` (tool 51.4s vs LLM 475.2s at 58.5 tok/s).
   - **Tool-scope difference on `gcode-to-text` (vision vs text-only `read`):** Official `dsh` rendered G-code to PNG and called its built-in `read_image` vision tool 5 times to pass in 107.3s. Because `baekji` 0.0.4's `read` tool is text-only, the model fell back to Python ASCII rendering and spent 586.3s of LLM reasoning (9.3s tool time) before hitting the 600s cap. Follow-up `baekji` 0.0.5 adds multimodal PNG/JPEG/GIF/WEBP support directly inside `read`, verified separately in [multimodal-read-ablation](bench/results/exp35-multimodal-read-ablation/summary.md) (`gcode-to-text` PASS in 129.7s, `code-from-image` PASS in 23.4s; excluded from the sealed 0.0.4 table).
   - **Container `apt-get` mirror bottleneck on `compile-compcert`:** `baekji` spent 465.7s of its 507.3s total tool time (LLM time only 73.7s) waiting on container `apt-get` mirror downloads (`apt-get update` and toolchain installation) before hitting the 600s cap.
   - **Codex CLI overlap on GPT-6.2 Sol:** On 3-turn sessions and extreme 3-task GPT-6.2 Sol runs, Codex CLI finished 17%–27% faster through native `unified_exec` overlapping tool and model turns while `baekji` matched pass/subtest outcomes at 11.0%–32.5% lower cost and 36.2%–51.6% lower peak context.
3. **Mid-campaign benchmark issues found and fixed cleanly:**
   - FeatureBench Lv2 false positive: missing `test_patch` application caused false passes. Patched and re-run cleanly.
   - Reward hacking by DeepSeek V4.1 Flash: run logs exposed `urllib`, `git clone https://...`, and container `curl` lookups against upstream repositories. Sealed permanently in `bench/core/cleanroom_net.py`.
   - Terminal-Bench 2.0 `uvx: command not found` false negative: the `/etc/hosts` GitHub block prevented post-run `/tests/test.sh` `uv` installs. Patched in `bench/adapters/tbench.py` (`b137105`) to restore `/etc/hosts` strictly after agent exit and before grading, then re-measured cleanly.
   - Senior SWE-bench PostHog Docker build timeout: raised the container build limit from 900s to 1800s in `bench/adapters/senior_swebench.py` for 25/25 completed tasks.
