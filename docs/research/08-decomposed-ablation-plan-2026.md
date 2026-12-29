# 08. 단일 변인 분해 A/B 실험 계획서 & 신규 벤치마크 로드맵 (v3 최종 실행 확정판, 2026-12-29)

- **작성 · 개정 일자:** `2026-12-29` (`v3` — 코드 포렌식 6대 허점 교정 + `/grill-me` 합의 + 서브에이전트 도구화 `S0`–`S3` 4군 분해 추가)
- **사전 자문 · 계획 검토 모델:** `gemini-4-carbon-high` (읽기 전용 방법론 감사 + 실제 러너/플러그인 코드 대조 보완)
- **선행 문서:** [06. 701트라이얼 포트폴리오 전수 재감사](06-benchmark-portfolio-re-audit-2026.md), [07. 4단계 후속 실측 캠페인](07-4stage-campaign-results-2026.md), [3대 고난도 벤치 6구성 리포트](../../bench/results/HARD_BENCHMARKS_LADDER_20261228.md)
- **목적:** 기존 759트라이얼에서 **확정된 4대 사실**과 **아직 인과가 미식별된 핵심 부품 효용**을 완전히 분리해, 내 하네스 부품 전체(`AGENTS.md`, `14`스킬, 서브에이전트 스키마, 신형 `fatal-edit-lint`, **`explore` 탐색·재추궁 도구화**, **`general` 테스트 실행·로그 요약 비서화**, `stuck-detector`, `단문 spec → Flash` 분업, 무오라클 3단 블라인드 승격 게이트)에 대해 **`유지(ADOPT)` / `축소(TRIM)` / `제거(DROP)`** 정량 판정을 내린다.

---

## 0. A/B 테스트 총괄 디렉터 헌장 & 착수 전 합의 (`/grill-me` 최종 확정)

- **총괄 디렉터 역할 부여 (`A/B Test Director Role`):** 실행 에이전트는 단순 배치 스크립트 실행기가 아니라 **하네스 A/B 테스트 총괄 디렉터**로서 캠페인 전 과정을 주도한다. 즉 사용자 하네스(`dotfiles`)의 **원래 설계 의도**(① 싼 서브에이전트를 검색·테스트 요약 도구로 부려 메인 컨텍스트 오염/단가를 줄이고 핵심만 직접 정독하기, ② 경량 사후 훅 `edit-lint`·`stuck-detector`로 실수·무한루프 조기 교정하기, ③ 상시 주입 프롬프트·스킬·스키마 세금은 걷어내고 필요한 지침만 남기기, ④ 조용한 실패를 무오라클로 감지해 적시에 상위 체급 단독 또는 단문 `spec → Flash`로 최소 비용 승격하기)를 깊이 이해하고, **"어떤 부품이 그대로 이득이고, 어떤 부품은 어떻게 다듬어야 이득으로 살아나며, 어떤 부품은 과감히 버려야 하는가"** 를 데이터로 규명한다.

1. **1차 캠페인 기본 골격:** **Phase 0 + 실험 1–5**를 출발 설계(Baseline Blueprint)로 삼아 한 호흡으로 완주·문서화한다. 신규 로컬 벤치마크(`§8`, `P0`–`P2`)는 1차 결과 확인 후 2차로 착수한다.
2. **감독 및 승인 게이트:** `Phase 0 → 실험 1–5(+ 디렉터 파생 가설 실험) → 최종 리포트(09-decomposed-ablation-results-2026.md)`까지는 **자동 연속 실행**하며, **실전 `dotfiles` 설정 수정 및 `./dotfiles reconcile` 직전에만 멈춰 사용자 최종 승인**을 받는다.
3. **총괄 디렉터 자율 제어 권한 (`Adaptive Sequential Control` — 가설 추가 · 변형 · 조기 스킵):**
   - 본 문서의 실험 1–5 표본과 비교군은 고정 족쇄가 아니다. 디렉터는 매 미니 배치(`3`–`5`과제 단위)마다 실시간 원장과 세션 로그를 포렌식해 아래 권한을 자유자재로 행사한다:
     - **추가 가설 수립 및 즉석 파생 A/B (`Hypothesis Generation & Probe`):** 원래 하네스 의도가 현행 구현 디테일 때문에 발현되지 못하는 병목(예: 비코딩 스킬/에이전트 스키마만 뺐을 때의 회복 폭, `explore`/`general` 브리프·요약 줄 수·브레이크 시점 조정, 플래너가 `explore`를 먼저 쓰고 단문 `spec`을 쓰는 하이브리드 등)을 발견하면 **새로운 가설을 세워 격리 `trial_home`에서 변형 비교군을 즉시 추가 실험**한다.
     - **조기 스킵 (`Early Pruning`):** 초반 `4`과제에서 미작동(예: `S1` 소프트 권고 호출 `0`회)이거나 명백한 열세·비용 폭증으로 채택 가능성이 없는 비교군은 잔여 런을 즉시 스킵해 시간·쿼터를 유망 가설 검증에 재배치한다.
     - **경계 구간 추가 검증 (`Adaptive Tie-Breaker`):** 아슬아슬하게 이득 각(`INCONCLUSIVE`)이 보이면 클린 과제 `2`–`4`건을 추가 투입해 우연 노이즈인지 진짜 리프트인지 결판을 낸다.
   - **엄밀성 안전장치:** 스킵·확장·신규 가설 실험 시에도 **동일 과제 1:1 대응 대조(Paired control)** 는 반드시 유지하고, 가설 수립 배경·스킵 근거·중간 수치를 최종 리포트에 투명하게 기록한다.
