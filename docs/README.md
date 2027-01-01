# Documentation and Research Catalog

Top-level showcase docs ([README.md](../README.md), [BENCHMARKS.md](../BENCHMARKS.md), [METHODOLOGY.md](../METHODOLOGY.md), [CONTRIBUTING.md](../CONTRIBUTING.md)) and report templates (`docs/templates/`) are maintained in English, with a Korean mirror at [README.ko.md](../README.ko.md). The 36 primary research reports under `docs/research/` are preserved verbatim in Korean as the chronological engineering record.

---

## Architecture and Templates

- [architecture.md](architecture.md): 4-layer Rust coding agent harness design (`baekji`), 4 core components, ToS-compliant subscription integration contracts, and milestones (Korean).
- [templates/EXPERIMENT_BRIEF.md](templates/EXPERIMENT_BRIEF.md): Standardized background, hypothesis, control matrix, and threats-to-validity brief.
- [templates/BENCHMARK_REPORT.md](templates/BENCHMARK_REPORT.md): Standardized paired scorecard, footprint, ablation verdict, and mandatory failure-forensics template.

---

## Primary Research Archive (`docs/research/`, 36 Reports)

Organized into 5 chronological phases from initial harness evaluation (01) through the 1,954-trial official Harbor 0.32.0 Terminal-Bench 2.1 Verified, web search / context-compression synthesis, and Terminal-Bench 4.1 CPU-Only Canary-10 campaigns (32–35).

### Phase 1: Motivation, Ecosystem, and Initial Cleanroom Baseline (01–04)

| # | Report | Focus and Key Outcome |
| :---: | :--- | :--- |
| 01 | [01-motivation-and-current-harness.md](research/01-motivation-and-current-harness.md) | Why we compared custom OpenCode vs Pi vs building a Rust harness; KV-cache (93.53%) and switching cost analysis. |
| 02 | [02-ecosystem-and-benchmarks-2026.md](research/02-ecosystem-and-benchmarks-2026.md) | Agent = Model + Harness taxonomy, 2026 BYOK/commercial harness landscape, and 5 controlled public benchmark analyses. |
| 03 | [03-subscription-tos-and-agy-ipc.md](research/03-subscription-tos-and-agy-ipc.md) | TypeScript vs Rust bottleneck truth, sanctioned ToS boundaries across 5 subscriptions, and official IPC analysis. |
| 04 | [04-thin-harness-30-run-benchmark.md](research/04-thin-harness-30-run-benchmark.md) | First 4-arm cleanroom A/B (24 runs) plus 400-file repository exploration overhead (6 runs) before and after Thin Harness overhaul. |

### Phase 2: Benchmark Flaw Audits and Single-Variable Ablations (05–13)

| # | Report | Focus and Key Outcome |
| :---: | :--- | :--- |
| 05 | [05-coding-benchmark-flaws-and-audit-2026.md](research/05-coding-benchmark-flaws-and-audit-2026.md) | Structural flaw audit of SWE-bench Verified, SWE-bench Pro, and Terminal-Bench plus anti-contamination protocol. |
| 06 | [06-benchmark-portfolio-re-audit-2026.md](research/06-benchmark-portfolio-re-audit-2026.md) | Full re-audit of 54 result folders / 701 trials ($228.74): spec-completeness overhead and no-harness baselines. |
| 07 | [07-4stage-campaign-results-2026.md](research/07-4stage-campaign-results-2026.md) | 4-stage follow-up (Terminal-Bench 2.0 Hard, Pro, SWE-bench-Live, FeatureBench, cumulative 759 trials). |
| 08 | [08-decomposed-ablation-plan-2026.md](research/08-decomposed-ablation-plan-2026.md) | Pre-registered OFAT single-variable ablation plan (Phase 0 plus 5 component experiments) and benchmark roadmap. |
| 09 | [09-decomposed-ablation-results-2026.md](research/09-decomposed-ablation-results-2026.md) | **Master OFAT Ablation (187 new, cumulative 946):** KEEP/ADOPT/TRIM/DROP verdicts for every harness component. |
| 10 | [10-opencode-ultrathin-vs-pi-lean-2026.md](research/10-opencode-ultrathin-vs-pi-lean-2026.md) | 7-arm showdown: OpenCode (Vanilla, Heavy, Ultra-Thin) vs Pi Vanilla vs `pi-lean` iterations (986 cumulative). |
| 11 | [11-frontier-pi-lean-and-handoff-2026.md](research/11-frontier-pi-lean-and-handoff-2026.md) | Frontier GPT-6.2 Sol x `pi-lean`, Warm `/handoff` vs Clean Solo, and 5 efficiency levers (1,018 cumulative). |
| 12 | [12-step3-codemode-and-persistent-bash-2026.md](research/12-step3-codemode-and-persistent-bash-2026.md) | `codemode` (local vs 24-tool multi-MCP) and persistent shell A/B (1,050 cumulative): MCP ADOPT, local OFF, shell DROP. |
| 13 | [13-step5-twin-spec-plan-threshold-2026.md](research/13-step5-twin-spec-plan-threshold-2026.md) | Twin-Spec (Complete vs Blank) x (Direct vs `/plan`) 2x2 factorial (1,074 cumulative): automatic `/plan` DROP. |

