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
| Full-Split Senior SWE-bench (25) | [exp30-senior-swebench-full25-baekji-vs-dsh/summary.md](exp30-senior-swebench-full25-baekji-vs-dsh/summary.md) | Uncurated 25/25 paired tasks (50 sealed runs, `baekji` vs `dsh`). |
| Full-Split SWE-bench-Live (12) | [exp31a-swebench-live-core12-baekji-vs-dsh/summary.md](exp31a-swebench-live-core12-baekji-vs-dsh/summary.md) | Uncurated 12/12 post-cutoff PRs (24 sealed runs, `baekji` vs `dsh`). |
| Full-Split Terminal-Bench 2.0 (40) | [exp32-tbench-full88-baekji-vs-dsh/summary.md](exp32-tbench-full88-baekji-vs-dsh/summary.md) | Uncurated 40/88 tasks within 7h cap (80 sealed runs, 29/40 tie). |
| L1 `k=3` Repeatability | [exp31b-l1-k3-baekji-vs-dsh/summary.md](exp31b-l1-k3-baekji-vs-dsh/summary.md) | 6 behavioral checks x 3 repeats (36 runs): `baekji` `pass^3` 100% vs `dsh` 5 HTTP 429 aborts. |
| Sealed Extreme 7-Task | [exp30-sealed-cleanroom-baekji-vs-dsh/summary.md](exp30-sealed-cleanroom-baekji-vs-dsh/summary.md) | 3-layer anti-cheat sealed re-run (`baekji` 3/7 vs `dsh` 2/7, time -21.3%, cost -27.8%). |
| GPT-6.2 Sol Serial Comparisons | [l1-gpt62-baekji-vs-codex/summary.md](l1-gpt62-baekji-vs-codex/summary.md), [stage2-gpt62-extreme-baekji-vs-codex/summary.md](stage2-gpt62-extreme-baekji-vs-codex/summary.md) | Serial (`workers=1`) `baekji` vs Codex CLI across L1, L3 ([l3-gpt62-codex-cli/summary.md](l3-gpt62-codex-cli/summary.md)), and Extreme 3-task. |
| Core-Fix Before/After Verification | [exp33-core-fixes-after-ssb/summary.md](exp33-core-fixes-after-ssb/summary.md), [exp33-core-fixes-after-tbench/summary.md](exp33-core-fixes-after-tbench/summary.md) | Post-forensic 4-fix verification on 5 previously failed tasks (0/5 to 4/5). |
| Hard-9 and Fullstack 3-Layer | [exp19-hard-discriminating-ab/summary.md](exp19-hard-discriminating-ab/summary.md), [exp22-p02-fullstack-v2/summary.md](exp22-p02-fullstack-v2/summary.md) | Rust `baekji` vs Codex CLI runs (5/9 parity, PASS cost -50.2%; 3-layer offline fullstack 12/12 PASS). |
| Earlier Ablation Archives | [FLASH_AND_HARNESS_CAMPAIGN_20261227.md](FLASH_AND_HARNESS_CAMPAIGN_20261227.md), [HARD_BENCHMARKS_LADDER_20261228.md](HARD_BENCHMARKS_LADDER_20261228.md) | Early multi-model Flash comparison and hard-ladder baselines. |
