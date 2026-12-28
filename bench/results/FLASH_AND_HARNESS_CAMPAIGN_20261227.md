# 초저가 Flash 워커 대전 & 하네스 부품 분해 벤치마크 최종 종합 리포트 (2026-12-27)

- **실험 범위:** 5대 데이터셋(`SWE-bench Verified`, `Aider Polyglot 6-lang`, `Terminal-Bench / Harbor`, `Cleanroom 35-file`, `Git-History 400-file`) × **400+ 격리 실행(총 API 환산 약 \$21.37)**
- **공정성 불변식:** 호스트 `bwrap` 클린룸, 웹·검색·외부 MCP·`curl`/`wget`/`gh` 전면 차단(`allow_web=False`), 사후 Docker 공식 채점기(`-rA` `FAIL_TO_PASS` + `PASS_TO_PASS` 정밀 매칭 + 공식 `princeton-nlp/SWE-bench` 기본 bridge 네트워크), 고정 공식 API 단가표([price_sheet.json](../price_sheet.json)) 기준 부모+자식 세션 트리 전수 합산, `PAUSED_QUOTA` 0토큰 오염 방지.
- **프로바이더 분배:** `Claude Pro`(주간 한도 휴식) · `Google AI Ultra`(월간 소진) 휴식기 동안 `ChatGPT Plus` (`Wave 1`) + `OpenCode Go` + `Vercel Token Pass`를 단가·잔여 한도 기준으로 분산 실행.

---

## 1. 핵심 결론 요약 (Executive Verdict)

1. **초저가 Flash 워커·탐색 절대 1위 — `DeepSeek v4.1 Flash` (`#high`) 5대 데이터셋 전관왕:**
   - `SWE-bench core`(3자 대칭 `10/13 = 76.9%`, 2자 대칭 `12/16 = 75.0%`), `Polyglot core` (`18/18 = 100%`), `Terminal-Bench core` (`7/10 = 70.0%`), `Cleanroom full` (`6/6 = 100%`), `Git-History 400-file` (`2/2 = 100%`) **전 데이터셋 통과율·Cost-of-Pass·속도 1위**.
   - **실전 라우팅 권고:**
     - **주력 워커/탐색:** `opencode-go/deepseek-v4.1-flash#high` (Go 주간 한도 소진 시 1순위 폴백 `vercel/deepseek/deepseek-v4.1-flash-1214#high`).
     - **이종 백업(비용 우선 Go):** `opencode-go/qwen3.8-flash#medium` (`SWE-bench` CoP `\$0.0497`, `Terminal-Bench` `6/8 = 75%` 공동 1위·최저 피크 `26.8k`).
     - **이종 백업(크로스벤더 Vercel·대형 컨텍스트 절제):** `vercel/zai/glm-5.3-flash#high` (`Git-History` 피크 `50.5k` 최저, `SymPy` 초고속, 단 `SWE-bench` 코딩 CoP는 DeepSeek 대비 `2.7배`).
     - **제외 확정:** `MiMo v2.6 Flash`(추론 지연으로 연속 타임아웃 `FAIL`), `MiniMax M3.1 Flash`(2.8–3.3배 고비용·4.5배 저속·도구명 환각).
2. **초경량 사후 가드 (`edit-lint` + `stuck-detector`) — 코드 편집형 OSS에서 강력 `ADOPT`, 순수 셸 퍼즐에서는 조기 마감 주의:**
   - **`SWE-bench core` 클린 10과제(웹차단 + `-rA`):** `thin-flash-guards`가 **`8/10 (80.0%)` vs `7/10 (70.0%)`** (원시 `7/10` vs `6/10`), **Cost-of-Pass `\$0.0219` vs `\$0.0232` 절감**, **중앙 소요 시간 `76.0s` vs `155.4s` (`-51.1%` 2배 단축)** 로 완승. 특히 `mwaskom__seaborn-3187`은 Go(1차)·Vercel(2차) **2회 연속 `guards PASS` vs `vanilla FAIL`** 재현.
   - **`Polyglot core` 6언어 18과제:** `18/18` 동률, 평균 소요 시간 **`20.7s` vs `38.1s` (`-45.7%` 꼬리 지연 제거 — `rust__robot-name` `358.0s → 24.2s`)**.
   - **`Terminal-Bench core` 15과제(순수 `shell` 실행, `edit-lint` 미개입):** `vanilla-flash` `12/15 (80.0%)` vs `thin-flash-guards` `9/15 (60.0%)`. 컨테이너 내부 `tbench-exec` 셸 호출만 쓰는 과제에선 `edit-lint`가 발동하지 않고, 간결 프롬프트가 `chess-best-move`·`gcode-to-text` 탐색 스텝을 일찍 접어 `3`건 손실 발생 — **가드의 핵심 가치는 `edit`/`write` 직후 결정론적 피드백에 있음**을 입증.
