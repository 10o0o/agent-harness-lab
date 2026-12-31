# 실험 23 (`exp23`): Rust 타깃 워크로드 미니 검증 및 전체 벤치마크 캠페인 최종 졸업 (누적 `1,238`트라이얼)

> **최종 판정 (`9/9 PASS`, 잔류 벤치 이미지 `0`건, 디스크 증감 `0 GB`, `ah` `stderr` `0`바이트):**
> - **Rust 시스템·FFI·`unsafe` 소유권·클로저 라이프타임 3과제 전 비교군 100% 통과:** 마지막 언어 공백이었던 Rust (`cargo test -- --include-ignored` · C/Rust 폴리글랏 FFI 빌드) 3과제에서 `ah-flash` · `ah-gpt62` · `codex-cli-vanilla` 모두 **`3/3 (100%)` PASS**를 달성하며 `1,238`트라이얼 대장정을 최종 졸업했습니다.
> - **동일 프론티어 모델(`GPT-6.2 medium`) 정면 비교 (`ah-gpt62` vs `codex-cli-vanilla`):** Rust `ah` (`async_bash=true`, `shadow_verify=false`)가 순정 `Codex CLI (0.180.0)` 대비 **총비용 `-23.0%` (`$0.1416` vs `$0.1840`, 3/3 전승) · 평균 피크 컨텍스트 `-56.3%` (`9,208` vs `21,061`, 3/3 전승, `tb-polyglot-rust-c` `-80.6%`) · 고정 오버헤드 56배 축소 (`0.10s` vs `5.56s`)** 를 기록했습니다. 보정된 순수 `tok/s` (`compute_codex_overlap_aware_breakdown`)도 `36.7` vs `37.4 tok/s`로 사실상 동률이었습니다.
> - **일상 주력 `ah-flash` (`opencode-go/deepseek-v4.1-flash#high`) Rust 3/3 완파:** `unsafe` 이중연결리스트(`pg-rust-dll`)와 콜백 클로저 라이프타임(`pg-rust-react`)까지 **`$0.0222` (`CoP $0.0074` — `ah-gpt62` 대비 `6.4배` 저렴 `-84.3%`, `Codex CLI` 대비 `8.3배` 저렴 `-87.9%`)** 로 완파했습니다(특히 `pg-rust-react` `41.2s` · `$0.0055` 전군 1위).
> - **캠페인 최종 졸업 선언:** 남은 `P2-4` (Playwright 신규 합성 벤치) 및 미구현 `4b` (멀티-MCP `Script Mode`)는 수확 체감 및 `YAGNI` 원칙으로 스킵 확정하고, Rust `ah` v1 (`async_bash: true`, `shadow_verify: false`, 4툴 단일화, 3대 네이티브 와이어 검증 완료)을 최종 프로덕션 기준선으로 동결합니다.

---

## 1. 실험 설계 (신규 픽스처 `0`줄 · 공식 공개 어댑터 재사용)

- **표본 (`3`과제 × `3`군 = `9`런, 과제당 `--workers 3` 동시 실행, `bwrap` 클린룸, 100% 결정론적 컨테이너 채점):**
  1. `tb-polyglot-rust-c` (`tbench` / `polyglot-rust-c`, Tier-3 Hard): 백지 설계형 Rust + C 폴리글랏 프로그램 구현·빌드·임시 산출물 정리 (`tbench-exec`)
  2. `pg-rust-dll` (`polyglot` / `rust__doubly-linked-list`): 포인터·소유권·`unsafe` 커서 불변식 (`polyglot-test` → `cargo test -- --include-ignored`)
  3. `pg-rust-react` (`polyglot` / `rust__react`): 콜백 클로저 라이프타임·반응형 의존성 그래프 전파 (`polyglot-test` → `cargo test -- --include-ignored`)
- **비교군:** `ah-flash` (`opencode-go/deepseek-v4.1-flash#high`), `ah-gpt62` (`openai-codex/gpt-6.2-sol#medium`), `codex-cli-vanilla` (`Codex CLI 0.180.0`, `compute_codex_overlap_aware_breakdown` 적용).
- **디스크 안전:** 과제 종료 직후 `agent-bench-tbench-polyglot-rust-c:latest` 및 `agent-bench-polyglot-rust:latest` 2종만 개별 삭제(전역 `docker system prune -a` 미사용, `/` 여유 `839 GB` 유지, 잔류 이미지 `0`건).
- **실행 러너 및 원장:** [`bench/archive/run_exp23_rust_target_validation.py`](../../bench/archive/run_exp23_rust_target_validation.py), [`bench/results/exp23-rust-target-validation/summary.md`](../../bench/results/exp23-rust-target-validation/summary.md), [`bench/results/exp23-rust-target-validation/results.json`](../../bench/results/exp23-rust-target-validation/results.json).