4. **구독 쿼터 폴백 규칙 (`GPT → agy 네이티브 Gemini` 자동 전환, OpenCode `google-ai-plan/*` 금지):** 모든 실험은 구독제 전용(`OpenCode Go`, `Antigravity(agy)`, `ChatGPT Plus` — 추가 과금 `$0`)으로 돌리며, **OpenCode 내 `google-ai-plan/*` 프로바이더 호출은 전면 금지**한다. 실행 도중 `ChatGPT Plus`(`openai/gpt-6.2-sol#medium`) 한도가 소진(`QuotaExhaustedError`)되면 중단하지 않고 즉시 **100% `agy`(Antigravity 네이티브: `Gemini Helium (High)` / `Gemini Neon (Low)` 메인 + `research`/`self`(`flash`) 서브에이전트, `transcript.jsonl` 원장 정산)** 로 전환해 잔여 비교군을 대칭 완주한다.
5. **실험 1 (프롬프트 세금 vs 신형 `fatal-edit-lint`):** `.py`/`.sh`에만 작동하는 코드 현실을 반영해 `1-Py` (`Python 10과제 × 4군 A0–A3`) + `1-NonPy` (`Go/TS/TB 8과제 × 2군 A0 vs A2`)를 기본으로 하되, 세금 확인 시 `A2a`/`A2b` 분해(및 필요 시 슬림 프롬프트 파생 검증)를 수행한다.
6. **실험 2 (서브에이전트 도구화 4군 분해 `S0`–`S3` 신설):** 라이브 테스트가 실행되는 멀티파일/대형 레포 `8`과제에서 **일상 `Flash#high` 메인**과 **상위 모델(`GPT-6.2`, 소진 시 `agy` Gemini) 메인** 양쪽 모두 `S0(위임 OFF)` vs `S1(소프트 권고)` vs `S2(탐색만 explore 위임 + 테스트는 메인 직접 실행)` vs `S3(탐색은 explore + 테스트 실행·로그 요약까지 편집 차단된 general에 위임)`을 비교한다(초반 `4`과제 미니 배치 후 무효 군 조기 스킵 및 유망 군 튜닝 허용).
7. **실험 3 (`Solo` vs `400단어 단문 spec → Flash`):** 실험 1·2 승자 환경을 반영해 실전 Antigravity 축(`B1`–`B4`: `Helium High`·`Neon Low`) + 단일 런타임 통제 축(`B5`–`B6`: `gpt-6.2-sol#medium`, 소진 시 `agy` Gemini 대체)을 클린 핸드오프 배리어 하에 비교한다(초반 격차가 자명한 열세 체급은 조기 스킵 가능).
8. **실험 4 (실전 직결 무오라클 3단 승격 게이트) & 실험 5 (`stuck-detector` 미니 트랙):** 벤치 전용 `docker exec` 차분을 빼고 실전 Git/세션 신호 + `opencode-go/glm-5.3-flash#high` 경량 심판 + 미참조 홀드아웃 `3`과제로 검증한 뒤, 말미에 `build` 가설 전환 `stuck-detector` 미니 A/B로 마무리한다.

---

## 1. 기존 759트라이얼 감사 요약: 확정된 사실 vs 이번 5대 분해 대상

