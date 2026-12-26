# 02. 2026 코딩 에이전트 하네스 생태계 및 통제 정량 벤치마크

- **작성일:** 2026-12-26
- **목적:** 하네스 용어의 정확한 정의, 2026년 하반기 기준 BYOK·상용 코딩 에이전트 지형도, 그리고 체감 후기가 아닌 **통제된 다과제 정량 벤치마크**로 검증된 하네스 설계 원리를 정리합니다.

---

## 1. 개념 정의: `Agent = Model + Harness` 와 CLI vs TUI

- **에이전트 하네스(Agent Harness):** 말에게 채우는 마구(고삐·안장)에서 유래한 표준 용어로, 텍스트 입출력만 가능한 날것의 LLM(`Model`)을 감싸 실제 다단계 작업을 수행하게 만드는 **제어 소프트웨어 전체(실행 `while` 루프, 시스템 프롬프트, 도구 스키마·실행기, 컨텍스트 압축·캐시 관리, 권한 가드·샌드박스)** 를 뜻합니다.
- **인터페이스 표면(Surface)에 따른 구분:** 터미널로 동작한다고 해서 하네스라 부르는 것이 아니라, UI 형태에 따라 아래와 같이 나뉩니다.
  - **CLI 하네스:** 선형 명령·표준 입출력(`stdout`) 스트림 중심, 파이프라인·헤드리스 배치 및 `tmux` 조합에 유리 (`Aider`, 헤드리스 워커 러너 등).
  - **TUI(Terminal UI) 하네스:** 터미널 화면 전체를 캔버스처럼 분할해 탭, 상태줄, 인라인 diff, 승인 모달을 렌더링 (`OpenCode`, `Pi`, `Claude Code`).
  - **IDE / 컨테이너 하네스:** 에디터 패널 내장형(`Cline`, `Kilo Code`) 및 클라우드/Docker 무인 자율형(`OpenHands`).

---

## 2. 2026년 하네스 생태계 지형도 (BYOK & 상용 주요 후보)

| 하네스 | 표면 | 라이선스 | 특징 및 냉정한 한계 |
| :--- | :--- | :--- | :--- |
| **`OpenCode`** | TUI / 데스크톱 | MIT | 클라이언트-서버 구조(Bun TS + Zig `OpenTUI`). 서브에이전트별 이종 모델 지정·권한 정책·플러그인 생태계가 가장 성숙한 터미널 BYOK 표준. 초기 프롬프트(약 6.3k–6.9k)는 다소 무거움. |
| **`Pi` (`earendil-works/pi`)** | TUI / TS SDK | MIT | 구 `badlogic/pi-mono`. 4개 기본 툴(`read`, `write`, `edit`, `bash`)과 1k 미만 프롬프트, `.jsonl` 트리 세션(`/tree`, `/fork`), 인프로세스 TS 훅 제공. 내장 서브에이전트·샌드박스·MCP 없음. |
| **`Oh My Pi` (`omp`)** | TUI | MIT | Can Bölük(`can1357`)의 풀세팅 Pi 포크(Rust 가속 + 31+ 툴 + LSP + 디버거 + 서브에이전트 + `Hashline`). 기능은 강력하나 모든 툴 활성 시 토큰·시간이 무거워짐. |
| **`Copilot Fusion`** | CLI / IDE | 비공개 | GitHub/Microsoft의 서버 사이드 동적 멀티모델 라우터(*Project HydraFusion*). 턴별 `Single`/`Cascade`/`Critique` 분기와 Root 캐시 보존으로 최고 성적을 내나, `GitHub AI Credits` 종량 과금 전용이며 타사 구독·BYOK는 Fusion 라우팅에서 제외됨. |
| **`Factory Droid`** | CLI / 데스크톱 | 비공개 | `Script Mode(PTC)`와 백그라운드 프로세스 제어로 대형 리팩터링에 강하고 Free 플랜 로컬 BYOK(`customModels`)를 지원하나, 클로즈드 엔진이라 내부 라우터·UI 개조 불가 및 소비자 OAuth 미지원. |
| **`Codex CLI`** | CLI / TUI | Apache-2.0 | Rust 기반 OS 커널 샌드박스 보안성 최강. 단, 커스텀 BYOK 연결 시 `OpenAI Responses API`(`wire_api = "responses"`) 규격을 강제해 타사 API 직결 시 별도 변환 프록시 필요. |
| **`Cline` / `Kilo Code`** | VS Code / JetBrains | Apache-2.0 | 에디터 GUI 기반 단계별 승인·수백 개 모델 무마크업 BYOK 1티어. 시스템 프롬프트가 커서 종량제 토큰 소모량이 높음. |
| **`Aider`** | CLI | Apache-2.0 | Tree-sitter Repo Map과 원자적 Git 커밋, `Architect`/`Editor` 2단 분리가 깔끔한 고전이나 병렬 서브에이전트·스킬 오케스트레이션에는 구세대 구조. |
| **`OpenClaw` / `Hermes Agent`** | 상주 데몬 / 메신저 | MIT | **코딩 전용 하네스가 아닌 24/7 상주형 개인 비서(Gateway Daemon).** 실무 코딩 시에는 직접 코드를 짜기보다 Telegram/Slack 지시를 받아 로컬의 `OpenCode`·`Claude Code`·`Pi`를 ACP/자식 프로세스로 호출하는 상위 작업반장 레이어로 쓰임. |

