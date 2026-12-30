# L3 Multi-Turn Evolving Requirements Eval (`dsh` · `opencode-go/deepseek-v4.1-flash#high`)

| Turn | 요구사항 단계 | 누적 오라클 | 당락 | 시간 | 스텝 | 피크 컨텍스트 | 캐시 적중률 | 비용 |
| :---: | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| `1` | Turn 1: Idempotency + Outbox + CheckoutStore | `T1=PASS` | **PASS** | `97.9s` | `8` | `32,909` | `89.9%` | `$0.0138` |
| `2` | Turn 2: Pivot (422 schema + /outbox API + lastConflictOrderId) | `T1=PASS · T2=PASS` | **PASS** | `19.3s` | `3` | `36,972` | `98.9%` | `$0.0024` |
| `3` | Turn 3: Cross-layer X-Correlation-Id propagation | `T1=PASS · T2=PASS · T3=PASS` | **PASS** | `27.7s` | `4` | `42,458` | `98.3%` | `$0.0038` |
