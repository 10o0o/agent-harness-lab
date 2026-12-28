# 08. 단일 변인 분해 A/B 실험 계획서 & 신규 벤치마크 로드맵 (사전 등록, 2026-12-29)

- **작성 일자:** `2026-12-29`
- **사전 자문 · 독립 감사 모델:** `gemini-4-carbon-high` (읽기 전용 방법론 감사 및 사전 설계 자문 반영)
- **선행 문서:** [06. 701트라이얼 포트폴리오 전수 재감사](06-benchmark-portfolio-re-audit-2026.md), [07. 4단계 후속 실측 캠페인](07-4stage-campaign-results-2026.md), [3대 고난도 벤치 6구성 리포트](../../bench/results/HARD_BENCHMARKS_LADDER_20261228.md)
- **목적:** 기존 759트라이얼에서 **확정된 4대 사실**과 **아직 인과가 미식별된 4대 쟁점**을 분리하고, 실행 전에 비교군·통제 변인·표본·디스크 가드레일·의사결정 수식을 고정(Pre-registration)한다.

---

## 1. 독립 감사 결과 요약: 확정된 사실 vs 분해 A/B 대상

`gemini-4-carbon-high` 독립 감사 결과, 기존 759트라이얼에서 **충분히 입증된 사실**과 **분해 A/B 전 단정 금지 항목**이 다음과 같이 갈렸다.

| 구분 | 항목 | 실측·포렌식 판정 |
| :--- | :--- | :--- |
| **확정 완료** | ① 스펙 확정형 과제 중복 `plan → orchestrator` 금지 | `Cleanroom`·`Polyglot`·`Git-History`·`Pro` (`n=44` 대응 비교)에서 리프트 `+0%p`, 비용 `6.2`–`337배` 일관 재현 |
| **확정 완료** | ② 초저가 워커 1위 `DeepSeek v4.1 Flash#high` | 5대 데이터셋 `Suite 5`·`Pro 15/16`·`TB Hard 14/17` 전 구간 1위 → `dotfiles` 1번 기본 모델 `#high` **`ADOPT`** |
| **확정 완료** | ③ Antigravity 단독 추론 강도 경계 | 대칭 102트라이얼에서 `Neon Med`·`XHigh`가 `Neon Low`·`Helium High`에 완전 피지배 |
| **확정 완료** | ④ 무실행 모호 이슈에서 정적 `evaluator` 순손실 | `SWE-bench Extreme Hard` 정적 `Neon High` 검수 `$12.08`(비용 63%) 투입 시 구제 `0/6` |
| **분해 필요** | ① `thin-flash-guards` 열세 주범 분리 | `overrides.py`상 `AGENTS.md` + 14스킬 + 플러그인 스키마 + `tool_output` 절단 + `edit-lint` 5개 동시 변경(`stuck-detector`는 `build` 미적용 불발). 2번 `edit-lint` 다이어트 **`CONDITIONAL`** → **실험 1** |
| **분해 필요** | ② 단일 상위 모델 vs `spec → Flash` 공정 우열 | Stage 1B·3A 하네스 플래너에 피지배 모델 `Neon (Medium)`을 배정한 핸디캡(비용의 98.7%) + 크로스 런타임 교란. 유일 구제 과제 `torch-pp` 단건은 하네스(`$0.5108`)가 `Neon Low` 단독(`$0.5630`)보다 이미 저렴 → **실험 2** |
| **분해 필요** | ③ 실전 무오라클(Blind) 승격 트리거 검증 | 기존 `Pro 16/16`·`TB 11/12`는 숨김 채점기 결과로 승격한 사후 오라클 수치(`returncode=0` 조기 종료 실패 미감지). 3번 `AGENTS.md` 라우팅 변경 **`HOLD`** → **실험 3** |
| **분해 필요** | ④ TS/React 풀스택·병렬 Worktree·보안 불변식 공백 | 기존 8종 어댑터는 라이브 TS/React·멀티 Worktree 분업·아키텍처 불변식 구제율 미측정 → **신규 벤치 로드맵 (§6)** |

---

## 2. Phase 0: 실험 전 선행 계측·오버라이드 수정 계약

실험 1–3 착수 전, 아래 4가지 인프라 결함을 `agent-harness-lab`에 선행 반영하고 단위 테스트로 고정한다.

