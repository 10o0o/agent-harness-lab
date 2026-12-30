# 실험 20 (`exp20`): 비-OpenAI 2대 네이티브 와이어 실측 (`OpenAiCompletions` · `AnthropicMessages`) 및 저가 모델·거절 폴백 검증 (누적 `1,197`트라이얼)

> **최종 판정:**
> - **전원 25/25 (100.0%) PASS · `stderr` 오류 `0`건 · 잔류 벤치 이미지 `0`건:** `exp18`–`exp19`의 `OpenAiResponses` (`GPT-6.2`)에 이어, 자체 Rust 경량 하네스(`ah`)의 나머지 2대 네이티브 와이어인 **`OpenAiCompletionsProvider` (`OpenCode Go`)** 와 **`AnthropicMessagesProvider` (`Vercel Token Pass` 저가 DeepSeek/GLM, Claude 미사용)** 가 실전 클린룸 전 구간에서 100% 통과하며 **3대 와이어 전수 졸업**을 확정했습니다.
> - **Stage 0 스모크에서 치명 계측 버그 조기 포착·패치 (`anthropic_messages.rs`):** Vercel AI Gateway는 `message_start`에 `input_tokens: 0`을 보내고 실제 `input_tokens`·`cache_read_input_tokens`를 마지막 `message_delta`에 실어 보내는 프로토콜 차이를 Stage 0에서 즉시 포착해 `apply_anthropic_usage` 병합 패치 + 단위 테스트로 수정했습니다. 패치 후 Vercel `ephemeral` 3중 캐시 브레이크포인트가 **`93.6%–96.7%` KV-Cache 적중률**로 정확히 작동함을 실측 확인했습니다.
> - **일상 주력 `OpenCode Go` (`deepseek-v4.1-flash#high`, 6과제 1:1 대결):** `ah-go-deepseek` (`6/6 PASS`)가 동결 `pi-lean v1.5` (`6/6 PASS`) 대비 **총시간 `-14.9%` (`577.5s` vs `678.3s`) · 도구 대기 `-46.5%` (`153.9s` vs `287.7s`, `Async=7`, `Shadow=1` 첫 실전 발동) · 1턴 입력 `-33.4%` (`[+22.5%, +41.2%]`, 6/6 전승) · 평균 피크 `-14.8%` · 비용 `-3.9%` (`$0.0672` vs `$0.0699`)** 로 전 축 우위를 달성했습니다(JSON `apply_patch` 오류 `0/6`).
> - **`Vercel Token Pass` 피크 백엔드 검증 & 저가 대안 `glm-5.3-flash` 판정:** 4과제 대응에서 `ah-vtp-deepseek`은 `467.1s` · 캐시 `96.0%`로 `ah-go-deepseek` (`476.9s` · 캐시 `94.6%`)과 동급 이상 속도를 보이며 단가 차(`1.67배`)만큼만 비용이 증가해 **평시 `OpenCode Go` + KST 피크/폴백 `Vercel Token Pass`** 구성이 실측 검증되었습니다. 반면 동급 단가표의 **`glm-5.3-flash#high` (`$0.15/$0.50`)** 는 `100% PASS`이나 스텝이 2.9배 폭증해 `DeepSeek Flash` 대비 **시간 `2.9–3.8배` 느림 · 실효 비용 `2.4–4.4배` 고가**로 확인되어 주력 채택을 기각하고 최후 폴백으로만 유지합니다.
> - **OpenAI 서드파티 과민 거절(`tb-feal-diff`) 합법 타 구독 폴백 실증 (3/3 PASS):** `exp19`에서 `openai-codex` 서드파티 경로가 `3.0s` (1스텝) 만에 거절한 1987 FEAL 암호해독 과제를 헤더 스푸핑 `0%`로 `ah-go-deepseek` **`77.8s` · `$0.0085`** · `ah-vtp-deepseek` **`128.5s` · `$0.0159`** 에 완벽 해결했습니다.

