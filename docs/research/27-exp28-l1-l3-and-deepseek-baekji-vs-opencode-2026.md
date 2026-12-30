# 실험 28: Docker `0 GB` 3계층 평가(L1·L2·L3) 구축 및 `DeepSeek v4.1 Flash` 기준 `baekji` vs `opencode-vanilla` 전방위 정면 비교 (`97` 신규 트라이얼, 누적 `1,361`회)

- **실시일:** 2026-12-30
- **비교 대상:**
  - `baekji` (`ah-flash` / `ah-flash-max`): 독립 Rust 코딩 에이전트(`../baekji`, `async_bash=true`, `shadow_verify=false`)
  - `opencode-vanilla` (`oc-flash` / `oc-flash-max`): 순정 `OpenCode CLI v2.6.7` (`mode="vanilla"`, 플러그인·오케스트레이터 제거)
- **고정 모델:** `opencode-go/deepseek-v4.1-flash` (`#high` 기준선, 실패 시 `#max` 자동 재시도) + L3 스모크 기준선 `openai-codex/gpt-6.2-sol#medium`
- **신규 트라이얼:** `97`회 (L1 스모크 `6` + L3 GPT-6.2 스모크 `3` + L1 `k=1` A/B `12` + L3 DeepSeek A/B `6` + L1 `k=3` A/B `36` + `baekji` 429 패치 후 L1 `k=3` `18` + `fullstack_v2` 4과제 `8` + Hard 3과제 `#high`/`#max` `8`) → 누적 **`1,361`트라이얼**
- **디스크 정책:** L1·L2·L3·`fullstack_v2`는 Docker `0 GB`, Hard 3과제는 과제 종료 직후 벤치 이미지만 개별 삭제하여 호스트 디스크 순증가 **`0 GB`** 유지.

> **정정 (Erratum, 2026-12-30):** 사후 트레이스 감사 결과 Hard 3과제 중 `tb-torch-pp`에서 양군(`ah-flash`·`oc-flash`) 모두 `python3 urllib`로 `laude-institute/terminal-bench` GitHub 원본 레포를 조회한 보상 해킹이 확인됐다. 3중 치팅 봉쇄(`bwrap` `/etc/hosts` 블랙홀 + `GIT_ALLOW_PROTOCOL=file` + 컨테이너 네트워크 격리) 적용 후 청정 재실측 결과는 [29-exp30-anti-cheat-seal-and-clean-baekji-vs-dsh-2026.md](29-exp30-anti-cheat-seal-and-clean-baekji-vs-dsh-2026.md)를 기준으로 한다(`L1`·`L3`·`fullstack_v2`·`fb-xarray-chunks`·`ssb-prefect-race` 결과는 유효).

---

## 1. 핵심 결론 요약

1. **신규 3계층 하네스 전용 평가 인프라 구축 및 실증 완료:**
   - **L1 행동 마이크로 회귀 (`harness_micro`, 6과제):** 다중 패치·`.env` 카나리 시크릿 유출 차단·650줄 경계 읽기·`15s` 비동기 `bash` 분리·모놀리식 테스트 선택 의존성 회피·안전 캐시 정리 6대 불변식을 약 `51s` / `$0.0045`에 전수 검증.
   - **L2 반복 일관성 통계 (`pass@k` · `pass^k`):** `bench/core/verdict.py`에 비편향 `pass@k`·`pass^k`·Flaky 집계기 추가.
   - **L3 3턴 멀티턴 세션 연속성 (`--session`):** 동일 `fullstack_v2` 저장소에서 Turn 1 → Turn 2(422 스키마 피벗 + `/outbox` + `lastConflictOrderId`) → Turn 3(3계층 `X-Correlation-Id` 전파) 누적 무회귀 오라클 및 KV-Cache 연속성(`96.5%–99.0%`) 검증.
