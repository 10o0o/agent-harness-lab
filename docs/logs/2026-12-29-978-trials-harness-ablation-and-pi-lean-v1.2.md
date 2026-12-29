> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# 978트라이얼 단일 변인 분해 실험(`exp1`–`exp5`) 및 극경량 `pi-lean` (`v1.0`–`v1.2`) 구축·검증 로그

- **일자:** 2026-12-29
- **누적 트라이얼:** 총 **`1,095`회** (기존 `759`회 + `exp1`–`exp5` `187`회 + `exp6` `40`회 + `exp7` `6`회 + `exp8` `26`회 + `exp9` `16`회 + `exp10` `16`회 + `exp11` `24`회 + `exp12` `14`회 + `exp13` 순정 `Codex CLI` `7`회)
- **관련 커밋:** `ce68805` (`exp1`–`exp5` 결산), `3323bcb` (`pi-lean v1.0`), `a2a5297` (`pi-lean v1.1` 스키마·내장 `grep`), `803bde9` (`pi-lean v1.2` `Read` 아웃라인·`Hashline` 구조대), `3f7dea8` (`pi-lean v1.2` 8과제 병렬 실측), `140a84b` (1단계 `Pi Vanilla`), `9fdb625` (2단계 `GPT-6.2` · `Warm /handoff`), `a7303a6` (2.5단계 `pi-lean v1.3` 4대 레버), `1fffc89` (`8E` `DeepSeek Flash` `apply_patch` 통일 실측)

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
| `Pi Vanilla` (`-ne` 순정 4툴, `exp6` 1단계) | `6/8 (75.0%)` | `1,892–2,361` tok | `$0.0883` (`±$0.0104`) | `$0.0147` | `90.1%` / `93.7%` | `96.8s` |
| `pi-lean-v1` (느슨한 스키마, 4툴) | **`7/8 (87.5%)`** | **`1,801–2,933` tok** | `$0.1143` (`±$0.0106`) | `$0.0163` | `91.4%` / `95.8%` | `131.6s` |
| `pi-lean-v1.1` (엄격 스키마 + 내장 `grep`) | **`7/8 (87.5%)`** | `2,217–3,349` tok | `$0.1106` (`±$0.0100`) | `$0.0158` | **`92.7%` / `96.7%`** | `140.4s` |
| **`pi-lean-v1.2` (`Read` 아웃라인 + `Hashline` 구조대)** | **`7/8 (87.5%)`** | **`2,214–3,348` tok** | **`$0.1033` (`±$0.0050`)** | **`$0.0148`** | **`92.7%` / `96.4%`** | **`88.8s` (`-36.8%`)** |

- **핵심 회고:**
  1. `v1.0`의 `additionalProperties: true`가 `makeStrictJsonSchema` 엄격 샘플링을 해제해 `read: 0`회(`bash: 193`회) 폴백을 일으켰음을 원장 `tool_counts` 포렌식으로 특정했고, `v1.1`에서 엄격 스키마 + 내장 `grep`으로 교정해 `live-a2a-443` 지연을 `496.9s → 79.3s`(`-84.0%`)로 제거했다.
  2. `v1.2`의 무의존성 대형 파일 절단 심볼 아웃라인(`+0` 상시 토큰)이 `swebench_live` 페이징 `read` 횟수를 `38–60%` 줄이고 대형 `.sh` 과제(`gh-ralph`) 시간을 `215.3s → 161.8s`(`-24.8%`)로 단축해, 중앙 시간 **`88.8s`**, **Cost-of-Pass `$0.0148`**(`OpenCode Ultra-Thin` `$0.0157` 대비 우위), 3회 연속 **`7/8 (87.5%)`** 통과율로 수렴했다.

---

## 5. 후속 5단계 실험 계획 (순차 실행 로드맵)

`978`트라이얼 이후 남은 미검증 인과 빈칸을 아래 5단계 순서로 순차 검증한다.

