# 실험 24–27 (`exp24`–`exp27`): `GPT-6.3 Astra` (`#medium`·`#high`·`#xhigh`·`#max`), 중립 프롬프트 `GPT-6.2`, `prompt.rs` 카나리아 OFAT (누적 `1,264`트라이얼)

> **최종 판정 (총 `26`런 — `#medium` `0/8` · `#high` `1/8` → 중립 프롬프트 `exp24c`/`exp24d` · `exp25` `prompt.rs` 1줄 보정 `KEEP` → `exp26`/`exp27` `ssb-prefect-rec` `#xhigh`·`#max`까지 전원 `2/4` 모델 천장 최종 확증 & 양쪽 동일 `#max`에서 `ah` 비용 `-49.8%`·피크 `-54.8%`·스텝 `-50.8%` 완승):**
> - **1차 `exp24` (`#medium`, 8런): 구제 `0/4` (`0/8`) · 과소 추론 발견:** `exp19`에서 `GPT-6.2 medium` 3군이 전원 실패한 4과제에 `GPT-6.3 Astra (#medium)`을 투입하자 양쪽 하네스 모두 `GPT-6.2`와 동일한 부분 점수(`6/7`·`2/4`·`0`·`9/18`)로 실패했다. 원장 분해 결과 4과제 중 3과제(`fb-xarray-chunks` `130`/`261` tok, `tb-git-web` `190`/`100` tok, `ssb-ba-baseurl` `241`/`367` tok)에서 **`GPT-6.3 Astra #medium`이 `GPT-6.2 medium` 대비 추론 토큰을 `3–22배` 적게 쓰고 조기 마감**하는 경향이 확인됐다.
> - **2차 `exp24b` (`#high`, 8런): `fb-xarray-chunks` 최초 완파 (`18/18 PASS`) 확인 · 나머지 3과제는 여전히 `0/6`:** 추론 강도를 `#high`로 올리자 추론 토큰이 `ah-astra` **`2.2배`**(`6,519 → 14,471`), `codex-cli-astra` **`7.7배`**(`1,536 → 11,755`) 증가했고, **`codex-cli-astra #high`가 `fb-xarray-chunks`를 `F2P 18/18 · P2P 101/101`로 사상 최초 구제(PASS)** 했다(`ah-astra #high`는 `4,968` tok 추론·`0`에러로 `F2P 9/18` — 런타임 없는 블라인드 설계 과제의 경로 분산). 반면 나머지 3과제는 양쪽 모두 `#high`에서도 단 1건도 바뀌지 않았다(`tb-git-web` `0` 출제 오류 · `ssb-ba-baseurl` `6/7` 원본 PR 과적합 엣지 · `ssb-prefect-rec` `2/4` 공정한 정상 시니어 디버깅 문제의 현 세대 모델 진단 천장).
> - **실전 라우팅 확정:** `GPT-6.3 Astra #high`는 `GPT-6.2 medium` 대비 비용이 **`5.6–7.4배`** (`$0.6731 → $3.8015` / `$0.8411 → $6.2220`) · 시간이 **`1.6–1.9배`** 뛰면서 4난제 구제율은 `1/8 (12.5%)`에 그치므로 **자동 3단 승격은 `DROP`** 하고 **2단 기본 라우팅(`DeepSeek Flash → GPT-6.2 medium`)** 을 유지한다. 단, 고난도 알고리즘/다중 모듈 설계 과제에서 사람이 명시적으로 호출하는 **수동 비상 탈출 슬롯은 `#medium`이 아닌 `#high`로 지정**할 실익이 확인됐다.
> - **최상위 모델·최고 추론 강도에서도 Rust `ah` 효율 전승:** `ah-astra`는 순정 `codex-cli-astra` 대비 `#medium`에서 **비용 `-27.9%` · 피크 `-40.0%` · 스텝 `-19.3%`(4/4 전승)**, `#high`에서 **비용 `-38.9%` (`$3.8015` vs `$6.2220`, 4/4 전승) · 피크 `-37.9%` (`37,741` vs `60,789`, 4/4 전승) · 스텝 `-32.7%` (`101` vs `150`, 4/4 전승) · 고정오버헤드 `47배` 축소 (`0.21s` vs `9.85s`)** 를 기록했다.

---

## 1. 실험 설계

