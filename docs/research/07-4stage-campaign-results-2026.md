# 07. 4단계 후속 실측 캠페인 — `TB-2.0 Hard` 3-Way · `Pro HARD-51` 미검증 5레포 · `SWE-bench-Live` · `FeatureBench` (2026-12-28)

- **작성 일자:** `2026-12-28`
- **캠페인 규모:** **신규 10개 결과 디렉터리 · 58트라이얼 · API 환산 `$10.3011`** (실제 추가 API 과금 `$0`, `OpenCode Go` + `Antigravity` 구독 전용 실행)
- **누적 포트폴리오:** **전체 64개 결과 디렉터리 · 759트라이얼 · API 환산 누적 `$239.04`**
- **선행 문서:** [05. 2026 코딩 벤치마크 결함 감사](05-coding-benchmark-flaws-and-audit-2026.md), [06. 701트라이얼 포트폴리오 전수 재감사](06-benchmark-portfolio-re-audit-2026.md)

---

## 1. 캠페인 설계: 06번 재감사의 "4대 빈칸"을 직접 검증하다

[06번 포트폴리오 전수 재감사](06-benchmark-portfolio-re-audit-2026.md)에서 도출된 4가지 미검증 질문을 정확히 검증하기 위해 4단계 후속 캠페인을 실행했다.

1. **Stage 1 (`TB-2.0 Hard` 12과제 + 3-Way Showdown):** 백지 설계형 고난도 시스템 과제에서 `DeepSeek v4.1 Flash#high` 단독(`vanilla-flash`)이 실제로 실패하는 문항에 대해, **`Helium (High)` 단독 vs `Neon (Low)` 단독 vs 우리 하네스(`Neon Medium` 읽기 전용 `spec.md` → `DeepSeek Flash` 구현)** 중 누가 진짜 구제하고 비용 대비 최고인가?
2. **Stage 2 (`SWE-bench Pro V2 HARD-51` 미검증 5레포 × 2과제 = 10과제, `plan` 생략):** 앞서 검증하지 않았던 5개 대형 기업 저장소(`teleport`, `element-web`, `vuls`, `openlibrary`, `protonmail/webclients`)에서도 No-Harness `DeepSeek Flash#high` 단독이 통하는가? 그리고 **`thin-flash-guards`(`AGENTS.md` + 14개 스킬 카탈로그 + `edit-lint`)** 가 대형 멀티파일 구현에서 실제로 순이득인가, 역효과인가? 양 arm 동시 실패 시 1차 단일 승격(`Helium High`)이 구제하는가?
3. **Stage 3A (`SWE-bench-Live`, 2025년 8월 최신 PR 4종):** 학습 컷오프 이후의 최신 실전 PR에서 `vanilla-flash` vs `thin-flash-guards`와 실패 문항 승격(`Helium High` 단독 vs `Neon Med spec → Flash`)은 어떻게 갈리는가?
4. **Stage 3B (`FeatureBench` `lite`, 신규 기능 구현 4종):** 기존 버그 수정이 아닌 `480`–`1,097`줄·멀티파일 신규 기능 구현(`mlflow`, `xarray`, `pydantic`, `sphinx`)에서 No-Harness `DeepSeek Flash#high` 단독의 실전 한계선은 어디인가?

---

## 2. Stage 1 — `Terminal-Bench 2.0 Hard` 12과제 스크리닝 & 3-Way Showdown

### 2-1. Stage 1A: `vanilla-flash` 단독 12과제 클린 스크리닝

외부 다운로드 부패(`ext_dl=False`)와 GPU 의존(`gpu=0`)을 제외한 미실행 `TB-2.0 Hard` 12과제 전체를 `vanilla-flash`(`opencode-go/deepseek-v4.1-flash#high`) 단독으로 실행했다.

- **최종 성적:** **`10/12 (83.3%)`** · 총 비용 **`$0.2291`** (`CoP $0.0229`, 합산 `40.4분`)
- **통과 10과제:** `cancel-async-tasks` (`$0.0080`), `circuit-fibsqrt` (`$0.0312`), `feal-linear-cryptanalysis` (`$0.0109`), **`fix-ocaml-gc`** (공식 전문가 추정 24시간짜리 OCaml C 런타임 GC 버그, **`$0.0435`**), `model-extraction-relu-logits` (`$0.0188`), `password-recovery` (`$0.0144`), `path-tracing` (`$0.0264`), `sparql-university` (`$0.0067`), `torch-tensor-parallelism` (`$0.0095`), `write-compressor` (`$0.0123`)
- **순수 실패 2과제:** `configure-git-webserver` (`$0.0082`, `FAIL`), `torch-pipeline-parallelism` (`$0.0393`, 클린 채점 `340.4s` `FAIL`)

