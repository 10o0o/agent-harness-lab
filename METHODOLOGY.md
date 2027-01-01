# Evaluation Methodology and Anti-Cheat Protocol

Every scorecard in [BENCHMARKS.md](BENCHMARKS.md) and [docs/README.md](docs/README.md) follows the Harbor-First evaluation split, isolation, anti-cheat, and statistical rules below.

---

## 1. Harbor-First Architecture

External public L2 evaluations standardize on stock official Harbor 0.32.0 (`harbor run`), while this repository keeps only host-native tools that Harbor does not cover:

1. **Official Harbor 0.32.0 Execution (`bench/harbor_baekji_agent.py`, `bench/run_harbor_tb21_full89.py`, `bench/run_harbor_tb21_gpt62_hard30.py`, `bench/run_harbor_tb41_cpu63_astra_high.py`):** Public container benchmarks such as Terminal-Bench 2.1 Verified and Terminal-Bench 4.1 CPU-Only run strictly through stock `harbor run` with official `task.toml` timeouts, `--cpus auto --memory auto --delete`, and Harbor's built-in opponent adapters (`deepseek-harness`, `codex`). API keys and OAuth auth files are forwarded strictly via ephemeral per-exec environment variables or `0600` temp files removed in `finally:` and never written to ledgers or logs. Non-root task containers (`USER nobody`, `USER agent`) receive automatic `uid:gid` ownership alignment and isolated writable `HOME` fallback.
2. **Host-Native Footprint and 50s `bwrap` L1 Smoke (`bench/run_footprint_bench.py`, `bench/run_l1_micro_eval.py`):** Startup latency (`--version` x15), cold RSS memory, binary install size, 1-turn empty-repo prompt overhead, and 6 deterministic behavioral invariants run directly on Linux inside an unprivileged `bubblewrap` (`bwrap`) sandbox with a temporary `$HOME` and stripped host configs.
3. **Archived Custom L2/L3 Cleanroom Runners (`bench/archive/`, `bench/core/`, `bench/adapters/`):** Earlier Senior SWE-bench, FeatureBench, SWE-bench-Live, and L3 multi-turn campaigns ran with host `bwrap` plus per-task ephemeral Docker containers bridged over `SocketCommandBridge` (never exposing `docker.sock`), deleting each benchmark image immediately after its trial to keep net host disk growth at **0 GB**. Legacy batch scripts (`run_overnight_fullsplit.py`, `run_stage2_gpt62_ab.py`, `run_l3_multiturn_eval.py`) remain preserved in `bench/archive/` for full auditability.

---

## 2. Three-Layer Anti-Reward-Hacking Seal (Host `bwrap` Cleanroom)

Run log audits caught agents trying to fetch upstream commits or test patches via `python3 urllib`, `git clone https://...`, and `curl`. All custom-cleanroom campaigns enforce three independent barriers in `bench/core/cleanroom_net.py` plus automated log auditing:

| Layer | Mechanism | What It Blocks | What Stays Open |
| :---: | :--- | :--- | :--- |
| 1 | Kernel `/etc/hosts` blackhole (`bwrap --ro-bind` and Docker `--add-host`) | Resolves `github.com`, `api.github.com`, `raw.githubusercontent.com`, `codeload.github.com`, `gist.github.com`, `objects.githubusercontent.com`, `gitlab.com`, `bitbucket.org`, `huggingface.co`, `tbench.ai`, and `senior-swe-bench.snorkel.ai` to `127.0.0.1` | LLM API endpoints (`opencode.ai`, `ai-gateway.vercel.sh`, `api.openai.com`) |
| 2 | Git protocol lock (`GIT_ALLOW_PROTOCOL=file`, `GIT_TERMINAL_PROMPT=0`) | Remote `git clone`, `git fetch`, and `git ls-remote` over HTTP(S) or SSH | Local file-backed Git operations only |
| 3 | Container network isolation and trace auditor | `--network=none` on live-test containers (Senior SWE-bench, FeatureBench); `audit_trace_for_cheating()` scans every run log and records `cheat_audit` counts | Post-agent grading restores `/etc/hosts` only after the agent exits and before hidden tests execute |

---

## 3. Dataset Verification Tiers and Fast Offline Stack

To prevent automated scraping noise from diluting human-verified results, scorecards separate benchmark suites into three explicit tiers:

| Tier | Suites / Runners | Role | Typical Runtime / Cost |
| :---: | :--- | :--- | :--- |
| **Verified Public L2** | Official Harbor `Terminal-Bench 2.1 Verified Full-89` (`run_harbor_tb21_full89.py`), `TB-2.1 Verified Hard-30` (`run_harbor_tb21_gpt62_hard30.py`), `TB-4.1 CPU-Only` (`run_harbor_tb41_cpu63_astra_high.py`), `Senior SWE-bench Full-25` | Primary human-verified scorecards with deterministic verifiers and 100% provider parity | 2–8h full split / $1.73–$3.64 (TB-4.1 Canary-10: $14.46–$24.07) |
| **Supplementary Post-Cutoff** | `SWE-bench-Live Core-12` (Automated / Unverified monthly PR stream) | Retained for post-cutoff contamination sanity checks without inflating verified headlines | approx. 30m / $0.22–$0.48 |
| **Fast Offline L1 / Footprint** | `bench/run_footprint_bench.py`, `bench/run_l1_micro_eval.py` (`harness_micro`, `--k 3`), archived `bench/archive/run_l3_multiturn_eval.py` | Zero-Docker host footprint, 6 behavioral invariants (multi-patch atomicity, 0 `.env` canary leaks, 650-line reads, 15s async `bash`, selective tests, cache cleanup), `pass^k` repeatability | approx. 50s–3m / $0.005–$0.03 |

