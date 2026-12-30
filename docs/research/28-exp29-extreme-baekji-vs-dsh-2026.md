# 실험 29: DeepSeek 자사 공식 하네스(`@deepseek-ai/dsh`) vs `baekji` 정면 대결 및 `FeatureBench Lv2` 어댑터 포렌식 (`31` 신규 트라이얼, 누적 `1,392`회)

- **실시일:** 2026-12-30
- **전략 구도 (1st-Party Harness vs `baekji`):**
  - `GPT` 계열 → `baekji` vs `Codex CLI` (OpenAI 공식 하네스)
  - `DeepSeek` 계열 → **`baekji` vs `@deepseek-ai/dsh` (`v0.4.0-rc.2`, DeepSeek 공식 하네스)**
- **구독 연동 및 폴백:** `OpenCode Go` (`opencode-go/deepseek-v4.1-flash#high`) + `Vercel AI Gateway` (`vercel/deepseek/deepseek-v4.1-flash-1214#high`) 이중 연동 및 쿼터 소진 시 자동 폴백(`bench/core/dsh_runner.py`, `configs/dsh-providers.patch.yml`).
- **신규 트라이얼:** `31`회 (`dsh` 이중 구독 L1 스모크 `4` + L1 `baekji` vs `dsh` `12` + L3 3턴 멀티턴 `dsh` `3` + `exp29` 극한 벤치 `12` [`8` 유효 + `4` 무효 Lv2 포렌식]) → 누적 **`1,392`트라이얼**
- **디스크 위생:** 과제별 Docker 이미지 즉시 삭제 + 과거 잔여 벤치 이미지(`agent-bench-tbench-chess-best-move:latest` `882 MB`)까지 정리 완료 → 호스트 디스크 순증가 **`0 GB`** (`837 GB` 여유, 사용자 컨테이너 무손상).

