> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# `ah` v1.0 Rust 네이티브 TUI 구축·고도화 및 오픈소스 퍼블릭 릴리즈 정제 회고

- **작성일:** 2026-12-30
- **범위:** Rust 5크레이트 코어(`ah`) 위에 붙인 대화형 TUI 선정·시행착오·전체 v1.0 완성 체인(`7eee2a8` → `6cb616e`) 및 단일 바이너리 제로-컨피그 오픈소스 정제
- **핵심 커밋 체인:**
  - `7eee2a8`: 풀스크린 `AlternateScreen` TUI, `/connect` 온보딩, 자동 갱신 `ModelCatalog`, 모델/Thinking UI 분리
  - `ba59bfe`: TrueColor 라운드 리디자인, `Shift+Tab` 추론 순환, 자동 포커스·`●` 배지, 1키 `Backspace` 뒤로가기, `openai/` vs `openai-codex/` 인증 판정 버그 수정
  - `4a5ba20`: 대화 가독성 R1–R5(`render.rs` 팔레트 통일, 유저 메시지 블록, 정렬 테이블·라운드 코드 블록) + 제로-토큰 역제안 피커(`SuggestionPicker`)
  - `acbcb56`: 2계층 Thinking 오버라이드(`configs/harness.yaml` `catalog.thinking_overrides`) + Anthropic/DeepSeek `max` 토큰 버짓(`32,768`) 정합성 패치
  - `0cb1c34`: 실행 승인 모드(`ApprovalMode` + 인라인 승인 카드), 턴 단위 파일 체크포인트 & `/undo`, `AGENTS.md`/`CLAUDE.md` 4KB 자동 로드 + `@file` 안전 첨부
  - `19a9a95`: 오픈소스 퍼블릭 릴리즈 정제(단일 바이너리 제로-컨피그, `UserPreferences` 영속화, 범용 `/review`, 대화형 `auto-edit` 기본값, `ah doctor` 6프로바이더 통합, `/fork` 팝업)
  - `7264fc2`: 0토큰 옵트인 셸 훅(`pre_tool`/`post_edit`, `.ah/hooks.yaml` · `~/.config/agent-harness/hooks.yaml` 자동 발견) 및 TUI `/hooks`
  - `946fbf3`: 마크다운 표 스트리밍 중 행 소실 버그 수정(`live_table_preview` 실시간 열 정렬 미리보기)
  - `d43fb5b`: 실행 파일 심볼릭 링크 상위 폴더 설정 누수 제거(`current_exe().ancestors()` 삭제) 및 `CatalogConfig::default()` 기본 Thinking 규칙 내장
  - `6ebcecb`: 상단 고정 헤더·구분선 2줄 제거 및 입력창 상단 테두리 하단 통합 레이아웃 적용(Codex/Claude Code 스타일)
  - `41c492a`: 마크다운 표 36자 하드캡 제거·실제 렌더 `Span` 폭 칼정렬 및 좁은 터미널용 셀 내부 자동 줄바꿈 적용
  - `88ed242`: Codex 스타일 `bash` 승인 완화(`auto-edit`에서 읽기 전용 조회 + 로컬 테스트/빌드/린트 자동 통과, 리다이렉션·명령치환·시크릿·파괴/설치/git 변경 차단)
  - `9ea8fcc`: 런타임 테마 전환(`/theme dark|light|ansi` + 영속화), 통합 `/rewind`(`Esc`×2 대화+파일 동시 되감기·프롬프트 복원), 도구 출력 `Ctrl+O` 접기/펼치기
  - `798e5d3` · `68269df` · `073c6fb` → `db46349`: 멀티모달 이미지 첨부(`ContentBlock::Image` + 3대 와이어 직렬화, 매직 바이트·5MB 검증, WSL2 `powershell.exe -STA` `stdin` EOF 클립보드 캡처 + `Alt+V`, Codex 스타일 인라인 `[Image #N]` 원자적 `Backspace` 삭제 및 슬래시 명령 자동 분리 보존)
  - `6cb616e`: 터미널 마우스 드래그 복사 기본 활성화(`mouse_enabled = false`) 및 팝업·슬래시 명령 실행 시 뒤쪽 작성 중 텍스트 원상 보존

