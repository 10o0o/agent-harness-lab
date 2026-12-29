> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# `979 → 1,118`트라이얼 회고록: `pi-lean v1.2`에서 `v1.5` 동결까지 — 순정 `Codex CLI` 포렌식, 헛발질과 반증의 기록

- **기록 일자:** 2026-12-29
- **대상 범위:** `exp7`–`exp16` (`140` 신규 클린룸 통제 트라이얼, 누적 **`1,118`트라이얼**, 커밋 `140a84b` → `4ed5526`)
- **최종 산출물:** 무의존성(`node_modules = 0`) 4툴 극경량 Pi 확장 `prototypes/pi-lean/` (`pi-lean v1.5`, `~/.pi/agent/settings.json` 전역 동기화 완료)

---

## 1. 배경 및 문제 정의 (Why)

`978`트라이얼 시점(`pi-lean v1.2`)에서 저가 고속 모델(`DeepSeek Flash`) 기준으로는 `OpenCode`와 순정 `Pi Vanilla`를 모두 압도하는 극경량 하네스의 뼈대를 잡았다. 그러나 실전 단일 하네스로 확정하기 전에 반드시 답해야 할 5가지 질문이 남아 있었다.

1. **프론티어 모델(`GPT-6.2 medium`)과 `apply_patch` 단일화:** 저가 모델에서 좋았던 `pi-lean`이 프론티어 모델에서도 통하는가? 실패 세션 `Warm /handoff`는 백지 `Clean Solo`보다 나은가?
2. **`codemode`·영속 셸·자동 `/plan`의 실익:** 업계에서 흔히 좋다고 알려진 `codemode`, 영속 `bash` 세션(`PersistentBashSession`), 모호한 스펙에서의 2단계 `/plan`은 실제로 비용·정확도 이득이 있는가?
3. **2026 최신 고난도 외부 벤치(`Senior SWE-bench`, `SWE-EVO`):** 기존 벤치에 과적합되지 않고 최신 프로덕션 Py/TS/Go 멀티파일 과제에서도 버티는가?
4. **최종 보스전 — 순정 `Codex CLI Vanilla (0.180.0)` 정면 대결:** 같은 `GPT-6.2 medium`을 얹었을 때, `12.6K` 시스템 프롬프트를 가진 순정 `Codex CLI` 대비 극경량 `pi-lean`(`2.7K` 1턴)이 정말 이기는가?
5. **순정 대비 열세 지점의 근본 포렌식:** 처음 `exp13`에서 `pi-lean v1.4`가 순정 `Codex CLI`보다 **통과율 `-1`건(`live-a2a-443` 0/25 F2P) · 속도 `1.8–2.0배` 지연 · 타임아웃 `2/7`**으로 밀렸을 때, 쉽게 "이원화하자"로 타협하지 않고 진짜 하네스 결함과 측정·오라클 노이즈를 끝까지 분리해 낼 수 있는가?

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

### 2.1 `exp7`–`exp12`: 하네스 부품별 연쇄 실측 (`ADOPT` vs `DROP`)
- **`apply_patch` 4툴(`read`, `bash`, `grep`, `apply_patch`) 전 모델 단일화 (`exp8`, `1fffc89` / `adfef97`):** `GPT-6.2`뿐 아니라 `DeepSeek Flash`에서도 `edit`/`write` 5툴 대비 피크 컨텍스트 `-16.2%`–`-22.8%`, 중앙 비용 `$0.0096` 달성 → **`ADOPT`** (로컬 소형 모델 `enableHashlineRead: true`일 때만 `edit`+`write` 자동 폴백).
- **`Warm /handoff` vs `Clean Solo` (`exp7`, `9fdb625`):** 실패한 세션을 이어받는 `Warm /handoff`는 오답 앵커 오염으로 비용 `+91.7%` 폭증 → 실패 승격은 **`git checkout` 후 백지 `Clean Solo` 직행 확정**, `/handoff`는 성공 완료 단계 이관 전용.
- **영속 셸 `PersistentBashSession` (`exp9`, `adfef97`):** 직렬 큐 병목과 셸 상태 표류로 비용 `+23.2%`, 시간 `2.07x` 지연(`95% CI [-190.26%, -0.44%]`) → **`DROP`**.
- **`codemode` 공정 대결 (`exp9`–`exp10`, `6baf154`):** 로컬 4툴 `mode: "on"`/`"only"`는 JS 래퍼 오버헤드로 비용 `+10.1%`(중앙 `+31.3%`) 증가해 **로컬 `OFF`**. 반면 24툴 멀티-MCP(`bench/fixtures/mock_mcp_server.mjs`)에서는 1턴 토큰 `-40.6%`, 통과율 `3/4 → 4/4`, `CoP -32.1%`, 피크 `-34.8%`로 압승 → **멀티-MCP 연동 시에만 `ADOPT`**.
- **기계적 2단계 `/plan` (`exp11` `Twin-Spec` 2×2 팩토리얼, `f68e346`):** 명세가 완전한 과제(`Complete`: 비용 `+119.1%`, 캐시 `86.1% → 65.0%`)뿐 아니라 1줄 모호 과제(`Blank`: 비용 `+222.4%`, 시간 `+199.9%`)에서도 `$0 <repo_map>` 직행에 완패 → **자동 `/plan` `DROP`** (사람 머릿속 요구사항 합의용 대화형 토글로만 유지).
- **`SWE-EVO` `.git` 치팅 포렌식 (`exp12`, `eb0822b`):** 사전 빌드 Docker 이미지 내부 `/testbed/.git`이 제거되지 않아 `Pi Vanilla`가 `dvc`에서 미언급 골드 파일 `22/23`개를 베끼는 리워드 해킹 적발 → `bench/adapters/swe_evo.py`에 `.git` 완전 스크럽 패치.

