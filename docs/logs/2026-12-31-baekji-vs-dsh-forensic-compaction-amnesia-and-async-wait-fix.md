> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# `baekji` vs `dsh` 당락 분기 포렌식: 컴팩션 전면 기억상실(`_kept` 유실)·`async_bash` 폴링 함정·`--max-steps 120` 원인 분석 및 코어 4대 패치 (중간 기록)

## 1. 배경 및 문제 정의 (Why)

오픈소스 공개 방어 캠페인(`exp29`–`exp32`, 무편집 Full-Split `77`과제 `154`런 + `L1 k=3` `18`런)에서 `baekji`는 DeepSeek 자사 공식 824패키지 하네스 `dsh`와 모든 스위트에서 통계적 동률(`p = 1.000`, 합계 `41/77` vs `43/77`)을 기록하면서 평균 피크 컨텍스트 `-25.9%`, 총 시간 `-3.4%`, `L1 k=3` `18/18` vs `13/18`(`dsh` `429` 조기 중단 5건)을 달성했다.

그러나 **"정확히 어떤 문항에서 `baekji`와 `dsh`의 당락이 갈렸는가?"**를 원시 원장(`results.json`)과 트레이스(`traces/*.trace.json`), `../baekji` 러스트 소스 코드까지 교차 포렌식한 결과, 단순 확률 편차가 아니라 **실제 하네스 코어 버그·설계 빈틈 4가지**가 한꺼번에 드러났다.

### 1-1. 당락이 갈린 문항 전수 진단 (`baekji` 단독 승 vs `dsh` 단독 승)

- **`exp30` Senior SWE-bench Full-25 (`8/25` vs `9/25`):**
  - `baekji` 단독 승 `3`건: `better-auth-fix-resolve-dynamic-baseurl` (`7/7` vs `6/7`), `immich-fix-server-live-photo` (`4/4` vs `2/4`), `prefect-fix-resolve-race-condition` (`3/3` vs `2/3`).
  - `dsh` 단독 승 `4`건: `electric-fix-resolve-pending-shapes` (`1/3`), `plausible-fix-cross-site-resource-attach` (`0/7`), `posthog-fix-llm-gateway-add` (`2/8`), `turborepo-perf-reuse-input-hashes` (`3/4`).
  - **공통 이상 징후:** `dsh` 단독 승 `4`건 **전부**에서 `baekji`는 720초 타임아웃까지 3–5분이나 남기고 기본 스텝 상한 **`st=120`**에서 강제 종료되었고, 피크 컨텍스트가 기이하게 `94k–109.5k` 구간에 묶여 있었다(동일 과제 `dsh` 피크 `178.8k–216.9k`).
- **`exp31a` SWE-bench-Live Core-12 (`4/12` vs `5/12`):**
  - `dsh` 단독 승 `1`건: `openai__openai-agents-python-1601` (`baekji` `3/4` 통과 후 1개 어설션 누락 정상 종료 — 하네스 결함 없는 `k=1` 모델 편차).
- **`exp32` Terminal-Bench 2.0 40/88 (`29/40` vs `29/40` 완전 동률):**
  - `baekji` 단독 승 `4`건: `code-from-image` (`dsh` `600s` TO), `kv-store-grpc` (`19.3s` vs `dsh` 논리 실패), `largest-eigenval` (`dsh` `rc=1`), `torch-pipeline-parallelism` (`dsh` `rc=1`).
  - `dsh` 단독 승 `4`건:
    - `compile-compcert`: `async_detached=5`, **`sleep 14; echo ok`를 15회 반복**하며 LLM 대기/디코드만 `247.7s`를 태우다 `600s` 타임아웃(`79`스텝).
    - `caffe-cifar-10`: `async_detached=15`, **`sleep 10`/`sleep 25`를 11회 반복**(`sleep 25`가 다시 15s에 백그라운드로 디태치).
    - `gcode-to-text`: LLM 디코드 `473.1s`, 피크 `173.2k`에서 컴팩션 발동 후 이전 분석 결과를 잃고 자기 자신의 `session.jsonl`을 뒤지다 `600s` 타임아웃.
    - `git-multibranch`: `35.5s` (`10`스텝) 만에 `git update-ref -d` 직후 end-to-end `git push`·`https://localhost:8443` 재검증 없이 성급히 종료.
- **`exp31b` L1 마이크로 `k=3` (`18/18` vs `13/18`):**
  - `dsh` 실패 `5`건 전부 `HTTP 429` 레이트리밋 즉시 중단(`1`스텝 4건, `3`스텝 1건).

### 1-2. 코드 포렌식으로 확정된 진짜 근본 원인 4가지