---

## 1. 배경 및 문제 정의 (Why)

1,238–1,258트라이얼에 걸친 코어 벤치마크 캠페인(`exp18`–`exp24d`)에서 자체 Rust 코어 하네스(`ah`)는 순정 `Codex CLI` 대비 비용 `-23%`–`-36%`, 피크 컨텍스트 `-42%`–`-56%`, 고정 오버헤드 `0.11s`(약 50–200배 축소)의 효율 우위를 실증했다. 이제 헤드리스 벤치마크용 엔진을 넘어 **사람이 매일 터미널에서 쓸 수 있고, 오픈소스로 공개해도 누구나 바로 설치해 쓸 수 있는 경량 대화형 TUI**를 완성해야 했다.

하지만 초기 TUI 프로토타입(`ratatui` `Viewport::Inline` 기반)을 실제 터미널에서 실행해 보자 치명적인 사용성 결함들이 연달아 드러났다.

1. **화면 겹침·깨짐:** `Viewport::Inline` + `insert_before`가 이전 셸 스크롤백과 충돌하며, 리사이즈나 한글(CJK 2셀 폭) 래핑 시 텍스트가 겹쳐 깨졌다.
2. **슬래시 명령 무응답 및 팝업 체감 버그:** Kitty/모던 터미널의 `KeyEventKind::Release` 이벤트가 필터링되지 않아 `/` 입력이 `//`로 이중 입력되고, 팝업에서 `Enter`를 눌러도 실행·진입이 안 되며, 상태 표시줄 우측이 85컬럼 이후 잘려 나갔다.
3. **개인 실험실 종속성:** `/model` 목록에 로컬 전용 `local-polystrata`가 기본 노출되고, `openai-codex` 모델이 2개만 하드코딩되어 있었으며, `configs/profiles.yaml` 파일이 없으면 아예 부팅이 실패하고, 마지막 선택 모델·추론 강도·승인 모드가 재시작 시 초기화됐다.
4. **오픈소스 배포 기준 공백:** 모델별 실제 지원 Thinking 단계 불일치(DeepSeek은 `off/low/high/max`인데 `low/medium/high` 노출), 도구 실행 승인 게이트 부재, Git 없이 턴 단위로 되돌리는 `/undo` 부재, `/eval`의 외부 `claude` CLI 종속 및 한국어 강제 출력 등.

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

### 2-1. TUI 아키텍처 선택: 외부 TUI 래핑 vs 자체 `ratatui` 내장 고도화
- **검토 대안:**
  - **A안 (채택):** 기존 `crates/harness-cli/src/tui/`의 순수 Rust `ratatui` TUI를 풀스크린 `AlternateScreen`으로 재설계하고 단일 바이너리에 통합.
  - **B안 (기각):** OpenCode/Pi 등 Node/TS 외부 TUI 프론트엔드에 JSON-RPC로 `ah` 코어를 연결.
  - **C안 (기각):** `ratatui` `Viewport::Inline` 유지하며 터미널별 스크롤백 우회 패치.
- **결정 근거:** 실제 순정 `Codex CLI (0.180.0)`를 PTY로 실행해 이스케이프 시퀀스를 직접 포렌식한 결과, 모던 Codex 역시 `\x1b[?1049h`(AlternateScreen) + `\x1b[?2026h`(SynchronizedUpdate) + `\x1b[?1000h`(Mouse)를 사용함을 확인했다. 외부 런타임을 붙이면 `ah`의 핵심 자산인 `0.11s` 기동 속도와 단일 바이너리 배포 이점이 사라지므로 **A안(자체 Rust `AlternateScreen` + `SynchronizedUpdate`)** 을 확정했다.

