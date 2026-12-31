# 11. 프론티어 체급(`GPT-6.2`) × `pi-lean v1.2` 및 `Warm /handoff` 대 `Clean Solo` 승격 검증 (2026-12-29)

- **작성일:** 2026-12-29
- **선행 결산:** [10-opencode-ultrathin-vs-pi-lean-2026.md](10-opencode-ultrathin-vs-pi-lean-2026.md)
- **신규 실측 원장:** [exp7 summary.md](../../bench/results/exp7-frontier-pi-lean-and-handoff-20261229/summary.md) (`6`회) + [exp8 summary.md](../../bench/results/exp8-v13-efficiency-and-codex-patch-20261229/summary.md) (`26`회) — 총 `32` 신규 트라이얼, 누적 **`1,018`회**
- **실행 러너:** [run_exp7_frontier_pi_lean.py](../../bench/archive/run_exp7_frontier_pi_lean.py) (`openai-codex/gpt-6.2-sol#medium`, `bench/price_sheet.json` 동일 단가)

---

## 1. 실험 목적 및 설계

후속 로드맵 2단계로서, 기존 `exp2`(`frontier-S0`)·`exp3`(`B5`)의 `OpenCode GPT-6.2-sol#medium` 기준선 원장을 재활용해 `ChatGPT Plus` 구독 한도를 최소 소모(`6`런)하면서 두 가지를 검증했다.

1. **Part A (`4`런 — 프론티어 하네스 경량화 효과):** `exp2` `frontier-S0`와 동일한 4대 중량 과제(`gh-ralph`, `live-a2a-443`, `live-authlib-802`, `tb-cython`)를 `pi-lean v1.2` + `openai-codex/gpt-6.2-sol#medium`으로 실행해 1턴 프리필 다이어트(`8.0k → 2.0k–4.3k` tok)의 비용·해결률 영향을 대조.
2. **Part B (`2`런 — 실패 승격 시 `Warm /handoff` vs `Clean Solo`):** `Flash` 실패 난제(`live-authlib-802`, 6파일 결합 `openlib-py-2`)에서 1차 `Flash` 실패 세션의 대화·패치를 `Pi` 공식 `/handoff` 프롬프트로 요약해 클린 리셋 후 `GPT-6.2`에 넘기는 **`Warm /handoff`** 가 백지 새 세션 **`Clean Solo`** 보다 유리한지, 아니면 하위 모델의 오답 가설 오염(**Anchor Poisoning**)을 유발하는지 검증.

---

## 2. Part A: `OpenCode GPT-6.2 Solo` (`frontier-S0`) vs `pi-lean v1.2 GPT-6.2 Solo`

| 과제 (`short`) | `OpenCode frontier-S0` (`exp2`) | `pi-lean v1.2 GPT-6.2 Solo` (`exp7`) | 비용·프리필 변화 |
| :--- | :--- | :--- | :--- |
| **`tb-cython`** (`tbench`) | **PASS** · `$0.1840` · `192.2s` · 1st `8,011` tok (`90.5%` cache) | **PASS** · **`$0.1782`** · `217.7s` · 1st **`1,951` tok** (`92.3%` cache) | 비용 `-3.2%`, 1턴 `-75.6%` |
| **`gh-ralph`** (`git_history`) | **PASS** · `$0.1796` · `287.0s` · 1st `7,740` tok (`91.3%` cache) | **PASS** · **`$0.1555`** · `540.0s` *(종료 지연)* · 1st **`4,334` tok** | 비용 `-13.4%`, 1턴 `-44.0%` |
| **`live-a2a-443`** (`swebench_live`) | FAIL · `$0.3098` · `240.4s` · 1st `7,808` tok | FAIL · **`$0.1988`** · **`157.1s`** · 1st **`2,092` tok** | 비용 `-35.8%`, 1턴 `-73.2%` |
| **`live-authlib-802`** (`swebench_live`) | **PASS** · `$0.2292` · `216.7s` · 1st `8,056` tok | FAIL · `$0.2410` · `190.0s` · 1st **`2,677` tok** (`94.1%` cache) | 비용 `+5.1%`, 1턴 `-66.8%` |
| **4과제 합계** | **`3/4 (75.0%)`** · `$0.9026` (`CoP $0.3009`) | `2/4 (50.0%)` · **`$0.7735`** (`CoP $0.3867`) | **원시 비용 `-14.3%`, 1턴 `-64.2%`** |

