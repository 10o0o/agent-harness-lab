> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# `1,173`–`1,197`트라이얼 회고: `exp20` 비-OpenAI 2대 네이티브 와이어 졸업 · Vercel `message_delta` 패치 · 저가 모델·거절 폴백 실증

- **작성일:** `2026-12-30`
- **범위:** 커밋 `cdb1761` (`1,172`트라이얼, `exp19` 졸업) 이후 `dd5848f` (`1,197`트라이얼, `exp20` `25`런 완주)까지
- **주요 산출물:** `crates/harness-providers/src/anthropic_messages.rs`, `bench/run_exp20_non_openai_wires.py`, `bench/results/exp20-non-openai-wires/`, `docs/research/22-exp20-non-openai-wires-and-lowcost-ab-2026.md`

---

## 1. 배경 및 문제 정의 (Why)

`exp18`–`exp19` (`42`런)를 통해 자체 구현한 5-crate Rust 경량 코딩 에이전트 하네스(`ah`)가 `OpenAiResponsesProvider` (`openai-codex/gpt-6.2-sol#medium`) 경로에서 동결 `pi-lean v1.5`를 전 지표 완승하고 순정 `Codex CLI`와 고난도 9과제 해결률 동률(`5/9`) · PASS 비용 `-50.2%`를 달성했다.

그러나 `configs/profiles.yaml` `canonical` 프로필의 **실제 일상 기본 워커(`opencode-go/deepseek-v4.1-flash#high`)** 와 **KST 평일 피크 워커(`vercel/deepseek/deepseek-v4.1-flash-1214#high`)** 를 담당하는 나머지 2대 네이티브 와이어(`OpenAiCompletionsProvider`, `AnthropicMessagesProvider`)는 단위 테스트만 통과했을 뿐 실전 클린룸 E2E 검증이 `0`건이었다. 실전 주력 전환 전에 반드시 규명해야 할 4가지 불확실성이 남아 있었다.

1. **Lark Grammar 없는 JSON `apply_patch` 호환성:** 비-OpenAI 모델은 `supports_openai_lark_grammar() == false`로 일반 JSON Schema `apply_patch`를 사용하므로 패치 실패율·통과율 비열등성 검증이 필요했다.
2. **DeepSeek `reasoning_content` + `x-opencode-session` 캐시 안정성:** 멀티턴 추론 왕복에서 `90%+` KV-Cache 적중률과 직렬화 오류 `0`건 유지 여부.
3. **Vercel AI Gateway (`AnthropicMessages` 포맷) 번역 호환성:** 소비자 Claude 구독 OAuth 직결은 금지하되, `Vercel Token Pass`와 `OpenCode Go`에서 **Claude 모델을 호출하지 않고 저가 `deepseek-v4.1-flash`와 동급 저가 대안(`glm-5.3-flash`)만** 사용할 때 게이트웨이 번역·`ephemeral` 캐시 브레이크포인트·사용량 집계가 정상 동작하는지 확인이 필요했다.
4. **`exp19` 미해결 경계(`tb-feal-diff`) 합법 폴백 실증:** OpenAI 서드파티 OAuth 안전 필터가 `3.0s` (1스텝) 만에 거절한 1987 FEAL 암호해독 과제를 헤더 스푸핑 없이 타 구독(`OpenCode Go` · `Vercel`)으로 명시 라우팅했을 때 실제로 해결되는지 실증할 필요가 있었다.

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

1. **Claude 모델 전면 제외 및 저가 모델 집중:**
   - 초기 초안에는 `vercel/anthropic/claude-sonnet-5.6` 호출을 포함했으나, "공식 연동 경계를 엄격히 지키고 `Vercel Token Pass`와 `OpenCode Go`는 싼 DeepSeek(및 동급 효율 저가 모델)만 사용한다"는 사용자 원칙에 따라 Claude 호출을 완전히 배제했다(소비자 Claude 구독은 공식 `claude -p` 격리 심판 `/eval` 경로만 유지).
   - 동급 초저가 대안 후보로 단가표(`$0.15/$0.50`)가 `deepseek-v4.1-flash` (`$0.15/$0.60`)와 유사한 `glm-5.3-flash#high`를 `OpenCode Go`와 `Vercel` 양쪽에 편입했다.
