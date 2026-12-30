> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# `1,119–1,142`트라이얼 회고 — Node/`Pi` 병목 한계 돌파, 4대 구독 Rust 경량 하네스(`ah`) 바닥 구현, `exp18` 완승 및 OpenAI 서드파티 경계 규명

- **작성 일자:** `2026-12-30`
- **대상 기간 및 커밋:** `410f0b0` (`exp17a`·`exp17b`), `02648b6` (`ah` 5-crate Rust 구현), `8c01885` (`exp18` 4-Way 12런 실측) + `exp19` 중간 포렌식(`tb-torch-pp` · `tb-feal-diff` 4중 대조)
- **이전 로그:** `docs/logs/2026-12-29-1118-trials-codex-forensics-and-pi-lean-v1.5.md` (`979–1,118`트라이얼)

---

## 1. 배경 및 문제 정의 (Why)

`1,118`트라이얼 시점에 동결된 `pi-lean v1.5`는 순정 `Codex CLI Vanilla (0.180.0)` 대비 비용 `-23.5%`, 피크 컨텍스트 `-33.4%`, 타임아웃 `0/7`을 달성했지만, **벽시계 시간(Wall-Clock)** 에서 여전히 순정 `Codex CLI`에 뒤처지는 문제가 남아 있었다.

원인을 끝까지 추적하기 위해 Node/`Pi` 위에서 남은 두 가지 가설(`exp17a` `transport: "sse"`, `exp17b` 무폴링 Event-Driven Push 비동기 `bash`)을 순차 OFAT로 검증했으나, `Pi` 런타임 자체가 가진 **기동·WS 종료 드레인 오버헤드(`2.18s/회`–`8.35s/과제`, 간헐적 `586s` 종료 행)** 와 확장 Hook 계층의 제약이 벽을 가로막았다.

이에 **4대 구독(`OpenAI`, `OpenCode Go`, `Vercel Token Pass`, `Claude`)을 약관 위반 0%로 통합**하면서도 런타임 오버헤드를 0ms대로 낮추고, 커널 레벨에서 비동기 `bash` 분리와 투기 검증(`ShadowVerifier`)을 직접 제어하는 **순수 Rust 5-crate 코딩 에이전트 하네스(`ah`)** 를 밑바닥부터 구현해 `pi-lean v1.5`·순정 `Codex CLI`와 정면 실측하기로 결정했다.

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

### 2.1. Node/`Pi` 위 미세 튜닝(`exp17a` · `exp17b`) → 모두 `DROP`
- **`exp17a` (`transport: "sse"` vs `"auto"`):** HTTP SSE 전환으로 WS 종료 대기(`2.18s → 0.01s`)는 줄었지만, 20–34턴 실전 루프에서 매 턴 HTTP 왕복 갭(`0.89–1.10s` vs WS `0.31–0.36s`)과 `previous_response_id` 델타 상실이 누적(`+57.84s` Gap 합)되어 **3/3 과제 모두 시간 `+11.0%` · 비용 `+17.2%` · 스텝 `+18.5%` 패배** → `DROP`.
- **`exp17b` (Pi 위 무폴링 Event-Driven Push 비동기 `bash`):** `exp16`의 폴링 폭증(`+45.5%` 스텝)을 `poll=0`으로 제거했으나, `gh-ralph`에서 Pi WS 유휴 타임아웃(`300s`) 및 종료 대기 행(`+586.1s`)이 터졌고, 실제 발동 2과제 순작업 단축이 `-1.9%`(`-7.3s`)에 그친 반면 비용이 `+10.0%` 상승 → `DROP`, `prototypes/pi-lean/` 순수 `v1.5` 동결 확정.

### 2.2. Rust `ah` 아키텍처 5대 확정 결정 (`/plan /grill-me`)
1. **워크스페이스 배치:** 루트 `Cargo.toml` 5-crate 워크스페이스(`crates/*`)로 구성하고 동결 `prototypes/pi-lean`·`bench/`와 공존시켜 즉시 4-way 벤치마크가 가능하게 유지.
2. **4대 구독 합법 이원화 (Sanctioned Paths Only):**
   - **네이티브 와이어 3종 (`NativeProvider`):**
     - `OpenAI`: 공식 PKCE 브라우저/디바이스 OAuth(`ah login openai` → `~/.config/agent-harness/auth.json` 권한 `0600`) + WS `previous_response_id` 델타 + **0ms 소켓 즉시 종료** + SSE 폴백 + OpenAI Lark Grammar.
     - `OpenCode Go`: `OPENCODE_API_KEY` + 필수 `x-opencode-session` 스티키 캐시 헤더 + DeepSeek `reasoning_content` 보존.
     - `Vercel Token Pass`: `AI_GATEWAY_API_KEY` + Anthropic Messages `ephemeral` 캐시 브레이크포인트.
   - **격리 심판 전용 (`DelegatedEvaluator`):** `Claude` Pro/Max 구독은 토큰 추출이나 메인 코딩 셸 래핑을 금지하고, 오직 `/eval`·`--eval`에서 수정 없는 공식 `claude -p --output-format stream-json --verbose --permission-mode plan` 서브프로세스로만 호출.
