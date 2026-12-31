# 15. 프론티어 최종 대결: 순정 `Codex CLI Vanilla (0.180.0)` vs `pi-lean v1.4` (`GPT-6.2 medium`, 누적 1,095트라이얼)

- **실측 일자:** 2026-12-29
- **신규 트라이얼:** `7`회 클린룸 통제 실측 (`codex-cli 0.180.0`, `--ignore-user-config --ignore-rules --web-search disabled --model gpt-6.2-sol --effort medium`, 디스크 누수 `0.0 GB`)
- **누적 트라이얼:** 총 **`1,095`회** (`exp1`–`exp12` `1,088`회 + `exp13` `7`회)
- **원장:** [bench/results/exp13-codex-vanilla-vs-pi-lean-20261229/summary.md](../../bench/results/exp13-codex-vanilla-vs-pi-lean-20261229/summary.md) · 실행기: [bench/archive/run_exp13_codex_vanilla_vs_pi_lean.py](../../bench/archive/run_exp13_codex_vanilla_vs_pi_lean.py)

---

## 1. 7과제 정면 비교 (`GPT-6.2 medium` 동일 모델 고정)

| 비교군 (Arm) | 통과율 (`7`과제) | 7과제 합산 비용 | **Cost-of-Pass** | 비용 중앙값 | 시간 중앙값 | 1턴 중앙 tok | 피크 컨텍스트 중앙 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **순정 `Codex CLI Vanilla` (`0.180.0`)** | **`4/7 (57.1%)`** | `$1.7096` | **`$0.4274`** | **`$0.2098`** | **`154.2s`** | `12,635` | `51,396` |
| **`pi-lean v1.4` (`4`툴 `apply_patch`)** | `3/7 (42.9%)` | **`$1.5249` (`-10.8%`)** | `$0.5083` | `$0.2476` | `278.0s` | **`2,746` (`-78.3%`)** | **`38,346` (`-21.7%`)** |

### 부트스트랩 95% 신뢰구간 (`pi-lean v1.4` vs 순정 `Codex CLI Vanilla`)
- **원시 총비용:** **`+10.8%` 절감** (`95% CI [-9.05%, +24.85%]`)
- **피크 컨텍스트:** **`+21.7%` 유의 절감** (`95% CI [+9.78%, +32.93%]`)
- **벽시계 시간:** **`-97.0%` 유의 지연** (`95% CI [-169.34%, -41.46%]` — **순정 `Codex CLI`가 7/7 전 과제에서 `1.8–2.0`배 빠름**)
- **Cost-of-Pass:** `-18.9%` (`$0.4274` vs `$0.5083`, 순구제 `-1`건)

---

## 2. 과제별 상세 대조 (세트 A 프론티어 4과제 + 세트 B `Senior SWE-bench` 3과제)

| 세트 | 과제 | 순정 `Codex CLI Vanilla` | `pi-lean v1.4` (`GPT-6.2 medium`) | 비용 차이 | 속도 승자 |
| :--- | :--- | :--- | :--- | :---: | :---: |
| A | `gh-ralph` | **PASS** `$0.1506` · `132.7s` · 1턴 `14.0K` | **PASS** `$0.1730` · `540.0s` · 1턴 `4.3K` | `+14.9%` | **Codex (`4.1x`)** |
| A | `live-a2a-443` | **PASS** `$0.2314` · `118.8s` · 1턴 `12.5K` | FAIL `$0.2615` · `197.1s` · 1턴 `2.0K` | `+13.0%` | **Codex (`1.7x`)** |
| A | `live-authlib-802` | FAIL (`21/22`) `$0.2009` · `123.7s` · 1턴 `12.7K` | FAIL (`21/22`) **`$0.1793`** · `182.8s` · 1턴 `2.6K` | **`-10.7%`** | **Codex (`1.5x`)** |
| A | `tb-cython` | **PASS** `$0.2098` · `154.2s` · 1턴 `12.6K` | **PASS** **`$0.1424`** · `249.5s` · 1턴 `1.9K` | **`-32.1%`** | **Codex (`1.6x`)** |
| B | `better-auth` (TS) | **PASS (`4/4`)** **`$0.1993`** · `158.6s` · 1턴 `12.5K` | **PASS (`4/4`)** `$0.2585` · `278.0s` · 1턴 `3.4K` | `+29.7%` | **Codex (`1.8x`)** |
| B | `prefect` (Py) | FAIL (`2/4`) `$0.3355` · `271.0s` · 1턴 `14.5K` | FAIL (`2/4`) **`$0.2476`** · `308.0s` · 1턴 `4.7K` | **`-26.2%`** | **Codex (`1.1x`)** |
| B | `gitea` (Go) | FAIL (`2/7`) `$0.3821` · `297.5s` · 1턴 `12.6K` | FAIL (`0/1` 타임아웃) **`$0.2625`** · `720.1s` · 1턴 `2.7K` | **`-31.3%`** | **Codex (`2.4x`)** |