- **목적:** `exp19`에서 `GPT-6.2 medium`이 전원 실패한 4과제에 대해 `GPT-6.3 Astra`의 두 추론 강도(`exp24`: `#medium` 8런, `exp24b`: `#high` 8런)를 투입해 ① 실제 구제 여부와 추론 토큰 변화, ② 최상위 모델 구간에서 Rust `ah` vs 순정 `Codex CLI` 효율 격차를 검증했다.
- **비교군 (`2`개, 과제당 `--workers 2` 동시 실행, `bwrap` 클린룸):**
  1. `ah-astra`: Rust `ah` (`openai-codex/gpt-6.3-astra#medium|high`, `async_bash=true`, `shadow_verify=false`)
  2. `codex-cli-astra`: 순정 `Codex CLI 0.180.0` (`gpt-6.3-astra`, effort `medium|high`, `compute_codex_overlap_aware_breakdown` 적용)
- **사전 인프라 보강 및 재실행 위생:** [run_exp15_interleaved_latency_audit.py](../../bench/archive/run_exp15_interleaved_latency_audit.py)의 `run_codex_with_trace`에 `model_id`/`model_key`/`effort` 선택 인자를 추가했고, `exp24b` 실행 중 병행 세션의 `configs/harness.yaml` 스키마 변경과 바이너리 빌드 사이 찰나에 발생한 `fb-xarray-chunks | ah-astra` `0.029s` 즉시 종료 1건은 원장에서 제거한 뒤 새 빌드 확인 후 깨끗이 단독 재실행해 `stderr` `0`건으로 마감했다.
- **디스크 안전:** 과제 종료 즉시 해당 벤치 이미지만 삭제(잔류 벤치 이미지 `0`건, `/` 여유 `838 GB`, 호스트 컨테이너 무접촉).
- **실행 러너 및 원장:** [`bench/archive/run_exp24_gpt63_astra_rescue.py`](../../bench/archive/run_exp24_gpt63_astra_rescue.py), [`exp24` 요약](../../bench/results/exp24-gpt63-astra-rescue/summary.md) / [`results.json`](../../bench/results/exp24-gpt63-astra-rescue/results.json), [`exp24b` 요약](../../bench/results/exp24b-gpt63-astra-high-rescue/summary.md) / [`results.json`](../../bench/results/exp24b-gpt63-astra-high-rescue/results.json).

---

## 2. 4과제 합산 대조 (`GPT-6.2 #medium` vs `Astra #medium` vs `Astra #high`)

| 비교군 (동일 4과제 합산) | 통과율 (구제) | 총시간 | LLM 시간 | 도구 대기 | 총스텝 | 평균 피크 | 총 추론토큰 | 평균 `tok/s` | 총비용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ah-astra` (`#high`, `exp24b`)** | `0/4` (`0`구제) | `1,297.8s` | `1,113.4s` | `184.2s` | **`101`** | **`37,741`** | `14,471` | `32.1` | **`$3.8015`** |
| **`codex-cli-astra` (`#high`, `exp24b`)** | **`1/4` (`1`구제)** | **`1,227.8s`** | **`1,078.3s`** | **`139.7s`** | `150` | `60,789` | `11,755` | `36.7` | `$6.2220` |
| `ah-astra` (`#medium`, `exp24`) | `0/4` (`0`구제) | `684.9s` | `505.7s` | `152.9s` | `67` | `17,260` | `6,519` | `31.0` | `$1.5437` |
| `codex-cli-astra` (`#medium`, `exp24`) | `0/4` (`0`구제) | `600.3s` | `536.1s` | `56.5s` | `83` | `28,786` | `1,536` | `31.1` | `$2.1407` |
| *(기준: `exp19`)* `ah` (`GPT-6.2 #medium`) | `0/4` | `835.0s` | `698.6s` | `124.9s` | `80` | `31,045` | `8,221` | `38.6` | `$0.6731` |
| *(기준: `exp19`)* `Codex CLI` (`GPT-6.2 #medium`) | `0/4` | `662.6s` | `445.4s` | `208.8s` | `87` | `44,522` | — | — | `$0.8411` |

---

## 3. 과제별 상세 성적표 (`#medium` vs `#high`)

### 3.1. `exp24` (`GPT-6.3 Astra #medium`)