### 2.2 `exp13`–`exp16`: 순정 `Codex CLI` 포렌식 중 겪은 **초반 헛발질과 반증의 연대기**

이 구간이 이번 캠페인에서 가장 값진 교훈을 남겼다. 감이나 그럴듯한 가설로 결론을 냈다가 **원시 데이터·코드 교차 검증으로 직접 뒤집은 6번의 헛발질**을 빠짐없이 기록한다.

1. **헛발질 ① — `exp13` 직후 성급한 "이원화 결론" (`5271dfa`):**
   - `exp13`에서 순정 `Codex CLI`가 `4/7`·중앙 `154.2s`, `pi-lean v1.4`가 `3/7`·중앙 `278.0s`·타임아웃 `2/7`(`gh-ralph` `540s`, `gitea` `720s`)을 기록하자, 처음엔 "일상은 `pi-lean`, 프론티어는 순정 `Codex CLI`로 이원화하자"고 잠정 결론을 냈다.
   - **반전:** 사용자가 이원화를 거부하고 치명 결함부터 포렌식을 요구한 덕분에, 1턴 동일 프롬프트 속도 A/B(`Codex 31.9 tok/s` vs `Pi auto 32.4` / `sse 41.0 tok/s`)로 **API/네트워크 속도 차이가 0임**을 먼저 입증했고, 우리 하네스 내부 버그 3개를 찾아내 `v1.5`로 완전히 뒤집었다.
2. **헛발질 ② — `live-a2a-443`에서 `OpenCode S0`가 통과했다고 오기억:**
   - 처음엔 `pi-lean`에서만 `GPT-6.2`가 `0/25 F2P, 75/75 P2P`로 떨어지고 `OpenCode S0`와 `Codex CLI`는 통과한 것으로 잘못 기억해 `pi-lean` 고유 결함을 의심했다.
   - **반증:** 저장소 역대 29회 전수 원장을 긁어보니 **`OpenCode frontier-S0`–`S3` 4군 전부 `0/25 F2P, 75/75 P2P`로 똑같이 탈락(`0/4`)**, `pi-lean`도 `0/5`, 합쳐서 **비-Codex-CLI `GPT-6.2` `0/9` 전원 동일 실패**였다(반면 `DeepSeek Flash`는 전 하네스 `17/17` 100% 통과).
   - 실제 `src/` 6개 파일 diff를 문자 단위로 대조한 결과, `pi-lean v1.5`와 순정 `Codex CLI`는 시그니처까지 **100% 동일**했고 저장소 전체 테스트 `666/666`을 통과했으며, 유일한 차이는 `self.task_store.get(params.id, context=context)`(키워드 인자) vs `(params.id, context)`(위치 인자)였다. 즉 `test_patch`의 25개 `unittest.mock.assert_awaited_once_with(..., context)`가 위치 인자 튜플만 허용한 **SWE-bench 과잉 명세 오라클(False Negative)**이었음이 입증됐다.