### 2-2. Stage 1B: 실패 후보 3과제 3-Way 정면 승부 (타임아웃 오염 0건)

1차 실행 시 600초 채점기 타임아웃에 걸렸던 2건(`fix-ocaml-gc`, `torch-pipeline-parallelism`)을 공식 `task.toml` `[verifier].timeout_sec`(`3600s` / `900s`)으로 전수 재채점해 오염 없는 최종 대조표를 확정했다.

| 비교군 (Arm) | 3-Way 성적 (`configure-git` / `fix-ocaml-gc` / `torch-pp`) | 순수 Flash 실패 2건 구제 | 3과제 총 비용 | 12과제 전체 승격 환산 (통과율 / 합산 비용) |
| :--- | :---: | :---: | ---: | :---: |
| **`vanilla-flash` 단독** *(기준선)* | `1/3` (FAIL / **PASS** / FAIL) | `0/2` (`$0.0475`) | `$0.0910` | `10/12 (83.3%)` / **`$0.2291`** |
| **`Helium (High)` 단독** | `1/3` (FAIL / **PASS** / **FAIL** `379s`) | **`0/2`** (`$0.6353`) | `$1.1572` | `10/12 (83.3%)` / `$0.8644` |
| **`Neon (Low)` 단독** | **`2/3`** (FAIL / **PASS** / **PASS** `708s`) | **`1/2`** (`$0.7586`) | **`$1.1376`** | **`11/12 (91.7%)` / `$0.9877`** |
| **`Neon (Med) spec → Flash` 하네스** | **`2/3`** (FAIL / **PASS** / **PASS** `324s`) | **`1/2`** (`$0.8318`) | `$1.6527` | **`11/12 (91.7%)` / `$1.0609`** |

**Stage 1 핵심 결론:**
1. **`Neon (Medium)` 읽기 전용 `spec.md` → `$0.01` `DeepSeek Flash` 구현 핸드오프의 진짜 구제력 최초 입증:** `DeepSeek Flash` 단독도 실패하고 `Helium (High)` 단독(`$0.4072`)마저 실패한 분산 PyTorch 파이프라인 병렬화 과제(`torch-pipeline-parallelism`)를, `Neon (Medium)`이 설계 명세만 넘겨 주고 `DeepSeek Flash`가 단 **`$0.0096`(`77.4s`)** 만에 구현해 통과시켰다.
2. **단일 과제 비용 승자는 여전히 `Neon (Low)` 단독:** 같은 `2/3`(순수 실패 `1/2` 구제)를 달성하면서도 **`Neon (Low)` 단독(`$1.1376`)이 `Neon (Med) spec → Flash`(`$1.6527`)보다 `31.2%` 저렴**했고(실패 2건 기준 `$0.7586` vs `$0.8318`), 심지어 `Helium (High)` 단독(`$1.1572`, `1/3`)보다도 저렴하면서 더 높은 점수를 냈다.
3. **`configure-git-webserver`는 4개 구성 전멸(`0/4`):** SSH `expect` 비대화형 비밀번호 로그인 + bare git `post-receive` 훅 + `nginx` 서빙 동시 정합성 문제로, 향후 컨테이너 상태 진단형 백지 과제의 상위 변별 문항으로 보존한다.

---

## 3. Stage 2 — `SWE-bench Pro V2 HARD-51` 미검증 5레포 10과제 (No-`plan` A/B + `Helium High` 승격)

기존에 한 번도 측정하지 않은 5개 대형 기업 저장소(`gravitational/teleport`, `element-hq/element-web`, `future-architect/vuls`, `internetarchive/openlibrary`, `protonmail/webclients`)에서 각 2과제씩 총 10과제(수정 정답 파일 `4`–`13`개)를 **`plan` 없이** `vanilla-flash` vs `thin-flash-guards`로 1:1 대조했다.

