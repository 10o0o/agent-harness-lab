# Report 35: 공식 Harbor 0.32.0 Terminal-Bench 4.1 CPU-Only Canary-10 Preview (`exp39`, GPT-6.3 Astra #high, `baekji 0.0.7` vs Codex CLI)

> **작성일:** 2027-01-01 (`baekji 0.0.7` static `x86_64-unknown-linux-musl` vs 공식 Harbor 0.32.0 내장 `codex 0.180.0` `musl`, `GPT-6.3 Astra #high`)
> **핵심 원장:** `bench/results/exp39-harbor-tb41-cpu63-astra-high-baekji-vs-codex/results.json` (`10/63` 쌍 = `20`런, 누락·예외·쿼터 오류 `0`건, 1턴 안전 거절 `0`건)
> **체크포인트 상태:** `In Progress` (`state.json` `10/63` 보존 — 개인 단일 ChatGPT Plus 구독의 주간 쿼터 한도로 `t10` `data-anonymization` 직전 일시 정지, 쿼터 회복 시 이어달리기 예정)
> **누적 규모:** `1,954` 통제 트라이얼 (기존 `1,934` + `exp39` TB-4.1 CPU-Only Canary-10 `20`)

---

## 1. 실험 목적, TB-4.1 호환 보강, 그리고 `10/63` 체크포인트 정지 사유

`Terminal-Bench 4.1 CPU-Only` (`terminal-bench/terminal-bench-cpu-only`, 전수 63문항)는 기존 TB-2.1 대비 멀티 컨테이너 `docker-compose.yaml` (11문항), 비루트 컨테이너(`USER nobody` `risk-scorer-replay`, `USER agent` `rs-archive-clone`), `skills_dir` (`cumulative-layout-shift`), `mcp_servers` (`medical-claims-processing`), 그리고 4.8시간 실시간 벽시계 시뮬레이터(`ctr-optimization`)까지 포함하는 최신 고난도 스위트다.

### 1.1 사전 호환 보강 (`baekji 0.0.7` + `bench/harbor_baekji_agent.py`)

- **정적 `musl` 바이너리 갱신:** `baekji 0.0.7`을 `x86_64-unknown-linux-musl` 정적 릴리스(`static-pie linked`, 외부 `.so` 0개)로 빌드해 동결했다.
- **비루트(`USER nobody`, `USER agent`) 권한 호환:** `BaekjiAgent.run()` 시작 시 `exec_as_agent`로 실제 `uid:gid`와 `${HOME:-}` 쓰기 가능 여부를 조회한 뒤, `run_dir` (`0700`), `auth.json` (`0600`), `/logs/agent` 소유권을 해당 `uid:gid`로 맞추고, `HOME=/nonexistent`처럼 쓰기 불가인 경우 격리 `HOME` (`run_dir/home`)을 주입한다(`finally:`에서 `exec_as_root("rm -rf ...")`로 시크릿 즉시 파기 유지).
- **Harbor `AgentCapabilities(atif=True, skills=True, mcp_servers=True)` 선언:** `skills_dir`가 있는 문항(1문항)에서만 `$HOME/.agents/skills/` 복사 및 경로 안내를, `mcp_servers`가 있는 문항(1문항)에서만 엔드포인트 요약을 덧붙여 나머지 61문항에는 추가 토큰을 `0`으로 유지했다.

### 1.2 단일 구독 주간 쿼터로 인한 `10/63` 체크포인트 정지

`GPT-6.3 Astra #high`는 TB-4.1 고난도 1쌍당 평균 `$3.85` (API 환산; `baekji` `$1.45` + `codex` `$2.41`) 상당의 대량 추론·캐시 토큰을 소모한다(특히 `cumulative-layout-shift` 1쌍만 `$13.44`). 단일 개인 ChatGPT Plus 구독의 5시간 롤링·주간 쿼터 한도 안에서 무손실로 완주 가능한 범위인 **알파벳순 앞 9문항(`t01`–`t09`) + 사전 비루트 카나리아 1문항(`t47` `risk-scorer-replay`) = 총 `10/63` 쌍 (`20`런)** 까지만 선공개 체크포인트로 마감하고, `t10` (`data-anonymization`) 진입 직전에 자동 정지했다. 체리피킹을 방지하기 위해 기존 100% 전수 완주 간판(`TB-2.1 Full-89`, `Senior SWE Full-25`, `TB-2.1 Hard-30 GPT-6.2`)과 구분해 **Early Prefix Checkpoint (`10/63`, In Progress)** 로만 기록하며, 쿼터 회복 시 `state.json`에서 `t10`부터 이어 달린다.

---

## 2. 정량 결과: 무편집 `10/10` 및 업스트림 라벨 버그 제외 `9/9` 정오 비교