---

## 3. 2026년 공개 통제 정량 벤치마크 5선 (체감 후기 배제)

Armin Ronacher, Peter Steinberger 등 파워유저 블로그의 *"5–10배 토큰 절감"* 언급은 대부분 1턴 초기 프롬프트 비교이거나 체감 경험담이며, 실제 동일 모델·다과제 통제 실험에서 확인된 정량 수치는 아래와 같습니다.

### ① 동일 모델 30과제 멀티 하네스 A/B: "순정 Pi vs 풀세팅 Pi(`Oh My Pi`)의 역설"
- **출처:** Composio(`composio.dev/bench`) & Saifullah(`saify.me`, 2026.06), `DeepSeek V4 Flash` 등 동일 모델 고정 30개 실전 과제.

| 하네스 | 통과 과제 (`/30`) | 과제당 평균 토큰 | 성공당 비용 | 중앙 소요 시간 | 초기 프롬프트 바닥 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **순정 `Pi` (4툴)** | **20 / 30** *(타 런 21/30)* | **약 559k** | **\$0.028** *(타 런 \$0.078)* | **132.2초** | **약 1,150–1,450 토큰** |
| **`Oh My Pi` (31+툴 풀세팅 Pi)** | **17 / 30** | **약 742k (+33%)** | **\$0.103 (3.7배↑)** | **272.4초 (2.1배↑)** | 31+ 툴·LSP 스키마 상주 |
| **순정 `OpenCode`** | **14–19 / 30** *(런별)* | **약 710k** | **\$0.073–\$0.119** | **약 280.0초** | **약 6,350–6,900 토큰** |
| **`Claude Code`** | **16 / 30** | **약 741k** | **\$0.195** | **122.0초** | **약 28k–33k 토큰** |

- **시사점:** `Pi`의 초저비용(\$0.028)은 4툴 미니멀 상태에서만 성립하며, `Pi` 위에 30여 개 툴·LSP·서브에이전트를 상시 탑재(`Oh My Pi`)하는 순간 토큰과 비용(\$0.103), 속도(272초)가 `OpenCode`와 사실상 동일해집니다.

### ② `Terminal-Bench` 공식 리더보드 & 고점 결정 4대 부품
- **Terminal-Bench 2.0 (Claude Opus 4.5 고정, 89과제×5회):** **`Terminus 2` (57.8% ± 2.5) > `Claude Code` (52.1% ± 2.5) > 순정 `OpenCode` (51.7%) > 순정 `Pi` (47.87%)**.
- **Terminal-Bench 4 / 4.1 (2026년 하반기 상위권):** **`Copilot Fusion Max` (71.2% ± 2.9, 전체 1위, 단일 최상위 모델 대비 비용 약 1/3·전력 41% 절감)**, `Claude Code` (65.8–70.3%), `Codex` (60.3–68.2%), `Factory Droid 1.0` (65.2%).
- **순정 Pi(47.9%)와 상위권(65–71%)의 격차를 만든 4가지 메커니즘:**
  1. **영속 PTY (`tmux`) 제어:** `Terminus 2`(57.8%)가 증명한 대화형 터미널·백그라운드 서버 제어 능력(순정 Pi의 단발 동기 `bash` 한계 극복).
  2. **`Script Mode` / Programmatic Tool Calling (`Droid 1.0` & Pi `Codemode`):** 수십 번의 조회 툴 왕복을 샌드박스 내 짧은 스크립트 1회 실행으로 압축. Pi `Codemode` 다중 조회 과제 실측에서 **324,426 토큰(\$0.43) → 66,200 토큰(\$0.056)** 으로 감축(단, 단순 편집 과제에서는 설명 오버헤드로 +15–21% 증가하므로 다중 조회 시에만 선택 적용 필요).
  3. **`Hashline` 편집 포맷 (`Oh My Pi`):** 아래 ③번 참조.
  4. **Root 캐시 고정 + 이종 모델 `Cascade` / `Critique` (`Copilot Fusion`):** 주 스레드 모델(KV-Cache)은 유지한 채 경량 초안을 읽기 전용 이종 Judge가 채점해 미달 시에만 상위 모델로 승격(과제당 약 \$4.13–\$6.02 vs 단일 프론티어 풀가동 \$12–\$14).

