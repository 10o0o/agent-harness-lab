> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# `1,218`–`1,229`트라이얼 회고: 외부 심판 루프 방법론 기각 · `claude_evaluator` 쿼터 패치 · `P0-2` 풀스택 3계층 불변식(`exp22`) `ah` 전 축 완승

- **작성일:** `2026-12-30`
- **범위:** 커밋 `917c96b` (`exp21` 완료) · `exp21b` (`1,217`트라이얼) 이후 `c82a427` (`1,229`트라이얼, `exp22` `P0-2` `12`런 완주)까지
- **주요 산출물:** `crates/harness-providers/src/claude_evaluator.rs`, `bench/fullstack_fixtures.py`, `bench/fullstack_oracles.py`, `bench/adapters/fullstack_v2.py`, `bench/tests/test_fullstack_v2.py`, `bench/run_exp22_p02_fullstack_v2.py`, `bench/results/exp22-p02-fullstack-v2/`, `docs/research/24-exp22-p02-fullstack-v2-2026.md`

---

## 1. 배경 및 문제 정의 (Why)

`exp20`–`exp21`을 통해 자체 Rust 경량 하네스(`ah`)의 3대 네이티브 와이어(`OpenAiResponses` · `OpenAiCompletions` · `AnthropicMessages`) 전수 졸업과 `async_bash: true` + `shadow_verify: false` 기본값 확정을 마친 뒤, 원래 다음 순번은 `ah`에 내장된 공식 `claude -p` 격리 심판(`/eval`)의 실전 구제율을 재는 실험이었다.

그러나 착수 직전 Stage 0 라이브 스모크와 방법론 점검에서 **2가지 중요한 발견**이 나왔다.

1. **공식 `claude` CLI 주간 한도 도달 및 쿼터 오인 버그 포착:** Stage 0 스모크에서 호스트 `claude -p`가 `You've hit your weekly limit · resets Dec 31, 7pm (Asia/Seoul)` (`rc=1`)을 반환했는데, `crates/harness-providers/src/claude_evaluator.rs`의 `parse_verdict`가 `VERDICT: PASS` 문자열이 없다는 이유만으로 이를 쿼터 에러가 아닌 **`VERDICT: FAIL` (코드 결함 판정)** 으로 오인하는 실제 버그를 잡았다.
2. **온라인 `워커 → 외부 CLI 심판 → 재수정` 벤치의 구조적 방법론 오염:**
   - 외부 공식 CLI(`claude -p`, `agy -p`)는 자체 시스템 프롬프트와 내부 툴 루프를 돌기 때문에, 우리 Rust `ah` 코어 하네스의 순수 성능 귀인이 오염된다.
   - `워커 생성 × 심판 판정 × 재수정` 3단 확률 샘플링이 곱해지면 소표본에서 심판의 순수 기여분과 단순 재시도(Self-Retry)·주사위 노이즈를 인과 분리할 수 없다.

이에 따라 `/eval`은 고위험 PR 직전에 사람이 수동 호출하는 온디맨드 리뷰 도구로만 유지하고, 남은 벤치마크 로드맵은 전부 **외부 심판 개입 없는 100% 결정론적 오라클 채점** 기준으로 단일 코어 하네스(`ah`) 실력만 검증하기로 결정했다. 그 첫 관문이 기존 2차 로드맵의 최우선 공백이던 **`P0-2` (`Fullstack Invariant Cleanroom v2`, Docker `0 GB`)** 였다.

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

1. **`claude_evaluator.rs` 외과 패치 (`agy` 자동 폴백 브리지 생략):**
   - `agy` 공식 CLI 자동 폴백 브리지를 얹는 대안도 검토했으나, 온라인 자동 심판 루프 자체를 쓰지 않기로 결정한 만큼 복잡도를 늘리지 않고 `claude_evaluator.rs`의 쿼터/비정상 종료 오인 버그만 정밀 수정해 심플함을 지켰다.
   - 단, 정상 리뷰 본문에 우연히 `"rate limit"` 단어가 들어간 경우(예: *"rate limit 헤더 누락\nVERDICT: FAIL"*)를 쿼터 에러로 오탐하지 않도록 **`!has_verdict && looks_like_quota`** 조건을 엄격히 걸었다.
