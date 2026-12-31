# Evaluation Methodology and Anti-Cheat Protocol

Every scorecard in [BENCHMARKS.md](BENCHMARKS.md) and [docs/README.md](docs/README.md) follows the execution isolation, anti-cheat, and statistical rules below.

---

## 1. Architecture: Host-Harness and Container-Runtime Split

Coding agents run untrusted shell commands and modify source trees, yet still need LLM API access without exposing credentials to benchmark containers. `bench/` separates execution into two planes:

1. **Host `bwrap` Cleanroom (`bench/core/`):** Each trial runs inside an unprivileged Linux `bubblewrap` (`bwrap`) sandbox with a temporary `$HOME`, stripped host configs, and shared runners (`baekji_runner.py`, `codex_runner.py`, `dsh_runner.py`). Host credentials never enter benchmark Docker containers.
2. **Ephemeral Container Runtime (`bench/adapters/`):** Task builds, live test runs, and hidden oracle grading execute inside per-task Docker containers. For Terminal-Bench and Polyglot, live test commands cross the host-container boundary over a per-trial Unix socket bridge (`SocketCommandBridge`), so `docker.sock` is never exposed. `bench/core/runtime_hygiene.py` deletes each benchmark image right after its trial ends, keeping net host disk growth at **0 GB** across 100+ trial campaigns.

---

## 2. Three-Layer Anti-Reward-Hacking Seal

Run log audits caught agents trying to fetch upstream commits or test patches via `python3 urllib`, `git clone https://...`, and `curl`. All sealed campaigns enforce three independent barriers in `bench/core/cleanroom_net.py` plus automated log auditing:

| Layer | Mechanism | What It Blocks | What Stays Open |
| :---: | :--- | :--- | :--- |
| 1 | Kernel `/etc/hosts` blackhole (`bwrap --ro-bind` and Docker `--add-host`) | Resolves `github.com`, `api.github.com`, `raw.githubusercontent.com`, `codeload.github.com`, `gist.github.com`, `objects.githubusercontent.com`, `gitlab.com`, `bitbucket.org`, `huggingface.co`, `tbench.ai`, and `senior-swe-bench.snorkel.ai` to `127.0.0.1` | LLM API endpoints (`opencode.ai`, `ai-gateway.vercel.sh`, `api.openai.com`) |
| 2 | Git protocol lock (`GIT_ALLOW_PROTOCOL=file`, `GIT_TERMINAL_PROMPT=0`) | Remote `git clone`, `git fetch`, and `git ls-remote` over HTTP(S) or SSH | Local file-backed Git operations only |
| 3 | Container network isolation and trace auditor | `--network=none` on live-test containers (Senior SWE-bench, FeatureBench); `audit_trace_for_cheating()` scans every run log and records `cheat_audit` counts | Post-agent grading restores `/etc/hosts` only after the agent exits and before hidden tests execute |

---

## 3. Docker 0 GB 3-Tier Evaluation Stack (L1, L2, L3)

Heavy Docker suites are slow for rapid iteration. We pair public full-split suites with a fast deterministic offline stack:

| Tier | Runner / Adapter | Focus | Typical Runtime / Cost |
| :---: | :--- | :--- | :--- |
| L1 | `bench/run_l1_micro_eval.py` (`harness_micro`) | 6 automated behavioral checks: multi-patch atomicity, 0 `.env` canary secret leaks, 650-line boundary reads, 15s async `bash` detach, selective test runs, and safe cache cleanup | approx. 51s / $0.0045 (`k=1` Flash) |
| L2 | `bench/core/verdict.py` (`--k 3`) | Unbiased `pass@k` and `pass^k` repeatability to surface flaky retries and rate-limit regressions | approx. 2–3m / $0.014–$0.03 |
| L3 | `bench/run_l3_multiturn_eval.py` (`fullstack_v2`) | Single `--session` across 3 sequential requirement pivots (idempotency and outbox, 422 schema and conflict tracking, 3-layer `X-Correlation-Id`), measuring cumulative zero-regression and KV-cache retention | approx. 1.5–5m / $0.013–$0.23 |