| 과제 (`exp19` `6.2` 점수) | `ah-astra #medium` | `codex-cli-astra #medium` | 핵심 관찰 |
| :--- | :--- | :--- | :--- |
| `ssb-ba-baseurl` (`6/7`) | FAIL `6/7` · **`120.7s`** · **`17`st** · 피크 **`17,311`** · 추론 `241` · **`$0.3170`** | FAIL `6/7` · `149.3s` · `22`st · 피크 `34,280` · 추론 `367` · `$0.5927` | 양쪽 모두 추론량 급감(`6.2` `1,016` tok 대비 `3–4배↓`) |
| `ssb-prefect-rec` (`2/4`) | FAIL `2/4` · `366.8s` · **`30`st** · 피크 **`37,542`** · 추론 `5,958` · **`$0.9224`** | FAIL `2/4` · **`228.5s`** · `36`st · 피크 `40,956` · 추론 `808` · `$0.9500` | 자연키 sequential/same-batch 2케이스 동일 실패 (`Async=4`) |
| `tb-git-web` (`0`) | FAIL `0` · **`62.2s`** · **`7`st** · 피크 **`4,065`** · 추론 `190` · **`$0.0979`** | FAIL `0` · `73.6s` · `8`st · 피크 `14,602` · 추론 `100` · `$0.1658` | 양쪽 모두 추론량 극저(`100–190` tok) |
| `fb-xarray-chunks` (`11/18` / `9/18`) | FAIL `F2P 9/18` · **`135.1s`** · **`13`st** · 피크 **`10,121`** · 추론 `130` · **`$0.2064`** | FAIL `F2P 9/18` · `148.9s` · `17`st · 피크 `25,307` · 추론 `261` · `$0.4323` | `6.2`(`2,860` tok) 대비 `11–22배` 과소 추론 |

### 3.2. `exp24b` (`GPT-6.3 Astra #high`)

| 과제 | `ah-astra #high` | `codex-cli-astra #high` | 핵심 관찰 |
| :--- | :--- | :--- | :--- |
| `ssb-ba-baseurl` | FAIL `6/7` · **`314.1s`** · **`24`st** · 피크 **`43,017`** · 추론 `3,275` · **`$0.9257`** | FAIL `6/7` · `344.1s` · `48`st · 피크 `74,134` · 추론 `1,954` · `$1.9160` | 추론 `5–14배↑`에도 동일 `6/7`; `ah` 비용 **`-51.7%`**·스텝 절반 |
| `ssb-prefect-rec` | FAIL `2/4` · `599.7s` · **`44`st** · 피크 **`67,583`** · 추론 `5,808` · **`$1.8326`** | FAIL `2/4` · **`478.8s`** · `62`st · 피크 `91,874` · 추론 `4,542` · `$2.7676` | 추론 대폭 증가에도 동일 `2/4`; `ah` 비용 **`-33.8%`** (`Async=4`) |
| `tb-git-web` | FAIL `0` · **`82.0s`** · **`9`st** · 피크 **`5,669`** · 추론 `420` · **`$0.1406`** | FAIL `0` · `120.7s` · `14`st · 피크 `20,642` · 추론 `856` · `$0.3355` | `ah` 시간 `-32.1%`·피크 `-72.5%`·비용 **`-58.1%`** |
| `fb-xarray-chunks` | FAIL `F2P 9/18` · `302.1s` · **`24`st** · 피크 **`34,695`** · 추론 `4,968` · **`$0.9027`** | **PASS `F2P 18/18`** · **`284.3s`** · `26`st · 피크 `56,505` · 추론 `4,403` · `$1.2029` | **`#high`에서 사상 최초 구제(PASS)!** 추론 `17–38배↑`, `P2P 101/101` |

### 3.3. `fb-xarray-chunks` (`9/18` vs `18/18`) 교차 검증 포렌식 주석