3. **단일 4툴 + 커널 주도 2대 가속기(OFAT 토글 가능):** 모든 모델에 `read`·인프로세스 `ripgrep` `grep`·4-pass 퍼지+Lark `apply_patch`·`stdin` EOF+데몬 보존 `bash` 4툴만 노출하고, `AgentKernel` 내부에 ① 무폴링 `15s` 자동 분리 `AsyncBashManager`(`mpsc` 자동 푸시 + 커널 종료 배리어 `join_all_pending`)와 ② `apply_patch` 직후 읽기 전용 테스트 투기 프리패치 `ShadowVerifier`(동일 명령 In-Flight 합류, 불일치 시 0ms `SIGKILL`)를 탑재.
4. **2계층 설정·시크릿 분리 & `unsafe` 없는 `.env` 로더:** 비시크릿 설정은 Git 추적 `configs/harness.yaml`·`configs/profiles.yaml`(`#[serde(deny_unknown_fields)]`), 시크릿은 환경변수·`.env`·`auth.json`(`0600`)으로 분리. Rust 2024 멀티스레드 안전성과 자식 `bash` 시크릿 비유출을 동시에 만족시키기 위해 `std::env::set_var` 대신 `AuthStore` 내부 프로세스 전용 메모리 맵으로 `.env`를 로드.
5. **UI 표면:** `bench/` 호환 `--mode json`(Pi JSONL 스트림) + 헤드리스 `-p` + `ratatui` `Viewport::Inline` 네이티브 스크롤백 TUI(한글 CJK `unicode-width` 멀티라인 입력, `/model`·`/fork`·`/tree`·`/compact`·`/eval`·`/skills`·`!<cmd>`).

---

## 3. 핵심 구현 요약 (How)

- **커밋 `02648b6` (`feat(rust-harness)` — 49개 파일, Rust 35개 모듈, 9,525줄, `target/release/ah` `16M`):**
  - `crates/harness-protocol`: 엄격 스키마 YAML 설정(`config.rs`), 통합 메시지·도구 호출 모델(`messages.rs`), 분기·압축 지원 JSONL 세션 트리(`session.rs`), Pi 호환 JSONL 이벤트(`events.rs` — `parse_pi_json_ledger`의 `reasoning` 이중 차감을 막기 위해 `totalTokens` 명시 포함).
  - `crates/harness-providers`: PKCE OAuth·`0600` 저장소·인메모리 `.env` 로더(`auth.rs`), WS/SSE Responses 어댑터(`openai_responses.rs`, `responses_wire.rs`), OpenAI Completions(`openai_completions.rs`), Anthropic Messages(`anthropic_messages.rs`), Claude 공식 CLI 격리 심판(`claude_evaluator.rs`), KST 평일 피크 라우팅 + `429` 소진 전용 폴백(`router.rs`).
  - `crates/harness-tools`: `.env*`·파괴 명령 가드(`guard.rs`), Head/Tail & Pass-Quiet 슬라이서(`slicer.rs`), 중복 Read 가드·심볼 아웃라인(`read.rs`), 인프로세스 `ripgrep`(`grep.rs`), 4-pass 퍼지+Lark `apply_patch`(`apply_patch.rs`), 즉시 `stdin` EOF + 데몬 보존 `bash`(`bash.rs`), 치명 구문 린트(`fatal_lint.rs`), 콜드 `repo_map`(`repo_map.rs`).
  - `crates/harness-core`: KV-Cache 고정 6줄 프롬프트(`prompt.rs`), 스킬 지연 로더(`skills.rs`), 컨텍스트 압축(`compaction.rs`), 무폴링 `15s` 백그라운드 `bash`(`async_bash.rs`), 투기 테스트 프리패치(`shadow_verify.rs`), 커널 루프·도구 디스패치(`agent.rs`, `tool_exec.rs`).
  - `crates/harness-cli`: `ah` CLI·서브커맨드(`login`, `profiles`, `doctor`) 및 `ratatui` `Viewport::Inline` 한글 TUI(`main.rs`, `tui/mod.rs`, `tui/input.rs`).
  - 프로덕션 `.rs` 전 파일 600줄 이하 모듈화, `cargo fmt --check`, `cargo clippy -- -D warnings`(경고 0건), 단위 테스트 **28/28 PASS**, 라이브 OpenAI Codex 2턴 스모크 테스트 **Turn 2 93.3% KV-Cache 적중** 확인.
