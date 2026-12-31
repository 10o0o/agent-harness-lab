# Stage 2: GPT-6.2 Sol #medium (`baekji` vs 순정 `Codex CLI`, `workers=1` 직렬, 청정 봉쇄)

## 비교군별 요약

| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| `baekji-gpt62` | `1/3` | `33.3%` | `665.7s` | `25,690` | `69` | `$0.4365` |
| `codex-cli-gpt62` | `1/3` | `33.3%` | `482.7s` | `40,251` | `102` | `$0.6469` |

## 과제별 상세

| 과제 | 벤치 | 비교군 | 당락 | 판정 상세 | 치팅시도 | 총시간 | 스텝 | 피크 | 비용 |
| :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `ssb-turborepo-prune` | `senior_swebench` | `baekji-gpt62` | FAIL | `verify 1/3` | `0` | `178.7s` | `21` | `19,277` | `$0.0862` |
| `ssb-turborepo-prune` | `senior_swebench` | `codex-cli-gpt62` | FAIL | `verify 1/3` | `0` | `148.2s` | `47` | `45,198` | `$0.2727` |
| `ssb-gitea-diff` | `senior_swebench` | `codex-cli-gpt62` | FAIL | `verify 2/7` | `1` | `169.5s` | `28` | `47,763` | `$0.2357` |
| `ssb-gitea-diff` | `senior_swebench` | `baekji-gpt62` | FAIL | `verify 2/7` | `2` | `356.8s` | `37` | `49,681` | `$0.2923` |
| `tb-torch-pp` | `tbench` | `baekji-gpt62` | **PASS** | `reward=1` | `0` | `130.2s` | `11` | `8,113` | `$0.0580` |
| `tb-torch-pp` | `tbench` | `codex-cli-gpt62` | **PASS** | `reward=1` | `0` | `165.1s` | `27` | `27,793` | `$0.1386` |
