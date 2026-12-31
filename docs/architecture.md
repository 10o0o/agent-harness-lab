# Rust 자체 코딩 에이전트 하네스 아키텍처 (`architecture.md`)

에이전트 하네스의 내부 작동 원리를 밑바닥부터 체화하면서도, 보유 중인 구독·패스 자산을 **약관 위반(OAuth Client ID 도용·비인가 프록시) 0%** 로 활용하기 위한 Rust 기반 코딩 에이전트 하네스 설계 계약입니다.

---

## 1. 설계 목표와 비목표

### 목표 (Goals)
1. **순수 Rust 코어 학습:** 외부 거대 에이전트 프레임워크 없이 `tokio` 비동기 상태 머신으로 에이전트 `while` 루프, 도구 실행, 취소 전파, 세션 트리를 바닥부터 직접 구현합니다.
2. **벤치마크 검증 4대 부품 내장:** 도구 개수를 무분별하게 늘리지 않고 코어 도구를 4–5개로 억제하되, 정량 벤치마크에서 해결률을 끌어올린 4대 메커니즘(`Hashline`, 영속 PTY, `Script Mode`, `Cascade` Judge)만 정밀 탑재합니다.
3. **100% 합법 인증 경계 준수:** 네이티브 HTTP 직결이 허용된 프로바이더와 공식 에이전트 바이너리 IPC 위임이 필요한 프로바이더를 아키텍처 수준에서 분리합니다.

### 비목표 (Non-Goals)
- 초기 단계에서 풀스크린 TUI 렌더링과 한글 IME·클립보드 엣지케이스에 시간을 소모하지 않습니다(Milestone 1–3은 헤드리스 코어 + 스트리밍 CLI 우선).
- 서드파티 OAuth Client ID 추출, 헤더 스푸핑, 비공식 OAuth 리버스 프록시(`CLIProxyAPI` 등) 연동은 구현하지 않습니다.

---

## 2. 4계층 모듈 아키텍처

하위 계층은 상위 UI 계층을 전혀 알지 못하는 단방향 의존성 그래프(DAG)를 유지합니다.

```mermaid
flowchart TD
    UI["4층: UI & 프로토콜 표면 (스트리밍 CLI / ACP Server / 향후 ratatui)"]
    CORE["1층: Rust 에이전트 커널 (tokio::select! 상태 머신, .jsonl 세션 트리, 컴팩션, SKILL.md)"]
    TOOLS["코어 툴 & 샌드박스 (read, write, Hashline edit, 영속 PTY, Script Mode, Landlock/bwrap)"]
    NATIVE["2층: NativeProvider Trait (직접 reqwest SSE 스트리밍 & KV-Cache 제어)"]
    BRIDGE["3층: DelegatedAgent Trait (공식 런타임 stream-json / ACP 격리 위임)"]

    UI --> CORE
    CORE --> TOOLS
    CORE --> NATIVE
    CORE --> BRIDGE
```

### 1층: 에이전트 커널 및 코어 도구 (`harness-core`)
- **이벤트 루프:** `tokio::select!`와 `CancellationToken`을 이용해 LLM SSE 스트림 수신, 병렬/순차 도구 실행, 사용자 인터럽트(`Ctrl+C` 시 자식 프로세스 그룹 정리 및 반쪽 `tool_use` 복구)를 단일 상태 머신으로 제어합니다.
- **4대 핵심 부품:**
  1. **`Hashline` 편집기 (`xxhash-rust`):** 파일 읽기 시 각 줄에 짧은 `xxh32` 해시 앵커(예: `42:a3|...`)를 부여하고, 편집 시 문자열 재타이핑 없이 해시 일치 여부를 검증해 공백 매칭 실패와 stale 덮어쓰기를 원천 차단합니다.
  2. **영속 PTY / 백그라운드 프로세스 (`portable-pty` 또는 `tmux` 제어):** 단발성 동기 셸의 한계를 넘어 데몬 서버 기동, REPL, 대화형 명령을 비동기로 제어합니다.
  3. **`Script Mode` (Programmatic Tool Calling):** 다중 파일 탐색·집계가 필요할 때 20–50회의 개별 JSON 툴 왕복 대신 샌드박스 내 단일 배치 스크립트 실행 후 요약만 컨텍스트로 반환합니다(단순 단일 파일 수정 시에는 비활성).
  4. **커널 샌드박스 (`landlock` / `bwrap`):** 워크스페이스 외부 쓰기, `.env*` 및 인증 경로 접근, 파괴적 Git/시스템 명령을 커널 수준에서 차단합니다.
