# L3 Multi-Turn Evolving Requirements Eval (`codex` · `openai-codex/gpt-6.2-sol#medium`)

| Turn | 요구사항 단계 | 누적 오라클 | 당락 | 시간 | 스텝 | 피크 컨텍스트 | 캐시 적중률 | 비용 |
| :---: | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| `1` | Turn 1: Idempotency + Outbox + CheckoutStore | `T1=PASS` | **PASS** | `148.4s` | `12` | `30,005` | `92.8%` | `$0.1326` |
| `2` | Turn 2: Pivot (422 schema + /outbox API + lastConflictOrderId) | `T1=PASS · T2=PASS` | **PASS** | `47.2s` | `17` | `41,822` | `93.3%` | `$0.1943` |
| `3` | Turn 3: Cross-layer X-Correlation-Id propagation | `T1=PASS · T2=PASS · T3=PASS` | **PASS** | `59.2s` | `22` | `50,020` | `94.4%` | `$0.2594` |

> [!NOTE] `codex exec resume`은 `turn.completed` 및 세션 JSONL에 세션 시작 시점부터의 **누적** 스텝·토큰·비용을 기록한다.
> 따라서 3턴 합계 실사용량은 Turn 3 누적치 기준 **총 22스텝(`12 + 5 + 5`), 총비용 `$0.2594`(`$0.1326 + $0.0617 + $0.0651`), 3턴 피크 `50,020` tok, 총시간 `254.8s`** 이다.
> 대조군 `baekji` (`bench/results/l3-multiturn-eval-smoke`): **총 21스텝(`10 + 5 + 6`), 총비용 `$0.2308` (`-11.0%`), 3턴 피크 `24,231` tok (`-51.6%`), 총시간 `306.3s`**.
