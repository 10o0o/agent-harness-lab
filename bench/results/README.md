# Benchmark Result Ledgers (`bench/results/`)

Auditable execution ledgers and run logs backing [BENCHMARKS.md](../../BENCHMARKS.md) and [docs/README.md](../../docs/README.md).

Directories created before the `ah` to `baekji` rename keep their original arm and folder names (`ah-flash`, `ah-gpt62`, `exp18-rust-harness-ab`) to preserve historical reproducibility and avoid breaking links in earlier reports.

---

## Directory and Artifact Schema

Each campaign folder contains:

- `summary.md`: Human-readable paired scorecard, per-task status (PASS, FAIL, TO, ERR), provider counts, and cheating-audit counts.
- `results.json` (or `results.jsonl`): Machine-readable per-trial telemetry (task ID, arm, model, provider, wall time, steps, peak context tokens, cache hits, cost, `cheat_audit`, exit reason).
- `traces/`: Agent stdout/stderr logs and verifier outputs retained for forensic auditing.

---

## Key Headline Ledgers

| Campaign | Ledger Path | Scope and Highlights |
| :--- | :--- | :--- |
| 4-Way System Footprint | [footprint-4way/summary.md](footprint-4way/summary.md) | Binary size, cold-start latency (15 runs), RSS, npm count, and 1-turn input token overhead across `baekji`, OpenCode, Codex CLI, and `dsh`. |
| Harbor 0.32.0 Live Parity | [harbor-parity-check/summary.md](harbor-parity-check/summary.md) | Official `harbor run` cross-check on 3 Terminal-Bench 2.0 tasks (3/3 PASS, 100% verdict parity). |
| Full-Split `v0.0.4` Senior SWE-bench (25) | [exp34a-senior-swebench-full25-v004-vs-dsh/summary.md](exp34a-senior-swebench-full25-v004-vs-dsh/summary.md) | Single frozen `baekji v0.0.4` (`240k` cap) vs sealed `dsh` (25/25, 100% provider match: 11/25 vs 9/25, peak -14.8%, cost -39.7%). |
| Full-Split `v0.0.4` SWE-bench-Live (12) | [exp34b-swebench-live-core12-v004-vs-dsh/summary.md](exp34b-swebench-live-core12-v004-vs-dsh/summary.md) | Single frozen `baekji v0.0.4` vs sealed `dsh` (12/12 post-cutoff PRs: 6/12 vs 5/12, peak -11.8%, cost -53.6%). |
| Full-Split `v0.0.4` Terminal-Bench 2.0 (40) | [exp34c-tbench-prefix40-v004-vs-dsh/summary.md](exp34c-tbench-prefix40-v004-vs-dsh/summary.md) | Single frozen `baekji v0.0.4` vs sealed `dsh` (40/88, 100% provider match: 27/40 vs 29/40, peak -13.6%, cost -28.3%). |
| Multimodal `read` Ablation (`v0.0.5`) | [exp35-multimodal-read-ablation/summary.md](exp35-multimodal-read-ablation/summary.md) | Separate 2-task ablation for `baekji v0.0.5` multimodal `read` (`gcode-to-text` 129.7s PASS, `code-from-image` 23.4s PASS; excluded from sealed `0.0.4` table). |
| Full-Split `v0.0.1` Baselines (`exp30`/`31a`/`32`) | [exp30-senior-swebench-full25-baekji-vs-dsh/summary.md](exp30-senior-swebench-full25-baekji-vs-dsh/summary.md), [exp31a-swebench-live-core12-baekji-vs-dsh/summary.md](exp31a-swebench-live-core12-baekji-vs-dsh/summary.md), [exp32-tbench-full88-baekji-vs-dsh/summary.md](exp32-tbench-full88-baekji-vs-dsh/summary.md) | Historical `baekji v0.0.1` 77-task baseline (`41/77` vs `43/77`) preserved verbatim. |
| L1 `k=3` Repeatability | [exp31b-l1-k3-baekji-vs-dsh/summary.md](exp31b-l1-k3-baekji-vs-dsh/summary.md) | 6 behavioral checks x 3 repeats (36 runs): `baekji` `pass^3` 100% vs `dsh` 5 HTTP 429 aborts. |
| Sealed Extreme 7-Task | [exp30-sealed-cleanroom-baekji-vs-dsh/summary.md](exp30-sealed-cleanroom-baekji-vs-dsh/summary.md) | 3-layer anti-cheat sealed re-run (`baekji` 3/7 vs `dsh` 2/7, time -21.3%, cost -27.8%). |
| GPT-6.2 Sol Serial Comparisons | [l1-gpt62-baekji-vs-codex/summary.md](l1-gpt62-baekji-vs-codex/summary.md), [stage2-gpt62-extreme-baekji-vs-codex/summary.md](stage2-gpt62-extreme-baekji-vs-codex/summary.md) | Serial (`workers=1`) `baekji` vs Codex CLI across L1, L3 ([l3-gpt62-codex-cli/summary.md](l3-gpt62-codex-cli/summary.md)), and Extreme 3-task. |
| Core-Fix Before/After Verification | [exp33-core-fixes-after-ssb/summary.md](exp33-core-fixes-after-ssb/summary.md), [exp33-core-fixes-after-tbench/summary.md](exp33-core-fixes-after-tbench/summary.md) | Post-forensic 4-fix verification on 5 previously failed tasks (0/5 to 4/5). |
| Hard-9 and Fullstack 3-Layer | [exp19-hard-discriminating-ab/summary.md](exp19-hard-discriminating-ab/summary.md), [exp22-p02-fullstack-v2/summary.md](exp22-p02-fullstack-v2/summary.md) | Rust `baekji` vs Codex CLI runs (5/9 parity, PASS cost -50.2%; 3-layer offline fullstack 12/12 PASS). |
| Earlier Ablation Archives | [FLASH_AND_HARNESS_CAMPAIGN_20261227.md](FLASH_AND_HARNESS_CAMPAIGN_20261227.md), [HARD_BENCHMARKS_LADDER_20261228.md](HARD_BENCHMARKS_LADDER_20261228.md) | Early multi-model Flash comparison and hard-ladder baselines. |
