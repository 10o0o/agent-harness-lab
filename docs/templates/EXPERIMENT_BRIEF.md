# Experiment Brief: Role-Based Title

> Copy this template when pre-registering the background, controls, and validity limits of a new harness benchmark (`Estimand` and `Estimator` in [Eval Cards](https://github.com/evaleval/eval-cards) terminology). Pair it with [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md) once trials finish.

---

## 1. Metadata

| Field | Value |
| :--- | :--- |
| Experiment Label | Descriptive role label (for example, `Full-Split Senior SWE-bench`) |
| Date | YYYY-MM-DD |
| Status | PLANNED / RUNNING / CONCLUDED (KEEP, ADOPT, DROP, or PARITY) |
| Research Question | One-sentence falsifiable question this experiment answers |
| Primary Ledger | `bench/results/<dir>/summary.md` |
| Reproduce Command | `python3 bench/...` |

---

## 2. Background and Hypothesis (`Estimand`)

- **Context and problem statement:** State the bottleneck, harness component, or external question motivating this run.
- **Prior evidence:** Link to the preceding report or forensic observation (`docs/research/...`).
- **Hypothesis (H1):** Concrete directional prediction on pass rate, wall time, peak context, or cost, along with the mechanism.
- **Null hypothesis (H0):** Condition that falsifies H1 (for example, extra LLM round-trips outweighing foreground tool savings).
- **Pre-registered decision rule:**
  - KEEP / ADOPT: paired pass rate >= baseline (`p >= 0.05` non-inferiority) and meaningful reduction in wall time, peak context, or cost.
  - DROP: pass-rate regression, negative 95% bootstrap CI on cost or latency, or zero practical trigger rate.

---

## 3. Experimental Setup and Controls (`Estimator`)

| Dimension | Controlled Value |
| :--- | :--- |
| Arms (Harnesses and Versions) | `baekji` vX.Y.Z (commit `<sha>`) vs baseline vA.B.C |
| Independent Variable (OFAT) | Exact single variable changed between arms (or end-to-end harness) |
| Model and Reasoning Effort | For example, DeepSeek V4.1 Flash (high) or GPT-6.2 Sol (medium) |
| Dataset and Split Policy | For example, Terminal-Bench 2.0 (40/88, uncurated sequential prefix) |
| Trials and Concurrency | N tasks x 2 arms x `k=1` (or `k=3`), `workers=1` (serial) or `workers=2` |
| Step and Time Caps | `--max-steps 120`, task timeout 600s |
| Isolation and Anti-Cheat | `bwrap` isolated `$HOME`, `/etc/hosts` blackhole, `GIT_ALLOW_PROTOCOL=file`, Docker `--network=none`, `audit_trace_for_cheating()` |
| Oracle / Grading Method | Deterministic hidden test patch or Harbor `pytest` reward verifier |
| Pricing Sheet | `bench/price_sheet.json` (fixed reference API rates; note provider routing skew) |

---

## 4. Threats to Validity and Pre-Run Checklist

### Threats to Validity
- **Sample size and power:** State task count N and whether non-significant `p` values indicate parity vs an underpowered sample.
- **Infrastructure confounders:** Provider rate limits (HTTP 429), dual-provider pricing differences, or Docker build timeouts.
- **Scope limits:** Single-turn vs multi-turn coverage, language mix, or step-cap ceilings.

### Pre-Run Hygiene Checklist
- [ ] `python3 bench/ab.py doctor` passes with zero missing dependencies.
- [ ] All arms share identical `bwrap` cleanrooms and the 3-layer anti-cheat seal (`bench/core/cleanroom_net.py`).
- [ ] Infrastructure failures (HTTP 429, Docker build timeout, quota exhaustion) are logged separately from agent logic failures.
- [ ] Per-task Docker image cleanup is enabled (0 GB host disk drift).