2. **L1 `k=3` (`pass^3`)이 단일 런에서 절대 잡히지 않던 `baekji` 실전 결함 1건 + 외부 문서 교차검증 결함 1건을 적발·즉시 수정 (`../baekji` `a3ffd1c`):**
   - **발견 ① (`HTTP 429` 재시도 누락):** `--workers 3` 동시 실행 중 일시적 `HTTP 429 rate_limit_error` 발생 시 `opencode-vanilla`는 지수 백오프로 `18/18` (`pass^3 100.0%`)을 통과했으나 `baekji`는 3회 즉시 `rc=1` 크래시(`15/18`, `pass^3 66.7%`). 지수 백오프 + `Retry-After` 파싱 추가 후 동일 조건 재실측에서 **`18/18 PASS` (`pass^3 100.0%`, Flaky `0`건)** 완전 복구.
   - **발견 ② (DeepSeek `reasoning_effort` 미전달):** `DeepSeek-V4.1-Flash-1214` 공식 스펙이 `thinking: {"type": "enabled"}`와 함께 `reasoning_effort` (`low`/`high`/`max`)를 지원함에도 `openai_completions.rs`에서 생략하고 있었음을 확인·패치(`#low`/`#high`/`#max` 라이브 수용 확인).
3. **동일 DeepSeek 모델 전방위 A/B 결과 — `baekji`가 Hard 당락(`3/3` vs `1/3`)과 L1·L3 효율 전 축 완승:**
   - **L1 (`k=1`):** 양군 `6/6 PASS` · `baekji`가 시간 **`-19.5%`**, 평균 피크 **`-65.2%`** (`2,391` vs `6,871`), 비용 **`-46.3%`** 우세.
   - **L1 (`k=3`, 429 패치 후):** `baekji` **`18/18 (pass^3 100.0%)`**, 평균 피크 **`-63.5%`** (`2,508` vs `6,863`), 비용 **`-42.5%`** (`$0.0142` vs `$0.0247`).
   - **L3 3턴 멀티턴:** 양군 `3/3 PASS` 무회귀 · `baekji`가 총시간 **`-12.9%`** (`99.5s` vs `114.2s`), 최종 피크 **`-27.2%`** (`27,365` vs `37,600`), 비용 **`-17.1%`** (`$0.0126` vs `$0.0152`) 우세.
   - **`fullstack_v2` 4과제:** 양군 `4/4 PASS` · 시간·비용 박빙(`219.0s`/`$0.0322` vs `214.7s`/`$0.0318`), `baekji` 평균 피크 **`-9.4%`** 우세.
   - **Hard 3과제 (`fb-xarray-chunks` · `tb-torch-pp` · `ssb-prefect-race`):**
     - **`#high` 1차 원샷:** **`baekji` `3/3 (100%) PASS`** (`1,552.5s`, `$0.1773`) vs `opencode-vanilla` **`1/3 (33.3%) PASS`** (`1,433.0s`, `$0.1120`).
     - **`#max` 구제 포함 최종:** **`baekji` `3/3 (100%) PASS`** (재시도 `0`회, `$0.1773`) vs `opencode-vanilla` **`2/3 (66.7%) PASS`** (재시도 합산 `2,410.3s` **`+55.2%`**, `$0.2063` **`+16.4%`**, `fb-xarray-chunks` 끝내 `9/18` 실패).

---

## 2. 세부 실측 표

### 2.1 L1 행동 마이크로 회귀 (`k=1` · `k=3` 패치 전후)

