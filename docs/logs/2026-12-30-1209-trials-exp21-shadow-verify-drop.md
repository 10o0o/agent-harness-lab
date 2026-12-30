> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# `1,198`–`1,209`트라이얼 회고: `exp21` `ShadowVerifier` 단일 변인 OFAT 실측 · `AsyncBash`와의 공적 분리 및 기본값 `OFF` (`DROP`)

- **작성일:** `2026-12-30`
- **범위:** 커밋 `60029d4` (`1,197`트라이얼, `exp20` 완료) 이후 `ba0d75a` (`1,209`트라이얼, `exp21` `12`런 및 `shadow_verify: false` 확정)까지
- **주요 산출물:** `configs/harness.yaml`, `crates/harness-protocol/src/config.rs`, `crates/harness-protocol/src/events.rs`, `crates/harness-core/src/agent.rs`, `bench/run_exp21_shadow_verify_ofat.py`, `bench/results/exp21-shadow-verify-ofat/`, `docs/research/23-exp21-shadow-verify-ofat-2026.md`

---

## 1. 배경 및 문제 정의 (Why)

`exp18`–`exp19`에서 자체 Rust 경량 하네스(`ah`)의 `rust-async-shadow` 비교군은 순정 `Codex CLI` 대비 도구 대기 `-47.2%`, `pi-lean v1.5` 대비 총시간 `-14.5%`를 기록하며 완승했다. 하지만 이 이름 안에는 성격이 완전히 다른 두 기능이 묶여 있었다.

| 기능 | 정확히 하는 일 | 직관적 비유 |
| :--- | :--- | :--- |
| **`AsyncBash`** (`async_bash=true`) | 모델이 **직접 실행한** 무거운 명령(`pip install`, `unittest` 등)이 `15s`를 넘기면 백그라운드로 넘기고 모델에게 제어권을 돌려줘, 백그라운드 작업과 다른 탐색·검토를 병렬 오버랩 | **오래 걸리는 빨래 돌려놓고 그동안 설거지하기** |
| **`ShadowVerifier`** (`shadow_verify`) | 모델이 **아직 테스트를 시키지도 않았는데**, `apply_patch` 직후 하네스가 눈치껏 *"방금 코드를 고쳤으니 아까 돌린 테스트를 또 돌리겠지?"* 하고 미리 백그라운드에서 선제 실행(투기적 프리페치)해 두고, 다음 턴에 완전히 같은 명령이 오면 결과에 합류(`coalesce`) | **손님이 시키지도 않았는데 아까 먹은 메뉴를 미리 끓여놓기** |

그런데 `exp18`–`exp20` 누적 `67`런의 트레이스를 뜯어보니 **`AsyncBash`는 20회 이상 발동하며 도구 대기 단축의 100%를 책임진 일등공신**이었던 반면, **`ShadowVerifier`는 초단기 테스트(`cr-outbox-dlq`, `0.05s`) 단 `1`회만 합류**했다. 즉 `rust-async-shadow`라는 이름 뒤에 `ShadowVerifier`가 무임승차하고 있을 가능성이 컸다.

따라서 진짜 일등공신인 **`AsyncBash`는 양쪽 다 켜둔 채로 고정(`async_bash=true`)** 하고, **오직 `ShadowVerifier`만 껐다 켰다(ON vs OFF)** 하는 단일 변인(OFAT) 실험으로 *"실제로 1초라도 벌어주는 부품인지, CPU만 몰래 태우다 취소되는 사문화 코드인지"* 결판을 내기로 했다.

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

1. **선행 텔레메트리 보강 (`shadow_launches` vs `shadow_coalesce_hits`):**
   - 기존 트레이스에는 합류 성공(`shadow_coalesced_count`)만 기록되어 *"아예 발사가 안 된 건지, 발사는 됐는데 전부 헛발사 후 취소된 건지"* 구분할 수 없었다.
   - `JsonStreamEvent::AgentEnd`에 `shadow_launches`와 `shadow_coalesce_hits`를 추가 노출해 발사 대비 적중률(`hit / launch`)을 정밀 계측하도록 했다.
2. **2단계 순차 OFAT + 반사실적 상한(Counterfactual Upper Bound) 기반 조기 가지치기:**
   - **Stage 1:** 중량 테스트가 실제로 도는 TDD/디버깅 4과제(`gh-ralph` 로컬 `unittest` 약 37s, `gh-plugin` 로컬 `unittest` 약 30s, `live-a2a-443` `live-test-exec pytest`, `live-authlib-802` `live-test-exec pytest`)에서 `DeepSeek Flash` (4과제) + `GPT-6.2 medium` (핵심 2과제) 총 `12`런을 `shadow-off` vs `shadow-on` 동시 실행.
   - **Stage 2 (조건부):** Stage 1에서 발동률이 낮으면 ① 읽기 전용 `git diff`/`git status`에서 shadow 취소 면제, ② `live-test-exec` 읽기 전용 `pytest` 허용을 넣어 재측정할 계획이었으나, Stage 2를 무턱대고 돌리기 전에 **Stage 1 `shadow-on` 6개 트레이스 전수의 반사실적 절감 상한**을 먼저 계산해 실익이 없으면 즉시 가지치기하기로 설계했다.
3. **안전한 `DROP` 방식 선택:**
   - 실익이 없으면 `configs/harness.yaml`과 `ShadowVerifyConfig::default()`의 기본값을 `false`로 전환해 실전 헛발사·CPU 오버헤드를 `0`으로 차단하고(`--no-shadow-verify` 및 단위 테스트 하위 호환은 유지), 코드 완전 삭제 여부는 별도 결정으로 열어 두었다.