| 태스크 (레포 · 언어 · `gold` 파일) | `vanilla-flash` (No-Harness) | `thin-flash-guards` (`AGENTS.md` + 14스킬 + `edit-lint`) | 승격 (`Helium High` 단독) |
| :--- | :---: | :---: | :---: |
| `teleport-go-1` (`teleport`, Go) | **PASS** · `$0.0271` · `304.4s` · `18`스텝 | **PASS** · `$0.0315` · `712.7s` · `27`스텝 | — |
| `teleport-go-2` (`teleport`, Go) | **PASS** · `$0.0365` · `441.0s` · `21`스텝 | **FAIL** · `$0.0242` · `471.7s` · `14`스텝 | — |
| `element-ts-1` (`element-web`, TS) | **PASS** · `$0.0355` · `338.7s` · `23`스텝 | **PASS** · `$0.0435` · `445.1s` · `29`스텝 | — |
| `element-ts-2` (`element-web`, TS) | **PASS** · `$0.0348` · `321.5s` · `29`스텝 | **PASS** · `$0.0478` · `419.2s` · `36`스텝 | — |
| `vuls-go-1` (`vuls`, Go, 5파일) | **PASS** · `$0.0623` · `352.6s` · `34`스텝 | **PASS** · `$0.0580` · `530.2s` · `28`스텝 | — |
| `vuls-go-2` (`vuls`, Go, 6파일) | **PASS** · `$0.0298` · `362.2s` · `29`스텝 | **PASS** · `$0.0226` · `271.7s` · `24`스텝 | — |
| `openlib-py-1` (`openlibrary`, Py, 5파일) | **PASS** · `$0.0231` · `120.2s` · `18`스텝 | **PASS** · `$0.0283` · `156.5s` · `22`스텝 | — |
| `openlib-py-2` (`openlibrary`, Py, 6파일) | **FAIL** (`50/64`, `TO`) · `$0.1768` · `1200s` | **FAIL** (`50/64`) · `$0.1007` · `631.8s` | **PASS (`64/64`)** · `$1.2224` · `393.0s` |
| `proton-ts-1` (`webclients`, TS, 13파일) | **PASS** · `$0.0326` · `266.6s` · `32`스텝 | **PASS** · `$0.0375` · `302.9s` · `24`스텝 | — |
| `proton-ts-2` (`webclients`, TS, 11파일) | **PASS** · `$0.0967` · `875.6s` · `50`스텝 | **PASS** · `$0.1011` · `833.0s` · `65`스텝 | — |
| **합계 (10과제)** | **`9/10 (90.0%)`** · `$0.5552` (`CoP $0.0617`, `76.4분`) | **`8/10 (80.0%)`** · `$0.4951` (`CoP $0.0619`, `79.6분`) | **2단 합산 `10/10 (100%)` · `$1.7776`** |