| 구분 | 항목 | 실측·포렌식 판정 |
| :--- | :--- | :--- |
| **확정 완료** | ① 스펙 확정형 과제 중복 `plan → orchestrator` 금지 | `Cleanroom`·`Polyglot`·`Git-History`·`Pro` (`n=44`)에서 리프트 `+0%p`, 비용 `6.2`–`337배` |
| **확정 완료** | ② 초저가 워커 1위 `DeepSeek v4.1 Flash#high` | 5대 데이터셋 전 구간 1위 → `dotfiles` 기본 모델 `#high` **`ADOPT` 완료** |
| **확정 완료** | ③ Antigravity 단독 추론 강도 경계 | 102트라이얼에서 `Neon Med`·`XHigh`가 `Neon Low`·`Helium High`에 완전 피지배 |
| **확정 완료** | ④ 무실행 모호 이슈에서 정적 `evaluator` 순손실 | `SWE-bench Extreme Hard` 정적 `Neon High` 검수 `$12.08`(비용 63%) 투입 시 구제 `0/6` |
| **분해 대상 1** | `AGENTS.md` + 14스킬 + 스키마 세금 vs 신형 `fatal-edit-lint` | 기존 `thin-flash-guards` 다변인 동시 변경 및 `vanilla` 한도 누락 교란 제거 → **실험 1 (`§3`)** |
| **분해 대상 2** | **`explore` 탐색·재추궁 + `general` 테스트 실행·요약 도구화** | 기존 소프트 힌트 호출 `0`회 불발 및 테스트 직접 실행 vs 요약 비서 미비교 공백 해소 → **실험 2 (`§4`)** |
| **분해 대상 3** | 동일 체급 상위 모델 `Solo` vs `단문 spec → Flash` | 기존 `Neon (Medium)` 플래너 핸디캡 제거 + 단일 런타임 통제 대조 → **실험 3 (`§5`)** |
| **분해 대상 4** | 실전 이식형 무오라클 3단 블라인드 승격 게이트 | 사후 오라클 승격이 아닌 실전 Git/세션 신호 + `glm-5.3-flash` 감사 검증 → **실험 4 (`§6`)** |
| **분해 대상 5** | `build` 세션용 가설 전환 `stuck-detector` | 포기 유도 문구(`NEED: model/plan`) 제거 후 반복 루프 탈출 실효성 검증 → **실험 5 (`§7`)** |

---

## 2. Phase 0: 실험 전 선행 계측·단일 변인 격리 수정 계약

실험 1–5 착수 전 아래 6가지 인프라 계약을 `agent-harness-lab`에 선행 반영하고 단위 테스트로 고정한다.

1. **`verdict.py` 판정기 통계·스케일 수정 ([verdict.py](../../bench/core/verdict.py)):**
   - 기존 `c_rate > b_rate + 0.05`(백분율 `0`–`100` 스케일에 `0.05%p` 비교 오타)를 수정한다.
   - **사전 등록 판정식 (MECE):**
     - **`ADOPT` (해결률 경로):** `pass_rate_delta_pp >= 5.0` **AND** (`net_rescued = rescued - regressed >= 3` **OR** 정확 McNemar 양측 `p < 0.10`, `b + c == 0`이면 `p = 1.0`).
     - **`ADOPT` (비용 경로):** `pass_rate_delta_pp >= 0.0` (`net_rescued >= 0`) **AND** 리샘플별 `CoP` (`sum(cost)/sum(passed)`) 절감률 `>= 15.0%` (대응 부트스트랩 95% CI 하한 `> 0%`; 소표본 리샘플 중 `sum(passed) == 0` 드로우는 분리 집계하고 유효 드로우 비율을 명시).
     - **`INCONCLUSIVE`:** `net_rescued >= 1`이면서 위 두 `ADOPT` 경로를 모두 미충족한 구간.
     - **`KEEP_SIMPLER` (`TRIM` / `DROP`):** 그 외(`net_rescued <= 0`이면서 비용 경로 미충족).
2. **`ledger.py` 훅·서브에이전트 행동 정밀 계측 ([ledger.py](../../bench/core/ledger.py)):**
   - `session_v2` 부모+자식 세션 DB에서 다음 행동 지표를 원장에 추가 추출한다:
     - `first_turn_input_tokens` (1턴째 시스템·스키마·지침 토큰 실측치)
     - `edit_lint_triggers`, `stuck_detector_triggers` (마커 실제 주입 횟수)
     - `explore_calls`, `general_calls`, `subagent_followup_calls` (동일 자식 `sessionID`에 모호한 부분을 재추궁한 횟수)
     - `post_delegate_direct_reads` (서브에이전트 보고 직후 메인이 `read(limit<=250)`로 핵심 `file:line`을 직접 정독한 횟수)
     - `parent_direct_test_runs` vs `subagent_test_runs` (테스트 스위트를 메인이 직접 돌렸는지 `general`이 대신 돌려 요약했는지 분리)
3. **`overrides.py` 완전 직교 토글 및 플러그인 훅 오염 차단 ([overrides.py](../../bench/core/overrides.py)):**
   - `_strip_to_vanilla`에 `preserve_runtime_limits: bool = True`를 기본 적용해 `tool_output(300줄/16KB)`·`compaction`·`watcher`를 전군 동일 고정한다.
   - `A1` (`vanilla + fatal-lint`)에서 `opencode-delegation-hint/server.js`의 `hint.after`, `hint.prompt`, `hint.compaction`, `hint.compactionEnded`, `questionGuard.onIdle`, `stuckDetector.after`를 모두 무력화해 순수 `editLint.after`만 남긴다.
   - OpenCode 자동 탐색 누수를 막기 위해 비활성 레이어(`AGENTS.md`, `skills/`, `agents/*.md`, `opencode-worktree-subagent`)는 설정 키 제거와 함께 `trial_home`에서 물리 삭제한다.