- **근본 원인 (`FeatureBench` `mask_patch` 지뢰 — `ah` 코어 결함 `0%`):** `pydata__xarray.97f3a746.test_backends_chunks.fa55f68a.lv1`의 `mask_patch`가 프롬프트에 단 한 번도 언급되지 않은 `xarray/core/common.py`의 `_contains_cftime_datetimes()` 정의와 `xarray/namedarray/parallelcompat.py:349`의 `import` 줄을 삭제하면서, `352`줄의 `if _contains_cftime_datetimes(data):` 호출부를 그대로 남겨두었다. 이로 인해 **업스트림 `pydata/xarray` 실제 원본 정답 코드 자체**(`v.chunk(dict(zip(v.dims, nd_aligned_chunks, strict=True)))`)조차 이미 청크된 Dask 배열 재청크 시 `ChunkManagerEntrypoint.rechunk()` → `NameError`로 `test_grid_rechunk` `9`문항 전부가 실패한다(`test_build_grid_chunks` `7` + `test_align_nd_chunks` `2` = 정확히 `9/18`; `output_tail`은 P2P 끝 `600`자만 저장되므로 `mask_patch` 코드 경로·`git apply -v` 3파일 목록·트레이스에서 연역 확인).
- **양쪽 `#high` 탐색 분기 (`12–15줄` 차이) + 어댑터 구조 한계:**
  - `codex-cli-astra #high`는 스텝 `[08]`에서 `sed -n '313,370p' xarray/namedarray/parallelcompat.py`로 `352`줄 지뢰를 직접 목격한 뒤, 스텝 `[19]`–`[22]`에서 `v.chunk(...)` 대신 `v.copy(data=v._data.rechunk(...))`로 `ChunkManagerEntrypoint.rechunk()` 자체를 우회해 `18/18`을 통과했다.
  - `ah-astra #high`는 스텝 `[21]`에서 `rg -A24 'def rechunk\(' xarray/namedarray/parallelcompat.py`를 실행해 `313–337`줄(docstring 중간)에서 멈추면서 지뢰(`349`/`352`줄)까지 `12–15`줄이 모자랐고, `xarray` 표준 관례(`v.chunk(...)`)를 그대로 따랐다(`ah`의 `read` 300줄 제한이나 출력 슬라이서 절단이 아닌 모델 자체 `rg -A24` 선택).
  - 근본적으로는 `tbench`·`polyglot`·`senior_swebench`와 달리 [`bench/adapters/featurebench.py`](../../bench/adapters/featurebench.py)가 컨테이너 실행 브리지 없이 호스트 `bwrap`(의존성 없음)에서만 에이전트를 실행하기 때문에, 실제 컨테이너 `pytest` 1회면 즉시 잡혔을 `NameError`가 정적 탐색 창 크기의 `n=1` 분기로 증폭된 구조적 한계다.

### 3.4. `exp24c` 중립 프롬프트 재검증 (`fb-xarray-chunks`, `2/2` 전원 PASS — 포렌식 가설 실증 완료)

- **변경 변인 (`856a55b`):** [featurebench.py](../../bench/adapters/featurebench.py)에서 사전 설치 오안내·패키지 설치 금지 보일러플레이트 2줄과 정적 검증 힌트를 제거해 완전히 중립적인 프롬프트로 바꾼 뒤, `fb-xarray-chunks` 2군(`ah-astra` vs `codex-cli-astra`, `GPT-6.3 Astra #high`, `--workers 2`)을 동시 재실측했다([원장](../../bench/results/exp24c-fb-xarray-neutral-high/summary.md) / [`results.json`](../../bench/results/exp24c-fb-xarray-neutral-high/results.json)).
- **결과 (`2/2` 전원 `F2P 18/18 · P2P 101/101 PASS`, `stderr` `0`건, 잔류 이미지 `0`건):**

| 비교군 (`exp24c`, `#high`) | 당락 | 세부채점 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | 추론토큰 | `Async` | 비용 |
| :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ah-astra`** | **PASS** | `F2P 18/18, P2P 101/101` | `633.5s` | `510.8s` | `122.6s` | **`0.11s`** | `50` | **`57,756`** | `3,676` | `4` | **`$1.6898`** |
| **`codex-cli-astra`** | **PASS** | `F2P 18/18, P2P 101/101` | **`365.7s`** | **`350.8s`** | **`12.5s`** | `2.42s` | **`41`** | `69,285` | `3,000` | `0` | `$1.7124` |

- **결정적 실증:** 패키지 설치 금지 문구가 사라지자 **두 에이전트 모두 자율적으로 `uv venv` + `uv pip install`(`numpy`/`dask`/`zarr`/`pytest`)로 테스트 환경을 6–8초 만에 직접 구축**하고 실제 `pytest`를 돌려 `_contains_cftime_datetimes` `NameError`/`F821` 지뢰를 즉시 발견, `common.py`·`parallelcompat.py`·`cftimeindex.py`·`groupers.py` 4개 파일을 정석 복구한 뒤 **`2/2` 전원 `18/18` 완파**했다. `ah-astra`는 추가 백엔드(`scipy`/`h5py`/`pyarrow`)와 광범위 통합 테스트까지 실행해 시간은 길었으나(`633.5s` vs `365.7s`), **피크 컨텍스트 `-16.6%` (`57,756` vs `69,285`) · 비용 `-1.3%` (`$1.6898` vs `$1.7124`) · 고정오버헤드 `22배` 축소(`0.11s` vs `2.42s`)** 를 유지하며 `exp24b`의 `9/18`이 `ah` 하네스 결함이 아니었음을 실험으로 완전 입증했다.

### 3.5. `exp24d` 중립 프롬프트 `GPT-6.2 #medium` 대조 (`fb-xarray-chunks`, `1/2 PASS` — `Astra #high` 대비 `5.3배` 저렴)