1. **[치명] 컴팩션 전면 기억상실 버그 (`agent.rs`, `session.rs`, `compaction.rs`, `main.rs`):**
   - `crates/baekji-core/src/agent.rs:412`의 `compact_now(12)`가 `let (summary, _kept, dropped) = compact_history(&msgs, keep_recent);`에서 **`_kept`를 그대로 버리고** `session.append_compaction(summary, dropped)`만 기록하고 있었다.
   - `crates/baekji-protocol/src/session.rs:197`의 `active_messages()`는 마지막 `Compaction` 엔트리 이후만 슬라이싱하므로, 컴팩션이 1번 발동하는 순간 **최근 메시지가 `0`개만 남고 대화가 `95k → 2.5k` 토큰으로 100% 초기화**되었다.
   - 설상가상으로 `crates/baekji-core/src/compaction.rs:36`은 원본 `Role::User` 과제 프롬프트까지 **180자로 절단**해 버렸다.
   - 게다가 `crates/baekji/src/main.rs`의 CLI(`-p`, `--mode json`) 경로는 TUI와 달리 `ModelCatalog::load_local()`의 모델별 `context_window`(DeepSeek `1M`, GPT-6.2 `500k`)를 `kernel.set_context_budget(...)`에 전달하지 않아 `context_budget_tokens`가 기본 `180,000`(90% 임계 `162,000`)에 고정되어 있었고, `estimate_messages_tokens`의 거친 `chars / 4` 추정치가 실제 API 토큰을 약 `1.6배` 과대평가해 **실제 `90k–103k` 토큰에서 과제당 2–4번씩 조기 기억상실이 반복 발동**했다.
   - `exp30` 4과제에서 `baekji`가 피크 `94k–109k`에 머문 채 같은 파일을 다시 읽으며 `st=120`을 소진한 진짜 원인이 바로 이 연쇄 버그였다.
2. **`async_bash`의 `sleep` 폴링 함정 (`baekji-tools/src/lib.rs`, `tool_exec.rs`, `agent.rs`, `prompt.rs`):**
   - `make`나 `caffe train`처럼 `15s`를 넘는 순차 빌드/학습 명령이 백그라운드로 디태치된 뒤 병렬로 할 다른 작업이 없을 때, `bash` 툴에 동기 대기(`wait: true`) 옵션이 없었고, 모델이 턴을 넘겨 `kernel_end_barrier`가 `join_all_pending()`을 끝내도 `record_bg_completions`가 `exit_code == 0`이면 `needs_followup = false`를 반환해 **후속 단계(`make install`, 결과 평가)를 못 하고 세션을 즉시 `break` 종료**해 버렸다.
   - 그 결과 모델이 세션을 유지하려고 `sleep 14; echo ok`를 15번씩 호출하는 최악의 우회 패턴이 발생했다.
3. **`--max-steps 120` 초기 안전장치 과소 설정 (`agent.rs`, `main.rs`):**
   - Rust 하네스 최초 커밋(`02648b6`)에서 무한 루프 방지용으로 넣은 `120`이 초대형 모노레포 심층 디버깅에서는 정상 탐색 도중 강제 절단을 유발했다.
4. **비-Codex `verify_line` 범위 협소 (`prompt.rs`):**
   - 비-Codex(DeepSeek)용 검증 문구가 `"any code change"`와 `"test/build command"`에만 초점이 맞춰져 있어, 코드 편집이 없는 DevOps/인프라 설정 과제(`git-multibranch`)에서 end-to-end 확인 없이 종료하기 쉬웠다.

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

| 항목 | 선택한 설계 | 기각한 대안과 이유 |
| :--- | :--- | :--- |
| **컴팩션 복구** | `SessionEntryKind::Compaction`에 하위 호환 필드(`#[serde(default)] preserved_users`, `kept_messages`) 추가 + `plan_compaction`에서 `Role::User` 원문 100% 보존 + `Role::User`/`Role::Assistant` 경계 정렬(고아 `ToolResult` 원천 차단) | 컴팩션 자체를 삭제(초장기 세션에서 컨텍스트 한도 초과 시 크래시 위험)하거나 새 `Message` 엔트리를 중복 append(JSONL 이력·`rewind_last_user_turn` 오염) |
| **컴팩션 발동 기준** | 직전 턴 실제 API 프롬프트 토큰(`last_api_context_tokens`) + 이후 신규 추가 메시지 추정치(`estimate_messages_tokens(&active_msgs[last_api_msg_count..])`) 우선 + CLI에서도 `ModelCatalog::load_local` `context_window` 반영 | `chars / 4` 계수만 튜닝(코드·JSON·비영어권 토크나이저 편차에 취약하며 API 실측값이 이미 매 턴 도착함) |
| **`async_bash` 순차 빌드 대기** | `bash` 스키마에 선택 파라미터 `wait: bool`(기본 `false`) 추가 + `kernel_end_barrier` 회수 후 `exit_code == 0`이어도 무조건 1턴 재개(`continue`) | `async_bash` 자체를 끄기(병렬 탐색·테스트 오버랩 이점 상실) 또는 별도 `wait_bg` 도구 신설(도구 수 증가·스키마 토큰 증가) |
| **스텝 예산** | 기본 `--max-steps`를 `120 → 200`으로 상향 + `85%` 지점(기본 170스텝) 1회 수렴 넛지 주입 | 무제한 스텝(무한 루프 비용 폭주 위험) |
| **프롬프트 검증 문구** | 비-Codex `verify_line`에 `"code or environment/config change, verify all requested behaviors end-to-end"` 반 줄 일반화 (`openai-agents-1601` 같은 단발 모델 편차는 손대지 않음) | 과제별 체크리스트 하드코딩(벤치마크 과적합 및 Turn-1 프롬프트 세금 증가) |

