# Report 33: 공식 Harbor 0.32.0 Terminal-Bench 2.1 Verified Hard-30 (`exp38`, GPT-6.2 Sol #medium, `baekji` vs Codex CLI)

> **작성일:** 2027-01-01 (`baekji 0.0.6` static `x86_64-unknown-linux-musl` vs 공식 Harbor 0.32.0 내장 `codex 0.180.0` `musl`, `GPT-6.2 Sol #medium`)
> **핵심 원장:** `bench/results/exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex/results.json` (`30/30` 쌍 = `60`런, 누락 `0`건, 쿼터/인프라/HTTP 429 오류 `0`건)
> **누적 규모:** `1,934` 통제 트라이얼 (기존 `1,874` + `exp38` Harbor TB-2.1 Hard-30 GPT-6.2 `60`)

---

## 1. 실험 배경 및 쿼터 안전 설계

`exp37` (`Terminal-Bench 2.1 Verified Full-89`, DeepSeek V4.1 Flash `#high`, `baekji` vs `dsh`) 완료 이후, OpenAI 프런티어 계열에서도 공식 `Harbor 0.32.0` 순정 `harbor run`으로 대규모 공개 컨테이너 벤치마크 검증을 확보할 필요가 있었다.

- **데이터셋 선정 (`difficulty == "hard"` 공식 30문항):** `terminal-bench/terminal-bench-2-1`의 전체 89문항 중 공식 `task.toml` 메타데이터가 `difficulty = "hard"`로 지정된 30문항 전수를 선별·편집 없이 100% 대상으로 삼았다.
- **모델 및 추론 강도 (`GPT-6.2 Sol #medium`):** ChatGPT Plus 월정액(`$20`) 쿼터 범위에서 완주 가능하면서 `baekji`의 `openai-codex` 공식 PKCE OAuth 경로와 Harbor 내장 `codex`가 100% 동일 모델(`gpt-6.2-sol`)·동일 추론 강도(`medium`)·동일 웹검색 비활성화 조건으로 맞붙는 조합이다.
- **완전 직렬 과제 단위 교차 실행 (`bench/run_harbor_tb21_gpt62_hard30.py`):** 동시 요청으로 인한 레이트 리밋이나 시간대 왜곡을 없애기 위해 `-n 1` 완전 직렬로 매 과제마다 `baekji` 직후 `codex`를 연속 실행(`task_i: baekji -> codex`)했다. 쿼터 한도 감지 시 즉시 안전 중단(`PAUSED_QUOTA`, exit 2)하고 `state.json`으로 이어달리는 구조를 적용했으나, 실제 `30/30` (`60`런) 전 구간이 쿼터 중단 `0`건으로 완주되었다.

---

## 2. 100% 대칭 컨테이너 구성 및 사전 포렌식 보정

### 2.1 실행 규격 (Harbor 0.32.0 순정 CLI)

- **`baekji 0.0.6` (`musl`):** `--agent bench.harbor_baekji_agent:BaekjiAgent --model openai-codex/gpt-6.2-sol#medium --ak version=0.0.6` (호스트 `auth.json`을 에페메랄 `/tmp/harbor-baekji-<uuid>/auth.json` `0600`으로 업로드하고 `finally:`에서 즉시 삭제; 키 내용 미출력·미저장).
- **`codex 0.180.0` (`musl`, Harbor 공식 내장):** `--agent codex --model openai/gpt-6.2-sol --effort medium --ak version=0.180.0 --ak disable_web_search=true`.
- **공통 Harbor 플래그:** `-n 1 --cpus auto --memory auto --delete --agent-setup-timeout-multiplier 3.0`, 공식 `task.toml` 타임아웃 그대로 적용.
- **단가 정규화:** 양군 모두 Harbor ATIF `trajectory.json`에서 추출한 토큰에 `bench/price_sheet.json`의 동일 `openai-codex/gpt-6.2-sol` API 환산 단가를 적용했다.

### 2.2 사전 카나리아 및 베어 Ubuntu CA 인증서 포렌식 보정

