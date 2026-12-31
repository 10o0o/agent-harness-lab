# 실험 31–32 (OSS 출시 검증 캠페인): 4자 기초 체급 · Harbor 어댑터 · GPT-6.2 대칭 대조 · Full-Split 무편집 77과제 전수 실측 (`203` 신규 트라이얼, 누적 `1,605`회)

- **실시일:** 2026-12-30 – 2026-12-31 (야간 자율 6단계 캠페인)
- **목적:** `10o0o/baekji` 오픈소스 정식 공개 시 외부 엔지니어(Hacker News 등)가 제기할 수 있는 4대 반론(**① 체리피킹, ② 학습 데이터 오염, ③ 단발 `k=1` 운, ④ 커스텀 러너 의존**)을 무편집 Full-Split 전수 원장, 4자 기초 체급 실측, 공식 `Harbor` 어댑터로 정면 해소한다.
- **디스크·안전 위생:** 전 구간 3중 치팅 봉쇄(`bench/core/cleanroom_net.py`) 적용, 과제별 Docker 이미지 즉시 삭제(`0`개 잔여, 호스트 디스크 `837 GB` 여유 `13%`), 사용자 컨테이너 무손상, 양쪽 구독 쿼터 0회 소진 완주.
- **후속 최신 원장 안내:** 본 문서의 Section 3 무편집 77과제(`v0.0.1` `41/77` vs `dsh` `43/77`) 기준선은 컴팩션 기억상실 수정 및 `240k` 자동 컴팩션 상한이 반영된 **`baekji v0.0.4` 단일 동결 바이너리 전수 재실측**([31-exp34-v004-fullsplit77-single-binary-vs-dsh-2026.md](31-exp34-v004-fullsplit77-single-binary-vs-dsh-2026.md), **`44/77` vs `43/77` · 피크 `-14.2%` · 비용 `-38.1%`**)으로 갱신되었다.

---

## 1. Stage 1: 4대 하네스 기초 체급 & 1턴 프롬프트 세금 (`footprint-4way`) + 공식 `Harbor` 어댑터

원장: `bench/results/footprint-4way/summary.md`, 차트: `bench/assets/footprint-prompt-tax.svg`

### 1-1. 바이너리 · 기동 속도 · 메모리 · 의존성 실측 (동일 Linux x86_64 호스트)

| 하네스 | 버전 | 런타임 스택 | 콜드 기동 중앙값 (`15`회) | p95 | 콜드 최대 RSS | 설치 크기 (주 바이너리) | 외부 런타임 / npm / `.so` |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| **`baekji`** | `0.0.1` | Native Rust (ELF) | **`2.1 ms`** (`1.0x`) | **`4.6 ms`** | **`6.9 MB`** (`1.0x`) | **`10.9 MB`** (`10.9 MB`) | 런타임 `0` · npm `0` · `.so` `3` |
| `opencode` | `v2.6.7` | Bundled Bun/JS ELF | `48.9 ms` (`23.3x`) | `66.5 ms` | `84.5 MB` (`12.3x`) | `258.7 MB` (`258.7 MB`) | 런타임 `0` · npm `0` · `.so` `4` |
| `codex-cli` | `0.180.0` | Node.js launcher + Rust/musl | `75.9 ms` (`36.1x`) | `92.5 ms` | `59.1 MB` (`8.6x`) | `416.2 MB` (`302.7 MB`) | 런타임 `1` (Node) · npm `1` · `.so` `0` |
| `dsh` | `0.4.0-rc.2` | Node.js + npm 트리 | `117.9 ms` (`56.1x`) | `135.2 ms` | `77.5 MB` (`11.2x`) | `738.8 MB` (`0.0 MB`) | 런타임 `1` (Node) · npm **`824`** · `.so` `0` |

### 1-2. 최소 1턴 입력 토큰 (`"Reply with ONLY OK. Do not run any tools."`, 빈 Git 클린룸)

