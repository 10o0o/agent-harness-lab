# 2026-12-30 정정 로그: `exp26` `ah-astra` 와이어 `"high"` 다운그레이드 버그 발견 및 `openai_responses.rs` `Xhigh`/`Max` 패스스루 패치

> 아카이브 전용 정정 기록 (누적 `1,262`트라이얼 기준). 에이전트 자동 로딩 대상이 아닙니다.

## 1. 발견 경위

- `exp27` (`gpt-6.3-astra#max`) 실행 직전, OpenAI Responses 와이어 직렬화(`crates/harness-providers/src/openai_responses.rs:151`)와 `Codex CLI 0.180.0` 내장 모델 스펙을 교차 점검하다가 버그를 발견했다.
- `Codex CLI 0.180.0` 내장 `gpt-6.2-sol` · `gpt-6.3-astra` 스펙은 `low`, `medium`, `high`, `xhigh`, `max`를 모두 공식 지원함에도, `openai_responses.rs:151`이 `ThinkingLevel::Xhigh | ThinkingLevel::Max => "high"`로 조용히 클램핑하고 있었다.

## 2. `exp26` 해석 정정

- **`codex-cli-astra` (`exp26`):** 실제로 `"effort": "xhigh"`로 전송됨 (`19,582` 추론 토큰 · `102`스텝 · 피크 `147,740` · `1,059.6s` · `$6.6432`, `verify 2/4`). 따라서 **"`GPT-6.3 Astra #xhigh`에서도 `ssb-prefect-rec` `2/4` 천장이 안 깨졌다"** 는 모델 결론은 유효하다.
- **`ah-astra` (`exp26`):** 요청은 `#xhigh`였으나 실제 와이어 전송은 **`"effort": "high"`** 였다 (`8,208` 추론 토큰 · `40`스텝 · 피크 `70,102` · `759.4s` · `$1.9103`, `verify 2/4`).
- **철회하는 해석:** `exp26`에서 보고했던 "`#xhigh` 동일 조건에서 `ah`가 순정 대비 비용 `-71.2%` · 시간 `-28.3%` 폭주 억제"는 **`ah(실효 high)` vs `Codex CLI(실효 xhigh)`의 비대칭 비교**였으므로 정정 철회한다. (기존 `#medium` `exp24` · `#high` `exp24b`까지의 비교는 양쪽 모두 동일 `effort`였으므로 100% 유효.)

## 3. 패치 및 검증

- `crates/harness-providers/src/openai_responses.rs`: `ThinkingLevel::Xhigh => "xhigh"`, `ThinkingLevel::Max => "max"`로 수정하고 `passes_xhigh_and_max_reasoning_effort_to_responses_body` 단위 테스트 추가.
- `cargo fmt --check`, `cargo clippy -- -D warnings`, `cargo test --workspace` (`60 passed`), `cargo build --release --bin ah` 통과 후, 패치된 바이너리로 양쪽 동일 `"effort": "max"` 공정 비교(`exp27`) 진행.
