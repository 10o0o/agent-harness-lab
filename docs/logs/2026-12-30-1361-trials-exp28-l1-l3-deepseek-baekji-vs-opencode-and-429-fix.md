> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# 1,361트라이얼 `exp28`: Docker `0 GB` 3계층 평가(L1·L2·L3) 구축, `DeepSeek v4.1 Flash` `baekji` vs `opencode-vanilla` 전방위 대결, 그리고 `HTTP 429`·`reasoning_effort` 실전 버그 적발 회고

## 1. 배경 및 문제 정의 (Why)

`exp27`까지 누적 `1,264`트라이얼을 통해 `baekji` (구 코드명 `ah`)와 순정 `Codex CLI`·`pi-lean`의 단일 턴 정확도·속도·비용은 충분히 검증되었으나, 2025–2026 코딩 에이전트 하네스 평가 방법론을 재점검해 보니 기존 캠페인에 3가지 공백이 남아 있었다.

1. **초고속 행동 불변식 회귀 스위트 부재(L1):** 시크릿 유출 방지, `15s` 비동기 `bash` 분리, 모놀리식 테스트 선택 의존성 회피 같은 하네스 고유 가드레일을 1분·`$0.005` 미만으로 매 패치마다 회귀 검증할 스위트가 없었다.
2. **반복 시행 일관성 지표(`pass^k`) 부재(L2):** 단발(`k=1`) 통과만 보면 확률적 Flaky 실패나 동시 요청 내성 결함이 가려진다.
3. **멀티턴 요구사항 변경 & 세션 연속성 미검증(L3):** 실무에서는 1턴 구현 직후 스펙이 피벗되고 3계층에 새 요구가 추가되는데, `--session` 재개 시 이전 턴 무회귀와 KV-Cache 유지율을 재는 평가가 없었다.

여기에 초저가 실전 주력 모델인 `DeepSeek v4.1 Flash` (`opencode-go/deepseek-v4.1-flash`) 위에서 독립 저장소(`../baekji`)로 분리된 `baekji`가 순정 `OpenCode CLI v2.6.7` (`opencode-vanilla`) 대비 L1·L3·풀스택·Hard 티어 전 구간에서 어느 정도 격차를 내는지, 그리고 실패한 과제를 `#max`로 승격했을 때 구제가 되는지 정면 비교할 필요가 있었다.

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

- **L1·L2·L3 전부 Docker `0 GB`로 설계:** 기존 대형 Docker 벤치(`FeatureBench`, `Terminal-Bench`)를 매번 돌리면 수십 분과 이미지 정리가 필요하다. L1(`harness_micro`)과 L3(`fullstack_v2` 3턴 세션)은 Python stdlib + Node 22 ESM + SQLite WAL + `bwrap`만으로 100% 결정론적 오라클 채점이 가능하게 설계해 1분–5분 내 반복 실행이 가능하도록 했다.
- **초반 감독으로 L3 오라클 시그니처 불일치 즉시 교정:** 1차 L3 스모크(`GPT-6.2`)에서 Turn 2/3가 실패하자 모델 실패로 단정하지 않고 `score.tail`을 즉시 확인했다. 오라클 코드가 `fullstack_fixtures.py`의 실제 심볼(`AppDatabase`, `FullstackApp`, `CheckoutStore(baseUrl, opts)`) 대신 존재하지 않는 `Database`/`make_handler`/`CheckoutClient`를 호출하던 오라클 버그를 1분 만에 잡아냈고, `test_l1_l3_evals.py`에 베이스라인 `AssertionError`(비-`ImportError`/`TypeError`) 검증을 못 박아 재발을 원천 차단했다.
- **`deepseek-v4-pro` vs `deepseek-v4.1-flash#max` 승격 경로:** `opencode-go/deepseek-v4-pro`는 계정 리전 정책(중국 호스팅 비허용)으로 400 차단됨을 사전 프로브로 확인했다. 따라서 동일 모델 `opencode-go/deepseek-v4.1-flash`에서 `#high` 1차 실행 후 실패한 비교군만 `#max`로 자동 재시도하되, Hard 3과제에서는 과제별 Docker 이미지를 `#max` 재시도까지 마친 직후 즉시 삭제해 호스트 디스크 순증가 `0 GB`를 유지했다.
- **데이터 오염(Contamination) 경계 명시:** L1·L3·`fullstack_v2`는 `0%` 오염 로컬 신작이며, Hard 3과제(`fb-xarray-chunks`, `tb-torch-pp`, `ssb-prefect-race`)는 공개 커밋/문항 기반이므로 모델 간 절대 서열 단정은 경계하되 동일 모델 고정 하네스 A/B 비교 근거로만 사용했다.