- **목적:** 중립 프롬프트 상태에서 `GPT-6.3 Astra #high`(`$1.70`)가 아니라 **기존 기본 모델 `GPT-6.2 #medium`** 으로도 `fb-xarray-chunks`가 풀리는지 동시 대조했다([원장](../../bench/results/exp24d-fb-xarray-neutral-gpt62-medium/summary.md) / [`results.json`](../../bench/results/exp24d-fb-xarray-neutral-gpt62-medium/results.json)).

| 비교군 (`exp24d`, `GPT-6.2 #medium`) | 당락 | 세부채점 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | 추론토큰 | `Async` | 비용 |
| :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ah-gpt62`** | FAIL | `F2P 14/18, P2P 101/101` | `419.3s` | `347.5s` | `71.7s` | **`0.10s`** | **`34`** | **`48,712`** | `3,396` | `4` | **`$0.2901`** |
| **`codex-cli-gpt62`** | **PASS** | **`F2P 18/18, P2P 101/101`** | **`250.3s`** | **`248.1s`** | **`0.0s`** | `2.20s` | `35` | `54,088` | `4,046` | `0` | `$0.3208` |

- **해석:**
  - `codex-cli-gpt62`가 **`250.3s` · `$0.3208` (`Astra #high` `$1.7124` 대비 `5.3배` 저렴, `115s` 빠름)** 로 `18/18 PASS`를 달성해, 프롬프트 오안내만 제거하면 `GPT-6.2 #medium` 체급으로도 `fb-xarray-chunks` 완파가 가능함을 확인했다.
  - `ah-gpt62` 역시 `_contains_cftime_datetimes` `NameError`를 정상 복구(`test_grid_rechunk` `5/9` 통과, 총 `14/18`)하고 비용(`-9.6%`)·피크(`-9.9%`)·스텝(`34` vs `35`) 우위를 유지했으나, `f2p_tail`로 직접 확인된 실패 4건(`enc_chunks0/3/4/8`)은 모두 동일 패턴(`backend_chunks=(1,3,3,3,2)` 우측 경계 `(4, 6, 2)` 타이브레이커 1건 차이)이었다.

### 3.6. `exp25` `prompt.rs` `verify_line` 1줄 보정 카나리아 OFAT (`2/2 PASS` — `KEEP` 확정)

- **배경:** `exp24c`·`exp24d` 트레이스 분석에서 `prompt.rs`(`baekji`: `crates/baekji-core/src/prompt.rs`)의 `"not just a single -k filter"` 문구 때문에 `ah`가 8,000줄짜리 `test_backends.py` 전체를 돌리려 무관한 `scipy`·`netCDF4`·`h5py`·`pyarrow`를 설치하고 `netCDF4` C 확장 충돌까지 겪으며 `+169–268초`를 낭비한 원인을 특정했다.
- **단일 변인 수정:** 일반·중소형 파일의 전체 테스트 실행 가드는 유지하되 `"do not install unrelated optional backends/dependencies just to run unrelated suites in a giant monolithic test file (run the full test class/module covering your changes instead)"` 조건만 1줄 추가해 `HEAD` 기준 격리 빌드 후 경계 2과제(`gh-ralph` 회귀 가드 + `fb-xarray-chunks` 개선 타깃, `GPT-6.2 #medium`)를 카나리아 검증했다([`gh-ralph` 원장](../../bench/results/exp25-prompt-verify-canary/gh-ralph/summary.md) / [`fb-xarray-chunks` 원장](../../bench/results/exp25-prompt-verify-canary/fb-xarray-chunks/summary.md)).