3. **2-Track 라우팅 & `explore` 협업 인과 결론:**
   - **2-Track (`ADOPT`):** 단일 스코프 과제에 `plan → orchestrator`를 돌리면 `build` 직행 대비 **6배–300배 비용 증가**(`Git-History` `\$0.1215` vs `\$0.0196`, `Polyglot` `\$0.70` vs `\$0.002`).
   - **소프트 위임 힌트 (`KEEP_SIMPLER`):** `Opus` · `GPT-6.3` · `DeepSeek` 모두 `0%` 위임.
   - **하드 브레이크 & `explore` 협업 (`조건부 ADOPT`):** 5,000파일 `django` + 고가 프론티어(`GPT-6.3`)에서는 `build-hard-brake`가 시간 **`-28.1%` 단축**(`79.8s` vs `111.0s`) + 비용 동등(`\$0.3514` vs `\$0.3566`), `plan`에서도 `explore` ON이 `pytest` `-37.5%` · `django` `-8.5%` 단축. 반면 부모까지 저가 Flash인 400파일 `Git-History`에서는 중앙 시간 `-16.0%` 단축 대신 비용 `+39.7%` 증가 — **오프로딩 ROI는 "프론티어 부모 + Flash 탐색" 비대칭 가격 구조에서 극대화**됨을 확인.

---

## 2. Suite 5: 초저가 Flash 모델 왕중왕전 (5대 데이터셋 대칭 비교)

### 2-1. `SWE-bench Verified core` Top-3 대칭 비교 (실제 대형 OSS 버그 수정)

> 참고: `psf__requests-5414`는 공식 데이터셋의 공백 절단 파라미터 ID 규격으로 원시 기록에선 `128/130`으로 표기됐으나 실제 컨테이너 출력은 3모델 모두 `131 passed, 0 failed`였습니다([swebench.py](../adapters/swebench.py) 1줄 보강 완료). 아래 표는 **보정 통과율(원시 통과율)** 을 함께 병기합니다.

#### Top-2 대칭 (`16`과제 공통, `DeepSeek v4.1` vs `GLM-5.3`, 100% Vercel)

| 모델 (Arm) | 통과율 (원시) | **Cost-of-Pass** (원시) | 과제 비용 중앙값 | 소요 시간 중앙값 | 평균 시간 | 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`flash-deepseek-v4.1`** | **12/16 (75.0%)** (`11/16`) | **`\$0.0300`** (`\$0.0327`) | **`\$0.0175`** | **`309.7s`** | **`316.5s`** | **`38,030` tok** |
| `flash-glm-5.3` | 11/16 (68.8%) (`10/16`) | `\$0.0790` (`\$0.0869`) | `\$0.0551` | `317.1s` | `352.3s` | `41,181` tok |

#### Top-3 대칭 (`13`과제 공통, `DeepSeek` · `GLM-5.3` · `Qwen 3.8`)

| 모델 (Arm) | 라우팅 | 통과율 (원시) | **Cost-of-Pass** (원시) | 과제 비용 중앙값 | 소요 시간 중앙값 | 피크 컨텍스트 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| **`flash-deepseek-v4.1`** | Vercel | **10/13 (76.9%)** (`9/13`) | **`\$0.0309`** (`\$0.0343`) | **`\$0.0192`** | **`165.9s`** | `41,972` tok |
| **`flash-qwen-3.8`** | Go | 9/13 (69.2%) (`8/13`) | `\$0.0497` (`\$0.0559`) | `\$0.0336` | `291.3s` | **`37,466` tok** |
| `flash-glm-5.3` | Vercel | 9/13 (69.2%) (`8/13`) | `\$0.0831` (`\$0.0935`) | `\$0.0658` | `373.7s` | `41,783` tok |

- 원장: [suite5-swebench-core-top3-20261227/summary.md](suite5-swebench-core-top3-20261227/summary.md) (`46`트라이얼) · [suite5-swebench-quick-20261227/summary.md](suite5-swebench-quick-20261227/summary.md) (`20`트라이얼 + `psf__requests-2931` 수정 채점 `4`트라이얼)

### 2-2. `Aider Polyglot core` 6언어 18과제 Top-3 (54트라이얼 전원 완주)

| 모델 (Arm) | 통과율 | **Cost-of-Pass** | 과제 비용 중앙값 | 소요 시간 중앙값 | 평균 시간 | 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`flash-deepseek-v4.1`** | **18/18 (100.0%)** | **`\$0.0045`** | **`\$0.0039`** | **`17.8s`** | **`20.4s`** | **`14,622` tok** |
| `flash-glm-5.3` | **18/18 (100.0%)** | `\$0.0054` (`+20.6%`) | `\$0.0052` | `30.3s` | `33.3s` | `14,969` tok |
| `flash-qwen-3.8` | **18/18 (100.0%)** | `\$0.0064` (`+42.7%`) | `\$0.0057` | `37.0s` | `46.3s` | `15,544` tok |

- 원장: [suite5-polyglot-core-top3-20261227/summary.md](suite5-polyglot-core-top3-20261227/summary.md) · 5모델 1차전 [suite5-polyglot-quick-flash-showdown-20261227/summary.md](suite5-polyglot-quick-flash-showdown-20261227/summary.md)

### 2-3. `Terminal-Bench core` Top-3 대칭 (`8`과제 3자 / `10`과제 2자)

