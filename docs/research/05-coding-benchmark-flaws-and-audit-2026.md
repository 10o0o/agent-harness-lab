# 05. 2026 코딩 에이전트 벤치마크 결함 감사 및 실측 포렌식 (`SWE-bench Verified` · `Pro` · `Terminal-Bench`)

- **작성 일자:** `2026-12-28`
- **관련 실측 원장:** [3대 고난도 벤치 6구성 리포트](../../bench/results/HARD_BENCHMARKS_LADDER_20261228.md), [Extreme Hard 하이브리드 원장](../../bench/results/hard-swebench-hybrid-gpt-neon-6tasks-20261228/results.json), [Pro HARD-51 하이브리드 원장](../../bench/results/hard-swebench-pro-hybrid-gpt-neon-6tasks-20261228/results.json), [초저가 Flash·하네스 종합 리포트](../../bench/results/FLASH_AND_HARNESS_CAMPAIGN_20261227.md)

---

## 1. 문서 목적

`SWE-bench Verified Extreme Hard` 6과제 대조 실험에서 프론티어 단독 6구성(`Helium Low/Med/High`, `Neon Low/Med/XHigh`)과 우리 `OpenCode Thin Harness` + `Gemini Neon (High)` 검수 조합까지 **총 42트라이얼 중 단 2건(`Neon Low`의 `sphinx-7590`, `pylint-4551`)만 통과**하고, 최상위 추론 모델인 `Neon (XHigh)`(`$32.38`)과 우리 하이브리드 하네스(`$19.16`) 모두 `0/6`을 기록했다.

이 결과가 모델·하네스의 실력 부족인지, 아니면 **벤치마크 데이터셋과 채점 설계 자체의 구조적 결함** 때문인지 업계 공식 감사(OpenAI 2026.02 / 2026.07)와 우리 실측 포렌식을 대조해 정리하고, 향후 벤치마크 선정·해석 규약을 고정한다.

---

## 2. `SWE-bench Verified`의 4대 구조적 결함과 2026년 2월 공식 은퇴

`SWE-bench Verified`(Princeton + OpenAI, 500개 Python GitHub 이슈)는 2024–2025년 코딩 에이전트 업계의 사실상 표준 지표였으나, **2026년 2월 OpenAI가 고난도 138문항 정밀 감사 보고서를 공개하며 "더 이상 프론티어 코딩 모델 평가 기준으로 사용하지 않겠다"고 공식 은퇴를 선언**했다.

### 2-1. 난이도 분포 왜곡 (500개 중 `91%`가 1시간 미만 단기 문항)

| 인간 해결 추정 난이도 | 문항 수 | 비중 | 성격 |
| :--- | ---: | ---: | :--- |
| `< 15분` | 194 | `38.8%` | 단순 1–2줄 조건문·단언 수정 |
| `15분 – 1시간` | 261 | `52.2%` | 소규모 국소 로직 수정 |
| `1 – 4시간` | 42 | `8.4%` | 다중 파일 로직·리팩터링 |
| `> 4시간` | **3** | **`0.6%`** | 대규모 아키텍처·다중 클래스 변경 |

공식 리더보드 최상위권이 `80–96%`로 포화(saturation)된 주된 이유는 전체의 `91.0%`(455문항)가 `< 1시간` 단기 문제이기 때문이다. 우리가 추출한 `Extreme Hard` 6과제는 전체 500개 중 **`> 4시간` 전량 3개 + `1 – 4시간` 대형 3개**로, 결함이 집중된 최상위 9% 구간만 모은 세트다.

### 2-2. OpenAI 공식 감사 결과 (고난도 138문항 중 **`59.4%` 결함**)