### 2-2. 모델 카탈로그와 Thinking 단계 관리: 하드코딩 vs 외부 API vs 2계층 오버라이드
- **문제 발견:** `models.dev/api.json`과 각 프로바이더 `/v1/models` API는 `reasoning: bool`만 제공할 뿐, 모델별 정확한 추론 단계(예: DeepSeek `off/low/high/max` vs Codex `low/medium/high/xhigh/max`)를 표준 필드로 주지 않는다.
- **채택 (2계층 설정 구조):**
  1. **1층 (자동 갱신 카탈로그):** `~/.cache/agent-harness/models_cache.json`에 24시간 주기 백그라운드 동기화(`models.dev` + 연결된 프로바이더 `/v1/models` + 로컬 `~/.codex/models_cache.json` 보조 참조). 신모델 출시 시 코드 수정 없이 자동 반영.
  2. **2층 (선언적 YAML 오버라이드):** `configs/harness.yaml`의 `catalog.thinking_overrides`를 `정확한 키 → 명시적 비추론 모델([]) 보존 → 가장 구체적인 와일드카드 → 와이어 기본 폴백` 순으로 해석. 모델 선택(`/model`)과 추론 조절(`/thinking` · `Shift+Tab`)을 UI에서 완전히 분리했다.

### 2-3. 에이전트 역제안 선택창: `ask_user` 도구 추가 vs 제로-토큰 TUI 파서
- **검토 대안:**
  - **1안 (채택):** 코어 4도구(`read`, `grep`, `bash`, `apply_patch`)를 유지하고, 어시스턴트 응답 말미의 번호 선택지(`1안 / 2안`)나 확인 질문을 TUI 클라이언트 측 결정론적 파서(`SuggestionPicker`)로 감지해 입력창 위에 선택 카드 표시.
  - **2안 (기각):** 모델 스키마에 `ask_user` 5번째 도구 추가.
- **결정 근거:** `exp18`–`exp23`에서 검증된 핵심 4도구·`<1k` 시스템 프롬프트·`93%+` KV-Cache 적중률을 깨지 않으면서도, 1안은 **토큰 0 추가·프롬프트 변형 0·헤드리스 벤치 0 영향**으로 동일한 선택 UX를 제공한다.

### 2-4. 경량 하네스 v1.0 마지막 3대 갭과 YAGNI 선긋기
- **채택 (경량 코어 불변식 유지):**
  1. **실행 승인 모드(`ApprovalMode`):** `suggest` / `auto-edit` / `full-auto` + 인라인 승인 카드(`y`/`a`/`n`).
  2. **턴 단위 파일 체크포인트 & `/undo`:** `apply_patch` 직전 바이트 스냅샷(최대 20턴). Git 저장소가 아니거나 사용자의 기존 미커밋 변경이 섞여 있어도 직전 턴 수정만 정밀 복구.
  3. **`AGENTS.md`/`CLAUDE.md` 자동 로드(4KB 캡) + `@file[:start-end]` 안전 첨부:** `canonicalize()` 워크스페이스 경계 검사와 `assert_readable_target`을 강제해 `.env*` 시크릿 및 경로 탈출 원천 차단.
- **보류 (`YAGNI`):** 멀티모달 이미지 붙여넣기, 범용 MCP 클라이언트, `--acp` IDE 서버(코어 복잡도·의존성 대비 현 단계 실익 낮음).

### 2-5. 오픈소스 퍼블릭 릴리즈 정제 기준
- 개인 벤치마크 랩(`agent-harness-lab`)의 설정과 일반 오픈소스 사용자 경험을 분리했다.
  - `HarnessConfig::default()`와 `ProfilesConfig::default()`는 중립적(`default` 프로파일, `peak_routing.enabled: false`, `exclude_patterns: []`)으로 두고, 리포지토리 내 `configs/harness.yaml` + `configs/profiles.yaml`을 명시적으로 로드할 때만 연구실 벤치마크 설정이 적용되도록 양립시켰다.
  - 대화형 TUI는 안전을 위해 기본 승인 모드를 `auto-edit`로 두고, 헤드리스 `-p` 모드는 자동화/벤치 호환을 위해 `full-auto`를 유지했다.
  - `/review`(별칭 `/eval`)는 외부 `claude` CLI 없이도 현재 연결된 자체 프로바이더(`NativeProviderEvaluator`)로 읽기 전용 diff 리뷰가 기본 동작하게 바꾸고, `--claude` 옵션으로 기존 공식 `claude -p` 격리 위임을 선택 지원하도록 전환했다.

