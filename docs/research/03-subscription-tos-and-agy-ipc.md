# 03. 언어 런타임(TS vs Rust), 5종 구독 약관 경계선 및 `agy` IPC 분석

- **작성일:** 2026-12-26
- **목적:** 하네스 구현 언어 선택(TypeScript vs Rust)의 실제 성능 차이, 자작 하네스 기준 5종 구독제의 2026년 합법 연동 경계선, 그리고 공식 `agy` 런타임 호출 시 발생하는 트레이드오프를 기록합니다.

---

## 1. TypeScript vs Rust: "TS로 만든 하네스는 무거운가?"

1. **에이전트 턴 시간의 99.8%는 LLM 네트워크·추론 대기(I/O Bound)**
   - 한 턴(3–20초) 동안 로컬 하네스가 수행하는 JSON 직렬화·SSE 파싱·파일 입출력에서 Rust(`0.2ms`)와 TypeScript(`2ms`)의 CPU 차이는 체감 **0%** 입니다. 체감 속도를 가르는 것은 구현 언어가 아니라 **프롬프트 토큰 무게(LLM 프리필 시간)** 와 **툴 재시도 횟수**입니다.
2. **초기 TS 에이전트들이 무거웠던 진짜 원인은 `React Ink` 가상 DOM**
   - 스트리밍 청크마다 가상 DOM 레이아웃을 재계산하던 구조가 깜빡임과 메모리 비대화의 원인이었습니다.
   - `OpenCode`는 코어 로직은 TypeScript(Bun)로 두되 TUI 렌더링만 **Zig 네이티브(`OpenTUI` FFI)** 로 분리했고, `Pi`는 UI 프레임워크 없이 변경된 터미널 셀만 플러시하는 순수 TS differential 렌더러(`pi-tui`)를 직접 구현해 해결했습니다.
3. **그럼에도 직접 구현할 때 Rust가 갖는 실질적 가치**
   - **다중 프로세스 메모리:** Node/Bun 프로세스(개당 약 60–150MB) 대비 순수 Rust 바이너리(약 15–30MB)는 다수의 워커를 동시 스폰할 때 RAM 오버헤드가 적습니다.
   - **커널 샌드박스 & 단일 바이너리 배포:** 런타임 의존성 없이 리눅스 `Landlock`/`seccomp` 등 저수준 보안 격리를 프로세스 내부에 직접 통합하고 시스템 프로그래밍을 학습하기에 최적입니다.
   - **단, UI 시간 블랙홀 주의:** 밑바닥부터 풀스크린 TUI(한글 CJK 2칸 조합 폭, WSL 클립보드, 창 리사이즈)까지 직접 짜면 에이전트 로직보다 터미널 이스케이프 디버깅에 시간의 70%를 빼앗기므로, **헤드리스 코어 + 스트리밍 CLI**부터 완성하는 것이 필수입니다.

---

## 2. 자작 Rust 하네스 기준 5종 구독 합법 연동 매트릭스 (2026년 말 기준)

상용 하네스(`Copilot Fusion`, `Factory Droid`)는 서버 사이드 블랙박스이거나 타사 소비자 OAuth 로그인을 공식 지원하지 않습니다(`Factory Droid`는 `Vercel Token Pass`와 종량제 API 키는 무료 플랜에서도 공식 BYOK로 직결되나, 소비자 OAuth는 비공식 `CLIProxyAPI` 우회에 의존해 계정 제재 위험이 따릅니다).

반면 **내가 직접 만드는 로컬 오픈소스/개인용 Rust 하네스**에서 5종 구독을 **100% 약관 준수(Sanctioned Path)** 로 연결할 수 있는 범위는 아래와 같습니다.

