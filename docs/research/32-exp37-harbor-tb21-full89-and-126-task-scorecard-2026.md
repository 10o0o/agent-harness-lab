# Report 32: 공식 Harbor 0.32.0 순정 Terminal-Bench 2.1 Verified Full-89 (`exp37`) 및 126과제 Harbor-First 통합 성적표

> **작성일:** 2027-01-01 (`baekji 0.0.6` static `x86_64-unknown-linux-musl` vs 공식 Harbor 0.32.0 내장 `deepseek-harness` `@deepseek-ai/dsh@0.4.0-rc.2`)
> **핵심 원장:** `bench/results/exp37-harbor-tb21-full89-baekji-vs-dsh/results.json` (`178`런, 누락 `0`건, 미복구 인프라/429 오류 `0`건)
> **누적 규모:** `1,874` 통제 트라이얼 (기존 `1,694` + `exp35` 멀티모달 `read` 분리 검증 `2` + `exp37` Harbor TB-2.1 Full-89 `178`)

---

## 1. 전환 배경: 커스텀 TB-2.0 브리지에서 공식 Harbor 0.32.0 + TB-2.1 Verified 전수로

직전 `exp34c` (`Terminal-Bench 2.0 Prefix-40`, `600s` 고정 캡) 포렌식에서 세 가지 구조적 한계가 드러났다.

1. **커스텀 러너 및 고정 타임아웃 한계:** TB-2.0 `task.toml`은 과제별로 `600s`–`3600s` 차등 타임아웃(`caffe-cifar-10` `1200s`, `extract-moves-from-video` `1800s`, `compile-compcert` `2400s`, `train-fasttext` `3600s`)을 규정하지만, 구 자체 러너는 일괄 `600s` 캡을 적용했다.
2. **외부 제3자 재현성 방어:** 커스텀 러너가 아닌 공식 `Harbor 0.32.0` (`harbor run`) CLI와 공식 내장 `deepseek-harness` 어댑터를 그대로 사용해 "커스텀 러너 편향" 반론을 원천 차단할 필요가 있었다.
3. **데이터셋 최신화 및 체리피킹 0%:** TB-2.0 일부 구버전 채점기 문제를 개선한 공식 `terminal-bench/terminal-bench-2-1` (Verified **Full-89** 전수)를 누락·제외 `0`건으로 100% 완주하고, 선행 `exp34a` (`Senior SWE-bench Full-25`, `teleport-fix-scoped-kube-clusters` `dsh` `429` 클린 재실측 병합으로 `74/74` 전수 `HTTP 429 = 0` 확정) 및 `exp34b` (`SWE-bench-Live Core-12`)와 결합해 총 **126과제 (252 봉쇄 런)** Harbor-First 성적표를 봉인했다.

---

## 2. 100% 대칭 실험 설계 및 카나리아 게이트

### 2.1 실행 규격 (Harbor 0.32.0 순정 CLI)

- **데이터셋:** 공식 `-d terminal-bench/terminal-bench-2-1` 전체 **89문항** (알파벳순 9배치 교차 실행: 각 배치에서 `baekji` 직후 `deepseek-harness` 연속 실행).
- **비교군 대칭 조건:**
  - **`baekji 0.0.6`** (동결 정적 `x86_64-unknown-linux-musl` 바이너리, 멀티모달 `read` + `--no-hooks` 포함): `--agent bench.harbor_baekji_agent:BaekjiAgent --model opencode-go/deepseek-v4.1-flash#high --ak version=0.0.6`
  - **`deepseek-harness 0.4.0-rc.2`** (Harbor 0.32.0 공식 내장): `--agent deepseek-harness --model deepseek/deepseek-v4.1-flash --base-url https://opencode.ai/inference/go/openai/v1 --api-key-name OPENCODE_API_KEY --api-format openai_chat_completions --effort high --ak version=0.4.0-rc.2 --ak disable_web_search=true --ak enable_vision=true --ak context_window=250000 --ak max_tokens=65536`
- **공통 Harbor 플래그:** `--cpus auto --memory auto --delete --agent-setup-timeout-multiplier 3.0 --max-retries 3` (`ApiRateLimitError`, `NetworkConnectionError`, `ApiConnectionClosedError`, `ApiInternalServerError` 자동 재시도).
- **메모리 인지형 동시성:** 호스트 24코어 / 가용 RAM 17 GiB 환경에서 기본 `-n 4`를 적용하되, 배치 내 상위 4개 과제의 `task.toml` `memory_mb` 합이 `16,384 MB`를 초과하는 고메모리 배치(`b03`: `18,432 MB`, `b09`: `22,528 MB`)는 양군 동일하게 `-n 2`로 자동 감속했다.

### 2.2 사전 카나리아 게이트 및 공정성 보정 2건