---

## 2. 3과제 합산 및 과제별 실측 결과 (`9/9 PASS`)

### 2.1. 3과제 합산표

| 비교군 | 통과율 | 총시간 | LLM 시간 | 도구 대기 | 오버헤드/배리어 | 총스텝 | 평균 피크 컨텍스트 | 캐시% | 평균 `tok/s` | 총비용 (`CoP`) |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ah-flash`** (`deepseek-v4.1-flash#high`) | **3/3** | `268.8s` | **`165.3s`** | `20.2s` | `83.24s`\* | `24` | `17,609` | `90.2%` | **`169.4`** | **`$0.0222`** (`$0.0074`) |
| **`ah-gpt62`** (`gpt-6.2-sol#medium`) | **3/3** | `205.9s` | `201.1s` | `4.7s` | **`0.10s`** | `25` | **`9,208`** | `83.8%` | `36.7` | **`$0.1416`** (`$0.0472`) |
| `codex-cli-vanilla` (`gpt-6.2-sol#medium`) | **3/3** | **`189.2s`** | `183.4s` | `0.3s` | `5.56s` | `23` | `21,061` | `92.3%` | `37.4` | `$0.1840` (`$0.0613`) |

*(\* `ah-flash`의 `83.24s`는 고정 오버헤드가 아니라, `pg-rust-dll` 첫 `polyglot-test` `cargo` 콜드 컴파일이 `15s`에 `AsyncBash` 분리된 뒤 종료 배리어에서 안전 합류 대기한 `83.15s`입니다. `ah-gpt62`의 순수 고정 오버헤드는 `0.10s`로 `Codex CLI` `5.56s` 대비 56배 작습니다.)*

### 2.2. 과제별 상세 대조

| 과제 | 출처 | `ah-flash` | `ah-gpt62` | `codex-cli-vanilla` | 핵심 관찰 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `tb-polyglot-rust-c` | `tbench` | **PASS** · `73.1s` · `4`st · `$0.0082` | **PASS** · **`39.5s`** · **`5`st** · 피크 **`2,859`** · `$0.0217` | **PASS** · `42.9s` · `6`st · 피크 `14,735` · `$0.0346` | `ah-gpt62` 시간·스텝·피크(`-80.6%`)·비용(`-37.3%`) 전 축 승 |
| `pg-rust-dll` | `polyglot` | **PASS** · `154.4s` · `10`st · `$0.0084` | **PASS** · `78.7s` · `9`st · 피크 **`14,026`** · `$0.0665` | **PASS** · **`73.4s`** · `9`st · 피크 `23,383` · `$0.0735` | `unsafe` 커서 3자 전원 PASS, `ah-gpt62` 피크 `-40.0%`·비용 `-9.5%` |
| `pg-rust-react` | `polyglot` | **PASS** · **`41.2s`** · `10`st · **`$0.0055`** | **PASS** · `87.6s` · `11`st · 피크 **`10,738`** · `$0.0534` | **PASS** · `73.0s` · `8`st · 피크 `25,065` · `$0.0759` | 클로저 라이프타임 `ah-flash` 1위, `ah-gpt62` 비용 `-29.6%`·피크 `-57.2%` |

---

## 3. 전체 벤치마크 캠페인 최종 졸업 총괄 (`1,238`트라이얼)

- `exp1`–`exp22`: `1,229`트라이얼
- `exp23` (Rust 타깃 워크로드 미니 검증): `+9`트라이얼 (`9/9 PASS`)
- **총 누적:** **`1,238`트라이얼**. Python · TypeScript · Go · C · Rust · 3계층 풀스택 · 터미널 시스템 전 축과 3대 네이티브 와이어(`OpenAiResponses` · `OpenAiCompletions` · `AnthropicMessages`) 검증을 완료하고 벤치마크 캠페인을 최종 졸업합니다.
