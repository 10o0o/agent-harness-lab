# [EXP-34] `baekji v0.0.4` 단일 동결 바이너리 무편집 77과제 전수 재실측 vs 공식 `dsh` (`77` 신규 트라이얼, 누적 `1,694`회)

> **Eval Card 구성:** 본 보고서는 [EXPERIMENT_BRIEF.md](../templates/EXPERIMENT_BRIEF.md) (`Estimand` / `Estimator`)와 [BENCHMARK_REPORT.md](../templates/BENCHMARK_REPORT.md) (`Estimate` + 필수 실패 포렌식) 표준 규격을 따릅니다.

---

## 1. 메타데이터 및 실행 요약 (`Run Summary`)

| 항목 | 값 |
| :--- | :--- |
| **실험 ID / 일시** | `EXP-34` (`exp34a` · `exp34b` · `exp34c`, `2026-12-31`) |
| **최종 판정** | **`ADOPT`** (`baekji v0.0.4` 단일 동결 바이너리로 무편집 77과제 `44/77` 달성, 공식 `dsh` `43/77` 상회 · 피크 `-14.2%` · 비용 `-38.1%`) |
| **신규 트라이얼 / 누적** | `77` 신규 봉쇄 런 (기존 `dsh` 봉인 원장 `77`런과 1:1 쌍대 비교 = `154` 쌍대 런) · 저장소 누적 **`1,694`회** |
| **단일 동결 바이너리** | `baekji 0.0.4` (커밋 `9f4c1f8`, 네이티브 ELF + `x86_64-unknown-linux-musl` 정적 바이너리 동결, 실험 중 코드 수정 `0`건) |
| **원장 및 원시 트레이스** | `bench/results/exp34a-senior-swebench-full25-v004-vs-dsh/summary.md`, `bench/results/exp34b-swebench-live-core12-v004-vs-dsh/summary.md`, `bench/results/exp34c-tbench-prefix40-v004-vs-dsh/summary.md` |
| **디스크 · 치팅 위생** | 잔여 벤치 Docker 이미지 **`0`개** · 호스트 디스크 여유 `830 GB` (`14%`) · 미차단 치팅 `0`건 (`3중 치팅 봉쇄` 동일 적용) |

---

## 2. 배경 · 방법론적 의사결정 · `240k` 컴팩션 상한 근거 (`Estimand`)

### 2-1. 왜 `exp33` 부분 합산(Ratcheting)을 거부하고 `v0.0.4` 77과제 전수 재실측(Option B)을 택했는가?

직전 포렌식과 `exp33` 타깃 검증에서 `baekji v0.0.3`의 4대 코어 패치(컴팩션 전면 기억상실 수정, CLI `ModelCatalog` 컨텍스트 예산 주입, `bash` `wait: true` + `kernel_end_barrier` 1턴 복귀, `--max-steps 120 → 200` + 85% 수렴 넛지)는 기존 실패 `5`과제 중 `4`과제를 즉각 복구(`0/5 → 4/5`, `Senior SWE-bench` `3/3` 전원 통과)했다.

그럼에도 **`exp33`의 5건만 기존 `exp30`–`exp32` 본표에 부분 합산하는 방안은 방법론적으로 거부**하고, `baekji v0.0.4` 단일 동결 바이너리로 무편집 77과제 전수를 처음부터 다시 측정(Option B)했다. 이유는 세 가지다.

