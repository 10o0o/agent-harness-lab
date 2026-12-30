# 2026-12-30 회고 로그: `fb-xarray-chunks` (`9/18` vs `18/18`) 교차 검증 포렌식 및 전체 11개 벤치 어댑터 선행 실행 환경 전수 감사

> 아카이브 전용 회고 기록 (누적 `1,254`트라이얼 시점). 에이전트 자동 로딩 대상이 아닙니다.

## 1. 배경

- `exp24b` (`GPT-6.3 Astra #high`)에서 `codex-cli-astra`는 `fb-xarray-chunks`를 `F2P 18/18 (PASS)`로 돌파한 반면 `ah-astra`는 더 많은 추론 토큰(`4,968` vs `4,403`)을 쓰고도 `F2P 9/18 (FAIL)`에 머물렀다.
- 원천 `mask_patch` · `test_patch` · 양쪽 트레이스 · `ah` 러스트 소스를 양면 교차 검증해 원인을 확정하고, 동시에 저장소 내 전체 `11`개 벤치마크 어댑터(`bench/adapters/`)의 에이전트 선행 실행 환경(컨테이너 라이브 테스트 브리지) 제공 실태를 전수 감사했다.

## 2. `fb-xarray-chunks` 교차 검증 포렌식 결론

1. **`FeatureBench` `mask_patch`의 결정론적 `NameError` 지뢰:**
   - `mask_patch`가 프롬프트(`12,976`자)에 `0`회 언급된 `xarray/core/common.py`의 `_contains_cftime_datetimes()` 정의와 `xarray/namedarray/parallelcompat.py:349`의 `import`를 삭제하면서 `352`줄의 `if _contains_cftime_datetimes(data):` 호출부를 남겨두었다.
   - `pydata/xarray` 업스트림 실제 원본 정답 코드조차 `v.chunk(...)` 호출 시 `ChunkManagerEntrypoint.rechunk()` → `NameError`로 `test_grid_rechunk` `9`개 전부가 실패한다(`test_build_grid_chunks` `7` + `test_align_nd_chunks` `2` = 정확히 `9/18`).
   - 참고: `run_exp24_gpt63_astra_rescue.py`는 `judge.output_tail` 끝 `600`자(P2P 영역)만 저장하고 `model.patch` 원문을 보관하지 않으므로, 위 결론은 F2P 트레이스백 원문 직접 조회가 아니라 `mask_patch` 코드 경로·`git apply -v` 3파일 목록·트레이스 명령에서의 연역 검증이다.
2. **양쪽 `#high` 탐색 분기 (`12–15줄` 차이) 및 `ah` 무결함 확정:**
   - `codex-cli-astra #high`: 스텝 `[08]` `sed -n '313,370p' xarray/namedarray/parallelcompat.py`로 `349`/`352`줄 지뢰를 목격 → 스텝 `[19]`–`[22]`에서 `v.copy(data=v._data.rechunk(...))`로 `ChunkManagerEntrypoint.rechunk()`를 우회해 `18/18 PASS`.
   - `ah-astra #high`: 스텝 `[21]` `rg -A24 'def rechunk\(' xarray/namedarray/parallelcompat.py`가 `313–337`줄(docstring 중간)에서 끊겨 지뢰까지 `12–15`줄 모자랐고, `xarray` 표준 관례(`v.chunk(...)`)를 유지했다.
   - `ah`의 `read`(`300`줄)나 출력 슬라이서가 잘라먹은 것이 아니므로 **`ah` 러스트 코어·프롬프트 수정 불필요** (`0%` 하네스 귀인).
3. **벤치 어댑터 구조적 원인 (`bench/adapters/featurebench.py`):**
   - `featurebench.py`는 컨테이너 실행 브리지 없이 `/testbed` 소스만 호스트 `bwrap`(의존성 없음)으로 복사해 실행하므로, 원래 컨테이너 `pytest` 1회면 1초 만에 잡힐 `NameError`를 런타임에서 확인할 방법이 없어 정적 독해 창 크기의 운 게임으로 변질됐다.

## 3. 전체 11개 벤치마크 어댑터 선행 실행 환경 전수 감사

### A. 호스트 네이티브 (외부 의존성 없음 · `bwrap` 내 즉시 실행, `3`종)
- `cleanroom.py`: 순수 Python 표준 라이브러리(`unittest`), 문제 없음.
- `fullstack_v2.py`: Python 표준 라이브러리(`unittest`/`sqlite3`) + Node(`node --test`), 3계층 즉시 실행 가능.
- `git_history.py`: 호스트 표준 도구(`unittest`/`node`), 문제 없음.

### B. 라이브 Docker 실행 브리지 완비 (사전 환경 제공 완료, `4`종)
- `tbench.py`: `tbench-exec` 소켓 브리지 항상 ON (컨테이너 직접 실행·상태 채점).
- `polyglot.py`: `polyglot-test` 소켓 브리지 항상 ON (6개 언어 공식 컨테이너 테스트 실행).
- `senior_swebench.py`: `live-test-exec` 소켓 브리지 항상 ON (호스트 변경분 동기화 후 컨테이너 테스트 실행).
- `swe_evo.py`: `live-test-exec` 소켓 브리지 기본 ON (`enable_live_test_bridge=True`).

### C. 선행 컨테이너 실행 환경 미제공 또는 기본 OFF (재실행 시 보강 필요, `4`종)
- **`featurebench.py` (1순위 결손):** `docker cp`만 수행하고 브리지 없음. 원본 프롬프트가 "모든 의존성이 설치돼 있다"고 안내하므로 모델이 `find`/`pytest` 탐색에 턴을 낭비하고 런타임 오류를 못 잡음. 추후 FeatureBench를 다시 쓸 경우 `senior_swebench.py`와 동일한 `live-test-exec` 소켓 브리지(`conda activate testbed`, 숨김 F2P 테스트 제외 동기화) 및 F2P 실패 요약 저장 보강 권장.
- **`swebench_live.py` (기본값 주의):** `live-test-exec` 소켓 브리지가 **이미 구현돼 있으나 기본값이 `enable_live_test_bridge=False`**. 실측 시 반드시 `enable_live_test_bridge=True`로 켜거나 기본값 전환 검토.
- **`swebench_pro.py` (브리지 없음):** `/app`·`/testbed`를 `docker cp`만 하고 사후 채점 시에만 컨테이너 실행. 다언어(Go/Python/TS/Rust) 의존성 테스트가 필요하면 `live-test-exec` 브리지 추가 필요.
- **`swebench.py` (브리지 없음 · 경량화 설계):** 준비 단계에서 Docker 이미지를 당기지 않고 `git` 미러만 추출. 사후 채점 전용 경량 모드로는 유효하나, 런타임 테스트 루프가 필요하면 옵트인 `live-test-exec` 추가 필요.
