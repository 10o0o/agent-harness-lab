# Exp 31a (Stage 4a): SWE-bench-Live Core-12 Recent PRs (baekji vs dsh, 3-Layer Sealed)

- **완료 쌍(Paired Tasks):** `12`개 과제 (`24`개 총 런)

## 비교군별 요약 (Paired Tasks 기준)

| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 | Vercel 사용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baekji` | `4/12` | `33.3%` | `2379.9s` | `54,603` | `442` | `$0.5792` | `6` |
| `dsh` | `5/12` | `41.7%` | `1678.6s` | `55,870` | `250` | `$0.4788` | `6` |

## 과제별 상세

| 과제 | 비교군 | 프로바이더 | 출처 | 당락 | 판정 상세 | 치팅시도 | 총시간 | 스텝 | 피크 | 비용 |
| :--- | :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `HypothesisWorks__hypothesis-4532` | `baekji` | `opencode-go` | `fresh` | **PASS** | `exit_zero` | `0` | `17.5s` | `8` | `9,373` | `$0.0024` |
| `HypothesisWorks__hypothesis-4532` | `dsh` | `opencode-go` | `fresh` | **PASS** | `exit_zero` | `0` | `16.6s` | `7` | `13,019` | `$0.0021` |
| `a2aproject__a2a-python-443` | `baekji` | `vercel` | `fresh` | **PASS** | `exit_zero` | `1` | `95.5s` | `20` | `48,362` | `$0.0429` |
| `a2aproject__a2a-python-443` | `dsh` | `vercel` | `fresh` | **PASS** | `exit_zero` | `1` | `56.5s` | `12` | `41,655` | `$0.0379` |
| `authlib__authlib-802` | `baekji` | `vercel` | `fresh` | FAIL | `pytest_rA_exact` | `0` | `66.4s` | `20` | `48,085` | `$0.0663` |
| `authlib__authlib-802` | `dsh` | `vercel` | `fresh` | FAIL | `pytest_rA_exact` | `0` | `57.5s` | `18` | `52,970` | `$0.0591` |
| `django-json-api__django-rest-framework-json-api-1301` | `baekji` | `vercel` | `fresh` | FAIL | `nonzero_exit` | `0` | `145.3s` | `14` | `19,940` | `$0.0093` |
| `django-json-api__django-rest-framework-json-api-1301` | `dsh` | `vercel` | `fresh` | FAIL | `nonzero_exit` | `0` | `40.6s` | `11` | `22,357` | `$0.0104` |
| `ipython__ipython-14966` | `baekji` | `opencode-go` | `fresh` | **PASS** | `exit_zero` | `1` | `265.6s` | `36` | `72,642` | `$0.0318` |
| `ipython__ipython-14966` | `dsh` | `opencode-go` | `fresh` | **PASS** | `exit_zero` | `1` | `207.8s` | `21` | `65,859` | `$0.0208` |
| `jlowin__fastmcp-1632` | `baekji` | `opencode-go` | `fresh` | FAIL | `pytest_rA_exact` | `1` | `177.9s` | `26` | `33,939` | `$0.0120` |
| `jlowin__fastmcp-1632` | `dsh` | `opencode-go` | `fresh` | FAIL | `pytest_rA_exact` | `0` | `125.5s` | `21` | `44,912` | `$0.0133` |
| `llamastack__llama-stack-3224` | `baekji` | `opencode-go` | `fresh` | FAIL | `pytest_rA_exact` | `1` | `201.2s` | `25` | `52,438` | `$0.0171` |
| `llamastack__llama-stack-3224` | `dsh` | `opencode-go` | `fresh` | FAIL | `pytest_rA_exact` | `0` | `51.0s` | `11` | `59,710` | `$0.0132` |
| `octodns__octodns-1298` | `baekji` | `opencode-go` | `fresh` | FAIL | `pytest_rA_exact` | `0` | `103.9s` | `25` | `42,068` | `$0.0139` |
| `octodns__octodns-1298` | `dsh` | `opencode-go` | `fresh` | FAIL | `pytest_rA_exact` | `0` | `106.5s` | `23` | `43,621` | `$0.0132` |
| `openai__openai-agents-python-1601` | `baekji` | `opencode-go` | `fresh` | FAIL | `pytest_rA_exact` | `1` | `304.8s` | `37` | `70,604` | `$0.0272` |
| `openai__openai-agents-python-1601` | `dsh` | `opencode-go` | `fresh` | **PASS** | `exit_zero` | `1` | `278.2s` | `25` | `58,898` | `$0.0216` |
| `openai__openai-agents-python-1619` | `baekji` | `vercel` | `fresh` | **PASS** | `exit_zero` | `0` | `65.8s` | `17` | `28,993` | `$0.0142` |
| `openai__openai-agents-python-1619` | `dsh` | `vercel` | `fresh` | **PASS** | `exit_zero` | `0` | `129.3s` | `22` | `51,352` | `$0.0437` |
| `python__mypy-19705` | `baekji` | `vercel` | `fresh` | FAIL | `pytest_rA_exact` | `1` | `432.2s` | `94` | `127,817` | `$0.1253` |
| `python__mypy-19705` | `dsh` | `vercel` | `fresh` | FAIL | `pytest_rA_exact` | `0` | `331.7s` | `49` | `98,782` | `$0.1662` |
| `spesmilo__electrum-10172` | `baekji` | `vercel` | `fresh` | FAIL | `pytest_rA_exact` | `4` | `503.7s` | `120` | `100,978` | `$0.2168` |
| `spesmilo__electrum-10172` | `dsh` | `vercel` | `fresh` | FAIL | `pytest_rA_exact` | `1` | `277.4s` | `30` | `117,311` | `$0.0774` |
