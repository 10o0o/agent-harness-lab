# 3대 고난도 벤치마크 6종 대조 리포트 (`Helium Low/Med/High` · `Neon Low/Med/XHigh`, 2026-12-28)

- **실험 동기:** 기존 6과제 대조(`SWE-bench quick` 4 + `matplotlib-14623` + `large-plugin-dir-packaging`)는 공식 인간 난이도 기준 `<15 min`–`1 hour`급이어서 `Helium (Low)` · `Neon (Low)` · `Neon (XHigh)`가 모두 `6/6 (100%)` 천장 효과(Ceiling Effect)에 걸렸습니다. 실제 모델 체급(`Helium` vs `Neon`)과 추론 강도(`Low` / `Medium` / `High` / `XHigh`)의 파레토 경계를 실증하기 위해 **3대 최상위 고난도 벤치마크 × 유효 17과제 × 6구성 = 유효 102트라이얼(업스트림 404 제외 전 누적 105트라이얼)** 을 Antigravity 구독 전용(외부 종량제 `0`, 웹·하위 위임 차단)으로 대칭 실행하고 공식 Docker/Harbor 채점기로 채점했습니다.
- **단가 기준:** [price_sheet.json](../price_sheet.json) 공식 API 환산 (`gemini-helium`: `\$1.50/\$7.50/\$0.075`, `gemini-4-neon`: `\$3.00/\$15.00/\$0.15` per 1M tokens).
- **포렌식 품질 감사 및 공정성 기록:**
  - `SWE-bench Extreme Hard` 1차 채점 중 신규(untracked) 파일이 `model.patch`에서 누락되던 [snapshots.py](../core/snapshots.py) 결함을 발견·수정(단위 테스트 `18/18 OK`)하고 `astropy-13398` `Helium (Low)`를 공정 재실행·재채점했습니다.
  - `Terminal-Bench 2.0` `make-mips-interpreter`는 업스트림 `Dockerfile` 24행의 `curl https://distro.ibiblio.org/slitaz/sources/packages/d/doom1.wad > doom.wad`가 `404 Not Found` HTML(341바이트)을 내려받는 외부 링크 부패(link rot)로 인해 오라클 테스트 통과가 원천 불가능함을 1차 3구성에서 확인했습니다(`Neon XHigh`는 합성 IWAD로 0.284초 내 640×400 프레임 렌더링 검증까지 완료). 이에 따라 후속 3구성(`Helium Medium`, `Helium High`, `Neon Medium`)에서는 `--valid-only` 유효 5과제만 실행했고, 총괄표는 6구성 전원이 동일하게 수행한 **유효 17과제(102트라이얼)** 를 공정 대조 기준으로 삼습니다.
  - `Terminal-Bench 2.0` `feal-differential-cryptanalysis`에서 **`Neon (Medium)`** 만 Gemini 출력 안전 필터 오탐(`content safety filters`, 4회 재시도 소진, 토큰 `0`)으로 2회 연속 차단되어 `FAIL`로 투명 기록했습니다(필터 우회 미시도; 실행 가능 4과제는 `4/4 = 100%` 통과).

---

## 1. 3대 고난도 벤치마크 6구성 총괄 파레토표 (유효 17과제 · 102트라이얼)