1. **[1단계 — 완료 (누적 `986`트라이얼)] 순정 `Pi Vanilla` (`-ne`, 순정 4툴 `read`·`bash`·`edit`·`write`, 확장 OFF) vs `pi-lean v1.2` 동일 8과제 A/B**
   - **실측 결과:** 순정 `Pi Vanilla`는 **`6/8 (75.0%)`**(`tb-chess` 13스텝 조기 종료 FAIL, 중앙 시간 `96.8s`, 캐시 중앙값 `90.1%`, `IQR ±$0.0104`)에 그친 반면, `pi-lean v1.2`는 **`7/8 (87.5%, +12.5%p)`** 를 달성하면서도 양쪽 공통 통과 6과제 합산 비용(`$0.0649` vs `$0.0696`, **`-6.8%` 절감**), 중앙 시간(`88.8s` vs `96.8s`, **`-8.3%` 단축**), 캐시 적중률(`92.7%` vs `90.1%`, **`+2.6%p`**), 비용 편차(`±$0.0050` vs `±$0.0104`, **`-51.9%` 안정화**) 전 지표에서 순정 `Pi`를 상회했다.
2. **[2단계 — 완료 (누적 `992`트라이얼)] 프론티어 체급(`GPT-6.2`) × `pi-lean v1.2` 및 실전 2단 승격(`Warm /handoff` vs `Clean Solo`) 검증 (`docs/research/11-frontier-pi-lean-and-handoff-2026.md`)**
   - **실측 결과:** ① Part A(`4`과제)에서 `pi-lean v1.2` + `openai-codex/gpt-6.2-sol#medium`은 `OpenCode frontier-S0` 대비 1턴 프리필 `-64.2%`(`7.9k → 2.0k–4.3k` tok), 원시 총비용 `-14.3%`(`$0.9026 → $0.7735`)를 절감했다(`2/4` vs `3/4`). ② Part B(`Warm /handoff` vs `Clean Solo`)에서 `Flash` 실패 요약을 `/handoff`로 넘기면 **하위 모델 오답 가설 오염(Anchor Poisoning)** 으로 인해 `openlib-py-2` 구제 시 `Clean Solo`(`22`스텝 `$0.3959`, `360.5s`) 대비 **`48`스텝(`2.2`배), Frontier `$0.6617`(`+67.1%`), e2e `$0.7591`(`+91.7%`)** 으로 폭증했고 `live-authlib-802`에서도 구제 `0`건에 비용만 증가했다(`$0.2475` vs `$0.2410`). → **실패 승격은 반드시 `git checkout` 후 백지 `Clean Solo` 직행, `/handoff`는 성공 완료 단계 이관 전용으로 확정.**
   - **[2.5단계 — 완료 (누적 `1,010`트라이얼)] `pi-lean v1.3` 4대 효율화·모델 친화도 분해 (`exp8` `18`런):**
     - **Codex `apply_patch` 4툴 자동 스왑 (`ADOPT`):** 피크 컨텍스트 **`-22.8%`**(`43.4K → 33.5K`), `live-authlib-802` 비용 **`-25.6%`**(`$0.2410 → $0.1793`)·`p2p` **`9/18 → 18/18` (`100%` 복구)**, `tb-cython` **`-20.1%`**(`$0.1424`), 4과제 합산 `OpenCode` 대비 **`-16.2%`**.
     - **무스키마 중복 `Read` 가드 (`ADOPT`, 기본 ON):** 대응 4과제 **`4/4` 전승**, 비용 **`-13.6%`**(`95% CI [+5.06%, +21.73%]`), 중앙 시간 **`-61.9%`**(`260.6s → 99.3s`), 회귀 `0`건.
     - **모델별 검증 규율 분리 (`SPLIT ADOPT`):** 전체 모듈 테스트 회귀 문구는 `Codex`에만 적용하고 `Flash`는 기존 빠른 표적 테스트 유지.
     - **`GPT-6.2` `thinking: high` (`DROP`):** `medium` 대비 `f2p`/`p2p` 개선 `0`건에 비용만 `+26.0%` 증가 → `medium` 고정.
     - **`DeepSeek Flash` `apply_patch` 4툴 통일 (`8E`, `8`런 — 누적 `1,018`트라이얼) 및 `pi-lean v1.4` 전 모델 단일화 결정:**
       - **실측 성적:** `edit`+`write` 대신 4툴(`read`·`bash`·`grep`·`apply_patch`)로 통일해도 오픈 모델(`deepseek-v4.1-flash#high`)의 `apply_patch` **문법·파싱 오류 `0`건**, 1턴 스키마 `-250` tok(`1,994–3,121` tok), 피크 컨텍스트 **`-16.2%`**(`49.4K → 41.4K`), **중앙 비용 `$0.0096`**(최초 `$0.01` 돌파), **중앙 시간 `80.3s`**(`v1.2` `88.8s` 대비 `-9.6%`)로 전면 개선됐다. 특히 11파일 일괄 생성 과제 `gh-plugin`은 **`apply_patch` 단 1회 호출로 `$0.0085` / `89.2s` 역대 최저가**를 기록했다.
       - **단일화 채택 근거 (`tb-chess` 실패 포렌식):** `8E`의 표면 통과율은 `6/8`이었으나, 미통과 2건 중 `live-authlib-802`는 모든 `Flash` 하네스(`OpenCode`·`Pi Vanilla`·`v1.0`–`v1.3`)가 공통 실패하는 체급 한계 과제(`21/22` 통과, 미달 1건 `ImplicitTest::test_client_metadata_alg_none`)이며, `tb-chess`는 에이전트가 **`apply_patch`·`edit`·`write`를 `0`회 호출**하고 `bash` 체스 엔진 탐색 중 `assert ['e2e4'] == ['e2e4', 'g2g4']` 수순 1개를 누락한 **순수 모델 추론 분산**이었다(`Pi Vanilla`도 동일 실패). 즉 **실제 코드 편집이 발생한 6개 과제 전부 `6/6 (100%)` 무오류 통과**했다.
       - **최종 결정 (`pi-lean v1.4`):** 모델별로 `edit`+`write` / `apply_patch`를 분기하는 복잡도를 제거하고 **전 모델 기본 4툴(`read`, `bash`, `grep`, `apply_patch`)로 단일화**한다(`enableUnifiedApplyPatch: true`). 단, 4단계 로컬 소형 양자화 모델(`PolyStrata Qwen4`)이 `apply_patch` 포맷에 취약할 경우를 대비해 `enableHashlineRead: true` 설정 시에만 자동으로 `edit`+`write`+`Hashline` 폴백이 켜지는 안전장치를 유지한다.