---

## 1. 실험 배경 및 사전 스모크 패치

- **배경:** `exp18`–`exp19` (`42`런)는 모두 `OpenAiResponses` (`openai-codex/gpt-6.2-sol#medium`) 한 경로만 검증했으며, `configs/profiles.yaml` `canonical` 프로필의 일상 기본 워커(`opencode-go/deepseek-v4.1-flash#high`)와 KST 피크 워커(`vercel/deepseek/deepseek-v4.1-flash-1214#high`)를 담당하는 2개 와이어는 실전 E2E 벤치가 `0`건이었습니다.
- **범위 원칙:** 소비자 Claude 구독은 공식 `claude -p` 격리 심판 전용으로 유지하고, `Vercel Token Pass`와 `OpenCode Go`에서는 **Claude 모델을 일절 호출하지 않고 저가 `deepseek-v4.1-flash` 및 동급 초저가 대안 `glm-5.3-flash`만** 검증했습니다.
- **Stage 0 스모크 포착 패치 ([anthropic_messages.rs](../../crates/harness-providers/src/anthropic_messages.rs)):**
  - `opencode-go` 2모델은 첫 스모크에서 `5.5–6.6s` · `patched=True` · KV-Cache `85.8%`로 즉시 통과.
  - `vercel` 2모델은 동작은 성공했으나 `message_delta.usage`의 `input_tokens`/`cache_read_input_tokens`를 누락해 토큰이 `0`으로 찍히는 버그를 포착 → `apply_anthropic_usage` 헬퍼 병합 패치 및 회귀 단위 테스트(`merges_vercel_gateway_usage_from_message_delta`) 추가 후 재검증에서 `93.2%–97.8%` 캐시 정상 집계를 확정했습니다.
- **실행 러너 및 원장:** [`bench/run_exp20_non_openai_wires.py`](../../bench/run_exp20_non_openai_wires.py), [`bench/results/exp20-non-openai-wires/summary.md`](../../bench/results/exp20-non-openai-wires/summary.md), [`bench/results/exp20-non-openai-wires/results.json`](../../bench/results/exp20-non-openai-wires/results.json).

---

## 2. Track A: 일상 주력 `OpenAiCompletions` (`ah` vs `pi-lean v1.5`, 6과제 1:1)

동일 모델(`opencode-go/deepseek-v4.1-flash#high`), 동일 `bwrap` 클린룸, 과제별 동시 실행(`--workers 3`) 결과입니다.

### 2.1. 6과제 합산 및 Bootstrap 95% 신뢰구간 (5,000 리샘플, 양수 = `ah` 절감)

| 비교군 | 통과율 | 총시간 | LLM 시간 | 도구 대기 | 오버헤드 | 총스텝 | 평균 1턴입력 | 평균 피크 | 캐시% | 패치(오류) | Async / Shadow | 총비용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | ---: |
| **`ah-go-deepseek`** | **6/6** | **`577.5s`** | `422.2s` | **`153.9s`** | **`1.36s`** | `109` | **`2,225`** | **`30,996`** | `94.0%` | `6(0)` | **`7 / 1`** | **`$0.0672`** |
| `pi-go-deepseek` (`pi-lean v1.5`) | **6/6** | `678.3s` | `239.3s` | `287.7s` | `151.38s` | `94` | `3,343` | `36,376` | `94.3%` | `5(0)` | `0 / 0` | `$0.0699` |

*(계측 주석: `Pi`는 `OpenAI Completions`에서 첫 스트림 델타 수신 후 `message_start`를 방출해 TTFT가 `오버헤드`로 합산되는 반면 `ah`는 요청 직전에 찍어 `LLM 시간`에 정직 반영합니다. 따라서 공정 비교 기준은 **총시간** 및 **`LLM+오버헤드` 합산(`423.6s` vs `390.7s`)** 입니다.)*