1. **사후 체리피킹(Ratcheting / One-Sided Upward Bias) 차단:** 실패 문항만 골라 재측정해 구 원장에 덮어쓰면, 패치로 인해 새로 풀린 문항(`FAIL → PASS`)만 반영되고 **같은 패치나 무작위 분산 때문에 기존에 맞던 문항이 틀리는 회귀(`PASS → FAIL`)는 전혀 관측되지 않는다.** 이는 공개 벤치마크에서 가장 흔한 통계적 편향(Ratcheting)이다.
2. **단일 바이너리 버전 일관성:** 구 원장(`baekji v0.0.1`)과 패치 바이너리(`v0.0.3`/`v0.0.4`)를 한 표에 섞으면 제3자가 특정 릴리스 태그(`v0.0.4`)로 동일한 수치를 재현할 수 없다.
3. **1:1 프로바이더 단가·라우팅 통제:** `bench/archive/run_overnight_fullsplit.py`에 `--reuse-arms dsh --match-reused-provider --baekji-bin <frozen>` 옵션을 추가해, `dsh`의 기존 봉인 원장 `77`건만 그대로 유지하고 `baekji v0.0.4`는 이전 런을 단 `1`건도 섞지 않은 채 각 과제에서 `dsh`와 **동일한 `active_provider`**(`opencode-go` 37건 / `vercel` 40건), 동일한 3중 치팅 봉쇄, 동일한 타임아웃(`720s`/`600s`)으로 실행해 **오직 하네스(`baekji v0.0.4` vs `dsh 0.4.0-rc.2`)만 단일 독립 변인**으로 통제했다.

### 2-2. 왜 `1M` 컨텍스트 모델에서도 `auto_compact_cap_tokens = 240,000` 상한을 두었는가?

`exp33`에서 `opencode-go/deepseek-v4.1-flash`의 `1M` 컨텍스트 창을 CLI에 그대로 열었을 때, `plausible-fix-cross-site-resource-attach` 런이 `7/7 PASS`는 했지만 컨텍스트가 무압축으로 **`375,526` 토큰**까지 팽창하며 후반 턴 응답 시간이 **`22.0s–31.3s`**까지 치솟고 `llm_total`만 **`629.6s`**를 소모해 `720.0s` 타임아웃 턱걸이에 걸렸다. `baekji v0.0.4`는 `ContextConfig`에 하위 호환 설정 **`auto_compact_cap_tokens: 240_000`**(`0`이면 무제한 해제)과 `compact_now(24)`(원본 `Role::User` 프롬프트 원문 + 이전 요약 + 최근 24개 메시지 경계 정렬 보존)를 추가해 `min(budget - 24,576, budget * 90%, auto_compact_cap_tokens=240,000)` 공식으로 자동 컴팩션을 제어한다.

이 `240k` 상한은 자체 실측뿐 아니라 **4가지 엔지니어링·업계·학술 근거**에 바탕을 둔다.

1. **자체 실측 지연 및 `O(N^2)` 누적 과금 방어:** 에이전트 루프는 매 스텝 전체 히스토리를 재입력하므로 컨텍스트가 무제한 커지면 80–100스텝 궤적의 누적 입력 토큰이 `O(N^2)`로 증가하고, `exp33` `plausible` 실측처럼 `375.5k` 구간에서 턴당 지연이 `22.0s–31.3s`로 악화되어 타임아웃을 유발한다. 직관적으로 비유하면 **"방이 100평(`1M`)이어도 책상 위 파지가 240장(`240k`) 쌓이면 문제지 원문(최초 `Role::User` 프롬프트)과 최근 작업 노트 24장(`compact_now(24)`)만 남기고 정리해야 시험 시간(`720s`) 안에 푼다"**는 원리다.
2. **OpenAI 공식 `Codex CLI` 기준선과의 정밀 일치:** `openai/codex` (`codex-rs/protocol/src/openai_models.rs` 및 공식 `models_cache.json`)에서 `gpt-6.3-astra`·`gpt-6.2-sol`의 물리적 `max_context_window`는 `872,000` 토큰이지만, OpenAI 스스로 기본 `context_window`를 `272,000` 토큰(`effective_context_window_percent: 95`, API 장문 할증 경계선과 동일)으로 제한하며 `auto_compact_token_limit`(`90%`) 발동 구간이 정확히 **`232,560–244,800` 토큰**이다. `baekji`의 `240,000` 기본값은 이 공식 기준선 정중앙(오차 2% 이내)에 부합한다.
3. **장문 구조 추론 벤치마크 및 *Context Rot* 학술 근거:** `OpenAI-MRCR`, `GraphWalks BFS`, 그리고 Chroma Research (*"Context Rot: How Increasing Input Tokens Impacts LLM Performance"*, 2025)는 단순 키워드 검색(NIAH)과 달리 다중 홉 참조·그래프 추론과 실패 툴 로그(Distractors)가 누적되는 코딩 에이전트 환경에서는 **`128k–256k` 구간**을 기점으로 지시 준수율 저하·환각·지연이 급격히 커짐을 입증했다.
4. **타사 1티어 에이전트 실무 관행:** `Claude Code` 등 1티어 에이전트 역시 `1M` 컨텍스트 지원 모델에서도 실효 작업 기억은 **`160k–200k` 안팎**에서 자동 컴팩션하는 것을 표준으로 삼는다. `baekji`의 `min(budget - 24,576, budget * 90%, auto_compact_cap_tokens=240,000)` 공식은 대형 창(`272k`/`500k`/`1M`)에서는 `240k` 실효 상한을 지키고, 중·소형 창(`<=200k`)에서는 여유 예약 토큰(`24,576`) 기반 임계값을 유지해 모든 모델군을 안전하게 커버한다(필요 시 `auto_compact_cap_tokens: 0`으로 해제 가능).

