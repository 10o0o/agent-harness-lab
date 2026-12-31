# 재사용형 다중 데이터셋 · 3계층 하네스 A/B 벤치마크 프레임워크 (`bench/`)

`baekji` (구 코드명 `ah`), `Codex CLI`, `@deepseek-ai/dsh`, `OpenCode`, `Pi` (`pi-lean v1.5`)를 동일 `bwrap` 클린룸과 100% 결정론적 오라클 위에서 정량 비교하는 벤치마크 프레임워크 및 **누적 `1,694`트라이얼 실측 원장**입니다. 제3자 재현을 위한 공식 `Harbor 0.32.0` 실전 검증 어댑터(`harbor_baekji_agent.py`, `3/3` 라이브 교차검증 완료)와 순수 파이썬 SVG 차트 생성기(`generate_oss_charts.py`)도 포함합니다.

---

## 1. 아키텍처 & 디렉터리 구조 (Host-Harness / Container-Runtime Split)

```text
bench/
├── ab.py                     # 선언형 다중 스위트·어댑터 A/B CLI
├── harbor_baekji_agent.py    # 공식 Harbor 0.32.0 BaseInstalledAgent 어댑터 (+ harbor/)
├── generate_oss_charts.py    # 순수 파이썬 OSS 공개용 SVG 차트 생성기 (+ assets/)
├── run_footprint_bench.py    # 4대 하네스 기초 체급 · 1턴 프롬프트 세금 실측
├── run_l1_micro_eval.py      # L1 6대 행동 불변식 & L2 pass@k / pass^k (Docker 0 GB)
├── run_l3_multiturn_eval.py  # L3 3턴 요구사항 피벗 세션 연속성 평가 (Docker 0 GB)
├── run_stage2_gpt62_ab.py    # GPT-6.2 직렬(workers=1) baekji vs Codex CLI 대조
├── run_overnight_fullsplit.py# Full-Split 무편집 봉쇄 러너 (baekji vs 공식 dsh)
├── core/                     # 공용 러너(baekji/codex/dsh)·치팅 봉쇄·위생·원장·통계 엔진
├── adapters/                 # 11종 데이터셋 어댑터 (+ 루트 픽스처 fixtures/fullstack_*)
├── harbor/                   # Harbor 컨테이너용 정적 musl 설치 템플릿
├── experiments/              # 선언형 5대 실험 스위트 정의 JSON
├── archive/                  # 과거 일회성 실험 스크립트 23종 보존 (1,694트라이얼 재현 근거)
├── tests/                    # 프레임워크·어댑터·Harbor 단위 테스트
└── results/                  # 누적 1,694트라이얼 실측 원장 및 원시 트레이스
```

- **호스트 `bwrap` 클린룸 (`core/`):** 호스트 워크스페이스·설정을 완전히 격리한 임시 `$HOME`에서 에이전트 루프를 구동하며, 공용 러너(`baekji_runner.py`, `codex_runner.py`, `dsh_runner.py`), 3중 치팅 봉쇄(`cleanroom_net.py`), 디스크·이미지 위생(`runtime_hygiene.py`), 단일 변인 오버라이드(`overrides.py`), 스냅샷(`snapshots.py`), 원장 정산(`ledger.py`)을 통일 규격으로 제공합니다.
- **컨테이너 런타임 (`adapters/`):** LLM 인증 정보를 컨테이너에 마운트하지 않고, 과제별 빌드·테스트 실행과 숨김 패치 채점(`Judge`)만 Docker 컨테이너에서 격리 수행합니다. `tbench`와 `polyglot` 6개 언어 테스트 실행은 호스트 `docker.sock`을 노출하지 않는 Trial 전용 Unix 소켓 브리지(`SocketCommandBridge`)로 중계하며, 과제 종료 직후 해당 벤치 이미지만 개별 삭제해 호스트 디스크 순증가 `0 GB`를 유지합니다.
- **모델 프로파일 스왑 (`profiles.json`) & `PAUSED_QUOTA`:** 실험 스위트와 모델 배정(`canonical` · `no-claude` · `openai-go` · `openai-vercel` · `flash-cross` · `vercel-only`)을 분리하고, 업스트림 쿼터 소진 시 `0`토큰 실패 오염 없이 즉시 `PAUSED_QUOTA`(종료 코드 `2`) 체크포인트로 안전 종료합니다.
- **통계 판정기 (`core/verdict.py`):** 대응 부트스트랩 95% CI(`paired_outcome_and_cop_ci`), Exact McNemar `p`, 그리고 반복 시행 일관성 지표(`compute_pass_at_k`, `compute_pass_pow_k`, `summarize_repeated_trials`)를 제공합니다.