3. **헛발질 ③ — `gh-ralph` `0.39초` 오진 및 잘못된 3대 속도 튜닝안 제안:**
   - `diag_gh_ralph_timing.py` 밀리초 계측에서 `T13 (11.52s)`과 `T20 (39.72s)`을 보고, `judge_commands`의 `-k` 단일 케이스 소요시간(`0.39s`)을 전체 테스트 시간으로 착각해 *"우리 `isCodex` 문구 때문에 불필요한 전체 스위트를 돌렸다"*고 오진했다.
   - 이어 ① `verifyLine` 약화, ② `unverifiedEdits === 0` 중복 테스트 가드, ③ `supportsMidConvoEffort` 동적 전환이라는 3개 튜닝안을 제안(심지어 후보 1에 3변인을 묶어 OFAT까지 위배)했다.
   - **사용자 교차 검증으로 전부 기각:**
     - `git_history.py` 과제 프롬프트 원문 자체가 `test_ralph_helpers.py` 전체 50건 실행(원래 약 `37–39초` 소요)을 명시 요구하므로 `T20`은 정상 이행이었고, `exp14` 본 실험에서도 `direct_test_runs = 1`뿐이었다.
     - `prototypes/pi-lean/src/extension.mjs` 279–284줄이 `git status` 같은 임의의 `exit=0` `bash` 호출마다 `unverifiedEdits = 0`으로 리셋하고 `bash` 경유 편집을 추적하지 않아, `unverifiedEdits === 0` 중복 테스트 가드는 절감 `0초`(사문화) + 스테일 PASS 정확성 버그를 유발한다.
     - `openai-codex-responses.js` 400–409줄이 `effortBaseline: "initial"`로 1턴 effort를 고정하므로, 1턴을 `low`로 시작해 중반에 `medium`으로 올리면 `#12361` 과소추론 버그를 직접 촉발한다.
4. **헛발질 ④ — `--workers 4` 동시성 교란 가설 기각 (`exp15`, `9ee34c8`):**
   - `exp13`(`19:22`, `--workers 2`)과 `exp14`(`20:20`, `--workers 4`)의 시간대·동시성 차이를 의심해, `v1.5` 코드는 동결한 채 PASS 3과제를 **`workers=1` 엄격 교차(AB/BA/AB)**로 원시 명령 타임스탬프까지 따서 재실측했다.
   - **진짜 발견:** 동시성 교란이나 순정의 테스트 생략이 아니었다(`gh-ralph` 전체 테스트 `pi-lean 38.21s` vs `Codex 38.71s`). 오히려 공정 교차 기준 `pi-lean v1.5`가 **스텝 `-14.3%`(`72` vs `84`) · 도구 시간 `-3.2%`(`162.8s` vs `168.2s`) · 비용 `-29.9%`(`$0.5266` vs `$0.7507`, 3/3 전 과제 승)**로 앞섰고, 순정 `Codex CLI`가 벽시계 시간만 `-28.4%` 빨랐던 진짜 비결은 **네이티브 비동기 `unified_exec` 파이프라이닝**이었다(`tb-cython` `44.46s` Cython 컴파일 도중에 5개 LLM 턴 + 5개 셸 명령을 동시에 겹쳐 실행, `gh-ralph` `38.71s` 테스트 중 `shellcheck`/`rg` 병행).
5. **헛발질 ⑤ — "Lark Grammar(`type: custom`)가 `GPT-6.2`의 Intra-Turn `parallel_tool_calls`를 막았다"는 성급한 추정:**
   - `exp15`·`exp16`의 `GPT-6.2 v1.5` 트레이스 `7`런에서 `0 / 188`턴만 다중 도구 호출(`1`도구/턴)인 반면 `DeepSeek Flash`는 `2–5`병렬, `GPT-6.2 v1.4`는 최대 `6`병렬인 것을 보고 OpenAI Lark Grammar가 `parallel_tool_calls`를 비활성화했다고 추정했다.
   - **10초 직접 검증으로 즉시 기각:** `a.txt`·`b.txt`·`c.txt` 읽기 미니 테스트에서 `use_lark=True`와 `use_lark=False` **둘 다 동일하게 `[['read', 'read', 'read'], []]`** 3병렬 호출이 정상 발동했다. 원시 명령을 열어보니 `v1.5`가 복합 `bash` 파이프라인을 허용하자 `GPT-6.2`가 `read` 4–5개를 병렬 호출하는 대신 **단일 `bash` 1줄(`sed -n ...; sed -n ...; rg -n ...`) 안에 3–5개 파일 조회를 통째로 묶어** Intra-Turn 일괄 처리를 수행한 것이었다.