### 2-6. MCP/플러그인 대신 0토큰 셸 훅 채택 및 실사용 TUI 마감 개선
- **플러그인/MCP vs 경량 확장성 (`7264fc2`):** 무거운 플러그인 마켓플레이스나 상시 MCP 도구 스키마 주입 대신, `bash` + `SKILL.md` + **0토큰 셸 훅(`pre_tool` / `post_edit`)** 으로 경량 Unix 철학을 유지했다. `.ah/hooks.yaml` 또는 `~/.config/agent-harness/hooks.yaml`이 있을 때만 자동 로드되며, 부재 시 오버헤드 `0ms`·프롬프트 토큰 `+0`이다.
- **마크다운 표 스트리밍 깜빡임 수정 (`946fbf3`):** 열 정렬을 위해 `\n`마다 표 행을 `table_rows` 버퍼에만 쌓고 `pending`을 비우면, 스트리밍 중 매 줄이 화면에서 사라졌다가 표 종료 시 한꺼번에 나타나는 UX 결함이 발생했다. `live_table_preview()`로 버퍼링 중인 행들을 매 프레임 실시간 정렬 미리보기로 `render_transcript` 맨 아래에 표시해 깜빡임을 완전히 제거했다.
- **심볼릭 링크 설정 누수 차단 (`d43fb5b`):** `~/.local/bin/ah`가 개발 리포의 `target/release/ah` 심볼릭 링크일 때 `current_exe().ancestors()` 탐색이 다른 프로젝트 폴더에서도 `agent-harness-lab/configs/harness.yaml`(`canonical [PEAK]`)을 몰래 읽어 들이는 문제를 제거했다. 탐색 순서를 `~/.config/agent-harness/{harness,profiles}.yaml` → `<cwd>/configs/...` → 중립 내장 기본값으로 고정하고, `CatalogConfig::default()`에 기본 Thinking 규칙(`openai-codex/*`, `*deepseek*`, `anthropic/*`)을 내장했다.
- **상·하단 분산 헤더 → 하단 입력창 통합 레이아웃 (`6ebcecb`):** 상단 고정 헤더(1줄) + 가로선(1줄)을 없애 대화 영역에 2줄을 돌려주고, `모델 · thinking`(좌)과 `repo (branch)`(우)를 입력창 상단 라운드 테두리 타이틀로 내려 시선이 입력창 한곳에 모이도록 통합했다.

### 2-7. 실사용 피드백 기반 최종 5% 마감 (`41c492a` → `6cb616e`)
- **표 테두리 삐져나옴 포렌식 및 수정 (`41c492a`):** 스크린샷 검증에서 `.min(36)` 열 너비 하드캡이 긴 인라인 코드 셀(`53`칸)을 자르지 않은 채 36칸으로만 정렬해 오른쪽 `│`가 튀어나오는 문제를 포착했다. 실제 렌더 `Span`의 `UnicodeWidthStr` 합계로 1셀 오차 없이 열을 계산하고, 터미널 폭 초과 시에만 가장 넓은 열부터 축소해 셀 내부 다중 줄 래핑(`wrap_spans_to_width`)으로 해결했다.
- **승인 피로도 해소 (`88ed242`):** 기존 `auto-edit`이 `git status`, `ls`, `rg` 같은 단순 조회 `bash`까지 매번 묻던 과도한 마찰을 Codex CLI 스타일로 완화했다. 원본 전체 명령을 파싱해 순수 읽기 전용 조회(`suggest`/`auto-edit`)와 로컬 검증·테스트·빌드·린트(`auto-edit`)만 자동 통과시키고, 리다이렉션(`>`/`>>`)·명령치환(`$(...)`/백틱)·시크릿 경로·`PATH`/`LD_*` 변조·체인 내 안전하지 않은 명령은 엄격히 차단했다.
- **경쟁 하네스 대비 마지막 4대 갭 일괄 해소 (`9ea8fcc` → `db46349`):**
  1. **라이트/ANSI 테마 (`/theme`):** `AtomicU8` 기반 0ns 동적 팔레트(`dark` / `light` / `ansi`) + 영속화 및 즉시 화면 재렌더.
  2. **통합 Rewind (`/rewind`, `Esc`×2):** 직전 사용자 턴 대화 분기와 파일 체크포인트를 한 번에 되감고 프롬프트를 입력창에 복원.
  3. **도구 출력 확장 (`Ctrl+O`):** 컴팩트 2–6줄 기본 표시 ↔ 40–80줄 전체 확장 토글.
  4. **멀티모달 이미지 첨부 (외부 크레이트 0개):** `ContentBlock::Image` + 3대 와이어 직렬화, 매직 바이트·5MB 검증, WSL2 `powershell.exe -NoProfile -NonInteractive -InputFormat None -STA` (`stdin` EOF 고정으로 행 방지) + `Alt+V` 캡처. 초기 별도 첨부 바를 거쳐 최종적으로 **Codex 스타일 인라인 `[Image #N]` + 원자적 `Backspace` 통째 삭제 + 슬래시 명령 자동 분리 보존**으로 수렴했다. 실사용에서 `deepseek-v4.1-flash`까지 네이티브 비전으로 스크린샷을 읽는 것을 확인했다.
