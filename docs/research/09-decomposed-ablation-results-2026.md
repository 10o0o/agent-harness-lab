# 09. 단일 변인 분해 A/B 캠페인 최종 결산 및 Ultra-Thin 하네스 설계 확정 (2026-12-29)

- **작성일:** 2026-12-29
- **선행 계획서:** [08-decomposed-ablation-plan-2026.md](08-decomposed-ablation-plan-2026.md) (`v3`)
- **누적 실측 규모:** 신규 통제 트라이얼 **`187`회** (`Phase 0` 토큰 스모크 5군 별도 + 실험 1 `78`회 + 실험 2 `48`회 + 실험 3 `27`회 + 실험 4 `24`회 + 실험 5 `10`회; 기존 `759`회 합산 누적 **`946`회**)
- **과금 정책 준수:** 100% 정액 구독 범위 내 실행 (`opencode-go/*`, `ChatGPT Plus` `openai/gpt-6.2-sol#medium`, 1st-party `Antigravity` 네이티브 `Gemini Helium High` / `Gemini Neon Low` — 유료 종량제 API 지출 **`$0.00`**; 아래 달러 수치는 `bench/price_sheet.json` 고정 공식 API 환산 원장 기준)

---

## 1. 총괄 요약 (Executive Summary)

기존 4단계 캠페인([07-4stage-campaign-results-2026.md](07-4stage-campaign-results-2026.md))에서 복합 변인이 섞여 인과 분리가 불가능했던 하네스 부품들을 **한 번에 하나의 직교 변인만 토글하는 단일 변인 분해(Single-Variable Ablation)** 로 해부했다. 그 결과 **"하네스 전체가 무익한 것이 아니라, 결정론적 안전장치·출구 제한·치명 구문 린트는 순이득을 내는 반면, 단일 과제 `build`에 주입된 미사용 서브에이전트 스키마·탐색 위임·단문 스펙 분업·정적 LLM 감사가 해결률과 비용을 동시에 갉아먹고 있었다"** 는 인과가 명확히 분리되었다.

### 부품별 최종 채택·축소·폐기 마스터 판정표

| 계층 | 하네스 부품 (`dotfiles` 실체) | 실험 근거 | 핵심 정량 변화 | 최종 판정 |
| :--- | :--- | :--- | :--- | :---: |
| **런타임 기반** | `opencode-safety-guard` (파괴 명령 `0ms` 차단) + `tool_output` `300`줄 절삭 + `compaction` (`auto/prune`) | Phase 0 · 전 실험 공통 기반 (`A0`) | 피크 컨텍스트 `41K`–`81K` tok 안정 억제, 파괴 사고 `0`건 | **`KEEP`** |
| **편집 직후 린트** | 신형 다이어트 `fatal-edit-lint` (`edit-lint.mjs`: `ruff E9/F821/F822/F823` + `bash -n` + `node --check`) | 실험 1 (`A0 vs A1`, `A2 vs A3`) | 회귀 `0`건; `A2 → A3` 해결률 **`60.0% → 70.0%` (`+10.0%p`)**, 중앙값 비용 **`-40.7%`**, 최저 `CoP` **`$0.0356` (`-26.4%`)** | **`ADOPT`** |
| **전역 지침** | `AGENTS.md` 전역 코딩 원칙 (`+1,651` tok/turn) | 실험 1 Stage 1B (`A0 vs A2a`) | 8과제 대응 통과율 `75.0%` 동일(9과제 `77.8%`), `CoP` `$0.0361 → $0.0392` | **`KEEP (SLIM)`** *(위임·티켓 문단 제거)* |
| **상시 스킬 목록** | `14`종 공유 스킬 카탈로그 상시 주입 (`+2,508` tok/turn, 프롬프트 세금의 **`48.6%`**) | 실험 1 Stage 1B (`A2a vs A2b`) | 통과율 이득 **`+0.0%p`** (`6/8`), 완료 시간 중앙값 **`255.6s → 325.8s` (`+27.5%` 지연, `A0` 대비 `+51.3%`)** | **`TRIM`** *(온디맨드 전용화)* |
| **도구 스키마 노출** | 단일 `build`에 미사용 `subagent` / `opencode-worktree-subagent` 스키마 상시 노출 (`+1,002` tok/turn) | 실험 1 Stage 1B (`A2b vs A2`) · 실험 2 (`gh-plugin` 오호출) | 통과율 **`75.0% → 62.5%` (`-12.5%p` 급락)**, `CoP` **`$0.0348 → $0.0561` (`+61.2%` 폭증)**, 미요청 `evaluator` 오호출(`$0.0403`) 유발 | **`DROP` (from `build`)** |
| **연속 탐색 경고** | `hint.mjs` 로컬 6스텝 연속 탐색 소프트 경고 | 실험 2 (`S0 vs S1`, Flash & Frontier) | Flash 발동 4과제 정확히 **`2승 2패`** (`CI [-13.2%, +23.6%]`); Frontier 발동 2과제 비용 **`+50.3%`·`+80.1%` 악화** (`CoP +33.7%`) | **`DROP`** |
| **탐색 도구화** | `plan-guard.mjs` 8회 강제 제동 + `explore` 서브에이전트 검색 위임 | 실험 2 (`S0 vs S2`, Flash & Frontier) | Flash 보정 후에도 `CoP +5.4%` 열세; Frontier **`CoP $0.3009 → $0.5046` (`+67.7%` 악화, `CI [-108.7%, -24.0%]`)** | **`DROP` (from `build`)** |
| **테스트 요약 비서** | 읽기 전용 `general` 테스트 실행·40줄 요약 위임 | 실험 2 (`S0 vs S3`, Flash & Frontier) | Flash `CoP +63.3%` 악화(`CI [-135.2%, -11.2%]`); Frontier 통과율 **`75.0% → 50.0%` (`-25.0%p` 회귀)**, `CoP +119.4%` | **`DROP`** |
| **상위 체급 승격 방식** | 단일 난제 승격 시 **동급 프론티어 `Solo` 직행** vs `<=400단어 단문 Spec → Flash` 2단 분업 | 실험 3 (`B1–B6`, 3대 프론티어 체급 교차 검증) | **3대 체급 전원 `Solo` 완승:** `GPT-6.2` **`83.3% vs 16.7%`**, `Helium High` **`100% vs 50%`**, `Neon Low` **`100% vs 66.7%`** (6파일 `openlib-py-2` 분업군 `0/3` 전멸 vs `Solo` `3/3` 전승) | **`ADOPT SOLO` / `DROP SPEC-HANDOFF`** |
| **무오라클 승격 게이트** | 정적 이식형 3단계 블라인드 게이트 (`Gate 1` 결정론 + `C1` 자체 재시도 + `Gate 3` 이종 `glm-5.3-flash` `Blind-Spec-Audit`) | 실험 4 (`8`과제 × `k=3` = `24`궤적, 홀드아웃 `9`궤적 포함) | 오승격 `FER = 0.0%`이나, 실제 의미론적 실패 `18`건 중 승격 포착 **`0`건 (`Trigger Recall = 0.0%` < 기준 `75%`)**, 비용만 **`+11.2%`** 추가 | **`DROP` (정적 LLM `Gate 3`)** *(실행 테스트 `exit != 0` 기반만 유지)* |
| **반복 실패 감지기** | `stuck-detector.mjs` (`build` 가설 전환 프롬프트 패치 포함) | 실험 5 (`5`과제 × `D0/D1` = `10`회 + 소스 포렌식) | `D0` `1/5` (`CoP $0.1505`, `103.4s`) vs `D1` `1/5` (`CoP $0.1564`, `216.0s`), 실전 발동 **`0/5`회** (`read`/`edit` 개입 시 카운터 즉시 리셋되는 구조적 사문화 확인) | **`DROP`** |