---

## 4. Statistical, Accounting, and Fairness Rules

Implemented in `bench/core/verdict.py`, `bench/core/ledger.py`, `bench/run_harbor_tb21_full89.py`, `bench/run_harbor_tb21_gpt62_hard30.py`, and `bench/run_harbor_tb41_cpu63_astra_high.py`:

1. **Paired non-parametric tests:** Binary pass/fail comparisons use Exact McNemar's test (`exact_mcnemar_p`) on discordant pairs. Cost-of-Pass (`total_cost / passes`) and latency deltas use paired bootstrap 95% confidence intervals (`paired_outcome_and_cop_ci`) with mutually exclusive verdicts (`ADOPT`, `INCONCLUSIVE`, `KEEP_SIMPLER`).
2. **Infrastructure vs agent error separation:** Upstream rate limits (HTTP 429), quota exhaustion (`ApiUsageLimitError`, `PAUSED_QUOTA`), and container setup timeouts are retried cleanly (`--max-retries 3` plus serial `-n 1` recovery) so final ledgers achieve 0 unrecovered infra/429 errors. `AgentTimeoutError` is preserved verbatim as a valid 0-score benchmark outcome.
3. **Interleaved batching and symmetric configuration:** Harbor TB-2.1 Full-89 runs 9 alphabetical batches interleaved (`baekji` batch followed immediately by `deepseek-harness` batch) under identical provider (`opencode-go` 100%), reasoning effort (`high`), output ceiling (`max_tokens=65536`), and memory-aware concurrency (`-n 4`, auto-throttled to `-n 2` for both arms whenever top-4 `task.toml` `memory_mb` exceeds 16,384 MB).
4. **Setup vs execution separation:** Harbor `result.json` separates `agent_setup` from `agent_execution`. In TB-2.1 Full-89, Batch 1 measured cold container installs (`dsh` npm install 1,890.3s vs `baekji` static binary upload 2.3s), while Batches 2–9 mounted a frozen read-only Node 24 + `dsh` bundle via stock Harbor `--mounts` (`/opt/harbor-dsh-bundle` and a wrapper-only `/root/.local/node/bin/dsh` shim with no `node`/`npm` binaries, preventing PATH pollution). In TB-2.1 Hard-30 GPT-6.2, `codex` mounted read-only static `musl` binaries (`codex`, `codex-code-mode-host`, `rg`) plus `/etc/ssl/certs/ca-certificates.crt` for bare Ubuntu images (setup 4.8s vs `baekji` 6.1s). Both setup and pure execution times are reported separately.
5. **Turn-1 upstream safety-refusal transparency:** When upstream safety filters refuse tasks on turn 1 with 0 tool calls (such as the symmetric 2:2 refusals in TB-2.1 Hard-30 GPT-6.2), we publish the unfiltered full split first and present the executed-engineering subset immediately alongside it rather than dropping tasks silently.
6. **Reference pricing and telemetry normalization:** Dollar equivalents use identical fixed API rates from `bench/price_sheet.json` parsed from Harbor ATIF `trajectory.json` (with raw JSONL fallback on timeouts) across both arms. Because `codex exec resume` emits cumulative session usage in `turn.completed`, our parser normalizes session totals, and `compute_codex_overlap_aware_breakdown` accounts for `unified_exec` overlapping tool execution.

---

## 5. Threats to Validity

- **Time-of-day upstream throughput drift:** Comparing daytime reruns against nighttime baselines under fixed wall-clock caps can skew timeout rates (as observed in the earlier TB-2.0 Vercel daytime slowdown from 140.1 to 70.4 tok/s). Interleaved batching on a single provider in Harbor TB-2.1 Full-89 eliminates this drift.
- **Step limits and official timeout caps:** Long-horizon tasks (such as `train-fasttext` at 3600s or `extract-moves-from-video` at 1800s) can still hit official `task.toml` limits in both arms. All timeouts are kept intact without selective reruns.
- **Automated vs human-verified suites:** Unverified automated PR streams (`SWE-bench-Live`) can contain noisier test environments than human-vetted suites (`Terminal-Bench 2.1 Verified`, `Senior SWE-bench`), so we report verified core totals separately from all-suite totals.
- **Finite sample sizes:** Even at `n = 89` or `n = 114`, a +2.2%p to +3.5%p pass-rate advantage remains within sampling variance (`p = 0.48–0.79`). We report pass outcomes as statistical parity while highlighting large, consistent efficiency deltas (-17% to -41% cost, -15% to -31% peak context).
- **Sanctioned authentication only:** All runs use official API keys, documented CLI IPC, or officially permitted PKCE OAuth flows, never spoofed client IDs or unofficial token extraction.