1. **카나리아 검증 (`code-from-image`):** 본 실험 전 양군 1문항 순정 `harbor run`으로 채점(`reward=1.0`), 실제 reasoning 생성(`baekji` 558자 / `dsh` 1,138자), 토큰·캐시 기록, 비전 이미지 읽기(`read` vs `read_image`)를 모두 확인했다.
2. **배치 1 `max_tokens` 대칭 보정 (`16384` -> `65536`):** 배치 1 진행 중 `dsh`에만 `--ak max_tokens=16384`가 걸려 `adaptive-rejection-sampler`와 `circuit-fibsqrt`에서 `reason: max-tokens` 비정상 종료(`exit 1`)가 발생한 것을 포착했다. 즉시 `--ak max_tokens=65536`으로 상향해 양군 출력 토큰 한도를 일치시켰고, `dsh` 역시 배치 1에서 `10/10` (`100%`)을 달성했다.
3. **배치 1 콜드 `npm` 셋업 vs 배치 2–9 읽기 전용 프리워밍 마운트 투명 공개:**
   - **배치 1 (10문항, 콜드 설치):** `baekji`는 정적 단일 바이너리 업로드만으로 총 `2.3s` (`0.23s/과제`), `dsh`는 컨테이너마다 Node 24 + `npm install -g @deepseek-ai/dsh@0.4.0-rc.2`로 총 `1,890.3s` (`189.03s/과제`, 약 3.15분/회)가 소요되었다.
   - **배치 2–9 (79문항, 순정 `--mounts` 읽기 전용 프리워밍):** `dsh`의 컨테이너 내 반복 `npm` 설치 시간만 제거하기 위해, 호스트에 동결한 공식 Node `v24.24.0` + `@deepseek-ai/dsh@0.4.0-rc.2` 번들을 `/opt/harbor-dsh-bundle` (`read_only: true`)로, `node`/`npm` 없이 `dsh` 래퍼 1개만 둔 심을 `/root/.local/node` (`read_only: true`)로 마운트했다. 컨테이너 기본 `PATH` 오염 `0%`를 유지하면서 배치 2–9 `dsh` 셋업 시간을 `20.4s` (`0.26s/과제`)로 단축했고, 에이전트 순수 실행 시간(`agent_execution`)·토큰·비용은 셋업 시간과 완전히 분리 집계했다.

---

## 3. Terminal-Bench 2.1 Verified Full-89 정량 결과 (`exp37`, 178런)

모든 89쌍(`178`런)이 **100% `opencode-go` 단일 프로바이더**, **미복구 인프라/429 오류 `0`건**, **양군 `89/89` 실제 reasoning 활성(`reasoning_chars > 0`)**, **미과금 모델 `0`건**으로 완주되었다.

| 비교군 | 버전 | 통과 (89문항) | 통과율 | 순수 실행 시간 (`agent_execution`) | 셋업 시간 (`b01` / `b02–09`) | 전체 트라이얼 시간 | 평균 피크 컨텍스트 | 총 스텝 | 총 비용 (`price_sheet.json`) | 타임아웃 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| **`baekji`** | `0.0.6` (`musl`) | **`72/89`** | **`80.9%`** | **`26,176.7s`** (**`-16.8%`**) | `22.4s` (`2.3s` / `20.1s`) | `32,466.8s` | **`40,335`** (**`-31.3%`**) | **`1,800`** (**`-18.3%`**) | **`$1.7292`** (**`-32.6%`**) | `4` |
| `dsh` (공식) | `0.4.0-rc.2` | `70/89` | `78.7%` | `31,457.4s` | `1,910.6s` (`1,890.3s` / `20.4s`) | `37,968.8s` | `58,669` | `2,203` | `$2.5644` | `5` |

- **쌍대 분할표 (89쌍):** 공동 통과 `64`, `baekji` 단독 통과 `8`, `dsh` 단독 통과 `6`, 공동 실패 `11` (Exact McNemar 양측 **`p = 0.7905`**, 통계적 동률 우세).
- **`baekji` 단독 통과 (`8`문항):** `db-wal-recovery` (`39.3s` vs `239.7s`), `extract-elf` (`76.0s` vs `202.7s`), `hf-model-inference`, `kv-store-grpc`, `mcmc-sampling-stan` (`431.6s` vs `798.1s`), `raman-fitting` (`445.8s` vs `dsh` `900.0s` TO), `regex-chess`, `sanitize-git-repo`.
- **`dsh` 단독 통과 (`6`문항):** `dna-assembly`, `gcode-to-text`, `large-scale-text-editing`, `openssl-selfsigned-cert`, `pytorch-model-cli`, `query-optimize`.
- **공동 타임아웃/실패 (`11`문항):** `extract-moves-from-video` (`1800s` 양군 TO), `gpt2-codegolf` (`900s` 양군 TO), `make-doom-for-mips` (`900s` 양군 TO), `train-fasttext` (`3600s` 양군 TO), `configure-git-webserver`, `dna-insert`, `filter-js-from-html`, `mteb-retrieve`, `qemu-alpine-ssh`, `qemu-startup`, `torch-pipeline-parallelism`.

### 핵심 해석