1. **`verdict.py` 판정기 통계·스케일 버그 수정 ([verdict.py](../../bench/core/verdict.py)):**
   - 기존 `c_rate > b_rate + 0.05`(백분율 `0`–`100` 스케일에 `0.05%p` 오타 + 유의성 미검증)를 수정한다.
   - **사전 등록 판정식 (MECE):**
     - **`ADOPT` (해결률 경로):** `pass_rate_delta_pp >= 5.0` **AND** (`net_rescued = rescued - regressed >= 3` **OR** 정확 McNemar 양측 `p < 0.10`).
     - **`ADOPT` (비용 경로):** `pass_rate_delta_pp >= 0.0` (`net_rescued >= 0`) **AND** 리샘플별 `CoP` (`sum(cost)/sum(passed)`) 절감률 `>= 15.0%` (대응 부트스트랩 95% CI 하한 `> 0%`).
     - **`INCONCLUSIVE` (신설):** `net_rescued >= 1`이면서 위 두 `ADOPT` 경로를 모두 미충족한 검정력 부족 구간(표본/반복 확장 필요).
     - **`KEEP_SIMPLER`:** 그 외(`net_rescued <= 0`이면서 비용 경로 미충족).
2. **`overrides.py` 단일 변인 분리 플래그 및 `spec_only` 모드 도입 ([overrides.py](../../bench/core/overrides.py)):**
   - `_strip_to_vanilla`에 `preserve_runtime_limits: bool = True`를 기본 적용해 `tool_output` (`max_lines: 300`, `max_bytes: 16384`)과 `compaction` 설정을 `A0`–`A3` 전군에서 동일 고정한다.
   - `ArmOverrides`에 직교 토글을 추가한다: `include_instructions: bool`, `include_skills: bool`, `include_subagent_schemas: bool`, `edit_lint: bool`, `stuck_detector: bool` (실험 1에서 `stuck_detector=False` 명시 고정).
   - **OpenCode 단일 런타임 플래너용 `spec_only: bool` 오버라이드 신설:** 기존 `--agent plan`은 `plan-guard.mjs`가 `tbench-exec`를 차단하고 `maxSearchSteps=3` 브레이크 및 `/tickets` 프롬프트를 주입해 단문 `spec.md` 계약과 충돌한다. 따라서 `spec_only=True`는 `agent="build"` 기반으로 `edit`/`write`/`patch`/`multiedit` 도구만 `deny`하고 `brake_agents=()` 및 전용 3섹션 `spec` 프롬프트를 주입해 `tbench-exec` 읽기 전용 조회를 안전하게 허용한다.
3. **채점 독립성 및 원장 무결성 불변식:**
   - 재채점 시 타 arm과 컨테이너·채점 결과를 공유·복제하지 않는다(각 arm 독립 컨테이너 실행·채점).
   - 재채점 패치 시 원본 `steps`·`max_ctx`·세부 토큰 필드를 절대 `0`으로 덮어쓰지 않는다.
   - `output_tail` 1,400자 요약과 별도로 각 트라이얼 전체 verifier stdout/stderr를 개별 로그 파일로 보존한다.
4. **디스크 안전 실행 불변식 (`Task-Major Image Lifecycle`):**
   - 현재 `C:\` 여유 공간(`약 109 GB`)과 WSL2 `ext4.vhdx` 비가역 팽창을 감안해, `> 10 GB` 대형 Docker 이미지(`FeatureBench` 등)를 배제한다.
   - 모든 Docker 기반 실험은 **과제 1개 이미지 풀 → 해당 과제의 모든 arm 연속 실행·채점 → 즉시 `docker rmi -f` → 다음 과제 이동** 순서를 강제해 피크 디스크 증분을 **`5 GB` 이하**로 제한한다.

---

## 3. 실험 1: 2단계 적응형 망원경 `2×2` 직교 분해 (`프롬프트/스킬 세금` vs `신형 fatal-edit-lint`)

### 3-1. 목적 및 통제 조건
- **핵심 질문:** `thin-flash-guards` 열세의 주범이 **`+5.5k` 토큰 프롬프트·스킬·스키마 묶음**인지 **`edit-lint`** 인지 직교 분리하고, 방금 `dotfiles`에 반영한 2번 변경(신형 `fatal-edit-lint`)의 실제 순효과를 확정한다.
- **고정 변인:** OpenCode CLI (`bwrap` 격리), `opencode-go/deepseek-v4.1-flash#high`, `agent=build`, `allow_web=False`, `allow_explore=False`, `tool_output(300줄/16KB) + compaction` 전군 동일 고정, `stuck_detector=False` 고정(별도 미니 실험으로 분리).