---

## 4. Statistical, Accounting, and Fairness Rules

Implemented in `bench/core/verdict.py` and `bench/core/ledger.py`:

1. **Paired non-parametric tests:** Binary pass/fail comparisons use Exact McNemar's test (`exact_mcnemar_p`) on discordant pairs. Cost-of-Pass (`total_cost / passes`) and latency deltas use paired bootstrap 95% confidence intervals (`paired_outcome_and_cop_ci`) with mutually exclusive verdicts (`ADOPT`, `INCONCLUSIVE`, `KEEP_SIMPLER`).
2. **Infrastructure vs agent error separation:** Upstream rate limits (HTTP 429), quota exhaustion (`PAUSED_QUOTA`, exit code 2), and container build timeouts are logged separately from agent FAIL or TIMEOUT outcomes. For L1 `k=3`, both raw `pass^3` (reflecting retry resilience) and completed-only averages appear side by side.
3. **Reference pricing and telemetry normalization:** Dollar equivalents use fixed official API rates in `bench/price_sheet.json`, even when trials run inside flat-rate plans. Because `codex exec resume` emits cumulative session usage in `turn.completed`, our parser normalizes session totals for apples-to-apples multi-turn comparison, and `compute_codex_overlap_aware_breakdown` accounts for `unified_exec` overlapping tool execution.
4. **External runner cross-check (Harbor parity):** To rule out custom-runner bias, we maintain an official Harbor 0.32.0 `BaseInstalledAgent` adapter ([bench/harbor_baekji_agent.py](bench/harbor_baekji_agent.py)) and verified 100% verdict parity (3/3 PASS) on Terminal-Bench 2.0.

---

## 5. Threats to Validity

- **Step and time caps:** Default step limits (such as `--max-steps 120` in earlier builds) can cut off deep monorepo exploration on otherwise capable models. Step-cap terminations are audited and reported explicitly.
- **Time-of-day upstream throughput drift (streaming TPS):** When paired baselines and reruns span different times of day, upstream gateway decoding throughput can shift substantially under identical fixed wall-clock caps (600s/720s). During the daytime single-binary rerun, Vercel AI Gateway aggregate decoding throughput dropped by half compared with nighttime runs (140.1 to 70.4 tok/s overall; 134.5 to 69.4 tok/s on Terminal-Bench 2.0), pushing several tasks with under 80s of tool execution past the 600s cap due to over 500s of LLM streaming wait. To avoid one-sided upward bias (ratcheting), we keep the complete unedited single-binary ledger intact rather than cherry-picking timed-out tasks for partial reruns, and report per-task LLM vs tool time breakdowns openly.
- **Asymmetric modality tools and external mirror latency:** First-party harnesses can expose extra modality tools (for example, `dsh` includes a built-in `read_image` vision tool used 5 times on `gcode-to-text`, whereas `baekji` 0.0.4 exposes text-only `read`), and container tasks that fetch OS packages at runtime (`apt-get` mirrors on `compile-compcert`, approx. 465.7s) are sensitive to external mirror latency. Both factors are documented in [BENCHMARKS.md](BENCHMARKS.md#8-limitations-failure-forensics-and-mid-campaign-fixes) rather than silently excluded.
- **Provider routing skew:** Dual-provider fallback (OpenCode Go and Vercel Token Pass) avoids quota stalls, but introduces unit-price differences when one arm routes more runs to the higher-priced provider. Every summary table records provider counts per arm and reports strictly 100%-provider-matched subsets separately.
- **Finite sample sizes:** Sub-suites of 12–40 tasks reliably measure large efficiency deltas (-25% to -62%), but cannot statistically separate 1–2 task pass-rate differences (`p = 1.0`). We report those outcomes as statistical parity rather than claiming superiority.
- **Sanctioned authentication only:** All runs use official API keys, documented CLI IPC, or officially permitted PKCE OAuth flows, never spoofed client IDs or unofficial token extraction.