---

## 3. 실험 통제 조건 (`Estimator`)

| 통제 항목 | 설정값 |
| :--- | :--- |
| **비교군** | `baekji v0.0.4` (동결 바이너리 `~/.cache/agent-harness-bench/frozen/baekji-v0.0.4`, 커밋 `9f4c1f8`) vs 공식 `@deepseek-ai/dsh 0.4.0-rc.2` (봉인 원장 `exp30`/`exp31a`/`exp32` 재사용) |
| **독립 변인** | End-to-End 코딩 에이전트 하네스 (`baekji v0.0.4` vs `dsh`) |
| **모델 · 추론 강도** | `DeepSeek V4.1 Flash #high` (양군 동일) |
| **데이터셋 · 표본** | 기존과 100% 동일한 무편집 `77`과제 (`Senior SWE-bench Full-25` + `SWE-bench-Live Core-12` + `Terminal-Bench 2.0 40/88`, 총 `154` 봉쇄 런) |
| **프로바이더 매칭** | `--reuse-arms dsh --match-reused-provider` (`73/77 = 94.8%` 정확 일치; `Senior SWE-bench 25/25` 및 `Terminal-Bench 40/40`은 `100.0%` 일치) |
| **격리 · 타임아웃 · 채점** | `bwrap` + `/etc/hosts` 블랙홀 + `GIT_ALLOW_PROTOCOL=file` + Docker `--network=none` · 타임아웃 `720s` (`SSB`/`Live`) / `600s` (`TB-2.0`) · 100% 결정론적 오라클 |
| **실행 병렬성** | 초기 2레인(`opencode-go` 37 / `vercel` 40) → 후반 리소스 여유 확인 후 6레인 분산(`24`스레드 · 가용 RAM `17 GiB`, 과제 중복 `0`건) |

---

## 4. 통합 성적표 (`Estimate` — Paired Tasks `77/77`)

> **부호 규약:** 모든 `Δ%`는 기준군(`dsh`) 대비 `baekji v0.0.4`의 변화율입니다(총시간·피크 컨텍스트·비용은 음수 `-`가 우수, 통과율은 양수 `+`가 우수).