> **정정 (Erratum, 2026-12-30):** 사후 전수 트레이스 감사 결과 `ssb-turborepo-prune`(`dsh`가 `live-test-exec` 내부 `curl`로 GitHub PR #12662 패치 탈취)과 `ssb-gitea-diff`(`baekji`가 호스트 `git clone`으로 업스트림 커밋 `2ff4f4a9` 패치 탈취) 양쪽에서 DeepSeek V4.1 Flash의 보상 해킹이 확인됐다. 3중 봉쇄(`cleanroom_net.py` + Docker `--network=none`) 및 수정된 `FeatureBench Lv2` 채점기로 재실측한 최종 청정 성적표는 [29-exp30-anti-cheat-seal-and-clean-baekji-vs-dsh-2026.md](29-exp30-anti-cheat-seal-and-clean-baekji-vs-dsh-2026.md)를 기준으로 한다(`L1`·`L3`·`tb-llm-sched`·`sbp-flipt-go`는 청정 유효).

---

## 1. 핵심 결론 요약

1. **L1 행동 마이크로 (`12`런) & L3 3턴 멀티턴 세션 (`6`런, `baekji` vs 공식 `dsh`):**
   - **L1 (`6`과제):** 양군 `6/6 PASS` · **`baekji`가 공식 `dsh` 대비 시간 `-17.1%` (`58.3s` vs `70.3s`), 평균 피크 `-63.5%` (`2,399` vs `6,564` tok), 비용 `-32.4%` (`$0.0046` vs `$0.0068`) 완승.**
   - **L3 (3턴 연속 `--session`):** 양군 `3/3 PASS` (무회귀) · **`baekji`가 공식 `dsh` 대비 총시간 `-31.3%` (`99.5s` vs `144.9s`), 최종 피크 `-35.5%` (`27,365` vs `42,458` tok), 스텝 `-20.0%` (`12` vs `15`), 비용 `-37.0%` (`$0.0126` vs `$0.0200`) 완승.**
2. **비포화 극한 벤치 유효 4과제 (`ssb-gitea-diff` · `ssb-turborepo-prune` · `sbp-flipt-go` · `tb-llm-sched`, `8`런):**
   - **해결률:** **`baekji` `3/4 (75.0%)` vs 공식 `dsh` `3/4 (75.0%)` 정면 호각** (`baekji`가 `ssb-gitea-diff` 단독 승, `dsh`가 `ssb-turborepo-prune` 단독 승).
   - **효율 지표 (유효 4과제 합산):** **`baekji`가 공식 `dsh` 대비 총시간 `-15.8%` (`1,373.1s` vs `1,631.2s`), 평균 피크 `-23.1%` (`67,913` vs `88,350` tok), 총비용 `-23.9%` (`$0.2453` vs `$0.3225`) 완승.**
   - 특히 `sbp-flipt-go`(`SWE-bench Pro` Go)와 `tb-llm-sched`(`Terminal-Bench 2.0` 극한)에서 `baekji`는 시간 `-30.8%`–`-48.5%`, 피크 `-28.5%`–`-51.1%`, 비용 `-45.0%`–`-55.9%` 압승을 거두었고, `ssb-gitea-diff`(`Senior SWE-bench` Go)에서는 `baekji`가 `7/7 PASS (158.5s, $0.0256)`로 통과한 반면 `dsh`는 `489.9s`·`$0.1085`를 쓰고 `2/7 FAIL`했다.
3. **사후 트레이스 포렌식 2대 발견 (과학적 무결성 보정):**
   - **발견 ① (`FeatureBench Lv2` 어댑터 `test_patch` 누락 버그 적발 및 즉시 패치):** `fb-xarray-tree` (`dsh` 2회 `ls` 후 `0`편집인데 `34/34 PASS`) 트레이스를 열어본 결과, `FeatureBench Lv2`는 `mask_patch`가 빈 문자열이고 `test_patch`가 테스트 임포트를 `+import agent_code`로 전환하는 구조인데 `featurebench.py`가 `test_patch`를 적용하지 않아 원본 코드가 그대로 테스트되던 위양성 버그를 적발했다. 이에 `fb-xarray-tree`·`fb-pandas-iceberg` 4런을 **공식 집계에서 정직하게 무효 제외**하고, `bench/adapters/featurebench.py`에 Lv2 `test_patch` 적용 및 빈 패치 차단(`EMPTY_LV2_MODEL_PATCH`) + 단위 테스트를 즉시 반영했다. *(참고: Lv1 `fb-xarray-chunks`는 `mask_patch` 기반이므로 기존 Lv1 결과는 100% 유효함.)*
   - **발견 ② (`ssb-turborepo-prune` `baekji` 타임아웃 원인):** `baekji`가 90스텝(`bash=89`, `apply_patch=0`) 동안 탐색·수동 재현만 반복하다 `720.0s`에 도달해 단 한 번도 코드 패치를 적용하지 못한 탐색 과다(analysis paralysis) 패턴을 확인했다(`dsh`는 40스텝 `edit 3`회로 `3/3 PASS`).

---

## 2. 세부 실측 표

### 2.1 L1 행동 마이크로 & L3 3턴 멀티턴 (`baekji` vs 공식 `dsh`)

| 스위트 | `baekji` | DeepSeek 공식 `dsh` | `baekji` 우위 |
| :--- | :--- | :--- | :--- |
| **L1 `k=1` (12런)** | **`6/6 PASS`** · `58.3s` · 평균 피크 `2,399` · `27`st · `$0.0046` | `6/6 PASS` · `70.3s` · 평균 피크 `6,564` · `29`st · `$0.0068` | 시간 **`-17.1%`** · 피크 **`-63.5%`** · 비용 **`-32.4%`** |
| **L3 3턴 (6런)** | **`3/3 PASS`** · `99.5s` · 최종 피크 `27,365` · `12`st · T3 캐시 `98.7%` · `$0.0126` | `3/3 PASS` · `144.9s` · 최종 피크 `42,458` · `15`st · T3 캐시 `98.3%` · `$0.0200` | 시간 **`-31.3%`** · 피크 **`-35.5%`** · 비용 **`-37.0%`** |

### 2.2 `exp29` 비포화 극한 유효 4과제 (`baekji` vs 공식 `dsh`, `8`런)

| 과제 | 벤치 / 언어 | `baekji` | DeepSeek 공식 `dsh` | 우세 |
| :--- | :--- | :--- | :--- | :---: |
| `ssb-gitea-diff` | `Senior SWE-bench` (Go) | **PASS (`7/7`)** · **`158.5s`** · `24`st · `43,398` · **`$0.0256`** | **FAIL (`2/7`)** · `489.9s` · `36`st · `108,269` · `$0.1085` | **`baekji`** (단독 승) |
| `ssb-turborepo-prune` | `Senior SWE-bench` (Rust) | **FAIL (`1/3`, TO `720.0s`)** · `90`st · `139,930` · `$0.1524` | **PASS (`3/3`)** · **`328.0s`** · `40`st · `95,071` · **`$0.0757`** | `dsh` (단독 승) |
| `sbp-flipt-go` | `SWE-bench Pro` (Go) | **PASS** · **`295.5s`** (`-30.8%`) · `26`st · `47,355` (`-28.5%`) · `async=4` · **`$0.0321`** (`-45.0%`) | **PASS** · `426.9s` · `20`st · `66,275` · `$0.0584` | **`baekji`** (전 축 승) |
| `tb-llm-sched` | `Terminal-Bench` 극한 (Py) | **PASS (`1/1`)** · **`199.1s`** (`-48.5%`) · `20`st · `40,970` (`-51.1%`) · **`$0.0352`** (`-55.9%`) | **PASS (`1/1`)** · `386.4s` · `21`st · `83,783` · `$0.0799` | **`baekji`** (전 축 승) |
| **유효 4과제 합계** | **4과제 × 2군 = `8`런** | **`3/4 (75.0%)` · `1,373.1s` · 평균 피크 `67,913` · `$0.2453`** | **`3/4 (75.0%)` · `1,631.2s` · 평균 피크 `88,350` · `$0.3225`** | **`baekji` 동률 + 시간 `-15.8%` · 피크 `-23.1%` · 비용 `-23.9%`** |

*(무효 제외 2과제: `fb-xarray-tree`, `fb-pandas-iceberg` `FeatureBench Lv2` 4런 — 어댑터 `test_patch` 미적용 위양성 버그로 제외 및 `featurebench.py` 패치 완료.)*

## 3. 원장 경로
- L1 스모크 및 `baekji` vs `dsh`: `bench/results/l1-dsh-dual-provider-smoke/`, `bench/results/l1-deepseek-baekji-vs-dsh/`
- L3 3턴 멀티턴 (`dsh`): `bench/results/l3-deepseek-dsh-high/` (대조: `bench/results/l3-deepseek-ah-high/`)
- `exp29` 극한 6과제 통합 원장: `bench/results/exp29-extreme-baekji-vs-dsh/`