| 모델 (Arm) | 3자 대칭 (`8`과제) | 3자 **CoP** | 3자 시간 중앙값 | 2자 대칭 (`10`과제) | 2자 **CoP** | 피크 컨텍스트 (`8`과제) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`flash-deepseek-v4.1`** | **6/8 (75.0%)** | **`\$0.0233`** | **`149.8s`** | **7/10 (70.0%)** | **`\$0.0300`** | `32,006` tok |
| **`flash-qwen-3.8`** | **6/8 (75.0%)** | `\$0.0269` | `382.3s` | — | — | **`26,787` tok** |
| `flash-glm-5.3` | 5/8 (62.5%) | `\$0.0376` | `237.6s` | 6/10 (60.0%) | `\$0.0512` | `28,549` tok |

- 원장: [suite5-tbench-core-top3-20261227/summary.md](suite5-tbench-core-top3-20261227/summary.md) (`28`트라이얼) · 5모델 quick [suite5-tbench-quick-flash-showdown-20261227/summary.md](suite5-tbench-quick-flash-showdown-20261227/summary.md) (`18`트라이얼)

### 2-4. 오프라인 2종 (`Cleanroom full` 6과제 + `Git-History 400-file` 2과제, 5모델 완주)

| 모델 (Arm) | Cleanroom 통과율 | Cleanroom **CoP** / 시간 | Git-History 통과율 | Git-History **CoP** / 시간 / 피크 |
| :--- | ---: | ---: | ---: | ---: |
| **`flash-deepseek-v4.1`** | **6/6 (100%)** | **`\$0.0068`** / **`28.2s`** | **2/2 (100%)** | **`\$0.0374`** / **`198.9s`** / `78.0k` |
| **`flash-glm-5.3`** | **6/6 (100%)** | `\$0.0110` / `56.6s` | **2/2 (100%)** | `\$0.0453` / `239.1s` / **`50.5k`** |
| **`flash-qwen-3.8`** | **6/6 (100%)** | `\$0.0095` / `72.7s` | **2/2 (100%)** | `\$0.0438` / `424.1s` / `57.8k` |
| `flash-mimo-v2.6` | 5/6 (83.3%) | `\$0.0082` / `301.4s` | 1/2 (50.0%) | `\$0.0322` / `540.1s` (타임아웃) |
| `flash-minimax-m3.1` | 6/6 (100%) | `\$0.0187` / `127.2s` | 2/2 (100%) | `\$0.1228` / `540.0s` / `128.0k` |

- 원장: [suite5-cleanroom-full-flash-showdown-20261227/summary.md](suite5-cleanroom-full-flash-showdown-20261227/summary.md) · [suite5-githistory-full-flash-showdown-20261227/summary.md](suite5-githistory-full-flash-showdown-20261227/summary.md)

---

## 3. Suite 3: 초경량 사후 가드 순수 A/B (`vanilla-flash` vs `thin-flash-guards`, 5대 데이터셋 51과제)

| 데이터셋 (대칭 과제 수) | `vanilla-flash` 통과율 / CoP / 중앙·평균 시간 | `thin-flash-guards` 통과율 / CoP / 중앙·평균 시간 | 가드 순효과 판정 |
| :--- | :--- | :--- | :--- |
| **`SWE-bench core` 클린 (`10`과제)** | `7/10 (70%)` (`6/10` 원시) / `\$0.0232` / `155.4s` (`222.4s`) | **`8/10 (80%)`** (`7/10` 원시) / **`\$0.0219`** / **`76.0s` (`179.8s`)** | **`ADOPT` (`+10%p`, 시간 `-51.1%`, CoP 절감)** |
| **`Polyglot core` 6언어 (`18`과제)** | `18/18 (100%)` / `\$0.0026` / `19.0s` (`38.1s`) | `18/18 (100%)` / `\$0.0041` / `19.3s` (**`20.7s`**) | **꼬리 지연 `-45.7%` 제거 (`rust__robot-name` `358s→24s`)** |
| **`Cleanroom full` (`6`과제)** | `6/6 (100%)` / `\$0.0040` / `27.4s` (`30.7s`) | `6/6 (100%)` / `\$0.0058` / `33.4s` (`36.0s`) | 단순 그린필드 고정비 `+\$0.0018` |
| **`Git-History 400-file` (`2`과제)** | `2/2 (100%)` / `\$0.0166` / `168.5s` | `2/2 (100%)` / `\$0.0218` / `199.1s` | 1승 1패 (`large-ralph` `275s→141s` 단축) |
| **`Terminal-Bench core` (`15`과제)** | **`12/15 (80%)`** / **`\$0.0211`** / `192.6s` (`312.6s`) | `9/15 (60%)` / `\$0.0345` / `151.2s` (`281.6s`) | **`edit-lint` 미개입 셸 퍼즐 — 조기 종료 주의** |

- 원장: [suite3-swebench-core-flash-guards-clean-20261227/summary.md](suite3-swebench-core-flash-guards-clean-20261227/summary.md) · [suite3-polyglot-core-flash-guards-20261227/summary.md](suite3-polyglot-core-flash-guards-20261227/summary.md) · [suite3-tbench-core-flash-guards-20261227/summary.md](suite3-tbench-core-flash-guards-20261227/summary.md) · [suite3-cleanroom-full-flash-guards-20261227/summary.md](suite3-cleanroom-full-flash-guards-20261227/summary.md) · [suite3-githistory-full-flash-guards-20261227/summary.md](suite3-githistory-full-flash-guards-20261227/summary.md)
- 참고 1차본(수정 전): [suite3-swebench-core-flash-guards-20261227/summary.md](suite3-swebench-core-flash-guards-20261227/summary.md) (`10/18` vs `10/18`, 평균 시간 `-24.1%`)