- **모델 체급 간 상보성 재확인:** `live-a2a-443`은 `Flash`가 7개 비교군 전원 통과(`$0.0138`, `80s`)한 반면 `GPT-6.2`는 `OpenCode`·`pi-lean` 양쪽에서 모두 실패(`$0.1988–$0.3098`)했다. 반대로 `openlib-py-2`는 `Flash`가 전멸했으나 `GPT-6.2`는 양쪽에서 모두 통과했다.

---

## 3. Part B: 실패 승격 방식 A/B — `Warm /handoff` vs `Clean Solo`

| 과제 (`short`) | `Clean GPT-6.2 Solo` 기준선 | `pi-lean v1.2 Warm /handoff` (`Flash → /handoff → GPT-6.2`) | 판정 |
| :--- | :--- | :--- | :---: |
| **`live-authlib-802`** (`pi-lean` 동일 런타임 대조) | FAIL · Frontier **`$0.2410`** · `190.0s` · 1st `2,677` tok | FAIL · Frontier `$0.2475` (**e2e `$0.2694`**, `+11.8%`) · `203.9s` (+ Flash `328.7s`) · 1st `3,405` tok | **`Clean Solo` 우위** |
| **`openlib-py-2`** (6파일 결합 · `exp3 B5` 대조) | **PASS** · Frontier **`$0.3959`** · **`360.5s`** · **`22`스텝** | **PASS** · Frontier **`$0.6617`** (**`+67.1%`**) · **e2e `$0.7591`** (**`+91.7%`**) · **`907.8s`** (`2.5배`) · **`48`스텝** (`2.2배`) | **`Clean Solo` 압승** |

---

## 4. 핵심 결론 및 실전 3구독 승격 수칙 확정

1. **실패한 하위 모델의 `/handoff`는 "오답 가설 오염(Anchor Poisoning)"을 유발한다 (`DROP` for Failure Escalation):**
   - 6파일 결합 난제 `openlib-py-2`에서 1차 `Flash` 실패 요약(`$0.0964`, `2,775`자)을 들고 시작한 `Warm /handoff`는 구제(`PASS`)에는 성공했지만, `Flash`가 파놓은 잘못된 탐색 프레임을 반박·재검증하느라 백지 `Clean GPT-6.2 Solo`(`22`스텝, `$0.3959`, `360.5s`) 대비 **스텝 `2.2`배(`48`스텝), Frontier 비용 `+67.1%`(`$0.6617`), 총비용 `+91.7%`(`$0.7591`)** 을 더 소모했다.
   - `live-authlib-802` 동일 런타임 대조에서도 `Warm /handoff`는 구제 효과 `0`건에 Frontier 비용(`$0.2475` vs `$0.2410`)과 총비용(`$0.2694`)만 증가했다.
2. **실전 `Pi` 워크플로우 운용 공식 확정:**
   - **난제 실패 승격 시:** 실패한 `Flash` 세션을 `/handoff`로 이어가지 말고, **실패한 변경을 `git checkout`으로 원복한 뒤 "원래 요구사항 + 실패한 테스트 명령/에러 핵심 10줄"만 들고 백지 새 세션 `Clean GPT-6.2 Solo`로 직행**한다.
   - **공식 `/handoff`의 올바른 용도:** 실패 복구가 아니라 **이전 단계가 성공적으로 통과한 뒤 다음 마일스톤(예: 백엔드 완료 → 프론트엔드 연동)으로 맥락을 압축 이관**할 때만 사용한다.

---

## 5. 후속 분해 실험 (`exp8`, `pi-lean v1.3`, `26`트라이얼 — 누적 `1,018`회)