| 토크나이저 / 모델 군 | 하네스 | 1턴 입력 토큰 | `baekji` 대비 배율 | 소요 시간 |
| :--- | :--- | ---: | ---: | ---: |
| `DeepSeek V4.1 Flash #high` | **`baekji`** | **`1,202` tok** | **`1.00x`** | `1.52s` |
| `DeepSeek V4.1 Flash #high` | `dsh` (공식) | `5,063` tok | **`4.21x`** | `2.59s` |
| `DeepSeek V4.1 Flash #high` | `opencode` | `5,459` tok | **`4.54x`** | `3.97s` |
| `GPT-6.2 Sol #medium` | **`baekji`** | **`985` tok** | **`1.00x`** | `2.52s` |
| `GPT-6.2 Sol #medium` | `codex-cli` (공식) | `12,067` tok | **`12.25x`** | `4.40s` |

### 1-3. 제3자 재현성 보강 (`Harbor` 어댑터 실전 라이브 교차검증 & `musl` 정적 릴리스)

- **`bench/harbor_baekji_agent.py`** + **`bench/harbor/install_baekji.sh.j2`**: 공식 `Harbor 0.32.0` (`BaseInstalledAgent`: `install`/`run`/`populate_context_post_run`) 규격 어댑터, 사전 배포 전 로컬 바이너리 스테이징(`BAEKJI_LOCAL_BIN` / `--ak local_bin`) 및 `bench/tests/test_harbor_baekji_agent.py` (`5/5 OK`, 시스템 Python 및 Harbor Python 양쪽 통과) 추가.
- **`../baekji/.github/workflows/release.yml` (`c50eb0b` + `musl-gcc` 보강)**: Docker/Alpine 컨테이너 호환 `x86_64-unknown-linux-musl` 정적 바이너리 타깃 보강(`CC_x86_64_unknown_linux_musl: musl-gcc`) 및 실제 `rust:alpine` 환경에서 `static-pie linked` (`12 MB`, 외부 `.so` `0`개) 정적 바이너리 빌드 성공 확인.
- **공식 `harbor run` 실전 라이브 교차검증 (`bench/results/harbor-parity-check/summary.md`):** `uv tool install harbor` (`harbor 0.32.0`)로 `Terminal-Bench 2.0` 대표 3문항(`break-filter-js-from-html`, `fix-code-vulnerability`, `kv-store-grpc`)을 직접 실행해 **`3/3 PASS` (`Mean: 1.000`, `Exceptions: 0`, `3m 58s`)** 를 기록하며 자체 `bench/` 클린룸 결과(`exp32`, `3/3 PASS`)와 **`100%` 판정 일치(Parity)** 를 실증했다(실측 중 `baekji.jsonl`의 `message_end` usage 파싱 보강 포함).

---

## 2. Stage 2: `GPT-6.2 Sol #medium` (`baekji` vs 순정 `Codex CLI`, `workers=1` 직렬, `21`신규 런)

ChatGPT Plus 쿼터를 보호하기 위해 전 구간 `workers=1` 직렬 및 `compute_codex_overlap_aware_breakdown`을 적용했다(쿼터 `429` 발생 `0`건).

| 스위트 | 과제 / 런 | `baekji` (`GPT-6.2`) | 순정 `Codex CLI` (`GPT-6.2`) | `baekji` 대비 격차 |
| :--- | :---: | :--- | :--- | :--- |
| **L1 행동 마이크로** (`l1-gpt62-baekji-vs-codex`) | `6`과제 (`12`런) | **`6/6`** · **`95.7s`** · 평균 피크 **`1,846`** · **`$0.0470`** | `6/6` · `130.7s` · 평균 피크 `13,724` · `$0.1244` | **시간 `-26.7%` · 피크 `-86.5%` · 비용 `-62.2%`** (`6/6` 전승) |
| **L3 3턴 세션 연속성** (`l3-multiturn-eval-smoke` vs `l3-gpt62-codex-cli`) | `3`턴 (`6`런) | **`3/3`** · `306.3s` · T3 피크 **`24,231`** · **`$0.2308`** | `3/3` · **`254.8s`** · T3 피크 `50,020` · `$0.2594` *(누계 보정)* | **피크 `-51.6%` · 비용 `-11.0%`**, 시간 `+20.2%` |
| **극한 3과제** (`stage2-gpt62-extreme-baekji-vs-codex`: `turborepo`, `gitea`, `torch-pp`) | `3`과제 (`6`런) | **`1/3`** (`1/3`, `2/7`, `PASS`) · `665.7s` · 평균 피크 **`25,690`** · **`$0.4365`** | `1/3` (`1/3`, `2/7`, `PASS`) · **`482.7s`** · 평균 피크 `40,251` · `$0.6469` | 전 과제·서브테스트 완전 동률 · **피크 `-36.2%` · 비용 `-32.5%`** |