1. **TB-2.0 고정 600s 캡 및 주간 Vercel 왜곡 완전 해소:** 직전 `exp34c` (`27/40` vs `29/40`, 시간 `+36.0%`)에서 시간 역전과 실패를 유발했던 주간 Vercel TPS 반감 및 `600s` 강제 캡을 제거하고 공식 `Harbor` + `task.toml` 정식 타임아웃 + 단일 프로바이더(`opencode-go` 100%)로 측정하자, `baekji`는 **`72/89` (`80.9%`) vs `70/89` (`78.7%`)** 로 정확도 동률 우세를 회복했을 뿐 아니라 **순수 실행 시간 `-16.8%`, 평균 피크 컨텍스트 `-31.3%`, 총 스텝 `-18.3%`, 총 비용 `-32.6%`** 로 전 효율 축에서 일관되게 앞섰다.
2. **비전·중량 빌드 과제 해소:** `caffe-cifar-10`과 `compile-compcert`, `code-from-image` 모두 양군이 깔끔하게 통과했다. 다만 `gcode-to-text`는 `baekji 0.0.6`이 멀티모달 `read`를 지원함에도 해당 단일 런에서는 텍스트 파싱 오차로 실패(`183.3s`, `dsh` PASS `298.7s`)해 그대로 원장에 기록했다.

---

## 4. 통합 126과제 (252 봉쇄 런) 성적표 및 데이터셋 위계

`exp34a` (`Senior SWE-bench Full-25`)에서 기존 `dsh` 유일 429 중단 1건(`teleport-fix-scoped-kube-clusters`)을 `opencode-go` 단독 직렬 클린 재실측(`720.0s`, `91`st, `7/9` tests, `429 = 0`, `$0.1160`)으로 교체 병합해 **전체 252런 `HTTP 429 = 0`건**을 확정했다.

| 데이터셋 위계 | 스위트 (버전) | 쌍대 과제 (런) | `baekji` 통과 | 공식 `dsh` 통과 | McNemar `p` | 순수 실행 시간 Δ | 평균 피크 Δ | 총 비용 Δ | 프로바이더 일치 |
| :--- | :--- | :---: | :---: | :---: | :---: | ---: | ---: | ---: | :---: |
| **제1 메인 (Verified)** | **Terminal-Bench 2.1 Verified Full-89** (Harbor 0.32.0, `baekji` 0.0.6) | 89 (178) | **72/89 (80.9%)** | 70/89 (78.7%) | 0.7905 | **-16.8%** | **-31.3%** | **-32.6%** | 89/89 (100%) |
| **핵심 리포지토리 (Verified)** | **Senior SWE-bench Full-25** (`baekji` 0.0.4, 429=0 확정) | 25 (50) | **11/25 (44.0%)** | 9/25 (36.0%) | 0.6250 | +11.3% | **-15.0%** | **-40.6%** | 25/25 (100%) |
| **인간 검수 핵심 합계** | **Verified Core 114** (TB-2.1 89 + Senior SWE 25) | **114 (228)** | **83/114 (72.8%)** | **79/114 (69.3%)** | **0.4807** | **-8.2%** | **-24.0%** | **-37.0%** | **114/114 (100%)** |
| **보조 오염 방지 점검** | SWE-bench-Live Core-12 (`baekji` 0.0.4, Automated / Unverified) | 12 (24) | 6/12 (50.0%) | 5/12 (41.7%) | 1.0000 | +15.9% | -11.8% | -53.6%* | 8/12 (66.7%) |
| **전체 통합 합계** | **All 126 Tasks (252 Sealed Runs)** | **126 (252)** | **89/126 (70.6%)** | **84/126 (66.7%)** | **0.3593** | **-7.4%** | **-23.2%** | **-38.3%** | 122/126 (96.8%) |

*`SWE-bench-Live Core-12`는 인간 검수를 거치지 않은 월간 자동 수집 PR 스트림(Unverified automated post-cutoff PR stream)이며 4문항에서 Vercel 일시 전송 오류로 `baekji`가 `opencode-go`로 폴백되었다. 체리피킹 오해를 피하기 위해 원장과 표 행을 그대로 보존하되, 메인 홍보 수치는 100% 프로바이더 일치·인간 검수 기반인 `TB-2.1 Verified Full-89` 및 `Verified Core 114`를 기준으로 제시한다.*

---

## 5. Harbor-First 아키텍처 전환 요약

외부 L2 공개 벤치마크 실행 표준이 공식 `Harbor 0.32.0`으로 통합됨에 따라 저장소 역할을 명확히 분리했다.

- **`bench/` 전면 현역 도구:** `harbor_baekji_agent.py` (공식 Harbor 어댑터), `run_harbor_tb21_full89.py` (TB-2.1 Full-89 교차 러너), `run_footprint_bench.py` (호스트 네이티브 4자 체급·1턴 고정 비용), `run_l1_micro_eval.py` (50초 `bwrap` L1 스모크), `ab.py` (환경 진단 및 선언형 CLI), `generate_oss_charts.py` (SVG 차트 생성기).
- **`bench/archive/` 보존 이관:** 구형 자체 L2 일괄 러너(`run_overnight_fullsplit.py`, `run_stage2_gpt62_ab.py`, `run_l3_multiturn_eval.py`)를 과거 일회성 실험 스크립트와 함께 `bench/archive/`로 이관해 재현 근거와 단위 테스트를 100% 보존했다.
