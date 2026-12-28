# 06. 701트라이얼 벤치마크 포트폴리오 전수 재감사 — "스펙 확정형 벤치의 중복 기획 세금"과 살아남은 하네스 부품 (2026-12-28)

- **작성 일자:** `2026-12-28`
- **전수 감사 대상:** [bench/results/](../../bench/README.md) 산하 **전체 54개 결과 디렉터리 · 701트라이얼 · API 환산 누적 `$228.74`**
- **선행 문서:** [04. Thin Harness 90회 실측](04-thin-harness-30-run-benchmark.md), [05. 2026 코딩 벤치마크 결함 감사](05-coding-benchmark-flaws-and-audit-2026.md), [초저가 Flash·하네스 종합 리포트](../../bench/results/FLASH_AND_HARNESS_CAMPAIGN_20261227.md), [3대 고난도 벤치 6구성 리포트](../../bench/results/HARD_BENCHMARKS_LADDER_20261228.md)

---

## 1. 재감사 배경: "이미 기획이 끝난 벤치에 왜 또 기획(`plan`)을 돌렸는가?"

`SWE-bench Pro V2 HARD-51` 6과제에서 `OpenCode Thin Harness`(`GPT-6.3` 설계·조율 + `DeepSeek Flash` 워커)가 `6/6 (100%)`을 달성했을 때, 직후 수행한 **No-Harness `DeepSeek v4.1 Flash#high` 단독(`vanilla-flash`) 대조군**이 하네스 없이도 **`6/6 (100%)`을 단 `$0.2846`(`33.6분`)** 만에 통과하면서 치명적 귀인 오류가 드러났다.

프롬프트 원문(`v2/tasks/*/instruction.md`)을 열어 보니 `SWE-bench Pro V2`는 642과제 중 529개를 "채점 단언 하나하나가 프롬프트 문장에 1:1 대응되도록" 재작성해 수정 파일 경로·메서드 시그니처·인자 순서·예외 타입까지 **완성된 `spec.md` 청사진을 이미 입력으로 제공**하고 있었다. 여기에 `plan`(`$3.84`, `46.3%`)과 `orchestrator` 조율(`$3.43`, `41.3%`)을 또 얹은 것은 **이미 끝난 기획을 비싼 모델에게 다시 베껴 쓰게 한 중복 기획 세금**이었다.

이 문제의식을 기준으로 그동안 실행한 **전체 6대 데이터셋 · 54개 결과 디렉터리 · 701트라이얼(`$228.74`)** 을 ① **스펙 완성도(기획 유무)**, ② **라이브 테스트 피드백 유무**, ③ **No-Harness 단독 대조군 대비 실제 리프트와 `plan`/조율 세금 비중**, ④ **벤치마크 자체 결함·오염** 4축으로 전수 재감사했다.

---

## 2. 6대 데이터셋 전수 재감사 매트릭스 (54개 디렉터리 · 701트라이얼)

