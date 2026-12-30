# 2026-12-30 회고 로그: 1,259–1,260트라이얼 `exp25` `prompt.rs` `verify_line` 1줄 보정 카나리아 OFAT — `2/2 PASS` (`KEEP` 확정)

> 아카이브 전용 회고 기록 (누적 `1,260`트라이얼 기준). 에이전트 자동 로딩 대상이 아닙니다.

## 1. 배경 및 수정 내용

- `exp24c`·`exp24d` 트레이스 포렌식과 교차 검증에서 `crates/harness-core/src/prompt.rs:27`의 `"not just a single -k filter"` 규칙 때문에 `ah`가 8,000줄짜리 `xarray/tests/test_backends.py` 전체를 돌리려 무관한 `scipy`·`netCDF4`·`h5py`·`pydap`·`pyarrow`를 설치하고 `netCDF4` C 확장 충돌까지 겪으며 `+169–268초`와 주의력을 소모한 원인을 확인했다.
- 일반·중소형 파일의 전체 테스트 실행 가드는 유지하되 초대형 모놀리식 테스트 파일에서만 무관한 선택 의존성 설치를 막도록 1줄 조건을 추가했다:
  - `do not install unrelated optional backends/dependencies just to run unrelated suites in a giant monolithic test file (run the full test class/module covering your changes instead).`

## 2. 카나리아 2런 실측 (`HEAD` 격리 OFAT 빌드 · `GPT-6.2 #medium`, `stderr` `0`, 잔류 이미지 `0`)

| 과제 | 역할 | 당락 | 총시간 | 도구 대기 | 스텝 | 피크 | `Async` | 비용 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gh-ralph` | 회귀 가드 | **PASS** | `224.4s` | `28.0s` | `18` | `27,405` | `1` | `$0.1450` |
| `fb-xarray-chunks` | 개선 타깃 | **PASS (`18/18 · 101/101`)** | **`278.8s`** (`exp24d` `419.3s` 대비 `-33.5%`) | **`29.4s`** (`-59.0%`) | **`32`** (`-2`) | **`38,530`** (`-20.9%`) | **`0`** (`4 → 0`) | **`$0.2356`** (`-18.8%`) |

- **`gh-ralph` (회귀 `0`):** 스텝 12 타깃 클래스(`TestRalphLocalFirstStageZero`) 통과 후 스텝 13에서 `python3 -m unittest discover -s .tests -p 'test_ralph_helpers.py'` 50건 전체 스위트를 정상 실행해 비열등성 확인.
- **`fb-xarray-chunks` (전 축 대폭 개선):** `netCDF4`·`scipy`·`h5py`·`pyarrow` 설치 `0`건, 관련 테스트 클래스(`test_backends_chunks.py` + `test_backends.py::Test...`)만 `4.75s`에 실행하고 **`18/18 PASS`** 돌파. 순정 `codex-cli-gpt62` (`250.3s`, `35`st, 피크 `54,088`, `$0.3208`) 대비 **비용 `-26.6%` · 피크 `-28.8%` · 스텝 `-8.6%`** 로 완승.

## 3. 판정 및 배포

- **`KEEP` 확정:** `prompt.rs` 1줄 보정을 정식 채택하고 `target/release/ah` (`~/.local/bin/ah`) 릴리스 바이너리를 재빌드해 즉시 배포한다.
