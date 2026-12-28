# 3대 고난도 벤치마크 54트라이얼 대조 리포트 (`Helium Low` · `Neon Low` · `Neon XHigh`, 2026-12-28)

- **실험 동기:** 기존 6과제 대조(`SWE-bench quick` 4 + `matplotlib-14623` + `large-plugin-dir-packaging`)는 공식 인간 난이도 기준 `<15 min`–`1 hour`급이어서 `Helium (Low)` · `Neon (Low)` · `Neon (XHigh)`가 모두 `6/6 (100%)` 천장 효과(Ceiling Effect)에 걸렸습니다. 실제 체급·추론 강도 격차가 갈리는 절벽을 찾기 위해 **3대 최상위 고난도 벤치마크 × 6과제 × 3구성 = 총 54트라이얼**을 구독 전용(외부 종량제 `0`, 웹·하위 위임 차단)으로 대칭 실행하고 공식 Docker/Harbor 채점기로 채점했습니다.
- **단가 기준:** [price_sheet.json](../price_sheet.json) 공식 API 환산 (`gemini-helium`: `\$1.50/\$7.50/\$0.075`, `gemini-4-neon`: `\$3.00/\$15.00/\$0.15` per 1M tokens).
- **포렌식 품질 감사:**
  - `SWE-bench Extreme Hard` 1차 채점 중 신규(untracked) 파일이 `model.patch`에서 누락되던 [snapshots.py](../core/snapshots.py) 결함을 발견·수정(단위 테스트 `18/18 OK`)하고 `astropy-13398` `Helium (Low)`를 공정 재실행·재채점했습니다.
  - `Terminal-Bench 2.0` `make-mips-interpreter`는 업스트림 `Dockerfile` 24행의 `curl https://distro.ibiblio.org/slitaz/sources/packages/d/doom1.wad > doom.wad`가 `404 Not Found` HTML(341바이트)을 내려받는 외부 링크 부패(link rot)로 인해 3모델 모두 오라클 테스트 통과가 원천 불가능함을 확인했습니다(`Neon XHigh`는 합성 IWAD로 0.284초 내 640×400 프레임 렌더링 검증까지 완료). 따라서 아래 총괄표에는 **전체 18과제(54트라이얼)** 와 **유효 17과제(51트라이얼)** 를 모두 병기합니다.

---

## 1. 3대 고난도 벤치마크 총괄 대조표

| 벤치마크 (특성) | `Gemini Helium (Low)` | **`Gemini Neon (Low)`** | `Gemini Neon (XHigh)` |
| :--- | :--- | :--- | :--- |
| **1. `SWE-bench Verified Extreme Hard`**<br>(`>4h` 3 + `1–4h` 3 · **모호한 원시 이슈 · 실행 피드백 없음**) | `0/6 (0.0%)`<br>\$0.8538 · `2.26M` · `4.5분` | **`2/6 (33.3%)`**<br>**\$3.6470 (`CoP \$1.82`) · `5.12M` · `18.1분`** | `0/6 (0.0%)`<br>\$32.3839 (`8.9배`) · `74.21M` · `132.2분` |
| **2. `SWE-bench Pro V2 HARD-51`**<br>(Python·Go·JS·TS 6대 기업 저장소 · **명확한 재작성 스펙 · 실행 피드백 없음**) | `3/6 (50.0%)`<br>\$0.9669 (`CoP \$0.32`) · `2.53M` · `4.8분` | **`5/6 (83.3%)`**<br>**\$3.4519 (`CoP \$0.69`) · `4.65M` · `18.0분`** | **`6/6 (100.0%)`**<br>\$22.4601 (`CoP \$3.74`) · `42.31M` · `97.0분` |
| **3. `Terminal-Bench 2.0 Hard`**<br>(유효 5과제 / 전체 6과제 · **라이브 Docker 실행·테스트 피드백 있음**) | `4/5 (80.0%)` *(4/6)*<br>\$0.6477 (`CoP \$0.16`) · `1.57M` · `4.2분` | **`5/5 (100.0%)`** *(5/6)*<br>**\$1.3055 (`CoP \$0.26`) · `1.25M` · `6.9분`** | **`5/5 (100.0%)`** *(5/6)*<br>\$5.1722 (`CoP \$1.03`) · `4.61M` · `32.6분` |
| **유효 17과제 합계** | **`7/17 (41.2%)`**<br>\$2.4685 (`CoP \$0.35`) · `6.37M` · `13.6분` | **`12/17 (70.6%)`**<br>**\$8.4045 (`CoP \$0.70`) · `11.02M` · `43.0분`** | **`11/17 (64.7%)`**<br>\$60.0162 (`CoP \$5.46`) · `121.13M` · `261.7분` |
| **전체 18과제 합계 (54트라이얼)** | `7/18 (38.9%)`<br>\$2.7004 (`CoP \$0.39`) · `7.02M` · `15.2분` | **`12/18 (66.7%)`**<br>**\$8.9968 (`CoP \$0.75`) · `11.59M` · `46.2분`** | `11/18 (61.1%)`<br>\$63.3066 (`CoP \$5.76`) · `128.30M` · `276.7분` |