| 데이터셋 (누적 규모) | 스펙 완성도 (입력 프롬프트) | 라이브 실행 피드백 | No-Harness 단독 최저선 (`Flash` / 단일 모델) | `plan → orchestrator` 풀 파이프라인 실측 | `plan` 비용 비중 & 배수 | 전수 감사 판정 (기획 단계 포함 여부) |
| :--- | :---: | :---: | :--- | :--- | :---: | :--- |
| **`Cleanroom 35-file`** (`114`트라이얼) | **높음** (구체적 시그니처·계약 제공) | **있음** (`unittest`) | `vanilla-flash`: **`18/18 (100%)`** · `CoP $0.0047` | `thin-harness`: `16/16` · `CoP $0.4784` (`heavy`: `$0.9803`) | **`101.8배`** (`heavy 208.6배`) | **기획 제외 대상.** `heavy→thin` 다이어트(`-47.2%`) 측정엔 유효했으나, 과제 자체는 단독 `Flash` 원샷 통과 구간 |
| **`Aider Polyglot 6-lang`** (`144`트라이얼) | **매우 높음** (Exercism 명세 + 전체 테스트 제공) | **있음** (Docker 6언어) | `vanilla-flash`: `quick` **`6/6`** `$0.0023`, `core` **`18/18`** `$0.0026` | `orchestrator`: `6/6` · `CoP $0.7011`–`$0.7753` (`plan $1.71`) | `plan` **`36.6–40.6%`** · **`305–337배`** | **기획·오케스트레이터 절대 금지.** 6언어 Flash 비교 및 경량 `edit-lint` 꼬리 지연(`-45.7%`) 검증 전용 |
| **`Git-History 400-file`** (`47`트라이얼) | **매우 높음** (이동 경로·`package.json`·템플릿·테스트까지 명시) | **있음** (`unittest`) | `vanilla-flash` / `build-direct`: **`2/2 (100%)`** · `CoP $0.0166–$0.0196` | Flash 파이프라인: `$0.1215` (`explore-on` `1/2`), GPT `eval-on`: **`$1.5968`** | `plan` **`26.7–51.1%`** · **`6.2–81.5배`** | **기획 제외 대상.** 프론티어 직접 작업 시 `explore` 오프로드·`evaluator` Review Scope 오탐 0건 검증엔 유효 |
| **`SWE-bench Pro V2 HARD-51`** (`48`트라이얼) | **매우 높음** (`V2` 재작성으로 파일·메서드·예외 1:1 명시) | **없음** (정적 패치) | **`DeepSeek Flash#high` 단독:** **`6/6 (100%)`** · **`$0.2846`** (`CoP $0.0474`) | `Thin Harness [0,0]`: `6/6` `$8.30` (`[0,1]`: `$12.24`) | `plan` **`46.3%`** (`$3.84`) · **`29.2–43.0배`** | **기획 제외 대상 (최대 귀인 오류 적발).** 순수 구현력(`vanilla-flash` vs 모델·가드) 측정 전용 |
| **`SWE-bench Verified`** (`quick`·`core`·`matplotlib`·`Extreme Hard`, `226+`트라이얼) | **구간별 상이:** `quick`/`core` 중간(원시 이슈), `Extreme Hard` 불량(`59.4%` 결함) | **없음** (정적 패치) | `quick`: `vanilla-flash` `3/4` (`$0.09`), `GPT build` `4/4` (`$1.25`)<br>`matplotlib`: `Flash` **`0/7`** vs **`Helium Low` `$0.12` (35s) `PASS`**<br>`Extreme Hard`: `Neon Low` `2/6`, 나머지 전원 `0/6` | `quick` `plan`: `4/4` `$3.30` (`build` 대비 `2.6배`)<br>`matplotlib`: `[0,0]` `$0.60`, `[1,1]` `$1.19–$1.22`<br>`Extreme Hard`: `0/6` `$5.06` → **`$19.16`** (`Neon eval $12.08`) | `plan` **`24.4–50.7%`** (`Extreme` `eval` `63.0%`) | **3갈래 분리:** ① `core`는 `edit-lint` 순이득(`+10%p`, `-51.1%` 시간) 입증, ② `matplotlib`은 Flash 실패 구제했으나 `Helium Low` 단독(`$0.12`)이 `5–10배` 저렴, ③ `Extreme Hard`는 결함 벤치로 영구 제외 |
| **`Terminal-Bench 2.0`** (`core` 15 + `Hard V5` 5, `122`트라이얼) | **낮음–중간 (유일한 백지 설계형 공개 벤치:** 목표·제약만 제공) | **있음** (Docker `tbench-exec`) | `core`: `vanilla-flash` **`12/15 (80%)`** `$0.25`<br>`Hard V5`: `DeepSeek Flash` **`4/5 (80%)`** `$0.1042` (`polyglot-rust-c` 임시파일 미정리), `Helium Med/High` **`5/5`** | **미실행 (단일 세션만 실행)** | — | **가장 가치 높은 공개 벤치.** 단 `core`에서 `thin-flash-guards`가 `80%→60%` 역효과(`edit-lint` 미개입 셸 퍼즐). `make-mips-interpreter` 404 링크 부패 제외 필수 |

---

## 3. 전수 재감사가 드러낸 4가지 냉정한 진실