- **터미널 드래그 복사 & 작성 중 모델 전환 보존 (`6cb616e`):** `EnableMouseCapture` 기본 ON이 일반 드래그 복사를 가로막는 문제를 `mouse_enabled = false` 기본값으로 해소하고, `"안녕하세요"` 작성 중 커서를 맨 앞으로 옮겨 `/model` 팝업을 골랐을 때 뒤쪽 텍스트가 모델명에 붙던 버그를 `handle_popup_key` 커서 분할(`cmd` / `trailing`) + `split_slash_command_and_trailing` 이중 방어로 원천 차단했다.

---

## 3. 핵심 구현 요약 (How)

### 3-1. 주요 모듈 및 파일 변화
- **프로토콜·설정 계층 (`crates/harness-protocol`):**
  - `crates/harness-protocol/src/config.rs`: `ApprovalMode`, `CatalogConfig`(`auto_refresh_hours`, `exclude_patterns`, `thinking_overrides` 및 중립 기본 규칙 내장), `HooksConfig`/`HookRule`, `ContextConfig::inject_project_instructions`, `ProfilesConfig::default()`, `UserPreferences`(`last_model`, `last_thinking`, `approval_mode`, `theme` 영속화) 추가.
  - `crates/harness-protocol/src/messages.rs` & `session.rs`: `ContentBlock::Image`, `Message::user_with_blocks`, `SessionTree::rewind_last_user_turn` 추가.
- **프로바이더·평가 계층 (`crates/harness-providers`):**
  - `crates/harness-providers/src/auth.rs`: `AuthStore::is_connected("openai")`가 `openai-codex` OAuth를 오탐하던 버그 수정, 마스킹 API 키 `0600` 저장 및 `/disconnect` 삭제 메서드 추가.
  - `crates/harness-providers/src/responses_wire.rs` · `openai_completions.rs` · `anthropic_messages.rs`: 3대 와이어 모두 `ContentBlock::Image` 직렬화(`input_image` / `image_url` / `source.type=base64`) 지원, Anthropic/DeepSeek `max` 토큰 버짓(`32,768`) 정합성 확보.
  - `crates/harness-providers/src/claude_evaluator.rs`: 프롬프트 다국어 중립화 + 외부 CLI 없이 연결된 자체 프로바이더로 스트리밍 리뷰하는 `NativeProviderEvaluator` 추가.
- **에이전트 코어 계층 (`crates/harness-core`):**
  - `crates/harness-core/src/approval.rs`: Codex 스타일 2단계 `bash` 화이트리스트(`is_safe_readonly_bash`, `is_safe_local_verify_bash`), 세션 `always_allowed` 캐시, 취소 인지 `ApprovalGate`.
  - `crates/harness-core/src/checkpoint.rs`: `apply_patch` 사전 스냅샷(`CheckpointStack`, 최대 20턴) 및 `undo_last`.
  - `crates/harness-core/src/hooks.rs`: `pre_tool`(비정상 종료 시 도구 차단) · `post_edit`(`path_glob` 매칭 파일별 실행 + `ReadCache` 자동 무효화, `stdin` EOF 및 타임아웃 가드) 0토큰 `HookRunner`.
  - `crates/harness-core/src/prompt.rs`: `AGENTS.md` / `CLAUDE.md` 4KB 상한 자동 주입.
  - `crates/harness-core/src/agent.rs`: `@path[:start-end]` 안전 확장, `@image`/드래그앤드롭/WSL Windows 경로 이미지 자동 추출(매직 바이트·5MB·`assert_readable_target`), 통합 `rewind_last_turn`, `review_diff` 범용화.
