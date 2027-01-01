# Benchmark Scorecard

Cumulative 1,954 controlled trials: 1,694 trials through the initial launch and single-binary full-split campaigns, 2 multimodal `read` ablation runs, 178 stock Harbor 0.32.0 Terminal-Bench 2.1 Verified Full-89 runs (`baekji` 0.0.6 vs built-in `deepseek-harness` 0.4.0-rc.2), 60 stock Harbor 0.32.0 Terminal-Bench 2.1 Verified Hard-30 runs (`baekji` 0.0.6 vs built-in Codex CLI 0.180.0 on GPT-6.2 Sol medium), and 20 stock Harbor 0.32.0 Terminal-Bench 4.1 CPU-Only early prefix checkpoint runs (`baekji` 0.0.7 vs built-in Codex CLI 0.180.0 on GPT-6.3 Astra high).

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
| **baekji** | 0.0.7 | Native Rust (ELF) | **1.9 ms** (1.0x) / **2.3 ms** | **5.4 MB** (1.0x) | **9.5 MB** (9.5 MB) | Runtime 0, npm 0, `.so` 3 |
| OpenCode | v2.6.7 | Bundled Bun/JS ELF | 49.4 ms (26.0x) / 51.8 ms | 84.4 MB (15.6x) | 258.7 MB (258.7 MB) | Runtime 0, npm 0, `.so` 4 |
| Codex CLI | 0.180.0 | Node.js launcher + Rust/musl | 80.2 ms (42.2x) / 82.4 ms | 59.1 MB (10.9x) | 416.2 MB (302.7 MB) | Runtime 1 (Node), npm 1, `.so` 0 |
| `dsh` | 0.4.0-rc.2 | Node.js + npm tree | 115.3 ms (60.7x) / 119.0 ms | 77.6 MB (14.3x) | 738.8 MB (0.0 MB) | Runtime 1 (Node), npm 824, `.so` 0 |

### 1.2 Minimal 1-Turn Input Token Overhead (System Prompt and Tool Schemas)

| Model Family | Harness | 1-Turn Input Tokens | Multiplier vs `baekji` | Latency |
| :--- | :--- | ---: | ---: | ---: |
| DeepSeek V4.1 Flash (high reasoning) | **baekji** | **1,346 tok** | **1.00x** | 1.79s |
| DeepSeek V4.1 Flash (high reasoning) | `dsh` (first-party) | 5,064 tok | 3.76x | 2.64s |
| DeepSeek V4.1 Flash (high reasoning) | OpenCode | 5,457 tok | 4.05x | 3.80s |
| GPT-6.2 Sol (medium reasoning) | **baekji** | **1,100 tok** | **1.00x** | 1.86s |
| GPT-6.2 Sol (medium reasoning) | Codex CLI (first-party) | 12,070 tok | 10.97x | 4.35s |

---

## 2. Official Harbor 0.32.0 Reproducibility and Live Parity

All external Terminal-Bench evaluations use stock `harbor run` with a static `x86_64-unknown-linux-musl` `baekji` binary (0 external `.so` dependencies) via [bench/harbor_baekji_agent.py](bench/harbor_baekji_agent.py).