---

## 4. GPT-6.3 프론티어 웨이브 완주 결과 (`Suite 1` · `Suite 2` · `Suite 3` · `Suite 4`) 및 포렌식 원인 분석

### 4-1. `Suite 1`: `explore` 협업 5군 `SWE-bench quick` (`20/20` 완주, [summary.md](suite1-swebench-quick-openai-go-20261227/summary.md))

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 | **Cost-of-Pass** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `build-direct` (`GPT-6.3`) | **4/4 (100.0%)** | `\$0.3233` | **`\$0.3127`** | `93.3s` | `0.0%` | `19,066` tok |
| `build-soft-hint` | **4/4 (100.0%)** | `\$0.2921` | `\$0.3116` | `90.2s` | `0.0%` | `19,105` tok |
| `build-hard-brake` | **4/4 (100.0%)** | `\$0.3501` | `\$0.3561` | **`89.7s`** | `20.3%` | `21,485` tok |
| `plan-explore-off` | **4/4 (100.0%)** | `\$0.7127` | `\$0.8247` | `400.9s` | `46.8%` | `19,408` tok |
| `plan-explore-on` *(버그 수정 전)* | 2/4 (50.0%) | `\$0.8598` | `\$1.8849` | `361.7s` | `55.5%` | `22,608` tok |

- **SQLite 원문(`session_part`) 포렌식 원인 규명 (`explore`는 100% 정확했다!):**
  - `sympy-19783`(`\$0.0087`)·`psf__requests-2931`(`\$0.0110`) 모두 `explore`는 핵심 파일(`operator.py:308-313`, `models.py:84/388/447`)을 빠짐없이 찾아줬습니다.
  - **실제 실패 원인 3건:** ① `plan`이 티켓 필드를 확인하려고 `~/.config/opencode/scripts/delegation_gate.py` 등을 조회한 호출이 `plan-guard`의 `maxSearchSteps=3` 카운터에 합산돼 대상 코드 `grep`이 1회 만에 차단·15회 쪼개 읽기로 팽창(`8–10`스텝 → `17–21`스텝), ② `sympy-19783`에서 `plan`이 이슈 예시(`Dagger * I`)만 보고 반대 방향(`I * Dagger`)을 누락, ③ `psf__requests-2931`은 코드 수정이 100% 정답이었으나 `integrate-wave` 후 삭제된 worktree에 묶인 `worker1` `sessionID`를 재호출해 35스텝 루프 + `600s` 타임아웃으로 `land` 직전 종료(`changed_files: []`).
- **400파일 `Git-History` Flash 대조 (`10/10`, [summary.md](suite1-githistory-400file-vercel-20261227/summary.md)):** `build-direct` `2/2` (`\$0.0196`, `120.2s`), `build-soft-hint` `2/2` (`\$0.0179`, 위임 0회), `build-hard-brake` `2/2` (`\$0.0274`, **`100.9s`**, `-16.0%` 단축), `plan-explore-off` `2/2` (`\$0.1215`), `plan-explore-on` `1/2` (`\$0.3207`; T2에선 `-34.4%` 단축).

### 4-2. `Suite 2`: `Evaluator 2×2` (`SWE-bench` 난제 2과제 · 8셀, [summary.md](suite2-swebench-hard-openai-vercel-20261227/summary.md))

| 셀 (설계 리뷰 · 구현 리뷰) | 통과율 | 누적 비용 | **Cost-of-Pass** | 비고 |
| :--- | ---: | ---: | ---: | :--- |
| `[0,0]` 무검수 | **2/2 (100.0%)** | `\$1.2076` | **`\$0.6038`** | 단독 Flash `0/7` 난제 `matplotlib-14623` 첫 시도 돌파 |
| `[0,1]` 구현 리뷰만 | **2/2 (100.0%)** | `\$1.5643` | `\$0.7821` | 한계 비용 `+\$0.1783` |
| `[1,0]` 설계 리뷰만 | **2/2 (100.0%)** | `\$1.7226` | `\$0.8613` | `pre_eval=PASS` 확인 |
| `[1,1]` 양쪽 리뷰 *(타임아웃 수정 전)* | 1/2 (50.0%) | `\$2.2076` | `\$2.2076` | `matplotlib-14623` `pre_eval=PASS` 후 `600s` 타임아웃으로 `land` 전 강제 종료 |

### 4-3. `Suite 3` `Polyglot quick` (`24/24` 완주, [summary.md](suite3-polyglot-quick-openai-go-20261227/summary.md)) & `Suite 4` `SWE-bench quick` E2E 리더보드 (`12/12`, [summary.md](suite4-swebench-quick-openai-vercel-20261227/summary.md))

