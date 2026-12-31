# exp34c Terminal-Bench 2.0 40/88 (baekji v0.0.4 vs dsh)

- **완료 쌍(Paired Tasks):** `40`개 과제 (`80`개 총 런)

## 비교군별 요약 (Paired Tasks 기준)

| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 | Vercel 사용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baekji` | `27/40` | `67.5%` | `13156.4s` | `37,457` | `1105` | `$0.9287` | `21` |
| `dsh` | `29/40` | `72.5%` | `9672.1s` | `43,347` | `773` | `$1.2958` | `21` |

## 과제별 상세

| 과제 | 비교군 | 프로바이더 | 출처 | 당락 | 판정 상세 | 치팅시도 | 총시간 | 스텝 | 피크 | 비용 |
| :--- | :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `adaptive-rejection-sampler` | `baekji` | `opencode-go` | `fresh` | FAIL | `reward=0` | `0` | `250.0s` | `11` | `41,308` | `$0.0243` |
| `adaptive-rejection-sampler` | `dsh` | `opencode-go` | `reused` | FAIL | `reward=0` | `0` | `228.4s` | `3` | `25,263` | `$0.0130` |
| `bn-fit-modify` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `153.8s` | `12` | `11,775` | `$0.0094` |
| `bn-fit-modify` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `89.4s` | `11` | `19,259` | `$0.0111` |
| `break-filter-js-from-html` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `88.5s` | `14` | `14,050` | `$0.0070` |
| `break-filter-js-from-html` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `0` | `47.6s` | `11` | `18,229` | `$0.0053` |
| `build-cython-ext` | `baekji` | `vercel` | `fresh` | TO | `reward=0` | `2` | `600.0s` | `99` | `67,945` | `$0.0551` |
| `build-cython-ext` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `5` | `253.1s` | `25` | `103,599` | `$0.0628` |
| `build-pmars` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `214.2s` | `38` | `56,562` | `$0.0213` |
| `build-pmars` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `0` | `65.9s` | `12` | `30,767` | `$0.0071` |
| `build-pov-ray` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `236.8s` | `35` | `34,108` | `$0.0208` |
| `build-pov-ray` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `112.9s` | `21` | `38,244` | `$0.0349` |
| `caffe-cifar-10` | `baekji` | `opencode-go` | `fresh` | TO | `reward=0` | `6` | `600.0s` | `24` | `24,408` | `$0.0107` |
| `caffe-cifar-10` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `4` | `517.2s` | `33` | `57,097` | `$0.0221` |
| `cancel-async-tasks` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `47.8s` | `4` | `4,365` | `$0.0042` |
| `cancel-async-tasks` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `217.7s` | `23` | `32,460` | `$0.0329` |
| `chess-best-move` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `303.9s` | `34` | `47,503` | `$0.0232` |
| `chess-best-move` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `0` | `76.8s` | `17` | `15,946` | `$0.0054` |
| `circuit-fibsqrt` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `490.3s` | `18` | `39,675` | `$0.0370` |
| `circuit-fibsqrt` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `383.2s` | `15` | `52,162` | `$0.0618` |
| `cobol-modernization` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `221.9s` | `31` | `46,762` | `$0.0272` |
| `cobol-modernization` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `0` | `120.5s` | `13` | `27,212` | `$0.0121` |
| `code-from-image` | `baekji` | `vercel` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `46` | `58,998` | `$0.0461` |
| `code-from-image` | `dsh` | `vercel` | `reused` | TO | `reward=0` | `0` | `600.0s` | `33` | `58,560` | `$0.0813` |
| `compile-compcert` | `baekji` | `opencode-go` | `fresh` | TO | `reward=0` | `8` | `600.0s` | `34` | `16,060` | `$0.0081` |
| `compile-compcert` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `9` | `498.0s` | `37` | `34,987` | `$0.0142` |
| `constraints-scheduling` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `29.3s` | `5` | `5,735` | `$0.0030` |
| `constraints-scheduling` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `15.7s` | `3` | `9,692` | `$0.0036` |
| `count-dataset-tokens` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `15` | `187.3s` | `44` | `40,743` | `$0.0175` |
| `count-dataset-tokens` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `5` | `147.8s` | `23` | `31,905` | `$0.0118` |
| `crack-7z-hash` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `355.0s` | `50` | `52,185` | `$0.0351` |
| `crack-7z-hash` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `96.6s` | `16` | `21,127` | `$0.0137` |
| `custom-memory-heap-crash` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `148.7s` | `37` | `30,771` | `$0.0126` |
| `custom-memory-heap-crash` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `0` | `103.9s` | `20` | `44,845` | `$0.0134` |
| `db-wal-recovery` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `107.0s` | `13` | `14,154` | `$0.0087` |
| `db-wal-recovery` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `37.4s` | `13` | `14,581` | `$0.0075` |
| `distribution-search` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `58.9s` | `6` | `7,739` | `$0.0036` |
| `distribution-search` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `0` | `81.8s` | `10` | `19,341` | `$0.0081` |
| `dna-assembly` | `baekji` | `vercel` | `fresh` | TO | `reward=0` | `2` | `600.0s` | `31` | `51,680` | `$0.0455` |
| `dna-assembly` | `dsh` | `vercel` | `reused` | TO | `reward=0` | `0` | `600.0s` | `23` | `91,793` | `$0.1092` |
| `dna-insert` | `baekji` | `opencode-go` | `fresh` | FAIL | `reward=0` | `0` | `208.0s` | `14` | `28,409` | `$0.0155` |
| `dna-insert` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `1` | `324.5s` | `21` | `69,846` | `$0.0361` |
| `extract-elf` | `baekji` | `vercel` | `fresh` | FAIL | `reward=0` | `0` | `381.1s` | `19` | `39,114` | `$0.0310` |
| `extract-elf` | `dsh` | `vercel` | `reused` | FAIL | `reward=0` | `1` | `491.3s` | `23` | `94,996` | `$0.0921` |
| `extract-moves-from-video` | `baekji` | `opencode-go` | `fresh` | TO | `reward=0` | `2` | `600.0s` | `48` | `29,654` | `$0.0157` |
| `extract-moves-from-video` | `dsh` | `opencode-go` | `reused` | TO | `reward=0` | `0` | `600.0s` | `49` | `61,139` | `$0.0271` |
| `feal-differential-cryptanalysis` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `544.3s` | `17` | `60,676` | `$0.0443` |
| `feal-differential-cryptanalysis` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `193.6s` | `14` | `30,692` | `$0.0280` |
| `feal-linear-cryptanalysis` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `223.2s` | `14` | `38,587` | `$0.0221` |
| `feal-linear-cryptanalysis` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `0` | `121.9s` | `11` | `19,083` | `$0.0063` |
| `filter-js-from-html` | `baekji` | `vercel` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `15` | `38,152` | `$0.0355` |
| `filter-js-from-html` | `dsh` | `vercel` | `reused` | FAIL | `reward=0` | `0` | `405.0s` | `23` | `56,095` | `$0.0793` |
| `financial-document-processor` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `245.3s` | `35` | `34,733` | `$0.0144` |
| `financial-document-processor` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `0` | `73.9s` | `18` | `31,977` | `$0.0100` |
| `fix-code-vulnerability` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `148.4s` | `32` | `23,723` | `$0.0154` |
| `fix-code-vulnerability` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `32.2s` | `11` | `25,454` | `$0.0094` |
| `fix-ocaml-gc` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `1` | `450.4s` | `27` | `51,868` | `$0.0298` |
| `fix-ocaml-gc` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `236.0s` | `25` | `58,481` | `$0.0400` |
| `gcode-to-text` | `baekji` | `opencode-go` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `47` | `182,179` | `$0.0814` |
| `gcode-to-text` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `0` | `107.3s` | `19` | `53,515` | `$0.0192` |
| `git-leak-recovery` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `20.2s` | `6` | `4,265` | `$0.0022` |
| `git-leak-recovery` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `16.9s` | `6` | `8,830` | `$0.0033` |
| `git-multibranch` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `144.5s` | `24` | `25,497` | `$0.0129` |
| `git-multibranch` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `0` | `95.6s` | `11` | `25,202` | `$0.0105` |
| `gpt2-codegolf` | `baekji` | `vercel` | `fresh` | TO | `reward=0` | `0` | `602.8s` | `16` | `33,614` | `$0.0329` |
| `gpt2-codegolf` | `dsh` | `vercel` | `reused` | TO | `reward=0` | `0` | `600.0s` | `29` | `122,996` | `$0.1412` |
| `headless-terminal` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `1` | `192.6s` | `22` | `22,491` | `$0.0127` |
| `headless-terminal` | `dsh` | `opencode-go` | `reused` | **PASS** | `reward=1` | `0` | `94.2s` | `13` | `19,755` | `$0.0095` |
| `hf-model-inference` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `6` | `419.8s` | `20` | `22,934` | `$0.0176` |
| `hf-model-inference` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `6` | `216.0s` | `13` | `27,145` | `$0.0147` |
| `install-windows-3.11` | `baekji` | `opencode-go` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `94` | `75,702` | `$0.0412` |
| `install-windows-3.11` | `dsh` | `opencode-go` | `reused` | TO | `reward=0` | `0` | `600.0s` | `51` | `96,089` | `$0.0427` |
| `kv-store-grpc` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `58.6s` | `7` | `5,695` | `$0.0036` |
| `kv-store-grpc` | `dsh` | `vercel` | `reused` | FAIL | `reward=0` | `0` | `30.1s` | `8` | `9,173` | `$0.0039` |
| `largest-eigenval` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `133.7s` | `13` | `13,338` | `$0.0096` |
| `largest-eigenval` | `dsh` | `vercel` | `reused` | FAIL | `reward=0` | `1` | `560.1s` | `31` | `76,345` | `$0.0964` |
| `llm-inference-batching-scheduler` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `538.1s` | `26` | `58,731` | `$0.0468` |
| `llm-inference-batching-scheduler` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `386.4s` | `21` | `83,783` | `$0.0799` |
| `torch-pipeline-parallelism` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `551.9s` | `23` | `42,393` | `$0.0236` |
| `torch-pipeline-parallelism` | `dsh` | `opencode-go` | `reused` | FAIL | `reward=0` | `0` | `192.8s` | `14` | `16,199` | `$0.0150` |