- **세트 A 3자 요약 (`4`과제):** `OpenCode S0` (`3/4`, `$0.9026`, `CoP $0.3009`) vs **순정 `Codex CLI Vanilla`** (`3/4`, **`$0.7926`, `CoP $0.2642`, 중앙 `128.2s`**) vs `pi-lean v1.4` (`2/4`, **`$0.7563`**, `CoP $0.3781`, 피크 `-24.5%`).
- **세트 B 요약 (`Senior SWE-bench` `3`과제):** 순정 `Codex CLI` (`1/3`, `$0.9170`, 중앙 `271.0s`) vs **`pi-lean v1.4`** (`1/3`, **`$0.7686` (`-16.2%`)**, 피크 `-18.6%`).

---

## 3. 냉정한 해석 및 심층 포렌식 결과 (`exp13` 잠정 결론 재검토)

`exp13` 직후 잠정적으로 검토했던 "일상 `pi-lean` · 프론티어 순정 `Codex CLI` 이원화" 결론을 보류하고, `pi-lean v1.4`가 밀렸던 지점을 **실제 패치 diff · 원시 Pi JSONL 타임라인 · 1턴 순수 속도 A/B**로 정밀 포렌식한 결과, API/전송 계층의 한계가 아니라 **하네스 내부에서 수정 가능한 결함**이 핵심 원인임이 확인되었다.

1. **1턴 순수 API 스트리밍 속도 A/B (`gpt-6.2-sol medium`, 동일 250단어 프롬프트, 도구 없음):**
   - 순정 `Codex CLI (0.180.0)`: `11.69s` (`373` tok, **`31.9 tok/s`**)
   - `Pi (transport: auto / WS)`: `11.82s` (`383` tok, **`32.4 tok/s`**, `diagnostics=[]`)
   - `Pi (transport: sse / zstd)`: `9.76s` (`400` tok, **`41.0 tok/s`**, `diagnostics=[]`)
   - **결론:** `Pi`와 순정 `Codex CLI` 간 API·네트워크 속도 차이는 없다.
2. **치명 결함 `live-a2a-443` (`0/25` F2P × 4연속 실패) 포렌식:**
   - 진단 런 패치 대조 결과, `pi-lean`도 순정과 **동일한 12개 파일**을 수정하고 저장소 전체 테스트 **`666/666` 통과**(`75/75` P2P)를 달성했다.
   - 유일한 차이는 `task_store.get/save` 호출 시 순정이 위치 인자(`get(params.id, context)`)를, `pi-lean`이 키워드 인자(`get(params.id, context=context)`)를 선택한 점이며, 상위 PR `test_patch`의 25개 `unittest.mock.assert_awaited_once_with(..., context)`가 위치 인자만 매칭해 일괄 탈락한 **SWE-bench 평가 오라클 엄격성 이슈**였다.
   - 연관 실패인 `gitea` (`[build failed]`)는 `pi-lean`이 기존 `highlightCodeDiff` 구조체와 `newHighlightCodeDiff()` 생성자를 통째로 삭제·재작성해 숨겨진 verifier 컴파일이 깨진 것이 원인이었다(순정은 기존 시그니처 보존).
3. **`1.8–2.0x` 속도 저하 및 `540s`/`720s` 타임아웃의 3대 하네스 코드 결함:**
   - **`bash-runner.mjs` `stdin` 미종료 300초 행 버그:** `stdio: ["pipe", "pipe", "pipe"]`로 `bash`를 띄우고 `child.stdin.end()`를 호출하지 않아, `stdin` EOF를 기다리는 서브프로세스가 `bashTimeoutSec = 300s` 전체 동안 정지(`gh-ralph` 패치 완료 후 `540s` 2연속 타임아웃, `gitea` 45스텝 `720.1s` 타임아웃 유발).
   - **`apply_patch` OpenAI Lark Grammar 누락 + 2단계 매처 한계:** `Pi` 카탈로그의 `gpt-6.2-sol`은 `supportsOpenAIGrammarTools: true`를 지원함에도 `pi-lean v1.4`가 일반 JSON `{ patch }` 스키마로 등록해 JSON 이스케이프 출력 토큰이 `+45–55%` 폭증했고, `findSequence`가 2단계(`exact`/`trimEnd`)뿐이라 6.7 KB 대형 패치가 `hunk #10` 1건으로 반려되며 `+47.3s`를 허비했다.
   - **탐색 턴 분산:** `<pi_lean_rules>`가 `read`/`grep` 개별 호출을 강하게 유도해 `better-auth`(`25` vs `16` 스텝) 등 매 턴 TTFT가 누적되었다.

→ 위 결함을 외과적으로 수정한 **`pi-lean v1.5`**(`child.stdin.end()` + `120s` 타임아웃, Pi 네이티브 OpenAI Lark Grammar `constrainedSampling` + 4단계 퍼지 매처, 병렬 탐색·기존 시그니처 보존 규칙)를 구현해 `exp14`에서 동일 7과제로 재검증한다.