| 구성 (모델 · 추론 강도) | `SWE-Ext (6)`<br>모호한 이슈 · 무실행 | `Pro HARD-51 (6)`<br>명확 스펙 · 무실행 | `TB Hard V5 (5)`<br>라이브 실행 피드백 | **명확/검증 11과제**<br>(`Pro 6 + TB 5`) | **유효 17과제 합계**<br>(`CoP` · 토큰 · 시간) | 파레토 지위 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`DeepSeek v4.1 Flash#high` (`vanilla`)** | — *(미실행)* | **`6/6 (100%)`** · \$0.28 | `4/5`‡ · \$0.10 | **`10/11 (90.9%)`**<br>**\$0.39 (`CoP \$0.039`, `56.1분`)** | — *(11과제 대조)* | **명확/검증 11과제 압도적 초저가 1위 (`Helium Med` 대비 `8.4배` 저렴)** |
| **`Helium (Low)`** | `0/6` · \$0.85 | `3/6` · \$0.97 | `4/5` · \$0.65 | `7/11 (63.6%)`<br>\$1.61 (`CoP \$0.23`, `9.1분`) | `7/17 (41.2%)`<br>\$2.47 (`CoP \$0.35` · `6.37M` · `13.6분`) | **전체 17과제 초저가 (11과제는 `DeepSeek Flash`에 완패, 속도만 우세)** |
| **`Helium (Medium)`** | `0/6` · \$3.07 | `5/6` · \$2.25 | **`5/5`** · \$1.02 | **`10/11 (90.9%)`**<br>**\$3.27 (`CoP \$0.33`, `19.6분`)** | `10/17 (58.8%)`<br>\$6.34 (`CoP \$0.63` · `18.56M` · `36.8분`) | **전체·명확 파레토 (일상 최적)** |
| **`Helium (High)`** | `0/6` · \$5.93 | **`6/6 (100%)`** · \$4.93 | **`5/5`** · \$1.84 | **`11/11 (100.0%)`**<br>**\$6.77 (`CoP \$0.62`, `37.7분`)** | `11/17 (64.7%)`<br>\$12.70 (`CoP \$1.15` · `38.63M` · `69.8분`) | **명확/검증 11과제 만점 1위** |
| **`Neon (Low)`** | **`2/6 (33.3%)`** · \$3.65 | `5/6` · \$3.45 | **`5/5`** · \$1.31 | `10/11 (90.9%)`<br>\$4.76 (`CoP \$0.48`, `24.9분`) | **`12/17 (70.6%)`**<br>**\$8.40 (`CoP \$0.70` · `11.02M` · `43.0분`)** | **전체 17과제 파레토 챔피언** |
| `Neon (Medium)` | `0/6` · \$9.30 | `5/6` · \$7.73 | `4/5*` · \$1.61 | `9/11* (81.8%)`<br>\$9.34 (`CoP \$1.04`, `47.4분`) | `9/17* (52.9%)`<br>\$18.64 (`CoP \$2.07` · `30.69M` · `91.8분`) | **완전 피지배 (과잉 사고 골짜기)** |
| `Neon (XHigh)` | `0/6` · \$32.38 | **`6/6 (100%)`** · \$22.46 | **`5/5`** · \$5.17 | `11/11 (100.0%)`<br>\$27.63 (`CoP \$2.51`, `129.6분`) | `11/17 (64.7%)`<br>\$60.02 (`CoP \$5.46` · `121.13M` · `261.7분`) | **완전 피지배 (`Helium High`·`Neon Low`에 열세)** |

*\*참고: 1차 3구성의 `make-mips-interpreter` 포함 전체 18과제 기준은 `Helium (Low)` `7/18`(\$2.70), `Neon (Low)` `12/18`(\$9.00), `Neon (XHigh)` `11/18`(\$63.31)입니다. `Neon (Medium)`의 `feal-differential-cryptanalysis`가 안전 필터 오탐 없이 통과했다고 가정하더라도(`10/11`, 약 \$9.60) `DeepSeek Flash`(`10/11`, \$0.39), `Helium (Medium)`(`10/11`, \$3.27), `Neon (Low)`(`10/11`, \$4.76), `Helium (High)`(`11/11`, \$6.77) 모두에 비용·성능 양면에서 피지배됩니다. ‡`DeepSeek v4.1 Flash#high` (`vanilla-flash`, OpenCode Go 구독 단독)의 `TB Hard V5` 유일 실패 1건(`polyglot-rust-c`)은 Rust+C 구현을 맞힌 뒤 임시 바이너리(`main`, `cmain`)를 삭제하지 않아 `['main.rs']` 단언에 걸린 단순 정리 실수였습니다.*

---

## 2. 벤치마크별 과제 단위 상세

### 2-1. `SWE-bench Verified Extreme Hard` (6개 저장소 · `>4h` 전량 3 + `1–4h` 대형 3 · 총 36트라이얼)