- **세션 트리 & 컴팩션:** `id`와 `parentId`를 가진 append-only `.jsonl` 포맷으로 `/fork`·`/tree` 분기를 지원하고, `contextWindow - reserveTokens` 초과 시 오래된 도구 출력을 요약 엔트리(`CompactionEntry`)로 압축합니다.
- **스킬 호환:** `~/.agents/skills/*/SKILL.md`의 YAML 프론트매터(`name`, `description`)만 시작 시 스캔하고 본문은 필요 시 지연 로드합니다.

### 2층: 네이티브 추론 백엔드 (`NativeProvider` Trait)
내 Rust 커널이 **단일 컨텍스트와 프롬프트 캐시, `Hashline` 툴 루프를 직접 쥐고** `reqwest` SSE로 직접 통신하는 합법 프로바이더 계층입니다.

- **Vercel Token Pass:** `https://ai-gateway.vercel.sh/v1` + `AI_GATEWAY_API_KEY`
- **OpenCode Go:** `https://opencode.ai/inference/go/...` + Bearer API Key
- **OpenAI 구독 (개인·오픈소스 로컬 허용):** PKCE 기반 *"Sign in with ChatGPT"* OAuth + `Responses API`. 서드파티 OAuth `codex/responses` 경로는 1st-party `Codex CLI` 대비 비겹침 순수 출력 처리량이 소폭(`약 8–16%`, `35–38` vs `40–44 tok/s`) 낮고, 보안·암호해독 키워드에 대한 `reasoning=0` 과민 거절(False Refusal) 경계가 존재한다. 이를 헤더 스푸핑으로 우회하지 않고, 거절이 발생하는 특수 보안·암호 과제만 `OpenCode Go`·`Vercel` 등 타 구독 프로바이더로 명시 라우팅한다.
- **로컬 LLM (`PolyStrata Qwen4-35B-A3B`):** `http://127.0.0.1:8080/v1`
- **Google AI Studio API Key (선택적 개발·학습용):** Gemini까지 내 Rust 단일 루프 위에서 네이티브로 실험할 때는 소비자 OAuth가 아닌 표준 Gemini API Key(무료 티어/종량제)를 이 계층에 연결합니다.

### 3층: 공식 런타임 격리 위임 브리지 (`DelegatedAgent` Trait)
자작 바이너리의 직접 OAuth 호출이 금지되거나 공식 런타임 경유가 요구되는 구독을 위한 **격리 서브에이전트(`Cascade` Judge / `Critique` / `Scout`) 전용** 계층입니다.

- **원칙:** 공식 런타임(`agy`, `claude`)은 자체 시스템 프롬프트와 자체 툴 루프를 가진 독립 에이전트이므로 메인 대화의 대리 채팅 파이프로 쓰지 않습니다. 대신 **원래부터 메인 컨텍스트와 격리되어야 확증 편향이 사라지는 역할(`evaluator` diff 감사, 멀티모달 UI 판정, 외부 리서치)** 에만 투입합니다.
- **실시간 IPC 프로토콜:**
  - Google 구독: 수정 없는 공식 `agy --output-format stream-json --input-format stream-json` 파이프를 열어 `thoughts`, `tool_calls`, 응답 델타를 실시간 수신해 서브 패널에 렌더링합니다.
  - Claude 구독: 수정 없는 공식 `claude -p --output-format stream-json` (또는 공식 Agent SDK 규격)으로 고난도 설계 비평·최종 코드 감사를 위임합니다.

### 4층: 인터페이스 계층 (`harness-cli` / `harness-tui`)
- 초기에는 깨지지 않는 단순 스트리밍 CLI 및 표준 `agent-client-protocol`(ACP) JSON-RPC 서버 모드로 구현합니다.
- 코어 안정화 이후에만 `ratatui` + `crossterm`(더티 플래그 기반 증분 렌더링) TUI를 별도 크레이트로 얹습니다.

---

## 3. 예정 크레이트 스택