**Stage 2 핵심 결론:**
1. **11개 대형 기업 저장소 16과제 기준 2단 사다리 `16/16 (100.0%)` 달성:** 기존 6레포(`6/6`, `$0.2846`)와 합산하면 **No-Harness `DeepSeek Flash#high` 단독이 `15/16 (93.8%)`을 단 `$0.8398` (`CoP $0.0560`)** 에 통과했고, 유일한 동시 실패 건(`openlib-py-2`, 양 Flash `50/64`)을 **1차 단일 승격 `Helium (High)`(`$1.2224`, `393s`)이 원샷 `64/64` 통과**시켜 `plan`/오케스트레이터 없이 **`16/16 (100%)`을 총 `$2.0622`(`CoP $0.1289`)** 로 마감했다.
2. **`thin-flash-guards`의 구조적 세금과 멀티파일 역효과 확정:**
   - 해결률은 **`90% → 80%` (`-10.0%p`)** 하락(`teleport-go-2` 조기 종료 실패).
   - 동시 통과 8과제 대응 비교에서 `thin-flash-guards`는 `vanilla-flash` 대비 **비용 `+8.3%` (`$0.3702` vs `$0.3419`), 소요 시간 `+24.8%` (`61.2분` vs `49.0분`), 스텝 `+9.4%` (`255` vs `233`)** 로 전 항목 열세였다.
   - 코드 포렌식 결과 원인은 두 가지다: ① 매 턴 **`AGENTS.md`(`7.3 KB`) + 14개 스킬 카탈로그 + 플러그인 스키마`가 `+5.2k`–`+6.2k` 토큰의 고정 프롬프트 세금**을 부과하고, ② 멀티파일 순차 편집 도중 **`edit-lint`의 포매터·스타일 경고(`gofmt -l`, `eslint`)가 매 편집마다 끼어들어 불필요한 왕복 스텝과 조기 포기**를 유발했다.

---

## 4. Stage 3 — 신규 외부 벤치마크 2종 (`SWE-bench-Live` · `FeatureBench`)

신규 어댑터 [swebench_live.py](../../bench/adapters/swebench_live.py)와 [featurebench.py](../../bench/adapters/featurebench.py)를 구현하고 양쪽 모두 `nop=False` / `gold=True` 오라클 검증을 통과시킨 뒤 실행했다.

### 4-1. Stage 3A: `SWE-bench-Live` (2025년 8월 컷오프 이후 최신 PR 4종)

| 비교군 (Arm) | 통과율 | 과제별 결과 (`openai-agents-1619` / `a2a-443` / `authlib-802` / `privacyidea-4542`) | 총 비용 | 비고 |
| :--- | :---: | :---: | ---: | :--- |
| **`vanilla-flash`** | **`2/4 (50.0%)`** | **PASS** (`$0.0086`) / **PASS** (`$0.0219`) / FAIL (`$0.0203`) / FAIL (`$0.0118`) | **`$0.0627`** | `CoP $0.0313`, `19.1분` |
| **`thin-flash-guards`** | **`2/4 (50.0%)`** | **PASS** (`$0.0126`) / **PASS** (`$0.0173`) / FAIL (`$0.0277`) / FAIL (`$0.0159`) | `$0.0735` | `+0.0%p`, 비용 **`+17.4%`** (`KEEP_SIMPLER`) |
| **승격: `Helium (High)` 단독** *(실패 2건)* | **`1/2 (50.0%)`** | — / — / **PASS** (`$1.0317`, `551s`) / FAIL (`$0.2612`, `1/3 F2P`) | **`$1.2929`** | `Neon Med→Flash` 대비 **`30.1%` 저렴** |
| **승격: `Neon (Med) spec → Flash`** *(실패 2건)* | **`1/2 (50.0%)`** | — / — / **PASS** (`$1.2637`, impl `$0.0167`) / FAIL (`$0.5870`, `1/3 F2P`) | `$1.8508` | 동률 구제, 비용 `+43.2%` |

- 최신 2025년 8월 PR에서도 **`vanilla-flash` → 실패 시 1차 `Helium (High)` 단독 승격** 조합이 **`3/4 (75.0%)`을 `$1.3556`** 에 달성하며, `Neon (Med) spec → Flash` 하네스(`3/4`, `$1.9135`)와 같은 통과율을 **`29.2%` 낮은 비용**으로 끊었다.

### 4-2. Stage 3B: `FeatureBench` `lite` (CPU 전용 멀티파일 신규 기능 구현 4종)

| 태스크 (레포 · 수정 규모) | 결과 | 비용 | 소요 시간 | 스텝 / 수정 파일 | 테스트 상세 |
| :--- | :---: | ---: | ---: | ---: | :--- |
| `mlflow-validation` (`mlflow`) | **PASS** | `$0.0149` | `57.6s` | `14` / `3` | F2P `11/11`, P2P `54/54` |
| `xarray-backends_chunks` (`xarray`) | **FAIL** | `$0.0564` | `616.7s` | `33` / `2` | F2P `9/18`, P2P `101/101` |
| `pydantic-deprecated_fields` (`pydantic`) | **PASS** | `$0.2430` | `1352.1s` | `139` / `8` | `F2P_RC=0`, `P2P_RC=0` (`pytest-pretty`) |
| `sphinx-domain_c` (`sphinx`) | **PASS** | `$0.2577` | `1321.5s` | `191` / `8` | F2P `35/35`, P2P `81/81` |
| **합계 (`vanilla-flash` 단독)** | **`3/4 (75.0%)`** | **`$0.5720`** | **`55.8분`** | **CoP `$0.1907`** | `125.8 GB` 이미지 전량 순차 자동 `rmi` |

- `pydantic` 내부 8파일(`139`스텝)과 `sphinx` C 도메인 8파일(`191`스텝) 같은 본격적 신규 기능 개발에서도 **No-Harness `DeepSeek v4.1 Flash#high` 단독이 `3/4 (75.0%)`을 단 `$0.5720`** 에 완주했다.