---

## 3. 핵심 구현 요약 (How)

### `../baekji` 코어 패치 (`8`개 파일, `+681 / -44`)

- `crates/baekji-protocol/src/session.rs`:
  - `SessionEntryKind::Compaction`에 `preserved_users: Vec<Message>`, `kept_messages: Vec<Message>`(`#[serde(default, skip_serializing_if = "Vec::is_empty")]`) 추가 및 `append_compaction_with_kept(...)` 구현.
  - `active_messages()`가 `[preserved_users..., <compacted_history>, kept_messages..., 이후 메시지...]` 순서로 정확히 복원하며 기존 `.jsonl` 세션과 100% 하위 호환 유지.
- `crates/baekji-core/src/compaction.rs`:
  - `plan_compaction` 및 `find_safe_split_idx` 신설: `Role::User` 프롬프트 원문 100% 보존(180자 절단 제거), `Role::ToolResult` 위에서 잘리지 않도록 후방 우선·전방 폴백으로 `Role::User`/`Role::Assistant` 경계 정렬, 다중 턴/연쇄 컴팩션 지원.
  - 단위 테스트 2종 추가(`preserves_full_user_prompt_verbatim_and_aligns_tool_boundaries`, `preserves_multi_turn_user_prompts_and_handles_forward_alignment`).
- `crates/baekji-core/src/agent.rs`, `crates/baekji-core/src/lib.rs`:
  - `compact_now`가 `plan_compaction` 결과를 `append_compaction_with_kept`로 저장하고 `last_api_context_tokens`/`last_api_msg_count` 초기화.
  - `estimate_active_context_tokens`에서 직전 턴 실제 API 프롬프트 토큰 + 신규 메시지 델타 추정치 우선 적용.
  - `kernel_end_barrier`에서 백그라운드 잡 회수 시 `exit_code == 0`이어도 무조건 `continue`로 1턴 복귀.
  - 기본 `max_steps: 200` + 85% 도달 시 1회 `step_budget_nudge` 주입.
  - 기존 `kernel_end_barrier_joins_detached_bash_and_shadow_coalesces` 테스트를 `Turn 6` `BG_OK` 수신 검증까지 강화하고 신규 통합 단위 테스트 4종 추가(`compact_now_preserves_original_prompt_and_recent_messages_without_orphan_tool_results`, `proactive_compaction_prefers_api_context_tokens_over_chars_estimate`, `bash_wait_true_bypasses_async_detach_and_runs_to_completion`, `step_budget_nudge_fires_once_at_85_percent`).
- `crates/baekji-tools/src/lib.rs`, `crates/baekji-core/src/tool_exec.rs`, `crates/baekji-core/src/prompt.rs`:
  - `bash` 스키마에 `wait: bool` 추가, `wait=true` 시 `async_bash` 15s 디태치를 우회해 `timeout`까지 동기 포그라운드 실행.
  - `prompt.rs`에 `wait: true` 안내·`sleep` 폴링 금지·비-Codex `verify_line` end-to-end 검증 일반화 반영.
- `crates/baekji/src/main.rs`, `crates/baekji/src/tui/mod.rs`:
  - `--max-steps` 기본값 `120 → 200`.
  - `tui::ModelCatalog` 재노출 후 CLI `-p` (`--mode json` 포함)에서도 `ModelCatalog::load_local(...).context_window_for(...)`를 `kernel.set_context_budget(ctx)`에 즉시 주입.

### `agent-harness-lab` 벤치 러너 보강

- `bench/run_overnight_fullsplit.py`: 단일 arm 타깃 재검증용 `--arms` 플래그(기본 `baekji,dsh`) 추가.

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 4-1. 단위 테스트 및 릴리즈 빌드

