> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# 978트라이얼 단일 변인 분해 실험(`exp1`–`exp5`) 및 극경량 `pi-lean` (`v1.0`–`v1.2`) 구축·검증 로그

- **일자:** 2026-12-29
- **누적 트라이얼:** 총 **`978`회** (기존 `759`회 + 단일 변인 분해 `exp1`–`exp5` `187`회 + `OpenCode Ultra-Thin` vs `pi-lean` `v1.0`·`v1.1`·`v1.2` `exp6` `32`회)
- **관련 커밋:** `ce68805` (`exp1`–`exp5` 결산), `3323bcb` (`pi-lean v1.0`), `a2a5297` (`pi-lean v1.1` 스키마·내장 `grep`), `803bde9` (`pi-lean v1.2` `Read` 아웃라인·`Hashline` 구조대), `3f7dea8` (`pi-lean v1.2` 8과제 병렬 실측)

---

## 1. 배경 및 문제 정의 (Why)

기존 커스텀 `OpenCode` 하네스에 얹어 둔 저가 서브에이전트 위임(`explore` 탐색·`general` 테스트 요약), 단문 스펙 핸드오프(`<=400단어 Spec → Flash`), 14종 공유 스킬 상시 주입, 정적 LLM `Gate 3` diff 심판, `stuck-detector`가 실제로는 메인 세션의 90% 할인 KV-Cache 흐름을 끊고 부모의 재열람 이중 과금(`post_delegate_direct_reads`)을 유발하는지 단일 변인 분해 실험으로 검증하고, 살아남은 부품만 `Pi v1.12.0` 코어 위에 무의존성(`node_modules` 0개)으로 이식한 `prototypes/pi-lean/`의 실전 성능을 동일 8과제에서 대조했다.

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

- **단일 변인 분해(`exp1`–`exp5`, `docs/research/09-decomposed-ablation-results-2026.md`) 판정:**
  - **14종 스킬 자동 주입 (`TRIM`):** 1턴 프롬프트 `+2,508` tok(전체 프롬프트 세금의 `48.6%`), 완료 시간 `+27.5%`, 해결률 기여 `+0.0%p` → 시스템 프롬프트 `<available_skills>` 자동 주입만 제거(`+0` tok)하고 TUI `/skill:이름` 수동 슬래시 호출은 보존.
  - **미사용 서브에이전트·워크트리 스키마 노출 (`DROP`):** 해결률 `-12.5%p`, `CoP +61.2%`, 미요청 `evaluator` 오호출(`$0.0403`) 유발 → 단일 세션 코어 5툴(`read`, `bash`, `edit`, `write`, `grep`)만 노출(`-builtin:mcp`).
  - **서브에이전트 도구화 `S1`·`S2`·`S3` (`DROP`):** `GPT-6.2` 단독(`S0`, `CoP $0.3009`, `75%`) 대비 `explore` 강제(`S2`) `CoP $0.5046`(`+67.7%`), `general` 요약 추가(`S3`) `CoP $0.6601`(`+119.4%`, `50%` 회귀). 단일 세션 KV-Cache 직주행 + 첫 진입 `$0` 바이트 고정 `<repo_map>`으로 대체.
  - **단문 스펙 분업 `Spec → Flash` (`DROP`):** 3대 프론티어 전 체급에서 단독 `Solo`가 압승(`GPT-6.2` `83.3% vs 16.7%`, `Helium High` `100% vs 50%`, `Neon Low` `100% vs 66.7%`) → 평시 `deepseek-v4.1-flash#high` 직주행 후 난제에서만 공식 `/handoff`로 새 세션 프론티어 `Solo` 승격.
  - **무실행 정적 LLM `Gate 3` 심판 & `stuck-detector` (`DROP`):** `Gate 3` `Trigger Recall = 0.0%`(`0/18`), `stuck-detector` 실전 발동 `0/5`회.
  - **다이어트 `fatal-edit-lint` (`ADOPT`):** 치명 구문·미정의 심볼(`ruff E9,F821,F822,F823`, `bash -n`, `node --check`)만 검사해 정상 시 `0`바이트(`+0` tok), `A2 → A3` 해결률 `+10.0%p` 회복 및 중앙 비용 `-40.7%` 절감.
- **`Read`·`Edit` 고도화 및 카탈로그 보존 결정:**
  - 상시 `Hashline` 출력(`+15–25%` 열람 토큰 팽창)이나 무거운 `tree-sitter` WASM 패키지(`15–30MB`) 전면 도입은 기각하고, 무의존성(`+0` 상시 토큰)으로 ① `300`줄 초과 절단 시에만 남은 함수·클래스·셸 함수 줄번호 아웃라인 푸터 첨부, ② `edit` 매칭 실패 시에만 근접 구간 `Hashline` 앵커 자동 구조대 반환, ③ `50 KB` 바이트 캡·바이너리 차단·이미지 멀티모달 위임 및 `.env*` 읽기/쓰기 차단을 적용했다.
  - `opencode-go`의 내장 `maxTokens`(`384,000`)는 `detectCompat`으로 `supportsReasoningEffort: true`가 이미 자동 적용되므로 절단 사고 방지를 위해 원형 그대로 유지했다.