6. **헛발질 ⑥ — `unified_exec` 스타일 비동기 `bash` yield 직접 구현 → 전 모델 만장일치 `DROP` (`exp16`, `4ed5526`):**
   - `exp15` 발견 직후 무의존성 Pipe 기반 옵트인 비동기 `bash` yield(`async-bash-manager.mjs`)를 구현해 `GPT-6.2`(6런) + `DeepSeek Flash`(4런) 총 10런 교차 A/B를 돌렸다.
   - **결과:** 우려했던 `DeepSeek Flash`의 `poll` 연타(`0회`)·미종료 이탈(`0회`)·회귀(`0건`)는 터지지 않았지만, **5쌍 전수에서 비용(`+36.6%`)과 스텝(`+45.5%`)이 악화되고 4/5에서 시간(`+7.4%`)까지 느려졌다.** 특히 `GPT-6.2`는 `yield_ms=1000`(1초)을 짧은 명령에까지 남발해 `tb-cython`에서 도구 `-11.9s`를 아끼려다 LLM `+62.4s`를 태웠고, `better-auth`에서는 시간 `0.0%` 개선에 스텝 `25 → 45`(`+80%`)·비용 `+44.8%`가 폭증했다.
   - **처분:** 사문화 옵션을 남기지 않기 위해 `async-bash-manager.mjs` 및 옵트인 분기를 `prototypes/pi-lean/`에서 **완전히 제거**해 순수 `v1.5`로 원복했다.

---

## 3. 핵심 구현 요약 (How)

`pi-lean v1.2`에서 최종 동결본 `pi-lean v1.5` (`5b084b8`)까지 살아남은 변경 사항과 주요 커밋은 다음과 같다.

- **`prototypes/pi-lean/src/bash-runner.mjs` (`5b084b8`):**
  - `spawn` 직후 `child.stdin.end()` 즉시 호출 — `stdio: ["pipe", "pipe", "pipe"]`로 `/proc/<pid>/fd/0`을 파이프로 유지(Oppi `&` 백그라운드 데몬 보호 유지)하면서도, `stdin` EOF 대기 서브프로세스의 `300s` 행 버그(`gh-ralph` `540s` 2연속 타임아웃, `gitea` `720s` 타임아웃)를 영구 제거.
  - 기본 `bashTimeoutSec` `300s → 120s` 단축(`prototypes/pi-lean/configs/pi-lean.json`, `prototypes/pi-lean/src/config.mjs`).
- **`prototypes/pi-lean/src/apply-patch.mjs` · `prototypes/pi-lean/src/extension.mjs` (`a7303a6`, `adfef97`, `5b084b8`):**
  - 전 모델 기본 4툴(`read`, `bash`, `grep`, `apply_patch`) 단일화 + Pi 네이티브 OpenAI Lark Grammar(`constrainedSampling.variants.openai_lark`) 탑재(`gpt-6.2-sol`에서는 `type: "custom"` freeform 도구로 동작해 JSON 이스케이프 폭증 제거, `DeepSeek Flash` 등 비-문법 모델은 JSON `{ patch }` 자동 폴백).
  - `@@` 생략 묵시적 hunk 지원 + Codex CLI 공식 4단계 퍼지 매칭(`exact` → `trimEnd` → `trim` → 유니코드 구두점 정규화) 탑재로 대형 패치 hunk 반려 재시도 제거.
  - `<pi_lean_rules>` 정교화: 병렬 `read`/`grep`·단일 복합 `bash` 조회 허용 + 기존 public/package 심볼 시그니처 보존 및 최소 diff 규율(`gitea` `[build failed]` 해소).
- **벤치마크 인프라 보강 (`eb0822b`, `5271dfa`, `5b084b8`, `9ee34c8`, `4ed5526`):**
  - `bench/adapters/senior_swebench.py` · `bench/adapters/swe_evo.py`(anti-cheat `.git` 스크럽) 추가, `bench/run_exp13`–`run_exp16` 디스크 안전(`0.0 GB` 누수) 및 단조 타임스탬프 원시 트레이스 로깅 체계 구축.
- **전역 환경 동기화:** `~/.pi/agent/settings.json`의 `defaultTools`를 `["read", "bash", "grep", "apply_patch"]`로 동기화 완료(기존 `auth.json`·`lastChangelogVersion` 보존).

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 4.1 최종 검증 수치 (`pi-lean v1.5` vs `v1.4` vs 순정 `Codex CLI Vanilla 0.180.0`)