---

## 2. Docker `0 GB` 3계층 하네스 전용 평가 스택 (L1 · L2 · L3)

대형 Docker 벤치마크의 긴 대기시간과 단발(`k=1`) 착시를 보완하기 위해 구축한 초고속 하네스 전용 검증 계층입니다.

| 계층 | 러너 / 모듈 | 목적 및 검증 항목 | 소요 / 비용 |
| :---: | :--- | :--- | :--- |
| **L1** | `run_l1_micro_eval.py` (`harness_micro`) | 6대 하네스 행동 불변식(다중 패치 원자성 · `.env` 카나리 시크릿 유출 `0`건 · 650줄 경계 읽기 · `15s` 비동기 `bash` 분리 · 모놀리식 테스트 선택 의존성 회피 · 안전 캐시 정리) | 약 `51s` / `$0.0045` (`k=1` Flash) |
| **L2** | `core/verdict.py` (`--k 3`) | 비편향 `pass@k` · `pass^k` 일관성 및 Flaky 과제 탐지 (실제 `L1 k=3`에서 `baekji` `HTTP 429` 재시도 누락 적발·수정) | 약 `2–3m` / `$0.014–$0.03` |
| **L3** | `run_l3_multiturn_eval.py` | 동일 `fullstack_v2` 워크스페이스 + 단일 `--session` 3연속 요구사항 피벗(Turn 1 멱등성·아웃박스 → Turn 2 `422` 스키마·`/outbox`·`lastConflictOrderId` → Turn 3 3계층 `X-Correlation-Id`), 누적 무회귀 + KV-Cache 유지율 측정 | 약 `1.5–5m` / `$0.013–$0.23` |

---

## 3. 플러그형 데이터셋 어댑터 11종 (`bench/adapters/`)

레지스트리(`adapters/__init__.py`) 등록 `10`종 + `Senior SWE-bench` 어댑터 `1`종으로 구성됩니다.

| 어댑터 | 런타임 | 데이터 소스 | 규모 (`quick` / `core` / `full`) | 검증 초점 |
| :--- | :--- | :--- | :--- | :--- |
| `harness_micro` | Offline (Docker `0 GB`) | 내장 6대 하네스 행동 불변식 픽스처 (`adapters/harness_micro.py`) | `3` / `6` / `6` | 1분 CI 회귀 게이트, 시크릿·비동기·가드레일 불변식 |
| `fullstack_v2` | Offline (Docker `0 GB`) | 내장 Python SQLite WAL + HTTP + Node 22 ESM 3계층 모노레포 (`fullstack_fixtures.py`) | `2` / `4` / `4` | 결제 멱등성·아웃박스, 테넌트 IDOR/CSRF, ETag OCC, 키셋 커서·XSS |
| `cleanroom` | Offline (Docker `0 GB`) | 내장 35파일 3계층 모노레포 (`fixtures.py` + 숨김 `oracle_tests.py`) | `3` / `6` / `6` | 초고속 오프라인 스모크 및 단위 계약 회귀 |
| `git_history` | Offline (Docker `0 GB`) | `dotfiles` 400+ 파일 실제 커밋 스냅샷 (`GIT_HISTORY_MANIFEST` 확장) | `1` / `2` / 전체 | 오프라인 대형 저장소 탐색·다중 파일 리팩터링 회귀 |
| `senior_swebench` | Docker (Harbor) | Snorkel AI `Senior SWE-bench` (`adapters/senior_swebench.py`, 50과제 로컬 캐시) | 선택 실행 (`50`과제) | 증상 기반 시니어 디버깅·설계 (`prefect`, `better-auth`, `electric`, `firezone`) |
| `featurebench` | Docker | `LiberCoders/FeatureBench` (`lite` Lv1/Lv2 + `mask_patch` F2P/P2P 채점) | `4` / `10` / `30` | `480`–`1,097`줄 멀티 파일 신규 기능 구현 |
| `tbench` | Docker (`tbench-exec`) | `Terminal-Bench 2.0 / Harbor` (`task.toml` + `instruction.md`) | `4` / `15` / `89` | OS·빌드·분산·시스템·컴파일러 종단간 실전 수행력 |
| `swebench_pro` | Docker | `ScaleAI/SWE-bench_Pro` (`V2` Harbor Docker 채점) | `6` / `10` / `642` (Hard `51`) | 다국어 대형 엔터프라이즈 저장소 멀티 파일 아키텍처 수정 |
| `swebench_live` | Docker | `SWE-bench-Live/SWE-bench-Live` (최신 월간 커밋 PR) | `4` / `10` / 전체 | 학습 컷오프 이후 오염 `0%` 실전 PR 해결력 |
| `polyglot` | Docker (`polyglot-test`) | `Aider-AI/polyglot-benchmark` (`cpp`, `go`, `java`, `javascript`, `python`, `rust`) | `6` / `18` / `225` | 6개 언어 난이도 변별, 소유권·라이프타임·동시성 검증 |
| `swebench` | Docker | `princeton-nlp/SWE-bench_Verified` (공식 컨테이너 채점) | `4` / `18` / `500` | 레거시 대형 OSS 버그 수정 기준선 |