---

## 3. 핵심 구현 요약 (How)

- **`prototypes/pi-lean/` (`node_modules` 0개 Node 22 표준 ESM):**
  - `prototypes/pi-lean/src/extension.mjs`: `stripAutoInjectedSkills`, 바이트 고정 `<repo_map>`, `@earendil-works/pi-ai` `makeStrictJsonSchema` 호환 엄격 도구 스키마(`additionalProperties: false` + `required`), 실시간 푸터 `cache %` 및 `verify: pending/ok` 배지.
  - `prototypes/pi-lean/src/output-slicer.mjs` & `prototypes/pi-lean/src/bash-runner.mjs`: `\r` 노이즈 압축, 줄 경계 `1/3 Head + 2/3 Tail` 슬라이싱, 파괴적 명령 `0ms` 차단, `&` 백그라운드 데몬 보존 타임아웃 및 정상 `close` `0ms` 즉시 종료.
  - `prototypes/pi-lean/src/file-tools.mjs` & `prototypes/pi-lean/src/read-intelligence.mjs` & `prototypes/pi-lean/src/fatal-lint.mjs`: `.env*` 읽기/쓰기 보호(`.env.example` 허용), `50 KB` 바이트 캡 및 `4 MB+` OOM 가드, 이미지 멀티모달 블록 위임, 대형 파일 절단 심볼 아웃라인(`Python`/`JS·TS`/`Rust`/`Go`/`C·C++·Java`/`Shell`/`Markdown`), `edit` 실패 시 `Hashline` 자동 구조대, `+0` tok `fatal-edit-lint`.
- **`bench/run_opencode_vs_pi_lean.py`:** 동일 `bwrap` 클린룸, `Pi` `usage.output` 내 `reasoning` 중복 차감 정규화(`bench/price_sheet.json` 동일 단가), `--workers N` 병렬 스레드 풀 실행기.

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 동일 8과제 6자 최종 실측 (`opencode-go/deepseek-v4.1-flash#high` 고정, `docs/research/10-opencode-ultrathin-vs-pi-lean-2026.md`)

| 하네스 비교군 | 통과율 (`8`과제) | 1턴 초기 프롬프트 (일반 레포) | 합산 비용 (IQR) | **Cost-of-Pass** | KV-Cache 적중률 (중앙 / 최고) | 소요 시간 (중앙값) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `OpenCode Heavy` (`flash-S3`) | `7/8 (87.5%)` | 약 `11,570` tok | `$0.1706` | `$0.0244` | `91.2%` / `95.1%` | `105.3s` |
| `OpenCode Vanilla` (`A0`) | `7/8 (87.5%)` | `5,697–6,097` tok | `$0.0977` | `$0.0140` | `88.6–94.3%` | `96.4s` |
| `OpenCode Ultra-Thin` (`exp6`) | `6/8 (75.0%)` | `7,386–7,865` tok | `$0.0944` (`±$0.0073`) | `$0.0157` | `90.4%` / `95.3%` | `76.2s` |
| `pi-lean-v1` (느슨한 스키마, 4툴) | **`7/8 (87.5%)`** | **`1,801–2,933` tok** | `$0.1143` (`±$0.0106`) | `$0.0163` | `91.4%` / `95.8%` | `131.6s` |
| `pi-lean-v1.1` (엄격 스키마 + 내장 `grep`) | **`7/8 (87.5%)`** | `2,217–3,349` tok | `$0.1106` (`±$0.0100`) | `$0.0158` | **`92.7%` / `96.7%`** | `140.4s` |
| **`pi-lean-v1.2` (`Read` 아웃라인 + `Hashline` 구조대)** | **`7/8 (87.5%)`** | **`2,214–3,348` tok** | **`$0.1033` (`±$0.0050`)** | **`$0.0148`** | **`92.7%` / `96.4%`** | **`88.8s` (`-36.8%`)** |

- **핵심 회고:**
  1. `v1.0`의 `additionalProperties: true`가 `makeStrictJsonSchema` 엄격 샘플링을 해제해 `read: 0`회(`bash: 193`회) 폴백을 일으켰음을 원장 `tool_counts` 포렌식으로 특정했고, `v1.1`에서 엄격 스키마 + 내장 `grep`으로 교정해 `live-a2a-443` 지연을 `496.9s → 79.3s`(`-84.0%`)로 제거했다.
  2. `v1.2`의 무의존성 대형 파일 절단 심볼 아웃라인(`+0` 상시 토큰)이 `swebench_live` 페이징 `read` 횟수를 `38–60%` 줄이고 대형 `.sh` 과제(`gh-ralph`) 시간을 `215.3s → 161.8s`(`-24.8%`)로 단축해, 중앙 시간 **`88.8s`**, **Cost-of-Pass `$0.0148`**(`OpenCode Ultra-Thin` `$0.0157` 대비 우위), 3회 연속 **`7/8 (87.5%)`** 통과율로 수렴했다.
