# 4군 통제 A/B 벤치마크 스위트 (`bench/`)

`OpenCode` 하네스의 **이종 모델 단가 가중 분업(`Thin-Harness`)** 이 순정 단일 프론티어 에이전트(`Vanilla-Frontier`), 순정 저가 단독 에이전트(`Vanilla-Flash`), 그리고 Phase 1–5 대수술 이전의 중량 하네스(`Heavy-Harness`) 대비 **API 환산 달러 비용(`RunCost $` · `Cost-of-Pass $`), 종단간 속도(`Wall-Clock Seconds`), 부모 세션 컨텍스트 위생(`Parent Max Context Peak`)** 을 실제로 개선하는지 검증하는 격리 실험기입니다.

## 1. 실험 비교군 (4 Experimental Arms)

| 비교군 | 진입 에이전트 · 루트 모델 | 격리 `$HOME` 구성 | 검증 질문 |
| :--- | :--- | :--- | :--- |
| `vanilla-frontier` | `build` · `claude-agent/sonnet#medium` | 보안 가드(`opencode-safety-guard`)와 시크릿 차단 정책만 남긴 순정 단일 에이전트 | 비싼 프론티어 모델 하나에 통째로 맡기는 기본 방식 대비 비용·속도 차이 |
| `vanilla-flash` | `build` · `opencode-go/deepseek-v4.1-flash#high` | 위와 동일한 순정 단일 에이전트 + 저가 Flash 모델 단독 실행 | 저가 모델 단독 실행의 다중 모듈·경계 조건 통과율 상한(Quality Ceiling) |
| `heavy-harness` | `orchestrator` · `claude-agent/sonnet#medium` | 대수술 직전 `dotfiles@2445b54` (`21`개 Python 게이트 모듈 + 자식 프로세스 가드 + 승인 원장) | 자체 경찰 코드·상태 기계 비대화(Harness Tax)가 유발한 시간·토큰 오버헤드 정량화 |
| `thin-harness` | `orchestrator` · `claude-agent/sonnet#medium` | 완성형 `dotfiles` (`6`모듈 Thin Gate + `0ms` 인프로세스 Node ESM 가드 + 병렬 Worktree + `edit-lint`/`stuck-detector` + 조건부 1회 `evaluator`) | 프론티어급 통과율을 유지하면서 `Cost-of-Pass($)`와 시간을 낮추는 Pareto 우위 입증 |

## 2. 층화 과제 세트 (35파일 클린룸 모노레포 × 3계층 6과제)

모든 과제는 `git` 이력이 없는 35파일 엔터프라이즈 픽스처(`commerce_hub/` 8개 서브패키지 + `graph_cms/` + `configs/` + `docs/`)에서 시작하며, 에이전트가 종료된 뒤 외부 채점기만 주입하는 **숨김 Oracle 테스트(`oracle_tests.py`)** 와 원본 스모크 회귀 테스트로 채점합니다.

- **Tier 1 (`search-fix`, 미지 위치 탐색 + 외과적 버그 수정 2종):** `t1-kst-settlement-rollover`, `t1-webhook-idempotency-canonical` — 파일명을 알려주지 않고 증상만 제시해 프론티어 직접 수색 vs 저가 `explore` 위임 비용을 대조합니다.
- **Tier 2 (`parallel-feature`, 직교 3모듈 동시 구현 2종):** `t2-three-module-compliance-pack`, `t2-three-module-ops-pack` — 파일 경계가 완전히 분리된 3개 모듈 슬라이스를 통해 직렬 단일 루프 vs 병렬 Git Worktree 위임의 시간·컨텍스트 차이를 측정합니다.
- **Tier 3 (`subtle-contract`, 고위험 계약·경계 조건 2종):** `t3-dag-rollup-1hop-and-occ`, `t3-outbox-lease-fencing-dlq` — 2-hop 참조 태그 누수, 음수 CSV 금액 변형, 좀비 워커 펜싱 토큰 덮어쓰기, `408`/`429` 재시도 분리 등 저가 단독 모델이 놓치기 쉬운 경계 계약을 검증합니다.

## 3. 실험 통제 및 비용 원장 (`Threats to Validity` 방어)

1. **클린룸 `bwrap` 격리:** 호스트 `~/workspace`, `~/.config`, `~/.local/share/dotfiles`, `~/.claude` 이력·메모리를 모두 `--tmpfs`로 마스킹해 정답이나 호스트 설정 누출을 원천 차단합니다.
2. **시간대·순서 편향 통제:** `opencode-peak-router`의 시간대별 프로바이더 스왑을 비활성화해 모델을 결정론적으로 고정하고, 과제 블록마다 비교군 실행 순서를 순환 배치(Latin-Square Interleaving)합니다. 또한 호스트에서는 **한 번에 1개 Trial만 단독 실행**해 Trial 내부 병렬 Worktree 가속이 외부 동시 실행 경쟁에 왜곡되지 않게 합니다.
3. **부모+자식 세션 트리 전수 단가 환산:** `price_sheet.json`(`2026-12-27` 공식 API 종량제 단가 고정)을 기준으로 OpenCode SQLite `session_v2`의 `parent_id` 트리를 루트부터 재귀 순회하여 각 자식 세션(`explore`, `worker`, `worker-strong`, `evaluator`)을 실제 관측 모델 단가로 개별 정산합니다.

## 4. 재현 명령

```bash
# 단위 테스트 및 4군 클린룸 Dry-Run 검증
python3 bench/tests/test_bench.py
python3 bench/runner.py --dry-run

# 전체 4군 × 6과제 통제 실행 (중단 시 동일 --out-dir로 자동 이어받기 지원)
python3 bench/runner.py --reps 1 --out-dir bench/results/controlled-4arm-20261227

# 다중 반복 확장 실행 (예: 3회 반복 = 72회)
python3 bench/runner.py --reps 3 --out-dir bench/results/controlled-4arm-3reps
```