3. **[3단계 — 완료 (누적 `1,034`트라이얼)] 차기 Rust 하네스(`docs/architecture.md`) 미검증 2대 부품 선행 A/B (`Script Mode / codemode` & `영속 셸`, `docs/research/12-step3-codemode-and-persistent-bash-2026.md`)**
   - **실측 결과 (`16`런 전수 `quota_errors = 0건`):**
     - **`3B` 영속 셸 (`PersistentBashSession`) → `DROP` (기본 OFF 확정):** `6/8 (75.0%)`, 총비용 `$0.1112`(`8E` 대비 `+23.2%`), `CoP $0.0185`(`+23.2%`), 평균 시간 `253.0s`(`8E` `122.4s` 대비 `2.07`배, `v1.2` 대비 `-42.1%` 95% CI `[-190.26%, -0.44%]` 통계적 유의 악화). 직렬 큐 병목과 `cd`/환경 상태 오염으로 `live-a2a-443`(`540.1s`)·`tb-chess`(`900.1s`) 지연·타임아웃을 유발해 기본 탑재 기각.
     - **`3A` `builtin:codemode` (Script Mode) → `OPT-IN ONLY` (기본 4툴 OFF 유지):** `7/8 (87.5%)`, **역대 최저 `CoP $0.0137`**, 피크 컨텍스트 `37.2K`를 달성했고 특히 `tb-chess`에서 5회 호출해 `795.6s / $0.0245 → 222.0s / $0.0153`(`-72.1%` 시간, `-37.6%` 비용)로 극적 단축했다. 그러나 나머지 `6/8` 과제에서는 `0`회 호출되며 1턴 `+441` tok 고정 세금과 중앙 시간 지연(`80.3s → 136.3s`)을 유발해, 일상 기본값은 4툴(`codemode` OFF)로 유지하고 계산·반복 탐색 특화 세션에서만 `-e builtin:codemode` 수동 활성화로 확정.
   - **[3.5단계 — 완료 (`exp10`, 16런 — 누적 `1,050`트라이얼)] `codemode` 공정 대결 (`3C` 로컬 `mode: "only"` & `3D` 24툴 멀티-MCP):**
     - **`3C` 로컬 8과제 `codemode.mode = "only"` → `DROP`:** 1턴 스키마는 `-369` tok(`3,115 → 2,746` tok) 줄였으나 JS 래퍼 출력·스텝 증가로 `8E` 대비 총비용 `+10.1%`(`$0.0902 → $0.0992`), 중앙 비용 `+31.3%`(`$0.0096 → $0.0126`), 통과율 `6/8` 동률 → 순수 로컬 4툴에서는 직접 호출(`8E`) 완승 확정.
     - **`3D` 24툴 멀티-MCP (`mcp-direct` vs `mcp-codemode`, 4과제) → `ADOPT FOR MCP`:** `mcp-codemode`가 1턴 스키마 **`-40.6%`**(`4,139 → 2,460` tok), 정확도 **`3/4 → 4/4 (+25.0%p)`**, 총비용 **`-9.5%`**, **`CoP -32.1%`**(`$0.0056 → $0.0038`), 대용량 웹훅 폭풍 피크 컨텍스트 **`-34.8%`**(`32.3K → 21.1K`)로 압승 → **로컬 4툴은 `codemode OFF`, 멀티-MCP 연동 시 `exposure: "codemode"` 기본 ON** 분기 법칙 최종 확정.