1. **7과제 정면 비교 (`exp14` vs `exp13`, `GPT-6.2 medium`):**
   - **`v1.5` vs `v1.4` (전 지표 95% CI 유의 개선):** 타임아웃 `2/7 → 0/7`, 총비용 `$1.5249 → $1.3071`(**`-14.3%`**, `CI [+7.4%, +21.0%]`), 총시간 `2,475.4s → 1,702.0s`(**`-31.2%`**, `CI [+2.7%, +49.1%]`), 피크 컨텍스트 **`-14.9%`**(`CI [+3.7%, +24.4%]`), `gitea` `0/1 [build failed] → 2/7` 회복.
   - **`v1.5` vs 순정 `Codex CLI`:** 총비용 **`$1.3071` vs `$1.7096` (`-23.5%`, `CI [+9.9%, +33.0%]`)**, 피크 컨텍스트 **`37.1K` vs `51.4K` (합산 `-33.4%`, `CI [+24.8%, +40.7%]`)**, 1턴 프롬프트 **`2,982` vs `12,635` (`-76.4%`)**, 총 스텝 **`174` vs `178`**, 실질 `CoP` **`$0.3268` vs `$0.4274`**.
2. **`workers=1` 엄격 교차 PASS 3과제 (`exp15`, `6/6 PASS`):**
   - `pi-lean v1.5`: 총 비용 **`$0.5266` (`-29.9%` 승, 3/3 전 과제 승)**, 총 스텝 **`72` (`-14.3%` 승)**, 도구 시간 **`162.8s` vs `168.2s`**, 총 시간 `719.1s` vs `514.9s`(`Codex CLI`가 비동기 `unified_exec`로 `-28.4%` 빠르나 비용 `+42.5%`·스텝 `+16.7%` 지불).
3. **비동기 `bash` yield 교차 A/B (`exp16`, `10/10 PASS`):**
   - `GPT-6.2`(3과제) + `DeepSeek Flash`(2과제) 5쌍 전수에서 `v1.5-async-yield`가 비용 **`+36.6%`**(5/5 패) · 스텝 **`+45.5%`**(5/5 패) · 시간 **`+7.4%`**(4/5 패) 악화 → 만장일치 `DROP` 및 순수 `v1.5` 원복.
4. **최종 검증 게이트 (`exit 0`):** `git diff --check`, `audit_docs.py . --strict` (`0 ERROR / 0 WARN`), Node `13/13` PASS, Python `32/32` PASS, `bench/ab.py doctor` 전원 `[PASS]`.

### 4.2 이번 `1,118`트라이얼에서 얻은 핵심 교훈

1. **원시 로그·패치 대조 없이 추론하면 반드시 오진한다:** `live-a2a-443` 오기억, `gh-ralph` `0.39s` 오진, Lark Grammar 병렬 차단 추정 모두 원시 원장·10초 재현 테스트 앞에서 1분 만에 깨졌다. 반대로 원시 타임스탬프를 딴 순간(`exp15`) `Codex CLI`의 비동기 `unified_exec` 오버랩이라는 진짜 구조적 차이가 단번에 드러났다.
2. **RL 훈련된 도구 규약의 힘은 프롬프트 몇 줄로 복제되지 않는다:** `apply_patch`에 공식 OpenAI Lark Grammar를 달아준 것(`v1.5`)은 모델 가중치와 정렬돼 즉각 대성공했지만, 처음 보는 커스텀 `bash(session_id, yield_ms)` 비동기 프로토콜(`exp16`)은 `GPT-6.2`가 `yield_ms=1000`을 남발해 오히려 역효과가 났다.
3. **`Pi` 위에서는 단순 동기 `v1.5`가 파레토 최적점이며, 다음 도약은 Rust `tokio`의 Event-Driven Push다:** `Pi` 확장 수준에서는 무의존성 동기 4툴 `pi-lean v1.5`로 동결해 비용 `-29.9%`·피크 `-33.4%`를 챙기는 것이 정답이다. 향후 직접 구현할 Rust 4계층 하네스(`docs/architecture.md`)에서는 Pull/Poll(`unified_exec`) 대신 **턴 간 갭 `0ms` + 폴링 턴 세금 `0`인 Event-Driven Push(백그라운드 완료 시 자동 알림 주입)**로 속도와 저비용을 동시에 노린다.