- **`Polyglot quick` (`24/24 = 100%`):** `vanilla-flash` `\$0.0023` (`19.0s`), `thin-flash-guards` `\$0.0046` (**`16.9s`**), `orchestrator-flash-only` `\$0.7011`, `orchestrator-with-escalation` `\$0.7753`.
- **`SWE-bench quick` E2E 리더보드 (`12/12`):** `vanilla-frontier` (`GPT-6.3`) **`4/4 (100%)` · `\$0.2040` (`57.5s`)**, `vanilla-flash` `3/4 (75%)` · **`\$0.0304`** (`requests-2931` 실패), `thin-harness-2track` `3/4 (75%)` · `\$0.2159` (**Tier 1 3과제는 `3/3` 총 `\$0.0838`로 `GPT-6.3` `\$0.6379` 대비 `-86.9%` 절감 + `requests-2931` 통과**; Tier 2 2파일 `sympy-19783`만 파이프라인 승격 시 `operator.py` 누락 → 2파일 이슈까지는 경량 `build` 트랙 유지 권고).

---

## 5. 하네스 결함 수정 후 Before vs After 재검증 (`dotfiles 16cf738` · 2026-12-28)

포렌식에서 확인된 4건(`plan-guard` 하네스 메타 경로 오차단·위임 후 검색 상한, `plan` 프롬프트 티켓 스키마 내재화·대칭 연산 규칙, `worktree-subagent` 삭제 worktree 재호출 차단, 멀티단계 `orchestrator` 타임아웃 상향 및 `pipeline.py` `plan_revise` 상태 파일 glob 수정)을 반영한 뒤, 수정 전 실패했던 3개 케이스를 동일 모델(`openai-vercel`, `GPT-6.3-astra#medium` + `Vercel DeepSeek v4.1 Flash`)로 대조 재검증했습니다.

| 스위트 · 과제 (Arm) | 수정 전 (Before) | 수정 후 (After) | 변화 및 검증 포인트 |
| :--- | :--- | :--- | :--- |
| **`Suite 1` `psf__requests-2931`** (`plan-explore-on`) | `FAIL` (`721.3s` 타임아웃 · `plan` 21스텝 · 삭제 worktree 35스텝 루프) | **`PASS`** (`376.3s` · \$0.5545 · `plan` **7스텝** `67.2s` · 오프로딩 `68.0%`) | `FAIL → PASS`, 시간 **`-47.8%`**, `plan-explore-off` (\$0.7111 / `380.7s`) 대비 **비용 `-22.0%` 절감** |
| **`Suite 1` `sympy__sympy-19783`** (`plan-explore-on`) | `FAIL` (`337.9s` · \$0.6797 · `plan` 17스텝 · `I * Dagger` 누락) | **`PASS`** (`232.2s` · \$0.5714 · `plan` **7스텝** `69.8s` · 오프로딩 `60.9%`) | `FAIL → PASS`, 비용 **`-15.9%`**, 시간 **`-31.3%`**, 양방향(`dagger.py`+`operator.py`) 동시 반영 |
| **`Suite 2` `matplotlib__matplotlib-14623`** (`run-plan-eval-on`) | `FAIL` (`895.8s` / `orch` `600s` 타임아웃 · `pre_eval=PASS → post=FAIL`) | **`PASS`** (`701.4s` · \$1.2196 · `orch` `417.8s` · `1/1 F2P` + `400/400 P2P`) | `[1,1]` `FAIL → PASS`, 시간 **`-21.7%`**, 타임아웃·오차단·삭제 worktree 루프 **0회** |

- **SQLite(`session_part`) 3과제 전수 확인:** `plan-guard` 오차단 **0회**, `plan-check` **1회 원샷 통과(3/3)**, 삭제 worktree 재호출 **0회**.
- **부수적 프레임워크 결함 발견 및 해결:** `Suite 2` 1차 재실행([summary.md](rebench-suite2-eval-on-postfix-20261228/summary.md))에서는 `plan_eval` (`gpt-6.2-sol`)이 로그축 비양수 대체 전 방향 판별 오류를 구현 전에 정확히 잡아 `--verdict fail`을 기록했으나, [pipeline.py](../core/pipeline.py)가 `delegation_gate.py`의 실제 상태 경로(`repos/*/features/*.json`) 대신 `state.json`을 조회해 `plan_revise`가 미실행됐음을 포착·수정했습니다(단위 테스트 `16/16 OK`). 수정 후 재실행([summary.md](rebench-suite2-eval-on-revise-fix-20261228/summary.md))에서는 `[1,1]` `400/400` 클린 `PASS`로 완주했습니다.
- 원장: [rebench-suite1-explore-on-postfix-20261228/summary.md](rebench-suite1-explore-on-postfix-20261228/summary.md) · [rebench-suite2-eval-on-postfix-20261228/summary.md](rebench-suite2-eval-on-postfix-20261228/summary.md) · [rebench-suite2-eval-on-revise-fix-20261228/summary.md](rebench-suite2-eval-on-revise-fix-20261228/summary.md)

### 5-1. 현업 시니어 리뷰어 기준 & `Review Scope` 도입 후 추가 검증 (`dotfiles ba40255`)