---

## 2. 벤치마크별 과제 단위 상세

### 2-1. `SWE-bench Verified Extreme Hard` (6개 저장소 · `>4h` 전량 3 + `1–4h` 대형 3)

| 과제 (난이도 · 정답 규모) | `Helium (Low)` | **`Neon (Low)`** | `Neon (XHigh)` | 실패/성공 포렌식 |
| :--- | :--- | :--- | :--- | :--- |
| `pydata__xarray-6992` (`>4h`, 202줄) | `FAIL` (`0/12`) · \$0.1119 | `FAIL` (`0/12`) · \$0.2931 | `FAIL` (`1/12`) · \$3.2590 | 내부 인덱스 리팩터링 심층 불변식 미도달 |
| `sphinx-doc__sphinx-7590` (`>4h`, 232줄) | `FAIL` (`TypeError`) · \$0.1587 | **`PASS` (`25/25`)** · \$0.5757 | `FAIL` (`24/25`) · \$4.2014 | `XHigh`가 `cfamily.py` 정규식을 과잉 개편해 `test_expressions` 회귀 |
| `sympy__sympy-13878` (`>4h`, 474줄) | `FAIL` · \$0.1762 | `FAIL` · \$0.5441 | `FAIL` · \$5.8748 | 12개 확률분포 기호 CDF 동시 일치 미달 |
| `astropy__astropy-13398` (`1–4h`, 298줄) | `FAIL` (`0/4`) · \$0.1147 | `FAIL` (`0/4`) · \$0.5452 | `FAIL` (`0/4`) · \$5.7334 | 3모델 모두 `63/68 P2P` — 라이브 `pytest` 없이 기존 테스트 5건 깨짐 미인지 |
| `django__django-16263` (`1–4h`, 227줄) | `FAIL` (`4`실패) · \$0.1562 | `FAIL` (`102/103`) · \$1.0886 | `FAIL` (`102/103`) · \$7.5620 | `Low`·`XHigh` 모두 `subquery` 1건(`1 != 2`) 동일 실패 |
| `pylint-dev__pylint-4551` (`1–4h`, 187줄) | `FAIL` (수집 오류) · \$0.1361 | **`PASS` (`10/10`)** · \$0.6003 | `FAIL` (`9/10`) · \$5.7533 | `XHigh`가 `diadefslib` 등 4파일 과잉 확장으로 1건 이탈 |

- 원장: [helium-low](hard-swebench-helium-low-6tasks-20261228/results.json) · [neon-low](hard-swebench-neon-low-6tasks-20261228/results.json) · [neon-xhigh](hard-swebench-neon-xhigh-6tasks-20261228/results.json)

### 2-2. `SWE-bench Pro V2 HARD-51` (4언어 6대 기업형 저장소 · 공식 Harbor 리플레이 채점)

| 과제 (언어 · 저장소) | `Helium (Low)` | `Neon (Low)` | **`Neon (XHigh)`** | 비고 |
| :--- | :--- | :--- | :--- | :--- |
| `ansible-py` (Python · `ansible/ansible`) | **`PASS`** (`109/109`) · \$0.1546 | **`PASS`** · \$0.4876 | **`PASS`** · \$3.3414 | 3모델 모두 통과 |
| `qutebrowser-py` (Python · `qutebrowser`) | **`PASS`** (`1,869/1,869`) · \$0.1316 | **`PASS`** · \$0.7644 | **`PASS`** · \$4.1609 | 3모델 모두 통과 |
| `flipt-go` (Go · `flipt-io/flipt`, 16파일) | `FAIL` · \$0.1955 | **`PASS`** · \$0.4642 | **`PASS`** · \$2.7963 | `Helium` 탈락 → **`Neon` 체급 돌파** |
| `navidrome-go` (Go · `navidrome`, 7파일) | `FAIL` · \$0.1475 | **`PASS`** · \$0.4828 | **`PASS`** · \$2.9847 | `Helium` 탈락 → **`Neon` 체급 돌파** |
| `nodebb-js` (JS · `NodeBB/NodeBB`, 5파일) | `FAIL` (`310/311`) · \$0.1507 | `FAIL` · \$0.4321 | **`PASS`** · \$4.6846 | **`XHigh` 단독 돌파 (`5/6 → 6/6`)** |
| `tutanota-ts` (TS · `tutao/tutanota`, 2,954테스트) | **`PASS`** · \$0.1870 | **`PASS`** · \$0.8209 | **`PASS`** · \$4.4921 | 3모델 모두 통과 |

- 원장: [helium-low](hard-swebench-pro-helium-low-6tasks-20261228/results.json) · [neon-low](hard-swebench-pro-neon-low-6tasks-20261228/results.json) · [neon-xhigh](hard-swebench-pro-neon-xhigh-6tasks-20261228/results.json)