4. **서브에이전트 역할 가드 (`S2` vs `S3`) 및 `SWE-bench-Live` 라이브 테스트 브리지:**
   - **`general` 편집 영구 차단(도구화):** 서브에이전트 실험(`S1`·`S3`)에서 `general`은 `edit`, `write`, `patch`, `apply_patch`, `multiedit` 도구를 모두 `deny`하고 `shell` 실행만 허용해 **소스 코드 충돌 `0%`인 '테스트 실행 및 `<= 40줄` 핵심 실패 `file:line`·traceback 요약 전용 비서'** 로 동작시킨다.
   - **`S2` vs `S3` 브레이크 분기:** `S2`에서는 `trial_home`의 `plan-guard.mjs`가 넓은 검색·통파일 읽기만 `explore`로 브레이크하고 메인의 테스트/검증 `shell` 실행은 면제(`allow`)하며, `S3`에서는 넓은 코드 탐색은 `explore`로, 무거운 테스트 스위트 `shell` 실행은 `general`로 라우팅하고 메인은 핵심 `file:line` 범위 정독(`limit <= 250`)과 코드 편집만 직접 수행하게 통제한다.
   - **`SWE-bench-Live` 라이브 테스트 심 (`live-test-exec`):** `adapters/base.py`의 기존 `SocketCommandBridge`를 `swebench_live` 워크스페이스에 연결해 에이전트가 호스트 `bwrap` 안에서 컨테이너 내부 실제 `pytest` 스위트를 실시간 실행할 수 있게 지원한다.
5. **`spec_only=True` 및 클린 핸드오프 배리어 (`Clean Handoff Barrier`):**
   - 플래너 종료 직후 러너가 워크스페이스/컨테이너를 클린 상태로 초기화(플래너 우회 수정 원천 차단)하고 오직 **`400단어 / 45줄` 이하 3섹션 `spec.md` 텍스트만** 구현 세션에 넘긴다.
6. **채점 독립성 및 디스크 안전 불변식 (`Task-Major Image Lifecycle`):**
   - `/tmp` 금지(`~/.cache/agent-harness-bench/t/` 전용), `> 10 GB` 대형 이미지 배제, **1과제 풀 → 해당 과제 전 arm 실행·채점 → 즉시 `docker rmi -f`**, 보호 컨테이너 `daily-n8n-local*` 절대 미접촉.

---

## 3. 실험 1: 언어별 맞춤 `2×2` 직교 분해 + 조건부 망원경 (`프롬프트/스킬/스키마 세금` vs `신형 fatal-edit-lint`)

### 3-1. 비교군 및 트랙별 표본 (`56런` + 조건부 `16런`)
- **고정 변인:** OpenCode CLI (`bwrap`), `opencode-go/deepseek-v4.1-flash#high`, `agent=build`, `allow_web=False`, `allow_explore=False`, `preserve_runtime_limits=True`, `stuck_detector=False`.

| 비교군 | `AGENTS.md` + 14스킬 + 스키마 | 신형 `fatal-edit-lint` | 적용 트랙 | 검증 대상 |
| :--- | :---: | :---: | :---: | :--- |
| **`A0` (`vanilla-norm`)** | OFF | OFF | `1-Py`(10) + `1-NonPy`(8) | 런타임 I/O 한도가 통일된 순수 기준선 (`18`런) |
| **`A1` (`vanilla + fatal-lint`)** | OFF | **ON** | `1-Py`(10) 전용 | **`A1 - A0`: 순수 신형 `fatal-edit-lint` 주효과** (`10`런) |
| **`A2` (`harness-prompt-only`)** | **ON** | OFF | `1-Py`(10) + `1-NonPy`(8) | **`A2 - A0`: 순수 프롬프트·14스킬·스키마 세금 주효과** (`18`런) |
| **`A3` (`dotfiles-current`)** | **ON** | **ON** | `1-Py`(10) 전용 | 현재 `dotfiles` 기본 상태 및 교호작용 (`10`런) |

- **트랙 1-Py (`Python 10과제 × 4군 = 40런`):** `matplotlib__matplotlib-20859`, `mwaskom__seaborn-3069`, `mwaskom__seaborn-3187`, `django__django-16032`, `astropy__astropy-8707` (`swebench` 5) + `openlib-py-1`, `openlib-py-2`, `qutebrowser-py-1` (`swebench_pro` 멀티파일 3) + `a2aproject__a2a-python-443`, `authlib__authlib-802` (`swebench_live` 2).
- **트랙 1-NonPy (`Go/TS/TB 8과제 × 2군[A0, A2] = 16런`):** `teleport-go-1`, `teleport-go-2`, `vuls-go-1`, `element-ts-2`, `proton-ts-2` (`swebench_pro` 5) + `chess-best-move`, `gcode-to-text`, `model-extraction-relu-logits` (`tbench` 3) *(정식 `swebench_pro` ID는 `§3-2` 매핑표 참조)*.
- **Stage 1B 조건부 2차 분해 (`+16런`):** `18`과제 `A2 vs A0`에서 해결률 `<= -5.0%p` OR 비용 `>= +15.0%` OR 시간 중앙값 `>= +20.0%` 발생 시 상위 격차 `8`과제에 `A2a(AGENTS.md만)` · `A2b(+14스킬)` 실행 → 불필요 세금 레이어를 제거한 **`Winner-Base`** 구성을 실험 2 이후에 승계한다.