4. **[4단계 — 보류 (로컬 GPU 서버 미가동, 온디맨드 대기)] 로컬 GPU / 소형 양자화 모델(`PolyStrata Qwen4`) `Hashline` 상시 ON(`enableHashlineRead: true`) vs 기본(실패 시 구조대) A/B**
   - **상태:** `enableHashlineRead: true` 폴백 안전장치는 `pi-lean v1.4`에 구현·단위 테스트 완료. 로컬 GPU 서버(`127.0.0.1:8080` / `11434`) 가동 시 온디맨드로 검증 예정.
5. **[5단계 — 완료 (누적 `1,074`트라이얼)] 모호한 1줄 요구사항(`Blank Spec`) vs 완성 이슈(`Complete Spec`) `Twin-Spec` 2×2 팩토리얼 (`docs/research/13-step5-twin-spec-plan-threshold-2026.md`)**
   - **실측 결과 (`24`런, `docs/adr/` 10종 산재 ADR 통제):**
     - `Complete Spec`: `complete-plan` vs `complete-direct` — 통과율 `6/6` 동률, 비용 **`+119.1%`**(`95% CI [+111.3%, +123.7%]`), 시간 **`+58.3%`**, KV-Cache `86.1% → 65.0%`(`-21.1%p` 하락).
     - `Blank Spec`(1줄 모호 지시): `blank-plan` vs `blank-direct` — 통과율 `5/6` 동률(정합 5과제 모두 `5/5`), 비용 **`+222.4%`**(`$0.0172 → $0.0555`, `95% CI [+187.9%, +255.1%]`), 시간 **`+199.9%`**(`20.6s → 48.6s`).
     - **확정 결론:** 레포 안에 문서/코드 근거가 있는 모호 지시는 `$0 <repo_map>` + `Direct Build`가 즉시 탐색·해결하며, 도구 목록을 바꾸는 기계적 2단계 `/plan`은 KV-Cache 무효화로 비용을 2.2–3.2배 키운다. 따라서 **비대화형·자동 `/plan`은 전면 기각(`DROP`)**, `/plan`은 오직 **사람의 머릿속 요구사항을 코드 작성 전 합의(Human-in-the-Loop)하는 수동 대화형 토글**로만 유지한다.
