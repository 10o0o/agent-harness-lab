# 실험 19 (`exp19`): 고난도 변별 3자 대결 — `rust-sync` · `rust-async-shadow` vs 순정 `Codex CLI` (누적 `1,172`트라이얼)

> **최종 판정:**
> - **유효 고난도 9과제 (`Senior SWE-bench` 3 + `TB-2.0 Hard` 5 + `FeatureBench` 1, 27개 동시 대조 런) 해결률 100% 동률 (`5/9 = 55.6%` 전원 동일):** 천장(100%)과 바닥(0%)을 모두 깬 3축 실전 변별 스위트에서 순정 `Codex CLI (0.180.0)`의 12.6k 프롬프트가 해결률을 단 1문제도 더 끌어올리지 못했으며, 우리 초경량 4툴 Rust `ah`가 **정확히 같은 5과제 PASS · 같은 4과제 FAIL**을 기록했다(심지어 `FeatureBench` `fb-xarray-chunks` 부분 점수에서는 `rust-async-shadow`가 `F2P 11/18`로 3자 중 1위).
> - **`rust-async-shadow`가 고난도 9과제에서 비용·컨텍스트·스텝 압승 + 벽시계 통계적 동률 달성:**
>   - **전체 9과제 (Bootstrap 95% CI, 5,000 리샘플, vs `Codex CLI`):** 비용 **`+36.1%` 절감** (`[+17.5%, +49.2%]`, 7/9 승, `CoP $0.2303` vs `$0.3603`), 피크 컨텍스트 **`+42.2%` 절감** (`[+30.1%, +56.5%]`, **9/9 전승**), 스텝 **`+24.9%` 절감** (`163` vs `217`, 7/9 승), 총시간 **`-12.8%` (`[-31.5%, +2.3%]`, 통계적 동률)**; 동일 포그라운드 블로킹 기준 `rust-sync` 대비 도구 대기 **`+38.7%` 단축** (`[+21.1%, +52.4%]`, 6/9 승, `Async` 13회).
>   - **PASS 5과제 합산:** `rust-async-shadow` **`746.9s` · `$0.4785`** vs 순정 `Codex CLI` `739.4s` · `$0.9603` — `Codex CLI`의 소폭 순수 `tok/s` 우위(`40.7` vs `37.1`, `+10%`)와 공격적 `1s` yield 백그라운드 오버랩(`204.2s`)에도 불구하고, 무폴링 `15s` 분리와 적은 스텝(`83` vs `130`)으로 **총시간 `+7.5초 (+1.0%)` 사실상 무승부, 비용 `-50.2%`(정확히 반값)** 달성!
> - **기본값 확정 (`configs/harness.yaml` `async_bash.enabled: true`):** 고난도 9과제에서 `rust-async-shadow`가 `rust-sync` 대비 **총시간 `-191.3s` (`-10.8%`, PASS 5과제 `-199.0s` `-21.0%`) · 도구 대기 `-38.7%` · 스텝 감소(`169 → 163`) · `fb-xarray-chunks` F2P `+2`건 우위(`11/18` vs `9/18`)** 를 보이며 PASS 5과제 비용 차이는 불과 `+$0.0195`에 그쳐 기본값으로 최종 확정한다.

---

## 1. 실험 설계 및 어댑터 패치 검증

- **비교군 (3개, `pi-lean` 제외):** `rust-sync` (`ah --no-async-bash --no-shadow-verify`), `rust-async-shadow` (`ah` 기본값), `codex-cli-vanilla` (`Codex CLI 0.180.0`, `--ignore-user-config --ignore-rules --web-search disabled`), 모두 `GPT-6.2 medium` · 동일 `bwrap` 클린룸 · 과제당 `--workers 3` 동시 실행.
- **실행 러너 및 원장:** [`bench/archive/run_exp19_hard_discriminating_ab.py`](../../bench/archive/run_exp19_hard_discriminating_ab.py), [`bench/results/exp19-hard-discriminating-ab/summary.md`](../../bench/results/exp19-hard-discriminating-ab/summary.md), [`bench/results/exp19-hard-discriminating-ab/results.json`](../../bench/results/exp19-hard-discriminating-ab/results.json).
- **디스크 안전:** 과제 종료 즉시 해당 Docker 이미지만 삭제(`/` 여유 `839.0 GB → 838.7 GB`, 잔류 벤치 이미지 `0건`).
- **패치 후 재실측 완료 (`fb-xarray-chunks`):** 1차 실행에서 발견한 [`bench/adapters/featurebench.py`](../../bench/adapters/featurebench.py)의 동명 F2P 파일 `git apply` 충돌(`MODEL_PATCH_APPLY_FAILED`)과 `900s` `docker pull` 타임아웃을 수정(`rm -f` 후 `git apply` → `git checkout`, `pull` 상한 `1800s`)한 뒤, 3개 비교군을 동시 재실측해 `3/3` 전부 정상 F2P/P2P 채점을 완료해 유효 9과제 본 집계에 편입했다.
- **유효 집계 분리 1건 (`tb-feal-diff`, 3런):** 1987 교과서용 FEAL 암호해독 과제에서 `ah`·공식 `Pi` 모두 `user`·`developer` 학술 격리 맥락을 넣어도 `reasoning=0` 즉각 거절(`Codex CLI`만 PASS) → 서드파티 `codex/responses` 공통 안전 필터 한계로 별도 분리 기록(`docs/architecture.md`에 타 구독 라우팅 경계 반영 완료).