---

## 3. 핵심 구현 요약 (How)

### `agent-harness-lab` 저장소 (`5813153`, `23bf28b`, 본 커밋)
- `bench/core/verdict.py`: 비편향 `compute_pass_at_k`, `compute_pass_pow_k`, `summarize_repeated_trials` 추가.
- `bench/adapters/harness_micro.py` & `bench/adapters/__init__.py`: 6개 행동 불변식 시나리오(`micro-01`..`micro-06`) 구현 및 레지스트리 등록.
- `bench/run_l1_micro_eval.py`: `ah-flash`, `ah-flash-max`, `oc-flash`, `oc-flash-max`, `ah-gpt62`, `codex-cli` 비교군과 OpenCode NDJSON `tool_use` 파서·트랜스크립트 시크릿/패키지 설치/비동기 분리 불변식 검사기 구현.
- `bench/run_l3_multiturn_eval.py`: `rust`(`baekji`) 및 `opencode`(`opencode-vanilla` `--session`) 양쪽 3턴 연속 세션 러너 + 누적 무회귀 오라클(`T1`→`T1+T2`→`T1+T2+T3`) 구현.
- `bench/run_exp22_p02_fullstack_v2.py`: `oc-flash` / `oc-flash-max` / `ah-flash-max` 비교군 확장.
- `bench/run_exp28_deepseek_hard_ab.py`: Hard 3과제(`fb-xarray-chunks`, `tb-torch-pp`, `ssb-prefect-race`) `#high` 병렬 대결 + 실패 비교군 한정 `#max` 자동 재시도 + 과제별 이미지 즉시 정리 러너 추가.
- `bench/tests/test_l1_l3_evals.py`: L1/L2/L3 계약 및 오라클 무결성 단위 테스트 6건 추가(전체 `bench/tests` 41건 통과).

### 독립 `baekji` 저장소 (`../baekji`, `a3ffd1c`)
- `crates/baekji-providers/src/openai_completions.rs`: `DeepSeek` 분기에 `thinking: {"type": "enabled"}`와 함께 `reasoning_effort` (`low`/`medium`/`high`/`max`) 동시 전달 + HTTP `429` 응답 `Retry-After` 헤더 파싱 추가.
- `crates/baekji-core/src/agent.rs`: `stream_with_quota_fallback`에 일시적 `ProviderError::RateLimited` 최대 4회 지수 백오프(`1s→2s→4s→8s`, 취소 토큰 존중) 재시도 및 `ScriptedProvider` 단위 테스트 추가(워크스페이스 65/65 테스트 통과 + 릴리스 재빌드).

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 주요 정량 결과 (`97` 신규 트라이얼, 누적 `1,361`회)