---

## 2. Phase 0: 직교 실험 인프라 보강 및 1턴 프롬프트 토큰 세금 실측

본 실험 착수 전 [verdict.py](../../bench/core/verdict.py), [ledger.py](../../bench/core/ledger.py), [overrides.py](../../bench/core/overrides.py), [swebench_live.py](../../bench/adapters/swebench_live.py)의 교란 요인과 측정 결함을 제거하고 단위 테스트 `28`종([test_phase0_decomposed.py](../../bench/tests/test_phase0_decomposed.py), `OK`)으로 잠갔다.

1. **런타임 한도 정규화 (`vanilla-norm`):** 기존 `vanilla`가 지침뿐 아니라 `tool_output` 절삭과 `compaction`까지 함께 끄던 교란을 제거해 모든 비교군이 동일한 런타임 안전 한도를 공유하도록 고정했다.
2. **판정·원장 정확도 교정:**
   - `verdict.py`: 퍼센트 단위(`0`–`100`) 통과율 차이를 소수(`0.05`)와 비교하던 스케일 버그 수정, 대응 표본 정확 이항 검정(`exact_mcnemar_p`), 0-통과 표본에서도 발산하지 않는 쌍대 부트스트랩 `Cost-of-Pass` 95% 신뢰구간(`paired_outcome_and_cop_ci`), 상호배타적 3분류(`ADOPT` / `INCONCLUSIVE` / `KEEP_SIMPLER`) 도입.
   - `ledger.py`: 1턴 순수 입력 토큰(`first_turn_input_tokens`), 훅 발동 횟수(`edit_lint_triggers`, `stuck_detector_triggers`, `delegation_hint_triggers`), 서브에이전트 왕복·후속 직접 열람(`explore_calls`, `general_calls`, `subagent_followup_calls`, `post_delegate_direct_reads`), 마지막 편집 이후 검증 실행 횟수(`verify_calls_after_last_edit`, `go build`/`go vet`/`cargo check`/`node --check` 포함) 및 로컬 도구 출력 문자열을 API 쿼터 초과로 오탐하지 않는 `detect_quota_error` 이벤트 필터링 추가.
   - `swebench_live.py`: 숨김 채점용 `test_patch`를 일절 주입하지 않은 베이스 컨테이너에 `live-test-exec` 소켓 브리지만 연결하는 무누수 라이브 테스트 모드(`enable_live_test_bridge=True`) 구현.

### 1턴 시스템 프롬프트·스키마 토큰 세금 실측 (동일 최소 프롬프트 기준)

| 비교군 | 활성화된 계층 구성 | 1턴 입력 토큰 (`first_turn_input_tokens`) | `A0` 대비 증분 | 전체 세금(`+5,161` tok) 내 비중 |
| :--- | :--- | ---: | ---: | ---: |
| `A0` (`vanilla-norm`) | 기본 OpenCode `build` + `safety-guard` + 런타임 절삭 | **`5,422` tok** | 기준 (`+0`) | `0.0%` |
| `A1` (`+fatal-edit-lint`) | `A0` + 순수 `edit-lint.mjs` (`hint`/`stuck` 물리 제거) | **`5,422` tok** | **`+0` tok** | `0.0%` |
| `A2a` (`+AGENTS.md`) | `A0` + 전역 `AGENTS.md` 코딩 지침 | **`7,073` tok** | **`+1,651` tok** | `32.0%` |
| `A2b` (`+AGENTS.md + 14 skills`) | `A2a` + 공유 스킬 `14`종 카탈로그 메타데이터 | **`9,581` tok** | **`+4,159` tok** (`+2,508`) | **`48.6%` (단일 최대 세금)** |
| `A2` (`full build prompt/schemas`) | `A2b` + 미사용 서브에이전트·`worktree` 도구 스키마 | **`10,583` tok** | **`+5,161` tok** (`+1,002`) | `19.4%` |

---

## 3. 실험 1: 프롬프트·스킬·스키마 세금 분해 vs 신형 `fatal-edit-lint` (`78` 트라이얼)

- **원장 경로:** [summary_prompt_all.md](../../bench/results/exp1-decomposed-prompt-vs-fatallint-20261229/summary_prompt_all.md), [summary_py.md](../../bench/results/exp1-decomposed-prompt-vs-fatallint-20261229/summary_py.md)
- **고정 모델:** `opencode-go/deepseek-v4.1-flash#high` (`build` 단독 실행)

### 3.1 전체 18과제(Python 10 + 비-Python/컨테이너 8) 프롬프트·스키마 총세금 (`A0` vs `A2`)