### Phase 3: Hard 2026 Benchmarks and Minimal Pi vs Codex CLI (14–19)

| # | Report | Focus and Key Outcome |
| :---: | :--- | :--- |
| 14 | [14-hard-2026-swe-evo-and-senior-swebench.md](research/14-hard-2026-swe-evo-and-senior-swebench.md) | Senior SWE-bench (Python, TypeScript, Go) and SWE-EVO (0 GB disk drift, 1,088 cumulative) plus `.git` leakage forensics. |
| 15 | [15-codex-cli-vanilla-vs-pi-lean-2026.md](research/15-codex-cli-vanilla-vs-pi-lean-2026.md) | Official Codex CLI (0.180.0) vs `pi-lean` (GPT-6.2 Sol, 1,095 cumulative) plus `apply_patch` Lark grammar audit. |
| 16 | [16-pi-lean-v15-vs-codex-cli-2026.md](research/16-pi-lean-v15-vs-codex-cli-2026.md) | Updated `pi-lean` rematch vs Codex CLI (1,102 cumulative): cost -23.5%, peak -33.4%, 0/7 timeouts. |
| 17 | [17-exp15-interleaved-latency-audit-2026.md](research/17-exp15-interleaved-latency-audit-2026.md) | Serial (`workers=1`) interleaved (AB/BA/AB) latency audit (1,108 cumulative): identified Codex `unified_exec` overlap. |
| 18 | [18-exp16-async-bash-yield-ab-2026.md](research/18-exp16-async-bash-yield-ab-2026.md) | Opt-in async `bash` yield pipelining A/B (1,118 cumulative): regressed cost +36.6% and steps +45.5%, DROP. |
| 19 | [19-exp17-ofat-sse-and-push-async-bash-2026.md](research/19-exp17-ofat-sse-and-push-async-bash-2026.md) | 2-step OFAT: `transport: "sse"` (DROP) and event-driven push async `bash` (DROP, 1,130 cumulative). |

### Phase 4: Native Rust Harness (`baekji`) Validation (20–26)

| # | Report | Focus and Key Outcome |
| :---: | :--- | :--- |
| 20 | [20-exp18-rust-harness-vs-pi-and-codex-2026.md](research/20-exp18-rust-harness-vs-pi-and-codex-2026.md) | 4-way (`rust-sync`, `rust-async-shadow`, `pi-lean`, Codex CLI, 1,142 cumulative): 12/12 PASS, fixed overhead 0.11s. |
| 21 | [21-exp19-hard-discriminating-ab-2026.md](research/21-exp19-hard-discriminating-ab-2026.md) | Hard 9-task 3-way (1,172 cumulative): 5/9 parity vs Codex CLI, cost -36.1% (PASS -50.2%), peak -42.2%; `async_bash=true` locked. |
| 22 | [22-exp20-non-openai-wires-and-lowcost-ab-2026.md](research/22-exp20-non-openai-wires-and-lowcost-ab-2026.md) | Non-OpenAI native wires (OpenCode Go, Vercel Token Pass, 1,197 cumulative): 25/25 PASS, Vercel cache 96.0%. |
| 23 | [23-exp21-shadow-verify-ofat-2026.md](research/23-exp21-shadow-verify-ofat-2026.md) | Background shadow verifier OFAT (1,209 cumulative): 0/2 join rate, <= 0.24% ceiling, DROP (`enabled: false`). |
| 23b | [23b-exp21b-codex-overlap-correction-and-causal-detach-ab-2026.md](research/23b-exp21b-codex-overlap-correction-and-causal-detach-ab-2026.md) | Codex overlap timing correction and 1.5s early detach A/B (1,217 cumulative): 1.5s DROP, 15.0s threshold confirmed optimal. |
| 24 | [24-exp22-p02-fullstack-v2-2026.md](research/24-exp22-p02-fullstack-v2-2026.md) | Offline 3-layer fullstack suite (12/12 PASS, 1,229 cumulative): `baekji` led Codex CLI on all axes (-7.0% time, -28.6% cost, -53.7% peak). |
| 25 | [25-exp23-rust-target-mini-validation-2026.md](research/25-exp23-rust-target-mini-validation-2026.md) | Rust target workload (`FFI`, `unsafe`, lifetimes, 9/9 PASS, 1,238 cumulative): cost -23.0%, peak -56.3% vs Codex CLI. |
| 26 | [26-exp24-gpt63-astra-rescue-ab-2026.md](research/26-exp24-gpt63-astra-rescue-ab-2026.md) | GPT-6.3 Astra (medium to max reasoning, 1,264 cumulative): 1-line prompt fix KEEP; max cost -49.8%, peak -54.8% vs Codex CLI. |

