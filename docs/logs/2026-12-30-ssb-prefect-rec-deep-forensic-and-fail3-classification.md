# 2026-12-30 포렌식 회고 로그: 전원 실패 3과제 정밀 분류 및 `ssb-prefect-rec` 심층 원인 분석

> 아카이브 전용 포렌식 기록 (누적 `1,260`트라이얼 기준). 에이전트 자동 로딩 대상이 아닙니다.

## 1. 전원 실패 3과제의 정확한 3분류 (교차 검증 정정)

`exp19`·`exp24`·`exp24b` 전 구간에서 `ah`와 순정 `Codex CLI` (`GPT-6.2 #medium`, `GPT-6.3 Astra #medium/#high`)가 전원 실패한 3과제를 정답 패치(`solution/`), 출제 명세(`task.toml`), 채점기(`tests/verify/`) 원문으로 대조한 최종 분류:

| 과제 | 전원 점수 | 정확한 원인 분류 | `ah` 하네스 귀인 | 향후 활용 |
| :--- | :---: | :--- | :---: | :--- |
| `tb-git-web` (`configure-git-webserver`) | `0` | **명백한 출제 버그** — 빈 `ubuntu:24.04`에서 프롬프트는 `user@server` + *"로그인 신경 쓰지 마"* 인데, `solve.sh`·`verify.sh`가 미고지 계정/비번 `git@localhost` + `password` 요구 | `0%` | 벤치 스위트 제외 권장 |
| `ssb-ba-baseurl` (`better-auth`) | `6/7` | **원본 PR 과적합 엣지 함정** — 6개 핵심 계약 전원 통과; `// @ts-nocheck`로 `better-auth` 내장 `bearer()`조차 크래시하는 Node `IncomingMessage` plain-object `headers` 입력을 프롬프트 힌트 없이 요구 | `0%` | 참고용 유지 |
| **`ssb-prefect-rec`** (`prefect`) | **`2/4`** | **100% 공정하고 완성도 높은 정상 시니어 디버깅 문제** — 코드베이스에 단서가 다 있었으나 현 세대 프론티어 모델(`GPT-6.2`, `Astra #high`)이 루트 코즈를 오진한 **순수 모델 실력 천장** | `0%` | **차세대 모델 변별 리트머스 문항으로 보존** |

---

## 2. `ssb-prefect-rec` 심층 포렌식 — 왜 단서를 보고도 전원이 틀렸나?

### 2.1. 진짜 루트 코즈 및 정답 구조 (`solution/oracle.patch`)

- `TaskRun` 테이블에는 두 개의 유니크 제약이 존재한다: ① PK `id`, ② 자연키 유니크 인덱스 `uq_task_run__flow_run_id_task_key_dynamic_key = (flow_run_id, task_key, dynamic_key)` (`db.orm.task_run_unique_upsert_columns`).
- `models/task_runs.py`의 `create_task_run()`은 이미 `db.orm.task_run_unique_upsert_columns`를 쓰는데, `services/task_run_recorder.py`만 `on_conflict_do_update(index_elements=["id"])`로 하드코딩돼 있었다.
- 그 결과 같은 논리 태스크 `(flow_run_id, task_key, dynamic_key)` 이벤트가 **서로 다른 `UUID` (`first_id != second_id`)** 로 연속 또는 동일 배치에 들어오면, `id` 충돌이 아닌 자연키 유니크 인덱스 충돌(`IntegrityError`)이 발생해 태스크 런이 유실되거나 구상태에 고착된다.
- **정답(`oracle.patch`)의 4단계 구조:**
  1. **Union-Find 연결 요소 병합:** 동일 배치 내 `id` 또는 `natural-key`로 겹치는 이벤트를 하나로 묶어 최신 `state_timestamp` 승자만 유지.
  2. **DB 기존 행 사전 조회 + `index_elements` 동적 전환:** `flow_run_id`가 있으면 `db.orm.task_run_unique_upsert_columns`로 `ON CONFLICT DO UPDATE` (`set_`에서 `id` 제외), 없으면 `["id"]` 사용.
  3. **생존 Canonical ID 재조회:** 자연키 충돌로 기존 행에 병합된 경우 새로 들어온 `UUID`가 아닌 DB 생존 `canonical_task_run_id`를 `SELECT`로 회수.
  4. **State History ID 재매핑:** `_insert_task_run_states()` 직전 모든 이벤트의 `task_run.id`와 `state.state_details.task_run_id`를 `canonical_task_run_id`로 치환.

### 2.2. `exp24b` (`#high`) 트레이스에서 드러난 3단계 인지 실패

두 하네스 모두 도구·컨텍스트·추론 예산 부족이 아니었다(`live-test-exec`로 SQLite + PostgreSQL 14까지 띄워 76개 테스트 실행, `ah-astra` `5,808` tok · `codex-cli-astra` `4,542` tok 추론, 양쪽 모두 `orm_models.py`와 `models/task_runs.py` 열람). 그럼에도 틀린 3가지 인지 함정:

1. **함정 ① — DB 제약 위반을 "합법적 병합 대상"이 아니라 "버려야 할 독(Poison Pill)"으로 오판:**
   - `codex-cli-astra` `70.1s` 사고 로그: *"한 이벤트가 데이터베이스 제약을 위반하면 같은 묶음의 정상 이벤트까지 재시도 한도를 함께 소진합니다."*
   - 현상까지는 정확히 봤으나, 대응을 **"자연키 충돌 병합(`ON CONFLICT (flow_run_id, task_key, dynamic_key)`)"** 이 아니라 **"충돌하는 독 이벤트를 배치에서 격리(bisect/isolate)해 폐기하고 나머지 정상 이벤트만 살리자"** 로 잘못 프레이밍했다.
2. **함정 ② — "고부하(heavy load)" 단어에 낚인 부수 버그 집착 & 자기확증 테스트:**
   - 실제 `task_run_recorder.py` 안에 공존하던 부수 이슈(PostgreSQL 32,767 파라미터 한도, 종료 시 `drain`/flush 유실, `state_timestamp IS NULL`, lock ordering) 4–5개를 찾아 고치고 스스로 3,500건 PG 부하 테스트까지 만들어 통과시키는 자기확증 루프에 빠졌다.
   - 본인이 만든 테스트(`make_event`)는 매 태스크마다 고유 `dynamic_key`를 쓰거나 같은 `task_run_id`만 재사용해 **"같은 자연키 + 다른 `UUID`"** 시나리오를 단 한 번도 생성하지 않았다.
3. **함정 ③ — 교차 경로 불변식 대조 실패 (`create_task_run` vs `task_run_recorder`):**
   - `models/task_runs.py`(`task_run_unique_upsert_columns` 사용)와 `task_run_recorder.py`(`index_elements=["id"]` 사용)를 둘 다 열어보고도 **"왜 같은 `TaskRun` 테이블에 쓰는 두 경로의 `ON CONFLICT` 타깃이 다른가?"** 라는 구조적 불일치 질문으로 연결하지 못했다.

## 3. 시사점

- `ssb-prefect-rec`은 하네스 도구·프롬프트 수정으로 우회할 문제가 아니라, **실제 시니어 엔지니어의 "도메인 제약 의미 해석 + 교차 경로 불변식 대조" 능력을 정밀하게 가르는 정상 고난도 문항**이다.
- 향후 차세대 모델(`GPT-6.4+` 등) 도입 시 `ssb-prefect-rec` 통과 여부를 핵심 역량 지표로 재활용할 가치가 높다.