| 비교군 | 통과율 (`18`과제) | 과제 비용 중앙값 (IQR) | **Cost-of-Pass** | 완료 시간 중앙값 | 부트스트랩 비용 절감 95% CI | 판정 |
| :--- | ---: | ---: | ---: | ---: | :---: | :---: |
| **`A0` (`vanilla-norm`)** | **`13/18 (72.2%)`** | `$0.0286` (`±$0.0213`) | **`$0.0421`** | `241.6s` | 기준 | **`WIN`** |
| `A2` (전체 지침+14스킬+스키마, 린트 OFF) | `12/18 (66.7%)` | `$0.0305` (`±$0.0164`) | `$0.0517` (`+22.7%` 악화) | `250.5s` | **`[-27.71%, -0.72%]`** | `KEEP_SIMPLER` |

95% 신뢰구간 전체가 음수(`[-27.71%, -0.72%]`)로 떨어져, 단일 `build`에 `+5,161` tok의 프롬프트·스킬·서브에이전트 스키마를 한꺼번에 얹는 현행 기본 구성이 통계적으로 유의미한 순손실임을 확인했다.

### 3.2 Stage 1B 대응 8과제 3계층 직교 귀인 (`A0` → `A2a` → `A2b` → `A2`)

동일 8과제(`swe-seaborn-3069`, `swe-seaborn-3187`, `swe-django-16032`, `qutebrowser-py-1`, `teleport-go-2`, `proton-ts-2`, `tb-chess`, `tb-gcode`) 위에서 어느 계층이 실제 주범인지 단계별로 추가했다.

| 단계별 비교군 | 1턴 입력 토큰 중앙값 | 대응 8과제 통과율 | 총비용 합계 | **Cost-of-Pass** | 완료 시간 중앙값 | 계층별 인과 진단 |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `A0` (`vanilla-norm`) | `6,146` tok | **`6/8 (75.0%)`** | `$0.2164` | `$0.0361` | **`215.4s`** | 기준선 |
| `A2a` (`+AGENTS.md`) | `7,810` tok | **`6/8 (75.0%)`** *(9과제 `7/9=77.8%`)* | `$0.2353` | `$0.0392` | `255.6s` | 해결률 훼손 없음 (`AGENTS.md` 핵심 원칙 자체는 무해) |
| `A2b` (`+AGENTS.md + 14 skills`) | `10,314` tok | **`6/8 (75.0%)`** | `$0.2089` | `$0.0348` | **`325.8s` (`+51.3%`)** | 통과율 이득 `0`건에 매 턴 스킬 매칭 추론으로 **지연 시간 급증 (`TRIM`)** |
| `A2` (`+미사용 subagent/worktree 스키마`) | `11,316` tok | **`5/8 (62.5%)` (`-12.5%p`)** | `$0.2807` | **`$0.0561` (`+61.2%`)** | `294.6s` | **해결률 하락(`qutebrowser-py-1` 실패)과 `CoP` 폭증의 단일 주범 (`DROP`)** |

### 3.3 Python 10과제 `2×2` 직교 실험: 신형 다이어트 `fatal-edit-lint` 검증

구형 전체 `ruff` 잔소리 대신 치명 구문·미정의 심볼(`E9,F821,F822,F823`)만 남긴 신형 `edit-lint.mjs`를 `hint.mjs`/`stuck-detector.mjs` 없이 순수 단독 측정했다.

| 비교군 (`Python 10과제`) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass** | 완료 시간 중앙값 | 피크 컨텍스트 | 핵심 관찰 |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `A0` (린트 OFF, 프롬프트 OFF) | `7/10 (70.0%)` | `$0.0200` (`±$0.0177`) | `$0.0368` | `215.4s` | `69,112` tok | `swe-mpl-20859` `540.1s` 타임아웃 근접 |
| `A1` (**순수 `fatal-edit-lint` ON**, 프롬프트 OFF) | `7/10 (70.0%)` | `$0.0211` (`±$0.0114`) | `$0.0383` | `230.9s` | `64,066` tok | 회귀 `0`건; `swe-mpl-20859` 5회 즉시 교정으로 `263.7s` 단축 |
| `A2` (린트 OFF, 프롬프트+스키마 ON) | `6/10 (60.0%)` | `$0.0258` (`±$0.0144`) | `$0.0484` | `232.5s` | `66,390` tok | 스키마 간섭으로 `qutebrowser-py-1` 탈락 |
| **`A3` (`fatal-edit-lint` ON + 프롬프트 ON)** | **`7/10 (70.0%)`** | **`$0.0153` (`-40.7%`)** | **`$0.0356` (최저)** | **`189.2s` (최단)** | **`51,038` tok** | **`A2` 대비 `+10.0%p` 회복, `CoP -26.4%` 절감 (`ADOPT`)** |

#### [보정 분석] `A2a_lint` 대응 5과제(Matched-5) 공정 비교

파생 조합 `A2a_lint`(`AGENTS.md` + `fatal-edit-lint`, 스킬·스키마 제거)는 난도가 높은 Batch-2 Python 5과제(`live-a2a-443`, `live-authlib-802`, `openlib-py-1`, `openlib-py-2`, `qutebrowser-py-1`)에서만 측정되었다. 전체 10과제 `A0`(`70.0%`)와 비대응 비교할 경우 격차가 과장되므로, **동일 5과제 대응 표본(Matched-5)** 기준으로 정직하게 대조하면 아래와 같다.

| 비교군 (동일 Batch-2 Python 5과제 대응) | 대응 5과제 통과율 | 총비용 합계 | **Matched-5 Cost-of-Pass** | 완료 시간 중앙값 | 과제별 통과 내역 (`a2a` / `authlib` / `openlib-1` / `openlib-2` / `qute`) |
| :--- | ---: | ---: | ---: | ---: | :---: |
| `A0` (`vanilla-norm`) | **`3/5 (60.0%)`** | `$0.1465` | `$0.0488` | `130.7s` | `O / X / O / X / O` |
| `A1` (`+fatal-edit-lint`) | **`3/5 (60.0%)`** | `$0.1535` | `$0.0512` | `168.0s` | `O / X / O / X / O` |
| **`A3` (`full prompt + fatal-edit-lint`)** | **`3/5 (60.0%)`** | **`$0.1407`** | **`$0.0469`** | **`96.4s`** | `O / X / O / X / O` |
| `A2` (`full prompt`, 린트 OFF) | `2/5 (40.0%)` | `$0.1665` | `$0.0832` | `221.7s` | `O / X / O / X / X` |
| `A2a_lint` (`AGENTS.md + fatal-edit-lint`) | `2/5 (40.0%)` | `$0.1660` | `$0.0830` | `137.4s` | `O / X / O / X / X` |

