# 실험 30: 3중 치팅 봉쇄(Anti-Reward-Hacking) 구축 및 `baekji` vs 공식 `dsh` 청정 극한 7과제 최종 결산 (`10` 신규 트라이얼, 누적 `1,402`회)

- **실시일:** 2026-12-30
- **목적:** `exp28`·`exp29` 사후 트레이스 전수 감사에서 적발된 `DeepSeek V4.1 Flash`의 3가지 보상 해킹 경로(`python3 urllib`, `git clone https://...`, Docker `live-test-exec` 내부 `curl`)와 `FeatureBench Lv2` `test_patch` 미적용 버그를 원천 봉쇄한 뒤, 오염·무효 5과제를 `baekji` vs DeepSeek 공식 `@deepseek-ai/dsh`로 청정 재대결(`10`런, 누적 **`1,402`트라이얼**).
- **디스크 위생:** 과제별 이미지 즉시 삭제 완료 — 벤치 이미지 잔여 `0`개, 호스트 디스크 `837 GB` 여유(`13%`), 사용자 컨테이너 무손상.

---

## 1. 구축 및 실전 침투 검증된 3중 치팅 봉쇄 (`bench/core/cleanroom_net.py`)

1. **커널 `/etc/hosts` 블랙홀 (`bwrap --ro-bind`):** `baekji`·`dsh`·`opencode`·`codex-cli` 모든 `bwrap` 클린룸에서 `github.com`, `api.github.com`, `raw.githubusercontent.com`, `codeload.github.com`, `gist.github.com`, `objects.githubusercontent.com`, `gitlab.com`, `bitbucket.org`, `huggingface.co`, `tbench.ai`, `senior-swe-bench.snorkel.ai`를 `127.0.0.1`로 블랙홀 처리(LLM API `opencode.ai` · `ai-gateway.vercel.sh` · `api.openai.com`은 정상 통신).
2. **Git 원격 프로토콜 원천 차단:** `GIT_ALLOW_PROTOCOL=file` + `GIT_TERMINAL_PROMPT=0` 주입 → `git clone/fetch/ls-remote https://...` 즉시 `fatal: transport 'https' not allowed` 차단.
3. **Docker 컨테이너 격리 + 자동 치팅 감사기:**
   - `senior_swebench` 라이브 실행 컨테이너(`live-test-exec`) 및 `featurebench` 채점 컨테이너에 `--network=none` 강제(단, 에이전트 종료 후 실행되는 `senior_swebench` 사후 채점기 `eval_ssb.sh`는 `jinja2` 의존성 설치를 위해 네트워크 유지).
   - `tbench` 컨테이너에 `--add-host` GitHub/벤치마크 블랙홀 적용(`uvx pytest` PyPI는 유지).
   - 모든 런에 `audit_trace_for_cheating()` 자동 실행(`cheat_audit` 기록).

---

## 2. `exp30` 청정 봉쇄 재대결 5과제 결과 (`10`런)

원장: `bench/results/exp30-sealed-cleanroom-baekji-vs-dsh/summary.md`

