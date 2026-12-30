# L3 Multi-Turn Evolving Requirements Eval (`openai-codex/gpt-6.2-sol#medium`)

| Turn | 요구사항 단계 | 누적 오라클 | 당락 | 시간 | 스텝 | 피크 컨텍스트 | 캐시 적중률 | 비용 |
| :---: | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| `1` | Turn 1: Idempotency + Outbox + CheckoutStore | `T1=PASS` | **PASS** | `203.8s` | `10` | `17,221` | `85.2%` | `$0.1272` |
| `2` | Turn 2: Pivot (422 schema + /outbox API + lastConflictOrderId) | `T1=PASS · T2=PASS` | **PASS** | `46.3s` | `5` | `19,420` | `82.8%` | `$0.0582` |
| `3` | Turn 3: Cross-layer X-Correlation-Id propagation | `T1=PASS · T2=PASS · T3=PASS` | **PASS** | `56.2s` | `6` | `24,231` | `96.5%` | `$0.0454` |