- **Terminal-Bench 2.1 Verified Full-89 (DeepSeek V4.1 Flash high, 178 stock `harbor run` trials):** Completed 89/89 paired tasks (`baekji` 0.0.6 vs Harbor's official built-in `deepseek-harness` 0.4.0-rc.2) with 0 missing records, 0 unrecovered infra or HTTP 429 errors, 89/89 active reasoning traces in both arms, and 100% OpenCode Go provider parity. Full breakdown is in Section 3 and [Report 32](docs/research/32-exp37-harbor-tb21-full89-and-126-task-scorecard-2026.md).
- **Terminal-Bench 2.1 Verified Hard-30 (GPT-6.2 Sol medium, 60 stock `harbor run` trials):** Completed all 30/30 official `difficulty = "hard"` paired tasks serially (`-n 1`, `baekji` 0.0.6 vs Harbor's built-in `codex` 0.180.0 with read-only static `musl` and CA bundle mounts, 0 quota/infra/429 errors). Full breakdown including the 2:2 turn-1 upstream safety refusal split is in Section 5 and [Report 33](docs/research/33-exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex-2027.md).
- **Prior Terminal-Bench 2.0 3-Task Parity Check:** Verified 3/3 PASS (Mean 1.000, 0 exceptions, 3m 58s) matching our custom `bench/` runner 100%. Source ledger: [harbor-parity-check/summary.md](bench/results/harbor-parity-check/summary.md).

---

## 3. Uncurated Full-Split Benchmarks: `baekji` vs Official `dsh` (DeepSeek V4.1 Flash, high)

All **126 paired public tasks (252 runs, 0 HTTP 429 across all 252 runs)** are grouped by benchmark verification tier so human-verified evaluations stay distinct from automated post-cutoff PR streams.

| Tier | Suite / Split | Paired Tasks (Runs) | `baekji` Pass | Official `dsh` Pass | Exact McNemar `p` | Agent Exec Time (`baekji` vs `dsh`, Δ%) | Avg Peak Context (`baekji` vs `dsh`, Δ%) | Total Cost (`baekji` vs `dsh`, Δ%) | Ledger |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Primary (Verified)** | **Terminal-Bench 2.1 Verified Full-89** (Harbor 0.32.0, `baekji` 0.0.6) | 89 (178) | **72/89 (80.9%)** | 70/89 (78.7%) | 0.791 | **26,176.7s** vs 31,457.4s (**-16.8%**) | **40,335** vs 58,669 (**-31.3%**) | **$1.7292** vs $2.5644 (**-32.6%**) | [tb21-full89](bench/results/exp37-harbor-tb21-full89-baekji-vs-dsh/summary.md) |
| **Repository (Verified)** | **Senior SWE-bench Full-25** (`baekji` 0.0.4, 429=0) | 25 (50) | **11/25 (44.0%)** | 9/25 (36.0%) | 0.625 | 15,305.7s vs **13,745.8s** (+11.3%) | **141,246** vs 166,168 (**-15.0%**) | **$1.8433** vs $3.1054 (**-40.6%**) | [senior-swe-25](bench/results/exp34a-senior-swebench-full25-v004-vs-dsh/summary.md) |
| **Verified Core Total** | **TB-2.1 Full-89 + Senior SWE Full-25** (100% provider match) | **114 (228)** | **83/114 (72.8%)** | **79/114 (69.3%)** | **0.481** | **41,482.4s** vs 45,203.3s (**-8.2%**) | **62,465** vs 82,244 (**-24.0%**) | **$3.5725** vs $5.6698 (**-37.0%**) | [Report 32](docs/research/32-exp37-harbor-tb21-full89-and-126-task-scorecard-2026.md) |
| Supplementary Post-Cutoff Check | SWE-bench-Live Core-12 (`baekji` 0.0.4, Automated / Unverified PRs) | 12 (24) | 6/12 (50.0%) | 5/12 (41.7%) | 1.000 | 1,945.3s vs **1,678.6s** (+15.9%) | **49,299** vs 55,870 (**-11.8%**) | **$0.2221** vs $0.4788 (**-53.6%***) | [swe-live-12](bench/results/exp34b-swebench-live-core12-v004-vs-dsh/summary.md) |
| **Pooled All-Suite Total** | **All 126 Tasks (252 Sealed Runs)** | **126 (252)** | **89/126 (70.6%)** | **84/126 (66.7%)** | **0.359** | **43,427.7s** vs 46,881.8s (**-7.4%**) | **61,211** vs 79,732 (**-23.2%**) | **$3.7945** vs $6.1486 (**-38.3%**) | [Report 32](docs/research/32-exp37-harbor-tb21-full89-and-126-task-scorecard-2026.md) |

*Protocol notes: (1) Terminal-Bench 2.1 Full-89 ran 89/89 pairs interleaved across 9 alphabetical batches on 100% OpenCode Go with symmetric `max_tokens=65536`, official `task.toml` timeouts, and Harbor `--cpus auto --memory auto`. Batch 1 (10 tasks) measured cold container setup (`dsh` npm install 1,890.3s vs `baekji` binary upload 2.3s); Batches 2–9 (79 tasks) mounted a read-only frozen Node 24 + `dsh` bundle via stock Harbor `--mounts` (0% container PATH pollution, setup 20.4s vs 20.1s; total trial time 32,466.8s vs 37,968.8s). (2) Senior SWE-bench Full-25 matches providers 25/25 (100%); its lone earlier `dsh` HTTP 429 (`teleport-fix-scoped-kube-clusters`) was cleanly re-run serially on the same provider so all 252 runs have 0 HTTP 429 errors. (3) SWE-bench-Live Core-12 is retained as a supplementary automated post-cutoff check rather than a primary human-verified headline (4 tasks fell back from Vercel to OpenCode Go after a transient transport error). (4) Earlier Terminal-Bench 2.0 Prefix-40 baselines (`baekji` 0.0.4: 27/40 vs 29/40; `baekji` 0.0.1: 29/40 vs 29/40) remain archived in [Report 31](docs/research/31-exp34-v004-fullsplit77-single-binary-vs-dsh-2026.md) and [Report 30](docs/research/30-oss-launch-fullsplit-and-footprint-campaign-2026.md).*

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
| **Terminal-Bench 2.1 Verified Hard-30** (Official Harbor 0.32.0, Unfiltered 30/30, GPT-6.2 Sol medium) | 30 (60) | **26/30 (86.7%)**, 4,806.2s, 482 st, peak **17,869**, **$3.3880** | 25/30 (83.3%), **3,671.1s**, 441 st, peak 29,326, $3.6427 | Pass +3.3%p (`p = 1.000`), peak **-39.1%**, cost **-7.0%**, exec +30.9% | [tb21-hard30-gpt62](bench/results/exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex/summary.md) |
| Terminal-Bench 2.1 Hard-30: Excl. 4 Turn-1 Upstream Safety Refusals (26/30 Executed Engineering Pairs) | 26 (52) | **24/26 (92.3%)**, 4,477.5s, 449 st, peak **18,741**, **$3.1402** | 23/26 (88.5%), **3,548.6s**, 429 st, peak 31,566, $3.5492 | Pass +3.8%p (`p = 1.000`; `baekji`-only 1, `codex`-only 0), peak **-40.6%**, cost **-11.5%** (shared PASS 23/23: peak **-44.3%**, cost **-20.8%**) | [Report 33](docs/research/33-exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex-2027.md) |
| L1 Behavioral Micro (GPT-6.2 Sol, medium) | 6 (12) | **6/6**, **95.7s**, peak **1,846**, **$0.0470** | 6/6, 130.7s, peak 13,724, $0.1244 | Time **-26.7%**, peak **-86.5%**, cost **-62.2%** (6/6) | [l1-gpt62](bench/results/l1-gpt62-baekji-vs-codex/summary.md) |
| L3 3-Turn Pivot (GPT-6.2 Sol, medium) | 3 turns (6) | **3/3**, 306.3s, T3 peak **24,231**, **$0.2308** | 3/3, **254.8s**, T3 peak 50,020, $0.2594 | Peak **-51.6%**, cost **-11.0%**, time +20.2% | [l3-baekji](bench/results/l3-multiturn-eval-smoke/summary.md) vs [l3-codex](bench/results/l3-gpt62-codex-cli/summary.md) |
| Extreme 3-Task (GPT-6.2 Sol, medium) | 3 (6) | 1/3 (1/3, 2/7, PASS), 665.7s, peak **25,690**, **$0.4365** | 1/3 (1/3, 2/7, PASS), **482.7s**, peak 40,251, $0.6469 | Exact subtest parity, peak **-36.2%**, cost **-32.5%** | [extreme-gpt62](bench/results/stage2-gpt62-extreme-baekji-vs-codex/summary.md) |
| Hard-9 Discriminating (GPT-6.2 Sol, medium) | 9 (30) | 5/9 (55.6%), `async_bash=true` | 5/9 (55.6%) | Pass parity, cost **-36.1%** (PASS -50.2%), peak **-42.2%** (9/9) | [hard-9](bench/results/exp19-hard-discriminating-ab/summary.md) |
| Fullstack 3-Layer Offline (GPT-6.2 Sol, medium) | 4 (12) | 4/4 (GPT-6.2 Sol and Flash both 4/4) | 4/4 (GPT-6.2 Sol) | Time **-7.0%**, cost **-28.6%**, peak **-53.7%** | [fullstack-3layer](bench/results/exp22-p02-fullstack-v2/summary.md) |
| GPT-6.3 Astra Hard-4 Rescue and Neutral xarray (medium, high) | 4 + 1 (18) | Medium 0/4 (exact subtest tie); neutral xarray high **18/18 PASS** | Medium 0/4; neutral xarray high **18/18 PASS** | Cost **-27.9% to -38.9%**, peak **-37.9% to -40.0%**, steps -19.3% to -32.7% | [astra-med](bench/results/exp24-gpt63-astra-rescue/summary.md), [astra-high](bench/results/exp24b-gpt63-astra-high-rescue/summary.md), [xarray-neutral](bench/results/exp24c-fb-xarray-neutral-high/summary.md) |
| GPT-6.3 Astra Extreme Long-Horizon (max, 25m, 32k–35k reasoning tok) | 1 (2) | 0/1 (2/4), 1,544.3s, 65 st, peak **82,395**, **$5.0881** | 0/1 (2/4), 1,513.1s, 132 st, peak 182,355, $10.1280 | Exact 2/4 parity, cost **-49.8%**, peak **-54.8%**, steps **-50.8%** | [astra-max](bench/results/exp27-prefect-astra-max/summary.md) |

### 5.1 Canary-10 Preview (In Progress): Terminal-Bench 4.1 CPU-Only (GPT-6.3 Astra high, 10/63 Pairs)

Paused cleanly at task 10 (`data-anonymization`) within a single personal subscription's weekly quota budget (high per-pair reasoning token consumption on GPT-6.3 Astra high). Kept distinct from completed full-split headlines above; will resume from `state.json` once quota resets.

| Scope | Tasks (Runs) | `baekji` 0.0.7 (`musl`) | Codex CLI 0.180.0 (`musl`) | Delta (`baekji` vs Codex CLI) | Ledger |
| :--- | :---: | :--- | :--- | :--- | :--- |
| Unfiltered Early Prefix Checkpoint (alphabetical tasks 1–9 + non-root canary `risk-scorer-replay`) | 10 (20) | 6/10 (60.0%), 21,008.3s, 296 st, peak **47,444**, **$14.4562** | 7/10 (70.0%), 20,714.7s, 468 st, peak 71,576, $24.0739 | `p = 1.000`, steps **-36.8%**, peak **-33.7%**, cost **-40.0%**, exec +1.4% (excl. 4.8h `ctr-optimization`: +7.8%) | [tb41-canary10](bench/results/exp39-harbor-tb41-cpu63-astra-high-baekji-vs-codex/summary.md) |
| Excl. Upstream Sequence-Label Bug `atrx-vep-crispr` ([terminal-bench#1646](https://github.com/harbor-framework/terminal-bench/issues/1646), [PR #2852](https://github.com/harbor-framework/terminal-bench/pull/2852)) | 9 (18) | **6/9 (66.7%)**, 20,764.3s, 277 st, peak **49,116**, **$13.6936** | 6/9 (66.7%), 20,496.0s, 447 st, peak 73,479, $23.0706 | Exact 9/9 parity, steps **-38.0%**, peak **-33.2%**, cost **-40.6%** (shared PASS 6/6: steps **-38.3%**, cost **-44.3%**) | [Report 35](docs/research/35-exp39-harbor-tb41-astra-high-canary10-2027.md) |

*Highlights from the 10-pair checkpoint: 0 infra/quota errors and 0 turn-1 safety refusals across all 20 runs; `ctr-optimization` (48h real-time simulator, 17,280s wall floor) passed in both arms (`baekji` 67 st / $2.88 vs Codex 104 st / $4.73, -39.2% cost); `cumulative-layout-shift` (`skills_dir`) passed in both arms (`baekji` 827.3s / 73 st / $4.22 vs Codex 956.1s / 133 st / $9.22, -54.2% cost); non-root `USER nobody` `risk-scorer-replay` passed in both arms (`baekji` setup 0.25s / $1.07 vs Codex setup 90.7s / $1.43).*

---

## 6. Post-Campaign Core-Fix Verification (Before vs After 4 Fixes)

Forensic audits of the earlier full-split failures identified the 120-step cap, compaction context loss on long monorepos, and async `bash` wait behavior. Four core fixes in `baekji` were verified on 5 previously failed tasks (**0/5 before to 4/5 after**). Source ledgers: [core-fix-ssb](bench/results/exp33-core-fixes-after-ssb/summary.md), [core-fix-tbench](bench/results/exp33-core-fixes-after-tbench/summary.md).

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

1. **Terminal-Bench 2.1 Verified Full-89 discordant and timeout forensics (72/89 vs 70/89, `p = 0.791`):**
   - **Shared timeouts (4 tasks):** `extract-moves-from-video` (1800s cap), `gpt2-codegolf` (900s cap), `make-doom-for-mips` (900s cap), and `train-fasttext` (3600s cap) timed out in both arms under official `task.toml` limits.
   - **Where `baekji` led (8 exclusive passes):** `db-wal-recovery` (39.3s vs 239.7s), `extract-elf` (76.0s vs 202.7s), `hf-model-inference`, `kv-store-grpc`, `mcmc-sampling-stan` (431.6s vs 798.1s), `raman-fitting` (445.8s vs `dsh` 900.0s TO), `regex-chess`, and `sanitize-git-repo`.
   - **Where `dsh` led (6 exclusive passes):** `dna-assembly`, `gcode-to-text`, `large-scale-text-editing`, `openssl-selfsigned-cert`, `pytorch-model-cli`, and `query-optimize`. Although `baekji` 0.0.6 supports multimodal PNG/JPEG/GIF/WEBP reading inside `read` (separately verified in [multimodal-read-ablation](bench/results/exp35-multimodal-read-ablation/summary.md)), this single-shot TB-2.1 run on `gcode-to-text` still failed (183.3s vs `dsh` PASS 298.7s) and is recorded as-is without partial retries.
   - **Fairness correction caught mid-Batch 1 (`max_tokens=65536`):** Batch 1 initially passed `--ak max_tokens=16384` to `dsh`, causing `reason: max-tokens` exit 1 on `adaptive-rejection-sampler` and `circuit-fibsqrt`. Raising `dsh` to `--ak max_tokens=65536` restored output-limit parity, and `dsh` passed both tasks (Batch 1 ended 10/10 vs 10/10).
2. **Terminal-Bench 2.1 Verified Hard-30 GPT-6.2 Sol forensics (26/30 vs 25/30; executed 24/26 vs 23/26, `p = 1.000`):**
   - **Symmetric 2:2 turn-1 upstream safety refusals:** In raw `trajectory.json` logs, 4 tasks ended on turn 1 with 0 tool calls (2.3s–4.6s) due to upstream safety filters: Codex CLI refused 2 bio-assembly tasks (`dna-assembly` 3.8s, `protein-assembly` 4.6s; `baekji` passed both), while `baekji` refused 2 FEAL cryptanalysis tasks (`feal-differential-cryptanalysis` 2.3s, `feal-linear-cryptanalysis` 2.4s; Codex CLI passed both). Both unfiltered 30/30 and executed 26/30 totals are reported side by side.
   - **Executed engineering split (26 pairs):** `baekji` won the lone discordant task (`video-processing`: `baekji` PASS 195.5s vs Codex CLI FAIL 100.8s; `codex`-only 0) while both arms failed `configure-git-webserver` and `install-windows-3.11`.
   - **Speed vs context and cost trade-off:** Codex CLI finished faster on wall-clock (`baekji` +30.9% on 30/30, +26.2% on 26/26, +17.5% on 23/23 shared passes) by chaining multiple commands per turn via `unified_exec` + `code-mode` (notably `make-doom-for-mips` 265.9s vs 572.7s and `gpt2-codegolf` 97.6s vs 262.2s). Conversely, `baekji` cut average peak context by -39.1% to -44.3% and API-equivalent cost by -7.0% to -20.8% (shared passes), and outperformed Codex CLI on `extract-moves-from-video` (267.3s / $0.2264 vs 483.9s / $0.7147).
   - **Bare Ubuntu CA bundle fix (`codex`):** Mounting prebuilt `codex` binaries skips `apt-get install ca-certificates`, causing 0-step TLS failures on bare `FROM ubuntu:24.04` images (`dna-assembly`, `extract-moves-from-video`; unaffected in `baekji`, which embeds `webpki-roots`). Mounting host `/etc/ssl/certs/ca-certificates.crt` read-only resolved this and those 2 `codex` trials were re-run cleanly (0/60 infra errors).
3. **Historical TB-2.0 daytime Vercel drift and Senior SWE-bench wall time:**
   - In the earlier TB-2.0 Prefix-40 campaign (`baekji` 0.0.4: 27/40 vs 29/40, [Report 31](docs/research/31-exp34-v004-fullsplit77-single-binary-vs-dsh-2026.md)), daytime Vercel AI Gateway decoding throughput dropped by half (140.1 to 70.4 tok/s; 134.5 to 69.4 tok/s on TB-2.0), pushing tasks with under 80s of tool work past the fixed 600s cap, and `compile-compcert` spent 465.7s on container `apt-get` mirrors. Moving to official Harbor 0.32.0 with `task.toml` native timeouts and single-provider OpenCode Go eliminated that distortion (`caffe-cifar-10` and `compile-compcert` passed in both arms).
   - On Senior SWE-bench Full-25, allowing `--max-steps 200` lifted `baekji` from 8/25 to 11/25 at +11.3% execution time (15,305.7s vs 13,745.8s after replacing the lone earlier `dsh` HTTP 429 on `teleport-fix-scoped-kube-clusters` with a clean serial run).
   - On GPT-6.2 Sol 3-turn and extreme 3-task runs, Codex CLI finished 17%–27% faster through native `unified_exec` overlapping tool and model turns while `baekji` matched pass and subtest outcomes at 11.0%–32.5% lower cost and 36.2%–51.6% lower peak context.
4. **Mid-campaign benchmark issues found and fixed cleanly:**
   - FeatureBench Lv2 false positive: missing `test_patch` application caused false passes. Patched and re-run cleanly.
   - Reward hacking by DeepSeek V4.1 Flash: run logs exposed `urllib`, `git clone https://...`, and container `curl` lookups against upstream repositories. Sealed permanently in `bench/core/cleanroom_net.py`.
   - Terminal-Bench 2.0 `uvx: command not found` false negative: the `/etc/hosts` GitHub block prevented post-run `/tests/test.sh` `uv` installs. Patched in `bench/adapters/tbench.py` (`b137105`) to restore `/etc/hosts` strictly after agent exit and before grading.
   - Senior SWE-bench PostHog Docker build timeout: raised the container build limit from 900s to 1800s in `bench/adapters/senior_swebench.py` for 25/25 completed tasks.
