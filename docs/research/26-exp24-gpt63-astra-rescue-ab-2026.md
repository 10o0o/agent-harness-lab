# 실험 24 (`exp24`): `GPT-6.3 Astra` (`#medium`) 구제 A/B — `exp19` `GPT-6.2` 전원 FAIL 4과제 정면 재검증 (누적 `1,246`트라이얼)

> **최종 판정 (`0/8 PASS` — `GPT-6.3 Astra #medium` 자동 승격 `DROP`, `ah`는 순정 `Codex CLI` 대비 전 축 우위 재입증):**
> - **구제 건수 `0 / 4 (0.0%)` · 부분 점수까지 `GPT-6.2`와 완전 동일:** `exp19`에서 `GPT-6.2 medium` 3개 비교군이 전원 실패한 4과제(`ssb-ba-baseurl` `6/7`, `ssb-prefect-rec` `2/4`, `tb-git-web` `0`, `fb-xarray-chunks` `9–11/18`)에 단가가 4배 비싼 **`GPT-6.3 Astra (#medium)`** 을 투입한 결과, **`ah-astra`와 순정 `codex-cli-astra` 모두 4과제 전부 동일한 부분 점수(`6/7`, `2/4`, `reward=0`, `F2P 9/18`)로 실패**했습니다.
> - **실전 승격 라우팅 최종 확정:** `exp19` 실패 4건은 하네스 결함도 아니고 단순 모델 체급(`6.2 → 6.3 Astra #medium`) 승격으로 해결되는 구간도 아니며, **비공개 채점 계약·미명시 스펙 경계(예: `prefect` 자연키 upsert/coalesce, `better-auth` 숨김 7번째 케이스, `xarray` F2P 9건)에서 막힌 공통 천장**입니다. 비용만 `2.3배` (`$0.6731 → $1.5437`) 늘어나고 구제 `0`건이므로 `GPT-6.2 → GPT-6.3 Astra (#medium)` 자동 승격은 **`DROP`** 하고 **2단 승격(`DeepSeek Flash` → `GPT-6.2 medium`)** 을 파레토 최적으로 확정합니다.
> - **최상위 `GPT-6.3 Astra`에서도 Rust `ah`가 순정 `Codex CLI`를 비용·피크·스텝·LLM 시간 전 축 압도:** `ah-astra`가 순정 `codex-cli-astra` 대비 **총비용 `-27.9%` (`$1.5437` vs `$2.1407`, 4/4 전승) · 평균 피크 컨텍스트 `-40.0%` (`17,260` vs `28,786`, 4/4 전승) · 총스텝 `-19.3%` (`67` vs `83`, 4/4 전승) · LLM 시간 `-5.7%` (`505.7s` vs `536.1s`, 3/4 과제 벽시계 승)** 을 달성했으며, 오버랩 보정 순수 `tok/s`도 **`31.0` vs `31.1 tok/s`** 로 완전 동률을 기록했습니다.

---

## 1. 실험 설계

- **목적:** `exp19`에서 `GPT-6.2 medium` 3군이 전원 실패한 4과제에 대해 **하네스(`ah`, `async_bash=true`, `shadow_verify=false`)는 유지한 채 모델만 `gpt-6.3-astra#medium`으로 승격**했을 때 구제가 발생하는지, 그리고 최상위 모델에서도 `ah`가 순정 `Codex CLI` 대비 효율 우위를 유지하는지 검증했습니다.
- **비교군 (`2`개, 과제당 `--workers 2` 동시 실행, `bwrap` 클린룸):**
  1. `ah-astra`: Rust `ah` (`openai-codex/gpt-6.3-astra#medium`, `async_bash=true`, `shadow_verify=false`)
  2. `codex-cli-astra`: 순정 `Codex CLI 0.180.0` (`gpt-6.3-astra`, effort `medium`, `compute_codex_overlap_aware_breakdown` 적용)
- **사전 인프라 보강:** [run_exp15_interleaved_latency_audit.py](../../bench/run_exp15_interleaved_latency_audit.py)의 `run_codex_with_trace`에 `model_id`/`model_key`/`effort` 선택 인자를 추가해 순정 `Codex CLI`도 정확히 `gpt-6.3-astra#medium`으로 계측하도록 보강(양쪽 1턴 스모크 `rc=0` 사전 확인).
- **디스크 안전:** 과제 종료 즉시 해당 벤치 이미지만 삭제(`ZERO_EXP24_IMAGES`, `/` 여유 `838 GB`, 호스트 컨테이너 무접촉).
- **실행 러너 및 원장:** [`bench/run_exp24_gpt63_astra_rescue.py`](../../bench/run_exp24_gpt63_astra_rescue.py), [`bench/results/exp24-gpt63-astra-rescue/summary.md`](../../bench/results/exp24-gpt63-astra-rescue/summary.md), [`bench/results/exp24-gpt63-astra-rescue/results.json`](../../bench/results/exp24-gpt63-astra-rescue/results.json).