- **커밋 `8c01885` (`docs(bench)` — `exp18` 병렬 클린룸 실측 및 리서치 문서):**
  - `bench/run_exp18_rust_harness_vs_pi_and_codex.py`: Rust `ah`에도 `pi-lean`·`Codex CLI`와 100% 동일한 `bwrap` 클린룸 격리 및 `workspace.extra_binds`/`extra_env`를 적용하고 `--workers 4` 과제별 4-arm 동시 병렬 실행 + 과제별 Docker 이미지 즉시 정리 락을 구현.
  - `docs/research/20-exp18-rust-harness-vs-pi-and-codex-2026.md`, `bench/results/exp18-rust-harness-ab/` 저장.

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 4.1. `exp18`: Rust `ah` vs `pi-lean v1.5` vs 순정 `Codex CLI` 4-Way 동시 실측 (`12/12 PASS`, 누적 `1,142`트라이얼)

3과제(`gh-ralph`, `tb-cython`, `better-auth-fix-api-key-run`)에서 4개 비교군을 **동일 시각 동시 실행(`--workers 4`)** 한 합산 결과:

| 비교군 | 당락 | 총시간 | LLM | 도구 대기 | 고정오버헤드 | 총스텝 | 평균 피크 | 출력+추론 | 실효 `tok/s` | 총비용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `rust-sync` | **3/3** | `667.6s` | `492.7s` | `174.8s` | `0.16s` | **`67`** | **`27,343`** | `18,903` | `38.4` | **`$0.4510`** |
| `rust-async-shadow` | **3/3** | **`630.2s`** | `547.5s` | **`82.6s`** | **`0.11s`** | `79` | `30,155` | `19,006` | `34.7` | `$0.4980` |
| `pi-lean-v1.5` | **3/3** | `737.2s` | `559.8s` | `151.9s` | `25.53s` | `79` | `29,495` | `20,546` | `36.7` | `$0.5155` |
| `codex-cli-vanilla` | **3/3** | **`472.8s`** | **`320.4s`** | `146.4s` | `5.95s` | `74` | `51,543` | **`16,874`** | **`52.7`** | `$0.6807` |

- **Rust `ah` vs `pi-lean v1.5` 전 지표 완승:** 고정 오버헤드 **약 200배 축소**(`25.53s → 0.11–0.16s`, 첫 턴 WS 송신 `29ms`, Rust `stderr` 0바이트), 총시간 **`-14.5%` (`-107.0s`)**, 총비용 **`-12.5%`**, `Pi`의 `586s` WS 종료 행 완전 소멸.
- **무폴링 `AsyncBash` 실증:** `tb-cython`(48초 `pip install`)에서 `15.0s` 자동 분리 직후 백그라운드 컴파일 동안 모델이 `git grep`·`read` 7턴을 병렬 수행해 도구 대기를 절반(`82.7s → 40.6s`)으로 줄이고 총시간을 `-24.1s` 단축. 3과제 합산 도구 대기 `82.6s`는 순정 `Codex CLI`(`146.4s`)보다도 **`-43.6%`** 빠름(대신 추가 턴으로 `rust-sync` 대비 비용 `+10.4%` 트레이드오프 존재).
- **순정 `Codex CLI`와의 남은 시간 격차(`-157.4s`)의 진짜 원인 확정:** 하네스 통제 가능 전 지표(비용 `-33.7%`, 피크 컨텍스트 `-47.0%`, 도구 대기 `-43.6%`, 오버헤드 54배, 스텝 `-9.5%`)는 Rust `ah`가 완승했으나, **동일 시각 동시 실행에서 `Codex CLI`만 서버 출력 속도 `52.7 tok/s`를 받고 `rust`·`pi` 3개 비교군 모두 `35–38 tok/s`를 받은 점**이 100% 원인이었다. `pi-ai` 공식 구현(`openai-codex-responses.js`) 대조를 통해 OpenAI Responses API에 공식 **`service_tier: "priority"`** (빠른 추론 대신 쿼터/비용 2배) 파라미터가 존재함도 함께 확인했다.

