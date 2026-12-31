# Contributing to `agent-harness-lab`

Contributions of new harness adapters, dataset adapters, bug fixes, and reproducible benchmark reports are welcome.

---

## 1. Core Principles

1. **Reproducibility first:** Every benchmark claim must link to a raw ledger (`bench/results/<exp-dir>/summary.md` and `results.json`) and include the exact command required to reproduce it.
2. **Anti-cheat hygiene:** External benchmark runs must keep the 3-layer anti-reward-hacking seal (`bench/core/cleanroom_net.py`) active. Submissions that disable network blackholing or Git protocol locks will not be merged into the main scorecard.
3. **Honest reporting:** Report `FAIL`, `TIMEOUT`, `--max-steps` truncations, and infrastructure errors (`HTTP 429`, Docker build failures) separately and transparently.
4. **Sanctioned auth & secret hygiene:** Never commit `.env*`, API keys, OAuth tokens, local credentials, or spoofed client IDs. Use official API keys or officially documented CLI/OAuth paths only.

---

## 2. Submitting a New Benchmark Report

Use the two standardized Eval Card templates under `docs/templates/`:

1. **Design & Controls:** Copy [docs/templates/EXPERIMENT_BRIEF.md](docs/templates/EXPERIMENT_BRIEF.md) to document your hypothesis, arms, versions, isolation, and threats to validity.
2. **Results & Forensics:** Copy [docs/templates/BENCHMARK_REPORT.md](docs/templates/BENCHMARK_REPORT.md) to record paired scorecards, statistical tests (`Exact McNemar p`, 95% bootstrap CI), and mandatory failure forensics.
3. **Index Update:** Add your report link to [docs/README.md](docs/README.md) (and [BENCHMARKS.md](BENCHMARKS.md) if it supersedes a headline campaign).

---

## 3. Adding a Harness or Dataset Adapter

- **Harness runners** live in `bench/core/` (see `baekji_runner.py`, `codex_runner.py`, `dsh_runner.py`) and must execute inside the `bwrap` cleanroom with `cleanroom_net.py` enabled.
- **Dataset adapters** live in `bench/adapters/` (inheriting from `bench/adapters/base.py`), must register in `bench/adapters/__init__.py`, and must clean up per-task Docker images via `bench/core/runtime_hygiene.py`.
- Add unit tests under `bench/tests/`.

---

## 4. Required Verification Before Opening a PR

Run the repository verification gate locally and confirm every check exits `0`:

```bash
git diff --check
python3 -m unittest discover -s bench/tests -p 'test_*.py'
python3 bench/ab.py doctor
```

If you modified documentation links or indexes, also run the doc integrity check (or verify zero broken relative links and anchors across `README.md`, `README.ko.md`, `BENCHMARKS.md`, `METHODOLOGY.md`, and `docs/`).