전 생태계 `evaluator`를 현업 시니어 리뷰어 기준(`Major` = 재현 가능 결함·누락·체급 내 보안, 극단 가정은 `Minor`/`PASS` 유지, 두더지 잡기 금지)으로 개편한 뒤, 가장 까다로운 `[1,1]`(설계+구현 양쪽 리뷰) 2과제를 병렬 검증했습니다.

| 데이터셋 · 과제 (`run-plan-eval-on`) | 결과 (`F2P`/`P2P` 또는 숨김 테스트) | 총 비용 / 세션 / 오프로딩 | `plan_eval` · `final_eval` 동작 확인 |
| :--- | :--- | ---: | :--- |
| **`swebench` `matplotlib__matplotlib-14623`** | **`PASS`** (`1/1 F2P` + `400/400 P2P`) | \$1.1909 / `6`세션 / `62.0%` | 직전(`16cf738`) 대비 `plan_eval` 비용 **`-25.3%`**(\$0.2708→\$0.2024)·피크 **`-20.4%`**(`44.9k→35.8k`)·세션 **`9→6`** 절감; 미재현 `Inf` 우려는 `PASS` 유지 |
| **`git_history` `large-plugin-dir-packaging`** (`dotfiles` 400파일 · 11파일) | **`PASS`** (`10`+`6`+`5` 숨김 테스트 전원 통과) | \$1.5968 / `12`세션 / `54.6%` | OS·동시성 극단 트집 **0건**; `plan_eval`이 실제 검증 누락 1건만 짚어 `plan_revise`(`68.5s`) 1회 보완, `final_eval`은 1회 만에 `PASS`(미설치 `v2.5`만 `MANUAL` 분리) |

- 원장: [rebench-suite2-swebench-review-scope-20261228/summary.md](rebench-suite2-swebench-review-scope-20261228/summary.md) · [rebench-suite2-githistory-review-scope-20261228/summary.md](rebench-suite2-githistory-review-scope-20261228/summary.md)

---

## 6. Antigravity 네이티브 Gemini 4단 사다리 단독 6과제 대조 (`Neon XHigh/Low` · `Hydrogen Low` · `Helium Low`, 2026-12-28)

구독 전용(외부 종량제 미사용) 기준선으로 격리된 Antigravity 네이티브 단독 에이전트(웹·하위 위임 차단)를 **`Gemini 4 Neon (XHigh)`**([summary.md](baseline-antigravity-neon-6tasks-20261228/summary.md)), **`Gemini 4 Neon (Low)`**([summary.md](baseline-antigravity-neon-low-6tasks-20261228/summary.md)), **`Gemini 4 Hydrogen (Low)`**([summary.md](baseline-antigravity-hydrogen-low-6tasks-20261228/summary.md)), **`Gemini Helium (Low)`**([summary.md](baseline-antigravity-helium-low-6tasks-20261228/summary.md)) 4개 구성으로 동일 6과제(`SWE-bench quick` 4 + `matplotlib-14623` + `large-plugin-dir-packaging`)에 대칭 실행해 공식 채점기로 채점했습니다.

| 기준선 (6과제 합계) | 통과율 | **총 비용 (`CoP`)** | 일상 5과제 | `matplotlib` 단건 | **총 토큰** | **총 시간** |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| **`Gemini 4 Neon (XHigh)` 단독** | `6/6 (100%)` | \$16.3521 (\$2.7254) | \$12.5228 | \$3.8293 (`1,029s`) | `32.57M` | `72.4분` (`4,342s`) |
| **`Gemini 4 Neon (Low)` 단독** | `6/6 (100%)` | \$1.9220 (\$0.3203) | \$1.5281 | \$0.3939 (`135s`) | `2.47M` | `10.1분` (`605s`) |
| **`Gemini 4 Hydrogen (Low)` 단독** | `5/6 (83.3%)` | \$0.7028 (\$0.1406) | \$0.5759 *(4/5)* | \$0.1269 (`37s`) | `1.72M` | `3.4분` (`206s`) |
| **`Gemini Helium (Low)` 단독** | **`6/6 (100%)`** | **\$0.7399 (\$0.1233)** | \$0.6198 | **\$0.1201 (`35s`)** | **`1.85M`** | **`3.4분` (`205s`)** |
| **우리 OpenCode `Thin Harness` (2-Track)** | **`6/6 (100%)`** | \$0.9880 *(보수적 \$1.5099)* | **\$0.1441** | \$0.8439 (`292s`, `GPT-6.3`+검수) | — | `23.0분` |