| 보유 구독 / 패스 | 자작 Rust 코어 직결 | 2026년 현행 공식 정책 및 합법 연결 방법 |
| :--- | :---: | :--- |
| **`Vercel Token Pass`** | **O (완전 직결)** | 표준 OpenAI 호환 엔드포인트(`https://ai-gateway.vercel.sh/v1`) + 정식 `AI_GATEWAY_API_KEY`. |
| **`OpenCode Go`** | **O (직결 가능)** | `https://opencode.ai/inference/go/...` + Bearer API Key (코딩 에이전트 워크플로우 용도). |
| **`OpenAI` (ChatGPT Plus/Pro)** | **O (공식 허용)** | 로컬 개인 프로젝트 및 오픈소스 도구에 한해 사전 심사 없이 PKCE 기반 *"Sign in with ChatGPT"* OAuth 및 `Responses API` 직결 공식 허용(상용 유료 호스팅 앱만 사전 심사 필요). |
| **`Claude` (Pro / Max)** | **△ (공식 CLI/SDK 경유)** | OAuth 토큰 직접 추출·헤더 위조는 약관 위반·차단 대상. 단, 로컬 `claude auth login` 세션을 공식 `Claude Agent SDK` 또는 `claude -p --output-format stream-json`으로 구동하는 경로는 2026.10 정책상 공식 허용. |
| **`Google` (`google-ai-plan` Ultra)** | **X (유일한 직결 장벽)** | Google이 직접 화이트리스트 승인한 소수 앱(`OpenCode`, `Pi`, `Amp`, `OpenClaw` 공식 바이너리)의 전용 OAuth Client ID만 `peruserquota` 접근 허용. 자작 바이너리에서 타 앱 Client ID 도용 시 자동 차단·계정 정지 대상. |

---

## 3. 공식 `agy` 런타임 호출(`stream-json`)의 진실과 해법

Google 구독을 합법적으로 쓰기 위해 자작 Rust 하네스에서 수정 없는 공식 `agy` CLI를 자식 프로세스로 호출할 때의 기술적 팩트는 아래와 같습니다.

### 해결되는 것: 실시간 채팅·추론·툴 스트리밍 (100% 가능)
- 단발 블로킹 `agy -p` 대신 공식 양방향 IPC 플래그를 사용하면 실시간 관측 문제는 완전히 해소됩니다.
  ```bash
  agy --output-format stream-json --input-format stream-json -p "..."
  ```
- `stdout`으로 `thoughts`(내부 추론), `tool_calls`(실행 도구와 인자), 텍스트 델타가 실시간 JSON 스트림으로 출력되고, 프로세스를 살려 둔 채 파이프로 후속 입력을 보내 콜드스타트 반복도 피할 수 있습니다.

### 해결되지 않는 구조적 한계 2가지
1. **"하네스 안의 하네스" 오버헤드 및 커스텀 툴 무력화:** `agy`는 순수 LLM API가 아니라 자체 시스템 프롬프트와 자체 도구(`read_file`, `edit_file` 등)를 가진 완제품 에이전트입니다. `agy`에 작업을 넘기면 내가 Rust로 짠 1k 프롬프트나 `Hashline` 편집기가 아니라 `agy` 내부 루프가 실행되므로, 주력 대화를 `agy`로 돌리면 내 Rust 코드는 단순 UI 껍데기가 됩니다.
2. **메인 컨텍스트 및 KV-Cache 단절:** 내 Rust 커널이 `OpenAI`·`Vercel`과 쌓은 메모리 내 메시지 배열·프롬프트 캐시와 `agy`의 자체 세션 저장소는 분리되어 있어, 교차 호출 시 요약 브리핑 직렬화 비용이 발생합니다.

### 최종 아키텍처 해법 (이원화 전략)
1. **구독 활용형 (`agy` = 격리 심판/정찰병 전용):** 메인 코딩 루프(내 Rust 코어 + `Hashline` + 영속 PTY)는 네이티브 직결이 합법인 **OpenAI 구독 / Vercel Token Pass / OpenCode Go / 로컬 `Qwen4`** 로 돌리고, **원래부터 메인 컨텍스트와 격리되어야 확증 편향이 없는 독립 감사(`evaluator`)·시각 판정(`readonly-judge`)·웹 정찰(`research-scout`) 슬롯**에만 공식 `agy`/`claude` `stream-json` 서브프로세스를 배치합니다.
2. **순수 코어 학습형 (Gemini 네이티브 루프 실험 시):** Gemini 모델 자체를 내 Rust `Hashline` 단일 루프에 직접 물려 테스트하고 싶을 때는 소비자 OAuth 우회를 시도하지 않고 **Google AI Studio 표준 Gemini API Key(무료 티어/종량제)** 를 `NativeProvider`에 연결해 정석대로 구현합니다(추후 오픈소스 공개 시 자체 GCP OAuth Client ID로 Google 파일럿 화이트리스트를 정식 신청).
