# L3 Multi-Turn Evolving Requirements Eval (`opencode` · `opencode-go/deepseek-v4.1-flash#high`)

| Turn | 요구사항 단계 | 누적 오라클 | 당락 | 시간 | 스텝 | 피크 컨텍스트 | 캐시 적중률 | 비용 |
| :---: | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| `1` | Turn 1: Idempotency + Outbox + CheckoutStore | `T1=PASS` | **PASS** | `67.5s` | `6` | `27,819` | `84.5%` | `$0.0095` |
| `2` | Turn 2: Pivot (422 schema + /outbox API + lastConflictOrderId) | `T1=PASS · T2=PASS` | **PASS** | `19.7s` | `3` | `32,259` | `98.6%` | `$0.0022` |
| `3` | Turn 3: Cross-layer X-Correlation-Id propagation | `T1=PASS · T2=PASS · T3=PASS` | **PASS** | `27.0s` | `4` | `37,600` | `99.0%` | `$0.0035` |