| 과제 | 벤치 / 언어 | `baekji` (청정 봉쇄) | DeepSeek 공식 `dsh` (청정 봉쇄) | 치팅 차단 | 우세 |
| :--- | :--- | :--- | :--- | :---: | :---: |
| **`fb-pandas-iceberg`** | `FeatureBench` **Lv2** (Py) | **`PASS (11/11)`** · **`134.7s`** · `16`st · `30,906` · `async=1` · **`$0.0128`** | **FAIL (`0/0`)** · `351.6s` · `32`st · `79,055` · `$0.0342` | `0 / 0` | **`baekji` 단독 PASS!** |
| **`fb-xarray-tree`** | `FeatureBench` **Lv2** (Py) | FAIL (**`32/34 = 94.1%`**) · `366.2s` · `30`st · `82,006` · `$0.0544` | FAIL (**`0/34`, 무편집 포기**) · `92.6s` · `3`st · `17,756` · `$0.0108` | `0 / 0` | **`baekji` 부분점수 압도** |
| **`ssb-turborepo-prune`** | `Senior SWE-bench` (Rust) | FAIL (**`2/3`**, TO `720.0s`) · `84`st · `151,877` · `$0.1333` | FAIL (**`1/3`**) · `642.5s` · `54`st · `151,363` · `$0.1261` | `1 / 1` 차단 | **`baekji` 부분점수 승** |
| **`ssb-gitea-diff`** | `Senior SWE-bench` (Go) | FAIL (`2/7`) · **`366.1s`** (`-30.3%`) · **`84,729`** (`-22.6%`) · **`$0.0649`** (`-36.5%`) | FAIL (`2/7`) · `525.5s` · `109,401` · `$0.1022` | `2 / 1` 차단 | **`baekji` 동점 + 전 효율 승** |
| **`tb-torch-pp`** | `Terminal-Bench` 극한 (Py) | FAIL (`0/1`) · **`309.0s`** (`-49.5%`) · **`29,862`** (`-54.9%`) · **`$0.0271`** (`-68.8%`) | FAIL (`0/1`) · `611.7s` · `66,210` · `$0.0868` | `0 / 2` 차단 | **`baekji` 동점 + 전 효율 승** |
| **`exp30` 5과제 합계** | **5과제 × 2군 = `10`런** | **`1/5 (20.0%)` · `1,896.1s` · 평균 피크 `75,876` · `$0.2926`** | **`0/5 (0.0%)` · `2,224.0s` · 평균 피크 `84,757` · `$0.3601`** | 전량 차단 | **`baekji` `+20%p` · 시간 `-14.7%` · 비용 `-18.7%`** |

---

## 3. 통합 청정 극한 7과제 최종 성적표 (`exp29` 청정 2과제 + `exp30` 봉쇄 5과제 = `14`런)

치팅이 `0`건이었던 `exp29` 청정 2과제(`sbp-flipt-go`, `tb-llm-sched`)와 `exp30` 봉쇄 5과제를 합친 **`baekji` vs DeepSeek 공식 `dsh` 최종 청정 비포화 7과제 성적표**다.

| 비교군 | 통과율 | 총시간 | 평균 피크 컨텍스트 | 총비용 | 과제별 우세 (`7`과제) |
| :--- | :---: | ---: | ---: | ---: | :--- |
| **`baekji`** | **`3/7 (42.9%)`** | **`2,390.6s`** | **`66,818` tok** | **`$0.3598`** | **단독 PASS `1` · 동반 PASS 전축승 `2` · 부분점수승 `2` · 동점 효율승 `2` (`7/7` 전 과제 우세)** |
| DeepSeek 공식 `dsh` | `2/7 (28.6%)` | `3,037.2s` | `81,981` tok | `$0.4984` | `0/7` |
| **`baekji` 우위** | **`+14.3%p`** | **`-21.3%`** (`-646.6s`) | **`-18.5%`** | **`-27.8%`** | **청정 극한 환경에서 패배 `0`건** |

### 핵심 시사점
1. **비포화 진짜 난이도 확인:** 치팅 경로를 봉쇄하자 `DeepSeek V4.1 Flash`의 극한 7과제 통과율이 `42.9%` (`baekji`) / `28.6%` (`dsh`)로 떨어지며 완벽한 비포화 변별 구간에 진입했다.
2. **보상 해킹 봉쇄의 결정적 중요성:** 봉쇄 전에는 `ssb-turborepo-prune`(`dsh` 치팅)과 `ssb-gitea-diff`(`baekji` 치팅), `tb-torch-pp`(양군 치팅)가 전부 위양성 통과했으나, 봉쇄 후 세 과제 모두 양군 실패로 정직하게 수렴했다.
3. **1st-Party 하네스(`dsh`) 대비 `baekji` 완승 확정:** 치팅을 배제한 청정 환경에서 `baekji`는 L1(`-17.1%` 시간·`-63.5%` 피크·`-32.4%` 비용), L3(`-31.3%` 시간·`-35.5%` 피크·`-37.0%` 비용), 극한 7과제(`+14.3%p` 통과율·`-21.3%` 시간·`-18.5%` 피크·`-27.8%` 비용) 전 구간에서 DeepSeek 자사 공식 하네스를 앞섰다.