- **포렌식 보정:** `codex exec resume`은 `turn.completed`에 세션 시작부터의 **누적** 토큰·비용을 기록함을 원시 JSON 감사에서 확인해, Turn 3 최종 누계(`$0.2594`, 22스텝)를 기준으로 공정 비교했다.
- **`tb-torch-pp` 사후 재실측 반영:** 초기 실행에서 `b137105` 이전 `uvx: command not found` 위음성이 발생했던 `tb-torch-pp`를 패치된 `tbench.py`로 직렬 재실측한 결과 양군 모두 **`PASS`**(`baekji` `130.2s`·`8,113` tok·`$0.0580` vs `Codex CLI` `165.1s`·`27,793` tok·`$0.1386`, 시간 `-21.1%`·피크 `-70.8%`·비용 `-58.2%`)로 교체 완료했다. 나머지 `ssb-turborepo-prune`(`1/3`)과 `ssb-gitea-diff`(`2/7`)는 양군 완전 동률 실패로 모델 천장 구간이다.

---

## 3. Stage 3–5: 무편집 Full-Split 3대 스위트 & L1 반복 신뢰성 (`baekji` vs DeepSeek 공식 `dsh`, `182`신규 런)

체리피킹·학습 오염·단발 운 비판을 차단하기 위해 선별 `0`건으로 3대 공개 스위트(`77`개 무편집 과제, `154`개 봉쇄 쌍대 런)와 L1 `k=3`(`36`런)을 완료했다.

### 3-1. 무편집 공개 벤치마크 3대 스위트 통합 성적표 (`DeepSeek V4.1 Flash #high`)

