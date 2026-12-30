> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# `1,239`–`1,246`트라이얼 회고: `exp24` `GPT-6.3 Astra` (`#medium`) 구제 검증 — `0/4` 동일 실패로 3단 자동 승격 `DROP` 및 최상위 모델 `ah` 우위 재확증

- **작성일:** `2026-12-30`
- **범위:** 커밋 `3a9577e` (`1,238`트라이얼, `exp23` 완료) 이후 `exp24` (`1,246`트라이얼, `8`런)까지
- **주요 산출물:** `bench/run_exp15_interleaved_latency_audit.py`, `bench/run_exp24_gpt63_astra_rescue.py`, `bench/results/exp24-gpt63-astra-rescue/`, `docs/research/26-exp24-gpt63-astra-rescue-ab-2026.md`

---

## 1. 배경 및 문제 정의 (Why)

`exp19`에서 `GPT-6.2 medium` 기준 `ah`와 순정 `Codex CLI`는 고난도 9과제 중 정확히 같은 5과제를 통과하고 같은 4과제(`ssb-ba-baseurl` `6/7`, `ssb-prefect-rec` `2/4`, `tb-git-web` `0`, `fb-xarray-chunks` `9–11/18`)에서 전원 실패했다.

최종 졸업 직후 *"만약 모델만 한 체급 더 높은 `GPT-6.3 Astra (#medium)` (`$8/$40`, 단가 4배)로 올리면 저 4과제가 구제되는가? 그리고 최상위 모델에서도 우리 Rust `ah`가 순정 `Codex CLI` 대비 효율 우위를 유지하는가?"* 라는 추가 질문이 제기되어, `ah-astra` vs `codex-cli-astra` 동시 대결(`8`런)을 수행했다.

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

1. **`run_codex_with_trace` 모델 오버라이드 사전 포착·보강:**
   - 실행 전 코드 점검에서 `bench/run_exp15_interleaved_latency_audit.py`의 `run_codex_with_trace`가 `MODEL_ID = "gpt-6.2-sol"`로 하드코딩되어 있음을 발견했다. 그대로 돌렸으면 `ah`만 `6.3 Astra`고 `Codex CLI`는 `6.2`로 도는 비교 오염이 생길 뻔했다.
   - `model_id`, `model_key`, `effort` 선택 인자를 하위 호환으로 추가하고 양쪽 CLI 모두 1턴 스모크(`ah` `866` tok / `2.6s`, `Codex CLI` `19,149` tok) 통과를 확인한 뒤 본 실험에 들어갔다.
2. **동일 조건 (`#medium`) · 2자 동시 실행 (`--workers 2`) · 무누수 이미지 정리:**
   - `exp19`와 동일한 추론 강도(`medium`), `bwrap` 클린룸, 보정된 `compute_codex_overlap_aware_breakdown`, 과제 종료 즉시 개별 Docker 이미지 삭제 규약을 유지했다.

---

## 3. 핵심 구현 요약 (How)

- `bench/run_exp15_interleaved_latency_audit.py`: `run_codex_with_trace`에 `model_id`, `model_key`, `effort` 선택 인자 추가.
- `bench/run_exp24_gpt63_astra_rescue.py`: `exp19` 전원 FAIL 4과제 전용 `ah-astra` (`async_bash=true`, `shadow_verify=false`) vs `codex-cli-astra` 동시 실행기 작성.

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 4.1. `exp24` `8`런 실측 결과 (`stderr` `0`건, 잔류 이미지 `0`건, 누적 `1,246`트라이얼)

| 비교군 (동일 4과제 합산) | 통과율 (구제) | 총시간 | LLM 시간 | 도구 대기 | 총스텝 | 평균 피크 | 평균 `tok/s` | 총비용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ah-astra`** (`gpt-6.3-astra#medium`) | `0/4` (`0`구제) | `684.9s` | **`505.7s`** | `152.9s` | **`67`** | **`17,260`** | `31.0` | **`$1.5437`** |
| `codex-cli-astra` (`gpt-6.3-astra#medium`) | `0/4` (`0`구제) | **`600.3s`** | `536.1s` | `56.5s` | `83` | `28,786` | `31.1` | `$2.1407` |

- **구제율 `0 / 4 (0.0%)`의 명확한 교훈:**
  - `ssb-ba-baseurl` (`6/7`), `ssb-prefect-rec` (`2/4` — 자연키 sequential/same-batch 2건), `tb-git-web` (`reward=0`), `fb-xarray-chunks` (`F2P 9/18, P2P 101/101`) 모두 `GPT-6.2`와 정확히 같은 벽에서 양쪽 하네스가 나란히 멈췄다.
  - 단가가 4배인 `GPT-6.3 Astra (#medium)`로 자동 승격해도 비용만 `2.3배` (`$0.6731 → $1.5437`) 늘고 구제는 `0`건이므로, **실전 자동 승격은 `DeepSeek Flash` → `GPT-6.2 medium` 2단으로 종결하고 `GPT-6.3 Astra (#medium)` 자동 3단 승격은 `DROP`** 한다.
- **최상위 모델에서도 일관된 Rust `ah` 효율 우위:**
  - `ah-astra`가 순정 `codex-cli-astra` 대비 **비용 `-27.9%` (4/4 전승) · 평균 피크 `-40.0%` (4/4 전승, `tb-git-web` `-72.2%`, `fb-xarray-chunks` `-60.0%`) · 스텝 `-19.3%` (4/4 전승) · LLM 시간 `-5.7%` (3/4 과제 벽시계 승)** 를 달성했다.
  - 오버랩 보정 순수 `tok/s`도 **`31.0` vs `31.1 tok/s`** 로 완전 동률이 재확인되었다.
- **검증 (`exit 0`):** `/` 여유 `838 GB`, 잔류 `exp24` Docker 이미지 `0`건, Full Check (`git diff --check`, `cargo fmt --check`, `cargo clippy -D warnings`, `cargo test --workspace`, `audit_docs.py --strict`, `bench/tests`, `bench/ab.py doctor`) 전수 통과.
