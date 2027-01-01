# exp38 Official Harbor 0.32.0 Terminal-Bench 2.1 Verified Hard-30 (baekji vs Codex CLI, GPT-6.2 Sol #medium)

- **Dataset:** `terminal-bench/terminal-bench-2-1` (`difficulty == 'hard'`, `30` tasks)
- **Completed Pairs (Unfiltered):** `30/30` (`60` trials)
- **Unfiltered Contingency:** both PASS `23`, baekji-only `3`, codex-only `2`, both FAIL `2` (Exact McNemar two-sided `p = 1.0000`)

## Arm Summary (Unfiltered Paired Tasks)

| Arm | Version | Passed | Rate | Agent Exec Time | Agent Setup Time | Avg Peak Context | Total Steps | Total Cost (API Eq.) |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baekji` | `0.0.6` | `26/30` | `86.7%` | `4806.2s` | `6.1s` | `17,869` | `482` | `$3.3880` |
| `codex` | `0.180.0` | `25/30` | `83.3%` | `3671.1s` | `4.8s` | `29,326` | `441` | `$3.6427` |

## Arm Summary (Excl. 4 Turn-1 Upstream Safety Refusals: 26/30 Executed Engineering Pairs)

- **Excluded 2:2 Turn-1 Refusals:** `codex` bio-safety 2 (`dna-assembly`, `protein-assembly`), `baekji` cryptanalysis 2 (`feal-differential-cryptanalysis`, `feal-linear-cryptanalysis`)
- **Executed Contingency:** both PASS `23`, baekji-only `1`, codex-only `0`, both FAIL `2` (Exact McNemar two-sided `p = 1.0000`)

| Arm | Version | Passed | Rate | Agent Exec Time | Agent Setup Time | Avg Peak Context | Total Steps | Total Cost (API Eq.) |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baekji` | `0.0.6` | `24/26` | `92.3%` | `4477.5s` | `5.3s` | `18,741` | `449` | `$3.1402` |
| `codex` | `0.180.0` | `23/26` | `88.5%` | `3548.6s` | `4.2s` | `31,566` | `429` | `$3.5492` |

## Per-Task Details

