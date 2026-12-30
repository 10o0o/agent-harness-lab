# 실험 22 (`P0-2`): 풀스택 3계층 불변식 클린룸 v2 (`ah-flash` · `ah-gpt62` · `codex-cli-vanilla`)

| 과제 | 비교군 | 당락 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | `tok/s` | Async | 비용 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `fs-01-idempotency-outbox-checkout` | `ah-flash` | **PASS** | `69.4s` | `68.9s` | `0.5s` | `0.04s` | `8` | `24,327` | `185.5` | `0` | `$0.0101` |
| `fs-01-idempotency-outbox-checkout` | `ah-gpt62` | **PASS** | `159.7s` | `159.0s` | `0.6s` | `0.04s` | `7` | `16,123` | `45.1` | `0` | `$0.1097` |
| `fs-01-idempotency-outbox-checkout` | `codex-cli-vanilla` | **PASS** | `187.4s` | `185.2s` | `0.2s` | `2.05s` | `15` | `33,480` | `46.7` | `0` | `$0.1684` |
| `fs-03-occ-optimistic-rollback` | `ah-flash` | **PASS** | `39.1s` | `38.6s` | `0.5s` | `0.03s` | `7` | `16,213` | `158.7` | `0` | `$0.0058` |
| `fs-03-occ-optimistic-rollback` | `ah-gpt62` | **PASS** | `111.4s` | `110.7s` | `0.7s` | `0.03s` | `10` | `11,693` | `40.1` | `0` | `$0.0746` |
| `fs-03-occ-optimistic-rollback` | `codex-cli-vanilla` | **PASS** | `123.7s` | `121.6s` | `0.0s` | `2.05s` | `12` | `28,503` | `37.8` | `0` | `$0.1160` |
| `fs-04-cursor-pagination-xss-sanitizer` | `ah-flash` | **PASS** | `59.7s` | `58.9s` | `0.7s` | `0.06s` | `7` | `21,183` | `188.5` | `0` | `$0.0088` |
| `fs-04-cursor-pagination-xss-sanitizer` | `ah-gpt62` | **PASS** | `102.5s` | `101.8s` | `0.6s` | `0.04s` | `7` | `12,494` | `45.6` | `0` | `$0.0757` |
| `fs-04-cursor-pagination-xss-sanitizer` | `codex-cli-vanilla` | **PASS** | `111.9s` | `109.9s` | `0.0s` | `1.92s` | `8` | `25,636` | `34.5` | `0` | `$0.0958` |
| `fs-02-tenant-rbac-csrf-session` | `ah-flash` | **PASS** | `40.8s` | `40.2s` | `0.5s` | `0.04s` | `6` | `18,170` | `181.3` | `0` | `$0.0066` |
| `fs-02-tenant-rbac-csrf-session` | `codex-cli-vanilla` | **PASS** | `136.8s` | `134.0s` | `0.6s` | `2.14s` | `10` | `30,376` | `47.1` | `0` | `$0.1233` |
| `fs-02-tenant-rbac-csrf-session` | `ah-gpt62` | **PASS** | `147.3s` | `145.9s` | `1.4s` | `0.04s` | `9` | `14,315` | `43.5` | `0` | `$0.0997` |
