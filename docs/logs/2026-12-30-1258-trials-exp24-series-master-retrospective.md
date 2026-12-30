# 2026-12-30 종합 회고 로그: `exp24`–`exp24d` (`1,239`–`1,258`트라이얼) 전체 흐름 · 포렌식 · 어댑터 감사 · `ah` vs `Codex CLI` 최종 결산

> 아카이브 전용 종합 회고 기록 (누적 `1,258`트라이얼 기준). 에이전트 자동 로딩 대상이 아닙니다.

## 1. 출발 배경 및 질문의 진화

1. **초기 질문 (`exp24`):** `exp19`에서 `GPT-6.2 #medium`이 양쪽 하네스(`ah` · 순정 `Codex CLI`) 모두 통과하지 못한 4개 고난도 과제(`ssb-ba-baseurl`, `ssb-prefect-rec`, `tb-git-web`, `fb-xarray-chunks`)에 최상위 모델 **`GPT-6.3 Astra`** 를 투입하면 구제되는지 검증.
2. **가설 전환 (`exp24b`):** `exp24` (`#medium`, `0/8`) 원장의 `reasoning` 토큰을 분해하자 4과제 중 3과제(`fb-xarray-chunks` `130`/`261` tok, `tb-git-web` `190`/`100` tok, `ssb-ba-baseurl` `241`/`367` tok)에서 `Astra #medium`이 `GPT-6.2 medium`보다 추론을 `3–22배` 적게 쓰고 조기 종료한 현상을 발견 → `effort=high` 전체 8런 재측정.
3. **포렌식 & 교차 검증:** `exp24b`에서 `codex-cli-astra #high`만 `fb-xarray-chunks` `18/18 PASS`하고 `ah-astra #high`는 `9/18 FAIL` → 원천 `mask_patch` · `test_patch` · 트레이스 · `ah` 러스트 소스를 교차 검증해 `FeatureBench` 자체의 마스킹 지뢰(`_contains_cftime_datetimes` `NameError`)와 프롬프트 오안내·비컨테이너 실행 한계를 규명.
4. **프롬프트 보강 및 재검증 (`856a55b` → `exp24c` · `exp24d`):** 무런타임 정직 안내 대신 아예 **사전 설치 오안내·설치 금지 2줄과 정적 검증 힌트를 모두 제거한 중립 프롬프트** + **F2P 실패 요약(`f2p_tail`) 보존**으로 [featurebench.py](../../bench/adapters/featurebench.py)를 보강한 뒤, `Astra #high` (`exp24c`)와 `GPT-6.2 #medium` (`exp24d`)을 순서대로 재실측.
5. **최종 하네스 비교 감사:** `exp18`–`exp24d` 전체 `29`개 유효 정면 대결 전적과 `exp24c`·`exp24d` 실행 시간 차이를 분해해 정확도 vs 속도 귀인을 분리 확정.

---

## 2. 실험 시리즈 전체 정량 요약 (`20`신규 트라이얼, 누적 `1,258`회)

### 2.1. 4난제 전체 대조 (`exp19` vs `exp24` `#medium` vs `exp24b` `#high`)

| 실험 / 비교군 (동일 4과제 합산) | 통과율 (구제) | 총시간 | LLM | 도구 | 스텝 | 평균 피크 | 총 추론토큰 | 평균 `tok/s` | 총비용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `exp19` `ah` (`GPT-6.2 #medium`) | `0/4` | `835.0s` | `698.6s` | `124.9s` | `80` | `31,045` | `8,221` | `38.6` | `$0.6731` |
| `exp19` `Codex CLI` (`GPT-6.2 #medium`) | `0/4` | `662.6s` | `445.4s` | `208.8s` | `87` | `44,522` | — | — | `$0.8411` |
| `exp24` `ah-astra` (`#medium`) | `0/4` | `684.9s` | `505.7s` | `152.9s` | **`67`** | **`17,260`** | `6,519` | `31.0` | **`$1.5437`** |
| `exp24` `codex-cli-astra` (`#medium`) | `0/4` | `600.3s` | `536.1s` | `56.5s` | `83` | `28,786` | `1,536` | `31.1` | `$2.1407` |
| `exp24b` `ah-astra` (`#high`) | `0/4` | `1,297.8s` | `1,113.4s` | `184.2s` | **`101`** | **`37,741`** | `14,471` | `32.1` | **`$3.8015`** |
| `exp24b` `codex-cli-astra` (`#high`) | **`1/4`** | `1,227.8s` | `1,078.3s` | `139.7s` | `150` | `60,789` | `11,755` | `36.7` | `$6.2220` |