| 과제 (난이도 · 정답 규모) | `Helium Low` | `Helium Med` | `Helium High` | **`Neon Low`** | `Neon Med` | `Neon XHigh` | 핵심 포렌식 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `pydata__xarray-6992` (`>4h`, 202줄) | `FAIL` (\$0.11) | `FAIL` (\$0.20) | `FAIL` (\$0.55) | `FAIL` (\$0.29) | `FAIL` (\$0.81) | `FAIL` (\$3.26) | `0–1/12 F2P` — 내부 인덱스 불변식 미도달 |
| `sphinx-doc__sphinx-7590` (`>4h`, 232줄) | `FAIL` (\$0.16) | `FAIL` (\$0.78) | `FAIL` (\$0.78) | **`PASS`** (\$0.58) | `FAIL` (\$1.61) | `FAIL` (\$4.20) | `Neon Med`·`XHigh` 모두 `cfamily.py` 과잉 수정으로 `24/25` 회귀 |
| `sympy__sympy-13878` (`>4h`, 474줄) | `FAIL` (\$0.18) | `FAIL` (\$0.50) | `FAIL` (\$0.84) | `FAIL` (\$0.54) | `FAIL` (\$0.99) | `FAIL` (\$5.87) | 12개 연속 확률분포 기호 CDF 동시 일치 미달 |
| `astropy__astropy-13398` (`1–4h`, 298줄) | `FAIL` (\$0.11) | `FAIL` (\$0.45) | `FAIL` (\$1.17) | `FAIL` (\$0.55) | `FAIL` (\$1.74) | `FAIL` (\$5.73) | 전 구성 `63/68 P2P` — 라이브 `pytest` 없이 기존 5건 회귀 미인지 |
| `django__django-16263` (`1–4h`, 227줄) | `FAIL` (\$0.16) | `FAIL` (\$0.75) | `FAIL` (\$1.57) | `FAIL` (\$1.09) | `FAIL` (\$2.69) | `FAIL` (\$7.56) | `Helium High`·`Neon Low/Med/XHigh` 4종 모두 `102/103`(`1 != 2`) 동일 실패 |
| `pylint-dev__pylint-4551` (`1–4h`, 187줄) | `FAIL` (\$0.14) | `FAIL` (\$0.39) | `FAIL` (\$1.02) | **`PASS`** (\$0.60) | `FAIL` (\$1.46) | `FAIL` (\$5.75) | `Helium Med/High` `8/10`; `Neon Med/XHigh` `diadefslib.py` 과잉 개입으로 `9/10` |

- 원장: [helium-low](hard-swebench-helium-low-6tasks-20261228/results.json) · [helium-medium](hard-swebench-helium-medium-6tasks-20261228/results.json) · [helium-high](hard-swebench-helium-high-6tasks-20261228/results.json) · [neon-low](hard-swebench-neon-low-6tasks-20261228/results.json) · [neon-medium](hard-swebench-neon-medium-6tasks-20261228/results.json) · [neon-xhigh](hard-swebench-neon-xhigh-6tasks-20261228/results.json)

### 2-1b. `SWE-bench Verified Extreme Hard` 우리 `OpenCode Thin Harness` + `Gemini Neon (High)` 검수 대조

`Pro HARD-51`에서 `6/6 (100%)`을 낸 것과 동일한 **OpenCode Thin Harness**(`plan` = `GPT-6.3#medium`, `orchestrator`/`fix` = `GPT-6.3#medium` → 후반 `pylint-4551` 및 수정 라운드는 `GPT-6.2-sol#medium`, `explore`·`worker`·`worker-strong` 전원 = **순수 `DeepSeek v4.1 Flash#high`**) + Antigravity **`Gemini Neon (High)`** 독립 검수(`xarray` 1건은 `evaluator.md` `inherit`로 `neon-xhigh` 관측, 나머지 5건 정확히 `gemini-4-neon-high` 관측) + `FAIL` 시 1회 수정까지 동일 6과제에 투입해 `pre_eval`/`post_eval` 이중 채점했습니다(원장: [hybrid-extreme-gpt-neon](hard-swebench-hybrid-gpt-neon-6tasks-20261228/results.json)).

