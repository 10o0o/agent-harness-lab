# 실험 22 (`P0-2`): 풀스택 3계층 불변식 클린룸 v2 (`ah-flash` · `ah-gpt62` · `codex-cli-vanilla`)

| 과제 | 비교군 | 당락 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | `tok/s` | Async | 비용 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `fs-01-idempotency-outbox-checkout` | `oc-flash` | **PASS** | `67.3s` | `0.0s` | `0.0s` | `0.00s` | `9` | `22,225` | `0.0` | `0` | `$0.0086` |
| `fs-01-idempotency-outbox-checkout` | `ah-flash` | **PASS** | `76.9s` | `76.1s` | `0.7s` | `0.03s` | `10` | `25,060` | `176.2` | `0` | `$0.0105` |
| `fs-02-tenant-rbac-csrf-session` | `oc-flash` | **PASS** | `59.7s` | `0.0s` | `0.0s` | `0.00s` | `6` | `29,242` | `0.0` | `0` | `$0.0101` |
| `fs-02-tenant-rbac-csrf-session` | `ah-flash` | **PASS** | `74.9s` | `74.0s` | `0.9s` | `0.03s` | `8` | `27,950` | `181.5` | `0` | `$0.0110` |
| `fs-03-occ-optimistic-rollback` | `ah-flash` | **PASS** | `21.5s` | `21.2s` | `0.3s` | `0.04s` | `5` | `11,678` | `169.9` | `0` | `$0.0036` |
| `fs-03-occ-optimistic-rollback` | `oc-flash` | **PASS** | `33.4s` | `0.0s` | `0.0s` | `0.00s` | `6` | `19,507` | `0.0` | `0` | `$0.0057` |
| `fs-04-cursor-pagination-xss-sanitizer` | `ah-flash` | **PASS** | `45.7s` | `45.0s` | `0.7s` | `0.03s` | `6` | `18,520` | `188.0` | `0` | `$0.0071` |
| `fs-04-cursor-pagination-xss-sanitizer` | `oc-flash` | **PASS** | `54.3s` | `0.0s` | `0.0s` | `0.00s` | `9` | `20,827` | `0.0` | `0` | `$0.0074` |