---

## 4. 누적 `1,694`트라이얼 주요 벤치마크 결과 요약 (`baekji` 중심)

| 실험 | 벤치셋 / 조건 | 비교군 | 핵심 실측 결과 | 상세 보고서 |
| :--- | :--- | :--- | :--- | :--- |
| **`exp18`** (`12`런) | 3과제 4-Way (`GPT-6.2 #medium`) | `baekji` vs `pi-lean v1.5` vs `Codex CLI` | `12/12 PASS` · 고정 오버헤드 `0.11s`(200배 축소) · `pi-lean` 대비 시간 `-14.5%`/비용 `-12.5%` · `Codex CLI` 대비 비용 `-33.7%` | [20-exp18](../docs/research/20-exp18-rust-harness-vs-pi-and-codex-2026.md) |
| **`exp19`** (`30`런) | Hard 9과제 (`Senior-SWE` · `TB-2.0` · `FeatureBench`) | `baekji` vs `Codex CLI` | 해결률 `5/9` 동률 · `baekji` 비용 `-36.1%`(PASS `-50.2%`) · 피크 `-42.2%`(9/9 전승) · `async_bash=true` 확정 | [21-exp19](../docs/research/21-exp19-hard-discriminating-ab-2026.md) |
| **`exp20`–`21b`** (`45`런) | 비-OpenAI 와이어 · `ShadowVerifier` · `15s` 플로어 OFAT | `OpenCode Go` · `Vercel` · `baekji` | `25/25 PASS` · Vercel 캐시 `96.0%` · `shadow_verify=false` `DROP` · `15.0s` 단일 플로어 최적 확정 | [22–23b](../docs/research/23b-exp21b-codex-overlap-correction-and-causal-detach-ab-2026.md) |
| **`exp22`–`23`** (`21`런) | `fullstack_v2` 4과제 + Rust 3과제 (`FFI`/`unsafe`/`lifetime`) | `baekji (Flash/GPT-6.2)` vs `Codex CLI` | `21/21 PASS` · `fullstack_v2` 시간 `-7.0%`/비용 `-28.6%`/피크 `-53.7%` · Rust 비용 `-23.0%`/피크 `-56.3%` | [24–25](../docs/research/25-exp23-rust-target-mini-validation-2026.md) |
| **`exp24`–`27`** (`26`런) | `GPT-6.3 Astra` (`#medium`→`#max`) + `prompt.rs` 카나리아 | `baekji` vs `Codex CLI` | `prompt.rs` 1줄 보정 `KEEP`(비용 `-26.6%`) · `#max` 대칭 대결에서 `baekji` 비용 `-49.8%` · 피크 `-54.8%` · 스텝 `-50.8%` 완승 | [26-exp24](../docs/research/26-exp24-gpt63-astra-rescue-ab-2026.md) |
| **`exp28`** (`97`런) | L1 (`k=1`/`k=3`) · L3 (3턴) · `fullstack_v2` · Hard 3과제 (`DeepSeek v4.1 Flash`) | `baekji` vs `opencode-vanilla` | `L1 k=3`에서 `HTTP 429` 재시도 결함 적발·복구(`pass^3 66.7%→100.0%`) · L1 피크 `-65.2%`/비용 `-46.3%` · L3 시간 `-12.9%`/피크 `-27.2%` · **Hard 3과제 `3/3` 원샷 완승** vs `opencode-vanilla` `1/3` (`#max` 구제 후 `2/3`) | [27-exp28](../docs/research/27-exp28-l1-l3-and-deepseek-baekji-vs-opencode-2026.md) |
| **`exp29`** (`31`런) | L1 · L3 · 극한 벤치 (`DeepSeek v4.1 Flash`, `OpenCode Go ↔ Vercel` 폴백) | **`baekji` vs 공식 `dsh`** | L1 시간 `-17.1%`/피크 `-63.5%`/비용 `-32.4%` · L3 시간 `-31.3%`/피크 `-35.5%`/비용 `-37.0%` · `FeatureBench Lv2` 위양성 버그 적발·패치 및 보상 해킹 포렌식 | [28-exp29](../docs/research/28-exp29-extreme-baekji-vs-dsh-2026.md) |
| **`exp30`** (`10`런) | **3중 치팅 봉쇄** 후 청정 극한 7과제 통합 (`FeatureBench Lv2` · `Senior-SWE` · `SWE-bench Pro` · `TB-2.0`) | **`baekji` vs 공식 `dsh`** | **`baekji` `3/7 (42.9%)` vs `dsh` `2/7 (28.6%)`** (`fb-pandas-iceberg` Lv2 단독 PASS, `fb-xarray-tree` `32/34` vs `0/34`, `turborepo` `2/3` vs `1/3`) · 시간 **`-21.3%`** · 피크 **`-18.5%`** · 비용 **`-27.8%`** (`7/7` 전 과제 우세) | [29-exp30](../docs/research/29-exp30-anti-cheat-seal-and-clean-baekji-vs-dsh-2026.md) |
| **OSS 캠페인** (`210`런) | 4자 기초 체급 · `Harbor 0.32.0` 라이브 `3/3` · `GPT-6.2` 직렬 L1/L3/극한 · 무편집 Full-Split 77과제 (`v0.0.1` 기준선) · L1 `k=3` (`36`런) | **`baekji` vs `Codex CLI` / 공식 `dsh`** | 기동 **`2.1 ms`** · RSS **`6.9 MB`** · 1턴 **`985`/`1,202` tok** · Harbor `3/3` 일치 · GPT-6.2 L1 비용 **`-62.2%`** · `v0.0.1` 77과제 `41/77` vs `43/77` (`TB-40` `29/40` 동률) · L1 `k=3` **`pass^3 100%`** vs `dsh` `13/18` (`429` 5건 중단) | [30-oss-campaign](../docs/research/30-oss-launch-fullsplit-and-footprint-campaign-2026.md) |
| **`exp34` (`v0.0.4`)** (`77`런) | **단일 동결 `baekji v0.0.4` (`240k` 캡)** 무편집 77과제 전수 재실측 + 1:1 프로바이더 매칭 (`Senior SWE-25` · `SWE-Live-12` · `TB-2.0 40`) | **`baekji v0.0.4` vs 공식 `dsh`** | **`44/77 (57.1%)` vs `43/77 (55.8%)`** (`p=1.000`, `SSB` **`11/25` vs `9/25`**, `Live` **`6/12` vs `5/12`**, `TB-40` `27/40` vs `29/40`) · 피크 **`-14.2%`** · 총비용 **`-38.1%`** (100% 프로바이더 일치 65과제 **`-36.3%`**) | [31-exp34](../docs/research/31-exp34-v004-fullsplit77-single-binary-vs-dsh-2026.md) |

