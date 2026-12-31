> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# `exp33` `baekji` 코어 4대 패치 Before/After 최종 실측 검증 (`0/5 → 4/5`, Senior SWE-bench `3/3` 전원 역전)

## 1. 배경 및 문제 정의 (Why)

직전 포렌식(회고 로그 `2026-12-31-baekji-vs-dsh-forensic-compaction-amnesia-and-async-wait-fix.md`)에서 확인된 `baekji` 코어의 4가지 구조적 결함 — ① `compact_now(12)`의 `_kept` 폐기·`Role::User` 180자 절단·CLI `context_budget_tokens` 누락으로 인한 조기 기억상실, ② `async_bash` `wait: true` 부재 및 `kernel_end_barrier`의 `exit=0` 즉시 종료로 인한 `sleep` 폴링 폭주, ③ `--max-steps 120` 상한, ④ 비-Codex `verify_line` 범위 협소 — 을 `../baekji` 코어에 패치한 뒤, 직전 `exp30`·`exp32`에서 `baekji`가 패배하고 `dsh`가 단독 통과했던 대표 실패 타깃 `5`과제에 대해 동일 봉쇄 클린룸 조건으로 Before/After 실측을 완주했다.

## 2. 검토한 대안과 설계 결정 (Trade-offs)

- **단일 arm 타깃 재검증 vs 전체 스위트 재실행:** 이번 검증의 목적은 코어 4대 패치가 원인 지목 문항을 실제로 복구하는지 인과 검증(Before/After)하는 것이므로, `bench/run_overnight_fullsplit.py`에 `--arms` 옵션을 추가해 동일 봉쇄 클린룸·동일 모델(`DeepSeek V4.1 Flash #high`)·과제별 Docker 이미지 즉시 삭제 조건으로 `baekji` 단일 arm `5`런만 정밀 실행했다.
- **공식 동시 대결 원장 분리 원칙:** `exp30`/`exp32` 공식 동시 대결 원장은 변조하지 않고, 이번 패치 검증 원장은 별도 디렉터리(`bench/results/exp33-core-fixes-after-ssb/`, `bench/results/exp33-core-fixes-after-tbench/`)에 분리 보존한다.

## 3. 핵심 구현 요약 (How)

- `../baekji` 코어 8개 파일 패치 및 `cargo test --workspace` **`76/76` PASS** 확인:
  - `crates/baekji-protocol/src/session.rs`: `Compaction` 엔트리에 하위 호환 `preserved_users`, `kept_messages` 저장 및 `active_messages()` 복원.
  - `crates/baekji-core/src/compaction.rs`: `plan_compaction` 및 `find_safe_split_idx`로 `Role::User` 원문 100% 보존 + `User`/`Assistant` 경계 정렬(고아 `ToolResult` 원천 차단).
  - `crates/baekji-core/src/agent.rs`, `crates/baekji-core/src/lib.rs`: 실제 API 프롬프트 토큰 우선 컴팩션 기준, `kernel_end_barrier` `exit=0` 1턴 복귀, 기본 `max_steps = 200` + 85% 수렴 넛지.
  - `crates/baekji-tools/src/lib.rs`, `crates/baekji-core/src/tool_exec.rs`, `crates/baekji-core/src/prompt.rs`: `bash` `wait: bool` 동기 대기 옵션 추가 및 비-Codex end-to-end 검증 일반화.
  - `crates/baekji/src/main.rs`, `crates/baekji/src/tui/mod.rs`: `--max-steps 200` 기본값 및 CLI `-p` 경로 `ModelCatalog::load_local` `context_window` 예산 반영.
- `agent-harness-lab`: `bench/run_overnight_fullsplit.py`에 `--arms` 옵션 추가 및 `exp33` 원장 저장.

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 4-1. 대표 실패 `5`과제 최종 Before / After / `dsh` 비교

| 스위트 | 과제 | `baekji` Before (`exp30`/`32`) | `baekji` After (`exp33`) | `dsh` (`exp30`/`32`) | 핵심 변화 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Senior SWE-bench** | `electric-fix-resolve-pending-shapes` | FAIL `1/3` (`120`st · `470.0s` · pk `103.2k` · `$0.1023`) | **PASS `3/3`** (`71`st · `570.5s` · pk `200.2k` · `$0.0924`) | PASS `3/3` (`40`st · `441.5s` · pk `178.8k` · `$0.0677`) | 기억상실 해소, 스텝 `-41%` · 비용 `-9.7%` |
| **Senior SWE-bench** | `plausible-fix-cross-site-resource-attach` | FAIL `0/7` (`120`st · `466.2s` · pk `100.5k` · `$0.1155`) | **PASS `7/7`** (`97`st · `720.0s` · pk `375.5k` · `$0.1636`) | PASS `7/7` (`90`st · `643.4s` · pk `214.5k` · `$0.1493`) | `0/7 → 7/7` 완전 역전 |
| **Senior SWE-bench** | `turborepo-perf-reuse-input-hashes` | FAIL `3/4` (`120`st · `415.4s` · pk `94.0k` · `$0.0807`) | **PASS `4/4`** (**`90`st** · `720.0s` · pk `289.5k` · **`$0.1266`**) | PASS `4/4` (`93`st · `720.0s` · pk `216.9k` · `$0.1326`) | `3/4 → 4/4` 역전, `dsh` 대비 스텝·비용(`-4.5%`) 우위 |
| **Terminal-Bench** | `git-multibranch` | FAIL `0/1` (`10`st · `35.5s` · pk `8.1k` · `$0.0035`) | **PASS `1/1`** (`11`st · **`49.8s`** · pk **`11.5k`** · **`$0.0087`**) | PASS `1/1` (`11`st · `95.6s` · pk `25.2k` · `$0.0105`) | `dsh` 대비 시간 `-48%` · 피크 `-54%` · 비용 `-17%` 완승 |
| **Terminal-Bench** | `compile-compcert` | TO `0/1` (`79`st · `600.0s` · pk `58.8k` · `$0.0297`, `sleep` 15회 · LLM `247.7s`) | TO `0/1` (`32`st · `600.0s` · pk `19.4k` · `$0.0133`, `async_detached=0` · LLM `71.6s`) | PASS `1/1` (`37`st · `498.0s` · pk `35.0k` · `$0.0142`) | `wait: true`로 `async_detached 5→0`, LLM 대기 `-71%` · 비용 `-55%` (초반 `apt` Coq 충돌 후 `opam` 선회 지연) |

### 4-2. 핵심 결론

1. **근본 원인 가설의 100% 실증:** Senior SWE-bench `3`과제가 단 1건도 `--max-steps 120`을 넘지 않고(`71`·`97`·`90`스텝) **`3/3` (`100%`) 전원 통과**했다. 과거 `st=120` 조기 종료의 본질은 스텝 부족이 아니라 컴팩션 기억상실 버그로 인한 반복 재탐색이었음이 확정되었다.
2. **전체 역전 효과:** 패치 전 `0/5`였던 대표 실패 타깃이 `4/5`로 회복되며, 동일 모델(`DeepSeek V4.1 Flash #high`) 기준 누적 해결률은 `Senior SWE-bench Full-25` `8/25 → 11/25` (`dsh` `9/25`), `Terminal-Bench 40` `29/40 → 30/40` (`dsh` `29/40`), 무편집 `77`과제 합계 `41/77 → 45/77` (`dsh` `43/77`)로 역전되었다.
3. **위생 확인:** 잔여 벤치 Docker 이미지 `0`개, 호스트 디스크 증감 `0 GB` (`834 GB` 여유), 호스트 사용자 컨테이너 3개 무손상.