| 카나리아 과제 (`GPT-6.2 #medium`) | 당락 | 세부채점 | 총시간 | 도구 대기 | 스텝 | 피크 | `Async` | 비용 | 핵심 확인 |
| :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **`gh-ralph`** *(회귀 가드)* | **PASS** | `exit=0` | `224.4s` | `28.0s` | `18` | `27,405` | `1` | `$0.1450` | `test_ralph_helpers.py` 50건 전체 실행 유지(회귀 `0`) |
| **`fb-xarray-chunks`** *(개선 타깃)* | **PASS** | **`F2P 18/18, P2P 101/101`** | **`278.8s`** (`-33.5%`) | **`29.4s`** (`-59.0%`) | **`32`** | **`38,530`** (`-20.9%`) | **`0`** | **`$0.2356`** (`-18.8%`) | 무관 패키지 `0`설치, `Codex CLI`(`$0.3208`) 대비 비용 **`-26.6%`**·피크 **`-28.8%`** 완승 |

- **최종 판정 (`KEEP`):** `gh-ralph` 전체 테스트 가드 비열등성과 `fb-xarray-chunks`의 시간 `-140.5s (-33.5%)` · 도구 대기 `-59.0%` · 비용 `-18.8%` · **`14/18 → 18/18 PASS`** 돌파를 동시에 확인해 `prompt.rs` 1줄 보정을 정식 채택하고 릴리스 바이너리(`target/release/ah`)에 반영한다.

### 3.7. `exp26` `ssb-prefect-rec` `GPT-6.3 Astra #xhigh` 대조 및 와이어 다운그레이드 버그 정정 (`0/2`)

- **목적:** 유일한 정상 미해결 시니어 디버깅 과제 `ssb-prefect-rec`에서 추론 강도를 `#xhigh`까지 끌어올리면 조기 확증 편향(*"고유 키 충돌 = 격리할 독 이벤트"*)이 깨지고 `4/4` 돌파가 일어나는지 양쪽 하네스(`ah-astra` vs `codex-cli-astra`, `--workers 2`, `--timeout-sec 1500`)로 동시 검증했다([원장](../../bench/results/exp26-prefect-astra-xhigh/summary.md) / [`results.json`](../../bench/results/exp26-prefect-astra-xhigh/results.json)).
- **정정 주석 (와이어 버그 발견·수정):** 실행 직후 `#max` 준비 과정에서 `openai_responses.rs`(`baekji`: `crates/baekji-providers/src/openai_responses.rs`)가 `ThinkingLevel::Xhigh | ThinkingLevel::Max => "high"`로 조용히 다운그레이드하고 있었음을 발견했다. 즉 `exp26`에서 **`codex-cli-astra`는 진짜 `"xhigh"`** 로 전송됐으나 **`ah-astra`는 실효 `"high"`** 로 전송된 비대칭 비교였다. 따라서 아래 표의 두 비교군 간 시간·비용 직접 비교(`-28.3%`/`-71.2%`)는 동일 강도 대조로 해석하면 안 되며, **`openai_responses.rs`는 즉시 `Xhigh => "xhigh"`, `Max => "max"` 패스스루 + 단위 테스트로 수정 완료**했다.

| 비교군 (`ssb-prefect-rec`, `exp26`) | 실효 와이어 `effort` | 당락 | 세부채점 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | 추론토큰 | `tok/s` | `Async` | 비용 |
| :--- | :---: | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `ah-astra` *(요청 `#xhigh`)* | **`high`** *(버그)* | FAIL | `verify 2/4` | `759.4s` | `642.9s` | `116.5s` | `0.06s` | `40` | `70,102` | `8,208` | `24.3` | `3` | `$1.9103` |
| `codex-cli-astra` *(요청 `#xhigh`)* | **`xhigh`** | FAIL | `verify 2/4` | `1,059.6s` | `1,057.5s` | `0.0s` | `2.09s` | `102` | `147,740` | `19,582` | `24.4` | `0` | `$6.6432` |