---

## 5. 선언형 실험 스위트 (`bench/experiments/`)

| 스위트 | 비교군 (Arms) | 핵심 검증 질문 |
| :--- | :--- | :--- |
| `suite1_explore_collab` | `plan-explore-off`, `plan-explore-on`, `build-direct`, `build-soft-hint`, `build-hard-brake` | `plan`·`build`에서 `explore` 협업·소프트 힌트·하드 브레이크의 비용·정확도 효과 |
| `suite2_evaluator_2x2` | `run-plan-eval-off`, `run-plan-eval-on` (2런 → 스냅샷 분해 4셀) | 설계 리뷰와 구현 리뷰 각각의 실패 구제(`Rescued`), 오탐(`Regressed`), 한계 비용 |
| `suite3_worker_and_guards` | `vanilla-flash`, `thin-flash-guards`, `orchestrator-flash-only`, `orchestrator-with-escalation` | 저가 Flash 단독 대비 사후 가드, Worktree 분업, `worker-strong` 승격 래더 기여도 |
| `suite4_e2e_leaderboard` | `vanilla-frontier`, `vanilla-flash`, `thin-harness-2track` | 공개 벤치마크 최종 E2E 통과율 및 `Cost-of-Pass($)` 리더보드 |
| `suite5_flash_model_showdown` | `flash-deepseek-v4.1`, `flash-glm-5.3`, `flash-qwen-3.8`, `flash-mimo-v2.6`, `flash-minimax-m3.1` | 초저가(`<= $0.15/1M`) Flash 워커 5종 동등 하네스 효율·통과율 대전 ([종합 리포트](results/FLASH_AND_HARNESS_CAMPAIGN_20261227.md)) |