- `cargo test --manifest-path ../baekji/Cargo.toml --workspace`: **`76/76` 전부 통과** (`baekji` 21 + `baekji-core` 20 + `baekji-protocol` 6 + `baekji-providers` 18 + `baekji-tools` 11, 실패 0).
- `cargo build --manifest-path ../baekji/Cargo.toml --release --bin baekji`: 경고 0, 정상 빌드 및 `--max-steps [default: 200]` 확인.

### 4-2. 대표 실패 타깃 5과제 Before/After 실측 (중간 스냅샷: 3/5 완료, 2/5 실행 중)

동일 봉쇄 클린룸(`bwrap` + 치트 차단, 과제별 Docker 이미지 즉시 삭제) 및 동일 모델(`DeepSeek V4.1 Flash #high`) 기준:

| 스위트 | 과제 | Before (`exp30`/`exp32`) | After (`exp33`, 패치 후) | 관찰된 변화 |
| :--- | :--- | :--- | :--- | :--- |
| **Senior SWE-bench** | `electric-fix-resolve-pending-shapes` | FAIL `1/3` (`120`st · `470.0s` · pk `103.2k` · `$0.1023`) | **PASS `3/3`** (`71`st · `570.5s` · pk `200.2k` · `$0.0924`) | **기억상실 완전 해소**, 스텝 `-41%`, 비용 `-9.7%` 절감하며 즉각 통과 |
| **Terminal-Bench** | `git-multibranch` | FAIL `0/1` (`10`st · `35.5s` · pk `8.1k` · `$0.0035`) | **PASS `1/1`** (`11`st · `49.8s` · pk `11.5k` · `$0.0087`) | end-to-end 검증 일반화 후 깔끔히 통과 |
| **Terminal-Bench** | `compile-compcert` | TO `0/1` (`79`st · `600.0s` · pk `58.8k` · `$0.0297`, `sleep` 15회 · LLM `247.7s`) | TO `0/1` (`32`st · `600.0s` · pk `19.4k` · `$0.0133`, `async_detached=0` · LLM `71.6s`) | **`wait: true` 정상 작동**: 디태치 `5 → 0`, LLM 오버헤드 `-71%`, 스텝 `-59%`, 비용 `-55%`. 이번 런은 모델이 초반 `apt` Coq 경로로 509s에 Flocq 충돌 후 `opam` 선회가 늦어 600s 마감 |
| **Senior SWE-bench** | `plausible-fix-cross-site-resource-attach` | FAIL `0/7` (`120`st · `466.2s` · pk `100.5k` · `$0.1155`) | *(실행 중)* | 결과 수거 후 별도 업데이트 예정 |
| **Senior SWE-bench** | `turborepo-perf-reuse-input-hashes` | FAIL `3/4` (`120`st · `415.4s` · pk `94.0k` · `$0.0807`) | *(대기 중)* | 결과 수거 후 별도 업데이트 예정 |

### 4-3. 핵심 회고

1. **"피크 컨텍스트가 낮다"는 숫자만 보고 안심하면 치명적 버그를 놓친다:** `exp30`에서 `baekji` 평균 피크가 `dsh`보다 `-36.9%` 낮아 보였던 수치 뒤에는 실제로 **`compact_now`가 `_kept`를 버려 `95k → 2.5k`로 매번 기억을 초기화하던 버그**가 숨어 있었다. 트레이스 `turns`와 소스를 끝까지 대조한 덕분에 스텝 120 상한 문제의 진짜 뿌리를 잡을 수 있었다.
2. **도구 설계는 "정상 경로"뿐 아니라 "할 일이 없을 때의 대기 경로"까지 닫아야 한다:** `async_bash`의 `15s` 자동 디태치는 병렬 작업이 있을 땐 훌륭하지만, 순차 빌드(`make`, `caffe train`)에서 `wait: true` 탈출구와 `exit=0` 배리어 복귀가 없으면 모델이 `sleep` 폴링 꼼수로 LLM 시간을 통째로 낭비한다. `compile-compcert`에서 `wait: true` 도입 직후 `async_detached` `5 → 0`, LLM 시간 `-71%`로 즉각 입증되었다.
3. **CLI와 TUI의 초기화 경로를 분리하지 말라:** TUI에만 `ModelCatalog::load_local` 기반 `context_budget_tokens` 주입이 있었고 CLI `-p` 경로가 누락되어 있었다. 모든 헤드리스 벤치마크와 자동화 호출이 CLI 경로를 타므로, 모델 카탈로그 기반 예산 초기화는 진입점 공통 경로에 두어야 한다.