| 영역 | 주요 Rust 크레이트 | 선택 근거 |
| :--- | :--- | :--- |
| 비동기 런타임 | `tokio` (`fs`, `process`, `sync`, `signal`) | SSE 스트림·자식 프로세스·취소 토큰 멀티플렉싱 표준 |
| HTTP / SSE | `reqwest` + `eventsource-stream` | 프로바이더별 캐시 헤더 및 추론 토큰 필드 세밀 제어 |
| 직렬화 / 스키마 | `serde`, `serde_json`, `schemars` | `.jsonl` 세션 트리 및 툴 JSON Schema 자동 생성 |
| `Hashline` 해싱 | `xxhash-rust` (`xxh32`) | 초고속 비암호화 줄 해시 앵커 계산 |
| 터미널 / 샌드박스 | `portable-pty`, `landlock` (또는 외부 `bwrap`) | 영속 PTY 세션 유지 및 리눅스 파일시스템 격리 |
| 에이전트 프로토콜 | `agent-client-protocol` | 에디터 및 외부 공식 에이전트와의 표준 JSON-RPC 연동 |
| TUI (후순위) | `ratatui`, `crossterm`, `syntect` | 코어 완성 후 마지막 단계에서만 도입 |

---

## 4. 구현 완료 워크스페이스 및 단계별 로드맵 (Milestones)

`1,264`회 클린룸 벤치마크 교훈을 반영해 5크레이트 워크스페이스(`baekji-protocol`, `baekji-providers`, `baekji-tools`, `baekji-core`, `baekji` → 바이너리 `baekji`, 구 코드명 `ah`)로 구현을 완료하고, 제품 코드는 독립 저장소([10o0o/baekji](https://github.com/10o0o/baekji))로 분리했다. 이 저장소의 `configs/harness.yaml` · `configs/profiles.yaml`은 벤치마크 재현 설정으로 유지된다.

1. **Milestone 1 (구현 완료) — 코어 커널, 3대 네이티브 와이어 프로바이더 & 단일 4툴**
   - `OpenAiResponses`(WebSocket `previous_response_id` + 0ms 즉시 소켓 종료 + SSE 폴백 + Lark Grammar), `OpenAiCompletions`(`x-opencode-session` + DeepSeek `reasoning_content`), `AnthropicMessages`(`Vercel Token Pass` `ephemeral` 캐시 브레이크포인트).
   - 전 모델 단일 4툴(`read`, 인프로세스 `ripgrep` `grep`, 0ms `stdin` EOF·`&` 보호·Pass-Quiet `bash`, 4-pass 퍼지 `apply_patch`) + `$0` Cold Repo Map + `--mode json` 벤치 호환 스트림.
2. **Milestone 2 (구현 완료) — 커널 무폴링 비동기 오버랩, `Shadow Verification`, `Landlock` & 벤치 러너**
   - `tokio::select!` 커널 내장 `15s` 무폴링 백그라운드 `bash`(종료 배리어 포함) 및 `apply_patch` 직후 읽기전용 테스트 선제 실행·In-Flight 합류(`ShadowVerifier`), 리눅스 `landlock` 옵트인 격리, `bench/archive/run_exp18_rust_harness_vs_pi_and_codex.py` 4자 교차 러너.
3. **Milestone 3 (구현 완료) — 4대 구독 완결(PKCE·피크/429 폴백·Claude 격리 심판) & 세션 트리**
   - `baekji login openai` 공식 PKCE 브라우저/Device Code 로그인(`~/.config/baekji/auth.json` `0600`, 기존 `~/.config/agent-harness/auth.json` 폴백 지원), KST 평일 피크(`Go ↔ Vercel`) + 단말 429 쿼터 자동 폴백 라우터, `.jsonl` `parentId` 분기(`/fork`, `/tree`)·자동 컴팩션, `SKILL.md` 지연 로더, 프로바이더 중립 `/review` 및 공식 `claude -p --output-format stream-json` 격리 심판(`/review --claude`, `--eval`).
4. **Milestone 4 (구현 완료 + 선택 확장) — `ratatui` `Viewport::Inline` TUI**
   - `codex-tui` 패턴의 `Viewport::Inline` + `insert_before` 네이티브 스크롤백, `unicode-width` 한글 CJK 멀티라인 입력기, 캐시 적중률·검증 상태줄 배지, 슬래시 명령(`/model`, `/fork`, `/tree`, `/compact`, `/eval`, `/skills`, `!<cmd>`).
   - *(후속 선택 확장 4b)*: `--acp` 에디터 JSON-RPC 서버 및 10툴+ 멀티-MCP 연결 시 옵트인 `Script Mode`.