`exp7`의 `live-authlib-802` 포렌식(좁은 테스트 조기 종료로 `p2p 9/18` 깨짐 + Codex 단건 `edit` 비효율)을 바탕으로 4대 효율화·모델 친화도 레버를 직교 검증했다([run_exp8_efficiency_ablation.py](../../bench/archive/run_exp8_efficiency_ablation.py)).

| 레버 (비교군) | 검증 대상 | 실측 정량 결과 | 최종 판정 |
| :--- | :--- | :--- | :---: |
| **레버 B (`8C`: Codex `apply_patch` 4툴 자동 스왑)** | `openai-codex` 선택 시 `edit`+`write` → 다중 파일 원자적 `apply_patch` 스왑 (`4`과제) | `exp7` 대비 피크 컨텍스트 **`43,398 → 33,512` tok (`-22.8%`)**, `live-authlib-802` 비용 **`$0.2410 → $0.1793` (`-25.6%`)** · `edit 10 → apply_patch 4` · **`p2p 9/18 → 18/18` (`100%` 복구)**, `tb-cython` **`$0.1782 → $0.1424` (`-20.1%`)** (`OpenCode` `$0.9026` 대비 4과제 총합 **`$0.7562` `-16.2%`**) | **`ADOPT`** |
| **레버 C (`8B`: 무스키마 중복 `Read` 가드)** | 미수정 파일 동일 구간 2회차 1줄 축약 / 3회차 재요청 허용 (`gh-plugin`, `gh-ralph`, `live-a2a-443`, `live-authlib-802`) | **대응 `4/4` 전원 승**, 총비용 **`$0.0697 → $0.0602` (`-13.6%`, 95% CI `[+5.06%, +21.73%]`)**, 중앙 시간 **`260.6s → 99.3s` (`-61.9%`)**, 회귀 `0`건 (`gh-ralph` 캐시 **`96.3%`**) | **`ADOPT` (기본 ON)** |
| **레버 A (`8A`: `Pass-Quiet` + `42\t` + 최종 회귀 문구)** | `Flash` 8과제에서 `exit=0` 20줄 압축·탭 `Read`·전체 모듈 테스트 문구 동시 적용 | `Pass-Quiet`·탭 `Read`는 무해하나, `Codex`에 특효였던 **"전체 모듈 테스트 실행"** 문구가 `Flash`에서는 컨테이너 전체 `pytest` 반복(`live-a2a-443` `ver=12`, `live-authlib-802` `732s`)을 유발해 `CoP $0.0148 → $0.0172` 지연 | **`SPLIT ADOPT`**<br>*(전체 회귀 문구는 `Codex` 전용 분기)* |
| **레버 D (`8D`: `GPT-6.2` `medium` vs `high`)** | `8C` 실패 2과제(`live-authlib-802`, `live-a2a-443`)에 `thinking: high` 표적 투입 | 두 과제 모두 **`f2p`/`p2p` 단 1건도 변화 없음** (`3/4 · 18/18`, `0/25 · 75/75`), 비용만 **`+26.0%`**(`$0.4408 → $0.5553`)·시간 **`+36.1%`** 증가 | **`DROP HIGH`**<br>*(`medium` 유지)* |
| **레버 E (`8E`: `DeepSeek Flash` `apply_patch` 4툴 통일)** | `DeepSeek V4.1 Flash`에도 `edit`+`write` 대신 `apply_patch` 4툴 강제 통일 (`8`과제) | 1턴 프롬프트 `-250` tok(`1.99k–3.12k`), 피크 컨텍스트 **`49,436 → 41,436` tok (`-16.2%`)**, **중앙 비용 `$0.0096` (전 실험군 최초 `$0.01` 돌파)**, **중앙 시간 `80.3s`**, 11파일 `gh-plugin` **`apply_patch` 1회 `$0.0085 / 89.2s` 역대 신기록**(`6/8` — `tb-chess` 1건은 `apply_patch` 무관 체스 수 분산, `live-authlib-802`도 `21/22` 통과하며 정확히 `ImplicitTest::test_client_metadata_alg_none` 1건만 미달 확인) | **`VIABLE`**<br>*(성능 저하 없이 통일 가능)* |