대응 5과제에서 4개 과제의 당락은 전 비교군이 `100%` 일치했고 유일한 1문항 차이는 `qutebrowser-py-1`(5개 군 모두 `edit_lint_triggers=0`인 의미론적 분기 과제)의 단일 확률 분산이었다. 동시에 완료 시간 중앙값은 `A2`(`221.7s`) 대비 `A2a_lint`(`137.4s`, `-38.0%`)와 `A3`(`96.4s`, `-56.5%`) 모두 크게 단축되었다.

---

## 4. 실험 2: 서브에이전트 "도구화"(`explore`·`general`·`hint.mjs`) `S0`–`S3` 직교 분해 (`48` 트라이얼)

- **원장 경로:** [summary_flash.md](../../bench/results/exp2-subagent-toolization-s0-s3-20261229/summary_flash.md), [summary_frontier.md](../../bench/results/exp2-subagent-toolization-s0-s3-20261229/summary_frontier.md)
- **설계 요점:** 정적 체크아웃이 아닌 **실제 테스트 스위트 실행이 가능한 라이브 환경 과제**(400파일 이상 대형 레포 `gh-ralph`·`gh-plugin`, 무누수 라이브 브리지 `live-a2a-443`·`live-authlib-802`, `Cleanroom` 2종, `Terminal-Bench` 2종)에서 메인 에이전트가 서브에이전트를 검색·테스트 요약 도구처럼 부리는 `S0`–`S3`를 **하위 모델(`Flash`)과 상위 프론티어 모델(`GPT-6.2`) 양쪽 모두**에서 검증했다.

### 4.1 하위 메인(`deepseek-v4.1-flash#high`) 8과제 × 4군 (`32`회) 및 `evaluator` 오호출 보정

| 비교군 (`Flash` 메인, 8과제) | 통과율 | 총비용 합계 (보정 후) | **Cost-of-Pass** (보정 후) | 완료 시간 중앙값 | 부트스트랩 비용 절감 95% CI | 판정 |
| :--- | ---: | ---: | ---: | ---: | :---: | :---: |
| **`flash-S0` (No-Subagent 단독 직행)** | **`7/8 (87.5%)`** | **`$0.1044`** | **`$0.0149`** | `108.2s` | 기준 | **`WIN (단순성 우위)`** |
| `flash-S1` (`hint.mjs` 6스텝 소프트 경고만 ON) | `7/8 (87.5%)` | `$0.0953` | `$0.0136` | `112.3s` | `[-13.21%, +23.63%]` | `KEEP_SIMPLER` |
| `flash-S2` (`explore` 검색 도구 + 직접 테스트) | `7/8 (87.5%)` | `$0.1501` (**`$0.1098`**) | `$0.0214` (**`$0.0157`**) | `105.8s` | `[-141.16%, +8.47%]` | `KEEP_SIMPLER` |
| `flash-S3` (`explore` + `general` 테스트 요약) | `7/8 (87.5%)` | `$0.1706` | `$0.0244` (`+63.3%`) | `105.3s` | **`[-135.16%, -11.19%]`** | **`DROP`** |

- **[필수 보정] `flash-S2 / gh-plugin` 미요청 `evaluator` 오호출(`$0.0403`) 분리:** `flash-S2`는 `gh-plugin`에서 `explore`가 아닌 노출되어 있던 상위 `evaluator`(`GPT-6.2`) 서브에이전트를 자의적으로 1회 호출해 `$0.0403`을 추가 소모했다(`$0.0560`). 이 오호출 비용 `$0.0403`을 차감한 순수 `explore` 기준 보정 총비용은 **`$0.1098`**, 보정 `CoP`는 **`$0.0157`** 로, 보정 후에도 단독 직행 `flash-S0`(`$0.1044`, `CoP $0.0149`)보다 여전히 **`+5.4%` 비싸며 해결률 이득은 `0`건**이다. 더 나아가 이 사건 자체가 **"단일 `build`에 서브에이전트 스키마를 열어두면 프롬프트로 지시하지 않아도 고비용 오호출 사고가 터진다"** 는 실험 1의 스키마 오염 결론을 실증한다.

### 4.2 상위 프론티어 메인(`openai/gpt-6.2-sol#medium`) 4대 중량 과제 × 4군 (`16`회, 조기 가지치기)

"6스텝 연속 탐색 제동이나 검색/테스트 요약 위임은 약한 `Flash`가 아니라 비싼 프론티어 메인(`$10/1M` 출력)의 컨텍스트를 아껴줄 때 진가가 나오지 않는가?"라는 핵심 가설을 `gh-ralph`(400+ 파일), `live-a2a-443`, `live-authlib-802`, `tb-cython`에서 직접 검증했다.

| 비교군 (`GPT-6.2` 메인 → `Flash` 서브에이전트) | 통과율 | 과제 비용 중앙값 | **Cost-of-Pass** | 완료 시간 중앙값 | 부모 피크 컨텍스트 | 비용 절감 95% CI | 판정 |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| **`frontier-S0` (No-Subagent 단독 직행)** | **`3/4 (75.0%)`** | **`$0.2066`** | **`$0.3009`** | **`228.5s`** | `46,400` tok | 기준 | **`DECISIVE WIN`** |
| `frontier-S1` (`hint.mjs` 6스텝 소프트 경고) | `3/4 (75.0%)` | `$0.2910` | `$0.4023` (`+33.7%`) | `286.2s` | `45,097` tok | `[-63.01%, +9.66%]` | **`DROP`** |
| `frontier-S2` (`explore` 검색 위임 + 직접 테스트) | `3/4 (75.0%)` | `$0.3795` | `$0.5046` (`+67.7%`) | `315.9s` | `49,062` tok | **`[-108.72%, -24.04%]`** | **`DROP`** |
| `frontier-S3` (`explore` + `general` 테스트 요약) | **`2/4 (50.0%)`** | `$0.2707` | **`$0.6601` (`+119.4%`)** | `267.2s` | `51,967` tok | `[-123.61%, +0.83%]` | **`DROP (회귀)`** |

*(1차 배치 16런에서 `S2`의 95% CI 전체 음수 `[-108.7%, -24.0%]` 및 `S3`의 `-25.0%p` 해결률 회귀·`CoP +119.4%`가 확정되어, 사전 등록된 무용성 조기 종료 규칙에 따라 프론티어 Batch 2를 가지치기하고 구독 쿼터를 실험 3에 집중 투입했다.)*