| 스위트 / 분할 | 쌍대 과제 (런) | `baekji v0.0.4` 통과 | 공식 `dsh` 통과 | *(참고 `v0.0.1`)* | Exact McNemar `p` | 총시간 (`v0.0.4` vs `dsh`, Δ%) | 평균 피크 (`v0.0.4` vs `dsh`, Δ%) | 총비용 (`v0.0.4` vs `dsh`, Δ%) | 프로바이더 일치 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Senior SWE-bench` Full-25** | `25` (`50`) | **`11/25` (`44.0%`)** | `9/25` (`36.0%`) | `8/25` (`32.0%`) | `0.6250` | `15,305.7s` vs `13,448.3s` (`+13.8%`) | **`141,246`** vs `165,779` (**`-14.8%`**) | **`$1.8433`** vs `$3.0588` (**`-39.7%`**) | **`25/25` (`100%`)** |
| **`SWE-bench-Live` Core-12** | `12` (`24`) | **`6/12` (`50.0%`)** | `5/12` (`41.7%`) | `4/12` (`33.3%`) | `1.0000` | `1,945.3s` vs `1,678.6s` (`+15.9%`) | **`49,299`** vs `55,870` (**`-11.8%`**) | **`$0.2221`** vs `$0.4788` (**`-53.6%`**)* | `8/12` (`66.7%`)* |
| **`Terminal-Bench 2.0` 40/88** | `40` (`80`) | `27/40` (`67.5%`) | **`29/40` (`72.5%`)** | `29/40` (`72.5%`) | `0.7266` | `13,156.4s` vs `9,672.1s` (`+36.0%`) | **`37,457`** vs `43,347` (**`-13.6%`**) | **`$0.9287`** vs `$1.2958` (**`-28.3%`**) | **`40/40` (`100%`)** |
| **무편집 77과제 통합** | **`77` (`154`)** | **`44/77` (`57.1%`)** | **`43/77` (`55.8%`)** | `41/77` (`53.2%`) | **`1.0000`** | `30,407.5s` vs `24,799.0s` (`+22.6%`) | **`73,000`** vs `85,049` (**`-14.2%`**) | **`$2.9940`** vs `$4.8335` (**`-38.1%`**) | **`73/77` (`94.8%`)** |

*\*`SWE-bench-Live` 12과제 중 `openai__openai-agents-python-1619` 실행 시 Vercel AI Gateway 일시 전송 오류로 해당 레인의 잔여 `4`과제(`a2a-python-443`, `authlib-802`, `openai-agents-1619`, `mypy-19705`)가 `opencode-go`로 자동 폴백되었다(`baekji` Vercel `2`건 vs `dsh` `6`건). 프로바이더가 **`100.0%` 정확히 일치한 `65`과제(`Senior SWE-bench 25` + `Terminal-Bench 40`, 양군 모두 Vercel `34`건 vs `34`건)**만 분리 집계해도 `baekji v0.0.4` 총비용은 **`$2.7719`** vs `dsh` **`$4.3546` (`-36.3%`)**로 일관된 대폭 절감을 확인했다.*

### 4-1. `240k` 컴팩션 상한 실증 효과 (`v0.0.1` → `v0.0.3` → `v0.0.4`)

| 대형 모노레포 과제 (`Senior SWE-bench`) | `v0.0.1` (`exp30`, 기억상실 버그) | `v0.0.3` (`exp33`, 상한 없음) | `v0.0.4` (`exp34a`, `240k` 캡) | `dsh` (`exp30`) |
| :--- | :--- | :--- | :--- | :--- |
| `electric-fix-resolve-pending-shapes` | FAIL `1/3` (`120`st · `103.2k` · `$0.1023`) | PASS `3/3` (`71`st · `200.2k` · `$0.0924`) | **PASS `3/3`** (**`38`st · `421.3s` · `161.0k` · `$0.0623`**) | PASS `3/3` (`40`st · `441.5s` · `178.8k` · `$0.0677`) |
| `plausible-fix-cross-site-resource-attach` | FAIL `0/7` (`120`st · `100.5k` · `$0.1155`) | PASS `7/7` (`97`st · `375.5k` · `$0.1636`) | **PASS `7/7`** (`97`st · **`236.9k` (`-36.9%`) · `$0.1511`**) | PASS `7/7` (`90`st · `643.4s` · `214.5k` · `$0.1493`) |
| `posthog-fix-llm-gateway-add` | FAIL `2/8` (`120`st · `109.5k` · `$0.1993`) | *(미실측)* | **PASS `8/8`** (`74`st · **`204.1k` · `$0.0888`**) | PASS `8/8` (`44`st · `409.9s` · `205.7k` · `$0.0693`) |
| `turborepo-perf-reuse-input-hashes` | FAIL `3/4` (`120`st · `94.0k` · `$0.0807`) | PASS `4/4` (`90`st · `289.5k` · `$0.1266`) | **PASS `4/4`** (**`85`st · `236.9k` (`-18.2%`) · `$0.1031`**) | PASS `4/4` (`93`st · `720.0s` · `216.9k` · `$0.1326`) |

- `Senior SWE-bench` 전 25과제에서 `baekji v0.0.4` 최대 피크는 정확히 **`240,946` 토큰**으로 제어되었고(`plausible` `375.5k → 236.9k`, `turborepo-perf` `289.5k → 236.9k`), 과거 `dsh` 단독 승 `4`과제 전원을 **`4/4` (`100%`) 회복**했다.

---

## 5. 정직한 한계, 실패 포렌식 및 타당성 위협 (`Honest Limitations & Forensics`)

1. **`baekji v0.0.4` 단독 통과 (`7`건):**
   - `Senior SWE-bench` (`3`건): `better-auth-fix-resolve-dynamic-baseurl` (`7/7` vs `6/7`), `immich-fix-server-live-photo` (`4/4` vs `2/4`), `prefect-fix-resolve-race-condition` (`3/3` vs `2/3`, `$0.0367`로 기존 대비 비용 절반).
   - `SWE-bench-Live` (`1`건, `dsh` 단독 승 `0`건): `python__mypy-19705` (그리고 `exp31a`에서 유일하게 졌던 `openai__openai-agents-python-1601`도 `155.1s` · `$0.0144`로 `dsh`보다 빠르고 저렴하게 회복).
   - `Terminal-Bench 2.0` (`3`건): `kv-store-grpc` (`58.6s`, `$0.0036`), `largest-eigenval` (`133.7s`, `$0.0096`), `torch-pipeline-parallelism` (`551.9s`, `$0.0236`).
2. **`dsh` 단독 통과 (`6`건) 및 벽시계 시간(`+22.6%`) 증가 포렌식:**
   - `Senior SWE-bench` (`1`건): `paperless-ngx-perf-document-counts` (`baekji` `TO 0/1`, `721.9s`, `74`st, `135.0k`).
   - `Terminal-Bench 2.0` (`5`건): `build-cython-ext` (`TO 600s`), `caffe-cifar-10` (`TO 600s`, 다만 `wait: true`로 스텝 `60→24`·비용 `$0.0278→$0.0107` 대폭 축소), `compile-compcert` (`TO 600s`, 스텝 `79→34`·피크 `58.8k→16.1k`·비용 `$0.0297→$0.0081`), `dna-insert` (`FAIL`, `208.0s`), `gcode-to-text` (`TO 600s`, `182.2k`).
   - **벽시계 시간(`+22.6%`) 및 `TB-2.0` 타임아웃(`29/40 → 27/40`)의 원시 트레이스 3대 포렌식 원인:**
     1. **주간 Vercel AI Gateway 디코딩 속도 반감(약 `-50%` TPS 저하):** 원시 `trace.json` 전수 집계 결과, `opencode-go`는 야간과 주간의 추론 포함 디코딩 속도가 거의 일정(`exp32` `190.4` vs `exp34c` `186.1 tok/s`)했던 반면, **Vercel AI Gateway**는 야간(`exp31a+exp32` `n=27` 집계 **`140.1 tok/s`**, `exp32` `TB-2.0` `n=21` **`134.5 tok/s`**, `exp30+31a+32` `n=41` **`142.8 tok/s`**) 대비 주간 재측정(`exp34a+b+c` `n=36` 집계 **`70.4 tok/s`**, `exp34c` `TB-2.0` `n=21` **`69.4 tok/s`**)에서 평균 디코딩 속도가 절반으로 떨어졌다. 실제로 Vercel 레인에서 `600s` 타임아웃이 난 모든 문항은 도구 실행 시간(`< 80s`)이 아니라 **LLM 스트리밍 대기(`475s–553s`)**가 지배적이었다.
        - `build-cython-ext` (`dsh` 단독 승): 도구 `77.0s` vs **LLM 스트리밍 `519.5s`** (`64.0 tok/s`, `26,271` tok) → 직전 야간 `exp32`에서는 같은 Vercel 레인에서 **`169.8 tok/s`**로 **`235.6s` 만에 `PASS`**했던 문항이다.
        - `code-from-image`: 도구 `41.4s` vs **LLM 스트리밍 `553.2s`** (`63.2 tok/s`, `31,756` tok)
        - `dna-assembly`: 도구 `31.2s` vs **LLM 스트리밍 `537.1s`** (`71.9 tok/s`, `36,215` tok)
        - `filter-js-from-html`: 도구 `29.3s` vs **LLM 스트리밍 `522.8s`** (`64.8 tok/s`, `32,903` tok)
        - `gpt2-codegolf`: 도구 `51.4s` vs **LLM 스트리밍 `475.2s`** (`58.5 tok/s`, `26,826` tok)
     2. **`gcode-to-text`의 도구 범위 차이(비전 `read_image` vs 텍스트 전용 `read`):** 공식 `dsh`는 G-code를 PNG로 렌더링한 뒤 내장 비전 도구 **`read_image`를 5회 호출**해 텍스트를 직접 판독하고 **`107.3s` 만에 `PASS`**했다. 반면 `baekji v0.0.4`의 `read` 도구는 텍스트 전용이라 모델이 Python(`PIL`)으로 이미지를 ASCII 아트로 변환해 글자를 추론하느라 **LLM 추론에만 `586.3s`**(도구 실행 `9.3s`, 피크 `182.2k`)를 소모하고 `600.0s` 제한에 도달했다. *(후속 `baekji v0.0.5`에서는 4개 코어 도구 체계를 유지한 채 기존 `read`에 멀티모달 이미지 읽기를 추가했고, 봉인 본표에 미합산한 별도 스모크 검증 [exp35-multimodal-read-ablation](../../bench/results/exp35-multimodal-read-ablation/summary.md)에서 `gcode-to-text` `129.7s` `PASS` · `code-from-image` `23.4s` `PASS`를 확인했다.)*
     3. **`compile-compcert`의 컨테이너 `apt-get` 미러 병목 및 정상 완주 스텝 증가:** `compile-compcert`에서 `baekji v0.0.4`는 `wait: true`로 스텝(`79→34`)과 비용(`$0.0297→$0.0081`)을 크게 줄였고 LLM 대기 시간도 `73.7s`에 불과했으나, 컨테이너 내부 `apt-get update`·툴체인 미러 다운로드 및 완료 대기에만 **`465.7s`**(약 `450s`, 총 도구 시간 `507.3s`의 대부분)가 소요되며 `600.0s` 제한에 걸렸다. 아울러 `Senior SWE-bench`에서는 `v0.0.1` 당시 `st=120`에서 조기 종료하던 대형 과제들이 정상적으로 심층 수정·검증까지 완주(`+12.0%p` 상승)하면서 평균 실행 시간이 `+13.8%` 자연 증가했다.
   - **단일 동결 바이너리 원샷 봉인 원칙:** 위 타임아웃 원인(주간 Vercel TPS 반감, `apt-get` 미러 지연)이 외부 요인임이 트레이스로 명확히 입증되었더라도, **단 1문항의 부분 재측정(체리피킹/Ratcheting)도 섞지 않고 `baekji v0.0.4` 원샷 전수 결과(`44/77`) 그대로 공식 성적표로 봉인**한다.
3. **인프라 이슈 기록:**
   - `SWE-bench-Live` 4건의 Vercel → `opencode-go` 일시 폴백은 본문 주석 및 65과제 100% 일치 분리 집계(`-36.3%` 비용)로 투명하게 공개했다.
   - `tbench` 대용량 이미지(`hf-model-inference`, `gpt2-codegolf`, `caffe-cifar-10`, `install-windows-3.11`)가 6레인 경합 중 `docker build` 600초 제한에 걸려 이미지 사전 빌드 후 동일 조건으로 청정 실행·즉시 삭제를 마쳤다(에이전트 실행 및 채점 타임아웃은 `600s` 그대로 유지).
4. **다음 엔지니어링 과제:**
   - `Terminal-Bench`의 장시간 CPU 컴파일/학습 과제(`caffe-cifar-10`, `compile-compcert`, `build-cython-ext`)에서 모델이 여전히 초반 `apt` 경로 탐색이나 수동 검증 루프로 시간을 소모하는 구간을 저부하(`workers=1`) 조건으로 추가 점검할 가치가 있다.