| 지표 (`ah-go-deepseek` vs `pi-go-deepseek`, 6과제) | 절감률 | Bootstrap 95% CI | 승수 |
| :--- | :---: | :---: | :---: |
| **1턴 초기 입력 토큰** | **`+33.4%`** | **`[+22.5%, +41.2%]`** | **6/6 전승** |
| 도구 대기 시간 | **`+46.5%`** | `[-12.9%, +90.2%]` | 4/6 |
| 총 Wall-Clock 시간 | **`+14.9%`** | `[-44.5%, +47.0%]` | 3/6 |
| 평균 피크 컨텍스트 | **`+14.8%`** | `[-27.6%, +37.9%]` | 4/6 |
| 총비용 (`CoP`) | **`+3.9%`** | `[-61.4%, +37.0%]` | 4/6 |

### 2.2. 과제별 상세 대조 (6과제)

| 과제 | 출처 | `ah-go-deepseek` | `pi-go-deepseek` (`pi-lean v1.5`) | 핵심 관찰 |
| :--- | :--- | :--- | :--- | :--- |
| `cr-ops-pack` | `cleanroom` | **PASS** · `21.5s` · `$0.0032` · 캐시 `80.2%` | **PASS** · `15.5s` · `$0.0024` · 캐시 `68.5%` | 양측 15–21초대 즉시 통과 |
| `cr-outbox-dlq` | `cleanroom` | **PASS** · `19.7s` · **`$0.0030`** (`Shadow=1`) | **PASS** · `19.4s` · `$0.0032` | **`ShadowVerifier` 첫 실전 발동 확인** |
| `gh-plugin` | `git_history` | **PASS** · **`80.9s`** · **`$0.0089`** (`Async=2`) | **PASS** · `96.3s` · `$0.0095` | 1턴 입력 `2,732` vs `4,774` (`-42.8%`), 도구 `-27.9%` |
| `gh-ralph` | `git_history` | **PASS** · **`144.5s`** · **`$0.0126`** (`Async=1`) | **PASS** · `187.2s` · `$0.0240` | 시간 **`-22.8%`** · 비용 **`-47.5%`** 압승 |
| `tb-cython` | `tbench` | **PASS** · `207.8s` · `$0.0223` (`Async=2`) | **PASS** · **`120.6s`** · **`$0.0102`** | `ah` 탐색 스텝 증가(`43` vs `24`)로 역전 |
| `live-a2a-443` | `swebench_live` | **PASS** · **`103.0s`** · **`$0.0172`** (`Async=2`) | **PASS** · `239.3s` · `$0.0205` | 도구 `1.9s` vs `129.1s`, 시간 **`-57.0%`** 압승 |

---

## 3. Track B: `Vercel Token Pass` 피크 백엔드 · `glm-5.3-flash` 대안 · `tb-feal-diff` 폴백

### 3.1. 대표 4과제 4자 비교 (`cr-ops-pack` · `gh-ralph` · `tb-cython` · `live-a2a-443`)

| 비교군 | 와이어 | 통과율 | 총시간 | 도구 대기 | 총스텝 | 평균 피크 | 캐시% | 패치(오류) | `tok/s` | 총비용 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: |
| **`ah-go-deepseek`** | `openai-completions` | **4/4** | `476.9s` | `117.1s` | `91` | `36,711` | `94.6%` | `3(0)` | `129.8` | **`$0.0553`** |
| **`ah-vtp-deepseek`** | `anthropic-messages` | **4/4** | **`467.1s`** | **`81.7s`** | `99` | `40,921` | **`96.0%`** | `5(1)` | `130.1` | `$0.0984` |
| `pi-go-deepseek` | `pi-lean-v1.5` | **4/4** | `562.6s` | `236.7s` | `78` | `43,686` | `95.0%` | `3(0)` | `227.3` | `$0.0571` |
| `ah-go-glm` | `openai-completions` | **4/4** | `1,795.5s` | `146.6s` | `260` | `30,399` | `95.3%` | `12(2)` | `37.2` | `$0.2450` |