### 3-2. Stage 1A: 1차 `2×2` 직교 비교군 (전군 신규 실행, 기존 `vanilla` 미재사용)
기존 `vanilla-flash` 원장은 `tool_output`/`compaction`이 제거된 구버전 `_strip_to_vanilla` 조건이었으므로, 교란을 완전히 제거하기 위해 `A0`–`A3` 4개 arm 모두 `preserve_runtime_limits=True`로 대칭 신규 실행한다.

| 비교군 | `AGENTS.md` + 14스킬 + 스키마 | 신형 `fatal-edit-lint` (`WORKTREE`) | 검증 대상 |
| :--- | :---: | :---: | :--- |
| **`A0` (`vanilla-norm`)** | OFF | OFF | 런타임 I/O 통제된 순수 기준선 |
| **`A1` (`vanilla + fatal-lint`)** | OFF | **ON** | **`A1 - A0`: 순수 신형 `fatal-edit-lint` 주효과** |
| **`A2` (`harness-prompt-only`)** | **ON** | OFF | **`A2 - A0`: 순수 프롬프트·14스킬·스키마 세금 주효과** |
| **`A3` (`dotfiles-worktree`)** | **ON** | **ON** | 현재 실전 `dotfiles` `WORKTREE` 상태 및 교호작용(`A3 - A2` vs `A1 - A0`) |

### 3-3. 사전 등록 표본 (`16`과제 × `4`군 = `64`트라이얼)
갈등·고분산·언어 다양성을 모두 커버하는 층화 `16`과제(실측 불일치 문항 전량 포함):
- **`SWE-bench Pro HARD-51` (`6`과제, Go/TS/Py 멀티파일 — 하단 정식 `instance_id` 매핑표 사용):** `teleport-go-1`, `teleport-go-2` *(기존 `DIFF`)*, `vuls-go-1`, `element-ts-2`, `openlib-py-2`, `proton-ts-2`
- **`SWE-bench core` 클린 (`5`과제, Python 편집형):** `matplotlib__matplotlib-20859` *(기존 `DIFF`)*, `mwaskom__seaborn-3069` *(기존 `DIFF`)*, `mwaskom__seaborn-3187` *(기존 `DIFF`)*, `django__django-16032`, `astropy__astropy-8707`
- **`Terminal-Bench core` (`5`과제, 셸 중심 · `edit-lint` 미개입 대조):** `chess-best-move` *(기존 `DIFF`)*, `gcode-to-text` *(기존 `DIFF`)*, `model-extraction-relu-logits` *(기존 `DIFF`)*, `largest-eigenval`, `build-cython-ext`

| 약칭 (`short`) | 정식 `swebench_pro` `task_id` (`load_tasks(task_ids=...)` 전달값) |
| :--- | :--- |
| `teleport-go-1` | `instance_gravitational__teleport-2b15263e49da5625922581569834eec4838a9257-vee9b09fb20c43af7e520f57e9239bbcf46b7113d` |
| `teleport-go-2` | `instance_gravitational__teleport-7744f72c6eb631791434b648ba41083b5f6d2278-vce94f93ad1030e3136852817f2423c1b3ac37bc4` |
| `vuls-go-1` | `instance_future-architect__vuls-e1fab805afcfc92a2a615371d0ec1e667503c254-v264a82e2f4818e30f5a25e4da53b27ba119f62b5` |
| `element-ts-2` | `instance_element-hq__element-web-772df3021201d9c73835a626df8dcb6334ad9a3e-vnan` |
| `openlib-py-2` | `instance_internetarchive__openlibrary-b67138b316b1e9c11df8a4a8391fe5cc8e75ff9f-ve8c8d62a2b60610a3c4631f5f23ed866bada9818` |
| `proton-ts-2` | `instance_protonmail__webclients-e65cc5f33719e02e1c378146fb981d27bc24bdf4` |

### 3-4. Stage 1B: 조건부 2차 망원경 분해 (Pre-registered Conditional Telescoping)
- **발동 조건:** Stage 1A에서 **`A2` vs `A0`의 해결률이 `-5.0%p` 이하 하락(조기 종료 재현) OR 비용이 `+15.0%` 이상 증가**할 때만 실행한다(미충족 시 추가 실행 `0`건으로 즉시 종결).
- **표본 및 비교군:** 격차가 가장 큰 하위 `8`과제(`TB core` 4 + `Pro` 4) × 중간 2군 = **`16`트라이얼** (API 환산 약 `$0.45`, 약 35분):
  - **`A2a` (`instructions-only`):** `A0` + `AGENTS.md`만 ON (`skills` OFF, 서브에이전트/worktree 플러그인 OFF) → **`A2a - A0` = 순수 `AGENTS.md` 효과**
  - **`A2b` (`instructions + skills`):** `A2a` + 14개 스킬 카탈로그만 ON (서브에이전트/worktree 플러그인 OFF) → **`A2b - A2a` = 순수 14스킬 세금**, **`A2 - A2b` = 순수 에이전트/플러그인 스키마 세금**