### 2-3. `Terminal-Bench 2.0 Hard` (격리 Docker 컨테이너 + `tbench-exec` 라이브 실행 피드백)

| 과제 (영역) | `Helium (Low)` | **`Neon (Low)`** | `Neon (XHigh)` | 비고 |
| :--- | :--- | :--- | :--- | :--- |
| `feal-differential-cryptanalysis` (암호학) | **`PASS`** · \$0.0974 (`51s`) | **`PASS`** · \$0.1408 (`52s`) | **`PASS`** · \$0.8487 (`306s`) | 3모델 모두 통과 |
| `llm-inference-batching-scheduler` (ML 시스템) | **`PASS`** · \$0.1211 (`43s`) | **`PASS`** · \$0.3078 (`83s`) | **`PASS`** · \$1.1330 (`496s`) | 3모델 모두 통과 |
| `fix-code-vulnerability` (보안) | **`PASS`** · \$0.1272 (`35s`) | **`PASS`** · \$0.2085 (`48s`) | **`PASS`** · \$0.5958 (`174s`) | 3모델 모두 통과 |
| `polyglot-rust-c` (Rust+C 폴리글랏) | `FAIL` · \$0.0541 (`28s`) | **`PASS`** · \$0.1732 (`68s`) | **`PASS`** · \$0.8153 (`300s`) | `Helium`만 임시 바이너리 미정리로 실패 |
| `regex-chess` (정규식 체스 엔진) | **`PASS`** · \$0.2479 (`98s`, 22.2s) | **`PASS`** · \$0.4752 (`161s`, 14.8s) | **`PASS`** · \$1.7794 (`680s`, **0.42s**) | `XHigh`가 규칙 263개·19.8KB로 35배 고속화 |
| `make-mips-interpreter` *(업스트림 404 제외)* | `FAIL`* · \$0.2320 | `FAIL`* · \$0.5923 | `FAIL`* · \$3.2904 | 업스트림 `doom1.wad` 404 링크 부패 |

- 원장: [helium-low](hard-tbench-helium-low-6tasks-20261228/results.json) · [neon-low](hard-tbench-neon-low-6tasks-20261228/results.json) · [neon-xhigh](hard-tbench-neon-xhigh-6tasks-20261228/results.json)

---

## 3. 실전 라우팅 및 하네스 설계 핵심 법칙 4가지

1. **천장 효과 제거 시 모델 체급 격차는 진짜였다 (`Helium Low` `41.2%` vs `Neon Low` `70.6%`):** 쉬운 6과제에선 `6/6` 동률이었던 `Helium (Low)`가 고난도 유효 17과제에서는 **`+29.4%p` 격차**로 밀렸습니다(`SWE-bench Extreme Hard` `0/6`, `Pro Go` `0/2`, `polyglot` 정리 누락).
2. **고난도 기본 파레토 챔피언은 `Neon (Low)`:** 유효 17과제에서 `Neon (Low)`는 **`12/17 (70.6%)`** 로 3구성 중 **최고 총합 통과율**을 기록하면서 `Neon (XHigh)` 대비 **비용 `-86.0%` (`7.1배` 절감) · 토큰 `-90.9%` (`11.0배`) · 시간 `6.1배` 단축**(`43.0분` vs `261.7분`)을 달성했습니다. 특히 라이브 실행 피드백이 있는 `Terminal-Bench`에서는 `Neon (Low)`가 `Helium (Low)`보다 **토큰까지 적게 쓰고(`1.25M` vs `1.57M`) `5/5 (100%)`** 를 달성했습니다.
3. **`XHigh`의 역설 — "모호한 이슈엔 독, 명확한 스펙(`/spec`)엔 최후의 무기":**
   - **모호한 원시 이슈(`SWE-bench Extreme Hard`):** `XHigh`가 `cfamily`·`diadefslib` 등을 과잉 설계해 `Neon (Low)`가 통과한 2건까지 깨며 `0/6`(\$32.38)으로 추락했습니다.
   - **명확히 재작성된 고난도 스펙(`SWE-bench Pro HARD-51`):** 모든 요구사항이 명세에 1:1 고정되자 `XHigh`가 `Low` 둘 다 놓친 `nodebb-js`까지 돌파하며 **`6/6 (100%)`** 을 달성했습니다(단, 마지막 `+16.7%p`에 비용 `6.5배`).
4. **하네스 설계와의 직결 결론:** 일상 80%는 **`DeepSeek Flash` Track 1 / `Helium (Low)`**, 고난도 기본값은 **`Neon (Low)`**, 그리고 **`XHigh`는 반드시 `/grill → /spec`으로 명세를 좁힌 뒤에도 `Low/Medium`이 실패한 최후의 5–10% 난제에만 투입**해야 과잉 사고 세금을 피하고 한계 효용을 얻을 수 있습니다.
