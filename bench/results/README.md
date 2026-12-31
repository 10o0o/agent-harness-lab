# Benchmark Result Ledgers (`bench/results/`)

This directory stores the raw, auditable execution ledgers and traces backing [BENCHMARKS.md](../../BENCHMARKS.md) and [docs/research/](../../docs/README.md).

> **Naming note:** Directories created before the `ah` → `baekji` rename retain their original arm/folder names (`ah-flash`, `ah-gpt62`, `exp18-rust-harness-ab`) to preserve historical reproducibility and avoid breaking links in earlier reports.

---

## Directory & Artifact Schema

Each campaign folder typically contains:

- `summary.md`: Human-readable paired scorecard, per-task status (`PASS` / `FAIL` / `TO` / `ERR`), provider counts, and cheating-audit counts.
- `results.json` (or `results.jsonl`): Machine-readable per-trial telemetry (task ID, arm, model, provider, wall time, steps, peak context tokens, cache hits, cost, `cheat_audit`, exit reason).
- `traces/`: Raw agent stdout/stderr trajectories and verifier outputs (when retained for forensic auditing).

---

## Key Headline Ledgers

| Campaign | Directory | Scope & Highlights |
| :--- | :--- | :--- |
| **4-Way System Footprint** | [footprint-4way/summary.md](footprint-4way/summary.md) | Binary size, cold-start latency (`15` runs), RSS, npm count, and 1-turn input token tax across `baekji`, `opencode`, `codex-cli`, `dsh`. |
| **Harbor 0.32.0 Live Parity** | [harbor-parity-check/summary.md](harbor-parity-check/summary.md) | Official `harbor run` cross-check on 3 `Terminal-Bench 2.0` tasks (`3/3 PASS`, `100%` verdict parity with `exp32`). |
| **Full-Split `Senior SWE-bench` (25)** | [exp30-senior-swebench-full25-baekji-vs-dsh/summary.md](exp30-senior-swebench-full25-baekji-vs-dsh/summary.md) | Uncurated `25/25` paired tasks (`50` sealed runs, `baekji` vs `dsh`). |
| **Full-Split `SWE-bench-Live` (12)** | [exp31a-swebench-live-core12-baekji-vs-dsh/summary.md](exp31a-swebench-live-core12-baekji-vs-dsh/summary.md) | Uncurated `12/12` post-cutoff PRs (`24` sealed runs, `baekji` vs `dsh`). |
| **Full-Split `Terminal-Bench 2.0` (40)** | [exp32-tbench-full88-baekji-vs-dsh/summary.md](exp32-tbench-full88-baekji-vs-dsh/summary.md) | Uncurated `40/88` tasks within 7h cap (`80` sealed runs, `29/40` tie). |
| **L1 `k=3` Repeatability** | [exp31b-l1-k3-baekji-vs-dsh/summary.md](exp31b-l1-k3-baekji-vs-dsh/summary.md) | `6` behavioral invariants × `3` repeats (`36` runs): `baekji` `pass^3 100%` vs `dsh` `5` `HTTP 429` aborts. |
| **Sealed Extreme 7-Task** | [exp30-sealed-cleanroom-baekji-vs-dsh/summary.md](exp30-sealed-cleanroom-baekji-vs-dsh/summary.md) | 3-layer anti-cheat sealed re-run (`baekji` `3/7` vs `dsh` `2/7`, time `-21.3%`, cost `-27.8%`). |
| **`GPT-6.2` Serial Stage 2** | [l1-gpt62-baekji-vs-codex/summary.md](l1-gpt62-baekji-vs-codex/summary.md) · [stage2-gpt62-extreme-baekji-vs-codex/summary.md](stage2-gpt62-extreme-baekji-vs-codex/summary.md) | Serial (`workers=1`) `baekji` vs `Codex CLI` across L1, L3 ([l3-gpt62-codex-cli/summary.md](l3-gpt62-codex-cli/summary.md)), and Extreme 3-task. |
| **`exp33` Core-Fix Verification** | [exp33-core-fixes-after-ssb/summary.md](exp33-core-fixes-after-ssb/summary.md) · [exp33-core-fixes-after-tbench/summary.md](exp33-core-fixes-after-tbench/summary.md) | Post-forensic 4-fix verification on `5` previously failed tasks (`0/5 → 4/5`). |
| **Hard 9-Task (`exp19`) & `fullstack_v2` (`exp22`)** | [exp19-hard-discriminating-ab/summary.md](exp19-hard-discriminating-ab/summary.md) · [exp22-p02-fullstack-v2/summary.md](exp22-p02-fullstack-v2/summary.md) | Rust `baekji` vs `Codex CLI` graduation runs (`5/9` parity, PASS cost `-50.2%`; `fullstack_v2` `12/12 PASS`). |
| **Earlier Ablation & Campaign Archives** | [FLASH_AND_HARNESS_CAMPAIGN_20261227.md](FLASH_AND_HARNESS_CAMPAIGN_20261227.md) · [HARD_BENCHMARKS_LADDER_20261228.md](HARD_BENCHMARKS_LADDER_20261228.md) | Early multi-model Flash showdown and hard-ladder baselines (`exp01`–`exp17`). |