### 3-5. 의사결정 분기 기준
- **2번 변경(`fatal-edit-lint`) 판정:** `A1 >= A0` **AND** `A3 >= A2`(해결률 하락 0건이면서 Python 편집군 구문 오류 조기 교정으로 `ADOPT` 또는 비용 중립) 충족 시 **`CONDITIONAL → ADOPT`** 확정. 악화 시 `edit-lint` 완전 비활성 또는 Python 단독 옵트인.
- **프롬프트/스킬 다이어트 판정:** Stage 1B에서 `A2a`, `A2b`, `A2` 중 비용 `+15%` 이상 또는 해결률 하락을 일으킨 특정 레이어만 표적 절제(예: `build` 세션에서 비코딩 스킬 카탈로그 및 미사용 서브에이전트 스키마 분리).
- **예상 비용 / 시간:** Stage 1A 약 `$2.20` (`2.0`–`2.5시간`, 구독제 추가 과금 `$0`) + Stage 1B 조건부 약 `$0.45` (`35분`).

---

## 4. 실험 2: 이원 통제 동일 체급 비교 (`Solo` vs `단문 spec.md → Flash Impl`)

### 4-1. 목적 및 이원 런타임 통제 설계
- **핵심 질문:** `Neon (Medium)` 플래너 핸디캡을 제거하고 **동일 체급 상위 모델끼리** 비교했을 때, `단일 상위 모델 직행(Solo)`과 `상위 모델 단문 spec.md → DeepSeek Flash#high 구현` 중 무엇이 진짜 파레토 최적인가?
- **실행 가용성 반영 (`google-ai-plan` 서드파티 월간 쿼터 소진 대응):** 2026-12-28 실사 기준 OpenCode의 `google-ai-plan` 서드파티 월간 한도는 이미 소진 상태이며, 1st-party Antigravity(`Neon Low`·`Helium High`)와 ChatGPT Plus(`openai/gpt-6.2-sol#medium`)가 즉시 가용하다. 따라서 즉시 실행 가능한 **주력 4군(`B1`–`B4`, 실전 `Antigravity → OpenCode` 대칭 대조)** 과 **100% OpenCode 단일 런타임 통제 대조군(`B5`–`B6`)** 으로 이원화한다.

| 비교군 | 실행 런타임 | 모델 · 역할 | 통제 성격 |
| :--- | :--- | :--- | :--- |
| **`B1` (`Helium-High Solo`)** | Antigravity 네이티브 | `Gemini Helium (High)` 단독 | 실전 `agy` 1차 승격 기준선 (기존 클린 `5`건 재사용) |
| **`B2` (`Helium-High Spec → Flash`)** | Antigravity → OpenCode | `Gemini Helium (High)` 읽기 전용 `spec` → `Flash#high` `build` | **`B2` vs `B1` = `Helium High` 동일 체급 실전 분업 손익** |
| **`B3` (`Neon-Low Solo`)** | Antigravity 네이티브 | `Gemini Neon (Low)` 단독 | 실전 `agy` 2차 승격 기준선 (기존 클린 `torch-pp`·`configure-git` 재사용) |
| **`B4` (`Neon-Low Spec → Flash`)** | Antigravity → OpenCode | `Gemini Neon (Low)` 읽기 전용 `spec` → `Flash#high` `build` | **`B4` vs `B3` = `Neon Med` 핸디캡 제거한 `Neon Low` 공정 분업 손익** |
| **`B5` (`OpenCode Solo` 통제군)** | **OpenCode CLI** (`bwrap`) | `openai/gpt-6.2-sol#medium` *(또는 월간 리셋 후 `google-ai-plan/gemini-4-neon#low`)* `build` 단독 | **100% 동일 런타임 순수 아키텍처 대조** (크로스 런타임 교란 `0%`) |
| **`B6` (`OpenCode Spec → Flash`)** | **OpenCode CLI** (`bwrap`) | 동일 모델 `spec_only=True` (`edit` 차단 · `brake_agents=()` · `tbench-exec` 허용) → `Flash#high` `build` | **`B6` vs `B5` = 런타임 교란 0% 순수 분업 인과 검증** |