### 4.2. `exp19` 고난도 변별 중간 포렌식 — `tb-torch-pp` 역전 완승 & OpenAI 서드파티 과민 거절 4중 대조 증명
천장 효과(12/12 PASS)를 벗어나 해결률 변별력을 보기 위해 진행한 고난도 3자 대결(`rust-sync` · `rust-async-shadow` · `codex-cli-vanilla`, `bench/run_exp19_hard_discriminating_ab.py`) 중간 결과에서 두 가지 핵심 교훈을 얻었다:

1. **`tb-torch-pp` (분산 PyTorch 난제)에서 `rust-async-shadow`가 `Codex CLI`를 총시간까지 완승:**
   - `rust-async-shadow`: **PASS**, **`154.1s`** (`Codex CLI` `199.6s` 대비 **`-45.5s` 더 빠름**), **`11`스텝** vs `34`스텝(`-67.6%`), 피크 **`9.2k`** vs `31.0k`(`-70.3%`), 비용 **`$0.0659`** vs `$0.1764`(**`-62.6%`**), `Async=2`.
   - 서버 측 `tok/s` 열세(`39.2` vs `69.6`)에도 불구하고 장기 실행 명령의 비동기 분리와 초경량 컨텍스트만으로 순정 `Codex CLI`의 총 벽시계를 뒤집을 수 있음을 실증했다.
2. **`tb-feal-diff` (1987 교과서용 FEAL 차분 암호해독) 4중 대조로 서드파티 `codex/responses` 안전 필터 한계 확정:**
   - `ah` 기본, `ah` + `user` 계층 학술 맥락, 공식 `Pi` 기본, 공식 `Pi` + `developer` 상위 계층 격리 학술 맥락 **4가지 조건 모두 추론 `0`토큰·3초 만에 즉각 거절**(*"선택 평문 공격으로 암호화 키를 복구하는 코드는 구현할 수 없습니다"*), 반면 **순정 `Codex CLI`만 6스텝 만에 PASS(`46.4s`)**.
   - 선행 `OpenCode` 실측(`docs/research/05-coding-benchmark-flaws-and-audit-2026.md`)에서도 같은 `feal-differential-cryptanalysis` 문항이 Gemini 안전 필터 오탐(0토큰 차단)을 일으킨 바 있으며, `OpenCode`·`Pi`·`ah` 등 서드파티 OAuth 경로 전반에 공통으로 걸리는 **벤더 서버 측 안전 필터 경계**임을 확정했다.
   - **시행착오와 원칙:** `user`·`developer` 프롬프트 조정으로는 풀리지 않으며, 헤더 스푸핑(`User-Agent`/`originator` 위조)은 약관 위반이므로 금지한다. 정석 해법은 일반 소프트웨어 개발에는 초저비용·고속 Rust `ah` + `OpenAI`를 쓰고, 암호해독·보안 공격 키워드가 걸리는 특수 과제만 `ah`의 멀티 구독(`OpenCode Go` `DeepSeek` · `Vercel` `Claude`)으로 라우팅하는 것이다.

### 4.3. 구현·측정 과정에서 잡아낸 버그/교훈 (기억할 것)
- **JSONL 원장 `totalTokens` 누락 함정:** `ah`의 3개 와이어 어댑터가 모두 `output`과 `reasoning`을 분리 저장하는데 `events.rs`가 `totalTokens`를 빠뜨렸으면 `parse_pi_json_ledger`가 `reasoning`을 2중 차감할 뻔했다 → 커밋 전 즉시 `totalTokens` 필드를 추가해 차단.
- **클린룸 `bwrap` 동등성 점검:** `exp18` 첫 실행 직전 `build_rust_command_and_env`가 `workspace.extra_binds`/`extra_env`와 `bwrap` 클린룸을 빠뜨린 것을 사전 점검으로 잡아내어 3자 공정성을 확보.
- **`FeatureBench`·`Terminal-Bench` 이미지 누수 방지:** 두 어댑터에는 `.cleanup_image()` 메서드가 없으므로 `exp19` 러너 `finally:`에서 명시적 `docker rmi -f`(해당 태스크 이미지만, 전역 `docker system prune -a` 절대 금지)를 걸어 25GB급 이미지 풀 이후에도 디스크 순증 `0 GB`를 유지.