1. **과도하게 엄격한 테스트 (`35.5%`, Restrictive Tests):** 문제 설명에 적히지 않은 특정 내부 헬퍼 함수명·클래스 구조·정확한 표현식을 테스트가 하드코딩해, 기능적으로 완벽히 동작하는 대체 풀이를 오답 처리한다.
2. **과도하게 넓은 테스트 (`18.8%`, Broad Tests):** 이슈 설명에 요구하지 않은 추가 동작이나 경계 케이스까지 숨김 테스트에서 검증한다.
3. **데이터 오염 및 암기 (`Contamination / Memorization`):** 공개 GitHub PR 기반이므로 학습 데이터에 원문 커밋이 포함된 모델은 이슈 설명에 없는 내부 심볼명까지 "추론"이 아닌 "암기"로 맞혀 통과한다.
4. **공식 실행 환경과 무실행 정적 패치의 괴리:** 공식 리더보드 에이전트는 Docker 컨테이너 내부에서 `pytest`를 수십 회 반복 실행하며 실패 트레이스를 보고 수정하는 멀티턴 루프다. 반면 호스트 정적 체크아웃(무실행) 조건에서는 기존 테스트 회귀나 환경별 동작 차이를 런타임에 검증할 수 없다.

---

## 3. 우리 `Extreme Hard` 6과제 포렌식 × 외부 감사 1:1 대조

| 과제 (난이도 · 정답 규모) | 7구성 실측 (단독 6 + 하네스 1) | 우리 포렌식 원인 | 벤치마크·환경 결함 분류 |
| :--- | :---: | :--- | :--- |
| **`pylint-dev__pylint-4551`** (`1–4h`, 187줄) | `Neon Low`만 `PASS`, 나머지 6종 `FAIL` | 숨김 테스트(`unittest_pyreverse_writer.py`)가 이슈 미기재 내부 헬퍼(`utils.py`의 `get_annotation`)를 직접 `import` → 대체 정상 구현 시 `pytest` 수집 오류(`rc=2`)로 즉시 탈락 | **OpenAI 2026.02 공식 감사의 대표 불량 박제 사례와 100% 일치** (비명시 내부 심볼 강제) |
| **`sympy__sympy-13878`** (`>4h`, 474줄) | **7구성 전원 `FAIL`** | 12개 연속 확률분포 CDF를 Gauss-Legendre 수치 적분(`오차 <= 4.66e-15`)·미분 전수 검증 통과했으나, 숨김 테스트의 정확한 심볼릭 AST/`Piecewise` 표현 형식 불일치로 `bin/test rc=1` | **과도하게 엄격한 테스트** (수학적 동치 구현 거부) + 대규모 12분포 동시 일치 |
| **`astropy__astropy-13398`** (`1–4h`, 298줄) | **7구성 전원 `FAIL`** | 전 구성이 `0/4 F2P`, `63/68 P2P`로 기존 5건 회귀를 한 번도 실행해 보지 못해 미인지 | **무실행 정적 환경 한계** (라이브 `pytest` 부재 시 기존 좌표계 테스트 회귀 탐지 불가) |
| **`django__django-16263`** (`1–4h`, 227줄) | **7구성 전원 `FAIL`** | 5개 구성(`Helium High`, `Neon Low/Med/XHigh`, 우리 하네스) 전원이 `102/103` 마지막 1건(`sql.count("select") 2 != 1`)에서 동일 탈락; 수정 라운드 `720s` 타임아웃 | **무실행 한계 + 극한 ORM 내부 규약** (정적 `Neon High`가 원인을 정확히 짚었으나 수정 타임아웃) |
| **`pydata__xarray-6992`** (`>4h`, 202줄) | **7구성 전원 `FAIL`** | `945/945 P2P` 유지했으나 `0/12 → 1/12 F2P` — 숨겨진 다중 클래스 내부 인덱스 불변식 리팩터링 미도달 | **초대형 암묵적 아키텍처 계약 + 무실행 한계** |
| **`sphinx-doc__sphinx-7590`** (`>4h`, 232줄) | `Neon Low`만 `PASS`, 나머지 6종 `FAIL` | `Neon Med/XHigh`는 `cfamily.py`까지 과잉 수정해 `24/25` 자멸; 우리 하네스는 `cfamily.py` 무변경에도 숨김 `test_expressions` 1건 불일치 | **과잉 사고 페널티(`Neon Med/XHigh`) + 숨김 파서 계약** |