### Phase 5: 3-Tier Evals, Anti-Cheat Seal, and Harbor-First Public Validation (27–35)

| # | Report | Focus and Key Outcome |
| :---: | :--- | :--- |
| 27 | [27-exp28-l1-l3-and-deepseek-baekji-vs-opencode-2026.md](research/27-exp28-l1-l3-and-deepseek-baekji-vs-opencode-2026.md) | Docker 0 GB L1/L2/L3 stack and `baekji` vs OpenCode (1,361 cumulative): fixed HTTP 429 retry (`pass^3` 100%), Hard 3/3 vs 1/3. |
| 28 | [28-exp29-extreme-baekji-vs-dsh-2026.md](research/28-exp29-extreme-baekji-vs-dsh-2026.md) | First `baekji` vs official `dsh` showdown (1,392 cumulative): L1/L3 wins plus caught FeatureBench Lv2 bug and reward hacking. |
| 29 | [29-exp30-anti-cheat-seal-and-clean-baekji-vs-dsh-2026.md](research/29-exp30-anti-cheat-seal-and-clean-baekji-vs-dsh-2026.md) | **3-layer anti-cheat seal** plus clean extreme 7-task (1,402 cumulative): `baekji` **3/7 vs 2/7**, time -21.3%, cost -27.8%. |
| 30 | [30-oss-launch-fullsplit-and-footprint-campaign-2026.md](research/30-oss-launch-fullsplit-and-footprint-campaign-2026.md) | **Public Launch 6-Stage Campaign (1,612 cumulative):** 4-way footprint, Harbor 3/3 parity, GPT-6.2 Sol serial A/B, initial `0.0.1` 77-task full-split (41/77 vs 43/77, all `p = 1.0`, peak -25.9%), L1 `k=3`. |
| 31 | [31-exp34-v004-fullsplit77-single-binary-vs-dsh-2026.md](research/31-exp34-v004-fullsplit77-single-binary-vs-dsh-2026.md) | **Single Frozen `baekji` 0.0.4 Full-Split 77-Task Rerun (1,694 cumulative):** 240k auto-compaction ceiling plus 1:1 provider matching, **44/77 vs 43/77** (pooled `p = 1.000`), Senior SWE-bench 11/25 vs 9/25, peak -14.2%, cost -38.1%. |
| 32 | [32-exp37-harbor-tb21-full89-and-126-task-scorecard-2026.md](research/32-exp37-harbor-tb21-full89-and-126-task-scorecard-2026.md) | **Official Harbor 0.32.0 Terminal-Bench 2.1 Verified Full-89 and 126-Task Scorecard (1,874 cumulative):** 178 stock `harbor run` trials (`baekji` 0.0.6 vs built-in `dsh` 0.4.0-rc.2, 100% `opencode-go`, `max_tokens=65536`, 0 HTTP 429), **72/89 (80.9%) vs 70/89 (78.7%)** (`p = 0.791`), exec **-16.8%**, peak **-31.3%**, cost **-32.6%**; 114-task Verified Core **83/114 vs 79/114** (cost **-37.0%**). |
| 33 | [33-exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex-2027.md](research/33-exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex-2027.md) | **Official Harbor 0.32.0 Terminal-Bench 2.1 Verified Hard-30 GPT-6.2 Sol and `0.0.7` Footprint (1,934 cumulative):** 60 serial stock `harbor run` trials (`baekji` 0.0.6 vs built-in `codex` 0.180.0, 0 quota/infra errors), unfiltered **26/30 (86.7%) vs 25/30 (83.3%)** (peak **-39.1%**, cost **-7.0%**), excl. 2:2 turn-1 safety refusals **24/26 (92.3%) vs 23/26 (88.5%)** (peak **-40.6%**, cost **-11.5%**, shared-PASS cost **-20.8%**). |
| 34 | [34-web-search-and-context-compression-2027.md](research/34-web-search-and-context-compression-2027.md) | Web search and `WebFetch` architecture survey across coding harnesses, prefix-cache vs small-model summarization break-even analysis, and opt-in file-offloaded web tool design for `baekji`. |
| 35 | [35-exp39-harbor-tb41-astra-high-canary10-2027.md](research/35-exp39-harbor-tb41-astra-high-canary10-2027.md) | **Official Harbor 0.32.0 Terminal-Bench 4.1 CPU-Only Canary-10 Preview (GPT-6.3 Astra high, 1,954 cumulative):** 20 serial runs (`baekji` 0.0.7 vs built-in `codex` 0.180.0, paused cleanly at 10/63 on single-subscription weekly quota), unfiltered 6/10 vs 7/10 (`p = 1.000`, steps **-36.8%**, peak **-33.7%**, cost **-40.0%**), excl. upstream sequence-label bug `atrx-vep-crispr` (`#1646`/`PR #2852`) **6/9 vs 6/9** (cost **-40.6%**, shared PASS **-44.3%**). |
