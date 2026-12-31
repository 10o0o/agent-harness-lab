# 실험 21 (`exp21`): `ShadowVerifier` 단일 변인 OFAT A/B — 실발동률 `0%` 확정 및 기본값 `OFF` (`DROP`) (누적 `1,209`트라이얼)

> **최종 판정 (`DROP` — `configs/harness.yaml` `shadow_verify.enabled: false` 기본값 OFF 확정):**
> - **Stage 1 (`12`런, `async_bash=true` 고정) 실측 결과:** `shadow-on` 6런(`DeepSeek Flash` 4 + `GPT-6.2 medium` 2)에서 **`shadow_launches = 2`회 · `shadow_coalesced_count (적중) = 0/2 (0.0%)`** 를 기록했습니다. 통과율은 `shadow-on` · `shadow-off` 모두 **`4/6` 완전 동일**했으며, PASS 4쌍 합산 벽시계 시간은 오히려 `shadow-on` `523.4s` vs `shadow-off` `486.3s` (`+37.1s`, `+7.6%`)로 실익이 전혀 없었습니다.
> - **6개 전수 트레이스 반사실적 상한(Counterfactual Upper Bound) 계산 → Stage 2 무용성 가지치기:** `shadow-on` 6런의 도구 타임라인을 전수 포렌식한 결과, **4/6런은 테스트 실행 후 2차 `apply_patch` 자체가 `0`회**(읽기 → 1방 `apply_patch` → 테스트 1–2회로 종료)였고, 2차 `apply_patch`가 발생한 2런에서도 `ruff check` (`0.01s`) 헛발사 1회와 `git diff --check &&` 접두어 추가 불일치 1회(설령 Stage 2 완화로 강제 합류시켰더라도 LLM 간격 **`2.1초`** 절감이 상한)뿐이었습니다. 6런 합산 이론상 최대 절감 상한이 **`<= 2.1초` (`0.24%`)** 에 불과해 Stage 2 실행 없이 조기 가지치기하고 `ShadowVerifier` 기본값을 **`false`로 `DROP`** 확정했습니다.

---

## 1. 실험 목적 및 단일 변인 통제 설계

- **배경:** `exp18`–`exp20` 누적 `67`런 중 `ShadowVerifier` 합류(`coalesce`)가 초단기 테스트(`cr-outbox-dlq`, `0.05s`) 단 `1`회뿐이었습니다. `JsonStreamEvent::AgentEnd`에 `shadow_launches` · `shadow_coalesce_hits` 텔레메트리를 노출하고, `async_bash=true`를 고정한 상태에서 오직 **`ShadowVerifier` OFF (`--no-shadow-verify`) vs ON** 만 분리 측정했습니다.
- **표본 (중량 테스트 TDD 4과제 × 2모델, 총 `12`런):**
  - `opencode-go/deepseek-v4.1-flash#high`: `gh-ralph` (로컬 `unittest` 약 37s), `gh-plugin` (로컬 `unittest` 약 30s), `live-a2a-443` (`live-test-exec pytest`), `live-authlib-802` (`live-test-exec pytest`)
  - `openai-codex/gpt-6.2-sol#medium`: `gh-ralph`, `live-authlib-802`
- **실행 러너 및 원장:** [`bench/archive/run_exp21_shadow_verify_ofat.py`](../../bench/archive/run_exp21_shadow_verify_ofat.py), [`bench/results/exp21-shadow-verify-ofat/summary.md`](../../bench/results/exp21-shadow-verify-ofat/summary.md), [`bench/results/exp21-shadow-verify-ofat/results.json`](../../bench/results/exp21-shadow-verify-ofat/results.json).

---

## 2. Stage 1 전체 12런 실측 결과

| 모델 | 과제 | 비교군 | 당락 | 총시간 | LLM | 도구 | 스텝 | Shadow 발사 | Shadow 합류 | Async | 비용 |
| :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `flash` | `gh-ralph` | `shadow-off` | **PASS** | `129.4s` | `85.1s` | `31.1s` | `19` | `0` | `0` | `2` | `$0.0135` |
| `flash` | `gh-ralph` | `shadow-on` | **PASS** | `118.6s` | `87.5s` | `31.1s` | `19` | `0` | `0` | `2` | `$0.0140` |
| `gpt62` | `gh-ralph` | `shadow-off` | **PASS** | `160.4s` | `133.2s` | `27.2s` | `21` | `0` | `0` | `1` | `$0.1265` |
| `gpt62` | `gh-ralph` | `shadow-on` | **PASS** | `155.7s` | `135.0s` | `20.6s` | `18` | `0` | `0` | `1` | `$0.1151` |
| `flash` | `gh-plugin` | `shadow-off` | **PASS** | `50.5s` | `45.5s` | `5.0s` | `12` | `0` | `0` | `0` | `$0.0116` |
| `flash` | `gh-plugin` | `shadow-on` | **PASS** | `64.9s` | `56.4s` | `8.5s` | `16` | `0` | `0` | `0` | `$0.0108` |
| `flash` | `live-a2a-443` | `shadow-off` | **PASS** | `146.0s` | `124.3s` | `21.6s` | `32` | `0` | `0` | `1` | `$0.0216` |
| `flash` | `live-a2a-443` | `shadow-on` | **PASS** | `184.2s` | `90.8s` | `33.2s` | `23` | **`1`** | **`0`** | `2` | `$0.0170` |
| `flash` | `live-authlib-802` | `shadow-off` | FAIL | `53.4s` | `50.7s` | `2.6s` | `14` | `0` | `0` | `0` | `$0.0113` |
| `flash` | `live-authlib-802` | `shadow-on` | FAIL | `183.6s` | `69.4s` | `22.4s` | `20` | `0` | `0` | `1` | `$0.0154` |
| `gpt62` | `live-authlib-802` | `shadow-off` | FAIL | `213.0s` | `186.7s` | `26.3s` | `23` | `0` | `0` | `0` | `$0.1423` |
| `gpt62` | `live-authlib-802` | `shadow-on` | FAIL | `159.7s` | `129.4s` | `30.3s` | `17` | **`1`** | **`0`** | `0` | `$0.1565` |