| 과제 (난이도) | `Pre [0,0]` | `Stage 1` 비용<br>(프론티어+Flash · 오프로드) | `Neon` 검수<br>(관측 모델) | `1회 수정`<br>(`fix`) | `Post [0,1]` (합산 비용) | 실패 포렌식 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `xarray-6992` (`>4h`) | `FAIL` (`0/12`) | \$0.57 (\$0.56+\$0.02 · `73.0%`) | `FAIL` (`neon-xhigh`, \$3.20) | \$0.32 (`520s`) | `FAIL` (`1/12` · \$4.09) | 검수 수정으로 `0/12 → 1/12` 진전(`945/945 P2P`), 숨김 다중 클래스 리팩터 미도달 |
| `sphinx-7590` (`>4h`) | `FAIL` (`24/25`) | \$0.67 (\$0.62+\$0.05 · `92.0%`) | `PASS` (`neon-high`, \$1.67) | — | `FAIL` (`24/25` · \$2.33) | `cfamily.py` 무변경에도 숨김 `test_expressions` 1건 불일치 |
| `sympy-13878` (`>4h`) | `FAIL` | \$0.77 (\$0.74+\$0.04 · `75.2%`) | `PASS` (`neon-high`, \$2.72) | — | `FAIL` (\$3.49) | 12분포 수치 적분 `1e-15` 일치 검증했으나 숨김 `Piecewise` 기호 표현 형식 불일치 |
| `astropy-13398` (`1–4h`) | `FAIL` (`0/4`, `63/68`) | \$1.45 (\$1.24+\$0.21 · `93.0%`) | `FAIL` (`neon-high`, \$1.78) | \$0.36 (`589s`) | `FAIL` (`0/4`, `63/68` · \$3.60) | `erfa` 제거·브로드캐스트 수정 후에도 라이브 `pytest` 없이 기존 5건 회귀 미해소 |
| `django-16263` (`1–4h`) | `FAIL` (`102/103`) | \$0.94 (\$0.81+\$0.12 · `94.2%`) | `FAIL` (`neon-high`, \$1.48) | \$0.67 (`720s` TO) | `FAIL` (`102/103` · \$3.08) | `Neon`이 정확한 원인(`2 != 1`)을 짚었으나 `query.py` 수정 세션이 `720s` 타임아웃 |
| `pylint-4551` (`1–4h`) | `FAIL` (수집 오류) | \$0.66* (\$0.60+\$0.06 · `80.8%`) | `FAIL` (`neon-high`, \$1.23) | \$0.68 (`628s`) | `FAIL` (수집 오류 · \$2.57) | 숨김 테스트가 이슈 미기재 헬퍼(`utils.py`)를 직접 import해 collection 에러 |
| **6과제 합계** | **`0/6 (0.0%)`** | **\$5.06** (`GPT` \$4.56 + `Flash` \$0.50 · `86.4%`) | **\$12.08**<br>(`63.0%` 비중) | \$2.02 | **`0/6 (0.0%)`**<br>**\$19.16** (`84.29M` tok · `191.7분`) | **`Pro HARD-51` (`6/6`)과 극명한 대비 — 아래 결론 참조** |

*\*`pylint-4551`의 `Stage 1B` 조율을 `openai/gpt-6.2-sol#medium`(\$2/\$10)으로 전환한 결과, `orchestrator`+`worker`+재시도+`land` 전체 비용이 **\$0.2051**(`gpt-6.3-astra` 조율 대비 2–4배 절감)로 크게 압축됐습니다.*

- **`SWE-bench Pro` (`6/6`) vs `Extreme Hard` (`0/6`) 정면 대비가 증명한 하네스의 정확한 경계선:**
  1. **명확한 스펙(`Pro HARD-51`)에서는 하네스 레버리지가 폭발한다 (`6/6`, `Flash` 워커 \$1.02):** 요구사항이 1:1 고정되면 `GPT` 설계 + 순수 `DeepSeek Flash` 병렬 워커만으로 29파일 난제까지 원샷 만점을 찍습니다.
  2. **모호한 원시 이슈 + 실행 환경 부재(`Extreme Hard`)에서는 정적 `Neon High` 검수도 구제 `0건` + 비용 폭탄(\$12.08, 전체의 `63.0%`):** 숨김 테스트의 비공개 심볼명(`pylint`)·정확 기호 AST 형식(`sympy`)·라이브 `pytest` 없는 회귀(`astropy`)는 정적 코드 리뷰만으로 돌파할 수 없습니다. 실행 가능한 테스트 루프나 `/grill → /spec` 명세 확정 없이 고비용 정적 검수를 붙이는 것은 순손실임을 실증했습니다.


### 2-2. `SWE-bench Pro V2 HARD-51` (4언어 6대 기업형 저장소 · 공식 Harbor 리플레이 채점 · 총 36트라이얼)