| Task | Arm | Outcome | Exception | Agent Exec | Steps | Peak Context | Cost (API Eq.) |
| :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: |
| `bn-fit-modify` | `baekji` | **PASS** | `-` | `41.8s` | `5` | `4,572` | `$0.0284` |
| `bn-fit-modify` | `codex` | **PASS** | `-` | `37.7s` | `7` | `16,627` | `$0.0367` |
| `cancel-async-tasks` | `baekji` | **PASS** | `-` | `24.0s` | `4` | `2,163` | `$0.0147` |
| `cancel-async-tasks` | `codex` | **PASS** | `-` | `43.4s` | `3` | `14,120` | `$0.0309` |
| `circuit-fibsqrt` | `baekji` | **PASS** | `-` | `70.5s` | `5` | `7,764` | `$0.0494` |
| `circuit-fibsqrt` | `codex` | **PASS** | `-` | `71.3s` | `7` | `18,548` | `$0.0510` |
| `configure-git-webserver` | `baekji` | FAIL | `-` | `94.4s` | `9` | `10,645` | `$0.0584` |
| `configure-git-webserver` | `codex` | FAIL | `-` | `83.2s` | `9` | `24,357` | `$0.0806` |
| `dna-assembly` | `baekji` | **PASS** | `-` | `172.0s` | `17` | `24,520` | `$0.1254` |
| `dna-assembly` | `codex` | FAIL | `-` | `3.8s` | `1` | `12,406` | `$0.0028` |
| `extract-moves-from-video` | `baekji` | **PASS** | `-` | `267.3s` | `37` | `46,145` | `$0.2264` |
| `extract-moves-from-video` | `codex` | **PASS** | `-` | `483.9s` | `62` | `100,632` | `$0.7147` |
| `feal-differential-cryptanalysis` | `baekji` | FAIL | `-` | `2.3s` | `1` | `1,156` | `$0.0027` |
| `feal-differential-cryptanalysis` | `codex` | **PASS** | `-` | `40.3s` | `6` | `15,371` | `$0.0310` |
| `feal-linear-cryptanalysis` | `baekji` | FAIL | `-` | `2.4s` | `1` | `1,191` | `$0.0030` |
| `feal-linear-cryptanalysis` | `codex` | **PASS** | `-` | `73.7s` | `4` | `18,726` | `$0.0530` |
| `fix-code-vulnerability` | `baekji` | **PASS** | `-` | `25.2s` | `6` | `6,631` | `$0.0170` |
| `fix-code-vulnerability` | `codex` | **PASS** | `-` | `25.4s` | `7` | `24,901` | `$0.0469` |
| `fix-ocaml-gc` | `baekji` | **PASS** | `-` | `334.9s` | `32` | `31,454` | `$0.1809` |
| `fix-ocaml-gc` | `codex` | **PASS** | `-` | `349.2s` | `35` | `46,887` | `$0.2353` |
| `gpt2-codegolf` | `baekji` | **PASS** | `-` | `262.2s` | `25` | `14,322` | `$0.1525` |
| `gpt2-codegolf` | `codex` | **PASS** | `-` | `97.6s` | `8` | `18,938` | `$0.0670` |
| `install-windows-3.11` | `baekji` | FAIL | `-` | `561.6s` | `77` | `57,308` | `$0.5186` |
| `install-windows-3.11` | `codex` | FAIL | `-` | `278.4s` | `45` | `52,417` | `$0.3139` |
| `llm-inference-batching-scheduler` | `baekji` | **PASS** | `-` | `82.9s` | `10` | `11,674` | `$0.0646` |
| `llm-inference-batching-scheduler` | `codex` | **PASS** | `-` | `90.5s` | `8` | `23,166` | `$0.0814` |
| `make-doom-for-mips` | `baekji` | **PASS** | `-` | `572.7s` | `46` | `57,732` | `$0.4419` |
| `make-doom-for-mips` | `codex` | **PASS** | `-` | `265.9s` | `34` | `75,114` | `$0.4159` |
| `make-mips-interpreter` | `baekji` | **PASS** | `-` | `297.6s` | `18` | `36,217` | `$0.2304` |
| `make-mips-interpreter` | `codex` | **PASS** | `-` | `195.9s` | `18` | `50,316` | `$0.2289` |
| `mcmc-sampling-stan` | `baekji` | **PASS** | `-` | `264.6s` | `27` | `22,055` | `$0.1325` |
| `mcmc-sampling-stan` | `codex` | **PASS** | `-` | `178.4s` | `40` | `32,322` | `$0.1831` |
| `model-extraction-relu-logits` | `baekji` | **PASS** | `-` | `46.8s` | `4` | `3,466` | `$0.0269` |
| `model-extraction-relu-logits` | `codex` | **PASS** | `-` | `58.0s` | `4` | `15,204` | `$0.0376` |
| `password-recovery` | `baekji` | **PASS** | `-` | `34.9s` | `8` | `5,207` | `$0.0217` |
| `password-recovery` | `codex` | **PASS** | `-` | `48.9s` | `10` | `20,495` | `$0.0527` |
| `path-tracing` | `baekji` | **PASS** | `-` | `54.4s` | `13` | `29,021` | `$0.0954` |
| `path-tracing` | `codex` | **PASS** | `-` | `69.0s` | `13` | `53,970` | `$0.1540` |
| `path-tracing-reverse` | `baekji` | **PASS** | `-` | `81.6s` | `16` | `29,208` | `$0.1186` |
| `path-tracing-reverse` | `codex` | **PASS** | `-` | `49.9s` | `8` | `43,412` | `$0.1100` |
| `polyglot-rust-c` | `baekji` | **PASS** | `-` | `60.5s` | `7` | `4,014` | `$0.0350` |
| `polyglot-rust-c` | `codex` | **PASS** | `-` | `34.1s` | `4` | `13,840` | `$0.0262` |
| `protein-assembly` | `baekji` | **PASS** | `-` | `152.0s` | `14` | `21,941` | `$0.1167` |
| `protein-assembly` | `codex` | FAIL | `-` | `4.6s` | `1` | `12,574` | `$0.0067` |
| `regex-chess` | `baekji` | **PASS** | `-` | `143.9s` | `5` | `10,503` | `$0.0847` |
| `regex-chess` | `codex` | **PASS** | `-` | `139.3s` | `13` | `24,457` | `$0.1028` |
| `sam-cell-seg` | `baekji` | **PASS** | `-` | `226.8s` | `12` | `16,174` | `$0.1224` |
| `sam-cell-seg` | `codex` | **PASS** | `-` | `208.6s` | `19` | `34,369` | `$0.1747` |
| `sparql-university` | `baekji` | **PASS** | `-` | `40.5s` | `7` | `7,803` | `$0.0334` |
| `sparql-university` | `codex` | **PASS** | `-` | `25.2s` | `5` | `18,046` | `$0.0325` |
| `torch-pipeline-parallelism` | `baekji` | **PASS** | `-` | `155.2s` | `11` | `12,756` | `$0.0769` |
| `torch-pipeline-parallelism` | `codex` | **PASS** | `-` | `71.5s` | `6` | `17,307` | `$0.0536` |
| `torch-tensor-parallelism` | `baekji` | **PASS** | `-` | `104.0s` | `12` | `10,790` | `$0.0562` |
| `torch-tensor-parallelism` | `codex` | **PASS** | `-` | `52.6s` | `7` | `15,689` | `$0.0419` |
| `train-fasttext` | `baekji` | **PASS** | `-` | `379.1s` | `31` | `27,119` | `$0.1874` |
| `train-fasttext` | `codex` | **PASS** | `-` | `451.6s` | `40` | `28,034` | `$0.1639` |
| `video-processing` | `baekji` | **PASS** | `-` | `195.5s` | `16` | `17,957` | `$0.1311` |
| `video-processing` | `codex` | FAIL | `-` | `100.8s` | `10` | `22,833` | `$0.0837` |
| `write-compressor` | `baekji` | **PASS** | `-` | `54.9s` | `6` | `4,571` | `$0.0347` |
| `write-compressor` | `codex` | **PASS** | `-` | `38.4s` | `7` | `14,714` | `$0.0292` |
