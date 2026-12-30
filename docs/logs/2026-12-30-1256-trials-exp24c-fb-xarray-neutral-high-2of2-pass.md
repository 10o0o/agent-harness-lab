# 2026-12-30 회고 로그: 1,255–1,256트라이얼 `exp24c` `fb-xarray-chunks` 중립 프롬프트 재검증 — `ah-astra` · `codex-cli-astra` `2/2` 전원 완파 (`18/18 PASS`)

> 아카이브 전용 회고 기록 (누적 `1,256`트라이얼 기준). 에이전트 자동 로딩 대상이 아닙니다.

## 1. 배경

- `exp24b` 포렌식에서 `FeatureBench` `fb-xarray-chunks`의 `9/18` 실패 원인이 `mask_patch`의 `_contains_cftime_datetimes` 삭제 지뢰 + 프롬프트의 모순된 사전 설치 안내("의존성 이미 설치됨 · 추가 설치 금지")였음을 규명했다.
- `856a55b`에서 `bench/adapters/featurebench.py`의 사전 설치 오안내·설치 금지 2줄과 정적 검증 힌트를 모두 제거해 완전히 중립적인 프롬프트로 바꾼 뒤, `GPT-6.3 Astra #high` 2군(`ah-astra` vs `codex-cli-astra`, `--workers 2`)을 동시 재실측했다.

## 2. 실측 결과 (`2/2 PASS`, `stderr` `0`바이트, 잔류 이미지 `0`건)

| 비교군 | 당락 | 세부채점 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | 추론토큰 | `Async` | 비용 |
| :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `ah-astra` (`#high`) | **PASS** | `F2P 18/18, P2P 101/101` | `633.5s` | `510.8s` | `122.6s` | `0.11s` | `50` | `57,756` | `3,676` | `4` | `$1.6898` |
| `codex-cli-astra` (`#high`) | **PASS** | `F2P 18/18, P2P 101/101` | `365.7s` | `350.8s` | `12.5s` | `2.42s` | `41` | `69,285` | `3,000` | `0` | `$1.7124` |

## 3. 관찰 및 교훈

1. **자율 환경 구축 + 정석 복구로 `2/2` 완파:** 설치 금지 오안내가 사라지자 양쪽 모두 `uv venv` + `uv pip install`로 6–8초 만에 Python 3.12 + `numpy`/`dask`/`zarr`/`pytest` 테스트 환경을 스스로 구축했고, 실제 `pytest` 1회 실행 직후 `_contains_cftime_datetimes` `NameError`/`F821` 지뢰를 즉시 포착해 `common.py`·`parallelcompat.py`·`cftimeindex.py`·`groupers.py` 4개 파일을 정석 복구하며 **`2/2` 전원 `18/18 PASS`** 를 달성했다.
2. **포렌식 가설 100% 실험적 확정:** `exp24b`의 `ah-astra` `9/18` 실패가 하네스 결함이 아니라 프롬프트·환경 모순 탓이었음이 재실험으로 완전 증명됐으며, 이번 재실측에서도 `ah-astra`가 피크 컨텍스트(`-16.6%`) · 비용(`-1.3%`) · 고정오버헤드(`22배` 낮음)에서 순정 `Codex CLI`를 앞섰다.
3. **시간 차이 원인:** `ah-astra`는 `scipy`/`h5py`/`pydap`/`pyarrow` 등 선택 백엔드까지 설치하고 광범위 테스트 파일(`test_backends.py`·`test_dask.py` 등, `Async=4`)을 돌려 `633.5s`가 걸렸고, `codex-cli-astra`는 `-k 'to_zarr_align_chunks_true'` 타깃 실행으로 `365.7s`에 마감했다.
4. **클린룸 해석 유의점:** `bwrap`이 LLM API 통신용 네트워크를 공유하므로 중립 프롬프트에서는 에이전트가 자율적으로 `uv pip install`을 수행하는 **"자율 환경 부트스트랩 벤치"** 로 동작한다. 순수 오프라인 정적 추론을 강제하려면 별도 패키지 설치 차단 정책이 필요함을 확인했다.