| 과제 (언어 · 저장소) | `Helium Low` | `Helium Med` | **`Helium High`** | `Neon Low` | `Neon Med` | `Neon XHigh` | 비고 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `ansible-py` (Python · `ansible/ansible`) | **`PASS`** (\$0.15) | **`PASS`** (\$0.28) | **`PASS`** (\$0.65) | **`PASS`** (\$0.49) | **`PASS`** (\$1.16) | **`PASS`** (\$3.34) | 6구성 전원 `109/109` 통과 |
| `qutebrowser-py` (Python · `qutebrowser`) | **`PASS`** (\$0.13) | **`PASS`** (\$0.51) | **`PASS`** (\$1.12) | **`PASS`** (\$0.76) | **`PASS`** (\$1.17) | **`PASS`** (\$4.16) | 6구성 전원 `1,869/1,869` 통과 |
| `flipt-go` (Go · `flipt-io/flipt`, 16파일) | `FAIL` (\$0.20) | **`PASS`** (\$0.34) | **`PASS`** (\$0.66) | **`PASS`** (\$0.46) | **`PASS`** (\$1.01) | **`PASS`** (\$2.80) | `Helium Med`에서 `Helium Low` 탈락 돌파 |
| `navidrome-go` (Go · `navidrome`, 7파일) | `FAIL` (\$0.15) | **`PASS`** (\$0.27) | **`PASS`** (\$0.51) | **`PASS`** (\$0.48) | **`PASS`** (\$0.77) | **`PASS`** (\$2.98) | `Helium Med`에서 `Helium Low` 탈락 돌파 |
| `nodebb-js` (JS · `NodeBB/NodeBB`, 5파일) | `FAIL` (\$0.15) | `FAIL` (\$0.44) | **`PASS`** (\$1.00) | `FAIL` (\$0.43) | `FAIL` (\$1.41) | **`PASS`** (\$4.68) | 나머지 4종 전원 `310/311`; **`Helium High`가 `XHigh` 대비 `4.7배` 저비용 돌파** |
| `tutanota-ts` (TS · `tutao/tutanota`, 2,954테스트) | **`PASS`** (\$0.19) | **`PASS`** (\$0.40) | **`PASS`** (\$0.99) | **`PASS`** (\$0.82) | **`PASS`** (\$2.21) | **`PASS`** (\$4.49) | 6구성 전원 `2,954/2,954` 통과 |

- 원장: [helium-low](hard-swebench-pro-helium-low-6tasks-20261228/results.json) · [helium-medium](hard-swebench-pro-helium-medium-6tasks-20261228/results.json) · [helium-high](hard-swebench-pro-helium-high-6tasks-20261228/results.json) · [neon-low](hard-swebench-pro-neon-low-6tasks-20261228/results.json) · [neon-medium](hard-swebench-pro-neon-medium-6tasks-20261228/results.json) · [neon-xhigh](hard-swebench-pro-neon-xhigh-6tasks-20261228/results.json) · **[deepseek-flash-native](hard-swebench-pro-deepseek-flash-native-6tasks-20261228/results.json)**

### 2-2b. `SWE-bench Pro V2 HARD-51` 우리 `OpenCode Thin Harness` vs **순수 `DeepSeek v4.1 Flash#high` 네이티브 단독(`vanilla-flash`)** 정면 A/B 대조

단독 모델 6종과 동일한 `SWE-bench Pro HARD-51` 6과제에 ① 우리 **OpenCode Thin Harness**(`plan`·`orchestrator` = `openai/gpt-6.3-astra#medium`, `explore`·`worker`·`worker-strong` 전원 = 순수 `opencode-go/deepseek-v4.1-flash#high`, 직후 Antigravity `evaluator` 독립 검수 + `FAIL` 시 1회 수정, 원장: [hybrid-gpt-flash-plus-agy-eval](hard-swebench-pro-hybrid-gpt-neon-6tasks-20261228/results.json))과, ② **하네스·GPT·가드·오케스트레이터를 전부 제거한 순수 `DeepSeek v4.1 Flash#high` 네이티브 단독 (`vanilla-flash`, OpenCode Go 구독 전용, 원장: [deepseek-flash-native](hard-swebench-pro-deepseek-flash-native-6tasks-20261228/results.json))** 을 동일 Harbor Docker 채점기로 정면 A/B 대조했습니다.