### 4-2. 엄격한 플래너 출력 계약 (`B2` · `B4` · `B6` 공통 고정)
플래너가 완성 코드를 다 작성하며 고가 출력 토큰(`$7.50`–`$15.00`/1M)을 낭비하는 기존 실패 패턴을 원천 차단한다.
- **읽기 전용 강제:** 파일 수정·빌드 금지, 근본 원인 특정 즉시 종료 (`B6`는 `plan-guard` 충돌을 피하기 위해 `§2-2`의 `spec_only=True` 사용).
- **분량 상한:** **`400단어 / 45줄 이내`**, 완성 코드 블록(5줄 이상 함수/클래스 구현) 작성 금지.
- **필수 3섹션 고정:** ① `Root Cause (file:line)` ② `Target Files & Invariants` ③ `Edge Cases & Verify Command`.
- **`orchestrator` 생략:** 티켓 분할·Worktree 없이 `spec.md` 원문을 단일 `Flash#high` `build`(실험 1 승자 환경)에 직결.

### 4-3. 사전 등록 표본 (`8`과제 — 전원 실측 `Flash` 순수 실패 · `ext_dl` 오염 `0` · 디스크 안전 `<= 4 GB`)
단순 정리 실수(`polyglot-rust-c`), `30.5 GB` 대형 이미지(`xarray-backends_chunks`), 외부 런타임 다운로드·`7200s` 타임아웃(`sam-cell-seg`), 유튜브 영상 다운로드(`extract-moves-from-video`)를 모두 배제하고, **기존 원장에서 `Flash` 전 구성이 순수 실패한 검증 완료 `8`과제**만 투입한다:
1. `tbench`: `torch-pipeline-parallelism`
2. `tbench`: `configure-git-webserver`
3. `tbench`: `train-fasttext` *(고정 HF parquet 내장·`900s` 내 수행 가능; 단 컨테이너 내부 `pip install fasttext-wheel` 인터넷 접근 필요 — 채점 전제 조건으로 기록)*
4. `swebench`: `pydata__xarray-4687` *(5개 Flash 전 구성 `0/5` 클린 실패, 외부 다운로드 `0`, 이미지 약 `2 GB`)*
5. `swebench_pro`: `openlib-py-2` (`instance_internetarchive__openlibrary-b67138b316b1e9c11df8a4a8391fe5cc8e75ff9f-ve8c8d62a2b60610a3c4631f5f23ed866bada9818`)
6. `swebench_live`: `authlib__authlib-802`
7. `swebench_live`: `privacyidea__privacyidea-4542`
8. `swebench`: `matplotlib__matplotlib-14623`

- **디스크 안전 실행:** Task-Major Image Lifecycle 적용(1과제 이미지 풀 → 해당 과제 arm 순차 완료 → 즉시 `docker rmi -f`, 피크 `< 5 GB`). 주력 `B1`–`B4`는 기존 클린 원장 `7`건(`B1` 5건 + `B3` 2건) 재사용 시 신규 **`25`트라이얼**(API 환산 약 `$6.00`–`$8.00`, 약 `2.5시간`), 단일 런타임 통제군 `B5`–`B6`는 `8×2 = 16`트라이얼(선택 병행, 약 `$2.50`–`$3.50`, 구독제 추가 과금 `$0`).

### 4-4. 의사결정 분기 기준 (단일 임계값 MECE 이분화)
- **분업 채택 (`spec → Flash` 승):** 동일 체급 대응 비교(`B2` vs `B1`, `B4` vs `B3`, `B6` vs `B5`)에서 분업군이 **`Solo` 대비 동률 이상 해결률 (`net_rescued >= 0`) AND 총비용 `>= 20.0%` 절감** 시 기존 "단일 상위 모델 비용 우위" 결론을 기각하고, 단일 난제 에스컬레이션 표준을 **`상위 모델 단문 spec → Flash 구현`** 으로 전환.
- **단독 채택 (`Solo` 승):** 그 외 모든 경우(분업군 해결률 열세 **OR** 비용 절감 **`< 20.0%`**) → 핸드오프 문맥 손실 대비 순이득 부족으로 확정하고 **"단일 난제 = 단일 상위 모델 승격, 병렬 다중 모듈 = `/plan → /run`"** 원칙을 확정.

---