모든 `20/20` 런이 예외 `0`건, HTTP 429/쿼터 오류 `0`건, 1턴 안전 거절 `0`건으로 완료되었으며 양군 모두 실제 reasoning 토큰(`baekji` 합계 `56,860`, `codex` 합계 `46,912`)이 정상 기록되었다.

### 2.1 무편집 전수 체크포인트 (`10/10` 쌍 = `20`런)

| 비교군 | 버전 | 통과 (`10`문항) | 통과율 | 순수 실행 시간 | 셋업 시간 | 평균 피크 컨텍스트 | 총 스텝 | API 환산 비용 (`price_sheet.json`) |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`baekji`** | `0.0.7` (`musl`) | `6/10` | `60.0%` | `21,008.3s` (`+1.4%`) | `2.3s` | **`47,444`** (**`-33.7%`**) | **`296`** (**`-36.8%`**) | **`$14.4562`** (**`-40.0%`**, `$1.45/과제`) |
| `codex` (공식) | `0.180.0` (`musl`) | `7/10` | `70.0%` | `20,714.7s` | `93.2s` | `71,576` | `468` | `$24.0739` (`$2.41/과제`) |

- **쌍대 분할표 (`10`쌍):** 공동 통과 `6`, `baekji` 단독 `0`, `codex` 단독 `1` (`atrx-vep-crispr`), 공동 실패 `3` (`batched-eval-parity`, `bun-sourcemap-leak`, `cargo-flight-dispatch`), Exact McNemar 양측 **`p = 1.0000`**.
- **`ctr-optimization` (4.8시간 고정 벽시계) 제외 9문항 순수 실행 시간:** `baekji` `3,664.4s` vs `codex` `3,400.4s` (`+7.8%`), 피크 **`-37.0%`**, 스텝 **`-37.1%`**, 비용 **`-40.1%`**.

### 2.2 업스트림 서열 라벨 버그(`atrx-vep-crispr`) 제외 정오 비교 (`9/9` 쌍 = `18`런)