### 합산 비교 (6쌍 전체 / PASS 4쌍)

| 집계 구간 | `shadow-off` | `shadow-on` | Shadow 발사 / 합류 | 판정 |
| :--- | :---: | :---: | :---: | :---: |
| 전체 6쌍 | `4/6 PASS` · `752.7s` · `$0.3268` | `4/6 PASS` · `866.7s` (`+15.1%`) · `$0.3288` | `2` / **`0` (`0.0%`)** | **`DROP`** |
| PASS 4쌍 | `4/4 PASS` · `486.3s` · `$0.1732` | `4/4 PASS` · `523.4s` (`+7.6%`) · `$0.1569` | `1` / **`0` (`0.0%`)** | **`DROP`** |

---

## 3. 트레이스 전수 포렌식 및 Stage 2 이론상 최대 절감 상한

6개 `shadow-on` 트레이스를 전수 분해해 **Stage 2 완화(읽기전용 `bash` 취소 면제 + `live-test-exec` 허용) 적용 시 이론상 최대 절감 시간**을 산출했습니다.

1. **`flash__gh-ralph` · `gpt62__gh-ralph` · `flash__gh-plugin` · `flash__live-authlib-802` (4/6런):**
   - 모두 코드를 읽고 **1방에 `apply_patch`를 마친 뒤 테스트를 1–2회(점점 범위 확대) 실행해 종료**했습니다. 테스트 실행 이후 2차 `apply_patch`가 `0`회였으므로 어떤 완화 규칙을 넣어도 이론상 절감 상한은 **`0.0s`** 입니다.
2. **`flash__live-a2a-443` (`launch=1, hit=0`):**
   - `[22]` `ruff check` (`0.01s`)가 기억된 뒤 2차 편집에서 `ruff check`를 1회 발사했으나 다음 명령이 `live-test-exec`여서 취소되었습니다. 설령 적중했어도 절감 상한은 **`0.01s`** 입니다.
3. **`gpt62__live-authlib-802` (`launch=1, hit=0`):**
   - `[29]` `if command -v ruff ...; live-test-exec 'pytest ...'` (`12.68s`) 이후 `[30]` 2차 `apply_patch` (`144.5s`)에서 발사됐으나, 모델이 `[31]` (`146.6s`)에 `git diff --check && ruff check ... && live-test-exec ...`로 접두어를 바꿔 호출해 불일치 취소되었습니다. 설령 강제 합류시켰어도 `[30]→[31]` 사이 LLM 간격은 불과 **`2.1s`** 입니다.

- **결론:** 현대 코딩 모델(`DeepSeek Flash`, `GPT-6.2`)은 *"읽기 → 1방 패치 → 범위 확대 검증"* 패턴으로 작동하고, 2차 패치가 일어나더라도 직전과 똑같은 명령 대신 복합 검증 명령을 새로 조합합니다. 반면 장기 테스트(`>15s`)의 벽시계 단축은 이미 `AsyncBashManager` (`async_bash.enabled: true`)가 안정적으로 담당하고 있으므로, `ShadowVerifier`는 실전 실익이 `0.24%` 이하인 사문화 부품으로 확정하고 **`configs/harness.yaml` 및 `ShadowVerifyConfig::default()`의 기본값을 `enabled: false`로 `DROP`** 했습니다.

---

## 4. 누적 캠페인 결산 (`1,209`트라이얼)

- `exp1`–`exp20`: `1,197`트라이얼
- `exp21` (`ShadowVerifier` 단일 변인 OFAT Stage 1): `+12`트라이얼 (`stderr` `0`건)
- **총 누적:** **`1,209`트라이얼**. `ah` 코어의 실전 기본값은 `async_bash: true` + `shadow_verify: false`로 단순화되었습니다.