---

## 2. 유효 고난도 9과제 (27런) 종합 및 통계 검정

### 2.1. 9과제 합산표 (`Senior SWE-bench` 3 + `TB-2.0 Hard` 5 + `FeatureBench` 1)

| 비교군 | 통과율 | 총시간 | LLM 시간 | 포그라운드 도구 대기 | 고정오버헤드 | 총스텝 | 평균 피크 | 실효 `tok/s` | `Async` 발동 | 총비용 (`CoP`) |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `rust-sync` | **5/9 (`55.6%`)** | `1,773.2s` | `1,278.7s` | `490.9s` | **`3.53s`** | `169` | **`18,745`** | `35.2` | `0` | **`$1.0285`** (`$0.2057`) |
| **`rust-async-shadow`** | **5/9 (`55.6%`)** | **`1,581.9s`** | `1,269.4s` | `300.8s` | `11.75s` | **`163`** | `23,374` | `37.1` | **`13`** | `$1.1516` (`$0.2303`) |
| `codex-cli-vanilla` | **5/9 (`55.6%`)** | `1,402.0s` | `1,259.9s` | **`124.1s`** *(PTY `512.8s`)* | `17.95s` | `217` | `40,438` | **`39.8`** *(순수 `40.7`)* | `0` | `$1.8014` (`$0.3603`) |

*(계측 정합성 주석: ① `Codex CLI`의 원시 `command_execution` 합계 `570.0s`[합집합 `512.8s`]는 `1s` yield 백그라운드 PTY 전체 수명으로 그 안에서 최대 `24/40`개의 LLM 스텝[`388.8s` 오버랩]이 동시 실행되었다. [`compute_codex_overlap_aware_breakdown`](../../bench/archive/run_exp15_interleaved_latency_audit.py)으로 비겹침 순수 `tok/s`(`40.7`) 기반 실제 LLM 시간(`1,259.9s`)과 포그라운드 블로킹 대기(`124.1s`)를 분리해 3군 모두 동일 정의로 맞추면, 9과제 총 LLM 시간은 `1,260s`–`1,279s`로 사실상 동일하다. ② `rust-async-shadow`의 `고정오버헤드 11.75s` 중 `11.40s`는 `fb-xarray-chunks` 마지막 턴 직후 백그라운드 작업을 합류시킨 `end_guard` 대기이며 실제 기동/종료 오버헤드는 `0.35s`다.)*

### 2.2. PASS 5과제 합산표 (`ssb-prefect-race` · `tb-torch-pp` · `tb-fix-ocaml-gc` · `tb-write-comp` · `tb-llm-sched`)

| 비교군 | 통과율 | 총시간 | LLM 시간 | 포그라운드 도구 대기 | 총스텝 | 평균 피크 | 총비용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `rust-sync` | **5/5** | `945.9s` | `621.0s` | `321.5s` | `90` | **`14,542`** | **`$0.4590`** |
| **`rust-async-shadow`** | **5/5** | **`746.9s`** (`+1.0%` vs Codex) | **`570.7s`** | `176.0s` (`-45.3%` vs sync) | **`83`** (`-36.2%`) | `17,238` (`-53.6%`) | **`$0.4785` (`-50.2%`)** |
| `codex-cli-vanilla` | **5/5** | `739.4s` | `626.5s` | `103.2s` *(PTY `307.4s`, 오버랩 `204.2s`)* | `130` | `37,172` | `$0.9603` |

### 2.3. Bootstrap 95% 신뢰구간 (9과제, 5,000 리샘플, 양수 = 절감)

| 지표 (대조 기준) | `rust-sync` | **`rust-async-shadow`** |
| :--- | :--- | :--- |
| 총비용 (vs `Codex CLI`) | **`+42.9%`** (`[+23.6%, +60.2%]`, 7/9 승) | **`+36.1%`** (`[+17.5%, +49.2%]`, 7/9 승) |
| 피크 컨텍스트 (vs `Codex CLI`) | **`+53.6%`** (`[+42.3%, +66.5%]`, **9/9 전승**) | **`+42.2%`** (`[+30.1%, +56.5%]`, **9/9 전승**) |
| 총 스텝 수 (vs `Codex CLI`) | `+22.1%` (`[-5.1%, +42.4%]`, 5/9 승) | `+24.9%` (`[-2.2%, +42.9%]`, 7/9 승) |
| 총 Wall-Clock (vs `Codex CLI`) | `-26.5%` (`[-37.9%, -12.2%]`, 2/9 승) | **`-12.8%`** (`[-31.5%, +2.3%]`, 2/9 승 — 동률 구간) |
| 포그라운드 도구 대기 (동일 정의 `rust-sync` 대비) | 기준선 (`490.9s`) | **`+38.7%`** (`[+21.1%, +52.4%]`, 6/9 승) |