### ③ `Hashline` 편집 도구 통제 실험 (Can Bölük, 2026.02 *The Harness Problem*)
- **설계:** **16개 모델 × 180개 React 파일 편집 과제 × 3회 반복**. 모델과 프롬프트를 고정하고 편집 툴만 `str_replace`/`apply_patch`에서 줄별 짧은 해시 앵커(`11:a3|...`) 기반 **`hashline`** 으로 교체.
- **결과:** 대부분 모델에서 성공률 **+5–14%p 향상**, 문자열 재생성에 약한 고속·저가 모델(`Grok Code Fast 1`)은 **6.7% → 68.3%** 로 급등, 매칭 실패 재시도 제거로 **출력 토큰 20–61% 감소**. (`OpenCode` 생태계에도 `opencode-hashline` 계열 플러그인으로 이식됨).

### ④ 로컬 `Qwen4-35B-A3B` + Pi 계열 정량 실측 (`wolfiesch/omp-lora` & `Atomic Chat`)
- **`wolfiesch/omp-lora` (2026):** `Oh My Pi` 하네스용 LoRA + MTP 추측 디코딩 드래프트 헤드 + Git worktree Best-of-N 검증을 결합해 로컬 `Qwen4-35B-A3B`로 **SWE-bench Verified 500과제 중 74.4%(372/500, 600초) – 75.0%(375/500, 250스텝)** 해결 및 **출력 토큰 60–71% 감축**.
- **`Atomic Chat` 로컬 `Qwen 35B` 초기 응답(TTFT):** **Pi 1,442 토큰(2.5초) vs OpenCode 6,280 토큰(7.9초)** 로 로컬 GPU 프리필 속도는 Pi가 **약 3.1배 우위**.

### ⑤ [중요 반증] CLI 출력 압축기(`RTK` / `pi-hypa`)의 E2E 비용 역효과 (2026.09)
- **출처:** Quesma (`Terminal-Bench 2.1` 5회 반복, \$1,500+ 실비 소진, `OpenCode` + `DeepSeek V4 Pro 0813` 및 `Claude Code` 측정) 및 JetBrains `SkillsBench` (80과제).
- **결과:** `rtk`가 표방하는 "60–90% 토큰 절감"은 단일 셸 문자열 길이 기준일 뿐, **실제 에이전트 E2E 과제 총비용에서는 압축으로 누락된 정보를 재조회하느라 턴과 재시도가 늘어나 절감 효과가 상쇄되거나 오히려 총비용이 +7.0% – +7.6%(`p = 0.004`) 증가**했습니다. 무차별 셸 출력 압축보다 상한 절단(`tool_output` 캡) + 서브에이전트 컨텍스트 격리가 더 안전합니다.

---

## 4. 참고 1차 출처

- Mario Zechner, *What I learned building an opinionated and minimal coding agent*: https://mariozechner.at/posts/2025-11-30-pi-coding-agent/
- Pi 공식 저장소: https://github.com/earendil-works/pi
- Terminal-Bench 공식 리더보드: https://www.tbench.ai/
- Composio Agent Harness Benchmark: https://composio.dev/bench
- Saifullah, *I benchmarked Claude Code against OpenCode, Codex, and Pi on the same model*: https://saify.me/articles/i-benchmarked-claude-code-against-opencode-codex-and-pi-on-the-same-model
- Can Bölük, *The Harness Problem*: https://blog.can.ac/2026/02/12/the-harness-problem/
- `wolfiesch/omp-lora` (`Qwen4-35B-A3B` + `Oh My Pi`): https://github.com/wolfiesch/omp-lora
- Atomic Chat 로컬 모델 TTFT 비교: https://atomic.chat/blog/pi-vs-opencode-which-coding-agent-is-better-with-a-local-model
- Quesma, *RTK token savings benchmarks*: https://quesma.com/blog/rtk-token-savings-benchmarks/