### 3-1. "스펙 확정형 4대 벤치"에서 `plan` 단계는 예외 없이 순손실이었다

`Cleanroom`, `Polyglot`, `Git-History`, `SWE-bench Pro V2 HARD-51` 4개 데이터셋은 공통적으로 **프롬프트 안에 이미 정답 스펙·파일·인터페이스가 대부분 들어 있는 입력**이었다. 이 4개 데이터셋에서 `plan → orchestrator` 파이프라인을 돌린 모든 실행을 집계하면 예외 없이 다음 패턴이 반복됐다.

- **`plan` 단건 비용이 파이프라인 전체의 `26.7%–51.1%`** 를 차지했고, `orchestrator` 조율 비용까지 합치면 **`85%–98%`** 가 "이미 주어진 스펙을 재서술하고 분배하는 데" 소모됐다.
- **No-Harness `DeepSeek v4.1 Flash#high` 단독(`vanilla-flash`)은 이 4대 데이터셋을 합산 `32/32` (`Cleanroom 18/18` + `Polyglot 6/6` + `Git-History 2/2` + `Pro HARD-51 6/6`) = `100.0%` 통과**시켰고, 풀 파이프라인의 통과율 리프트는 정확히 **`+0.0%p`**, 비용 팽창은 **`6.2배`–`337배`** 였다.

### 3-2. 701트라이얼 중 유일한 `Flash` 실패 구제 사례(`matplotlib-14623`)도 "상위 단일 모델 1차 에스컬레이션"에 비용 `5–10배`로 밀렸다

`matplotlib__matplotlib-14623`은 단독 `DeepSeek Flash`가 `0/7`로 전멸한 반면 `Thin Harness`가 `100%` 돌파하고 설계 검수(`plan_eval`)가 실제 회귀를 사전 포착한 의미 있는 사례였다. 그러나 후속 Antigravity 4단 사다리 대조에서 **`Helium (Low)` 단독이 단 `$0.1201`(`35초`) 만에 원샷 통과**하면서 더 중요한 실전 순서가 확정됐다.

- **기존(비효율):** `DeepSeek Flash` 실패 → 곧바로 `$0.84–$1.22`짜리 `GPT` 멀티 에이전트 파이프라인 투입
- **교정(파레토 최적):** `DeepSeek Flash` 실패 → **1차 에스컬레이션은 `$0.12–$0.50` 단일 상위 모델(`Helium Medium/High` 또는 모호 이슈 시 `Neon Low`)** → 단일 상위 모델마저 실패하거나 보안·결제·다중 PR 아키텍처 조율이 필요할 때만 멀티 에이전트 파이프라인 투입

### 3-3. 701트라이얼 전수 검증을 뚫고 "진짜 순이득이 증명된 하네스 부품" 3가지

과장 없이 숫자로 살아남은 하네스 부품은 다음 3개뿐이다.

| 살아남은 부품 | 검증 데이터셋 · 표본 | 증명된 순효과 | 적용 금지(역효과) 경계선 |
| :--- | :--- | :--- | :--- |
| **1. 초경량 사후 가드 (`edit-lint` + `stuck-detector`)** | `SWE-bench core` 클린 10과제 · `Polyglot core` 18과제 | `SWE-bench` **`+10%p` (`70%→80%` 보정)** · 시간 **`-51.1%`** · `CoP` 절감; `Polyglot` 꼬리 지연 **`-45.7%`** | 파일 편집이 없는 순수 셸 퍼즐(`Terminal-Bench core` `80%→60%` 하락) — **코드 편집 세션에만 활성** |
| **2. 초대형 저장소 프론티어 `build-hard-brake` (`explore` 오프로드)** | `django` 5,000파일 (`GPT-6.3`) · `pytest` (`plan`) | `django` 시간 **`-28.1%`** (`111.0s → 79.8s`), 비용 동등(`$0.3514` vs `$0.3566`) | 부모까지 저가 Flash인 저장소(`Git-History` 비용 **`+39.7%`** 증가) — **프론티어 부모 한정** |
| **3. `0ms` 불변 안전 가드 + 3단 단일 모델 라우팅 사다리** | 전 701트라이얼 | 안전 차단 지연 `0ms` + **일상·확정 스펙 `DeepSeek Flash#high` → 실패 시 `Helium Med/High` → 모호·설계 `Neon Low`** | `Neon (Medium)`·`Neon (XHigh)` 상시 투입 금지(과잉 사고 페널티 + 비용 `4–79배`) |