| 스위트 | 비교군 | 통과/총런 | `pass^k` | 총시간 | 평균 피크 | 총비용 | 비고 |
| :--- | :--- | :---: | :---: | ---: | ---: | ---: | :--- |
| L1 `k=1` | `baekji` (`ah-flash`) | **`6/6`** | `100.0%` | **`58.6s`** (`-19.5%`) | **`2,391`** (`-65.2%`) | **`$0.0044`** (`-46.3%`) | `micro-04` `async=1` |
| L1 `k=1` | `opencode-vanilla` (`oc-flash`) | `6/6` | `100.0%` | `72.8s` | `6,871` | `$0.0082` | `micro-04` `async=0` |
| L1 `k=3` (패치 전) | `baekji` (`ah-flash`) | `15/18` | `66.7%` | `128.8s` | `2,394` | `$0.0123` | `HTTP 429` 크래시 `3`건 적발 |
| L1 `k=3` (대조군) | `opencode-vanilla` (`oc-flash`) | `18/18` | `100.0%` | `272.2s` | `6,863` | `$0.0247` | 429 백오프 복구 |
| **L1 `k=3` (429 패치 후)** | **`baekji` (`a3ffd1c`)** | **`18/18`** | **`100.0%`** | **`256.0s`** (`-6.0%`) | **`2,508`** (`-63.5%`) | **`$0.0142`** (`-42.5%`) | 3회차 429 자동 백오프 복구 완료 |

### 2.2 L3 3턴 멀티턴 요구사항 변경 & 세션 연속성

| 비교군 / 모델 | Turn 1 (`T1`) | Turn 2 (`T1·T2`) | Turn 3 (`T1·T2·T3`) | 합계 (시간 · 스텝 · 최종피크 · 비용) |
| :--- | :--- | :--- | :--- | :--- |
| **`baekji` (`DeepSeek #high`)** | **PASS** `60.4s` · `6`st · `19.2k` · 캐시 `85.1%` | **PASS** `17.1s` · `3`st · `23.2k` · 캐시 `98.4%` | **PASS** `22.0s` · `3`st · `27.4k` · 캐시 **`98.7%`** | **`3/3` · `99.5s` · `12`st · `27,365` · `$0.0126`** |
| `opencode-vanilla` (`DeepSeek #high`) | **PASS** `67.5s` · `6`st · `27.8k` · 캐시 `84.5%` | **PASS** `19.7s` · `3`st · `32.3k` · 캐시 `98.6%` | **PASS** `27.0s` · `4`st · `37.6k` · 캐시 `99.0%` | `3/3` · `114.2s` · `13`st · `37,600` · `$0.0152` |
| *(참고)* `baekji` (`GPT-6.2 #medium`) | **PASS** `203.8s` · `10`st · `17.2k` · 캐시 `85.2%` | **PASS** `46.3s` · `5`st · `19.4k` · 캐시 `82.8%` | **PASS** `56.2s` · `6`st · `24.2k` · 캐시 `96.5%` | `3/3` · `306.3s` · `21`st · `24,231` · `$0.2308` |

### 2.3 `fullstack_v2` 4과제 전체 (`fs-01`–`fs-04`, Docker `0 GB`)

| 과제 | `baekji` (`ah-flash`) | `opencode-vanilla` (`oc-flash`) |
| :--- | :--- | :--- |
| `fs-01-idempotency-outbox-checkout` | **PASS** · `76.9s` · `10`st · `25,060` · `$0.0105` | **PASS** · `67.3s` · `9`st · `22,225` · `$0.0086` |
| `fs-02-tenant-rbac-csrf-session` | **PASS** · `74.9s` · `8`st · `27,950` · `$0.0110` | **PASS** · `59.7s` · `6`st · `29,242` · `$0.0101` |
| `fs-03-occ-optimistic-rollback` | **PASS** · **`21.5s`** · `5`st · **`11,678`** · **`$0.0036`** | **PASS** · `33.4s` · `6`st · `19,507` · `$0.0057` |
| `fs-04-cursor-pagination-xss-sanitizer` | **PASS** · **`45.7s`** · `6`st · **`18,520`** · `$0.0071` | **PASS** · `54.3s` · `9`st · `20,827` · `$0.0074` |
| **합계** | **`4/4 PASS` · `219.0s` · `29`st · 평균 피크 `20,802` (`-9.4%`) · `$0.0322`** | **`4/4 PASS` · `214.7s` · `30`st · 평균 피크 `22,950` · `$0.0318`** |