---

## 5. 캠페인 도중 적발·수정한 벤치마크 계측 결함 3건

모든 실패 실행의 `output_tail`과 `details`를 전수 검수한 덕분에 치명적 오판 3건을 사전에 차단하고 어댑터에 영구 반영했다.

1. **`tbench.py` 600초 채점기 하드코딩 타임아웃 ([tbench.py](../../bench/adapters/tbench.py)):** `fix-ocaml-gc`(`task.toml` 공식 `3600s`)와 `torch-pipeline-parallelism`(`900s`)이 전체 빌드·`uvx torch==2.7.0` 다운로드 도중 600초에 강제 중단되어 4개 arm 모두 거짓 `FAIL`로 기록됐던 결함을 수정해 `[verifier].timeout_sec`을 그대로 준수하도록 교정했다.
2. **`featurebench.py` `pytest-pretty` 출력 오판 ([featurebench.py](../../bench/adapters/featurebench.py)):** `pydantic` 컨테이너의 `pytest-pretty`가 `PASSED <nodeid>` 행을 생략해 `F2P_RC=0`·`P2P_RC=0` 통과 건을 `f2p_passed=0`으로 거짓 실패 처리하던 파서를 수정하고 [test_new_adapters.py](../../bench/tests/test_new_adapters.py)에 회귀 테스트를 추가했다.
3. **`swebench_live` Docker 인프라 오염 정화 ([base.py](../../bench/adapters/base.py)):** `docker info` 10초 타임아웃(`45s`로 상향)과 디스크 경합 I/O 오류로 실패 처리된 `thin-flash-guards` 2건(`a2a-python-443`, `authlib-802`)을 포렌식으로 적발·삭제하고 클린 재실행해 `a2a-python-443`이 정상 `PASS`임을 복원했다.

---

## 6. 759트라이얼 종합 최종 라우팅 · 하네스 다이어트 결론

4단계 캠페인(58트라이얼)으로 701트라이얼 재감사의 마지막 공백까지 모두 채워졌다. 최종 실전 사다리는 **3단 단일 모델 우선 + 조건부 하네스 활성화**로 확정된다.

| 단계 | 적용 조건 | 기본 모델 · 구성 | 759트라이얼 실측 근거 |
| :--- | :--- | :--- | :--- |
| **Tier 1 (일상 기본, 85%+)** | 명세·이슈가 구체적이거나 테스트 피드백이 있는 구현 (대형 멀티파일 포함) | **`DeepSeek v4.1 Flash#high` 단일 `build`** (`plan` 생략 + `0ms` 안전 가드 + 노이즈 제거된 치명 오류 전용 `edit-lint`) | `Pro` 11레포 `15/16 (93.8%, $0.84)`, `TB-2.0 Hard` `10/12 (83.3%, $0.23)`, `FeatureBench` `3/4 (75%, $0.57)` |
| **Tier 2 (1차 단일 승격)** | Tier 1이 테스트 실패·타임아웃한 실전 저장소 PR / 멀티파일 구현 | **`Helium (High)` 단독** (오케스트레이터·`plan` 없이 단일 세션 승격) | `Pro` `openlib-py-2` `64/64 PASS` (`$1.22`), `SWE-bench-Live` `authlib-802` `PASS` (`$1.03`, 하네스 대비 `-18%`) |
| **Tier 3 (심층 알고리즘·모호 백지 설계)** | Tier 1·2 모두 실패한 심층 시스템/알고리즘 난제 또는 한두 문장 백지 설계 | **단일 과제: `Neon (Low)` 단독**<br>**병렬 멀티 PR/Worktree 분할 시만:** `Neon (Low/Med)` 읽기 전용 `spec.md` → `DeepSeek Flash` 구현 + 고위험 한정 이종 `evaluator` 1회 | `TB-2.0 Hard` `torch-pp`에서 `Flash`·`Helium High` 실패를 `Neon Low`(`$1.14`)와 `Neon Med→Flash`(`$1.65`)가 모두 구제, 단일 과제는 `Neon Low` `-31.2%` 우위 |