- `ssb-ba-baseurl` (`6/7`), `ssb-prefect-rec` (`2/4`), `tb-git-web` (`0`) 3과제는 `#medium` · `#high` 모두 단 1건의 점수 변화도 없었음.
- 최상위 구간에서도 `ah`가 순정 `Codex CLI` 대비 비용 **`-27.9%`** (`#medium`) / **`-38.9%`** (`#high`), 피크 **`-40.0%`** / **`-37.9%`**, 스텝 **`-19.3%`** / **`-32.7%`** 로 4/4 전승.

### 2.2. 중립 프롬프트 `fb-xarray-chunks` 재검증 (`exp24c` `Astra #high` vs `exp24d` `GPT-6.2 #medium`)

| 실험 / 모델 | 비교군 | 당락 | 세부채점 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | 추론토큰 | `Async` | 비용 |
| :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `exp24c` (`Astra #high`) | **`ah-astra`** | **PASS** | **`F2P 18/18, P2P 101/101`** | `633.5s` | `510.8s` | `122.6s` | **`0.11s`** | `50` | **`57,756`** | `3,676` | `4` | **`$1.6898`** |
| `exp24c` (`Astra #high`) | **`codex-cli-astra`** | **PASS** | **`F2P 18/18, P2P 101/101`** | **`365.7s`** | **`350.8s`** | **`12.5s`** | `2.42s` | **`41`** | `69,285` | `3,000` | `0` | `$1.7124` |
| `exp24d` (`GPT-6.2 #medium`) | `ah-gpt62` | FAIL | `F2P 14/18, P2P 101/101` | `419.3s` | `347.5s` | `71.7s` | **`0.10s`** | **`34`** | **`48,712`** | `3,396` | `4` | **`$0.2901`** |
| `exp24d` (`GPT-6.2 #medium`) | **`codex-cli-gpt62`** | **PASS** | **`F2P 18/18, P2P 101/101`** | **`250.3s`** | **`248.1s`** | **`0.0s`** | `2.20s` | `35` | `54,088` | `4,046` | `0` | `$0.3208` |

---

## 3. 핵심 포렌식 및 기술 발견 사항

1. **`FeatureBench` `mask_patch` 지뢰 (`fb-xarray-chunks`):**
   - `mask_patch`가 프롬프트에 `0`회 언급된 `xarray/core/common.py`의 `_contains_cftime_datetimes()` 정의와 `xarray/namedarray/parallelcompat.py:349`의 `import`를 삭제하고 `352`줄 호출부를 남겨두어, 업스트림 원본 정답(`v.chunk(...)`)조차 `NameError`로 `test_grid_rechunk` 9문항 전멸(`7+2 = 9/18`).
   - 구 프롬프트(`exp24b`)에서는 `codex-cli-astra`가 `sed -n '313,370p'`로 `352`줄 지뢰를 눈으로 발견해 `v.copy(data=v._data.rechunk(...))`로 우회(`18/18`), `ah-astra`는 `rg -A24`(`313–337`줄, 지뢰까지 `12–15`줄 부족)로 놓쳐 정석 `v.chunk(...)`를 유지(`9/18`).
   - 중립 프롬프트(`856a55b`, 사전 설치 오안내·설치 금지 2줄 제거) 적용 후 `exp24c`·`exp24d`에서는 4개 런 모두 `uv venv` + `uv pip install`로 6–8초 만에 실제 `pytest`/`dask`/`zarr` 환경을 자율 구축해 `NameError`/`F821` 지뢰를 1초 만에 포착·정석 복구함(`exp24c` `2/2` 완파, `exp24d` `codex-cli-gpt62` `$0.3208` 완파 / `ah-gpt62` `14/18` — 미명시 `(4, 6, 2)` 단일 타이브레이커 차이).
