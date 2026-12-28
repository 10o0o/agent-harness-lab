# 재사용형 다중 데이터셋 · 부품 분해 A/B 벤치마크 프레임워크 (`bench/`)

`OpenCode` 하네스 전체와 개별 부품(`explore` 협업, 설계·구현 `evaluator`, `edit-lint`·`stuck-detector`, `worker-strong` 승격, 로컬 미커밋 `WORKTREE` vs `HEAD`)의 실효성을 코드 수정 없이 **명령 한 줄과 선언형 JSON 스위트**로 검증하는 격리 벤치마크 프레임워크입니다.

## 1. 아키텍처 (Host-Harness / Container-Runtime Split)

- **호스트 `bwrap` 클린룸 (`core/`):** `dotfiles` 원본을 전혀 건드리지 않고 매 Trial의 격리 `$HOME`에만 단일 변인 오버라이드(`overrides.py`)를 적용해 에이전트 루프, 병렬 Git Worktree, 다단계 파이프라인(`plan` → 선택 `plan-eval` → `orchestrator`), `pre_final_review` / `post_final_review` 2시점 스냅샷(`snapshots.py`), SQLite `session_v2` 세션 트리 단가 정산(`ledger.py`)을 구동합니다.
- **컨테이너 런타임 (`adapters/`):** LLM 인증 정보를 컨테이너에 마운트하지 않고, 과제별 빌드·테스트 실행과 숨김 패치 채점(`Judge`)만 Docker 컨테이너에서 격리 수행합니다. `tbench`와 `polyglot` 6개 언어 테스트 실행은 호스트 `docker.sock`을 노출하지 않는 Trial 전용 Unix 소켓 브리지(`SocketCommandBridge`)로 안전하게 중계합니다.
- **모델 프로파일 스왑 (`profiles.json`) & `PAUSED_QUOTA`:** 실험 스위트(비교 변인)와 모델 배정(`canonical` · `no-claude` · `openai-go`)을 분리했습니다. 루트 또는 자식 서브에이전트 세션에서 업스트림 쿼터 소진이 감지되면 `0`토큰 실패를 원장에 오염시키지 않고 즉시 `PAUSED_QUOTA`(종료 코드 `2`) 체크포인트로 안전 종료합니다.
- **오컴 판정기 (`core/verdict.py`):** 기준선 대비 **해결률 상승** 또는 **동급 이상 해결률 + `Cost-of-Pass($)` `15%` 이상 절감(대응 부트스트랩 95% CI 하한 `> 0%`)** 을 충족할 때만 `ADOPT`, 그 외는 `KEEP_SIMPLER`로 자동 판정합니다.

## 2. 플러그형 데이터셋 어댑터 8종 (`bench/adapters/`)

모든 어댑터는 시드 고정 층화 샘플링(`--preset quick | core | full`)을 지원합니다.

| 어댑터 | 런타임 | 데이터 소스 | `quick` / `core` / `full` | 검증 초점 |
| :--- | :--- | :--- | :--- | :--- |
| `swebench` | Docker | `princeton-nlp/SWE-bench_Verified` (HF 자동 캐시 + 공식 `sweb.eval.x86_64` 컨테이너 채점) | `4` / `18` / `500` | 실제 대형 OSS 탐색(`explore`), 멀티 파일 버그 수정, 리뷰 구제율 |
| `swebench_pro` | Docker | `ScaleAI/SWE-bench_Pro` (`V2` Harbor Docker 채점) | `6` / `10` / `51+` | 다국어 대형 엔터프라이즈 저장소 멀티 파일 구현 |
| `swebench_live` | Docker | `SWE-bench-Live/SWE-bench-Live` (2025년 컷오프 이후 최신 PR + Docker 채점) | `4` / `10` / 전체 | 학습 컷오프 이후 실전 PR 해결력 및 1차 단일 승격 검증 |
| `featurebench` | Docker | `LiberCoders/FeatureBench` (`lite` 스플릿 + `mask_patch` F2P/P2P Docker 채점) | `4` / `10` / `30` | `480`–`1,097`줄 멀티 파일 신규 기능 구현 |
| `polyglot` | Docker | `Aider-AI/polyglot-benchmark` (`cpp`, `go`, `java`, `javascript`, `python`, `rust` 6개 국어 전체) | `6` / `18` / `225` | 6개 언어 난이도 변별, 사후 가드(`edit-lint`), `worker-strong` 승격 |
| `tbench` | Docker | `Terminal-Bench / Harbor` (`task.toml` + `instruction.md` 및 레거시 `task.yaml` 지원, `tbench-exec` 소켓 브리지) | `4` / `15` / 전체 | 컨테이너 OS·빌드·디버깅 종단간 실전 수행력 |
| `git_history` | Offline | `dotfiles` 400+ 파일 실제 커밋 스냅샷 (`GIT_HISTORY_MANIFEST`로 임의 로컬 저장소 확장 가능) | `1` / `2` / 전체 | Docker 없이 오프라인 대형 저장소 탐색·다중 파일 리팩터링 회귀 |
| `cleanroom` | Offline | 내장 35파일 3계층 모노레포 (`fixtures.py` + 숨김 `oracle_tests.py`) | `3` / `6` / `6` | 1초 내 오프라인 스모크 및 단위 계약 회귀 |