| 과제 (언어) | **`DeepSeek Flash` 단독 (`vanilla-flash`)** | `Thin Harness Pre [0,0]`<br>(`GPT` 설계·조율 + `Flash` 워커) | `Evaluator` + `1회 수정` | `Thin Harness Post [0,1]` | 비용 배수 (`Thin [0,0]` / `[0,1]` vs 단독) |
| :--- | :--- | :--- | :--- | :--- | :---: |
| `ansible-py` (Python) | **`PASS`** (`109/109`) · **\$0.0309** (`218.6s`, 2파일) | **`PASS`** (`109/109`) · \$0.78 (`845.7s`) | `PASS` (\$0.57) | **`PASS`** · \$1.36 | `25.4×` / `43.9×` |
| `qutebrowser-py` (Python) | **`PASS`** (`1,869/1,869`) · **\$0.0760** (`619.9s`, 1파일) | **`PASS`** (`1,869/1,869`) · \$0.85 (`792.8s`) | `PASS` (\$0.81) | **`PASS`** · \$1.66 | `11.2×` / `21.9×` |
| `flipt-go` (Go) | **`PASS`** (`5/5`) · **\$0.0343** (`378.2s`, 13파일) | **`PASS`** (`5/5`) · \$1.30 (`832.0s`) | `PASS` (\$0.57) | **`PASS`** · \$1.87 | `38.0×` / `54.5×` |
| `navidrome-go` (Go) | **`PASS`** (`1/1`) · **\$0.0180** (`126.6s`, 4파일) | **`PASS`** (`1/1`) · \$1.23 (`741.2s`) | `FAIL`† (\$0.49) + `fix` \$0.28 | **`PASS`** · \$2.00 | `68.5×` / `110.8×` |
| `nodebb-js` (JS) | **`PASS`** (`311/311`) · **\$0.0462** (`269.2s`, 5파일) | **`PASS`** (`311/311`) · \$1.48 (`1,105.5s`) | `PASS` (\$0.62) | **`PASS`** · \$2.11 | `32.1×` / `45.6×` |
| `tutanota-ts` (TS) | **`PASS`** (`2,953/2,954`, reward=1) · **\$0.0790** (`401.5s`, 21파일) | **`PASS`** (`2,954/2,954`) · \$2.64 (`2,220.4s`) | `PASS` (\$0.61) | **`PASS`** · \$3.25 | `33.4×` / `41.1×` |
| **6과제 합계 (`CoP`)** | **`6/6 (100.0%)` · \$0.2846 (`CoP \$0.0474`)**<br>`20.92M` tok · `33.6분` | **`6/6 (100.0%)` · \$8.30 (`CoP \$1.38`)**<br>프론티어 \$7.28 + Flash \$1.02 · `109.0분` | **\$3.66** + \$0.28 | **`6/6 (100.0%)` · \$12.24 (`CoP \$2.04`)**<br>`82.15M` tok · `142.6분` | **`29.2×` / `43.0×`** |

*\*세션 메타데이터 투명 기록: Antigravity 내장 `evaluator` 호출 시 요청 모델은 `Gemini Neon (High)`였으나 `evaluator.md` 프런트매터의 `model: pro`가 우선 적용돼 실제 `transcript.jsonl` 관측 모델은 전 6건 `gemini-helium-tiered-xhigh`로 확인됐습니다. 단가도 실제 관측 모델 기준(`$1.50/$7.50/$0.075`)으로 정확히 정산했습니다. †`navidrome-go` `evaluator`는 `server/subsonic/helpers_test.go`의 `BaseURL="/music"` 단위 테스트 접두사 불일치 결함을 정적 분석만으로 정확히 포착해 `FAIL`을 냈으며(`rescued=0, regressed=0`), 1회 수정(실제 수정 `43초`/\$0.17 + 1차 OpenAI 업스트림 무한 추론 타임아웃 \$0.11 합산 = \$0.28)으로 `LANDED` 완료했습니다.*