2. **전체 11개 벤치 어댑터 선행 실행 환경 전수 감사:**
   - **호스트 네이티브 (완비, 3종):** `cleanroom`, `fullstack_v2`, `git_history`.
   - **라이브 Docker 브리지 완비 (4종):** `tbench` (`tbench-exec`), `polyglot` (`polyglot-test`), `senior_swebench` (`live-test-exec`), `swe_evo` (`live-test-exec`, 기본 `True`).
   - **브리지 없음 / 기본 OFF (4종):** `featurebench` (중립 프롬프트·`f2p_tail` 보강 완료, `856a55b`), `swebench_live` (브리지 구현 완료·기본값 `False`), `swebench_pro` (무브리지), `swebench` (경량 정적 패치 설계).
3. **`ah` vs 순정 `Codex CLI` 전체 `29`개 유효 정면 대결 (`exp18`–`exp24d`) 최종 평가:**
   - **정확도(통과율):** `fb-xarray-chunks` 외 **25개 타 과제 100% 동률**, `exp24c` 중립 `Astra #high` 동률(`18/18`) → `ah` 하네스의 정확도 결함 `0`건.
   - **실제 하네스 행동 차이 (속도 원인):** `crates/harness-core/src/prompt.rs:27`의 `verify_line` (`BEFORE finishing run the full affected test file(s)/module suite (not just a single -k filter)`) 때문에 `ah`가 `xarray`의 8,000줄짜리 `test_backends.py`·`test_dask.py` 전체 실행을 시도(`scipy`/`h5py`/`pyarrow` 추가 설치 + `Async=4`)하며 `+170–268초` 더 소요됨. 소형 저장소 회귀 방지 vs 초대형 테스트 파일 시간 비용 간의 트레이드오프.
4. **병행 세션 안전 기록:** `exp24b` 도중 병행 세션의 `configs/harness.yaml` 스키마 추가(`catalog:`)와 `cargo build --release` 완료 사이 찰나에 발생한 `0.029s` 즉시 종료 1건은 즉시 탐지·제거 후 단독 재실측으로 정합성을 보존함. 모든 벤치 이미지 개별 정리 완료(`ZERO_EXP24*_IMAGES`, `/` `837 GB` 여유).

---

## 4. 최종 확정 정책 및 관련 커밋

- **기본 자동 라우팅 동결:** **`DeepSeek Flash → GPT-6.2 #medium`** 2단 구성 확정 (`GPT-6.3 Astra` 자동 3단 승격 `DROP`; `GPT-6.2 #medium`도 중립 환경에서 `$0.32`로 `fb-xarray-chunks` 완파 확인).
- **수동 비상 슬롯 규칙:** 고난도 다중 모듈/알고리즘 설계에서 사람이 직접 `GPT-6.3 Astra`를 부를 때는 과소 추론 구간인 `#medium` 대신 **`#high`** 사용.
- **관련 커밋 체인:**
  - `641dd6f` / `d36be8a` (`exp24` `#medium` 8런 + 로그)
  - `5631f2c` / `d62437a` (`exp24b` `#high` 8런 + 로그)
  - `479eb20` / `8e12c40` (`fb-xarray-chunks` 교차 검증 포렌식 + 11개 어댑터 감사 로그)
  - `856a55b` (`featurebench.py` 런타임 오안내 제거 + `f2p_tail` 보존 + 단위 테스트)
  - `5d85bfd` / `000c7f9` (`exp24c` 중립 `Astra #high` `2/2` 완파 + 로그)
  - `64c4f2b` / `447159e` (`exp24d` 중립 `GPT-6.2 #medium` 대조 + 로그)
