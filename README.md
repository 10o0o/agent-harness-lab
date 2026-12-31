# Agent Harness Lab

[![CI](https://github.com/10o0o/agent-harness-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/10o0o/agent-harness-lab/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**English** | **[한국어](README.ko.md)**

Quantitative benchmark framework, 3-layer anti-cheat cleanroom, 1,617-trial controlled ledger, official Harbor 0.32.0 live-verified adapter, and 31 primary research reports comparing coding agent harnesses (`baekji`, Codex CLI, `@deepseek-ai/dsh`, OpenCode, and Pi).

> **Product repository:** The resulting lightweight Rust coding agent, [`baekji`](https://github.com/10o0o/baekji), lives in its own repository. The runners in `bench/` invoke `baekji` from `$PATH`.

[Key Findings](#key-empirical-findings-1617-trials) · [Scorecard](#headline-scorecard) · [Reproduce](#5-minute-reproduction) · [Repo Map](#documentation-and-repository-map) · [BENCHMARKS.md](BENCHMARKS.md) · [METHODOLOGY.md](METHODOLOGY.md)

---

## Key Empirical Findings (1,617 Trials)

- **Small Rust footprint and 1/4 to 1/12 prompt overhead:** `baekji` starts in **2.1 ms** (6.9 MB RSS, 10.9 MB binary, 0 npm packages), compared with 48.9–117.9 ms (59.1–84.5 MB RSS, 258.7–738.8 MB installed) for existing CLIs. Turn-1 input stays at **985–1,202 tokens**, compared with 5,063–12,067 tokens (4.21x–12.25x) for other harnesses.
- **Statistical parity on uncurated public suites with lower context:** Across **77 uncurated public tasks (154 sealed runs)** covering Senior SWE-bench (25), SWE-bench-Live (12), and Terminal-Bench 2.0 (40), `baekji` matched DeepSeek's first-party `dsh` (41/77 vs 43/77, Exact McNemar `p = 1.0` on every suite, exact 29/40 tie on Terminal-Bench 2.0). Average peak context dropped **-25.9%** and total wall time dropped **-3.4%**.
- **Lower cost and peak context against Codex CLI on GPT-6.2 Sol:** In serial (`workers=1`) head-to-head runs across behavioral micro checks, 3-turn session pivots, 3-layer offline fullstack tasks, hard 9-task suites, and extreme tasks, `baekji` matched pass and subtest results while reducing cost by **-11.0% to -62.2%** and peak context by **-36.2% to -86.5%**.
- **Single-variable ablation findings:** Deterministic safety guards, minimal syntax-only edit linting, 15.0s single-threshold async `bash` detach, and HTTP 429 retry recovery (`pass^3` 100%) improved outcomes. Always-injected skill catalogs (+51.3% median latency), unused `subagent` schemas in single-task builds (-12.5%p pass rate), automatic `/plan`, and background shadow verification reduced efficiency and were excluded.

---

## Headline Scorecard

Full scorecards, source ledger links, core-fix before/after verification (0/5 to 4/5), and failure forensics are in [BENCHMARKS.md](BENCHMARKS.md).

![4-Way Harness Footprint and 1-Turn Prompt Overhead](bench/assets/footprint-prompt-tax.svg)

| Campaign | Suite and Scale | Comparison | Pass / Parity | Efficiency Delta (`baekji`) | Ledger |
| :--- | :--- | :--- | :---: | :--- | :--- |
| Footprint | 15 cold runs + 1-turn overhead | `baekji` vs OpenCode, Codex CLI, `dsh` | 100% | **2.1 ms**, **6.9 MB**, **985 / 1,202 tok** (4.21x–12.25x smaller) | [footprint](bench/results/footprint-4way/summary.md) |
| Harbor Parity | Official Harbor 0.32.0 (3 TB-2.0 tasks) | Static `musl` `baekji` vs custom `bench/` | **3/3 (100% match)** | Mean 1.000, 0 exceptions, 3m 58s | [harbor](bench/results/harbor-parity-check/summary.md) |
| Uncurated Full-Split | 77 tasks (154 sealed runs, DeepSeek V4.1 Flash) | `baekji` vs official `dsh` | 41/77 vs 43/77 (all `p = 1.0`) | Peak **-25.9%**, time **-3.4%** (TB-2.0 29/40 tie) | [Report 30](docs/research/30-oss-launch-fullsplit-and-footprint-campaign-2026.md) |
| Sealed Extreme 7 | 7 non-saturated hard tasks (14 runs) | `baekji` vs official `dsh` | **3/7 vs 2/7** (+14.3%p) | Time **-21.3%**, peak **-18.5%**, cost **-27.8%** (7/7) | [sealed-extreme](bench/results/exp30-sealed-cleanroom-baekji-vs-dsh/summary.md) |
| L1 `k=3` Repeatability | 6 checks x 3 repeats (36 runs) | `baekji` vs official `dsh` | **`pass^3` 100%** vs 16.7% | Peak **-59.1%**; `dsh` hit 5 HTTP 429 aborts | [l1-k3](bench/results/exp31b-l1-k3-baekji-vs-dsh/summary.md) |
| Frontier GPT-6.2 Sol | L1 (12), L3 (6), Extreme (6), Hard-9 (30) | `baekji` vs Codex CLI | Exact pass and subtest parity | Cost **-11.0% to -62.2%**, peak **-36.2% to -86.5%** | [BENCHMARKS.md](BENCHMARKS.md#5-frontier-head-to-head-baekji-vs-official-codex-cli-gpt-62-sol-medium) |
| Core-Fix Verification | 5 prior failed tasks (Senior SWE 3, TB-2.0 2) | `baekji` before vs after 4 core fixes | **0/5 to 4/5** | Resolved 120-step cap and compaction memory loss | [core-fix-ssb](bench/results/exp33-core-fixes-after-ssb/summary.md) |

---

## 5-Minute Reproduction

Local `bwrap` cleanroom runners target Linux (`bubblewrap`). On macOS, use the Docker-backed official `harbor run` command below.

```bash
# 1. Verify host tools, isolated bwrap cleanroom, and adapters (0 LLM tokens)
python3 bench/ab.py doctor
python3 -m unittest discover -s bench/tests -p 'test_*.py'

# 2. Offline L1 behavioral checks (Docker 0 GB, approx. 51s)
python3 bench/run_l1_micro_eval.py --arms baekji-flash --k 1 --workers 2

# 3. 4-harness binary footprint and 1-turn prompt overhead benchmark
python3 bench/run_footprint_bench.py --runs 15

# 4. Third-party reproduction via official Harbor 0.32.0 (Linux and macOS via Docker)
PYTHONPATH=. harbor run --dataset terminal-bench@2.0 \
  --agent bench.harbor_baekji_agent:BaekjiAgent \
  --model opencode-go/deepseek-v4.1-flash#high
```

---

## Documentation and Repository Map

- [BENCHMARKS.md](BENCHMARKS.md): Standardized scorecards across all headline campaigns, charts, single-variable ablation verdicts, and failure forensics.
- [METHODOLOGY.md](METHODOLOGY.md): Host and container cleanroom split, 3-layer anti-cheat controls, L1/L2/L3 evaluation tiers, statistical rules, and threats to validity.
- [CONTRIBUTING.md](CONTRIBUTING.md): Submission guide for new harness adapters, dataset adapters, and reproducible benchmark reports.
- [docs/README.md](docs/README.md): 5-phase catalog of all 31 Korean primary research reports (`docs/research/`), report templates (`docs/templates/`), and Rust architecture (`docs/architecture.md`).
- [bench/README.md](bench/README.md) and [bench/results/README.md](bench/results/README.md): Runner architecture, 11 dataset adapters, and index of source ledgers.
- [prototypes/pi-lean/README.md](prototypes/pi-lean/README.md): Frozen minimal Pi extension prototype.

```text
.
├── README.md / README.ko.md   # Bilingual repository entrypoints
├── BENCHMARKS.md              # Standardized scorecards and failure forensics
├── METHODOLOGY.md             # Cleanroom, 3-layer anti-cheat, and statistics rules
├── CONTRIBUTING.md            # Reproducible benchmark submission guide
├── configs/                   # Non-secret YAML configs (harness.yaml, profiles.yaml)
├── bench/                     # Runners, 11 adapters, Harbor adapter, tests, 1,617-trial ledger
├── prototypes/pi-lean/        # Frozen minimal Pi extension prototype
└── docs/
    ├── README.md              # 5-phase catalog of 31 research reports
    ├── architecture.md        # 4-layer Rust harness design
    ├── templates/             # EXPERIMENT_BRIEF.md and BENCHMARK_REPORT.md
    └── research/              # 31 Korean primary research reports (preserved verbatim)
```

---

## Verification Commands

```bash
git diff --check
python3 -m unittest discover -s bench/tests -p 'test_*.py'
python3 bench/ab.py doctor
```

## License

[MIT](LICENSE)