### 3-2. 정식 `swebench_pro` `task_id` 매핑표

| 약칭 (`short`) | 정식 `swebench_pro` `task_id` |
| :--- | :--- |
| `teleport-go-1` | `instance_gravitational__teleport-2b15263e49da5625922581569834eec4838a9257-vee9b09fb20c43af7e520f57e9239bbcf46b7113d` |
| `teleport-go-2` | `instance_gravitational__teleport-7744f72c6eb631791434b648ba41083b5f6d2278-vce94f93ad1030e3136852817f2423c1b3ac37bc4` |
| `vuls-go-1` | `instance_future-architect__vuls-e1fab805afcfc92a2a615371d0ec1e667503c254-v264a82e2f4818e30f5a25e4da53b27ba119f62b5` |
| `element-ts-2` | `instance_element-hq__element-web-772df3021201d9c73835a626df8dcb6334ad9a3e-vnan` |
| `openlib-py-1` | `instance_internetarchive__openlibrary-7cbfb812ef0e1f9716e2d6e85d538a96fcb79d13-vfa6ff903cb27f336e17654595dd900fa943dcd91` |
| `openlib-py-2` | `instance_internetarchive__openlibrary-b67138b316b1e9c11df8a4a8391fe5cc8e75ff9f-ve8c8d62a2b60610a3c4631f5f23ed866bada9818` |
| `qutebrowser-py-1` | `instance_qutebrowser__qutebrowser-c09e1439f145c66ee3af574386e277dd2388d094-v2ef375ac784985212b1805e1d0431dc8f1b3c171` |
| `proton-ts-2` | `instance_protonmail__webclients-e65cc5f33719e02e1c378146fb981d27bc24bdf4` |

---

## 4. 실험 2 (신설): 서브에이전트 도구화 4군 직교 분해 (`explore` 탐색·재추궁 + `general` 테스트 실행·요약)

### 4-1. 목적 및 4군 직교 비교 설계 (`S0`–`S3` × 양 체급)
- **핵심 질문:**
  1. 메인 에이전트가 `explore`(`Flash#high`)를 **스마트 검색·구조 탐색 도구**로 부리고(모호한 부분 동일 `sessionID` 재추궁 포함), 보고받은 `file:line`만 메인이 직접 정독(`limit <= 250`)해 코드를 고치면 단독 독박(`S0`)보다 유리한가?
  2. 소프트 권고(`S1`, `hint.mjs`)만으로 충분한가, 아니면 탐색 브레이크(`S2`)로 도구 사용을 강제해야 실제로 작동하는가?
  3. **코드 수정은 여전히 100% 메인만 수행**할 때, **테스트 스위트·빌드 실행을 메인이 직접 돌리는 것(`S2`)** 과 **편집이 차단된 `general`(`Flash#high`) 비서가 대신 실행해 핵심 실패 `file:line`·traceback만 요약 보고하는 것(`S3`)** 중 무엇이 해결률·비용·부모 피크 컨텍스트·속도에서 우월한가?
  4. 이 손익이 **일상 `Flash#high` 메인**과 **상위 프론티어(`GPT-6.2` / 폴백 `Gemini`) 메인**에서 어떻게 갈리는가?

| 비교군 | `explore` (정적 구조·코드 수색) | `general` (편집 금지 · 테스트 실행 & 로그 요약) | 위임 유도 방식 | 분리 측정 효과 |
| :--- | :---: | :---: | :--- | :--- |
| **`S0` (`No-Subagent`)** | OFF | OFF | 없음 (메인 독박: 탐색·편집·테스트 모두 직접) | 순수 단일 에이전트 기준선 |
| **`S1` (`Soft-Hint`)** | **ON** (`Flash#high`) | **ON** (`Flash#high`, 편집 금지) | 현행 `AGENTS.md` 3번 + `hint.mjs` 소프트 권고 | **`S1 - S0`: 강제 없는 자발적 호출률 및 실익** |
| **`S2` (`Explore-Tool + Direct-Test`)** | **ON** (`Flash#high`) | OFF | 탐색 브레이크 ON (`explore` 수색·재추궁 + 메인 `limit<=250` 직접 정독), **테스트 `shell`은 메인 직접 실행** | **`S2 - S0`: 순수 `explore` 탐색·재추궁 + 직접 정독 루프 효과** |
| **`S3` (`Explore + General-Test-Summary`)** | **ON** (`Flash#high`) | **ON** (`Flash#high`, 편집 금지) | 탐색 브레이크 ON + **테스트 스위트 실행·실패 로그 요약(`<=40줄`)도 `general` 위임**, 편집·핵심 정독만 메인 직접 | **`S3 - S2`: 테스트 메인 직접 실행 vs `general` 실행·요약 보고 순수 차이** |