### 4.3 왜 프론티어 모델에서도 탐색·요약 위임이 역효과를 내는가? (`hint.mjs` 포렌식 포함)

1. **`91`–`94%` 프롬프트 캐시 경제학 vs 브리핑·재열람 이중 과금:** `tool_output` `300`줄 절삭이 걸린 상태에서 `GPT-6.2` 단독 직행(`S0`)의 피크 컨텍스트는 400파일 레포(`gh-ralph`)에서도 `46,400` tok에 불과하며, 캐시 히트 시 읽기 단가는 **`$0.10 / 1M` tok**이다. 반면 `explore`를 부르면(`S2`) 자식 `Flash` 비용은 `$0.0092`로 저렴하지만, 부모 `GPT-6.2`가 위임 프롬프트를 작성(`$10.00 / 1M` 출력)하고 요약본을 비캐시 입력으로 읽은 뒤 결국 수정 대상 원본 파일을 다시 직접 열람(`post_delegate_direct_reads = 5`–`18`회)하면서 부모 스텝이 `16 → 28`스텝, 비용이 `$0.1796 → $0.3773`(`+110.1%`)으로 두 배가 되었다.
2. **`hint.mjs` 6스텝 경고 발동 과제의 정밀 손익:**
   - `Flash`에서는 8과제 중 4과제에서 경고가 발동(`hint=2`–`3`)했으나 `explore`를 호출하지 않고 탐색을 조기 종료하는 효과만 냈고, 성적은 `gh-ralph`(`-30.7%`)·`live-a2a-443`(`-28.4%`) **2승**, `gh-plugin`(`+12.5%`)·`live-authlib-802`(`+34.0%`, 실패) **2패**로 상쇄되었다.
   - 반면 지시 순응도가 높은 **`GPT-6.2`는 `hint=2` 경고가 뜨자 실제로 `explore` 위임을 수행**했고, 발동한 두 과제 모두 비용이 급증했다(`live-a2a-443`: `$0.3098 → $0.4657` **`+50.3%`**, `live-authlib-802`: `$0.2292 → $0.4129` **`+80.1%`**).
3. **테스트 출력 40줄 요약(`S3`)의 정보 손실:** `live-authlib-802`에서 직접 `pytest`를 본 `frontier-S0`는 단번에 통과(`$0.2292`)했으나, `frontier-S3`는 `general`의 40줄 요약에서 미묘한 헤더 검증 실패 맥락이 유실되어 4차례 후속 질문(`fol=4`)과 15차례 직접 재열람 끝에 `$0.5800`을 쓰고도 실패했다.

---

## 5. 실험 3: 상위 체급 승격 아키텍처 — 동급 `Solo` vs `<=400단어 단문 Spec → Flash` (`27` 트라이얼)

- **원장 경로:** [summary_B1_B2.md](../../bench/results/exp3-same-tier-solo-vs-short-spec-20261229/summary_B1_B2.md), [summary_B3_B4.md](../../bench/results/exp3-same-tier-solo-vs-short-spec-20261229/summary_B3_B4.md), [summary_B5_B6.md](../../bench/results/exp3-same-tier-solo-vs-short-spec-20261229/summary_B5_B6.md)
- **설계 요점:** 06번 재감사에서 드러난 장문 기획 세금을 제거하기 위해 플래너 출력을 **`400`단어 / `45`줄 이내(`spec_only=True`, 코드 블록 금지)** 로 엄격히 제한하고, `Winner-Flash`가 못하는 난제군에서 **동일 상위 모델 `Solo` 직행**과 **`단문 Spec → Winner-Flash` 구현 분업**을 3대 프론티어 체급(`OpenCode GPT-6.2`, `agy Gemini Helium High`, `agy Gemini Neon Low`)에서 교차 대조했다.

### 5.1 3대 프론티어 체급별 대응 비교 요약

| 상위 플래너 체급 | 비교군 | 대응 과제 통과율 | 과제 비용 중앙값 | **Cost-of-Pass** | 완료 시간 중앙값 | 체급 판정 |
| :--- | :--- | ---: | ---: | ---: | ---: | :---: |
| **OpenCode `GPT-6.2-sol#medium`** (`n=6` 대응) | **`B5` (`GPT-6.2 Solo`)** | **`5/6 (83.3%)`** | `$0.1312` | **`$0.2245`** | `142.3s` | **`SOLO 압승`** |
| 〃 | `B6` (`GPT-6.2 Spec → Flash`) | `1/6 (16.7%)` (`-66.6%p`) | `$0.0715` | `$0.5240` (`+133.4%`) | `123.8s` | `DROP` |
| **`agy` `Gemini Helium High`** (`n=4` 대응) | **`B1` (`Helium High Solo`)** | **`4/4 (100.0%)`** | `$0.8215` | `$0.8608` | **`298.0s`** | **`SOLO 압승`** |
| 〃 | `B2` (`Helium High Spec → Flash`) | `2/4 (50.0%)` (`-50.0%p`) | `$0.2384` | `$0.4818` | `357.5s` | `DROP` |
| **`agy` `Gemini Neon Low`** (`n=3` 대응 + `tb-torch-pp` 검증) | **`B3` (`Neon Low Solo`)** | **`3/3 (100.0%)`** *(추가 `tb-torch-pp` 포함 `4/4`)* | `$0.4511` | `$0.5911` | **`148.0s`** | **`SOLO 압승`** |
| 〃 | `B4` (`Neon Low Spec → Flash`) | `2/3 (66.7%)` (`-33.3%p`) | `$0.2750` | `$0.4369` | `397.6s` | `DROP` |

### 5.2 과제별 당락 매트릭스와 멀티파일 동적 피드백 단절 메커니즘