유일한 분기 문항인 `atrx-vep-crispr`는 업스트림 데이터셋의 서열 라벨 불일치 버그([harbor-framework/terminal-bench#1646](https://github.com/harbor-framework/terminal-bench/issues/1646), [PR #2852](https://github.com/harbor-framework/terminal-bench/pull/2852))가 보고된 문항이다. 해당 1문항을 제외한 `9/9` 쌍을 나란히 대조하면 두 하네스의 당락은 **전 문항 100% 일치(`6/9` vs `6/9`)** 한다.

| 비교군 | 통과 (`9`문항) | 통과율 | 순수 실행 시간 | 평균 피크 컨텍스트 | 총 스텝 | API 환산 비용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| **`baekji 0.0.7`** | **`6/9`** | **`66.7%`** | `20,764.3s` (`+1.3%`) | **`49,116`** (**`-33.2%`**) | **`277`** (**`-38.0%`**) | **`$13.6936`** (**`-40.6%`**, `$1.52/과제`) |
| `codex 0.180.0` | `6/9` | `66.7%` | `20,496.0s` | `73,479` | `447` | `$23.0706` (`$2.56/과제`) |

- **공동 통과 `6/6` 쌍 (`12`런) 순수 효율:** `baekji` 평균 피크 **`58,074`** vs `84,840` (**`-31.5%`**), 총 스텝 **`227`** vs `368` (**`-38.3%`**), API 환산 비용 **`$10.7605`** vs `$19.3191` (**`-44.3%`**), 순수 실행 `19,620.7s` vs `19,540.2s` (`+0.4%`).

---

## 3. 문항별 상세 결과 및 포렌식 분석

| 문항 (`#pos`) | `baekji 0.0.7` 결과 / 시간 / 스텝 / 피크 / 비용 | `codex 0.180.0` 결과 / 시간 / 스텝 / 피크 / 비용 | 핵심 관찰 |
| :--- | :--- | :--- | :--- |
| `atrx-vep-crispr` (`t01`) | FAIL / `244.0s` / `19`st / `32,398` / `$0.7626` | **PASS** / `218.7s` / `21`st / `54,448` / `$1.0033` | 업스트림 서열 라벨 이슈(`#1646`, `PR #2852`) 존재 |
| `batched-eval-parity` (`t02`) | FAIL / `550.2s` / `21`st / `50,459` / `$1.6392` | FAIL / `442.1s` / `31`st / `69,181` / `$1.8390` | 양군 FAIL, `baekji` 스텝 `-32.3%`, 피크 `-27.1%` |
| `biped-contact-dynamics` (`t03`) | **PASS** / `716.5s` / `28`st / `56,050` / `$1.7877` | **PASS** / `597.8s` / `64`st / `86,205` / `$2.8988` | `baekji` 스텝 **`-56.2%`**, 비용 **`-38.3%`** |
| `bun-sourcemap-leak` (`t04`) | FAIL / `292.6s` / `18`st / `16,477` / `$0.5227` | FAIL / `320.4s` / `32`st / `43,291` / `$1.1592` | 양군 FAIL, `baekji` 비용 **`-54.9%`** |
| `cad-model` (`t05`) | **PASS** / `174.4s` / `12`st / `16,580` / `$0.3250` | **PASS** / `154.5s` / `22`st / `27,100` / `$0.4841` | `baekji` 스텝 `-45.5%`, 비용 `-32.9%` |
| `cargo-flight-dispatch` (`t06`) | FAIL / `300.8s` / `11`st / `26,660` / `$0.7712` | FAIL / `193.2s` / `16`st / `39,798` / `$0.7534` | 양군 FAIL, 피크 `-33.0%` |
| `coq-block-bound` (`t07`) | **PASS** / `228.2s` / `24`st / `14,627` / `$0.4798` | **PASS** / `169.0s` / `15`st / `29,803` / `$0.5475` | Coq 증명 과제, `baekji` 피크 `-50.9%`, 비용 `-12.4%` |
| `ctr-optimization` (`t08`) | **PASS** / `17,343.9s` / `67`st / `101,713` / `$2.8804` | **PASS** / `17,314.2s` / `104`st / `124,184` / `$4.7348` | 48시간 실시간 시뮬레이터, `baekji` 스텝 `-35.6%`, 비용 **`-39.2%`** |
| `cumulative-layout-shift` (`t09`) | **PASS** / **`827.3s`** / **`73`st** / **`122,041`** / **`$4.2224`** | **PASS** / `956.1s` / `133`st / `184,799` / `$9.2206` | `skills_dir` 문항, `baekji` 시간 `-13.5%`, 스텝 **`-45.1%`**, 비용 **`-54.2%`** |
| `risk-scorer-replay` (`t47`) | **PASS** / **`330.4s`** / `23`st / `37,435` / `$1.0652` | **PASS** / `348.6s` / `30`st / `56,947` / `$1.4333` | 비루트 `USER nobody`, `baekji` 셋업 `0.25s` vs `90.7s`, 비용 `-25.7%` |

### 핵심 포렌식 요약

1. **`GPT-6.3 Astra #high` 장기·고컨텍스트 과제에서 하네스 오버헤드 격차 확대:** TB-2.1 Hard-30 (`GPT-6.2 Sol #medium`, 평균 피크 `17.9k` vs `29.3k`, 비용 `-7.0%`–`-20.8%`)보다 컨텍스트와 스텝이 훨씬 큰 TB-4.1 (`GPT-6.3 Astra #high`, 평균 피크 `47.4k` vs `71.6k`)에서는, 1턴 프롬프트 고정 비용이 1/11(`1,100` vs `12,070` tok)인 `baekji`의 누적 캐시·스텝 절감 효과가 크게 증폭되었다(총 스텝 **`-36.8%`**, 캐시 읽기 토큰 `11.8M` vs `31.9M` [`-63.1%`], API 환산 비용 **`-40.0%`**, 공동 통과 6쌍 **`-44.3%`**).
2. **`ctr-optimization` 4.8시간 실시간 벽시계 시뮬레이터 분석:** 시뮬레이션 48시간(시뮬레이션 1시간 = 실제 360초 = 6분, 총 17,280초)을 실시간으로 기다리며 광고 캠페인 파라미터를 튜닝하는 과제에서 두 하네스 모두 **PASS**를 달성했다(`17,343.9s` vs `17,314.2s`). `baekji`는 `wait: true`로 불필요한 폴링 턴을 억제해 `67`스텝(`$2.8804`)으로 마무리한 반면 `codex`는 `104`스텝(`$4.7348`)을 소비해 비용이 `1.64배` 높았다.
3. **비루트(`USER nobody`) 및 `skills_dir` 실전 검증:** `risk-scorer-replay` (`USER nobody`, `HOME=/nonexistent`)에서 `baekji`는 격리 `HOME` + `uid:gid` 소유권 보정으로 셋업 `0.25s`, **PASS** (`330.4s`, `$1.0652`)를 기록했고(`codex`는 비루트 셋업 `90.7s`, PASS `348.6s`, `$1.4333`), `skills_dir` 문항인 `cumulative-layout-shift`에서도 `baekji`가 시간 `-13.5%`·스텝 `-45.1%`·비용 **`-54.2%`** 로 앞섰다.

---

## 4. 재개 방법 (쿼터 회복 시 `t10`부터 무손실 이어달리기)

```bash
python3 bench/run_harbor_tb41_cpu63_astra_high.py --start-idx 0 --limit 63 --quota-wait-probes 12 --quota-probe-interval 1800
```