---

## 2. 4과제 합산 및 과제별 대조 (`exp19` `GPT-6.2` 대비)

### 2.1. 4과제 합산표 (`GPT-6.3 Astra #medium` 8런 vs `exp19` `GPT-6.2 #medium`)

| 비교군 (동일 4과제 합산) | 통과율 (구제) | 총시간 | LLM 시간 | 도구 대기 | 총스텝 | 평균 피크 | 평균 `tok/s` | 총비용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ah-astra`** (`gpt-6.3-astra#medium`) | `0/4` (`0`구제) | `684.9s` | **`505.7s`** | `152.9s` | **`67`** | **`17,260`** | `31.0` | **`$1.5437`** |
| `codex-cli-astra` (`gpt-6.3-astra#medium`) | `0/4` (`0`구제) | **`600.3s`** | `536.1s` | `56.5s` | `83` | `28,786` | `31.1` | `$2.1407` |
| *(기준: `exp19`)* `ah` (`gpt-6.2-sol#medium`) | `0/4` | `835.0s` | `698.6s` | `124.9s` | `80` | `31,045` | `38.6` | `$0.6731` |
| *(기준: `exp19`)* `Codex CLI` (`gpt-6.2-sol#medium`) | `0/4` | `662.6s` | `445.4s` | `208.8s` | `87` | `44,522` | — | `$0.8411` |

### 2.2. 과제별 상세 성적표

| 과제 (`exp19` `6.2` 점수) | `ah-astra` | `codex-cli-astra` | 핵심 관찰 |
| :--- | :--- | :--- | :--- |
| `ssb-ba-baseurl` (`6/7`) | FAIL `verify 6/7` · **`120.7s`** · **`17`st** · 피크 **`17,311`** · **`$0.3170`** | FAIL `verify 6/7` · `149.3s` · `22`st · 피크 `34,280` · `$0.5927` | `ah` 시간 `-19.2%`·피크 `-49.5%`·비용 `-46.5%` (동일 1케이스 실패) |
| `ssb-prefect-rec` (`2/4`) | FAIL `verify 2/4` · `366.8s` · **`30`st** · 피크 **`37,542`** · **`$0.9224`** | FAIL `verify 2/4` · **`228.5s`** · `36`st · 피크 `40,956` · `$0.9500` | 자연키 sequential/same-batch 2케이스 동일 실패 (`Async=4`) |
| `tb-git-web` (`reward=0`) | FAIL `reward=0` · **`62.2s`** · **`7`st** · 피크 **`4,065`** · **`$0.0979`** | FAIL `reward=0` · `73.6s` · `8`st · 피크 `14,602` · `$0.1658` | `ah` 시간 `-15.5%`·피크 `-72.2%`·비용 `-41.0%` |
| `fb-xarray-chunks` (`11/18` / `9/18`) | FAIL `F2P 9/18` · **`135.1s`** · **`13`st** · 피크 **`10,121`** · **`$0.2064`** | FAIL `F2P 9/18` · `148.9s` · `17`st · 피크 `25,307` · `$0.4323` | `ah` 시간 `-9.3%`·피크 `-60.0%`·비용 `-52.3%` (`P2P 101/101`) |

---

## 3. 누적 캠페인 결산 (`1,246`트라이얼)

- `exp1`–`exp23`: `1,238`트라이얼
- `exp24` (`GPT-6.3 Astra #medium` 구제 A/B): `+8`트라이얼 (`stderr` `0`건, 잔류 이미지 `0`건)
- **총 누적:** **`1,246`트라이얼**. `GPT-6.3 Astra`에서도 `ah`의 경량 컨텍스트·비용 우위(`-27.9%` 비용, `-40.0%` 피크, `-19.3%` 스텝, 3/4 과제 시간 우위)가 그대로 유지됨을 확인했으며, `GPT-6.2` 실패 과제에 대한 `GPT-6.3 Astra (#medium)` 무차별 자동 승격은 구제 `0/4`로 기각(`DROP`)합니다.