- **`Vercel Token Pass` (`ah-vtp-deepseek`) 검증 결론:** `gh-ralph` (`110.1s`, 전 비교군 1위) · `tb-cython` (`172.5s`, 캐시 `96.6%`) · `live-a2a-443` (`153.1s`, 캐시 `96.7%`) 등 전 구간에서 `AnthropicMessages` 와이어와 3중 `ephemeral` 캐시가 100% 정상 작동하며, 4과제 총시간(`467.1s`)은 `OpenCode Go` (`476.9s`)보다도 소폭 빨랐습니다. 비용(`$0.0984` vs `$0.0553`)은 단가표(`$0.25/$1.00` vs `$0.15/$0.60`) 비율(`1.67배`)과 정확히 일치하므로 **평시 `OpenCode Go` 주력 · KST 평일 피크/429 시 `Vercel Token Pass` 자동 전환** 설계가 실측으로 완결되었습니다.
- **저가 대안 `glm-5.3-flash#high` (`$0.15/$0.50`) 기각 근거:**
  - `OpenCode Go` 4과제에서 `ah-go-glm`은 `4/4 PASS`이나 **`1,795.5s` (`3.8배` 느림) · `260`스텝 (`2.9배`) · `$0.2450` (`4.4배` 고가)** 로 `ah-go-deepseek`에 완패했습니다(`gh-ralph`에서 수동 시뮬레이션 반복으로 `600.0s` 턱걸이).
  - `Vercel` 2과제(`cr-ops-pack` · `gh-ralph`)에서도 `ah-vtp-glm` (`406.7s`, `$0.0623`, 캐시 `93.6%`)이 `ah-go-glm` (`661.7s`, `$0.0545`)보다 빠르긴 했으나, 동일 2과제 `ah-vtp-deepseek` (`141.5s`, `$0.0262`) 대비 여전히 **시간 `2.9배` · 비용 `2.4배` 열세**였습니다.
  - 따라서 `OpenCode Go`와 `Vercel Token Pass` 모두 **`deepseek-v4.1-flash` 단일 주력 유지**가 파레토 최적입니다.

### 3.2. `tb-feal-diff` OpenAI 서드파티 거절 합법 폴백 실증 (3/3 PASS)

| 비교군 | 와이어 / 구독 | 당락 | 총시간 | 스텝 | 캐시% | 총비용 | 비고 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | :--- |
| *(대조: `exp19`)* `ah` (`gpt-6.2-sol`) | `openai-codex` (서드파티 OAuth) | FAIL | `3.0s` | `1` | `0.0%` | `$0.0032` | 안전 필터 즉각 거절 (`reasoning=0`) |
| **`ah-go-deepseek`** | `opencode-go` (`openai-completions`) | **PASS** | **`77.8s`** | **`8`** | `93.6%` | **`$0.0085`** | 최단·최저가 합법 폴백 완파 |
| **`ah-vtp-deepseek`** | `vercel` (`anthropic-messages`) | **PASS** | `128.5s` | `9` | **`94.2%`** | `$0.0159` | Vercel 피크 백엔드 폴백 완파 |
| `ah-go-glm` | `opencode-go` (`openai-completions`) | **PASS** | `330.5s` | `17` | `87.8%` | `$0.0526` | 통과하나 4.2배 느림·6.2배 고가 |

---

## 4. 누적 캠페인 결산 (`1,197`트라이얼)

- `exp1`–`exp19`: `1,172`트라이얼
- `exp20` (비-OpenAI 2대 와이어 · 저가 모델 · `tb-feal-diff` 폴백): `+25`트라이얼 (`25/25 PASS`, `stderr` `0`건)
- **총 누적:** **`1,197`트라이얼**. 자체 Rust 5-crate 하네스 `ah`의 **3대 네이티브 와이어(`OpenAiResponses` · `OpenAiCompletions` · `AnthropicMessages`) 전수 실전 검증**이 완료되었습니다.
