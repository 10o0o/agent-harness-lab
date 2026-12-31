# 실험 22 (`exp22`, `P0-2`): 풀스택 3계층 불변식 클린룸 v2 (`ah-flash` · `ah-gpt62` · `codex-cli-vanilla`, 누적 `1,229`트라이얼)

> **최종 판정 (`12/12 PASS`, Docker `0 GB`, 100% 결정론적 3계층 E2E 오라클 채점):**
> - **동일 프론티어 모델(`GPT-6.2 medium`) 정면 대결에서 Rust `ah`가 순정 `Codex CLI`를 전 지표 완승(벽시계 포함):** `ah-gpt62` (`shadow_verify=false`, `async_bash=true`)가 순정 `Codex CLI (0.180.0)` 대비 **총시간 `-7.0%` (`520.8s` vs `559.7s`, 3/4 승) · 비용 `-28.6%` (`$0.3597` vs `$0.5035`, 4/4 전승) · 평균 피크 컨텍스트 `-53.7%` (`13,656` vs `29,499`, 4/4 전승) · 총스텝 `-26.7%` (`33` vs `45`, 4/4 전승) · 고정 오버헤드 `0.15s` vs `8.16s` (54배 축소)** 를 달성했습니다.
> - **일상 주력 `ah-flash` (`opencode-go/deepseek-v4.1-flash#high`) 4/4 단독 완파:** 3계층(SQLite WAL + Python HTTP + Node 22 ESM) 보안·멱등성·동시성·XSS 불변식 4과제를 모두 통과하면서 **총시간 `208.9s` (`ah-gpt62` 대비 `2.5배`, `Codex CLI` 대비 `2.7배` 빠름) · 총비용 `$0.0312` (`CoP $0.0078`, `Codex CLI` 대비 `16.1배` 저렴 `-93.8%`)** 를 기록했습니다.
> - **선행 패치 및 정직한 오라클 교정:** Stage 0에서 포착한 `claude_evaluator.rs`의 주간 한도 `VERDICT: FAIL` 오인 버그를 `ProviderError::QuotaExhausted`로 패치(`3`건 회귀 테스트 추가)했고, `fs-02` 1차 실행에서 발견한 오라클의 내부 메서드 결합(`self.db.get_invoice_naive`)을 순수 SQL 행 존재 확인으로 교정한 뒤 `fs-02` 3자를 동시 재실측해 `12/12` 공정 결과를 확정했습니다.

---

## 1. `P0-2` 벤치마크 설계 (`fullstack_v2`, Docker `0 GB`)

- **모노레포 구조 (`bench/fullstack_fixtures.py` · `bench/fullstack_oracles.py` · `bench/adapters/fullstack_v2.py`):**
  - `backend/`: Python 3 표준 라이브러리 `sqlite3` WAL + 멀티스레드 HTTP REST JSON 서버
  - `frontend/`: Node 22 ESM API 클라이언트 · 단방향 상태 스토어 · HTML 렌더러 (`node --test`)
  - `shared/api_contract.json`: 3계층 공유 헤더·DTO 계약
- **4대 3계층 동시 불변식 과제 (100% 결정론적 숨김 E2E 오라클 — `test_fullstack_v2.py`로 초기 4/4 baseline PASS + hidden oracle RED 검증):**
  1. `fs-01-idempotency-outbox-checkout`: `(tenant_id, idem_key)` 복합 멱등성(400/409/200/422/201) + 단일 트랜잭션 Outbox + 프론트 더블클릭 차단 및 `5xx` 재시도 동일 키 재사용
  2. `fs-02-tenant-rbac-csrf-session`: 멀티테넌트 IDOR `404` 차단 + 공개 DTO 화이트리스트 + Double-Submit CSRF (`hmac.compare_digest` `403`) + 프론트 `switchTenant` 캐시 즉시 초기화 및 Stale 응답 차단
  3. `fs-03-occ-optimistic-rollback`: `If-Match`/`ETag` 원자적 CAS (`428`/`200`/`412` + `current` 스냅샷) + 프론트 낙관적 업데이트 `412`/`5xx` 충돌 롤백
  4. `fs-04-cursor-pagination-xss-sanitizer`: HMAC 서명 키셋 커서(삽입 중 중복/누락 `0`건, 위변조 `400`) + CSV 수식 인젝션 방어 + 프론트 single-flight 중복제거 및 HTML/`javascript:` XSS 완전 이스케이프