## 5. 실험 3: 경로 공유 트리(`Shared-Trajectory`) 기반 무오라클 3단 블라인드 트리거 & `k=3` 분산 검증

### 5-1. 목적 및 경로 공유 중첩 평가 설계
- **핵심 질문:** 숨김 채점기 없이 **실전에서 관측 가능한 신호만으로** `Flash`의 조용한 실패(`returncode=0`)를 잡아내어 승격할 수 있는가? 그리고 기존 단건 승패가 `pass@1` 우연 노이즈가 아닌 재현 가능한 격차인가?
- **경로 공유 중첩 평가 (`72`런 → 약 `38`–`42`런 압축):**
  1. 먼저 `C0` (`Flash#high`, 실험 1 승자 환경)를 경계 난도 **`8`과제 × `k=3` 반복 = `24`런** 실행하고, 각 런의 종료 스냅샷·세션 로그·로컬 검증 기록을 보존한다.
  2. 이 동일한 `24`개 궤적에 아래 **3단계 블라인드 게이트**를 그대로 적용해, **실제로 트리거가 발동한 브랜치에서만** `C1`(예상 `8`–`10`런)과 `C2`(예상 `6`–`9`런)를 이어 실행한다(미발동 브랜치는 `C0` 결과 그대로 승계).
  3. 최종 사후 채점은 숨김 오라클 채점기로 수행해 `C0` vs `C1` vs `C2`의 **실제 해결률**, **Cost-of-Pass**, **실패 포착률(Failure Capture Rate = `1 - MFR`)**, **오승격률(False Escalation Rate, 통과했는데 불필요 승격한 비율)** 을 오차 없이 산출한다.

### 5-2. 3단계 무오라클 블라인드 게이트 정의 (숨김 테스트 참조 `0%`)
1. **Gate 1 — 결정론적 실행 증거 검사 (`$0`, 파이썬 후처리):** 아래 중 1개라도 해당하면 `GATE1_FAIL`:
   - `timed_out == True` 또는 프로세스 `returncode != 0`
   - 유효 diff 없음(`changed_files == []`, 비컨테이너) OR `git diff --check` 실패 OR 수정 파일에 `fatal-edit-lint` 오류 잔존
   - **미검증 편집 종료 (`Unverified Edit`):** 세션 로그상 마지막 파일 편집 도구 호출 이후 검증용 `shell` 호출이 `0`회이거나, 마지막 테스트/빌드 `shell`의 종료 코드가 `0`이 아닌 상태로 종료
   - **컨테이너 잔여 아티팩트 결정론적 검사 (`tbench`):** `prepare_workspace` 초기 `/app` 파일 목록과 종료 시점 `/app` 목록을 호스트에서 `docker exec`로 직접 차분해, 비제출용 ELF 실행 바이너리·`.o`·임시 파일이 잔존하면 즉시 `GATE1_FAIL` 판정(`polyglot-rust-c` 유형을 100% 결정론적으로 포착).
2. **Gate 2 — `C1` 초저가 표적 자가 재시도 (최대 `1`회, 약 `$0.02`–`$0.04`):**
   - `GATE1_FAIL` 중 **`timed_out == True`는 재시도 없이 즉시 `C2`로 직행**.
   - 나머지 `GATE1_FAIL`만 마지막 실패 로그 또는 미검증 편집 경고를 첨부해 `Flash#high`에 **1회 재시도(`C1`)**.
3. **Gate 3 — 조용한 누락 포착용 경량 `Blind-Spec-Audit` → `C2` 승격:**
   - `Gate 1`을 통과했더라도 **`changed_files >= 3`개 다중 파일 수정 OR 호스트에서 테스트 실행이 불가했던 정적 환경**인 경우, 경량 이종 읽기 전용 심판(`Helium Low` 또는 `glm-5.3-flash#high`, 약 `$0.03`–`$0.10`, 숨김 테스트 접근 불가)이 **`원본 요구사항 vs git diff` 1:1 누락·계약 위반 여부만 감사**해 `PASS` 또는 `ESCALATE`를 판정한다. *(예산 주석: 정적 무실행 과제에서는 Gate 3가 `100%` 발동하며, 단건당 `$0.03`–`$0.10`이 상시 추가된다.)*
   - **`C2` 최종 승격 조건:** `C0 타임아웃` **OR** `C1 후에도 GATE1_FAIL` **OR** `Gate 3 == ESCALATE`일 때만 **실험 2 승자 구성**으로 승격한다.