| 스위트 | `baekji` (`ah-flash`) | `opencode-vanilla` (`oc-flash`) | 핵심 격차 (`baekji` 기준) |
| :--- | :--- | :--- | :--- |
| **L1 `k=1` (12런)** | **`6/6`** · `58.6s` · 피크 `2,391` · `$0.0044` | `6/6` · `72.8s` · 피크 `6,871` · `$0.0082` | 시간 **`-19.5%`** · 피크 **`-65.2%`** · 비용 **`-46.3%`** |
| **L1 `k=3` 패치 전 (36런)** | `15/18` (`pass^3 66.7%`) · `429` 크래시 `3`건 | **`18/18`** (`pass^3 100.0%`) · `272.2s` · `$0.0247` | **`baekji` 429 재시도 누락 결함 적발!** |
| **L1 `k=3` 패치 후 (18런)** | **`18/18`** (**`pass^3 100.0%`**) · `256.0s` · 피크 `2,508` · `$0.0142` | *(대조군 `18/18` · `272.2s` · 피크 `6,863` · `$0.0247`)* | 3회차 실제 429 자동 복구 · 피크 **`-63.5%`** · 비용 **`-42.5%`** |
| **L3 3턴 멀티턴 (6런)** | **`3/3`** · `99.5s` · `12`st · 최종 피크 `27,365` · T3 캐시 **`98.7%`** · `$0.0126` | `3/3` · `114.2s` · `13`st · 최종 피크 `37,600` · T3 캐시 `99.0%` · `$0.0152` | 시간 **`-12.9%`** · 피크 **`-27.2%`** · 비용 **`-17.1%`** |
| **`fullstack_v2` 4과제 (8런)** | **`4/4`** · `219.0s` · `29`st · 평균 피크 `20,802` · `$0.0322` | `4/4` · `214.7s` · `30`st · 평균 피크 `22,950` · `$0.0318` | 당락 동률 · 평균 피크 **`-9.4%`** |
| **Hard 3과제 (`#high` → `#max`, 8런)** | **`3/3` 원샷 PASS** (재시도 `0`회 · `1,552.5s` · `$0.1773`) | 1차 **`1/3`** → `#max` 구제 후 **`2/3`** (`fb-xarray-chunks` 끝내 `9/18` 실패 · 누적 `2,410.3s` · `$0.2063`) | 원샷 당락 **`+66.7%p`** (`3/3` vs `1/3`), 최종 **`+33.3%p`** · 누적 시간 `-35.6%` · 비용 `-14.1%` |

### 가장 값진 회고 3가지

1. **`pass^3` 반복 평가가 단발 벤치보다 훨씬 강한 버그 탐지기였다:** `k=1`에서는 `baekji`가 6/6 완승해 아무 문제가 없어 보였지만, `k=3` (`--workers 3`)으로 올리자마자 `opencode-vanilla`는 통과하는데 `baekji`만 `HTTP 429`에 즉사하는 진짜 운영 결함이 즉시 드러났다. 패치 직후 동일 `k=3` 재실측에서 3회차 실제 429를 백오프로 자동 통과하며 `pass^3 66.7% → 100.0%`를 수치로 닫은 완벽한 TDD·Eval 루프였다.
2. **DeepSeek 자사 `dsh` 철학과 `baekji`의 구조적 일치:** 외부 생태계 조사에서 `DeepSeek-V4.1-Flash`는 하네스에 따라 점수가 `8–20%p` 요동치며 자사 극경량 `dsh Minimal / PTC`에서 최대 성능이 나온다는 사실이 확인됐다. 극경량 툴셋·15초 비동기 분리·정밀 패치 구조를 가진 `baekji`가 동일 DeepSeek 모델로 `opencode-vanilla`를 Hard 3과제 `3/3` vs `1/3`(구제 후 `2/3`)로 압도한 것은 우연이 아니라 하네스 구조의 승리다.
3. **API 스펙 가정은 반드시 라이브·공식 문서로 교차 검증하라:** 과거 DeepSeek V3.2/R1 관례만 믿고 `thinking: {"type": "enabled"}` 이진 스위치로 굳혀 두었던 분기에서, V4.1-Flash의 `reasoning_effort` (`low`/`high`/`max`) 누락을 외부 벤치마크 조사 도중 포착해 함께 고칠 수 있었다.