## 3. 4대 직교 실험 스위트 (`bench/experiments/`)

| 스위트 | 비교군 (Arms) | 핵심 검증 질문 |
| :--- | :--- | :--- |
| `suite1_explore_collab` | `plan-explore-off`, `plan-explore-on`, `build-direct`, `build-soft-hint`, `build-hard-brake` | `plan`과 `build` 양쪽에서 `explore` 협업·소프트 힌트·하드 브레이크의 실제 비용·정확도 효과 |
| `suite2_evaluator_2x2` | `run-plan-eval-off`, `run-plan-eval-on` (2런 → 스냅샷 분해 4셀 `[0,0]`·`[0,1]`·`[1,0]`·`[1,1]`) | 설계 리뷰와 구현 리뷰 각각의 실패 구제 건수(`Rescued`), 오탐 개입(`Regressed`), 한계 비용(`\$`) |
| `suite3_worker_and_guards` | `vanilla-flash`, `thin-flash-guards`, `orchestrator-flash-only`, `orchestrator-with-escalation` | 저가 Flash 단독 대비 초경량 사후 가드, 병렬 Worktree, `worker-strong` 승격 래더의 순수 기여도 |
| `suite4_e2e_leaderboard` | `vanilla-frontier`, `vanilla-flash`, `thin-harness-2track` | 3대 공개 벤치마크 최종 E2E 통과율 및 `Cost-of-Pass(\$)` 리더보드 |
| `suite5_flash_model_showdown` | `flash-deepseek-v4.1`, `flash-glm-5.3`, `flash-qwen-3.8`, `flash-mimo-v2.6`, `flash-minimax-m3.1` | 초저가(`<= \$0.15/1M`) Flash 워커 5종 동등 하네스 효율·통과율 대전 ([종합 리포트](results/FLASH_AND_HARNESS_CAMPAIGN_20261227.md)) |

## 4. 자주 쓰는 실행 명령

```bash
# 0. 환경·Docker·격리 $HOME·어댑터 5종 사전 점검 (LLM 토큰 소비 0)
python3 bench/ab.py doctor --check-docker
python3 bench/ab.py list

# 1. 커밋 전 로컬 수정본(WORKTREE) vs 현재 HEAD 즉시 비교
python3 bench/ab.py quick-diff --dataset cleanroom --preset quick --model-profile openai-go --dry-run
python3 bench/ab.py quick-diff --dataset cleanroom --preset quick --model-profile openai-go

# 2. 4대 스위트 × 3대 공개 벤치 실행 (중단·PAUSED_QUOTA 시 동일 명령으로 자동 이어받기)
python3 bench/ab.py run --suite suite1_explore_collab --dataset swebench --preset quick --model-profile openai-go --max-cost-usd 5.0
python3 bench/ab.py run --suite suite2_evaluator_2x2 --dataset polyglot --preset quick --model-profile openai-go
python3 bench/ab.py run --suite suite3_worker_and_guards --dataset tbench --preset quick --model-profile openai-go
python3 bench/ab.py run --suite suite4_e2e_leaderboard --dataset swebench --preset core --model-profile canonical

# 3. 기존 및 신규 raw_runs.jsonl에서 오컴 판정 + 2×2 리포트 재생성
python3 bench/ab.py report bench/results/controlled-4arm-20261227/raw_runs.jsonl

# 4. 단위 및 계약 테스트 실행
python3 -m unittest discover -s bench/tests -p 'test_*.py'
```