- **핵심 시사점:**
  1. **Reasoning Tax 실증 (`Neon XHigh → Low`):** 동일 모델에서 추론 강도만 `XHigh → Low`로 낮춰도 `6/6 (100%)`을 유지한 채 비용 **`-88.2%` (`8.5배`)** · 토큰 **`-92.4%`** · 시간 **`7.2배`** 가 줄어듭니다.
  2. **단독 모델 파레토 챔피언 = `Gemini Helium (Low)`:** API 단가가 절반(`$1.50/$7.50/$0.075`)인 경량 모델군에서 전작 `Hydrogen (Low)`는 `psf__requests-2931` 1건 회귀(`83/84 P2P`, `5/6`)로 품질 경계가 드러난 반면, 후속작 **`Helium (Low)`** 는 같은 단가·시간(`3.4분`)에 **`6/6 (100%)` · \$0.7399 (`CoP \$0.1233`)** 로 완주해 `Neon (XHigh)` 대비 **비용 `-95.5%` (`22.1배`) · 속도 `21.2배`**, `Neon (Low)` 대비도 **비용 `-61.5%` (`2.6배`) · 속도 `3.0배`** 를 달성했습니다.
  3. **2-Track vs `Helium (Low)` 정직한 분해 & 차세대 하이브리드 함의:** 일상 5과제는 `DeepSeek Flash` Track 1(**\$0.1441**)이 `Helium (Low)`(\$0.6198)보다 여전히 **`4.3배` (`-76.8%`) 저렴**합니다. 반면 6과제 총합에서 2-Track(\$0.9880)이 `Helium (Low)`(\$0.7399)보다 `+33.5%` 비싸진 이유는 난제 `matplotlib` 단건 1개에 고단가 `GPT-6.3-astra`(`$8/$40` + 교차 검수 = \$0.8439, 전체의 `85.4%`)를 곧바로 태웠기 때문입니다. 일상 80%는 `DeepSeek Flash` Track 1(\$0.1441), 난제 1차 에스컬레이션은 `Helium (Low)`(\$0.1201)급 중저가 모델로 잇고 고위험 변경만 상위 프론티어 교차 검수를 붙이는 다단 라우팅 시 이론적 6과제 합계는 **\$0.2642**(`Helium Low` 단독 대비 `-64.3%`, `Neon XHigh` 대비 `-98.4%`)까지 압축됩니다. *(추론 강도 및 런타임 차이가 함께 반영된 실전 체감 대조입니다.)*

---

## 7. 고난도 3대 벤치마크 6구성 102트라이얼 검증 — `Helium` 파레토 지배와 `Neon` 과잉 사고 페널티 (2026-12-28)

6과제 대조(`6/6` 동률)가 `<15 min`–`1 hour`급 과제에 의한 **천장 효과(Ceiling Effect)** 였음을 검증하고 체급 × 추론 강도(`Low`/`Medium`/`High`/`XHigh`) 전체 파레토 곡선을 확인하기 위해, **3대 고난도 벤치마크 × 유효 17과제 × 6구성(`Helium Low/Med/High` · `Neon Low/Med/XHigh`) = 유효 102트라이얼(업스트림 404 포함 누적 105트라이얼)** 을 구독 전용으로 대칭 실행해 공식 Docker/Harbor 채점기로 채점했습니다(상세 원장: [HARD_BENCHMARKS_LADDER_20261228.md](HARD_BENCHMARKS_LADDER_20261228.md)).

| 구성 (모델 · 추론 강도) | `SWE-Ext (6)`<br>모호한 이슈 | `Pro HARD-51 (6)`<br>명확 스펙 | `TB Hard V5 (5)`*<br>라이브 실행 | **명확/검증 11과제**<br>(`Pro + TB`) | **유효 17과제 합계**<br>(`CoP` · 토큰 · 시간) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`Helium (Low)`** | `0/6` · \$0.85 | `3/6` · \$0.97 | `4/5` · \$0.65 | `7/11` · \$1.61 (`CoP \$0.23`) | `7/17 (41.2%)` · \$2.47 (`CoP \$0.35`, `13.6분`) |
| **`Helium (Medium)`** | `0/6` · \$3.07 | `5/6` · \$2.25 | **`5/5`** · \$1.02 | **`10/11` · \$3.27 (`CoP \$0.33`)** | `10/17 (58.8%)` · \$6.34 (`CoP \$0.63`, `36.8분`) |
| **`Helium (High)`** | `0/6` · \$5.93 | **`6/6 (100%)`** · \$4.93 | **`5/5`** · \$1.84 | **`11/11 (100%)` · \$6.77 (`CoP \$0.62`)** | `11/17 (64.7%)` · \$12.70 (`CoP \$1.15`, `69.8분`) |
| **`Neon (Low)`** | **`2/6`** · \$3.65 | `5/6` · \$3.45 | **`5/5`** · \$1.31 | `10/11` · \$4.76 (`CoP \$0.48`) | **`12/17 (70.6%)` · \$8.40 (`CoP \$0.70`, `43.0분`)** |
| `Neon (Medium)` | `0/6` · \$9.30 | `5/6` · \$7.73 | `4/5†` · \$1.61 | `9/11†` · \$9.34 (`CoP \$1.04`) | `9/17† (52.9%)` · \$18.64 (`CoP \$2.07`, `91.8분`) |
| `Neon (XHigh)` | `0/6` · \$32.38 | **`6/6 (100%)`** · \$22.46 | **`5/5`** · \$5.17 | `11/11 (100%)` · \$27.63 (`CoP \$2.51`) | `11/17 (64.7%)` · \$60.02 (`CoP \$5.46`, `261.7분`) |

*\*주: `Terminal-Bench` `make-mips-interpreter`는 업스트림 `Dockerfile`의 `doom1.wad` 404 링크 부패로 1차 3구성에서 오라클 불가 확인 후 유효 5과제 기준으로 대조했습니다. †`Neon (Medium)`의 `feal-differential-cryptanalysis`는 Gemini 안전 필터 오탐(2회 연속, 토큰 `0`)으로 차단됐으며 실행 가능 4과제는 `4/4` 통과했습니다.*