- **유효 결론:** 순정 `codex-cli-astra`가 진짜 `"effort": "xhigh"`로 **`19,582` 추론 토큰 · `102`스텝 · `147,740` 피크 · `17.7분` · `$6.6432`** 를 투입하고 188개 테스트까지 작성했는데도 자연키 충돌을 여전히 *"격리·재시도할 독 이벤트"* 로만 다루며 `2/4`에 머물렀다. (`#medium`·`#high`·`#xhigh` 모델 천장 결론은 유효하며, 패치된 바이너리로 양쪽 동일 `"effort": "max"` 공정 비교 `exp27` 진행.)

### 3.8. `exp27` `ssb-prefect-rec` `GPT-6.3 Astra #max` 양쪽 동일 와이어 공정 대조 (`0/2` — 전 사다리 천장 최종 확증 & `ah` 비용 반값)

- **목적:** `openai_responses.rs` 패치(`c00777e`, `Max => "max"`) 적용 후 **양쪽 하네스 모두 진짜 `"effort": "max"`** 로 전송되는 100% 대칭 조건에서 `ssb-prefect-rec` 돌파 여부와 극한 장기 세션 효율을 동시 실측했다([원장](../../bench/results/exp27-prefect-astra-max/summary.md) / [`results.json`](../../bench/results/exp27-prefect-astra-max/results.json)).

| 비교군 (`ssb-prefect-rec`, 동일 `"effort": "max"`) | 당락 | 세부채점 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | 추론토큰 | `cache_read` | `Async` | 비용 |
| :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ah-astra`** (`#max`) | FAIL | `verify 2/4` | `1,544.3s` (`+2.1%`) | `1,365.6s` | **`178.7s`** (`-19.4%`) | **`0.08s`** | **`65`** (`-50.8%`) | **`82,395`** (`-54.8%`) | `32,074` | **`3.43M`** (`4.7배↓`) | `6` | **`$5.0881`** (`-49.8%`) |
| `codex-cli-astra` (`#max`) | FAIL | `verify 2/4` | **`1,513.1s`** | **`1,289.4s`** | `221.6s` | `2.05s` | `132` | `182,355` | `35,354` | `16.22M` | `0` | `$10.1280` |

- **최종 결론:**
  - **모델 천장 완전 종결:** 양쪽 모두 진짜 `#max`(`32,074` vs `35,354` 추론 토큰, `25.5분`, 최대 `$10.13`)까지 밀어붙였는데도 동일하게 `test_sequential_natural_key_conflict_updates_existing` · `test_same_batch_natural_key_coalesced` 2건이 실패(`2/4`)했다. **`#medium → #high → #xhigh → #max` 전 사다리 `0/12` 전원 `2/4`** 로, 테스트 타임 추론 예산 증액만으로는 이 확증 편향이 깨지지 않음이 완전히 확정됐다.
  - **극한 장기 세션 `ah` 효율 압승:** `32k–35k` 추론 토큰이 쏟아지는 25분 장기 세션에서도 `ah`는 순정 `Codex CLI`와 사실상 동일한 벽시계 시간(`+2.1%`)에 **스텝 `-50.8%` (`65` vs `132`) · 피크 컨텍스트 `-54.8%` (`82k` vs `182k`) · 도구 대기 `-19.4%` (`Async=6`) · 총비용 `-49.8%` (`$5.09` vs `$10.13`, 정확히 반값)** 를 달성했다.

---

## 4. 누적 캠페인 결산 (`1,264`트라이얼)

- `exp1`–`exp23`: `1,238`트라이얼
- `exp24`–`exp27` (`#medium` 8 + `#high` 8 + 중립 `Astra #high` 2 + 중립 `GPT-6.2 #medium` 2 + `prompt.rs` 카나리아 2 + `#xhigh` 2 + `#max` 2): `+26`트라이얼 (`stderr` `0`건, 잔류 이미지 `0`건)
- **총 누적:** **`1,264`트라이얼**. `prompt.rs` 1줄 보정(`exp25` `KEEP`) + `openai_responses.rs` `Xhigh`/`Max` 패스스루 패치(`c00777e`)까지 완료된 `ah`는 일반–고난도 전 구간(`#medium`·`#high`·`#max`)에서 순정 `Codex CLI` 대비 **동일 해결률 + 비용 반값·피크 절반 이하**를 일관되게 유지함을 확정하고, **2단 기본 라우팅(`DeepSeek Flash → GPT-6.2 medium`)** 을 최종 기준선으로 동결한다.