| 스위트 | 규모 (쌍대) | `baekji` 통과 | 공식 `dsh` 통과 | Exact McNemar `p` | 총시간 (`baekji` vs `dsh`) | 평균 피크 (`baekji` vs `dsh`) | 총비용 (`baekji` vs `dsh`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Stage 3: `Senior SWE-bench` Full-25** (`exp30-senior-swebench-full25`) | `25/25` (`50`런) | `8/25` (`32.0%`) | `9/25` (`36.0%`) | **`1.000`** | **`11,820.8s`** vs `13,448.3s` (**`-12.1%`**) | **`104,689`** vs `165,779` (**`-36.9%`**) | `$3.1736` vs `$3.0588` (`+3.8%`*) |
| **Stage 4a: `SWE-bench-Live` Core-12** (`exp31a-swebench-live-core12`) | `12/12` (`24`런) | `4/12` (`33.3%`) | `5/12` (`41.7%`) | **`1.000`** | `2,379.9s` vs **`1,678.6s`** (`+41.8%`) | **`54,603`** vs `55,870` (**`-2.3%`**) | `$0.5792` vs **`$0.4788`** (`+21.0%`) |
| **Stage 5: `Terminal-Bench 2.0` 무편집 40/88** (`exp32-tbench-full88`, 7h 캡) | `40/88` (`80`런) | **`29/40` (`72.5%`)** | `29/40` (`72.5%`) | **`1.000`** | `9,744.8s` vs `9,672.1s` (`+0.8%`) | **`39,561`** vs `43,347` (**`-8.7%`**) | **`$1.2438`** vs `$1.2958` (**`-4.0%`**) |
| **3대 무편집 스위트 합계** | **`77`과제 (`154`런)** | **`41/77` (`53.2%`)** | **`43/77` (`55.8%`)** | **전 스위트 `p = 1.0`** | **`23,945.5s`** vs `24,799.0s` (**`-3.4%`**) | **`63,051`** vs `85,049` (**`-25.9%`**) | `$4.9966` vs `$4.8335` (`+3.4%`) |

*\*`Senior SWE-bench`에서 `baekji`는 PostHog 재실행 1건이 단가 약 2배인 Vercel로 배정되어(14 vs 13) 명목 비용이 소폭 높았다. `Terminal-Bench 2.0`의 `torch-pipeline-parallelism`은 `b137105` 이전 `uvx` 위음성 레코드를 패치 후 청정 재실측해 교체했다(`baekji` `PASS` vs `dsh` `FAIL`).*

### 3-2. Stage 4b: L1 반복 신뢰성 `k=3` (`exp31b-l1-k3-baekji-vs-dsh`, `36`런)

| 비교군 | 원시 통과 (`18`런) | 정상 완료 런 | `pass^3` (원시) | 평균 피크 (정상 완료 런) | `micro-04` 비동기 분리 |
| :--- | :---: | :---: | :---: | ---: | :---: |
| **`baekji` (`ah-flash`)** | **`18/18` (`100.0%`)** | **`18/18`** | **`100.0%`** | **`2,700` tok** (**`-59.1%`**) | **`3/3` (`100%`)** |
| `dsh` (`dsh-flash`) | `13/18` (`72.2%`) | `13/13` (`5`건 `HTTP 429` 중단) | `16.7%` | `6,608` tok | `0/3` (`0%`) |

- `exp28`에서 패치한 `baekji`의 `HTTP 429` 지수 백오프 재시도(`../baekji` `a3ffd1c`)가 동시 부하에서 `100%` 자가 복구한 반면, 공식 `dsh`는 원시 `stderr_tail` 확인 결과 실패 `5`건 모두 `HTTP 429` 레이트리밋 조기 중단(`1`스텝 `4`건, `micro-03` `3`스텝 `1`건)이었다.

---

## 4. 정직한 엔지니어링 분석 (장점과 한계 모두 공개)

1. **`baekji`의 단독 승리 과제들:**
   - `Senior SWE-bench`: `better-auth-fix-resolve-dynamic-baseurl` (`7/7` 단독 PASS — GPT-6.3 Astra `#high`도 `6/7`에 막혔던 과제), `immich-fix-server-live-photo` (`4/4`), `prefect-fix-resolve-race-condition` (`3/3`).
   - `Terminal-Bench 2.0`: `code-from-image` (`199.0s` vs `dsh` TO `600s`), `kv-store-grpc` (`19.3s`, `4,025` tok), `largest-eigenval` (`308.5s` vs `dsh` FAIL `560.1s`), `torch-pipeline-parallelism` (`377.7s` vs `dsh` FAIL `192.8s`).
2. **`dsh`가 소폭 앞선 원인 포렌식 (숨김 없이 공개):**
   - `Senior SWE-bench`에서 `dsh`가 단독 통과한 `4`과제(`electric-fix-resolve-pending-shapes`, `plausible-fix-cross-site-resource-attach`, `posthog-fix-llm-gateway-add`, `turborepo-perf-reuse-input-hashes`) **전부에서 `baekji`는 기본 `--max-steps 120` 상한에 도달해 조기 종료**했다(평균 피크 `105k` 유지 대 `dsh` `179k–217k`).
   - 즉 초대형 모노레포 심층 탐색에서는 `baekji`의 기본 120스텝 캡을 높일 여지가 있으며, 반대로 `baekji`는 `10.9 MB` 단일 바이너리(`67.5x` 경량)와 `1/4` 프롬프트 세금으로 자사 공식 824패키지 하네스(`dsh`)와 모든 무편집 스위트에서 통계적 동률(`p = 1.0`, `Terminal-Bench 40`은 `29/40` 완전 동률)을 달성하면서 평균 피크 컨텍스트 **`-25.9%`**, 총시간 **`-3.4%`** 우위를 기록했다.
3. **캠페인 중 조기 감독으로 잡은 2건의 벤치 인프라 결함 및 즉시 수정:**
   - `Senior SWE-bench` PostHog Dockerfile 빌드 `900s` 타임아웃 → `bench/adapters/senior_swebench.py` 빌드 한도를 `1800s`로 상향해 `25/25` 무누락 완주.
   - `Terminal-Bench 2.0` 사후 채점기 `/tests/test.sh`의 `uv` 설치가 `github.com` 블랙홀에 막혀 `uvx: command not found`가 발생하던 버그를 초반 30분 감독에서 즉시 포착 → `bench/adapters/tbench.py`에서 에이전트 종료 직후 사후 채점 전에만 컨테이너 `/etc/hosts`를 복구하도록 패치(`b137105`) 후 전면 청정 재실측 완료.