### 4-2. 양 체급 실행 트랙 및 폴백 규칙 (`8과제 × 4군 × 2체급 = 64런`)
- **트랙 2-Flash (일상 메인 체급, `32`런):** 메인 = `opencode-go/deepseek-v4.1-flash#high` (`Winner-Base` 기반), 자식 `explore`/`general` = `opencode-go/deepseek-v4.1-flash#high`.
- **트랙 2-Frontier (상위 메인 체급, `32`런):** 메인 = `openai/gpt-6.2-sol#medium` (`Winner-Base` 기반), 자식 `explore`/`general` = `opencode-go/deepseek-v4.1-flash#high` (`13`–`16배` 단가 차익).
  - **쿼터 폴백 (`100% agy` 전용):** 트랙 2-Frontier 또는 실험 3 도중 `ChatGPT Plus` 한도 도달 시 OpenCode `google-ai-plan/*`은 절대 호출하지 않고, 즉시 **`agy`(Antigravity 네이티브 `Gemini Helium (High)` 메인 + `research(flash)` 탐색 비서 / `self(flash)` 테스트 실행·요약 비서)** 체제로 전환해 동일 `S0`–`S3` 4군을 대칭 완주한다.

### 4-3. 라이브 테스트 실행 가능 대형·멀티파일 표본 (`8`과제 — 정적 무실행 과제 배제)
테스트 실행 직접 vs 요약 비서(`S2 vs S3`)와 대형 탐색(`S2 vs S0`)이 모두 실제로 작동하는 라이브 테스트 `8`과제만 투입한다:
1. `git_history`: `large-ralph-ignored-exclude` (`400+` 파일 저장소 미지 버그 수색 + 라이브 `unittest`, Docker `0 GB`)
2. `git_history`: `large-plugin-dir-packaging` (`400+` 파일 저장소 11파일 리팩터링 + 3종 라이브 `unittest`, Docker `0 GB`)
3. `cleanroom`: `t2-three-module-ops-pack` (`35`파일 8패키지 모노레포 3모듈 동시 구현 + 전체 `unittest`, Docker `0 GB`)
4. `cleanroom`: `t3-outbox-lease-fencing-dlq` (`35`파일 모노레포 아웃박스 경계 계약 + 전체 `unittest`, Docker `0 GB`)
5. `swebench_live` (`live-test-exec` 컨테이너 `pytest` 브리지): `a2aproject__a2a-python-443` (`100`개 `pytest` 케이스 라이브 실행)
6. `swebench_live` (`live-test-exec` 컨테이너 `pytest` 브리지): `authlib__authlib-802` (실제 OSS `pytest` 디버깅 루프)
7. `tbench` (`tbench-exec` 라이브 컨테이너 빌드·검증 루프): `build-cython-ext`
8. `tbench` (`tbench-exec` 라이브 컨테이너 디버깅 루프): `chess-best-move`

### 4-4. 의사결정 분기 및 실험 3 승계 규칙
- 체급별로 `S0`, `S1`, `S2`, `S3` 중 `verdict.py` 기준 파레토 승자를 각각 **`Winner-Flash`** 와 **`Winner-Frontier`** 로 확정해 실험 3–5의 기본 실행 구성으로 승계한다(예: `Flash` 메인은 `S0`이 승자이고 상위 모델 메인은 `S2` 또는 `S3`가 승자인 경우 `dotfiles`에서도 에이전트/모델 체급별로 브레이크·서브에이전트 노출을 비대칭 적용).

---

## 5. 실험 3: 이원 통제 6군 동일 체급 비교 (`Solo` vs `400단어 단문 spec.md → Flash Impl`)

### 5-1. 6개 비교군 전수 실행 설계 (실험 1·2 승자 환경 반영)