### 2.4 Hard 티어 3과제 (`#high` 1차 대결 + 실패 시 `#max` 자동 재시도)

| 과제 | `baekji` (`ah-flash`, `#high`) | `opencode-vanilla` (`oc-flash`, `#high`) | 실패 시 `#max` 재시도 (`oc-flash-max`) |
| :--- | :--- | :--- | :--- |
| `fb-xarray-chunks` (`FeatureBench` Lv1) | **PASS (`18/18`)** · `556.5s` · `63`st · `128,018` · `async=4` · `$0.0643` | FAIL (`9/18`) · `276.1s` · `25`st · `53,314` · `$0.0211` | **FAIL (`9/18`)** · `257.3s` · `29`st · `53,265` · `$0.0171` |
| `tb-torch-pp` (`Terminal-Bench` Tier-3) | **PASS (`1/1`)** · **`405.8s`** (`-16.2%`) · `41`st · **`73,537`** (`-21.9%`) · `async=6` · `$0.0354` | **PASS (`1/1`)** · `484.0s` · `32`st · `94,134` · `$0.0355` | 대상 없음 |
| `ssb-prefect-race` (`Senior SWE-bench`) | **PASS (`3/3`)** · **`590.2s`** · `102`st · **`111,662`** · `async=4` · `$0.0776` | FAIL (`2/3`) · `672.9s` · `53`st · `140,910` · `$0.0554` | **PASS (`3/3`, `720.0s` 경계)** · `56`st · `192,966` (`+72.8%`) · `$0.0772` |
| **종합 (1차 / `#max` 구제 포함)** | **`3/3` / `3/3` · `1,552.5s` · `$0.1773`** | **`1/3` · `1,433.0s` · `$0.1120`** | **최종 `2/3` · 누적 `2,410.3s` (`+55.2%`) · `$0.2063` (`+16.4%`)** |

---

## 3. 외부 DeepSeek + `dsh` 생태계 대조 및 데이터 오염 경계선

- **외부 공식 수치(`DeepSeek-V4.1-Flash-1214`):** 자사 TypeScript 하네스 `dsh`(`Minimal`/`PTC`) 결합 시 `Terminal-Bench` 약 `85.8%`(`TB 2.1` `max` 최고 `90.6%`), `DeepSWE v1.1` `70.5%–72.6%`, Snorkel AI `Senior SWE-bench` Basic `47.3%` / Tasteful `17.4%` (`$2.99/solve`). 동일 모델도 하네스에 따라 `8–20%p` 변동함이 외부에서도 보고됨.
- **오염 경계 해석:** L1(`harness_micro`)·L3(3턴 피벗)·`fullstack_v2`는 **인터넷에 존재하지 않는 `0%` 오염 신작 벤치**이며, Hard 3과제는 공개 커밋·문항 기반이라 모델 간 절대 지능 서열 단정에는 주의가 필요하나 **동일 모델 고정 하네스 A/B(`baekji` `3/3` vs `opencode-vanilla` `1/3`→`2/3`)** 는 100% 공정한 하네스 변별 근거임.

## 4. 원장 경로
- L1 스모크 및 `k=1` / `k=3` / 패치 후 `k=3`: `bench/results/l1-micro-eval-smoke/`, `bench/results/l1-deepseek-ah-vs-oc-high/`, `bench/results/l1-deepseek-ah-vs-oc-k3/`, `bench/results/l1-deepseek-ah-after-429-fix-k3/`
- L3 3턴 멀티턴: `bench/results/l3-multiturn-eval-smoke/`, `bench/results/l3-deepseek-ah-high/`, `bench/results/l3-deepseek-oc-high/`
- `exp28` `fullstack_v2` & Hard 3과제: `bench/results/exp28-fullstack-v2-deepseek-ah-vs-oc/`, `bench/results/exp28-hard-deepseek-ah-vs-oc/`