### 5-3. 사전 등록 표본 (`8`과제, 정식 `task_id`, 디스크 안전 `<= 4 GB`)
`teleport-go-2` (`instance_gravitational__teleport-7744f72c...`), `openlib-py-2` (`instance_internetarchive__openlibrary-b67138b3...`), `authlib__authlib-802`, `a2aproject__a2a-python-443`, `torch-pipeline-parallelism`, `polyglot-rust-c`, `mwaskom__seaborn-3187`, `matplotlib__matplotlib-20859` *(상단 §3-3 정식 `Pro` ID 매핑표 참조; 대형 30 GB `FeatureBench` 이미지 제외, Task-Major 즉시 `docker rmi` 적용)*.
- **예상 비용 / 시간:** API 환산 약 `$5.50`–`$7.50` (구독제 추가 과금 `$0`), 약 `2.5시간`.

### 5-4. 3번 변경(`AGENTS.md` 라우팅 반영) 최종 승인 게이트
- **`HOLD → ADOPT` 승격 조건 (트리거 정확도와 종단 구제 실익 분리 평가):**
  1. **트리거 정확도:** 실제 실패 과제의 **`Trigger Recall (1 - MFR) >= 75.0%`** 포착 **AND** 정상 통과 과제의 **오승격률 `FER <= 20.0%`**.
  2. **종단 구제 실익:** **`C2` 최종 해결률 `> C0` 해결률** (`net_rescued >= 3` 또는 `McNemar p < 0.10`) **AND** 전체 `CoP`가 전량 상위 모델 실행 대비 **`>= 40.0%` 절감**.
  - 두 축을 모두 통과할 때만 `AGENTS.md`에 라우팅 규칙을 공식 반영한다.
- **별도 미니 트랙 (`stuck-detector` 재설계):** `stuck-detector.mjs`의 `"build"` 미적용 건은 실험 1과 섞지 않고, 포기 유도 문구(`NEED: model/plan`)를 제거한 **`build` 전용 가설 전환 프롬프트**로 재설계한 뒤 반복 실패 이력이 있는 4–5과제에서만 별도 미니 A/B로 검증한다.

---

## 6. 추가 도입 추천 벤치마크 로드맵 (실전 공백 보완 Top 4)