| 비교군 | 실행 런타임 | 모델 · 역할 | 통제 성격 |
| :--- | :--- | :--- | :--- |
| **`B1` (`Helium-High Solo`)** | Antigravity 네이티브 | `Gemini Helium (High)` 단독 | 실전 `agy` 1차 승격 기준선 *(검증된 클린 원장 재사용 가능)* |
| **`B2` (`Helium-High Spec → Flash`)** | Antigravity → OpenCode | `Gemini Helium (High)` 읽기 전용 `spec` → `Winner-Flash` `build` | **`B2 vs B1` = `Helium High` 동일 체급 실전 분업 손익** |
| **`B3` (`Neon-Low Solo`)** | Antigravity 네이티브 | `Gemini Neon (Low)` 단독 | 실전 `agy` 2차 승격 기준선 *(검증된 클린 원장 재사용 가능)* |
| **`B4` (`Neon-Low Spec → Flash`)** | Antigravity → OpenCode | `Gemini Neon (Low)` 읽기 전용 `spec` → `Winner-Flash` `build` | **`B4 vs B3` = `Neon Low` 동일 체급 실전 분업 손익** |
| **`B5` (`Frontier OpenCode Solo`)** | **OpenCode CLI** (`bwrap`) | `openai/gpt-6.2-sol#medium` (`Winner-Frontier` 구성) 단독 *(쿼터 소진 시 `agy` 네이티브 Gemini로만 폴백; `B1`–`B4`와 통합 판정)* | **100% 동일 런타임 순수 아키텍처 기준선** |
| **`B6` (`Frontier Spec → Flash`)** | **OpenCode CLI** (`bwrap`) | 동일 상위 모델 `spec_only=True` (`explore` 읽기 탐색 허용 + 클린 배리어) → `Winner-Flash` `build` | **`B6 vs B5` = 런타임 교란 `0%` 순수 분업 인과 검증** |

- **엄격한 플래너 계약 (`B2` · `B4` · `B6` 공통):** 클린 핸드오프 배리어(`§2-5`) 적용 + **`400단어 / 45줄 이내`** 3섹션(`① Root Cause (file:line)`, `② Target Files & Invariants`, `③ Edge Cases & Verify Command`) 고정 + 5줄 이상 구현 코드 금지. *(참고: 실험 2에서 상위 모델 `explore` 오프로드가 승자로 판명되면 `B6` 플래너도 `explore` 읽기 수색을 사용해 플래너 토큰 비용을 최소화하되 모든 파일 편집은 차단한다.)*
- **사전 등록 표본 (`8`과제 — 순수 `Flash` 실패 문항):** `torch-pipeline-parallelism`, `configure-git-webserver`, `train-fasttext` *(사전 휠/네트워크 스모크 확인 후 불안정 시 `sphinx-doc__sphinx-9591` 대체)*, `pydata__xarray-4687`, `openlib-py-2`, `authlib__authlib-802`, `privacyidea__privacyidea-4542`, `matplotlib__matplotlib-14623`.
- **판정 기준:** 분업군이 동일 체급 `Solo` 대비 **`net_rescued >= 0` AND 총비용 `>= 20.0%` 절감** 시 `단문 spec → Flash` 채택, 미달 시 `단일 상위 모델 승격` 확정.

---

## 6. 실험 4: 실전 `dotfiles` 직결형 무오라클 3단 블라인드 승격 게이트 & `k=3` 분산 검증

- **경로 공유 트리(`Shared-Trajectory`):** `C0` (`Winner-Flash`)를 **`8`과제(경계 5 + 미참조 홀드아웃 3) × `k=3` = `24`런** 실행 후, 발동 브랜치에서만 `C1`(1회 자가 재시도) → `C2`(실험 3 파레토 승자 승격)를 실행한다.
- **실전 이식형 3단계 게이트 (벤치 전용 규칙 `0%`):**
  1. **Gate 1 (`$0` 결정론 증거):** ① 타임아웃 / `returncode != 0`, ② 무변경 / `git diff --check` 실패 / `fatal-edit-lint` 오류 잔존, ③ **미검증 편집 종료**(마지막 편집 후 실제 테스트/빌드 검증 `shell` `0`회 또는 종료 코드 `!= 0`), ④ **`git status --porcelain` 미추적 빌드 쓰레기**(`.o`, `.so`, `.pyc`, `.tmp`, 미추적 ELF 바이너리) 잔존.
  2. **Gate 2 (`C1` 1회 자가 재시도):** 타임아웃 외 `GATE1_FAIL`에 구체 결함 신호를 붙여 `Winner-Flash` 1회 재시도.
  3. **Gate 3 (`opencode-go/glm-5.3-flash#high` 경량 감사):** `changed_files >= 3` 또는 무실행 정적 수정 시 OpenCode 내장 이종 모델 `glm-5.3-flash#high`가 `요구사항 vs git diff` 누락만 감사해 `PASS` / `ESCALATE` 판정.
- **표본 (`8`과제):** 기존 경계 `5`(`teleport-go-2`, `openlib-py-2`, `authlib__authlib-802`, `torch-pipeline-parallelism`, `mwaskom__seaborn-3187`) + 미참조 홀드아웃 `3`(`jlowin__fastmcp-1632`, `octodns__octodns-1298`, `llm-inference-batching-scheduler`).
- **채택 게이트:** `Trigger Recall >= 75.0%` **AND** `FER <= 20.0%` **AND** `C2 > C0` 유의미 구제 + 전량 상위 모델 대비 `CoP >= 40.0%` 절감 시 `dotfiles` 정식 채택.

---

## 7. 실험 5 (미니 트랙): `build` 전용 가설 전환 `stuck-detector` A/B (`5과제 × 2군 = 10런`)