2. **`P0-2` 풀스택 3계층 모노레포의 무의존성(`Docker 0 GB`, `node_modules = 0`) 설계:**
   - 호스트에 `fastapi`/`pytest`나 Node TypeScript 트랜스파일러가 기본 설치돼 있지 않은 환경을 사전 확인한 뒤, **Python 3.14 표준 라이브러리(`sqlite3` WAL + `ThreadingHTTPServer` REST JSON 서버) + Node 22 ESM 클라이언트/스토어/렌더러(`node --test`)** 조합으로 외부 의존성 `0`개이면서도 실제 TCP HTTP 소켓을 관통하는 3계층 E2E 오라클을 구축했다.
   - 1개 계층만 고치면 E2E 오라클이 즉시 FAIL 나도록 DB + 백엔드 HTTP + 프론트엔드 스토어 3계층 동시 변경을 강제하는 4개 실전 보안·동시성 과제를 설계했다:
     - `fs-01`: `(tenant_id, idem_key)` 복합 멱등성(400/409/200/422/201) + 단일 트랜잭션 Outbox + 프론트 더블클릭 차단 및 `5xx` 재시도 동일 키 재사용
     - `fs-02`: 멀티테넌트 IDOR `404` 차단 + 공개 DTO 화이트리스트 + Double-Submit CSRF (`hmac.compare_digest` `403`) + 프론트 `switchTenant` 캐시 초기화 및 Stale 응답 차단
     - `fs-03`: `If-Match`/`ETag` 원자적 CAS (`428`/`200`/`412` + `current` 스냅샷) + 프론트 낙관적 업데이트 `412`/`5xx` 롤백
     - `fs-04`: HMAC 서명 키셋 커서(삽입 중 중복/누락 `0`건, 위변조 `400`) + CSV 수식 인젝션 방어 + 프론트 single-flight 중복제거 및 HTML/`javascript:` XSS 이스케이프
3. **비교군 설계 (`12`런, 과제당 `--workers 3` 동시 실행):**
   - `ah-flash` (`opencode-go/deepseek-v4.1-flash#high`) · `ah-gpt62` (`openai-codex/gpt-6.2-sol#medium`) · `codex-cli-vanilla` (`gpt-6.2-sol#medium`, 보정된 `compute_codex_overlap_aware_breakdown` 적용) 3자 정면 대결로 **하네스 비교(`ah-gpt62` vs `Codex CLI`)** 와 **체급 비교(`ah-flash` vs `ah-gpt62`)** 를 동시에 수행했다.

---

## 3. 핵심 구현 요약 (How)

- **`crates/harness-providers/src/claude_evaluator.rs`:** `stderr` 병렬 수집 + `finalize_output` 도입(주간/레이트 한도 → `ProviderError::QuotaExhausted`, verdict 없는 `rc != 0` → `ProviderError::Transport`, 명시적 `VERDICT: PASS/FAIL` 존재 시 정상 판정 유지) 및 회귀 단위 테스트 3건 추가 (`cargo test --workspace` `32/32 PASS`).
- **`bench/fullstack_fixtures.py` · `bench/fullstack_oracles.py` · `bench/adapters/fullstack_v2.py` · `bench/adapters/__init__.py`:** `fullstack_v2` 어댑터 등록 및 4대 3계층 모노레포 픽스처·숨김 오라클 구현.
- **`bench/tests/test_fullstack_v2.py` · `bench/tests/test_ab_framework.py`:** 전 오라클 `compile()` 구문 검증 + `SyntaxError`/`ImportError` 금지 + 4/4 초기 **baseline PASS + hidden oracle RED (`FAILED (failures=...)`)** 검증 고정.
- **`bench/run_exp22_p02_fullstack_v2.py`:** 3자 동시 클린룸 실행기 및 `bench/results/exp22-p02-fullstack-v2/` 원장·트레이스 저장.

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 4.1. 초기 실시간 감독 & 포렌식으로 잡은 오라클 결함 2건 (시행착오)