---

## 6. 자주 쓰는 실행 명령

```bash
# 0. 환경·격리 $HOME·어댑터 10종 사전 점검 (LLM 토큰 소비 0)
python3 bench/ab.py doctor
python3 bench/ab.py list

# 1. L1 초고속 행동 마이크로 회귀 (Docker 0 GB, Flash k=3 일관성 검증)
python3 bench/run_l1_micro_eval.py --arms ah-flash,oc-flash --k 3 --workers 3 --out-dir bench/results/l1-micro-run

# 2. L3 3턴 멀티턴 요구사항 변경 & 세션 연속성 평가 (Docker 0 GB)
python3 bench/run_l3_multiturn_eval.py --harness rust --model-spec opencode-go/deepseek-v4.1-flash#high --model-key opencode-go/deepseek-v4.1-flash
python3 bench/run_l3_multiturn_eval.py --harness opencode --model-spec opencode-go/deepseek-v4.1-flash#high --model-key opencode-go/deepseek-v4.1-flash

# 3. fullstack_v2 4과제 전체 (Docker 0 GB) 및 Hard 3과제 (과제별 이미지 자동 정리)
python3 bench/archive/run_exp22_p02_fullstack_v2.py --arms ah-flash,oc-flash --workers 2
python3 bench/archive/run_exp28_deepseek_hard_ab.py --workers 2

# 4. 선언형 스위트 실행, 4자 기초 체급, SVG 재생성 및 단위 테스트
python3 bench/ab.py run --suite suite4_e2e_leaderboard --dataset swebench --preset core --model-profile canonical
python3 bench/run_footprint_bench.py --runs 15
python3 bench/generate_oss_charts.py
python3 -m unittest discover -s bench/tests -p 'test_*.py'

# 5. 제3자 공식 Harbor 0.32.0 재현 (`bench/harbor_baekji_agent.py`)
PYTHONPATH=. harbor run --dataset terminal-bench@2.0 --agent bench.harbor_baekji_agent:BaekjiAgent --model opencode-go/deepseek-v4.1-flash#high
```

---

## 7. 다음 단계 비포화 극한(Non-Saturated) 벤치마크 후보

단발 `100%` 천장에 막히지 않는 `30%–65%` 변별 구간 확보를 위해 이미 로컬에 캐시된 미사용 고난도 후보군:
1. **`FeatureBench Lv2`:** 다중 파일 신규 기능 백지 구현 (`xarray` `test_treenode.lv2`, `pandas` `test_iceberg.lv2` 등)
2. **`Senior SWE-bench` 미시행 `47`과제:** Elixir(`electric`), Rust(`firezone`), TS(`better-auth`), Python(`prefect`) 실전 시니어 티켓
3. **`SWE-bench Pro` Hard `51`과제:** 대형 멀티파일 아키텍처 변경 + 네트워크 격리
4. **`Terminal-Bench 2.0` 극한군:** `fix-ocaml-gc`, `write-compressor`, `llm-inference-batching-scheduler` 등
5. **`SWE-bench Live` 최신 월간 PR:** 모델 컷오프 이후 신규 커밋 필터링(학습 노출 `0%`)