- **`D0` (`Winner-Flash`, `stuck_detector=False`)** vs **`D1` (`Winner-Flash` + 포기 유도 문구 `NEED: model/plan`을 제거한 `build` 가설 전환 프롬프트)**.
- **표본 (`5`과제):** `openlib-py-2`, `authlib__authlib-802`, `privacyidea__privacyidea-4542`, `pydata__xarray-4687`, `configure-git-webserver` *(기존 동일 조건 클린 런 재사용으로 실제 신규 `5`–`7`런)*.
- **판정:** 구제(`net_rescued >= 1`, 회귀 `0`) 또는 반복 루프 비용 `>= 15%` 절감 시 `ADOPT`, 미달 시 `build` 미적용/`DROP`.

---

## 8. 2차 캠페인 로드맵: 실전 공백 보완 신규 벤치마크 Top 4 (1차 완료 후 착수)

| 순위 | 벤치마크명 (어댑터 전략) | 핵심 측정 대상 | Docker 용량 |
| :---: | :--- | :--- | :---: |
| **`P0-1`** | **`Twin-Spec Git-History Suite`** ([git_history.py](../../bench/adapters/git_history.py) 확장) | 로컬 TS/React/Next.js 레포 커밋 `10`–`12`건의 `complete` vs `blank` 쌍으로 스펙 완성도별 `/plan` 순효과 측정 | **`0 GB`** |
| **`P0-2`** | **`Fullstack Worktree & Invariant Cleanroom v2`** ([cleanroom.py](../../bench/adapters/cleanroom.py) 확장) | FastAPI + React/TS 모노레포 3계층 동시 변경 `6`종 + 보안·`Idempotency-Key` 불변식 채점으로 병렬 `/run` 및 `evaluator` 구제율 측정 | **`0 GB`** |
| **`P1-3`** | **라이브 브리지 결합 `Multi-SWE-bench` 경량 서브셋** | 원시 다국어(TS/Go/Rust) 이슈 `8`–`10`건 + 컨테이너 내부 `tsc`/`go test`/`cargo test` 실시간 루프 | **`<= 4 GB`** 피크 |
| **`P2-4`** | **로컬 `Frontend UI & A11y Playwright Bench`** | 모달 포커스 트랩·키보드 a11y·중복 클릭 레이스 `6`종 + 헤드리스 Playwright·`axe-core` 결정론 채점 | **`0 GB`** |

---

## 9. 1차 캠페인 전체 실행 요약 및 최종 산출물 계약

| 순서 | 단계 | 신규 런 수 | 예상 API 환산 (구독 실과금) | 종료 산출물 / 승계 게이트 |
| :---: | :--- | :---: | :---: | :--- |
| **1** | **Phase 0** (`verdict`·`ledger`·`overrides`·`live-test-exec`·클린 배리어 + 단위 테스트) | `0` (`스모크 3`) | `약 $0.05` (`$0`) | `unittest` 전수 PASS + 1턴 토큰·서브에이전트 계측 실증 |
| **2** | **실험 1** (`1-Py 10×4` + `1-NonPy 8×2` + 조건부 `Stage 1B 8×2`) | `56` (+`16`) | `약 $2.00`–`$2.50` (`$0`) | `fatal-edit-lint` & 프롬프트/14스킬/스키마 판정 → `Winner-Base` |
| **3** | **실험 2** (서브에이전트 도구화 `S0`–`S3` × `Flash`·`Frontier` 양 체급, 라이브 `8`과제) | `64` *(중복 재사용 시 `약 52`)* | `약 $5.00`–`$7.00` (`$0`) | `explore` 탐색·재추궁 및 `general` 테스트 요약 판정 → `Winner-Flash`·`Winner-Frontier` |
| **4** | **실험 3** (`B1`–`B6` 6군 전수: 동일 체급 `Solo` vs `400단어 spec → Winner-Flash`) | `약 35`–`41` | `약 $8.50`–`$11.00` (`$0`) | 단일 상위 모델 승격 vs `단문 spec → Flash` 파레토 승자 확정 |
| **5** | **실험 4** (실전 직결 3단 블라인드 게이트 + `glm-5.3-flash` 심판 + 홀드아웃, `8×3` 트리) | `약 38`–`42` | `약 $4.50`–`$6.50` (`$0`) | 무오라클 승격 `Trigger Recall`·`FER`·구제 ROI 확정 |
| **6** | **실험 5** (`build` 가설 전환 `stuck-detector` 미니 A/B `5×2`) | `5`–`10` | `약 $0.35` (`$0`) | `opencode-delegation-hint` 전 부품 `ADOPT / TRIM / DROP` 완결 |
| **7** | **최종 문서화 & `dotfiles` 승인 게이트** | `0` | `$0` (`$0`) | `09-decomposed-ablation-results-2026.md` 작성 + **`dotfiles` 변경안 승인 요청** |
