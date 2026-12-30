> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# 1,392트라이얼 `exp29`: DeepSeek 공식 하네스(`@deepseek-ai/dsh`) 이중 구독 연동, `baekji` vs `dsh` 정면 대결, 그리고 `FeatureBench Lv2` 위양성 포렌식 회고

## 1. 배경 및 문제 정의 (Why)

`exp28`에서 `baekji`가 `opencode-vanilla`를 전 구간(L1·L3·Hard 3과제) 압도한 뒤, 벤치마크 전략을 **“해당 모델 벤더의 1st-party 최고 하네스 vs `baekji`”** 로 재편했다.

- `GPT` 계열 → `baekji` vs `Codex CLI` (OpenAI 공식)
- `DeepSeek` 계열 → `baekji` vs `@deepseek-ai/dsh` (DeepSeek 공식)

동시에 L1·L3·`fullstack_v2`의 100% 천장을 벗어나 `30%–85%` 변별 구간에서 진짜 하네스 실력 차를 보기 위해 `FeatureBench Lv2`, `Senior SWE-bench` 미시행 Go/Rust 티켓, `SWE-bench Pro`, `Terminal-Bench 2.0` 극한 과제로 `exp29`를 구성하고, `OpenCode Go`와 `Vercel AI Gateway` 두 구독제를 모두 `dsh`에 연동해 한도 소진 시 자동 폴백되도록 설계했다.

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

- **`@deepseek-ai/dsh` (`v0.4.0-rc.2`) 로컬 격리 연동:** 전역 시스템 오염 없이 `~/.local/lib/dsh`에 설치하고, `dsh --profile headless --json --patch <yml>`의 `llm-pi-ai` 플러그인으로 `OpenCode Go`(`openai-completions`, `https://opencode.ai/inference/go/openai/v1`)와 `Vercel AI Gateway`(`anthropic-messages`, `https://ai-gateway.vercel.sh`)를 모두 선언했다. 시크릿은 `apiKeyEnv` 환경변수로만 런타임 주입해 파일 기록 `0`건을 지켰고, `session-telemetry-otel`·`session-title-llm`·`tool-web`은 클린룸 패치로 비활성화했다.
- **3레인 병렬 분산으로 벽시계 2.5–3배 단축:** 호스트 리소스(`디스크 837 GB` · `RAM 18 GiB`) 여유 범위 내에서 3개 레인을 동시 투입하되, 과제 내부에서는 `baekji`와 `dsh`가 항상 동일 프로바이더를 쓰도록 대칭성을 유지하고 레인 간에만 `OpenCode Go`(Lane A)와 `Vercel`(Lane B·C)을 분리해 `429` 경합을 차단했다.
- **트레이스 포렌식을 통한 정직한 무효화:** `fb-xarray-tree`에서 `dsh`가 `87.5s` 만에 `3`스텝으로 `34/34 PASS`한 수치가 지나치게 이상해 트레이스를 즉시 열어봤다. `dsh`가 `ls`만 2번 돌리고 파일을 한 줄도 고치지 않았는데 통과한 **어댑터 위양성 버그**가 적발됐고, 눈감고 넘어가지 않고 Lv2 2과제를 집계에서 무효 제외하고 어댑터를 즉시 고쳤다.

---

## 3. 핵심 구현 요약 (How)

- `configs/dsh-providers.patch.yml` & `bench/core/dsh_runner.py` (`b0143ac`): `dsh` `bwrap` 클린룸 실행기, NDJSON 이벤트·토큰·캐시·비용 파서(`parse_dsh_json_stream`), `OpenCode Go ↔ Vercel` 자동 쿼터 폴백 구현.
- `bench/run_l1_micro_eval.py` & `bench/run_l3_multiturn_eval.py`: `dsh-flash`, `dsh-vercel-flash`, `--harness dsh` (`--session-id` 3턴 연속 세션) 지원 추가.
- `bench/run_exp29_extreme_3way_dsh.py`: 4대 공식 벤치 극한 6과제 러너 + 과제별 Docker 이미지 즉시 삭제(`cleanup_extreme_image`).
- `bench/adapters/featurebench.py` & `bench/tests/test_new_adapters.py`: `build_featurebench_eval_script`를 분리해 `FeatureBench Lv2` 채점 시 빈 `model.patch` 차단(`EMPTY_LV2_MODEL_PATCH`), `git apply /eval/test.patch` 적용, `PYTHONPATH=/testbed` 설정 추가 및 단위 테스트로 고정.

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### `baekji` vs DeepSeek 공식 `dsh` 최종 성적표 (`31` 신규 트라이얼, 누적 `1,392`회)

| 스위트 | `baekji` | DeepSeek 공식 `dsh` | 핵심 격차 (`baekji` 기준) |
| :--- | :--- | :--- | :--- |
| **L1 행동 마이크로 (`12`런)** | **`6/6 PASS`** · `58.3s` · 피크 `2,399` · `$0.0046` | `6/6 PASS` · `70.3s` · 피크 `6,564` · `$0.0068` | 시간 **`-17.1%`** · 피크 **`-63.5%`** · 비용 **`-32.4%`** |
| **L3 3턴 멀티턴 (`6`런)** | **`3/3 PASS`** · `99.5s` · 피크 `27,365` · `$0.0126` | `3/3 PASS` · `144.9s` · 피크 `42,458` · `$0.0200` | 시간 **`-31.3%`** · 피크 **`-35.5%`** · 비용 **`-37.0%`** |
| **극한 유효 4과제 (`8`런)** | **`3/4 (75.0%)`** · `1,373.1s` · 평균 피크 `67,913` · `$0.2453` | **`3/4 (75.0%)`** · `1,631.2s` · 평균 피크 `88,350` · `$0.3225` | **당락 동률** + 시간 **`-15.8%`** · 피크 **`-23.1%`** · 비용 **`-23.9%`** |

### 핵심 배운 점 3가지

1. **`baekji`는 DeepSeek 자사 공식 하네스(`dsh`)와 정면으로 붙어도 해결률 동률 + 전 효율 축(`-16%`–`-64%`) 우세를 입증했다:** 특히 `dsh` 기본 headless 컨텍스트(`6.6k` tok)가 `baekji`(`2.4k` tok)보다 `2.7배` 무겁고, 멀티턴(L3)과 고난도 실전(`ssb-gitea-diff`, `sbp-flipt-go`, `tb-llm-sched`)에서 이 경량성이 그대로 시간·피크·비용 우위로 직결됐다.
2. **유일한 개선 과제 — 초장기 탐색 마비(analysis paralysis):** `ssb-turborepo-prune`에서 `baekji`는 `bash` 89회 동안 탐색만 하다 `apply_patch=0`으로 720초 타임아웃이 났다. 추후 `baekji` 개선 시 *장시간 편집 없는 탐색 스텝이 누적되면 최소 재현 후 첫 패치를 강제 유도하는 가벼운 리마인더*를 실험해 볼 가치가 있다.
3. **벤치마크에서 “너무 쉽게 통과한 결과”는 반드시 트레이스를 열어라:** `fb-xarray-tree` `dsh 87.5s / 3스텝` 이상치를 놓치지 않고 트레이스를 확인한 덕분에 `FeatureBench Lv2`의 `test_patch` 미적용 위양성 버그를 잡아내어 벤치마크 프레임워크 신뢰도를 한 단계 끌어올렸다.