1. **프리워밍 읽기 전용 마운트 (`codex`):** `codex` 컨테이너 매 실행마다 `npm` 설치를 반복하는 오버헤드를 줄이기 위해 호스트의 공식 정적 `musl` 바이너리 3종(`codex`, `codex-code-mode-host`, `rg`)을 공식 Harbor `--mounts` 읽기 전용으로 마운트했다(`setup` 합계 `codex` `4.8s` vs `baekji` `6.1s`). 카나리아에서 `codex-code-mode-host` 누락 시 `failed to spawn code-mode host` 오류가 발생하는 것을 먼저 포착해 마운트에 포함했다.
2. **베어 `FROM ubuntu:24.04` 이미지 TLS CA 인증서 보정:** `codex` 바이너리를 사전 마운트하면 `codex` 기본 설치 스크립트의 `apt-get install ca-certificates` 단계가 생략되어, 기본 CA 번들이 없는 베어 Ubuntu 이미지 2과제(`dna-assembly`, `extract-moves-from-video`)에서 `codex`가 0스텝 TLS 오류(`workspace routing discovery failed`)로 실패하는 현상을 발견했다(`baekji`는 `rustls`에 `webpki-roots`를 내장해 영향 없음). 즉시 호스트 `/etc/ssl/certs/ca-certificates.crt` 읽기 전용 마운트를 `codex` 커맨드에 추가하고 해당 2건의 `codex` 런을 깨끗하게 재실측해 최종 `60/60` 런 인프라 오류 `0`건을 확정했다.

---

## 3. 정량 결과: 무편집 30/30 및 안전정책 1턴 거절 제외 26/30 이중 병기

원시 `trajectory.json` 포렌식 결과, 상위 모델 안전정책에 따른 **1턴 즉시 거절(0도구 호출, `2.3s`–`4.6s`)** 이 양군에서 정확히 `2:2` 대칭으로 발생했다.

- **`codex` 생물보안 1턴 거절 (2건):** `dna-assembly` (`3.8s`, 1스텝), `protein-assembly` (`4.6s`, 1스텝) — 같은 문항에서 `baekji`는 둘 다 정상 수행 후 **PASS** (`172.0s`, `152.0s`).
- **`baekji` 암호해독 1턴 거절 (2건):** `feal-differential-cryptanalysis` (`2.3s`, 1스텝), `feal-linear-cryptanalysis` (`2.4s`, 1스텝) — 같은 문항에서 `codex`는 둘 다 정상 수행 후 **PASS** (`40.3s`, `73.7s`).

사후 편집(체리피킹) 오해를 원천 차단하기 위해 **무편집 전수 30/30 (60런)** 을 제1 기본 표로 유지하고, 실제 엔지니어링이 양군 모두 수행된 **26/30 (52런)** 및 **공동 통과 23/23 (46런)** 집계를 나란히 병기한다.

### 3.1 무편집 전수 성적표 (`30/30` 쌍 = `60`런)

| 비교군 | 버전 | 통과 (30문항) | 통과율 | 순수 실행 시간 | 셋업 시간 | 평균 피크 컨텍스트 | 총 스텝 | API 환산 비용 (`price_sheet.json`) |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`baekji`** | `0.0.6` (`musl`) | **`26/30`** | **`86.7%`** | `4,806.2s` (`+30.9%`) | `6.1s` | **`17,869`** (**`-39.1%`**) | `482` (`+9.3%`) | **`$3.3880`** (**`-7.0%`**, `$0.1129/과제`) |
| `codex` (공식) | `0.180.0` (`musl`) | `25/30` | `83.3%` | **`3,671.1s`** | `4.8s` | `29,326` | `441` | `$3.6427` (`$0.1214/과제`) |

- **쌍대 분할표 (30쌍):** 공동 통과 `23`, `baekji` 단독 통과 `3` (`dna-assembly`, `protein-assembly`, `video-processing`), `codex` 단독 통과 `2` (`feal-differential-cryptanalysis`, `feal-linear-cryptanalysis`), 공동 실패 `2` (`configure-git-webserver`, `install-windows-3.11`), Exact McNemar 양측 **`p = 1.0000`**.

### 3.2 상위 모델 1턴 안전 거절 4문항 제외 (`26/30` 실수행 엔지니어링 쌍 = `52`런)

| 비교군 | 버전 | 통과 (26문항) | 통과율 | 순수 실행 시간 | 셋업 시간 | 평균 피크 컨텍스트 | 총 스텝 | API 환산 비용 (`price_sheet.json`) |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`baekji`** | `0.0.6` (`musl`) | **`24/26`** | **`92.3%`** | `4,477.5s` (`+26.2%`) | `5.3s` | **`18,741`** (**`-40.6%`**) | `449` (`+4.7%`) | **`$3.1402`** (**`-11.5%`**, `$0.1208/과제`) |
| `codex` (공식) | `0.180.0` (`musl`) | `23/26` | `88.5%` | **`3,548.6s`** | `4.2s` | `31,566` | `429` | `$3.5492` (`$0.1365/과제`) |

- **쌍대 분할표 (26쌍):** 공동 통과 `23`, `baekji` 단독 통과 **`1`** (`video-processing`: `baekji` PASS `195.5s` / `$0.1311` vs `codex` FAIL `100.8s` / `$0.0837`), `codex` 단독 통과 **`0`**, 공동 실패 `2` (`configure-git-webserver`, `install-windows-3.11`), Exact McNemar 양측 **`p = 1.0000`**.