현재 8종 어댑터(`cleanroom`, `git_history`, `polyglot`, `swebench`, `swebench_pro`, `swebench_live`, `featurebench`, `tbench`)는 ① **라이브 실행 가능한 TypeScript/React/Next.js 풀스택**, ② **병렬 Worktree 멀티티켓 분업(`/tickets → /run → integrate-wave`)**, ③ **기능 외 보안·설정·멱등성 불변식 구제(`evaluator`)**, ④ **포화되지 않은 `0 GB` Docker 로컬 회귀 세트** 4가지 실전 공백을 남기고 있다. `C:\` 여유 공간(`109 GB`)과 구독제 제약을 고려해 아래 Top 4를 우선순위별로 도입한다.

| 순위 | 벤치마크명 (어댑터 전략) | 기존 8종과 다른 핵심 성격 | 측정 가능한 하네스 부품 | Docker 용량 / 도입 난이도 |
| :---: | :--- | :--- | :--- | :---: |
| **`P0`** | **1. `Twin-Spec Git-History Suite`**<br>*(기존 [git_history.py](../../bench/adapters/git_history.py) `GIT_HISTORY_MANIFEST` 확장)* | 로컬 주력 TS/React/Next.js 저장소(`oraeweb`, `inktrim`, `web-rhythm-game`, `dotfiles`) 실제 멀티파일 커밋 `10`–`12`건에 **`complete`(상세 명세) vs `blank`(1–2문장 요청) 쌍(Twin-Spec)** 제공 *(호스트 `node_modules`/`.venv`는 `bwrap --ro-bind` 읽기 전용 격리, 외부 시크릿 없이 자립 실행되는 커밋만 선정)* | 오염률 `0%` 환경에서 스펙 완성도별 `/plan` 순효과 교호작용, 라이브 `tsc`/`vitest` 루프, 신형 `edit-lint` 실전 검증 | **`0 GB`** / 낮음 (매니페스트 작성 반나절) |
| **`P0`** | **2. `Fullstack Worktree & Invariant Cleanroom v2`**<br>*(신규 로컬 `cleanroom_v2`, [cleanroom.py](../../bench/adapters/cleanroom.py) 구조 재사용)* | FastAPI(Python) + React/TS + `configs/*.yaml` 60–80파일 로컬 모노레포. 3개 직교 계층(DB/아웃박스·API·프론트) 동시 변경 과제 `6`종 + **기능 외 아키텍처·보안 불변식**(시크릿 분리, `Idempotency-Key` 레이스, 스코프 침범) 채점 | 기존 8종에서 측정 불가했던 **병렬 Worktree `/run` 벽시계 단축·통합 성공률** 및 **이종 `evaluator` 불변식 구제율(`rescued > 0`)** | **`0 GB`** / 중하 (호스트 `uv`+Node, 과제당 1–3분) |
| **`P1`** | **3. 라이브 브리지 결합 `Multi-SWE-bench` 경량 서브셋**<br>*(`swebench_live` + `tbench` `SocketCommandBridge` 결합)* | 재작성되지 않은 원시 다국어(TS/JS·Go·Rust) 멀티파일 OSS 이슈 `8`–`10`건(`spec_level: partial`) + 컨테이너 내부 `tsc`/`go test`/`cargo test` 직접 실행 | 컴파일/타입체크 언어의 실시간 디버깅 루프, TS/Go 치명 구문 `edit-lint` 보강 필요성, 원시 이슈 블라인드 승격 정확도 | **`<= 4 GB`** 피크 (소형 선별 + 즉시 `rmi`) / 중 |
| **`P2`** | **4. 로컬 `Frontend UI & A11y Playwright Bench`**<br>*(단일 로컬 React/Next.js 앱 + Playwright)* | 실전 UI·접근성 버그/기능 `6`종(모달 포커스 트랩/키보드 a11y, 폼 중복 클릭 레이스, URL-상태 동기화, 테이블 필터) + 헤드리스 Playwright·`@axe-core/playwright` 결정론 채점 | 텍스트 단위 테스트가 못 잡는 DOM·a11y 모델 체급 차(`Flash` vs `Helium`/`Neon`), `react-next-kit` 스킬 실효성 | **`0 GB`** / 중 (로컬 Playwright, 1–3분) |

### 명시적 비추천 (도입 금지 목록)
- **`FeatureBench full` 확장 · `SWE-gym` · 대형 컨테이너형 `SWE-bench Multimodal`:** 이미지당 `15`–`40 GB`로 WSL2 `ext4.vhdx` 비가역 팽창을 유발해 `C:\` 용량 장애 위험이 크므로 도입하지 않는다.
- **`SWE-bench Verified` 추가 문항 추출:** [05번 결함 감사](05-coding-benchmark-flaws-and-audit-2026.md)의 59.4% 결함 판정에 따라 기존 대조 기준점(`matplotlib-14623`·`suite3` 클린 세트) 외 신규 확장을 동결한다.

---

## 7. 전체 실행 로드맵 및 예산 요약

| 단계 | 작업 내용 | 신규 런 수 | 예상 API 환산 (실제 추가 과금) | 예상 소요 | 종료 게이트 (승격 대상) |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Phase 0** | `verdict.py`·`overrides.py`·로그 불변식 수정 + 단위 테스트 | `0` | `$0` (`$0`) | `30분` | `unittest` 전체 PASS + 4개 단일 변인 토글 계약 통과 |
| **실험 1** | Stage 1A `2×2` (`16×4`) + 조건부 Stage 1B (`8×2`) | `64` (+`16`) | `약 $2.20`–`$2.65` (`$0`) | `2.0`–`3.0시간` | 2번 `fatal-edit-lint` 최종 판정 + 프롬프트/스킬 세금 분리 |
| **실험 2** | 동일 체급 `Solo` vs `단문 spec → Flash` (`B1`–`B4` 25런 + 선택 `B5`–`B6` 16런) | `25` (+`16`) | `약 $6.00`–`$8.00` (+`$3.00`, 실제 `$0`) | `2.5`–`3.5시간` | 단일 승격 vs `spec → Flash` 파레토 승자 확정 |
| **실험 3** | 경로 공유 3단 블라인드 트리거 & `k=3` 분산 (`8×3` + 발동 분기) | `약 38`–`42` | `약 $5.50`–`$7.50` (`$0`) | `2.5시간` | 3번 `AGENTS.md` 라우팅 `HOLD → ADOPT` 여부 최종 판정 |
| **신규 P0** | `Twin-Spec Git-History` + `Fullstack Worktree Cleanroom v2` (`0 GB` Docker) | `60`–`96` | `약 $3.00`–`$6.00` (`$0`) | `1`–`2일` | 백지 `/plan`·병렬 `/run`·`evaluator` 실제 ROI 정량 증명 |