- **비교군 (`4`과제 × `3`군 = `12`런, `--workers 3` 동시 실행, `bwrap` 클린룸):** `ah-flash`, `ah-gpt62`, `codex-cli-vanilla` (`compute_codex_overlap_aware_breakdown` 적용).
- **실행 러너 및 원장:** [`bench/archive/run_exp22_p02_fullstack_v2.py`](../../bench/archive/run_exp22_p02_fullstack_v2.py), [`bench/results/exp22-p02-fullstack-v2/summary.md`](../../bench/results/exp22-p02-fullstack-v2/summary.md), [`bench/results/exp22-p02-fullstack-v2/results.json`](../../bench/results/exp22-p02-fullstack-v2/results.json).

---

## 2. 4과제 합산 및 과제별 실측 결과 (`12/12 PASS`)

### 2.1. 4과제 합산표

| 비교군 | 통과율 | 총시간 | LLM 시간 | 도구 대기 | 고정오버헤드 | 총스텝 | 평균 피크 컨텍스트 | 총비용 (`CoP`) |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ah-flash`** (`deepseek-v4.1-flash#high`) | **4/4** | **`208.9s`** | **`206.5s`** | `2.2s` | `0.17s` | **`28`** | `19,973` | **`$0.0312`** (`$0.0078`) |
| **`ah-gpt62`** (`gpt-6.2-sol#medium`) | **4/4** | **`520.8s`** | **`517.5s`** | `3.2s` | **`0.15s`** | **`33`** | **`13,656`** | **`$0.3597`** (`$0.0899`) |
| `codex-cli-vanilla` (`gpt-6.2-sol#medium`) | **4/4** | `559.7s` | `550.8s` | `0.8s` | `8.16s` | `45` | `29,499` | `$0.5035` (`$0.1259`) |

### 2.2. 과제별 상세 대조

| 과제 | `ah-flash` | `ah-gpt62` | `codex-cli-vanilla` | 핵심 관찰 |
| :--- | :--- | :--- | :--- | :--- |
| `fs-01` (멱등성·Outbox·더블클릭) | **PASS** · **`69.4s`** · `8`st · `$0.0101` | **PASS** · **`159.7s`** · **`7`st** · `$0.1097` | **PASS** · `187.4s` · `15`st · `$0.1684` | `ah-gpt62` 스텝 절반(`7` vs `15`), 시간 `-27.7s`, 비용 `-34.9%` |
| `fs-02` (IDOR·CSRF·Stale 격리) | **PASS** · **`40.8s`** · `6`st · `$0.0066` | **PASS** · `147.3s` · **`9`st** · `$0.0997` | **PASS** · `136.8s` · `10`st · `$0.1233` | 피크 `14,315` vs `30,376` (`-52.9%`), 비용 `-19.1%` |
| `fs-03` (ETag CAS·낙관적 롤백) | **PASS** · **`39.1s`** · `7`st · `$0.0058` | **PASS** · **`111.4s`** · **`10`st** · `$0.0746` | **PASS** · `123.7s` · `12`st · `$0.1160` | `ah-gpt62` 시간 `-12.3s`, 피크 `-59.0%`, 비용 `-35.7%` |
| `fs-04` (HMAC 커서·CSV·XSS) | **PASS** · **`59.7s`** · `7`st · `$0.0088` | **PASS** · **`102.5s`** · **`7`st** · `$0.0757` | **PASS** · `111.9s` · `8`st · `$0.0958` | `ah-gpt62` 시간 `-9.4s`, 피크 `-51.3%`, 비용 `-21.0%` |

---

## 3. 핵심 인사이트 및 누적 캠페인 결산 (`1,229`트라이얼)

1. **초경량 컨텍스트(`13.6K` vs `29.5K`)가 서버 측 `tok/s` 열세까지 뒤집었다:**
   - 중·소규모 풀스택 모노레포에서 `ah`의 `$0 <repo_map>` + 1.5K 경량 시스템 프롬프트는 `Codex CLI` (12.6K 프롬프트 + 장황한 도구 출력)보다 스텝을 `-26.7%`, 피크 컨텍스트를 `-53.7%` 줄여, **서버 `tok/s` 격차가 있는데도 총 벽시계 시간까지 `ah-gpt62`가 순정 `Codex CLI`를 `-7.0%` 앞질렀습니다.**
2. **명확한 계약 기반 풀스택 3계층 구현은 `ah-flash`가 압도적 최적:**
   - SQLite 트랜잭션 + HTTP 상태 코드 + Node 프론트 스토어가 동시에 맞물리는 4개 과제 모두 `ah-flash`가 `$0.0058–$0.0101` (`39–69s`) 만에 100% 완파했습니다.
3. **누적 캠페인 (`1,229`트라이얼):** `exp1`–`exp21b` `1,217`트라이얼 + `exp22` (`P0-2` 유효 최종 `12`런) = **`1,229`트라이얼** *(오라클 수정 전 `fs-02` 3런은 무효 폐기 처리)*.