6. **[확장 외부 실측 — 완료 (`exp12`, 14런 — 누적 `1,088`트라이얼)] 2026 고난도 외부 벤치 `Senior SWE-bench` & `SWE-EVO` (`docs/research/14-hard-2026-swe-evo-and-senior-swebench.md`)**
   - **디스크 안전 검증:** 7개 대형 이미지 pull/빌드 전후 디스크 변화 **`0.0 GB`**(`/` `845 GB` 여유 유지).
   - **`Senior SWE-bench` (Py/TS/Go, 6런):** `Flash` `0/3` (`better-auth` `3/4`, `prefect` `2/4`, `gitea` `2/7`) 대 `GPT-6.2 medium` **`1/3 (33.3%)`** (`better-auth` **`4/4` PASS**, 중앙 피크 `-54.6%`, 중앙 시간 `-37.3%`) — 진성 시니어급 모호 과제에서 체급 승격 구제 실증.
   - **`SWE-EVO` (9–23파일, 8런):** `dask` 정상 대결에서 `pi-lean v1.4`가 `Pi Vanilla` 대비 비용 `-32.1%`·시간 `-44.3%`·피크 `-29.9%` 완승; `dvc`에서 프리빌트 컨테이너 `/testbed/.git` 미래 커밋 유출(`Pi Vanilla` 22/23 골드 파일 복제)과 릴리스 노트 누락 결함을 포렌식 적발해 `swe_evo.py`에 Anti-Cheat `.git` 소거 패치 완료.
7. **[최종 프론티어 대결 — 완료 (`exp13`, 7런 — 누적 `1,095`트라이얼)] 순정 `Codex CLI Vanilla (0.180.0)` vs `pi-lean v1.4` (`GPT-6.2 medium`, `docs/research/15-codex-cli-vanilla-vs-pi-lean-2026.md`)**
   - **실측 결과 (세트 A 4과제 + `Senior SWE-bench` 3과제 = 7과제):**
     - **순정 `Codex CLI Vanilla`:** **`4/7 (57.1%)`**, 총비용 `$1.7096`, **`CoP $0.4274`**, **중앙 시간 `154.2s`** (`7/7` 전 과제 속도 승리, 1턴 `12.6K` tok이지만 캐시 `92.7–97.1%`로 상쇄).
     - **`pi-lean v1.4`:** `3/7 (42.9%)`, **총비용 `$1.5249` (`-10.8%`)**, `CoP $0.5083`, 중앙 시간 `278.0s` (`-97.0%` 지연, `95% CI [-169.3%, -41.5%]`), **1턴 `2.7K` (`-78.3%`) · 피크 컨텍스트 `38.3K` (`-21.7%`, `95% CI [+9.8%, +32.9%]`)**.
   - **최종 이원화 결론:** **일상 오픈·저가 고속 모델(`DeepSeek Flash`·멀티 프로바이더)은 `pi-lean v1.4`**, **난제 `GPT-6.2` 단독 승격은 순정 `Codex CLI` (`effort: medium`) 직행**이 속도(`1.8–2.0x`)·통과율·`CoP` 모두 최선.