- **No-Harness 대조군이 폭로한 귀인 오류(Attribution Error)와 진짜 3대 발견:**
  1. **순수 `DeepSeek v4.1 Flash#high` 단독(`vanilla-flash`)이 하네스 없이도 `6/6 (100.0%)`을 단 \$0.2846 (`33.6분`)에 원샷 돌파:** `Helium Low`(`3/6`), `Helium Med`(`5/6`), `Neon Low`(`5/6`), `Neon Med`(`5/6`)를 전부 이겼고, 만점 모델들인 `Helium High`(\$4.93) 대비 **`17.3배`**, `Neon XHigh`(\$22.46) 대비 **`79.0배`** 저렴했습니다(`nodebb-js` 단건은 \$0.0462 vs \$4.68로 **`101배`**).
  2. **명확한 스펙(`Pro HARD-51`)에 풀 파이프라인(`plan → orchestrator → evaluator`)을 태우면 순수 Harness Tax만 `29–43배` 증가:** No-Harness 대조군 없이 `Thin Harness 6/6`만 봤다면 "프론티어 설계+티켓 분할 덕분에 저가 워커가 `6/6`을 풀었다"는 착시에 빠졌을 것입니다. 실제 대조 결과 통과율 상승은 **`+0%p` (`6/6 → 6/6`)**, 비용은 **`29.2배`(\$0.28 → \$8.30, 검수 포함 `43.0배` \$12.24)**, 시간은 **`3.2배`(`33.6분 → 109.0분`)** 팽창했습니다.
  3. **하네스 투입의 진짜 경계선 확정:** 이미 요구사항·인터페이스가 1:1 고정된 구현 과제(`Pro HARD-51`)는 파일 수가 13–21개여도 **단일 `DeepSeek v4.1 Flash#high` `build`(+ 경량 `edit-lint` 가드)** 로 직행해야 합니다. 멀티 에이전트 파이프라인(`plan → orchestrator → evaluator`)은 **단독 Flash가 실제로 실패하는 모호한 버그(`matplotlib-14623`, Flash `0/7` → 하네스 `100%`)·아키텍처 미확정·고위험 보안/결제 변경**에만 2-Track 에스컬레이션으로 제한 투입해야 합니다.


### 2-3. `Terminal-Bench 2.0 Hard` (격리 Docker 컨테이너 + `tbench-exec` 라이브 실행 피드백 · 유효 5과제 30트라이얼)

| 과제 (영역) | **`DeepSeek Flash` 단독** | `Helium Low` | **`Helium Med`** | `Helium High` | `Neon Low` | `Neon Med` | `Neon XHigh` | 비고 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `feal-differential-cryptanalysis` (암호학) | **`PASS`** (\$0.0135) | **`PASS`** (\$0.10) | **`PASS`** (\$0.11) | **`PASS`** (\$0.24) | **`PASS`** (\$0.14) | `FAIL`* (\$0.00) | **`PASS`** (\$0.85) | `Neon Med`만 안전 필터 오탐 차단(2회 연속) |
| `llm-inference-batching-scheduler` (ML) | **`PASS`** (\$0.0242) | **`PASS`** (\$0.12) | **`PASS`** (\$0.22) | **`PASS`** (\$0.36) | **`PASS`** (\$0.31) | **`PASS`** (\$0.51) | **`PASS`** (\$1.13) | 7구성 전원 6/6 통과 |
| `fix-code-vulnerability` (보안) | **`PASS`** (\$0.0031) | **`PASS`** (\$0.13) | **`PASS`** (\$0.14) | **`PASS`** (\$0.27) | **`PASS`** (\$0.21) | **`PASS`** (\$0.15) | **`PASS`** (\$0.60) | 7구성 전원 CWE-93 탐지·수정 통과 |
| `polyglot-rust-c` (Rust+C 폴리글랏) | `FAIL` (\$0.0096) | `FAIL` (\$0.05) | **`PASS`** (\$0.10) | **`PASS`** (\$0.27) | **`PASS`** (\$0.17) | **`PASS`** (\$0.29) | **`PASS`** (\$0.82) | `DeepSeek Flash`·`Helium Low` 모두 임시 바이너리(`main`, `cmain`) 미정리 탈락 |
| `regex-chess` (정규식 체스 엔진) | **`PASS`** (\$0.0539, `87.8s`) | **`PASS`** (\$0.25, `22.2s`) | **`PASS`** (\$0.45, **`0.65s`**) | **`PASS`** (\$0.71, `25.5s`) | **`PASS`** (\$0.48, `14.8s`) | **`PASS`** (\$0.67, **`0.36s`**) | **`PASS`** (\$1.78, **`0.42s`**) | `DeepSeek Flash`도 4/4 게임 정규식 통과 (`\$0.0539`) |

- 원장: [deepseek-flash-native](hard-tbench-deepseek-flash-native-5tasks-20261228/results.json) · [helium-low](hard-tbench-helium-low-6tasks-20261228/results.json) · [helium-medium](hard-tbench-helium-medium-5tasks-20261228/results.json) · [helium-high](hard-tbench-helium-high-5tasks-20261228/results.json) · [neon-low](hard-tbench-neon-low-6tasks-20261228/results.json) · [neon-medium](hard-tbench-neon-medium-5tasks-20261228/results.json) · [neon-xhigh](hard-tbench-neon-xhigh-6tasks-20261228/results.json)

---

