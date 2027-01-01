# exp39 Official Harbor 0.32.0 Terminal-Bench 4.1 CPU-Only (baekji vs Codex CLI, GPT-6.3 Astra #high)

- **Dataset:** `terminal-bench/terminal-bench-cpu-only` (`63` tasks)
- **Completed Pairs (Unfiltered):** `10/63` (`20` trials)
- **Unfiltered Contingency:** both PASS `6`, baekji-only `0`, codex-only `1`, both FAIL `3` (Exact McNemar two-sided `p = 1.0000`)

## Arm Summary (Unfiltered Paired Tasks)

| Arm | Version | Passed | Rate | Agent Exec Time | Agent Setup Time | Avg Peak Context | Total Steps | Total Cost (API Eq.) |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baekji` | `0.0.7` | `6/10` | `60.0%` | `21008.3s` | `2.3s` | `47,444` | `296` | `$14.4562` |
| `codex` | `0.180.0` | `7/10` | `70.0%` | `20714.7s` | `93.2s` | `71,576` | `468` | `$24.0739` |

## Per-Task Details

| Task | Arm | Outcome | Exception | Agent Exec | Steps | Peak Context | Cost (API Eq.) |
| :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: |
| `atrx-vep-crispr` | `baekji` | FAIL | `-` | `244.0s` | `19` | `32,398` | `$0.7626` |
| `atrx-vep-crispr` | `codex` | **PASS** | `-` | `218.7s` | `21` | `54,448` | `$1.0033` |
| `batched-eval-parity` | `baekji` | FAIL | `-` | `550.2s` | `21` | `50,459` | `$1.6392` |
| `batched-eval-parity` | `codex` | FAIL | `-` | `442.1s` | `31` | `69,181` | `$1.8390` |
| `biped-contact-dynamics` | `baekji` | **PASS** | `-` | `716.5s` | `28` | `56,050` | `$1.7877` |
| `biped-contact-dynamics` | `codex` | **PASS** | `-` | `597.8s` | `64` | `86,205` | `$2.8988` |
| `bun-sourcemap-leak` | `baekji` | FAIL | `-` | `292.6s` | `18` | `16,477` | `$0.5227` |
| `bun-sourcemap-leak` | `codex` | FAIL | `-` | `320.4s` | `32` | `43,291` | `$1.1592` |
| `cad-model` | `baekji` | **PASS** | `-` | `174.4s` | `12` | `16,580` | `$0.3250` |
| `cad-model` | `codex` | **PASS** | `-` | `154.5s` | `22` | `27,100` | `$0.4841` |
| `cargo-flight-dispatch` | `baekji` | FAIL | `-` | `300.8s` | `11` | `26,660` | `$0.7712` |
| `cargo-flight-dispatch` | `codex` | FAIL | `-` | `193.2s` | `16` | `39,798` | `$0.7534` |
| `coq-block-bound` | `baekji` | **PASS** | `-` | `228.2s` | `24` | `14,627` | `$0.4798` |
| `coq-block-bound` | `codex` | **PASS** | `-` | `169.0s` | `15` | `29,803` | `$0.5475` |
| `ctr-optimization` | `baekji` | **PASS** | `-` | `17343.9s` | `67` | `101,713` | `$2.8804` |
| `ctr-optimization` | `codex` | **PASS** | `-` | `17314.2s` | `104` | `124,184` | `$4.7348` |
| `cumulative-layout-shift` | `baekji` | **PASS** | `-` | `827.3s` | `73` | `122,041` | `$4.2224` |
| `cumulative-layout-shift` | `codex` | **PASS** | `-` | `956.1s` | `133` | `184,799` | `$9.2206` |
| `risk-scorer-replay` | `baekji` | **PASS** | `-` | `330.4s` | `23` | `37,435` | `$1.0652` |
| `risk-scorer-replay` | `codex` | **PASS** | `-` | `348.6s` | `30` | `56,947` | `$1.4333` |
