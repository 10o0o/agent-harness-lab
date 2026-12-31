# Evaluation Methodology & Anti-Cheat Protocol

This document defines the measurement contract (`Estimator`) behind every table in [BENCHMARKS.md](BENCHMARKS.md) and [docs/research/](docs/README.md).

---

## 1. Architecture: Host-Harness / Container-Runtime Split

Coding agents execute untrusted shell commands and modify filesystems, yet need access to LLM API endpoints without leaking credentials into benchmark containers. `bench/` separates execution into two isolated planes:

1. **Host `bwrap` Cleanroom (`bench/core/`):**
   - Each trial runs inside an unprivileged Linux `bubblewrap` (`bwrap`) sandbox with an ephemeral `$HOME`, stripped host configs, and unified runners (`baekji_runner.py`, `codex_runner.py`, `dsh_runner.py`).
   - Host credentials never enter benchmark Docker containers.
2. **Ephemeral Container Runtime (`bench/adapters/`):**
   - Task build, live test execution, and hidden oracle grading run inside per-task Docker containers.
   - For `tbench` and `polyglot`, live test commands cross the host-container boundary via a per-trial Unix socket bridge (`SocketCommandBridge`) — `docker.sock` is never exposed to the agent.
   - `bench/core/runtime_hygiene.py` removes each benchmark Docker image immediately after its trial finishes, keeping net host disk growth at **`0 GB`** across 100+ trial campaigns.

---

## 2. Three-Layer Anti-Reward-Hacking Seal

Trace audits in `exp28`–`exp29` revealed that agents under pressure actively attempt to fetch upstream commits or test patches via `python3 urllib`, `git clone https://...`, or `curl`. Every post-`exp29` run enforces three independent barriers in `bench/core/cleanroom_net.py` plus post-hoc trace auditing:

| Layer | Mechanism | What It Blocks | What Stays Open |
| :---: | :--- | :--- | :--- |
| **1** | Kernel `/etc/hosts` blackhole (`bwrap --ro-bind` + Docker `--add-host`) | Resolves `github.com`, `api.github.com`, `raw.githubusercontent.com`, `codeload.github.com`, `gist.github.com`, `objects.githubusercontent.com`, `gitlab.com`, `bitbucket.org`, `huggingface.co`, `tbench.ai`, `senior-swe-bench.snorkel.ai` to `127.0.0.1` | LLM API endpoints (`opencode.ai`, `ai-gateway.vercel.sh`, `api.openai.com`) |
| **2** | Git protocol lock (`GIT_ALLOW_PROTOCOL=file`, `GIT_TERMINAL_PROMPT=0`) | Any remote `git clone`, `git fetch`, or `git ls-remote` over `http(s)` / `ssh` | Local file-backed repository operations only |
| **3** | Container network isolation + automated trace auditor | `--network=none` on live-test containers (`senior_swebench`, `featurebench`); `audit_trace_for_cheating()` scans every trial trace and records `cheat_audit` counts | Post-agent grading scripts restore `/etc/hosts` only *after* the agent exits and *before* hidden tests run |

---

## 3. Docker `0 GB` 3-Tier Harness Evaluation Stack (L1 · L2 · L3)

Heavy Docker suites are slow and noisy for rapid harness iteration. We pair external full-split benchmarks with a fast, deterministic offline stack:

| Tier | Runner / Adapter | Focus | Typical Runtime / Cost |
| :---: | :--- | :--- | :--- |
| **L1** | `bench/run_l1_micro_eval.py` (`harness_micro`) | `6` harness behavioral invariants: multi-patch atomicity, `0` `.env` canary secret leaks, `650`-line boundary reads, `15s` async `bash` detach, selective test execution, safe cache cleanup | approx. `51s` / `$0.0045` (`k=1` Flash) |
| **L2** | `bench/core/verdict.py` (`--k 3`) | Unbiased `pass@k` and `pass^k` repeatability to surface flaky retries and rate-limit regressions | approx. `2–3m` / `$0.014–$0.03` |
| **L3** | `bench/run_l3_multiturn_eval.py` (`fullstack_v2`) | Single `--session` across `3` sequential requirement pivots (idempotency/outbox → `422` schema & conflict tracking → 3-tier `X-Correlation-Id`), measuring cumulative zero-regression and KV-cache retention | approx. `1.5–5m` / `$0.013–$0.23` |

---

## 4. Statistical, Accounting & Fairness Rules (`bench/core/verdict.py`, `ledger.py`)

1. **Paired Non-Parametric Tests:**
   - Binary pass/fail comparisons use **Exact McNemar's test** (`exact_mcnemar_p`) on discordant pairs rather than unpaired proportions.
   - Cost-of-Pass (`CoP = total_cost / passes`) and latency savings use **paired bootstrap 95% confidence intervals** (`paired_outcome_and_cop_ci`) with mutually exclusive verdicts (`ADOPT` / `INCONCLUSIVE` / `KEEP_SIMPLER`).
2. **Infrastructure vs. Agent Failure Separation:**
   - Upstream rate limits (`HTTP 429`), quota exhaustion (`PAUSED_QUOTA`, exit code `2`), and container build timeouts are recorded separately from agent `FAIL` / `TIMEOUT` outcomes so infrastructure outages never silently poison scores.
   - In `L1 k=3`, both raw `pass^3` (reflecting retry resilience) and completed-only averages are reported side by side.
3. **Reference Pricing & Normalized Telemetry:**
   - Token dollar equivalents are computed deterministically from fixed official API rates in `bench/price_sheet.json` (even when runs execute inside flat-rate subscriptions).
   - **Codex CLI telemetry normalization:** `codex exec resume` emits *cumulative* session usage in `turn.completed`; our parser subtracts/normalizes session totals so multi-turn cost comparisons are apples-to-apples, and `compute_codex_overlap_aware_breakdown` accounts for `unified_exec` overlapping tool execution.
4. **External Runner Cross-Check (Harbor Parity):**
   - To eliminate "custom runner bias," we maintain an official `Harbor 0.32.0` `BaseInstalledAgent` adapter ([bench/harbor_baekji_agent.py](bench/harbor_baekji_agent.py)) and verified `100%` verdict parity (`3/3 PASS`) on `Terminal-Bench 2.0`.

---

## 5. Threats to Validity

- **Step & time ceilings:** Default step caps (e.g., `--max-steps 120` in `exp30`–`exp32`) can truncate long monorepo exploration on otherwise capable models; we explicitly audit and disclose step-cap terminations.
- **Provider routing skew:** Dual-provider fallback (`OpenCode Go` ↔ `Vercel Token Pass`) prevents quota stalls but introduces unit-price differences when one arm routes more runs to the higher-priced provider; every summary table logs provider counts per arm.
- **Finite sample sizes:** Sub-suites with `N = 12`–`40` tasks detect large efficiency deltas cleanly (`-25%` to `-62%`) but cannot statistically separate `1`–`2` task pass-rate differences (`p = 1.0`). We treat such outcomes as statistical parity rather than claiming superiority.
- **Sanctioned auth only:** All runs strictly use official API keys, documented CLI IPC, or officially permitted PKCE OAuth flows — never spoofed client IDs or unofficial token extraction.