2. **Stage 0 라이브 스모크 선행 + 초기 실시간 감독 원칙:**
   - 본 벤치 25런에 앞서 4모델 × 1과제(`read` + `apply_patch`) 라이브 스모크를 먼저 돌리고, 신규 트랙 초반에는 원장과 트레이스를 실시간으로 확인해 프로토콜·러너 결함을 조기 차단했다.
3. **동시 격리 클린룸 및 무누수 Docker 수명주기:**
   - 기존 `exp18`–`exp19`와 동일한 `bwrap` 클린룸, 단조 타임스탬프 트레이스, `bench/price_sheet.json` 고정 단가, 과제 종료 즉시 해당 Docker 이미지만 삭제(`docker system prune -a` 금지) 규약을 유지했다.

---

## 3. 핵심 구현 요약 (How)

1. **Stage 0에서 포착한 `AnthropicMessagesProvider` 치명 계측 버그 패치 (`crates/harness-providers/src/anthropic_messages.rs`, 커밋 `dd5848f`):**
   - **증상:** `vercel/deepseek/deepseek-v4.1-flash-1214#high`와 `vercel/zai/glm-5.3-flash#high` 모두 도구 호출·패치·종료는 `rc=0`으로 성공했으나 `input=0`, `cacheRead=0`으로 집계됨.
   - **원인:** 네이티브 Anthropic은 `message_start`에 `input_tokens`/`cache_read_input_tokens`를 싣지만, Vercel AI Gateway는 `message_start`에 `0`을 보내고 실제 입력·캐시 토큰을 마지막 `message_delta.usage`에 실어 보낸다. 기존 코드는 `message_delta`에서 `output_tokens`만 읽고 나머지를 버리고 있었다.
   - **수정:** `apply_anthropic_usage` 헬퍼로 `message_start`와 `message_delta` 모두에서 `input_tokens` · `output_tokens` · `cache_read_input_tokens` · `cache_creation_input_tokens`를 조건부 병합하고 회귀 단위 테스트(`merges_vercel_gateway_usage_from_message_delta`)를 추가한 뒤 릴리즈 빌드(`target/release/ah`, `~/.local/bin/ah` 심볼릭 링크 자동 갱신)를 재검증해 `93.2%–97.8%` 캐시 적중을 확인했다.
2. **비-OpenAI 2대 와이어 통합 벤치 러너 (`bench/run_exp20_non_openai_wires.py`):**
   - Track A (`opencode-go`: `ah-go-deepseek` vs `pi-go-deepseek` 6과제 + `ah-go-glm` 4과제 + `tb-feal-diff` 2런)와 Track B (`vercel`: `ah-vtp-deepseek` 5과제 + `ah-vtp-glm` 2과제)를 재개 가능한 단일 원장(`bench/results/exp20-non-openai-wires/`)으로 실행하도록 구현했다.
   - 초기 실시간 감독 중 포착한 2건의 러너 버그(`--out-dir` 상대 경로 `relative_to` 예외, `tb-feal-diff` 로더 `preset="all"` → `preset="full"`)를 즉시 수정해 전체 25런을 결손 없이 완주했다.

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 4.1. 핵심 정량 결과 (`25/25 PASS`, `stderr` 오류 `0`건, 누적 `1,197`트라이얼)