- **CLI·TUI 계층 (`crates/harness-cli`):**
  - `crates/harness-cli/src/tui/viewport.rs`: `AlternateScreen` + `SynchronizedUpdate`, 런타임 3종 테마(`dark`/`light`/`ansi`), 하단 입력창 테두리 통합 타이틀, 인라인 `[Image #N]` 보라색 배지 스타일링, `live_preview` 실시간 표 스트리밍, 인라인 승인 카드, 세로 `Scrollbar`, CJK 정확 래핑.
  - `crates/harness-cli/src/tui/render.rs`: 유저 메시지 `▎` 블록, 라운드 코드 블록 + 구문 강조, 실제 스팬 폭 기반 칼정렬·다중 줄 셀 래핑 마크다운 표, 접기/펼치기(`expanded`) 도구 카드, 1줄 턴 요약 푸터.
  - `crates/harness-cli/src/tui/input.rs`: 한글 2셀 커서·멀티라인·영속 히스토리 + `[Image #N]` 원자적 `Backspace` 통째 삭제.
  - `crates/harness-cli/src/tui/catalog.rs` & `suggestions.rs`: 24시간 자동 갱신 모델 카탈로그(2계층 `thinking_overrides`) 및 제로-토큰 역제안 감지 `SuggestionPicker`.
  - `crates/harness-cli/src/tui/completion.rs` & `commands.rs` & `mod.rs`: 전체 슬래시 명령(`/connect`, `/disconnect`, `/model`, `/thinking`, `/mode`, `/undo`, `/rewind`, `/theme`, `/review`, `/hooks`, `/paste-image`, `/resume`, `/diff`, `/tree`, `/fork`, `/compact`, `/skills`, `/copy`, `/mouse`), WSL2 PowerShell STA + Linux/macOS 클립보드 캡처(`Alt+V`/`Ctrl+V`), 마우스 드래그 복사 기본 활성화, 팝업·슬래시 명령 실행 시 작성 중 텍스트·이미지 원상 보존.
  - `crates/harness-cli/src/main.rs`: 설정 파일 없는 단일 바이너리 부팅, 심볼릭 링크 상위 탐색 제거, `.ah/hooks.yaml` 자동 병합, 대화형 `auto-edit` vs 헤드리스 `full-auto` 분리, `ah doctor` 6개 프로바이더·훅 수 통합 출력.

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 4-1. 정량 검증 결과
- **Rust 워크스페이스 전체 검증 (`6cb616e` 기준):**
  - `cargo fmt --all -- --check`: 통과 (`exit 0`)
  - `cargo clippy --workspace --all-targets -- -D warnings`: 경고 0건 (`exit 0`)
  - `cargo test --workspace`: **62/62 통과** (`harness-cli` 19 + `harness-core` 11 + `harness-protocol` 6 + `harness-providers` 17 + `harness-tools` 9; 표 칼정렬·줄바꿈, Codex `bash` 승인 14케이스, `Ctrl+O` 확장, 3대 와이어 이미지 직렬화, PNG 매직 바이트·위장 차단, `[Image #N]` 원자적 `Backspace` 삭제, 팝업·슬래시 명령 작성 중 글 보존 테스트 모두 포함)
  - 릴리즈 바이너리(`target/release/ah`, `~/.local/bin/ah` 링크) 빌드 완료, 신규 외부 크레이트 추가 0개.
- **회귀·문서·벤치 무결성 검증:**
  - `git diff --check`: 통과
  - `audit_docs.py . --strict`: `ERROR 0건 / WARN 0건`
  - `bench/tests` 단위 테스트: `35 OK` (skipped 2)
  - `bench/ab.py doctor`: `14/14 [PASS]`