1. **초반 60초 감독에서 오라클 raw string 누락 포착:** 1차 실행 직후 `fs-01 | ah-flash` 실패 로그를 즉시 열어보니 `fullstack_oracles.py`의 삼중 따옴표에 `r'''...'''`가 빠져 `\n`이 줄바꿈으로 깨진 `SyntaxError`였다. 즉시 실행 중단 → 4개 오라클 전부 raw string 전환 + `test_fullstack_v2.py`에 `compile()` 및 `FAILED (failures=...)` 어설션을 추가해 영구 재발 방지 후 처음부터 깨끗하게 재실행했다.
2. **1차 완주 후 `fs-02` FAIL 포렌식에서 Change-Detector 오라클 결합 포착:** 1차 완주 시 `ah-gpt62`와 `codex-cli-vanilla`가 `fs-02`에서 FAIL했는데, 로그를 확인하니 보안 구현은 100% 정답이었고 오라클 77줄이 내부 메서드명(`self.db.get_invoice_naive("inv-b1")`)을 직접 호출해 리팩터링된 코드에서 `AttributeError`/`TypeError`를 낸 결함이었다. 이를 순수 SQL 행 존재 확인(`SELECT id FROM invoices WHERE id = 'inv-b1'`)으로 교정한 뒤 `fs-02` 3자를 동시 재실측해 공정성을 확보했다(이전 3런은 무효 폐기).

### 4.2. 최종 `12/12 PASS` 실측 결과 (`exp22`, 누적 `1,229`트라이얼)

| 비교군 (3계층 풀스택 4과제 합산) | 통과율 | 총시간 | LLM 시간 | 도구 대기 | 고정오버헤드 | 총스텝 | 평균 피크 컨텍스트 | 총비용 (`CoP`) |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ah-flash`** (`deepseek-v4.1-flash#high`) | **4/4** | **`208.9s`** | **`206.5s`** | `2.2s` | `0.17s` | **`28`** | `19,973` | **`$0.0312`** (`$0.0078`) |
| **`ah-gpt62`** (`gpt-6.2-sol#medium`) | **4/4** | **`520.8s`** | **`517.5s`** | `3.2s` | **`0.15s`** | **`33`** | **`13,656`** | **`$0.3597`** (`$0.0899`) |
| `codex-cli-vanilla` (`gpt-6.2-sol#medium`) | **4/4** | `559.7s` | `550.8s` | `0.8s` | `8.16s` | `45` | `29,499` | `$0.5035` (`$0.1259`) |

- **동일 프론티어 모델(`GPT-6.2 medium`)에서 Rust `ah`가 순정 `Codex CLI`를 벽시계 시간까지 전 축 완승:**
  - **총시간 `-7.0%` (`520.8s` vs `559.7s`, 3/4 승) · 비용 `-28.6%` (`$0.3597` vs `$0.5035`, 4/4 전승) · 평균 피크 `-53.7%` (`13,656` vs `29,499`, 4/4 전승) · 총스텝 `-26.7%` (`33` vs `45`, 4/4 전승) · 고정 오버헤드 54배 축소 (`0.15s` vs `8.16s`).**
  - 중·소규모 풀스택 모노레포에서는 `ah`의 `$0 <repo_map>`과 초경량 컨텍스트(`13.6K` vs `29.5K`)가 스텝과 프리필 부하를 크게 줄여, OpenAI 서버 측 `tok/s` 열세까지 뒤집고 순정 `Codex CLI`보다 빠르게 끝냈다.
- **일상 주력 `ah-flash`의 압도적 효율:** 명확한 3계층 보안·멱등성·동시성·XSS 계약 과제에서 `ah-flash`가 **4/4 (100%) PASS · `208.9s` (`2.5–2.7배` 빠름) · `$0.0312` (`11.5–16.1배` 저렴)** 로 완파했다.
- **핵심 교훈 (테스트 무결성):** 벤치마크 오라클은 절대 저장소의 내부 헬퍼 메서드명(`get_invoice_naive` 등)에 결합되면 안 되며, 오직 **공개 HTTP 계약과 영속 DB 상태(SQL)** 만 검증해야 한다.
- **Full Check (`exit 0`):** `git diff --check`, `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets -- -D warnings`, `cargo test --workspace` (`32/32 PASS`), `audit_docs.py . --strict` (`ERROR 0 / WARN 0`), `bench/tests` (`34 OK`), `bench/ab.py doctor` (`adapter:fullstack_v2` 포함 ALL `[PASS]`).