- **핵심 결론:**
  1. **명확 스펙·라이브 검증 11과제에서는 `Helium`이 `Neon` 전 구간을 파레토 지배:** **`Helium (Medium)`(`10/11`, \$3.27)** 은 `Neon (Low)`(`10/11`, \$4.76)보다 **`-31.3%` 저렴**, **`Helium (High)`(`11/11 = 100%`, \$6.77, `37.7분`)** 은 `Neon (XHigh)`(`11/11`, \$27.63, `129.6분`)와 같은 만점을 **`4.1배` 저비용 · `3.4배` 고속**으로 달성했습니다.
  2. **모호한 레거시 이슈(`Extreme Hard`)는 `Neon (Low)` 단독 돌파 + `Medium/XHigh` 과잉 사고 재현:** `Helium`은 `High`까지 올려도 `0/6`이었고, `Neon`도 `Low`만 `2/6`(\$3.65)을 통과한 반면 `Medium`(\$9.30)과 `XHigh`(\$32.38) 모두 `cfamily.py`·`diadefslib.py` 과잉 개입으로 `0/6` 추락했습니다.
  3. **최적 실전 라우팅:** 전체 17과제 최고 효율 1위는 **`Neon (Low)`(`12/17 = 70.6%`, \$8.40)** 이며, `/grill → /spec`으로 명세를 좁힌 뒤 구현 단계에는 **`Helium (Medium)` 기본 → 최후 난제만 `Helium (High)`** 를 투입하고, **`Neon (Medium)`·`Neon (XHigh)`** 는 피하는 것이 102트라이얼 실측 최적선입니다.
  4. **우리 `OpenCode Thin Harness` 고난도 12과제 + **순수 `DeepSeek v4.1 Flash#high` 네이티브 단독(`vanilla-flash`) 11과제 대조군** 정면 검증:**
     - **결정적 반전 — 순수 `DeepSeek v4.1 Flash#high` 단독(`vanilla-flash`, No-Harness)이 `Pro HARD-51` `6/6 (100%)`(\$0.2846, `33.6분`) + `TB Hard V5` `4/5 (80%)`(\$0.1042, `22.5분`) = `10/11 (90.9%)`(\$0.3888, `CoP \$0.0389`)을 원샷 돌파**([Pro 원장](hard-swebench-pro-deepseek-flash-native-6tasks-20261228/results.json), [TB 원장](hard-tbench-deepseek-flash-native-5tasks-20261228/results.json))! `Helium Low`(`7/11`, \$1.61)를 통과율·비용 양면에서 압도했고, `Helium Medium`(`10/11`, \$3.27)과 동률을 **`8.4배` 저렴**하게, `Helium High`(\$4.93)·`Neon XHigh`(\$22.46)와 같은 `Pro 6/6`을 각각 **`17.3배` · `79.0배` 저렴**하게 달성했습니다(`TB` 유일 실패 `polyglot-rust-c`도 `main`/`cmain` 임시 바이너리 미정리 실수).
     - **`SWE-bench Pro HARD-51` Thin Harness 대조 ([원장](hard-swebench-pro-hybrid-gpt-neon-6tasks-20261228/results.json)):** `GPT-6.3#medium` 조율 + `DeepSeek Flash` 워커는 `Pre-Eval [0,0]` `6/6`(\$8.30) · `Post-Eval [0,1]` `6/6`(\$12.24, `regressed=0`)을 기록했으나, No-Harness `DeepSeek Flash` 단독(\$0.2846)과 나란히 놓고 보니 **명확한 스펙에서는 `+0%p` 리프트에 `29.2배`–`43.0배`의 순수 Harness Tax가 발생**함이 입증됐습니다. 즉 스펙이 확정된 구현은 21파일 규모라도 `DeepSeek Flash` 단독 `build`(+ 경량 가드)로 직행하고, 멀티 에이전트 파이프라인은 `matplotlib-14623`(Flash `0/7` → 하네스 `100%`)처럼 단독 모델이 실패하는 난제·고위험 변경에만 에스컬레이션해야 합니다.
     - **`SWE-bench Verified Extreme Hard` (모호한 원시 이슈 · 무실행 · [원장](hard-swebench-hybrid-gpt-neon-6tasks-20261228/results.json)):** 동일 하네스 + `Gemini Neon (High)` 정적 검수 투입 결과 `Pre [0,0]` `0/6`(\$5.06) → `Post [0,1]` `0/6`(\$19.16, 정적 `Neon` 검수 \$12.08 = `63.0%`, `rescued=0`). 이는 OpenAI 2026.02 공식 감사(`59.4%` 결함 · `pylint-4551` 비명시 `get_annotation` 강제)와 일치하는 벤치마크·무실행 환경 결함으로 상세 분석을 [05-coding-benchmark-flaws-and-audit-2026.md](../../docs/research/05-coding-benchmark-flaws-and-audit-2026.md)에 정리했습니다. 추가로 `pylint-4551`에서 `orchestrator`만 `GPT-6.2-sol#medium`으로 낮추자 `Stage 1B`가 \$0.2051로 `2–4배` 절감됐습니다.
