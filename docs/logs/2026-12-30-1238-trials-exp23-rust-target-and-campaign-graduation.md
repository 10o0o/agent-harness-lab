> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# `1,230`–`1,238`트라이얼 최종 졸업 회고: `exp23` Rust 타깃 미니 검증 완주 및 Rust 경량 하네스(`ah`) `1,238`트라이얼 대장정 마감

- **작성일:** `2026-12-30`
- **범위:** 커밋 `92dab8d` (`1,229`트라이얼, `exp22` `P0-2` 완료) 이후 `exp23` (`1,238`트라이얼, 전체 벤치마크 캠페인 최종 졸업)까지
- **주요 산출물:** `bench/run_exp23_rust_target_validation.py`, `bench/results/exp23-rust-target-validation/`, `docs/research/25-exp23-rust-target-mini-validation-2026.md`

---

## 1. 배경 및 문제 정의 (Why)

`exp1`부터 `exp22`까지 누적 `1,229`트라이얼 동안 Python, TypeScript, Go, C, 3계층 풀스택(SQLite + HTTP + Node ESM), 터미널 시스템 과제를 망라하며 자체 Rust 5-crate 경량 하네스(`ah`)를 검증했다. 그러나 정작 Rust 자체를 타깃으로 하는 워크로드(`cargo test`, borrow checker, `unsafe` 포인터 소유권, 콜백 클로저 라이프타임, Rust + C FFI/폴리글랏 빌드)만 포트폴리오 마지막 빈칸으로 남아 있었다.

한편 남아 있던 `P2-4` (Playwright UI/A11y 신규 합성 벤치)와 미구현 `4b` (멀티-MCP 10툴+ 옵트인 `Script Mode`)는 이미 `exp10`에서 멀티-MCP `codemode` 효용이 검증되었고 신규 합성 픽스처 대비 수확 체감이 크므로 `YAGNI` 원칙에 따라 과감히 스킵하기로 확정했다. 대신 **신규 픽스처 작성 `0`줄**로 기존 공식 공개 어댑터(`tbench` + `polyglot`)의 Rust 고난도 3과제만 `9`런 미니 검증(`exp23`)해 전체 벤치마크 캠페인을 깔끔하게 최종 졸업하기로 했다.

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

1. **신규 픽스처 `0`줄 · 공식 어댑터 100% 재사용:**
   - `tbench` / `polyglot-rust-c` (Tier-3 Hard: 백지 설계형 Rust + C 폴리글랏 구현·빌드·임시 산출물 정리)
   - `polyglot` / `rust__doubly-linked-list` (`unsafe` 포인터·소유권 커서 불변식, `cargo test -- --include-ignored`)
   - `polyglot` / `rust__react` (콜백 클로저 라이프타임·반응형 의존성 그래프 전파, `cargo test -- --include-ignored`)
2. **동시 실행 경합 및 디스크 안전 설계:**
   - `polyglot` 3자 동시 실행(`--workers 3`) 시 3개 스레드가 `agent-bench-polyglot-rust:latest`를 중복 빌드하는 경합을 막기 위해, 메인 스레드에서 `_ensure_language_image("rust")`를 1회 선행 빌드(pre-warm)했다.
   - 호스트 컨테이너는 일절 건드리지 않고(`docker system prune -a` 금지), 각 과제 종료 즉시 `agent-bench-tbench-polyglot-rust-c:latest`와 `agent-bench-polyglot-rust:latest` 2종만 개별 `docker rmi -f`로 정리해 디스크 증감을 `0 GB`로 유지했다.
3. **계측 무결성 유지:**
   - 순정 `Codex CLI` 비교군에는 `exp21b`에서 보정된 `compute_codex_overlap_aware_breakdown` (`pure_non_overlap_tps`)을 그대로 적용해 백그라운드 PTY 수명 차감으로 인한 `tok/s` 왜곡을 원천 차단했다.

---

## 3. 핵심 구현 요약 (How)

- `bench/run_exp23_rust_target_validation.py`: `ah-flash` (`opencode-go/deepseek-v4.1-flash#high`), `ah-gpt62` (`openai-codex/gpt-6.2-sol#medium`), `codex-cli-vanilla` (`gpt-6.2-sol#medium`) 3자 동시 클린룸 실행기 작성.
- `ah` 설정은 확정된 최종 프로덕션 기본값(`async_bash.enabled: true`, `shadow_verify.enabled: false`, 단일 4툴 `read`·`grep`·`bash`·`apply_patch`)을 사용했다.
- 초반 실시간 감독으로 `tb-polyglot-rust-c` (`tbench-exec`)와 `pg-rust-dll` (`polyglot-test` 컨테이너 내부 `Compiling doubly-linked-list`) 양쪽 브리지 모두 오류 `0`건으로 정상 동작함을 확인했다.

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 4.1. `exp23` 9런 실측 결과 (`9/9 PASS`, `ah` `stderr` `0`바이트, 잔류 이미지 `0`건)