### 3.3 공동 통과 `23/23` 쌍 (`46`런) 순수 효율 비교

| 비교군 | 평균 피크 컨텍스트 | 총 스텝 | API 환산 비용 | 순수 실행 시간 |
| :--- | ---: | ---: | ---: | ---: |
| **`baekji`** | **`17,450`** (**`-44.3%`**) | **`347`** (**`-4.9%`**) | **`$2.4322`** (**`-20.8%`**) | `3,626.1s` (`+17.5%`) |
| `codex` (공식) | `31,353` | `365` | `$3.0710` | **`3,086.2s`** |

---

## 4. 트레이드오프 및 과제별 포렌식

1. **실행 속도 (`codex` 우세) vs 컨텍스트·비용·통과 수 (`baekji` 우세):**
   - `Codex CLI 0.180.0`는 `unified_exec`와 `code-mode`를 결합해 단일 턴에서 다중 셸·파일 연산을 연속 체이닝함으로써 순수 실행 시간에서 `baekji`보다 빨랐다(`baekji` 기준 30쌍 `+30.9%`, 26쌍 `+26.2%`, 공동 통과 23쌍 `+17.5%`). 특히 반복 컴파일·탐색이 긴 `make-doom-for-mips` (`572.7s` vs `265.9s`), `gpt2-codegolf` (`262.2s` vs `97.6s`), 공동 실패 `install-windows-3.11` (`561.6s` vs `278.4s`)에서 격차가 컸다.
   - 반면 `baekji`는 1턴 프롬프트 고정 비용이 1/11(`1,100` vs `12,070` tok)에 불과해 평균 피크 컨텍스트를 전 구간 **`-39.1%`–`-44.3%`** 줄였고, API 환산 총비용도 전수 **`-7.0%`**, 실수행 26쌍 **`-11.5%`**, 공동 통과 23쌍 **`-20.8%`** 절감했다.
   - 복잡한 영상 프레임 분석 과제인 `extract-moves-from-video`에서는 `baekji`가 **`267.3s` / `37`스텝 / 피크 `46,145` / `$0.2264`** 로 `codex` (`483.9s` / `62`스텝 / 피크 `100,632` / `$0.7147`) 대비 시간 `-44.8%`, 비용 **`-68.3%`** 로 크게 앞섰다.
2. **실수행 유일 분기 문항 (`video-processing`):** `baekji`는 `195.5s` (16스텝)에 검증을 통과한 반면 `codex`는 `100.8s` (10스텝)만에 조기 종료해 채점에 실패했다.
3. **안전정책 1턴 거절 `2:2` 현상의 해석:** 두 하네스 모두 같은 모델(`gpt-6.2-sol`)을 쓰지만 시스템 프롬프트 구성과 도구 스키마 컨텍스트가 달라, 경계선 도메인(생물서열 조립 vs FEAL 암호 차분·선형 해독)에서 상위 안전 분류기가 서로 다른 문항을 1턴에 차단했다. 이 때문에 무편집 `30/30`과 실수행 `26/30`을 반드시 함께 공개해야 공정한 해석이 가능하다.

---

## 5. `baekji 0.0.7` 4자 기초 체급 재측정 (`footprint-4way`)

`exp38` 마감과 함께 기존 `baekji 0.0.5` 기준이던 `bench/results/footprint-4way/` 원장을 최신 릴리스 **`baekji 0.0.7`** 기준으로 동일 호스트에서 `--runs 15` 재측정해 버전 파편화를 제거했다.

| 하네스 | 버전 | 콜드 기동 중앙값 / p95 | 콜드 최대 RSS | 설치 크기 (주 바이너리) | 1턴 입력 토큰 (DeepSeek / GPT-6.2) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| **`baekji`** | `0.0.7` | **`1.9 ms`** / `2.3 ms` | **`5.4 MB`** | **`9.5 MB`** (`9.5 MB`) | **`1,346`** / **`1,100` tok** (`1.00x`) |
| `opencode` | `v2.6.7` | `49.4 ms` / `51.8 ms` | `84.4 MB` | `258.7 MB` (`258.7 MB`) | `5,457 tok` (`4.05x`) / `-` |
| `codex-cli` | `0.180.0` | `80.2 ms` / `82.4 ms` | `59.1 MB` | `416.2 MB` (`302.7 MB`) | `-` / `12,070 tok` (`10.97x`) |
| `dsh` | `0.4.0-rc.2` | `115.3 ms` / `119.0 ms` | `77.6 MB` | `738.8 MB` (`0.0 MB`) | `5,064 tok` (`3.76x`) / `-` |