- **실전 PTY · WSL2 · 단일 바이너리 검증:**
  - 라이브 PTY(`120×30`, `xterm-256color`): `/mode`, `/undo`, `/theme light`, `Ctrl+O`, `Esc`×2 Rewind, 한글 프롬프트, API 키 마스킹(`•••••`), 하단 통합 입력창 헤더 렌더링 확인.
  - WSL2 실사용 검증: `powershell.exe -STA` 닫힌 `stdin` 즉시 응답, `Alt+V` 스크린샷 인라인 `[Image #1]` 첨부 후 `deepseek-v4.1-flash` 비전 응답 성공, 마우스 드래그 복사 및 글 작성 중 `/model` 전환 보존 확인.
  - 고립 디렉터리(`/tmp/ah-standalone`)에 바이너리 단일 파일만 복사해 `configs/` 없이 실행: `ah --help`, `ah doctor`(6개 프로바이더 표시), TUI 부팅(`mode:auto-edit`, `canonical` 미노출, `/review` 표시, `/quit` 정상 종료 `exit 0`), `.ah/hooks.yaml` 자동 로드(`hooks=1`), `ah --cwd /tmp doctor`(`default=default` 격리) 100% 통과.

### 4-2. 시행착오와 배운 점
1. **터미널 UI는 추측 말고 PTY 이스케이프 시퀀스로 검증해야 한다:** `Viewport::Inline`의 스크롤백 겹침, `KeyEventKind::Release` 이중 입력, `ratatui` diff 렌더링에서의 좁은 폭(80컬럼) 푸터 잘림 모두 실제 PTY 자동화 검증으로 원인을 단번에 특정할 수 있었다.
2. **가짜 연결(`is_connected`) 판정은 온보딩 경험의 적이다:** `OpenAiResponsesProvider::codex_oauth`가 지연 토큰 로드로 `Ok(...)`를 반환하거나, `openai`가 `openai-codex` OAuth를 공유 판정하던 작은 버그가 "연결 안 됐는데 연결된 것처럼 보이는" 혼란을 만들었다. 프로바이더별 인증 판정은 1:1로 엄격히 분리해야 한다.
3. **"내 연구실 도구"와 "오픈소스 제품"의 경계는 기본값과 탐색 경로에서 갈린다:** 코어 엔진이 아무리 빨라도 `configs/profiles.yaml` 필수 요구, `current_exe().ancestors()`를 통한 리포 설정 누수(`canonical [PEAK]`), 외부 `claude` CLI 전용 `/eval`, 대화형 `full-auto` 기본값 같은 개인 설정이 노출되면 처음 쓰는 사용자에게 바로 벽이 된다. **엔진 기본값은 중립·안전·제로-컨피그로 두고, 연구실 프로파일은 명시적 설정 파일로 계층 분리**함으로써 벤치마크 회귀 0건과 오픈소스 배포 품질을 동시에 달성했다.
4. **스트리밍 버퍼링·시선 집중·마우스 기본값이 체감 완성도를 좌우한다:** 표 열 정렬을 위해 완료 전까지 행을 숨기면 깜빡임이 생기고 `.min(36)` 하드캡은 테두리를 깨뜨리며, `EnableMouseCapture` 기본 ON은 복사 자체를 막는다. **실시간 스팬 폭 칼정렬 미리보기(`live_preview`)**, **하단 입력창 통합 레이아웃**, **드래그 복사 기본 활성화(`mouse_enabled = false`)** 로 실사용 마찰을 완전히 제거했다.
5. **실사용 테스트만이 잡아내는 경계 버그:** WSL2에서 `powershell.exe`가 열린 `stdin`으로 행 걸리는 문제(`Stdio::null()` + `-InputFormat None` 필수), `"안녕하세요"` 작성 중 커서를 앞으로 옮겨 `/model` 팝업을 골랐을 때 뒤쪽 텍스트가 모델명에 붙는 문제 모두 실제 사람이 손으로 써보며 발견해 단번에 뿌리 뽑았다. 이로써 `ah`는 기능·안전·UX 모든 축에서 오픈소스 `v1.0.0` 준비를 완료했다.
