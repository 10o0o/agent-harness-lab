<div align="right">
  <strong>English</strong> | <a href="README.ko.md">한국어</a>
</div>

# Agent Harness Lab

Quantitative benchmark framework, **3-layer anti-cheat cleanroom**, **`1,617`-trial controlled ledger**, official **`Harbor 0.32.0` live-verified adapter**, and **31 research reports** comparing coding agent harnesses (`baekji`, `Codex CLI`, `@deepseek-ai/dsh`, `OpenCode`, and `Pi` / `pi-lean v1.5`).

> **Product repository:** The resulting ultra-lightweight multi-provider Rust coding agent, **[`baekji`](https://github.com/10o0o/baekji)** (formerly codenamed `ah`), lives in its own open-source repository. The runners in `bench/` invoke the `baekji` binary from `$PATH`.

---

## Key Empirical Findings (`1,617` Trials)

1. **Ultra-minimal Rust footprint with `1/4`–`1/12` prompt tax:** `baekji` starts in **`2.1 ms`** (`6.9 MB` RSS, `10.9 MB` static binary, `0` npm packages) vs `48.9`–`117.9 ms` (`59`–`85 MB`, `259`–`739 MB` install) for existing CLIs, sending **`985`–`1,202` tokens** on Turn 1 vs `5,063`–`12,067` tokens (`4.2x`–`12.3x`).
2. **Statistical parity on uncurated full-split suites with lower context & cost:** Across **`77` uncurated public tasks (`154` sealed trials)** (`Senior SWE-bench 25`, `SWE-bench-Live 12`, `Terminal-Bench 2.0 40`), `baekji` matched DeepSeek's 1st-party `dsh` (`41/77` vs `43/77`, **`p = 1.0` on every suite**, exact `29/40` tie on `Terminal-Bench`) while cutting peak context **`-25.9%`** and wall time **`-3.4%`**.
3. **Lower cost & peak context against official `Codex CLI` on `GPT-6.2`:** On serial (`workers=1`) symmetric comparisons, `baekji` matched pass/subtest outcomes across L1, L3, Hard 9-task, `fullstack_v2`, and Extreme 3-task while cutting cost **`-11%` to `-62%`** and peak context **`-36%` to `-86%`**.
4. **What actually moves the needle in harness design (OFAT ablations):** Deterministic safety guards, slim `fatal-edit-lint`, `15.0s` single-floor `async_bash`, and `HTTP 429` retry recovery (`pass^3 100%`) deliver net wins — while always-injected skill catalogs (`+51.3%` latency), unused `subagent` schemas in single-task builds (`-12.5%p` pass), auto-`/plan`, and background shadow verifiers hurt efficiency.

---

## Headline Scorecard

Full tables, raw ledger links, `exp33` core-fix verification (`0/5 → 4/5`), and honest failure forensics are in **[BENCHMARKS.md](BENCHMARKS.md)**.

![System Footprint and 1-Turn Prompt Tax](bench/assets/footprint-prompt-tax.svg)

| Campaign | Suite / Scale | Comparison | Pass / Parity | Efficiency Delta (`baekji`) | Ledger |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Footprint** | `15` cold runs + 1-turn tax | `baekji` vs `opencode` / `codex-cli` / `dsh` | `100%` | **`2.1 ms`** · **`6.9 MB`** · **`985`/`1,202` tok** (`4.2x`–`12.3x` smaller) | [footprint](bench/results/footprint-4way/summary.md) |
| **Harbor Parity** | Official `harbor 0.32.0` (`3` TB-2.0 tasks) | Static `musl` `baekji` vs custom `bench/` | **`3/3` (`100%` match)** | `Mean 1.000`, `Exceptions 0`, `3m 58s` | [harbor](bench/results/harbor-parity-check/summary.md) |
| **Full-Split (Uncurated)** | `77` tasks (`154` sealed runs, `DeepSeek Flash`) | `baekji` vs official `dsh` | `41/77` vs `43/77` (**all `p = 1.0`**) | Peak **`-25.9%`** · Time **`-3.4%`** (`TB-40` `29/40` tie) | [Report 30](docs/research/30-oss-launch-fullsplit-and-footprint-campaign-2026.md) |
| **Sealed Extreme 7** | `7` non-saturated hard tasks (`14` runs) | `baekji` vs official `dsh` | **`3/7` vs `2/7`** (`+14.3%p`) | Time **`-21.3%`** · Peak **`-18.5%`** · Cost **`-27.8%`** (`7/7`) | [exp30](bench/results/exp30-sealed-cleanroom-baekji-vs-dsh/summary.md) |
| **L1 `k=3` Reliability** | `6` invariants × `3` repeats (`36` runs) | `baekji` vs official `dsh` | **`pass^3 100%`** vs `16.7%` | Peak **`-59.1%`** · `dsh` hit `5` `HTTP 429` aborts | [exp31b](bench/results/exp31b-l1-k3-baekji-vs-dsh/summary.md) |
| **Frontier `GPT-6.2`** | L1 (`12`) · L3 (`6`) · Extreme (`6`) · Hard (`30`) | `baekji` vs official `Codex CLI` | Exact pass/subtest parity | Cost **`-11%` to `-62%`** · Peak **`-36%` to `-86%`** | [BENCHMARKS.md](BENCHMARKS.md#5-frontier-model-showdown-baekji-vs-official-codex-cli-gpt-62-sol-medium-workers1) |
| **Core-Fix (`exp33`)** | `5` prior failed tasks (`SSB` 3 + `TB` 2) | `baekji` Before vs After 4 fixes | **`0/5 → 4/5`** | Resolved `--max-steps 120` & compaction amnesia | [exp33-ssb](bench/results/exp33-core-fixes-after-ssb/summary.md) |

---

## 5-Minute Reproduction

```bash
# 1. Verify environment, isolated bwrap cleanroom, and adapters (0 LLM tokens)
python3 bench/ab.py doctor
python3 -m unittest discover -s bench/tests -p 'test_*.py'

# 2. Fast offline L1 behavioral invariants (Docker 0 GB, approx. 51s)
python3 bench/run_l1_micro_eval.py --arms ah-flash,oc-flash --k 1 --workers 2

# 3. 4-harness binary footprint & 1-turn prompt tax benchmark
python3 bench/run_footprint_bench.py --runs 15

# 4. Third-party reproduction via official Harbor 0.32.0
PYTHONPATH=. harbor run --dataset terminal-bench@2.0 \
  --agent bench.harbor_baekji_agent:BaekjiAgent \
  --model opencode-go/deepseek-v4.1-flash#high
```

---

## Documentation & Repository Map

- **[BENCHMARKS.md](BENCHMARKS.md):** Standardized scorecard across all headline campaigns, charts, OFAT ablation verdicts, and honest failure forensics.
- **[METHODOLOGY.md](METHODOLOGY.md):** Host/container cleanroom split, 3-layer anti-cheat seal, L1/L2/L3 tiers, statistical tests, and threats to validity.
- **[CONTRIBUTING.md](CONTRIBUTING.md):** How to submit new harness/dataset adapters or reproducible benchmark reports.
- **[docs/README.md](docs/README.md):** 5-phase catalog of all 31 Korean primary research reports (`docs/research/`), templates (`docs/templates/`), and Rust architecture (`docs/architecture.md`).
- **[bench/README.md](bench/README.md)** & **[bench/results/README.md](bench/results/README.md):** Runner architecture, 11 dataset adapters, and master index of raw result ledgers.
- **[prototypes/pi-lean/README.md](prototypes/pi-lean/README.md):** Frozen minimal `Pi` baseline (`pi-lean v1.5`).

```text
.
├── README.md / README.ko.md   # Bilingual showcase entrypoints
├── BENCHMARKS.md              # Standardized scorecard & failure forensics
├── METHODOLOGY.md             # Cleanroom, 3-layer anti-cheat, statistics contract
├── CONTRIBUTING.md            # Reproducible benchmark submission guide
├── configs/                   # Non-secret 2-layer YAML configs (harness.yaml, profiles.yaml)
├── bench/                     # Runners, 11 adapters, Harbor adapter, tests, 1,617-trial ledger
├── prototypes/pi-lean/        # Frozen minimal Pi extension baseline (v1.5)
└── docs/
    ├── README.md              # 5-phase catalog of 31 research reports
    ├── architecture.md        # 4-layer Rust harness blueprint
    ├── templates/             # Standardized EXPERIMENT_BRIEF.md & BENCHMARK_REPORT.md
    └── research/              # 31 Korean primary research reports (preserved verbatim)
```

---

## Verification Gate

```bash
git diff --check
python3 ~/.gemini/config/skills/doc-gardening/scripts/audit_docs.py . --strict
python3 -m unittest discover -s bench/tests -p 'test_*.py'
python3 bench/ab.py doctor
```

## License

[MIT](LICENSE)