| 비교군 (Rust 3과제 합산) | 통과율 | 총시간 | LLM 시간 | 도구 대기 | 오버헤드/배리어 | 총스텝 | 평균 피크 | 캐시% | 평균 `tok/s` | 총비용 (`CoP`) |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ah-flash`** (`deepseek-v4.1-flash#high`) | **3/3** | `268.8s` | **`165.3s`** | `20.2s` | `83.24s`\* | `24` | `17,609` | `90.2%` | **`169.4`** | **`$0.0222`** (`$0.0074`) |
| **`ah-gpt62`** (`gpt-6.2-sol#medium`) | **3/3** | `205.9s` | `201.1s` | `4.7s` | **`0.10s`** | `25` | **`9,208`** | `83.8%` | `36.7` | **`$0.1416`** (`$0.0472`) |
| `codex-cli-vanilla` (`gpt-6.2-sol#medium`) | **3/3** | **`189.2s`** | `183.4s` | `0.3s` | `5.56s` | `23` | `21,061` | `92.3%` | `37.4` | `$0.1840` (`$0.0613`) |

*(\* `ah-flash`의 `83.24s`는 `pg-rust-dll` 첫 `cargo` 콜드 컴파일이 `15s`에 `AsyncBash` 분리된 뒤 종료 배리어에서 안전 합류 대기한 `83.15s`임.)*

- **`ah-gpt62` vs 순정 `Codex CLI`:** 통과율 `3/3` 동률, **비용 `-23.0%` (3/3 전승) · 평균 피크 컨텍스트 `-56.3%` (3/3 전승, `tb-polyglot-rust-c` `-80.6%`) · 고정 오버헤드 56배 축소 (`0.10s` vs `5.56s`)**. 오버랩 보정 순수 `tok/s`도 `36.7` vs `37.4 tok/s`로 사실상 동률이 재확인되었다.
- **`ah-flash`의 Rust 완파:** `unsafe` 이중연결리스트와 콜백 클로저 라이프타임(`pg-rust-react` `41.2s` · `$0.0055` 전군 1위)까지 총 `$0.0222` (`Codex CLI` 대비 `8.3배` 저렴)로 `3/3` 완파했다.

### 4.2. `1,238`트라이얼 대장정 최종 졸업 총결산 (살아남은 것 vs 버린 것)

- **최종 채택·동결 (`KEEP / ADOPT` — 프로덕션 Rust `ah` v1, `~/.local/bin/ah`):**
  1. **5-crate 순수 Rust 커널 (`0.10–0.15s` 고정 오버헤드):** `pi-lean` 대비 160–230배, 순정 `Codex CLI` 대비 54–56배 낮은 런타임 오버헤드.
  2. **단일 4툴 + 초경량 1.5K 프롬프트 + `$0 <repo_map>`:** `read` (중복 가드·절단 아웃라인) · 인프로세스 `grep` · `bash` (0ms `stdin` EOF · `&` 데몬 보호 · Pass-Quiet · 1/3+2/3 슬라이서) · 4-pass `apply_patch` (OpenAI Lark Grammar + 비-OpenAI JSON 스키마). 피크 컨텍스트를 순정 `Codex CLI` 대비 `42–56%` 절감.
  3. **커널 내장 `AsyncBash` (`15.0s` 단일 플로어 무폴링 자동 분리):** 고난도 장기 빌드/테스트 과제에서 도구 대기 `-47%` 단축.
  4. **3대 네이티브 와이어 전수 검증 (`OpenAiResponses` · `OpenAiCompletions` · `AnthropicMessages`):** 평시 `OpenCode Go` `deepseek-v4.1-flash#high` 주력 + KST 피크/429 시 `Vercel Token Pass` `deepseek-v4.1-flash-1214#high` 전환 + 고난도/모호 티켓 `openai-codex/gpt-6.2-sol#medium` 승격(보안·암호 과민 거절 시 `OpenCode Go`/`Vercel` 명시 폴백) + 수동 온디맨드 `claude -p` `/eval` (쿼터 안전 분류 완료).
- **데이터로 증명해 과감히 버린 것 (`DROP`):**
  - 상시 14스킬·미사용 서브에이전트 스키마 오염(`exp1`), `explore`/`general` 자동 탐색·테스트 요약 위임(`exp2`), `단문 Spec → Flash` 핸드오프(`exp3`), 정적 저가 심판(`exp4`), `stuck-detector`(`exp5`), 로컬 `codemode` & 영속 셸(`exp9`–`exp10`), 자동 `/plan` 강제(`exp11`), Pull/Poll 및 JS Push 비동기 bash(`exp16`–`exp17b`), `"transport": "sse"`(`exp17a`), `glm-5.3-flash` 주력 채택(`exp20`), `ShadowVerifier` 투기적 선제 실행(`exp21`), `<15s` 조기 분리 플로어(`exp21b`), 온라인 외부 CLI 자동 심판 루프(`exp22` 전 스킵), `P2-4`/`4b` (`YAGNI` 스킵).
- **환경 무결성 및 검증 (`exit 0`):** `/` 여유 `839 GB` (`0 GB` 증감), `exp23` 잔류 Docker 이미지 `0`건, Full Check (`git diff --check`, `cargo fmt --check`, `cargo clippy -D warnings`, `cargo test --workspace`, `audit_docs.py --strict`, `bench/tests`, `bench/ab.py doctor`) 전수 통과로 전체 벤치마크 캠페인을 최종 졸업한다.