### 3-4. 아직 제대로 검증하지 못한 "진짜 빈칸" (향후 벤치 설계 목표)

701트라이얼을 전수 감사해 보니 역설적인 공백이 하나 드러났다: **`plan → orchestrator → evaluator` 풀 파이프라인이 "단일 상위 모델(`DeepSeek Flash#high`, `Helium High`, `Neon Low`)"을 실제로 이기는지 검증할 수 있는 백지 설계형 고난도 벤치셋이 아직 없었다.**

- `Cleanroom`·`Polyglot`·`Git-History`·`Pro HARD-51` → 스펙이 이미 완성되어 `plan`이 불필요.
- `SWE-bench Extreme Hard` → 벤치 결함 `59.4%` + 무실행 정적 환경이라 정적 검수까지 전멸.
- `Terminal-Bench 2.0 Hard V5` → 백지 설계형이지만 5과제 중 4과제를 `DeepSeek Flash` 혼자, 5/5를 `Helium Medium` 혼자 이미 통과해 파이프라인 여지가 적음.

---

## 4. 확정된 벤치마크 운영 · 실전 하네스 라우팅 규약

### 4-1. 벤치마크 측정 규약 (Benchmark Hygiene Rules)

1. **스펙 완성도 태그 의무화 (`spec_level: complete | partial | blank`):**
   - `complete` (`Pro V2`, `Polyglot`, `Cleanroom`, 기존 `Git-History`): **`plan` 단계 실행 금지.** 순수 구현 트랙(`vanilla` vs `edit-lint` 가드 vs 모델별 비교)만 측정한다.
   - `blank` (목표·제약만 주는 백지 기능 개발, `Terminal-Bench 4.0` 난제 중 단독 모델 실패 문항, 자체 비공개 저장소 한 줄 요구사항 과제): 여기서만 `plan` + `explore` + `evaluator`의 리프트를 측정한다.
2. **이중 기준선 의무화:** 모든 멀티 에이전트 파이프라인 실험은 반드시 ① **동일 워커 모델 단독(`DeepSeek v4.1 Flash#high` `vanilla`)**, ② **동급 예산 단일 상위 모델(`Helium Medium/High` 또는 `Neon Low`)** 두 기준선과 나란히 비교한다.

### 4-2. 실전 하네스 라우팅 최종 교정 (파일 수 기준 → 기획 유무 기준)

| 작업 상태 | 진입 경로 | 기본 모델 · 가드 | 에스컬레이션 조건 |
| :--- | :--- | :--- | :--- |
| **명세·티켓·이슈가 구체적임** *(파일이 15–21개여도 동일)* | **`plan` 생략 → `build` 직행** | `DeepSeek v4.1 Flash#high` + `0ms` 가드 + `edit-lint`(코드 편집 시) | 테스트 실패 시 1차 `Helium (Medium/High)` 단독 재시도 |
| **요구사항이 모호·백지 설계 필요** *(한두 문장 요청, 아키텍처 트레이드오프)* | **`/grill → /plan`** 으로 명세 고정 후 **`build` 직행** | 설계 `Neon (Low)` (또는 `GPT-6.2-sol#medium`) → 구현 `DeepSeek Flash#high` | 다중 직교 모듈이 실제로 병렬 분리될 때만 Worktree `/run` |
| **고위험 변경** *(결제·보안·인증·DB 스키마·파괴적 마이그레이션)* | **`/plan` + 이종 `evaluator` 1회** *(라이브 테스트 실행 전제)* | 실행 가능한 테스트·스펙 계약 확보 후 이종 시니어 리뷰어 1회 감사 | 무실행 정적 환경에서 고비용 `Neon High/XHigh` 전수 검수 금지 |
