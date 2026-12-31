# [EXP-NN] Experiment Title

> **Template usage:** Copy this file when pre-registering or documenting the background, controls, and validity boundaries of a new harness benchmark (`Estimand` and `Estimator` in Eval Cards terminology). Pair it with [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md) once trials complete.

---

## 1. Metadata

| Field | Value |
| :--- | :--- |
| **Experiment ID** | `EXP-NN` |
| **Date** | `YYYY-MM-DD` |
| **Status** | `PLANNED` \| `RUNNING` \| `CONCLUDED (KEEP / ADOPT / DROP / PARITY)` |
| **Research Question** | One-sentence falsifiable question this experiment answers |
| **Primary Ledger** | `bench/results/<exp-dir>/summary.md` |
| **Reproduce Command** | `python3 bench/...` |

---

## 2. Background & Hypothesis (`Estimand`)

- **Context & Problem Statement:** What bottleneck, harness component, or external objection motivates this run?
- **Prior Evidence:** Link to the preceding experiment or forensic observation (`docs/research/...`).
- **Hypothesis (H1):** Concrete directional prediction on pass rate, wall time, peak context, or cost — and the causal mechanism behind it.
- **Null / Counter-Hypothesis (H0):** What would falsify H1 (e.g., extra LLM round-trips outweighing foreground tool savings)?
- **Pre-Registered Decision Gate:**
  - `KEEP` / `ADOPT`: e.g., paired pass rate >= baseline (`p >= 0.05` non-inferiority) AND meaningful reduction in wall time, peak context, or cost.
  - `DROP`: e.g., pass-rate regression, negative 95% bootstrap CI on cost/latency, or zero practical trigger rate.

---

## 3. Experimental Setup & Controls (`Estimator`)

| Dimension | Controlled Value |
| :--- | :--- |
| **Arms (Harnesses & Versions)** | `baekji vX.Y.Z` (commit `<sha>`) vs `<baseline> vA.B.C` |
| **Independent Variable (OFAT)** | Exact single variable changed between arms (or `End-to-End Harness`) |
| **Model & Reasoning Effort** | e.g., `DeepSeek V4.1 Flash #high` or `GPT-6.2 Sol #medium` |
| **Dataset & Split Policy** | e.g., `Terminal-Bench 2.0 (40/88, uncurated sequential prefix)` |
| **Trials & Concurrency** | e.g., `N` tasks × `2` arms × `k=1` (or `k=3`), `workers=1` (serial) or `workers=2` |
| **Step / Time Caps** | e.g., `--max-steps 120`, task timeout `600s` |
| **Isolation & Anti-Cheat** | `bwrap` isolated `$HOME` + `/etc/hosts` blackhole + `GIT_ALLOW_PROTOCOL=file` + Docker `--network=none` + `audit_trace_for_cheating()` |
| **Oracle / Grading Method** | Deterministic hidden test patch / Harbor `pytest` reward verifier (no LLM-as-a-judge) |
| **Pricing Sheet** | `bench/price_sheet.json` (fixed reference API rates; note any provider routing skew) |

---

## 4. Threats to Validity & Pre-Run Checklist

### Threats to Validity
- **Sample size / statistical power:** State task count `N` and whether non-significant `p` values imply parity vs underpowered sample.
- **Infrastructure confounders:** Provider rate limits (`HTTP 429`), dual-provider pricing variance, or Docker build timeouts.
- **Scope limits:** e.g., single-turn vs multi-turn, language mix, or max-step ceiling effects.

### Pre-Run Hygiene Checklist
- [ ] `python3 bench/ab.py doctor` passes with zero missing dependencies.
- [ ] All arms share identical `bwrap` cleanroom and 3-layer anti-cheat seal (`bench/core/cleanroom_net.py`).
- [ ] Infrastructure failures (`HTTP 429`, Docker build timeout, quota exhaustion) are logged separately from agent logic failures.
- [ ] Per-task Docker image cleanup is enabled (`0 GB` host disk drift).
