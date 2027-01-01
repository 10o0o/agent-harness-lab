# Agent Harness Lab

[![CI](https://github.com/10o0o/agent-harness-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/10o0o/agent-harness-lab/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**English** | **[한국어](README.ko.md)**

The 1,954-trial single-variable ablation research archive (36 primary reports, including excluded features) and official Harbor 0.32.0 reproducibility and evidence ledger behind [`baekji`](https://github.com/10o0o/baekji), comparing coding agent harnesses (`baekji`, Codex CLI, `@deepseek-ai/dsh`, OpenCode, and Pi).

> **Product repository:** The resulting lightweight Rust coding agent, [`baekji`](https://github.com/10o0o/baekji), lives in its own repository. External L2 public benchmarks standardize on stock `harbor run`, while this repository keeps the official Harbor adapter, host-native binary footprint bench, 50s `bwrap` L1 smoke checks, and complete raw run ledgers.

**Quick Navigation (for external reviewers)**
- Reproduce on official Harbor 0.32.0 (`Terminal-Bench 2.1 Verified`): `PYTHONPATH=. harbor run -d terminal-bench/terminal-bench-2-1 --agent bench.harbor_baekji_agent:BaekjiAgent --model opencode-go/deepseek-v4.1-flash#high`
- Inspect raw run ledgers and JSON traces: [`bench/results/`](bench/results/README.md) (1,954 controlled trials)
- Run 4-harness host footprint and 1-turn overhead check: [`bench/run_footprint_bench.py`](bench/run_footprint_bench.py)
- Read full scorecards and anti-cheat rules: [`BENCHMARKS.md`](BENCHMARKS.md) and [`METHODOLOGY.md`](METHODOLOGY.md)

[Key Findings](#key-empirical-findings-1954-trials) | [Scorecard](#headline-scorecard) | [Reproduce](#5-minute-reproduction) | [Repo Map](#documentation-and-repository-map) | [BENCHMARKS.md](BENCHMARKS.md) | [METHODOLOGY.md](METHODOLOGY.md)

---

## Key Empirical Findings (1,954 Trials)

- **Official Harbor 0.32.0 Terminal-Bench 2.1 Verified (Full-89, DeepSeek V4.1 Flash high, 178 runs):** Running stock `harbor run` head-to-head against Harbor's built-in `deepseek-harness` (`@deepseek-ai/dsh` 0.4.0-rc.2) on 100% OpenCode Go (0 unrecovered infra or HTTP 429 errors, symmetric `max_tokens=65536`), frozen static `musl` `baekji` 0.0.6 solved **72/89 (80.9%) vs 70/89 (78.7%)** (Exact McNemar `p = 0.791`) while cutting pure agent execution time by **-16.8%**, average peak context by **-31.3%**, steps by **-18.3%**, and total cost by **-32.6%** ($1.7292 vs $2.5644).
- **Official Harbor 0.32.0 Terminal-Bench 2.1 Verified Hard-30 (GPT-6.2 Sol medium, 60 serial runs):** Running stock `harbor run` task-by-task (`-n 1`, 0 quota or infra errors) against Harbor's built-in Codex CLI 0.180.0 across all 30 official `difficulty = "hard"` tasks, `baekji` 0.0.6 solved **26/30 (86.7%) vs 25/30 (83.3%)** (`p = 1.000`) with **-39.1%** average peak context and **-7.0%** API-equivalent cost ($3.3880 vs $3.6427; Codex CLI ran faster via `unified_exec` + `code-mode`, `baekji` exec +30.9%). Excluding the symmetric 2:2 turn-1 upstream safety refusals, executed engineering pairs (26/30) reached **24/26 (92.3%) vs 23/26 (88.5%)** (`p = 1.000`, peak **-40.6%**, cost **-11.5%**, shared-PASS cost **-20.8%**).
- **Human-verified repository benchmark and 114-task verified core (228 runs, 100% provider-matched):** On Senior SWE-bench Full-25 (`429 = 0`), `baekji` 0.0.4 solved **11/25 (44.0%) vs 9/25 (36.0%)** (`p = 0.625`) with **-15.0%** peak context and **-40.6%** cost. Across all **114 human-verified DeepSeek tasks (228 runs)**, `baekji` reached **83/114 (72.8%) vs 79/114 (69.3%)** (`p = 0.481`) with **-8.2%** execution time, **-24.0%** peak context, and **-37.0%** cost. Adding the supplementary unverified automated post-cutoff check (SWE-bench-Live Core-12: 6/12 vs 5/12) brings the unedited 126-task (252-run) total to **89/126 (70.6%) vs 84/126 (66.7%)** (`p = 0.359`, cost **-38.3%**).
- **Small Rust footprint and 1/4 to 1/11 prompt overhead:** `baekji` 0.0.7 starts in **1.9 ms** (5.4 MB RSS, 9.5 MB binary, 0 npm packages), compared with 49.4–115.3 ms (59.1–84.4 MB RSS, 258.7–738.8 MB installed) for existing CLIs. Turn-1 input stays at **1,100–1,346 tokens**, compared with 5,064–12,070 tokens (3.76x–10.97x) for other harnesses.
- **Consistent GPT-6.2 Sol and GPT-6.3 Astra efficiency vs Codex CLI:** Across TB-2.1 Hard-30, L1 behavioral checks, L3 3-turn session pivots, 3-layer offline fullstack tasks, Hard-9 suites, extreme tasks, and symmetric GPT-6.3 Astra runs (medium, high, and 25-minute max reasoning), `baekji` matched or edged pass and subtest outcomes while cutting cost by **-7.0% to -62.2%** (**-49.8%** at Astra max) and peak context by **-36.2% to -86.5%** (**-54.8%** and **-50.8%** fewer steps at Astra max).
- **Single-variable ablation findings:** Deterministic safety guards, minimal syntax-only edit linting, 15.0s single-threshold async `bash` detach, and HTTP 429 retry recovery (`pass^3` 100%) improved outcomes. Always-injected skill catalogs (+51.3% median latency), unused `subagent` schemas in single-task builds (-12.5%p pass rate), automatic `/plan`, background shadow verification, and automatic 3-tier escalation to GPT-6.3 Astra (5.6x–7.4x cost without lifting senior root-cause ceilings) reduced efficiency and were excluded.

---

## Headline Scorecard

Full scorecards, source ledger links, Batch 1 cold vs Batch 2–9 prewarmed Harbor setup details, and failure forensics are in [BENCHMARKS.md](BENCHMARKS.md).

![4-Way Harness Footprint and 1-Turn Prompt Overhead](bench/assets/footprint-prompt-tax.svg)

| Campaign | Suite and Tier | Comparison | Pass / Parity | Efficiency Delta (`baekji`) | Ledger |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Primary (Verified)** | **Terminal-Bench 2.1 Verified Full-89** (Official Harbor 0.32.0, 178 runs) | `baekji` 0.0.6 (`musl`) vs built-in `dsh` 0.4.0-rc.2 | **72/89 (80.9%)** vs 70/89 (78.7%) (`p = 0.791`) | Exec **-16.8%**, peak **-31.3%**, steps **-18.3%**, cost **-32.6%** (100% provider match, 0 HTTP 429) | [Report 32](docs/research/32-exp37-harbor-tb21-full89-and-126-task-scorecard-2026.md) |
| **Repository (Verified)** | **Senior SWE-bench Full-25** (50 sealed runs) | `baekji` 0.0.4 vs official `dsh` 0.4.0-rc.2 | **11/25 (44.0%)** vs 9/25 (36.0%) (`p = 0.625`) | Peak **-15.0%**, cost **-40.6%**, exec +11.3% (100% provider match, 0 HTTP 429) | [senior-swe-25](bench/results/exp34a-senior-swebench-full25-v004-vs-dsh/summary.md) |
| **Verified Core Total** | **114 Human-Verified Tasks** (TB-2.1 89 + Senior SWE 25, 228 runs) | `baekji` vs official `dsh` | **83/114 (72.8%)** vs 79/114 (69.3%) (`p = 0.481`) | Exec **-8.2%**, peak **-24.0%**, cost **-37.0%** (100% provider match) | [BENCHMARKS.md](BENCHMARKS.md#3-uncurated-full-split-benchmarks-baekji-vs-official-dsh-deepseek-v41-flash-high) |
| Supplementary Check | SWE-bench-Live Core-12 (Automated / Unverified post-cutoff PRs, 24 runs) | `baekji` 0.0.4 vs official `dsh` | 6/12 (50.0%) vs 5/12 (41.7%) (`p = 1.000`) | Peak -11.8%, cost -53.6% (4 Go fallbacks); pooled 126-task total **89/126 vs 84/126** (`p = 0.359`) | [swe-live-12](bench/results/exp34b-swebench-live-core12-v004-vs-dsh/summary.md) |
| **Primary (Verified, GPT-6.2)** | **Terminal-Bench 2.1 Verified Hard-30** (Official Harbor 0.32.0, 60 serial runs) | `baekji` 0.0.6 (`musl`) vs built-in Codex CLI 0.180.0 | **26/30 (86.7%)** vs 25/30 (83.3%) (`p = 1.000`) | Peak **-39.1%**, cost **-7.0%**, exec +30.9%; excl. 2:2 turn-1 safety refusals **24/26 (92.3%) vs 23/26 (88.5%)** (peak **-40.6%**, cost **-11.5%**) | [Report 33](docs/research/33-exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex-2027.md) |
| Frontier OpenAI (Other Suites) | GPT-6.2 Sol and GPT-6.3 Astra (L1, L3, Hard-9, Fullstack, Extreme, Astra med/high/max) | `baekji` vs Codex CLI 0.180.0 | Exact pass and subtest parity | Cost **-11.0% to -62.2%** (Astra max **-49.8%**), peak **-36.2% to -86.5%** (max **-54.8%**) | [BENCHMARKS.md](BENCHMARKS.md#5-frontier-head-to-head-baekji-vs-official-codex-cli-gpt-62-sol-and-gpt-63-astra) |
| Footprint | 15 cold runs + 1-turn overhead | `baekji` 0.0.7 vs OpenCode, Codex CLI, `dsh` | 100% | **1.9 ms**, **5.4 MB**, **9.5 MB**, **1,100 / 1,346 tok** (3.76x–10.97x smaller) | [footprint](bench/results/footprint-4way/summary.md) |
| L1 `k=3` Repeatability | 6 checks x 3 repeats (36 runs) | `baekji` vs official `dsh` | **`pass^3` 100%** vs 16.7% | Peak **-59.1%**; `dsh` hit 5 HTTP 429 aborts | [l1-k3](bench/results/exp31b-l1-k3-baekji-vs-dsh/summary.md) |

*Harbor TB-2.1 setup transparency: Batch 1 (10 tasks) measured cold container setup (`dsh` npm install 1,890.3s vs `baekji` static binary upload 2.3s). Batches 2–9 (79 tasks) mounted a read-only frozen Node 24 + `dsh` bundle via stock Harbor `--mounts` (0% container PATH pollution) to remove repeated npm install overhead (20.4s vs 20.1s). Pure `agent_execution` time, tokens, and cost exclude setup time.*

### Terminal-Bench 4.1 CPU-Only (GPT-6.3 Astra high): Early Prefix Checkpoint (10/63 Pairs, In Progress)

Due to high per-pair reasoning token consumption on GPT-6.3 Astra high, we publish an unedited 10-pair early checkpoint within a single personal subscription's weekly quota budget (alphabetical prefix tasks 1–9 plus the non-root preflight canary `risk-scorer-replay`, 20 stock Harbor 0.32.0 serial runs, 0 infra or quota errors). Remaining tasks will resume from task 10 (`data-anonymization`) via `state.json` once quota resets.

| Scope | `baekji` 0.0.7 (`musl`) | Codex CLI 0.180.0 (`musl`) | Delta (`baekji` vs Codex CLI) | Report |
| :--- | :--- | :--- | :--- | :--- |
| Unfiltered Prefix Checkpoint (10/63 pairs, 20 runs) | 6/10 (60.0%), 296 st, peak **47,444**, **$14.46** | 7/10 (70.0%), 468 st, peak 71,576, $24.07 | `p = 1.000`, steps **-36.8%**, peak **-33.7%**, cost **-40.0%** | [Report 35](docs/research/35-exp39-harbor-tb41-astra-high-canary10-2027.md) |
| Excl. Upstream Sequence-Label Bug `atrx-vep-crispr` (9/9 pairs, 18 runs) | **6/9 (66.7%)**, 277 st, peak **49,116**, **$13.69** | 6/9 (66.7%), 447 st, peak 73,479, $23.07 | Exact 9/9 parity, steps **-38.0%**, peak **-33.2%**, cost **-40.6%** (shared PASS 6/6 cost **-44.3%**) | [tb41-canary10](bench/results/exp39-harbor-tb41-cpu63-astra-high-baekji-vs-codex/summary.md) |

*Upstream bug reference: [harbor-framework/terminal-bench#1646](https://github.com/harbor-framework/terminal-bench/issues/1646) and [PR #2852](https://github.com/harbor-framework/terminal-bench/pull/2852). Includes `ctr-optimization` (48h real-time simulator, both PASS, $2.88 vs $4.73) and `cumulative-layout-shift` (`skills_dir`, both PASS, $4.22 vs $9.22, -54.2%).*

---

## 5-Minute Reproduction

External L2 evaluations run directly on stock Harbor 0.32.0 (Linux and macOS via Docker). Host-native footprint measurement and the 50s `bwrap` L1 smoke check run locally on Linux.

```bash
# 1. Official Harbor 0.32.0 reproduction on Terminal-Bench 2.1 Verified (Linux and macOS)
PYTHONPATH=. harbor run \
  -d terminal-bench/terminal-bench-2-1 \
  -i terminal-bench/code-from-image \
  --agent bench.harbor_baekji_agent:BaekjiAgent \
  --model opencode-go/deepseek-v4.1-flash#high \
  --agent-setup-timeout-multiplier 3.0 --delete

# 2. Host-native 4-harness binary footprint and 1-turn prompt overhead
python3 bench/run_footprint_bench.py --runs 15

# 3. 50-second offline L1 behavioral smoke checks (Linux bwrap, Docker 0 GB)
python3 bench/run_l1_micro_eval.py --arms baekji-flash --k 1 --workers 2

# 4. Host environment doctor and unit tests (0 LLM tokens)
python3 bench/ab.py doctor
python3 -m unittest discover -s bench/tests -p 'test_*.py'
```

---

## Documentation and Repository Map

- [BENCHMARKS.md](BENCHMARKS.md): Standardized scorecards across all 126 DeepSeek tasks, TB-2.1 Hard-30 and GPT-6.2/6.3 vs Codex CLI, charts, single-variable ablation verdicts, and failure forensics.
- [METHODOLOGY.md](METHODOLOGY.md): Harbor-First evaluation architecture, host `bwrap` cleanroom, 3-layer anti-cheat controls, statistical rules, and threats to validity.
- [CONTRIBUTING.md](CONTRIBUTING.md): Submission guide for new harness adapters, dataset adapters, and reproducible benchmark reports.
- [docs/README.md](docs/README.md): 5-phase catalog of all 36 Korean primary research reports (`docs/research/`), report templates (`docs/templates/`), and Rust architecture (`docs/architecture.md`).
- [bench/README.md](bench/README.md) and [bench/results/README.md](bench/results/README.md): Harbor-First front-door tools, archived historical L2 runners (`bench/archive/`), and index of raw ledgers.
- [prototypes/pi-lean/README.md](prototypes/pi-lean/README.md): Frozen minimal Pi extension prototype.

```text
.
├── README.md / README.ko.md   # Bilingual repository entrypoints
├── BENCHMARKS.md              # Standardized scorecards and failure forensics
├── METHODOLOGY.md             # Harbor-First split, 3-layer anti-cheat, statistics rules
├── CONTRIBUTING.md            # Reproducible benchmark submission guide
├── configs/                   # Non-secret YAML configs (harness.yaml, profiles.yaml)
├── bench/
│   ├── harbor_baekji_agent.py          # Official Harbor 0.32.0 BaseInstalledAgent adapter
│   ├── run_harbor_tb21_full89.py       # Interleaved TB-2.1 Verified Full-89 Harbor runner
│   ├── run_harbor_tb21_gpt62_hard30.py # Serial quota-safe TB-2.1 Hard-30 GPT-6.2 runner
│   ├── run_harbor_tb41_cpu63_astra_high.py # Resumable TB-4.1 CPU-Only Astra high runner
│   ├── run_footprint_bench.py          # Host-native 4-harness footprint and 1-turn overhead
│   ├── run_l1_micro_eval.py            # 50s offline bwrap L1 behavioral smoke runner
│   ├── ab.py                           # Environment doctor and declarative runner CLI
│   ├── generate_oss_charts.py          # Pure-Python SVG chart generator
│   ├── archive/                        # Archived legacy L2/L3 batch runners (preserved for audit)
│   └── results/                        # 1,954-trial raw ledgers and JSON traces
├── prototypes/pi-lean/                 # Frozen minimal Pi extension prototype
└── docs/
    ├── README.md                       # 5-phase catalog of 36 research reports
    ├── architecture.md                 # 4-layer Rust harness design
    ├── templates/                      # EXPERIMENT_BRIEF.md and BENCHMARK_REPORT.md
    └── research/                       # 36 Korean primary research reports (preserved verbatim)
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
