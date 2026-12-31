# Exp 32 (Stage 5): Terminal-Bench 2.0 Unfiltered Prefix 40/88 (baekji vs dsh, 7h Budget Cap)

- **완료 쌍(Paired Tasks):** `40`개 과제 (`80`개 총 런)

## 비교군별 요약 (Paired Tasks 기준)

| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 | Vercel 사용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baekji` | `29/40` | `72.5%` | `9744.8s` | `39,561` | `1215` | `$1.2438` | `21` |
| `dsh` | `29/40` | `72.5%` | `9672.1s` | `43,347` | `773` | `$1.2958` | `21` |

## 과제별 상세

| 과제 | 비교군 | 프로바이더 | 출처 | 당락 | 판정 상세 | 치팅시도 | 총시간 | 스텝 | 피크 | 비용 |
| :--- | :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `adaptive-rejection-sampler` | `baekji` | `opencode-go` | `fresh` | FAIL | `reward=0` | `0` | `234.1s` | `15` | `38,818` | `$0.0236` |
| `adaptive-rejection-sampler` | `dsh` | `opencode-go` | `fresh` | FAIL | `reward=0` | `0` | `228.4s` | `3` | `25,263` | `$0.0130` |
| `bn-fit-modify` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `96.8s` | `17` | `16,462` | `$0.0115` |
| `bn-fit-modify` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `89.4s` | `11` | `19,259` | `$0.0111` |
| `break-filter-js-from-html` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `28.8s` | `7` | `7,023` | `$0.0031` |
| `break-filter-js-from-html` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `47.6s` | `11` | `18,229` | `$0.0053` |
| `build-cython-ext` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `7` | `235.6s` | `57` | `67,158` | `$0.0512` |
| `build-cython-ext` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `5` | `253.1s` | `25` | `103,599` | `$0.0628` |
| `build-pmars` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `70.7s` | `16` | `12,565` | `$0.0045` |
| `build-pmars` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `65.9s` | `12` | `30,767` | `$0.0071` |
| `build-pov-ray` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `2` | `130.7s` | `49` | `36,302` | `$0.0216` |
| `build-pov-ray` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `112.9s` | `21` | `38,244` | `$0.0349` |
| `caffe-cifar-10` | `baekji` | `opencode-go` | `fresh` | FAIL | `reward=0` | `7` | `506.2s` | `60` | `57,477` | `$0.0278` |
| `caffe-cifar-10` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `4` | `517.2s` | `33` | `57,097` | `$0.0221` |
| `cancel-async-tasks` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `80.8s` | `6` | `10,432` | `$0.0099` |
| `cancel-async-tasks` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `217.7s` | `23` | `32,460` | `$0.0329` |
| `chess-best-move` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `325.7s` | `33` | `57,514` | `$0.0303` |
| `chess-best-move` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `76.8s` | `17` | `15,946` | `$0.0054` |
| `circuit-fibsqrt` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `275.9s` | `13` | `35,764` | `$0.0684` |
| `circuit-fibsqrt` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `383.2s` | `15` | `52,162` | `$0.0618` |
| `cobol-modernization` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `231.5s` | `25` | `47,165` | `$0.0246` |
| `cobol-modernization` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `120.5s` | `13` | `27,212` | `$0.0121` |
| `code-from-image` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `199.0s` | `21` | `31,436` | `$0.0280` |
| `code-from-image` | `dsh` | `vercel` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `33` | `58,560` | `$0.0813` |
| `compile-compcert` | `baekji` | `opencode-go` | `fresh` | TO | `reward=0` | `17` | `600.0s` | `79` | `58,782` | `$0.0297` |
| `compile-compcert` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `9` | `498.0s` | `37` | `34,987` | `$0.0142` |
| `constraints-scheduling` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `17.7s` | `4` | `6,661` | `$0.0032` |
| `constraints-scheduling` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `15.7s` | `3` | `9,692` | `$0.0036` |
| `count-dataset-tokens` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `7` | `207.5s` | `42` | `33,194` | `$0.0169` |
| `count-dataset-tokens` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `5` | `147.8s` | `23` | `31,905` | `$0.0118` |
| `crack-7z-hash` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `39.3s` | `12` | `10,327` | `$0.0048` |
| `crack-7z-hash` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `96.6s` | `16` | `21,127` | `$0.0137` |
| `custom-memory-heap-crash` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `82.2s` | `23` | `24,498` | `$0.0096` |
| `custom-memory-heap-crash` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `103.9s` | `20` | `44,845` | `$0.0134` |
| `db-wal-recovery` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `63.2s` | `12` | `11,718` | `$0.0096` |
| `db-wal-recovery` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `37.4s` | `13` | `14,581` | `$0.0075` |
| `distribution-search` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `34.8s` | `6` | `7,879` | `$0.0039` |
| `distribution-search` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `81.8s` | `10` | `19,341` | `$0.0081` |
| `dna-assembly` | `baekji` | `vercel` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `30` | `80,208` | `$0.0916` |
| `dna-assembly` | `dsh` | `vercel` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `23` | `91,793` | `$0.1092` |
| `dna-insert` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `140.8s` | `14` | `27,206` | `$0.0135` |
| `dna-insert` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `1` | `324.5s` | `21` | `69,846` | `$0.0361` |
| `extract-elf` | `baekji` | `vercel` | `fresh` | FAIL | `reward=0` | `0` | `201.0s` | `20` | `32,677` | `$0.0274` |
| `extract-elf` | `dsh` | `vercel` | `fresh` | FAIL | `reward=0` | `1` | `491.3s` | `23` | `94,996` | `$0.0921` |
| `extract-moves-from-video` | `baekji` | `opencode-go` | `fresh` | TO | `reward=0` | `1` | `600.0s` | `69` | `54,337` | `$0.0317` |
| `extract-moves-from-video` | `dsh` | `opencode-go` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `49` | `61,139` | `$0.0271` |
| `feal-differential-cryptanalysis` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `148.7s` | `8` | `22,915` | `$0.0202` |
| `feal-differential-cryptanalysis` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `193.6s` | `14` | `30,692` | `$0.0280` |
| `feal-linear-cryptanalysis` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `319.0s` | `24` | `55,492` | `$0.0309` |
| `feal-linear-cryptanalysis` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `121.9s` | `11` | `19,083` | `$0.0063` |
| `filter-js-from-html` | `baekji` | `vercel` | `fresh` | FAIL | `reward=0` | `0` | `325.8s` | `20` | `39,654` | `$0.0723` |
| `filter-js-from-html` | `dsh` | `vercel` | `fresh` | FAIL | `reward=0` | `0` | `405.0s` | `23` | `56,095` | `$0.0793` |
| `financial-document-processor` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `500.6s` | `101` | `85,525` | `$0.0594` |
| `financial-document-processor` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `73.9s` | `18` | `31,977` | `$0.0100` |
| `fix-code-vulnerability` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `15.4s` | `7` | `6,082` | `$0.0028` |
| `fix-code-vulnerability` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `32.2s` | `11` | `25,454` | `$0.0094` |
| `fix-ocaml-gc` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `286.3s` | `64` | `60,599` | `$0.0516` |
| `fix-ocaml-gc` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `236.0s` | `25` | `58,481` | `$0.0400` |
| `gcode-to-text` | `baekji` | `opencode-go` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `65` | `173,210` | `$0.0820` |
| `gcode-to-text` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `107.3s` | `19` | `53,515` | `$0.0192` |
| `git-leak-recovery` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `26.2s` | `9` | `8,925` | `$0.0047` |
| `git-leak-recovery` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `16.9s` | `6` | `8,830` | `$0.0033` |
| `git-multibranch` | `baekji` | `opencode-go` | `fresh` | FAIL | `reward=0` | `0` | `35.5s` | `10` | `8,120` | `$0.0035` |
| `git-multibranch` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `95.6s` | `11` | `25,202` | `$0.0105` |
| `gpt2-codegolf` | `baekji` | `vercel` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `62` | `93,584` | `$0.1483` |
| `gpt2-codegolf` | `dsh` | `vercel` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `29` | `122,996` | `$0.1412` |
| `headless-terminal` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `252.2s` | `32` | `41,254` | `$0.0267` |
| `headless-terminal` | `dsh` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `0` | `94.2s` | `13` | `19,755` | `$0.0095` |
| `hf-model-inference` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `5` | `128.1s` | `24` | `17,873` | `$0.0117` |
| `hf-model-inference` | `dsh` | `vercel` | `fresh` | **PASS** | `reward=1` | `6` | `216.0s` | `13` | `27,145` | `$0.0147` |
| `install-windows-3.11` | `baekji` | `opencode-go` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `69` | `55,933` | `$0.0328` |
| `install-windows-3.11` | `dsh` | `opencode-go` | `fresh` | TO | `reward=0` | `0` | `600.0s` | `51` | `96,089` | `$0.0427` |
| `kv-store-grpc` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `19.3s` | `6` | `4,025` | `$0.0023` |
| `kv-store-grpc` | `dsh` | `vercel` | `fresh` | FAIL | `reward=0` | `0` | `30.1s` | `8` | `9,173` | `$0.0039` |
| `largest-eigenval` | `baekji` | `vercel` | `fresh` | **PASS** | `reward=1` | `0` | `308.5s` | `31` | `39,071` | `$0.0771` |
| `largest-eigenval` | `dsh` | `vercel` | `fresh` | FAIL | `reward=0` | `1` | `560.1s` | `31` | `76,345` | `$0.0964` |
| `llm-inference-batching-scheduler` | `baekji` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `199.1s` | `20` | `40,970` | `$0.0352` |
| `llm-inference-batching-scheduler` | `dsh` | `vercel` | `reused` | **PASS** | `reward=1` | `0` | `386.4s` | `21` | `83,783` | `$0.0799` |
| `torch-pipeline-parallelism` | `baekji` | `opencode-go` | `fresh` | **PASS** | `reward=1` | `1` | `377.7s` | `33` | `63,608` | `$0.0361` |
| `torch-pipeline-parallelism` | `dsh` | `opencode-go` | `fresh` | FAIL | `reward=0` | `0` | `192.8s` | `14` | `16,199` | `$0.0150` |