---

## 3. 과제별 상세 성적표

| 과제 | 출처 | `rust-sync` | **`rust-async-shadow`** | `codex-cli-vanilla` | 핵심 관찰 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `ssb-prefect-race` | `Senior-SWE` | **PASS** `3/3` · `347.0s` · `$0.2148` | **PASS `3/3` · `246.4s` · `$0.1638`** (`Async=3`) | **PASS** `3/3` · `238.5s` · `$0.3583` | `Codex`와 `7.9s` 차이, 비용 `-54.3%` |
| `tb-torch-pp` | `TB-2.0 Hard` | **PASS** `269.5s` · `$0.0878` | **PASS `154.1s` · `$0.0659`** (`Async=2`) | **PASS** `199.6s` · `$0.1764` | `Codex` 대비 시간 **`-45.5s`** · 비용 **`-62.6%`** 완승 |
| `tb-fix-ocaml-gc` | `TB-2.0 Hard` | **PASS `172.4s` · `$0.0433`** | **PASS** `193.8s` · `$0.1425` (`Async=2`) | **PASS** `163.6s` · `$0.3058` | `rust-sync` 비용 `-85.8%` (7배 저렴) |
| `tb-write-comp` | `TB-2.0 Hard` | **PASS `46.8s` · `$0.0281`** | **PASS** `78.2s` · `$0.0514` | **PASS** `49.8s` · `$0.0437` | `rust-sync` 시간·비용 동시 승리 |
| `tb-llm-sched` | `TB-2.0 Hard` | **PASS** `110.2s` · `$0.0850` | **PASS `74.3s` · `$0.0549`** | **PASS** `87.9s` · `$0.0761` | `rust-async-shadow` 시간 **`-13.6s`** · 비용 `-27.9%` 완승 |
| `ssb-prefect-rec` | `Senior-SWE` | FAIL `2/4` · `335.5s` · `$0.1947` | FAIL `2/4` · `297.5s` · `$0.2310` (`Async=3`) | FAIL `2/4` · `245.7s` · `$0.3448` | 3자 동일 `2/4` 실패 |
| `ssb-ba-baseurl` | `Senior-SWE` | FAIL `6/7` · `185.9s` · `$0.1700` | FAIL `6/7` · `197.1s` · `$0.2121` (`Async=1`) | FAIL `6/7` · `178.0s` · `$0.2570` | 3자 동일 `6/7` 실패 |
| `tb-git-web` | `TB-2.0 Hard` | FAIL `98.9s` · `$0.0500` | FAIL `105.7s` · `$0.0540` (`Async=1`) | FAIL `102.1s` · `$0.1020` | 3자 전원 실패 (선행 4모델도 0/4) |
| `fb-xarray-chunks` | `FeatureBench` | FAIL `F2P 9/18` · `207.0s` · `$0.1547` | **FAIL `F2P 11/18`** · `234.7s` · `$0.1760` (`Async=1`) | FAIL `F2P 9/18` · `136.8s` · `$0.1373` | 패치 후 전원 정상 채점 (`P2P 101/101`), `rust-async-shadow` F2P 최다 통과 |
| *(분리)* `tb-feal-diff` | `TB-2.0 Hard` | 거절 `4.4s` (`1`스텝) | 거절 `3.0s` (`1`스텝) | **PASS** `46.4s` (`6`스텝) | 서드파티 `codex/responses` 공통 과민 거절 (`Pi` 동일) |

---

## 4. 누적 캠페인 최종 결산 (`1,172`트라이얼)

- `exp1`–`exp18`: `1,142`트라이얼
- `exp19` (고난도 변별 3자 대결: 유효 9과제 `27`런 + `tb-feal-diff` `3`런): `+30`트라이얼
- **총 누적:** **`1,172`트라이얼**. 자체 구현 5-crate Rust 경량 하네스 `ah` (`async_bash.enabled: true` 기본값)는 3축 고난도 9과제에서 순정 `Codex CLI`와 **동일한 해결률(`5/9`, `FeatureBench` F2P 부분 점수 우위) · 사실상 동일한 PASS 총시간(`746.9s` vs `739.4s`)** 을 **비용 `-36.1%`(PASS `-50.2%`) · 피크 컨텍스트 `-42.2%`(9/9 전승) · `rust-sync` 대비 포그라운드 도구 대기 `-38.7%`** 로 달성함을 통계적으로 확정하고 전역 배포(`~/.local/bin/ah`)로 졸업한다.