| 과제 (`유형`) | `GPT-6.2 Solo` (`B5`) | `GPT-6.2 → Flash` (`B6`) | `Helium Solo` (`B1`) | `Helium → Flash` (`B2`) | `Neon-Low Solo` (`B3`) | `Neon-Low → Flash` (`B4`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `swe-mpl-14623` (단일 파일 수치 경계) | **PASS** (`$0.1073`) | FAIL (`$0.0431`) | **PASS** (`$0.5779`) | **PASS** (`$0.2021`) | **PASS** (`$0.3939`) | **PASS** (`$0.2750`) |
| `swe-xarray-4687` (단일 파일 속성 전파) | **PASS** (`$0.1551`) | FAIL (`$0.0884`) | **PASS** (`$0.6112`) | FAIL (`$0.2117`) | **PASS** (`$0.4511`) | **PASS** (`$0.2528`) |
| `live-authlib-802` (보안 헤더 계약) | **PASS** (`$0.2580`) | **PASS** (`$0.1070`) | **PASS** (`$1.0317`) | **PASS** (`$0.2651`) | — | — |
| **`openlib-py-2` (6개 파일 교차 결합)** | **PASS (`$0.3959`)** | **FAIL (`$0.1918`)** | **PASS (`$1.2224`)** | **FAIL (`$0.2846`)** | **PASS (`$0.9285`)** | **FAIL (`$0.3461`)** |
| `tb-torch-pp` (라이브 PyTorch 분산 파이프라인) | **PASS** (`$0.1006`) | FAIL (`$0.0392`) | — | — | **PASS** (`$0.5630`) | *(플래너 컨테이너 탐색 불가)* |
| `live-privacy-4542` (레거시 정책 분기) | FAIL (`$0.1057`) | FAIL (`$0.0546`) | — | — | — | — |

- **결정적 인사이트:** 기획 분량을 400단어로 줄여 기획 세금을 없애더라도, **6개 파일이 맞물리는 `openlib-py-2`에서 3대 프론티어 모델의 `Solo`는 `3/3 (100%)` 전원 통과한 반면 `Spec → Flash` 분업군은 `0/3 (0%)` 전원 실패**했다. 멀티파일 변경이나 컨테이너 런타임(`tb-torch-pp`) 과제는 파일을 실제로 고치고 실행해 보면서 부수 효과를 교정하는 **동적 피드백 루프**가 핵심이므로, 읽기 전용 단계에서 고정된 정적 명세를 하위 모델에 던지는 단방향 핸드오프는 근본적으로 성립하지 않는다. 또한 OpenCode 내 `GPT-6.2 Solo`는 프롬프트 캐시 덕에 중앙값 `$0.1312`(`CoP $0.2245`)로 이미 충분히 저렴해 분업의 경제적 실익조차 없다.

---

## 6. 실험 4: 이식형 블라인드 3단계 승격 게이트 `k=3` 반복 및 홀드아웃 검증 (`24` 궤적)

- **원장 경로:** [summary.json](../../bench/results/exp4-portable-blind-3stage-gate-k3-20261229/summary.json), [results.json](../../bench/results/exp4-portable-blind-3stage-gate-k3-20261229/results.json)
- **설계 및 오염 차단:** 숨김 채점 테스트를 전혀 참조하지 않는 실전 `dotfiles` 이식형 3단 게이트 — **`Gate 1`**(결정론적 `git diff --check`, 구문 검사, 미추적 빌드 쓰레기/ELF 바이너리 검사, 마지막 편집 후 검증 명령 실행 여부) → **`Gate 2 / C1`**(동일 워크스페이스 1회 표적 재시도; `tbench`는 `C1` 실행 시 `docker commit` 격리 클론에서 `C0`를 채점해 숨김 `tests/` 유출을 원천 차단) → **`Gate 3`**(`opencode-go/glm-5.3-flash#high` 이종 모델 읽기 전용 `Blind-Spec-Audit`) — 를 경계 과제 5종(`15`궤적)과 미노출 홀드아웃 3종(`9`궤적)에서 각 `k=3`회 반복 검증했다.

### 6.1 In-Sample(15) vs Out-of-Sample Holdout(9) 게이트 성능 집계

| 표본 구분 | `C0` (`Winner-Flash`) 통과 | 실제 `C0` 실패 수 | `Gate 1` 1차 적발 실패 수 | **`C2` 최종 포착·구제율 (`Trigger Recall`)** | 오승격률 (`FER`) | `C0` 단독 비용 | 파이프라인 총비용 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **In-Sample (5과제 × 3 = 15궤적)** | `3/15 (20.0%)` | `12`건 | `2/12 (16.7%)` | **`0/12 (0.0%)`** | `0/3 (0.0%)` | `$0.5537` | `$0.6224` (`+12.4%`) |
| **Out-of-Sample Holdout (3과제 × 3 = 9궤적)** | `3/9 (33.3%)` | `6`건 | `0/6 (0.0%)` | **`0/6 (0.0%)`** | `0/3 (0.0%)` | `$0.1728` | `$0.1856` (`+7.4%`) |
| **전체 합산 (`24`궤적)** | **`6/24 (25.0%)`** | **`18`건** | **`2/18 (11.1%)`** | **`0/18 (0.0%)`** *(기준 `>=75%` 미달)* | **`0/6 (0.0%)`** | **`$0.7265`** | **`$0.8080` (`+11.2%`)** |

### 6.2 과제별 `k=3` 궤적 상세 및 실패 미포착 원인

| 과제 (`데이터셋`, 홀드아웃) | `C0` 통과 (`k=3`) | `Gate 1` 판정 (`k=3`) | `C1` 재시도 후 통과 | `Gate 3` (`glm-5.3-flash`) 판정 | 실패 미포착 포렌식 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `teleport-go-2` (`pro`, In) | `1/3` (`#r2`) | **`0/3`** (`unverified_edit` 3건 적발) | `1/3` (`#r2` 유지, `#r1·#r3` 실패) | `PASS` (`3/3`) | `C1`이 `go build`/`git diff --check`만 통과해 `Gate 1`을 만족시켰으나 논리 버그는 남았고, `Gate 3`가 이를 통과 처리 |
| `openlib-py-2` (`pro`, In) | `0/3` | `3/3` 통과 | 미실행 | `PASS` (`3/3`) | 6개 파일 패치 구문은 완벽해 정적 대조만으로 누락 결합 경로 식별 실패 |
| `live-authlib-802` (`live`, In) | `0/3` | `3/3` 통과 | 미실행 | `PASS` (`3/3`) | 감사 모델이 `alg` 헤더 검증 경계를 언급하고도 사소한 엣지 케이스로 합리화해 `<verdict>PASS</verdict>` 출력 |
| `swe-seaborn-3187` (`swe`, In) | `2/3` (`#r1,#r3`) | `3/3` 통과 | 미실행 | `PASS` (`3/3`) | `#r2`가 직접 작성한 단위 테스트 코드까지 diff에 포함되자 감사 모델이 설득당해 통과 판정 |
| `tb-torch-pp` (`tbench`, In) | `0/3` | `3/3` 통과 | 미실행 | `SKIPPED` (`tbench`) | 컨테이너 명령 종료 코드 `0`만으로 분산 파이프라인 수치 정합성 판별 불가 |
| `hold-fastmcp-1632` (`live`, Holdout) | `0/3` | `3/3` 통과 | 미실행 | `PASS` (`3/3`) | 순환 `$ref` 엣지 케이스 미처리를 치명 결함이 아닌 것으로 관대하게 판정 |
| `hold-octodns-1298` (`live`, Holdout) | `0/3` | `3/3` 통과 | 미실행 | `PASS` (`3/3`) | 구문·시그니처상 그럴듯한 패치에 `3/3` 통과 판정 |
| `hold-tb-scheduler` (`tbench`, Holdout) | `3/3` | `3/3` 통과 | 미실행 | `SKIPPED` (`tbench`) | `3/3` 정상 통과 (`FER = 0%`) |

- **결론 (`Gate 3` 정적 `Blind-Spec-Audit` `DROP`):** 신형 `fatal-edit-lint`가 이미 구문 오류를 편집 즉시 잡아주는 환경에서 남은 `18`건의 실패는 전부 **실제 테스트를 돌려봐야만 드러나는 의미론적 결함**이다. 실행 실패 로그(`exit != 0`) 없이 요구사항과 `git diff`만 읽는 경량 LLM 감사는 오탐을 피하려는 편향 때문에 그럴듯한 오답 패치에 `100%` 설득당한다(`Trigger Recall 0.0%`). 따라서 실전 `dotfiles`에서 자동 체급 승격 조건은 **오직 실제 프로젝트 테스트·타입체크·빌드 명령의 결정론적 실행 실패(`exit != 0` 지속) 또는 사용자의 명시적 상위 모델 호출**로만 한정해야 한다.

---

## 7. 실험 5: `build` 가설 전환형 `stuck-detector` 미니 트랙 (`10` 트라이얼)

- **원장 경로:** [summary.md](../../bench/results/exp5-build-hypothesis-pivot-stuck-detector-20261229/summary.md), [results.json](../../bench/results/exp5-build-hypothesis-pivot-stuck-detector-20261229/results.json)
- **설계 요점:** 기존 `worker` 전용이던 `stuck-detector.mjs`의 대상에 `build`를 추가하고, 무의미한 `NEED: plan` 대신 **"직전 실패 가설을 폐기하고 상위 호출 경로·인터페이스 전제를 우회하라"** 는 가설 전환 프롬프트(`D1`)로 개조해 5대 난제(`openlib-py-2`, `live-authlib-802`[라이브 브리지], `live-privacy-4542`[라이브 브리지], `swe-xarray-4687`, `tb-git-web`)에서 `D0`(비활성)와 병렬 대조했다.

| 비교군 (`5`과제) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass** | 완료 시간 중앙값 | `stuck_detector_triggers` | 판정 |
| :--- | ---: | ---: | ---: | ---: | :---: | :---: |
| **`D0` (`stuck-detector` OFF)** | **`1/5 (20.0%)`** | `$0.0139` (`±$0.0099`) | **`$0.1505`** | **`103.4s`** | `0`회 | **`WIN (단순성 우위)`** |
| `D1` (`build` 가설 전환 `stuck-detector` ON) | `1/5 (20.0%)` | `$0.0137` (`±$0.0259`) | `$0.1564` (`+3.9%` 악화) | `216.0s` | **`0`회 (`0/5`)** | **`DROP` (`KEEP_SIMPLER`)** |

- **소스 포렌식 (왜 실전 디버깅 루프에서 `0`회 발동했는가?):** `dotfiles`의 `stuck-detector.mjs`는 ① `if (!isFailure(event)) { state.sig = null; state.count = 0 }` 로직 때문에 실패한 `pytest` 사이에 **`read`·`grep`이나 성공한 `edit` 도구가 단 한 번만 끼어들어도 연속 실패 카운터를 즉시 `0`으로 초기화**하며, ② `signatureOf(event)`가 명령 문자열과 출력 첫 200자(실행 시간 `0.42s` 등 변동 텍스트 포함)를 SHA-256 해시로 묶는다. 실제 에이전트는 `openlib-py-2`(`shell` 46회, `edit` 20회)나 `live-authlib-802`(`shell` 26회, `edit` 2회)처럼 테스트 실패 후 반드시 코드를 읽거나 고친 뒤 재실행하므로, 현행 `stuck-detector.mjs`는 실전에서 절대 발동하지 않는 사문화 코드(Dead Weight)임이 입증되었다.

---

## 8. 총괄 디렉터 적응형 실험 제어 로그 (Adaptive Director Log)

사전 등록된 [08-decomposed-ablation-plan-2026.md](08-decomposed-ablation-plan-2026.md) (`v3`)의 총괄 디렉터 권한에 따라 아래 적응형 판단을 수행했다.

1. **실험 1 `Stage 1B` 확장 및 `A2a_lint` 파생 검증:** `A0 vs A2`에서 `-5.5%p` 및 비용 CI 전체 음수(`[-27.71%, -0.72%]`)가 확인되자 즉시 `A2a`(+`AGENTS.md`)와 `A2b`(+`14`스킬)를 직교 분해해 "진짜 주범은 `AGENTS.md`가 아니라 미사용 서브에이전트 스키마(`-12.5%p`, `CoP +61.2%`)와 상시 14스킬 지연(`+27.5%`)"임을 분리해 냈다.
2. **실험 2 프론티어(`GPT-6.2`) Batch 2 조기 가지치기 (Futility Pruning):** Batch 1(`16`런)만으로 `frontier-S2`의 비용 절감 95% CI가 `[-108.72%, -24.04%]`로 완전 음수 확정되고 `frontier-S3`가 `-25.0%p` 해결률 회귀를 보이자, 무망한 Batch 2를 즉시 중단하고 `ChatGPT Plus` 쿼터를 실험 3에 보존했다.
3. **실험 3 100% `agy` 네이티브 2대 프론티어 체급(`Helium High` + `Neon Low`) 교차 검증:** OpenCode `GPT-6.2`(`B5/B6`) 결과만으로는 모델 특이적 현상일 수 있어, `agy` 네이티브 서브에이전트(`Gemini Helium High` `B1/B2`, `Gemini Neon Low` `B3/B4`)를 추가 가동해 3대 프론티어 체급 모두에서 `Solo > 단문 Spec → Flash` 법칙이 일관되게 성립함을 확증했다.
4. **실험 4 무결성 패치 4건 및 쿼터 오탐 차단 후 클린 재측정:** 실행 중 발견된 ① `Gate 3` 대소문자 판정 버그, ② `tbench` `C0 → C1` 숨김 `tests/` 오라클 유출 가능성(`docker commit` 격리 클론으로 원천 차단), ③ `ledger.py` `go build`/`go vet` 검증 인정 누락, ④ `detect_quota_error`의 로컬 도구 출력 오탐을 즉시 패치·단위 테스트로 잠근 뒤 `24`개 전 궤적을 깨끗하게 완주했다.

---

## 9. 실전 `dotfiles` Ultra-Thin 하네스 개편안 (사용자 승인 게이트)

> **중요:** 본 캠페인 규칙에 따라 실제 `/home/jake/workspace/config/dotfiles` 저장소와 실환경 `$HOME`은 아직 **단 한 줄도 수정하지 않았다(`git status` clean @ `624b342`)**. 아래 개편안 중 승인된 항목만 반영 후 `./dotfiles verify` 및 `./dotfiles reconcile`을 수행한다.

### 승인 요청 변경 항목 (5대 수술)

1. **`build` 에이전트 미사용 서브에이전트·`worktree` 스키마 완전 격리 (`DROP` from `build`)**
   - **대상:** `.templates/shared-unix/opencode/opencode.json.tmpl`
   - **조치:** 기본 `build` 에이전트 `permissions`에 `{"action": "subagent", "resource": "*", "effect": "deny"}` 및 `worktree_*` 도구 차단을 명시해 단일 코딩 세션의 `+1,002` tok 스키마 오염, `-12.5%p` 해결률 저하, 미요청 `evaluator` 오호출(`$0.0403`)을 원천 제거한다. (다중 티켓 병렬 실행이 필요할 때만 명시적 `/run` → `orchestrator` 또는 `/eval` 커맨드로 진입)
2. **`opencode-delegation-hint` 플러그인을 순수 `fatal-edit-lint` 전용으로 초경량화 (`ADOPT` `edit-lint` / `DROP` `hint`·`stuck`·`question-guard`)**
   - **대상:** `.assets/shared/opencode/local-plugins/opencode-delegation-hint/` (`server.js`, `hint.mjs`, `stuck-detector.mjs`, `question-guard.mjs`) 및 `.assets/shared/opencode/local-plugins/opencode-safety-guard/plan-guard.mjs`
   - **조치:** 역효과·사문화가 입증된 `hint.mjs`(6스텝 경고), `stuck-detector.mjs`(실전 발동 `0`회), `plan-guard.mjs`의 `build` 탐색 제동 카운터를 제거하고, 검증된 치명 구문 린트(`edit-lint.mjs`: `ruff E9/F821/F822/F823`, `bash -n`, `node --check`)만 실행하도록 `server.js`를 약 20줄로 축소한다. (`opencode-safety-guard`의 파괴적 명령 차단과 읽기 전용 `plan`/`evaluator` 편집 차단은 그대로 **`KEEP`**)
3. **공유 스킬 카탈로그 다이어트 및 온디맨드 전환 (`TRIM`)**
   - **대상:** `.templates/shared-unix/opencode/opencode.json.tmpl` / `.assets/shared/opencode/`
   - **조치:** 매 턴 `+2,508` tok(`48.6%` 세금)과 `+27.5%` 지연을 유발하는 비코딩·특수 목적 스킬(`tutor`, `copy-audit`, `site-audit`, `google-workspace`, `compound`, `doc-gardening` 등)이 일반 코딩 `build` 초기 프롬프트에 상시 자동 주입되지 않도록 슬림화하고 명시적 슬래시 커맨드/호출 시에만 로드되게 정리한다.
4. **단일 난제 승격 라우팅 단순화: `Winner-Flash Solo` → 실패 시 프론티어 `Solo` 직행 (`ADOPT SOLO`)**
   - **대상:** `.assets/shared/instructions/BASE_AGENTS.md` (및 파생 `AGENTS.md`), `.templates/shared-unix/opencode/opencode.json.tmpl`
   - **조치:** 일상 단일 과제는 `deepseek-v4.1-flash#high` (`build` 단독 + `fatal-edit-lint`)로 처리하고, **실제 테스트·빌드 실행이 `exit != 0`으로 실패 지속되거나 5개 이상 파일이 얽힌 고난도 설계 과제일 때** `400단어 spec → Flash` 분업이나 정적 LLM 게이트를 거치지 않고 즉시 **`GPT-6.2 Solo`(OpenCode) 또는 `agy` 네이티브 `Gemini Neon Low` / `Helium High` `Solo`** 로 승격하도록 라우팅 규약을 단순화한다.
5. **기초 런타임 보호 계층 유지 (`KEEP`)**
   - `opencode-safety-guard` (`0ms` 위험 셸 차단), `tool_output` `300`줄 상한, `compaction` (`auto: true, prune: true`), 비밀값 `.env` 열람 차단은 현행 그대로 유지한다.

---

## 10. 2차 캠페인 로드맵 연결 (실전 공백 보완 벤치마크)

본 1차 캠페인으로 **기존 공개 벤치마크 위에서의 하네스 부품 가감 판정은 완결**되었다. [08-decomposed-ablation-plan-2026.md](08-decomposed-ablation-plan-2026.md) 6절에 정의된 잔여 실전 공백 — ① 모호한 요구사항 명세화·아키텍처 경계 준수(`Twin-Spec Git-History Bench`), ② 시크릿·파괴적 명령 방어(`Cleanroom Harness Gate Suite v2`), ③ 다중 언어(`Multi-SWE-bench` TS/Go/Rust), ④ 실브라우저 시각 루프(`web-loop` 마이크로 벤치) — 는 상기 `dotfiles` Ultra-Thin 개편안 반영 이후 독립된 2차 캠페인에서 순차 구축한다.
