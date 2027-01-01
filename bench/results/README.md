# Benchmark Result Ledgers (`bench/results/`)

Auditable execution ledgers and run logs backing [BENCHMARKS.md](../../BENCHMARKS.md) and [docs/README.md](../../docs/README.md).

Directories created before the `ah` to `baekji` rename keep their original arm and folder names (`ah-flash`, `ah-gpt62`, `exp18-rust-harness-ab`) to preserve historical reproducibility and avoid breaking links in earlier reports.

---

## Directory and Artifact Schema

Each campaign folder contains:

- `summary.md`: Human-readable paired scorecard, per-task status (PASS, FAIL, TO, ERR), provider counts, and audit counts.
- `results.json` (or `results.jsonl`): Machine-readable per-trial telemetry (task ID, arm, model, provider, execution time, setup time, steps, peak context tokens, cache hits, cost, exit reason).
- `traces/`: Agent stdout/stderr or ATIF trace summaries retained for forensic auditing.

---

## Key Headline Ledgers

| Campaign | Ledger Path | Scope and Highlights |
| :--- | :--- | :--- |
| **Harbor 0.32.0 TB-2.1 Verified Full-89 (Primary, DeepSeek)** | [exp37-harbor-tb21-full89-baekji-vs-dsh/summary.md](exp37-harbor-tb21-full89-baekji-vs-dsh/summary.md) | Stock `harbor run` `baekji` 0.0.6 (`musl`) vs built-in `dsh` 0.4.0-rc.2 (89/89 pairs, 178 runs, 100% `opencode-go`, 0 HTTP 429: **72/89 [80.9%] vs 70/89 [78.7%]**, `p = 0.791`, exec **-16.8%**, peak **-31.3%**, cost **-32.6%**). |
| **Harbor 0.32.0 TB-2.1 Verified Hard-30 (Primary, GPT-6.2)** | [exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex/summary.md](exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex/summary.md) | Stock `harbor run` serial (`-n 1`) `baekji` 0.0.6 (`musl`) vs built-in `codex` 0.180.0 on GPT-6.2 Sol medium (30/30 pairs, 60 runs, 0 quota/infra errors: unfiltered **26/30 [86.7%] vs 25/30 [83.3%]**, peak **-39.1%**, cost **-7.0%**; excl. 2:2 turn-1 safety refusals **24/26 [92.3%] vs 23/26 [88.5%]**, peak **-40.6%**, cost **-11.5%**). |
| Harbor 0.32.0 TB-4.1 CPU-Only (Canary-10 Preview, GPT-6.3 Astra high) | [exp39-harbor-tb41-cpu63-astra-high-baekji-vs-codex/summary.md](exp39-harbor-tb41-cpu63-astra-high-baekji-vs-codex/summary.md) | Early prefix checkpoint (10/63 pairs, 20 serial runs, paused on single-subscription weekly quota; `baekji` 0.0.7 vs built-in `codex` 0.180.0: unfiltered 6/10 vs 7/10, steps **-36.8%**, peak **-33.7%**, cost **-40.0%**; excl. upstream bug `atrx-vep-crispr` **6/9 vs 6/9**, cost **-40.6%**). |
| **Senior SWE-bench Full-25 (Repository Verified)** | [exp34a-senior-swebench-full25-v004-vs-dsh/summary.md](exp34a-senior-swebench-full25-v004-vs-dsh/summary.md) | Single frozen `baekji` 0.0.4 (`240k` cap) vs sealed `dsh` (25/25, 100% provider match, 0 HTTP 429: **11/25 [44.0%] vs 9/25 [36.0%]**, peak **-15.0%**, cost **-40.6%**). |
| SWE-bench-Live Core-12 (Supplementary Check) | [exp34b-swebench-live-core12-v004-vs-dsh/summary.md](exp34b-swebench-live-core12-v004-vs-dsh/summary.md) | Automated / unverified post-cutoff PRs (12/12, 0 HTTP 429: 6/12 vs 5/12, peak -11.8%, cost -53.6%). |
| 4-Way System Footprint (`baekji` 0.0.7) | [footprint-4way/summary.md](footprint-4way/summary.md) | Binary size, cold-start latency (15 runs), RSS, npm count, and 1-turn input token overhead across `baekji` 0.0.7 (`1.9 ms`, `5.4 MB`, `9.5 MB`, `1,100`/`1,346` tok), OpenCode, Codex CLI, and `dsh`. |
| GPT-6.2 / 6.3 Astra vs Codex CLI | [l1-gpt62-baekji-vs-codex/summary.md](l1-gpt62-baekji-vs-codex/summary.md), [stage2-gpt62-extreme-baekji-vs-codex/summary.md](stage2-gpt62-extreme-baekji-vs-codex/summary.md), [exp27-prefect-astra-max/summary.md](exp27-prefect-astra-max/summary.md) | Symmetric serial `baekji` vs Codex CLI across L1, L3 ([l3-gpt62-codex-cli/summary.md](l3-gpt62-codex-cli/summary.md)), Hard-9 ([exp19-hard-discriminating-ab/summary.md](exp19-hard-discriminating-ab/summary.md)), Fullstack ([exp22-p02-fullstack-v2/summary.md](exp22-p02-fullstack-v2/summary.md)), and Astra medium/high/max. |
| L1 `k=3` Repeatability | [exp31b-l1-k3-baekji-vs-dsh/summary.md](exp31b-l1-k3-baekji-vs-dsh/summary.md) | 6 behavioral checks x 3 repeats (36 runs): `baekji` `pass^3` 100% vs `dsh` 5 HTTP 429 aborts. |
| Sealed Extreme 7-Task | [exp30-sealed-cleanroom-baekji-vs-dsh/summary.md](exp30-sealed-cleanroom-baekji-vs-dsh/summary.md) | 3-layer anti-cheat sealed re-run (`baekji` 3/7 vs `dsh` 2/7, time -21.3%, cost -27.8%). |
| Multimodal `read` Ablation (`v0.0.5`) | [exp35-multimodal-read-ablation/summary.md](exp35-multimodal-read-ablation/summary.md) | Separate 2-task ablation for `baekji` 0.0.5 multimodal `read` (`gcode-to-text` 129.7s PASS, `code-from-image` 23.4s PASS). |
| Historical TB-2.0 Baselines (`exp34c`, `exp30`–`32`, Harbor 3/3) | [exp34c-tbench-prefix40-v004-vs-dsh/summary.md](exp34c-tbench-prefix40-v004-vs-dsh/summary.md), [harbor-parity-check/summary.md](harbor-parity-check/summary.md), [exp32-tbench-full88-baekji-vs-dsh/summary.md](exp32-tbench-full88-baekji-vs-dsh/summary.md) | Historical TB-2.0 Prefix-40 (`0.0.4` and `0.0.1`) and 3/3 Harbor parity smoke ledgers preserved verbatim. |
| Core-Fix Before/After Verification | [exp33-core-fixes-after-ssb/summary.md](exp33-core-fixes-after-ssb/summary.md), [exp33-core-fixes-after-tbench/summary.md](exp33-core-fixes-after-tbench/summary.md) | Post-forensic 4-fix verification on 5 previously failed tasks (0/5 to 4/5). |
| Earlier Ablation Archives | [FLASH_AND_HARNESS_CAMPAIGN_20261227.md](FLASH_AND_HARNESS_CAMPAIGN_20261227.md), [HARD_BENCHMARKS_LADDER_20261228.md](HARD_BENCHMARKS_LADDER_20261228.md) | Early multi-model Flash comparison and hard-ladder baselines. |