> **핵심 교훈:** `SWE-bench Verified Extreme Hard`에서 `Gemini Neon (High/XHigh)` 정적 검수에 총비용의 `63.0%`(`$12.08` / `$19.16`)를 투입하고도 구제(`rescued`) `0건`에 그친 이유는 검수자 지능 부족이 아니다. **문제 설명에 없는 비공개 함수명(`get_annotation`)·정확 AST 일치·라이브 `pytest` 없는 회귀는 정적 코드 리뷰만으로 원천 돌파가 불가능**하기 때문이다.

---

## 4. 후속 벤치마크(`SWE-bench Pro` · `Terminal-Bench 2.0`) 및 자체 프레임워크에서 발견된 결함

`SWE-bench Verified`의 대안으로 쓰이는 두 최신 벤치마크 역시 맹신할 수 없으며, 아래 결함·주의사항을 반드시 통제해야 한다.

### 4-1. `SWE-bench Pro` (`Scale AI`, V2 / `HARD-51`)

- **장점:** Python·Go·JS·TS 4언어 기업형 다중파일 저장소로 오염 저항성이 높고, 공개 표준 리더보드 통과율도 `50–61%`대로 변별력이 살아 있다. 우리 실측에서도 `Helium Low` `3/6` → `Helium Med` `5/6` → `Helium High` `6/6`으로 모델 체급과 추론 강도가 단조 변별됐다.
- **외부 감사 지적 (OpenAI 2026.07):** 후속 감사에서 `SWE-bench Pro` 원본 역시 **약 `30%` 문항에 스펙 미비·저커버리지 테스트·과도한 엄격성 결함**이 존재한다는 비판이 제기되었고, 이후 `V2 / HARD-51` 정제판 및 비공개 사내 저장소 평가로 보완되는 추세다.
- **No-Harness 단독 대조군 실측 완료 (규약 §5-4의 필요성을 직접 증명):** 동일 `Pro HARD-51` 6과제와 `TB Hard V5` 5과제에 순수 **`DeepSeek v4.1 Flash#high` 네이티브 단독(`vanilla-flash`)** 을 대조 실행한 결과([Pro 원장](../../bench/results/hard-swebench-pro-deepseek-flash-native-6tasks-20261228/results.json), [TB 원장](../../bench/results/hard-tbench-deepseek-flash-native-5tasks-20261228/results.json)), 하네스 없이도 **`Pro HARD-51` `6/6 (100%)` (`$0.2846`, `33.6분`) + `TB Hard V5` `4/5` (`$0.1042`, 유일 실패 `polyglot-rust-c`는 임시 바이너리 미정리) = `10/11 (90.9%)` (`$0.3888`)** 을 달성했다. 대조군 없이는 `Thin Harness`의 `Pro 6/6` (`$8.30` / `$12.24`)을 하네스 덕분으로 오인하는 **귀인 오류(Attribution Error)** 에 빠질 뻔했으며, 실제 순효과는 `+0%p` 리프트에 `29.2배`–`43.0배` 비용 팽창이었다.

### 4-2. `Terminal-Bench 2.0` (`tbench.ai`, Harbor 컨테이너)

- **장점:** 실제 격리 Docker 컨테이너 안에서 명령 실행·빌드·테스트 피드백 루프를 끝까지 수행하는 현존 가장 현실적인 에이전트 벤치마크다(2026년 최신 `v4.0/4.1`까지 진화, 최상위권 `v2.0/2.1` `78–87%`, `v4.0/4.1` `68–71%`).
- **우리 실측에서 직접 발견한 업스트림 결함 — 외부 링크 부패(Link Rot):**
  - `make-mips-interpreter`: 업스트림 `Dockerfile` 24행의 `curl https://distro.ibiblio.org/slitaz/sources/packages/d/doom1.wad > doom.wad`가 `404 Not Found` HTML(341바이트)을 내려받아 오라클 채점이 원천 불가능하다(`Neon XHigh`는 합성 IWAD로 `0.284초` 내 640×400 렌더링 자체 검증까지 완료했으나 업스트림 `doom.wad` 부패로 채점 불가).
  - **조치:** `Terminal-Bench 2.0 Hard` 대조군에서 `make-mips-interpreter`를 명시 제외하고 유효 5과제(`--valid-only`)로 고정 집계한다.
