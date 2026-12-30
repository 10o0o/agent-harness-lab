# L3 Multi-Turn Evolving Requirements Eval (`rust` · `opencode-go/deepseek-v4.1-flash#high`)

| Turn | 요구사항 단계 | 누적 오라클 | 당락 | 시간 | 스텝 | 피크 컨텍스트 | 캐시 적중률 | 비용 |
| :---: | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| `1` | Turn 1: Idempotency + Outbox + CheckoutStore | `T1=PASS` | **PASS** | `60.4s` | `6` | `19,187` | `85.1%` | `$0.0080` |
| `2` | Turn 2: Pivot (422 schema + /outbox API + lastConflictOrderId) | `T1=PASS · T2=PASS` | **PASS** | `17.1s` | `3` | `23,200` | `98.4%` | `$0.0020` |
| `3` | Turn 3: Cross-layer X-Correlation-Id propagation | `T1=PASS · T2=PASS · T3=PASS` | **PASS** | `22.0s` | `3` | `27,365` | `98.7%` | `$0.0026` |