---

## 3. 핵심 구현 요약 (How)

- **텔레메트리 노출 (`crates/harness-protocol/src/events.rs`, `crates/harness-core/src/agent.rs`, `bench/run_exp18_rust_harness_vs_pi_and_codex.py`):**
  - `AgentEnd` 이벤트에 `shadow_launches`, `shadow_coalesce_hits` 추가 및 러너 트레이스 요약에 반영.
- **OFAT 벤치 러너 (`bench/run_exp21_shadow_verify_ofat.py`):**
  - `async_bash=True` 고정 하에 `shadow-off` (`--no-shadow-verify`) vs `shadow-on`을 과제별 동시 실행하고 `swebench_live` Docker 이미지는 과제 종료 즉시 개별 삭제.
- **기본값 `DROP` 반영 (`configs/harness.yaml`, `crates/harness-protocol/src/config.rs`, 커밋 `ba0d75a`):**
  - `shadow_verify.enabled: false` 및 `#[derive(Default)]` 적용 후 릴리즈 재빌드(`target/release/ah`, `~/.local/bin/ah` 심볼릭 링크 자동 갱신).
- *(병행 기록 — 계측 교정 인지)* 대기 중 별도 서브에이전트가 수정한 `bench/run_exp15_interleaved_latency_audit.py`의 `compute_codex_overlap_aware_breakdown` (`codex` 백그라운드 PTY 수명 차감으로 인한 `llm_est` 과소계상 및 `tok/s` 과대계상 수정) 및 `bench/tests/test_pi_lean_runner.py` 회귀 테스트도 확인해 향후 모든 벤치마크 불변식으로 채택했다.

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 4.1. Stage 1 `12`런 실측 결과 (`async_bash=true` 고정, `stderr` 오류 `0`건)

| 집계 구간 | `shadow-off` | `shadow-on` | Shadow 발사 / 합류 | 판정 |
| :--- | :---: | :---: | :---: | :---: |
| 전체 6쌍 (`Flash` 4 + `GPT-6.2` 2) | `4/6 PASS` · `752.7s` · `$0.3268` | `4/6 PASS` · `866.7s` (`+15.1%`) · `$0.3288` | `2` / **`0` (`0.0%`)** | **`DROP`** |
| PASS 4쌍 | `4/4 PASS` · `486.3s` · `$0.1732` | `4/4 PASS` · `523.4s` (`+7.6%`) · `$0.1569` | `1` / **`0` (`0.0%`)** | **`DROP`** |

- 개별 런 요약:
  - `gh-ralph`: `flash` `118.6s` vs `129.4s` (`launch=0, hit=0`), `gpt62` `155.7s` vs `160.4s` (`launch=0, hit=0`)
  - `gh-plugin`: `flash` `64.9s` vs `50.5s` (`launch=0, hit=0`)
  - `live-a2a-443`: `flash` `184.2s` vs `146.0s` (`launch=1, hit=0`)
  - `live-authlib-802`: `flash` `183.6s` vs `53.4s` (`FAIL`, `launch=0, hit=0`), `gpt62` `159.7s` vs `213.0s` (`FAIL`, `launch=1, hit=0`)

### 4.2. 6개 트레이스 전수 포렌식 — 왜 "미리 끓여놓기"는 실전에서 `0%` 적중인가?

1. **4/6런(`gh-ralph` 2 + `gh-plugin` 1 + `live-authlib-802` `flash`)은 테스트 후 2차 `apply_patch` 자체가 `0`회:** 현대 모델(`DeepSeek Flash`, `GPT-6.2`)은 코드를 먼저 충분히 읽고 **한 방에 패치한 뒤 테스트를 1–2회(점점 범위 확대) 돌리고 끝낸다.** 어떤 완화 규칙을 넣어도 이론상 절감 상한은 **`0.0s`** 이다.
2. **`flash__live-a2a-443` (`launch=1, hit=0`):** 직전 `ruff check` (`0.01s`)가 기억돼 2차 편집 때 `ruff check`를 헛발사했으나 다음 명령은 `live-test-exec`였다. 설령 적중했어도 절감 상한은 **`0.01s`**.
3. **`gpt62__live-authlib-802` (`launch=1, hit=0`):** 직전 `if command -v ruff ...; live-test-exec 'pytest ...'` 이후 2차 `apply_patch` (`144.5s`)에서 발사됐으나, 모델이 다음 턴(`146.6s`)에 `git diff --check && ruff check ... && live-test-exec ...`로 접두어를 바꿔 호출해 불일치 취소되었다. 설령 Stage 2 완화로 강제 합류시켰어도 `[30]→[31]` 사이 LLM 간격은 겨우 **`2.1s`**.

- **최종 교훈:** 6런 합산 이론상 최대 절감 상한이 **`<= 2.1s` (`0.24%`)** 에 불과해 Stage 2 실행 없이 무용성 가지치기(Futility Pruning)로 종결했다. **`AsyncBash` (`async_bash: true`)는 그대로 유지(`KEEP`)** 해 도구 대기 `-47%` 이득을 100% 지키면서, 실익 `0%`인 `ShadowVerifier`만 `enabled: false`로 **`DROP`** 했다.
- **Full Check (`exit 0`):** `git diff --check`, `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets -- -D warnings`, `cargo test --workspace` (`29/29 PASS`), `cargo build --release`, `audit_docs.py . --strict` (`ERROR 0 / WARN 0`), `bench/tests` (`33 OK`), `bench/ab.py doctor` (ALL `[PASS]`), 잔류 `exp21` Docker 이미지 `0`건.