- **벤더 안전 필터 오탐 변수:** `feal-differential-cryptanalysis`(암호학 차분 분석)에서 `Neon (Medium)`만 Gemini 출력 안전 필터 오탐(`content safety filters`, 2회 연속 0토큰 차단)을 겪었다. 우회하지 않고 결측·오탐으로 투명 표기한다.

### 4-3. 자체 벤치마크 하네스 측 결함 포착·수정 이력 (공정성 감사)

벤치마크 자체 결함뿐 아니라 우리 측정기에서 발견된 버그도 전량 수정·재채점했다.

1. **`snapshots.py` untracked 신규 파일 누락:** 신규 모듈을 생성하는 패치(`astropy-13398` 등)가 `git diff`에서 빠지던 결함 → untracked 포함 패치 캡처로 수정(`unittest 18/18 OK`) 및 재채점.
2. **`swebench.py` 공백 절단 파라미터 ID 오파싱:** `psf__requests-5414`에서 공식 데이터셋 파라미터 ID 공백 절단으로 `131 passed, 0 failed`를 `128/130`으로 오판하던 파서 보강.
3. **`pipeline.py` `plan_revise` 상태 파일 경로 불일치:** `delegation_gate.py`의 실제 상태 경로(`repos/*/features/*.json`) 대신 `state.json`을 조회해 설계 수정 단계가 건너뛰어지던 결함 수정.

---

## 5. 향후 벤치마크 선정 · 해석 · 공정성 규약

1. **`SWE-bench Verified`의 `>4h`/`1–4h` 무실행 정적 결과를 모델·하네스 열등성으로 해석하지 않는다.** 고난도 결함률(`59.4%`)과 암기 오염·비공개 심볼 강제가 이미 입증되었으므로 참고용 포렌식 자료로만 보존한다.
2. **표준 평가 3축 고정:**
   - **축 1 (명확 스펙 · 다중파일 구현):** `SWE-bench Pro V2 (HARD-51)` (향후 사내/자체 멀티파일 저장소 확장).
   - **축 2 (실시간 실행 피드백 · 엔지니어링):** `Terminal-Bench 2.0 Hard` 유효 과제(링크 부패 문항 사전 필터링) 및 `v4.0+` 확장.
   - **축 3 (오프라인 저장소 회귀 · 빠르고 오염 없는 A/B):** 자체 `git_history`(400+ 파일 실제 커밋) + `cleanroom`(35파일 숨김 오라클).
3. **실패 1차 포렌식 트리아지 의무화:** `FAIL` 발생 시 모델 탓으로 결론 내리기 전에 먼저 ① `pytest` `rc=2` 수집 오류(비명시 심볼 `import`), ② 컨테이너 외부 URL `404` 링크 부패, ③ 전 구성 동일 실패 패턴(`63/68`, `102/103`)을 점검해 **벤치마크 결함 vs 실행 환경 제약 vs 모델/하네스 결함**을 분리 기록한다.
4. **No-Harness 단독 대조군 의무화 및 스펙 확정형 벤치 `plan` 제외:** 특정 하네스(`GPT` 설계 + `DeepSeek Flash` 워커 등)의 성능 향상을 주장하려면, **동일 워커 모델(`DeepSeek v4.1 Flash`)의 순수 단독(Vanilla) 실행 대조군**과 **동급 예산 단일 상위 모델**을 반드시 나란히 측정한다. 또한 `Pro V2`·`Polyglot`·`Cleanroom`처럼 이미 완성된 스펙이 프롬프트에 포함된 벤치에서는 `plan` 단계를 제외하고 순수 구현 트랙만 대조한다(전체 701트라이얼 전수 재감사: [06-benchmark-portfolio-re-audit-2026.md](06-benchmark-portfolio-re-audit-2026.md)).