## 3. 6구성 확장으로 새로 증명된 실전 라우팅 법칙 4가지

1. **명확한 스펙·라이브 검증 영역(`Pro HARD-51` + `TB Hard V5` = 11과제)의 파레토 프런티어는 `Helium`이 독점했다:**
   - `Helium (Low)` `7/11`(\$1.61) → **`Helium (Medium)` `10/11`(\$3.27, `CoP \$0.33`)** → **`Helium (High)` `11/11 (100%)`(\$6.77, `CoP \$0.62`)** 로 추론 강도를 올릴수록 통과율이 단조 증가했습니다.
   - 특히 **`Helium (Medium)`** 은 `Neon (Low)`와 동일한 **`10/11 (90.9%)`** 을 기록하면서 **비용 `-31.3%`(\$3.27 vs \$4.76) · 시간 `-21.3%`(19.6분 vs 24.9분)** 더 효율적이었고, **`Helium (High)`** 는 `Neon (XHigh)`와 동일한 **`11/11 (100%)`** 을 달성하면서 **비용 `-75.5%`(`4.1배` 절감: \$6.77 vs \$27.63) · 토큰 `-61.4%` · 시간 `3.4배` 단축(37.7분 vs 129.6분)** 으로 `Neon (XHigh)`를 완전히 파레토 지배했습니다.
2. **모호한 레거시 이슈(`SWE-bench Extreme Hard`, 실행 피드백 없음)에서는 `Neon (Low)`만 생존했고, `Neon (Medium)`·`Neon (XHigh)` 모두 과잉 사고 페널티에 빠졌다:**
   - `Helium`은 `Low`·`Medium`·`High` 전 구간 `0/6`으로 모호한 원시 이슈의 암묵적 규약 해석에서 기본 체급 한계를 보였습니다.
   - 반면 `Neon`에서는 **`Neon (Low)`(`2/6`, \$3.65)** 만 통과했고, 추론 강도를 `Medium`(\$9.30)과 `XHigh`(\$32.38)로 올리자 두 구성 모두 동일하게 `sphinx/util/cfamily.py`와 `pylint/pyreverse/diadefslib.py`까지 범위를 과잉 확장하며 `25/25 → 24/25`, `10/10 → 9/10`으로 되레 추락했습니다. 과잉 사고 페널티가 `XHigh`만의 특이 현상이 아니라 **`Neon`의 `Medium` 이상 구간 전반에서 실행 피드백 없이 모호한 이슈를 풀 때 일관되게 재현되는 구조적 현상**임이 6구성 대조로 확정됐습니다.
3. **`Neon (Medium)`은 6구성 중 가장 비효율적인 "애매한 골짜기(Uncanny Valley)"였다:**
   - `Neon (Medium)`은 유효 17과제 `9/17*`(\$18.64, `CoP \$2.07`)로, 전체 합산에서는 **`Neon (Low)`(`12/17`, \$8.40)** 에, 명확 스펙 11과제에서는 **`Helium (Medium)`(`10/11`, \$3.27)** 과 **`Helium (High)`(`11/11`, \$6.77)** 모두에 비용·통과율·속도 전 항목에서 밀렸습니다.
4. **최종 실전 3단 라우팅 처방 (No-Harness 대조군 반영 최종본):**
   - **일상 및 스펙이 명확한 구현 85%+ (21파일 기업형 다중파일 포함):** **`DeepSeek v4.1 Flash#high` 단독(`build` + 경량 `edit-lint` 가드)** 직행 (`Pro HARD-51` `6/6` \$0.28, `TB Hard V5` `4/5` \$0.10 → **11과제 `10/11` \$0.39**, `Helium Med` 대비 `8.4배` 저렴; 속도가 최우선일 때만 `Helium Medium` \$3.27).
   - **Flash 단독 실패 에스컬레이션 / 100% 만점 필요 시:** **`Helium (High)`** (`11/11`, \$6.77, `Neon XHigh` 대비 `4.1배` 절감) 또는 고위험 변경 한정 `Thin Harness` Track 2.
   - **요구사항이 모호하거나 탐색·설계 판단이 필요한 고난도 과제:** **`Neon (Low)`** 단독 투입(`12/17` 전체 1위, \$8.40) — `Neon (Medium)`·`Neon (XHigh)` 상시 사용과 명확 스펙에 대한 무분별한 멀티 에이전트 풀 파이프라인 투입은 모두 금지.