- **일상 주력 `OpenCode Go` 6과제 1:1 (`ah-go-deepseek` vs `pi-go-deepseek` `pi-lean v1.5`):**
  - 통과율: `6/6` vs `6/6` (JSON `apply_patch` 오류 `0/6`)
  - 총시간: **`577.5s`** vs `678.3s` (**`-14.9%`**, `-100.8s`)
  - 도구 대기: **`153.9s`** vs `287.7s` (**`-46.5%`**, `Async=7`, `Shadow=1` 첫 실전 발동)
  - 1턴 입력 토큰: **`2,225`** vs `3,343` (**`-33.4%`**, 95% CI `[+22.5%, +41.2%]`, **6/6 전승**)
  - 평균 피크 컨텍스트: **`30,996`** vs `36,376` (**`-14.8%`**), 총비용: **`$0.0672`** vs `$0.0699` (**`-3.9%`**), KV-Cache `94.0%`.
  - *(계측 교훈: `Pi`는 `OpenAI Completions`에서 첫 스트림 청크 이후 `message_start`를 방출해 TTFT가 `오버헤드`로 빠지므로 `총시간`과 `LLM+오버헤드` 합산 기준 비교가 공정하다.)*
- **`Vercel Token Pass` 피크 백엔드 (`ah-vtp-deepseek` vs `ah-go-deepseek`, 4과제):**
  - `4/4 PASS`, 총시간 **`467.1s`** vs `476.9s` (`-2.1%`, `gh-ralph` `110.1s` 전군 1위), **KV-Cache `96.0%`** (`tb-cython` `96.6%`, `live-a2a-443` `96.7%`).
  - 총비용 `$0.0984` vs `$0.0553`은 단가표(`$0.25/$1.00` vs `$0.15/$0.60`) `1.67배` 차이와 정합 → **평시 `OpenCode Go` 주력 + KST 피크/429 시 `Vercel Token Pass` 전환** 전략이 실측 확정되었다.
- **저가 대안 `glm-5.3-flash#high` (`$0.15/$0.50`) 주력 기각:**
  - 통과율은 `100%` (`ah-go-glm` `5/5`, `ah-vtp-glm` `2/2`)였으나, 수동 시뮬레이션 반복과 스텝 폭증(`260` vs `91`, `2.9배`) 때문에 4과제 기준 `ah-go-deepseek` 대비 **시간 `3.8배` (`1,795.5s` vs `476.9s`) · 비용 `4.4배` (`$0.2450` vs `$0.0553`)** 열세를 보였다(`Vercel` 2과제에서도 `ah-vtp-deepseek` 대비 시간 `2.9배` · 비용 `2.4배`).
  - **교훈:** 단가표(`$/1M tok`)만 보고 저가 모델을 고르면 스텝 폭증으로 실효 Cost-of-Pass가 역전된다. 양쪽 구독 모두 `deepseek-v4.1-flash` 단일 주력이 파레토 최적이다.
- **`tb-feal-diff` 서드파티 OpenAI 거절 합법 폴백 실증 (`3/3 PASS`):**
  - `ah-go-deepseek` **`77.8s` · `8`스텝 · 캐시 `93.6%` · `$0.0085`**
  - `ah-vtp-deepseek` **`128.5s` · `9`스텝 · 캐시 `94.2%` · `$0.0159`**
  - `ah-go-glm` `330.5s` · `17`스텝 · `$0.0526`

### 4.2. 시행착오 및 검증 게이트
- **Stage 0 스모크의 가치:** 본 벤치 시작 전 10초짜리 스모크 한 번으로 `Vercel` `message_delta` `input=0` 계측 결함을 즉시 잡아 `25`런 원장 오염을 원천 방지했다.
- **초기 실시간 감독의 가치:** `Track B` 첫 완료 직후 `--out-dir` 상대 경로 버그와 `tb-feal-diff` 로더 `preset="all"` 버그를 조기 발견해 재시도 낭비를 최소화했다.
- **Full Check (`exit 0`):** `git diff --check`, `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets -- -D warnings`, `cargo test --workspace` (`29/29 PASS`), `audit_docs.py . --strict` (`ERROR 0 / WARN 0`), `bench/tests` (`32 OK`), `bench/ab.py doctor` (ALL `[PASS]`), `exp20` 잔류 Docker 이미지 `0`건.
