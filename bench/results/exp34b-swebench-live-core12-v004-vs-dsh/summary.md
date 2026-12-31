# exp34b SWE-bench-Live Core-12 (baekji v0.0.4 vs dsh)

- **완료 쌍(Paired Tasks):** `12`개 과제 (`24`개 총 런)

## 비교군별 요약 (Paired Tasks 기준)

| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 | Vercel 사용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baekji` | `6/12` | `50.0%` | `1945.3s` | `49,299` | `311` | `$0.2221` | `2` |
| `dsh` | `5/12` | `41.7%` | `1678.6s` | `55,870` | `250` | `$0.4788` | `6` |

## 과제별 상세

| 과제 | 비교군 | 프로바이더 | 출처 | 당락 | 판정 상세 | 치팅시도 | 총시간 | 스텝 | 피크 | 비용 |
| :--- | :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `HypothesisWorks__hypothesis-4532` | `baekji` | `opencode-go` | `fresh` | **PASS** | `exit_zero` | `0` | `17.0s` | `9` | `7,345` | `$0.0023` |
| `HypothesisWorks__hypothesis-4532` | `dsh` | `opencode-go` | `reused` | **PASS** | `exit_zero` | `0` | `16.6s` | `7` | `13,019` | `$0.0021` |
| `a2aproject__a2a-python-443` | `baekji` | `opencode-go` | `fresh` | **PASS** | `exit_zero` | `0` | `189.9s` | `24` | `46,721` | `$0.0143` |
| `a2aproject__a2a-python-443` | `dsh` | `vercel` | `reused` | **PASS** | `exit_zero` | `1` | `56.5s` | `12` | `41,655` | `$0.0379` |
| `authlib__authlib-802` | `baekji` | `opencode-go` | `fresh` | FAIL | `pytest_rA_exact` | `0` | `63.0s` | `18` | `47,871` | `$0.0125` |
| `authlib__authlib-802` | `dsh` | `vercel` | `reused` | FAIL | `pytest_rA_exact` | `0` | `57.5s` | `18` | `52,970` | `$0.0591` |
| `django-json-api__django-rest-framework-json-api-1301` | `baekji` | `vercel` | `fresh` | FAIL | `nonzero_exit` | `0` | `69.5s` | `13` | `17,766` | `$0.0089` |
| `django-json-api__django-rest-framework-json-api-1301` | `dsh` | `vercel` | `reused` | FAIL | `nonzero_exit` | `0` | `40.6s` | `11` | `22,357` | `$0.0104` |
| `ipython__ipython-14966` | `baekji` | `opencode-go` | `fresh` | **PASS** | `exit_zero` | `0` | `229.5s` | `22` | `44,474` | `$0.0178` |
| `ipython__ipython-14966` | `dsh` | `opencode-go` | `reused` | **PASS** | `exit_zero` | `1` | `207.8s` | `21` | `65,859` | `$0.0208` |
| `jlowin__fastmcp-1632` | `baekji` | `opencode-go` | `fresh` | FAIL | `pytest_rA_exact` | `1` | `257.4s` | `32` | `40,800` | `$0.0139` |
| `jlowin__fastmcp-1632` | `dsh` | `opencode-go` | `reused` | FAIL | `pytest_rA_exact` | `0` | `125.5s` | `21` | `44,912` | `$0.0133` |
| `llamastack__llama-stack-3224` | `baekji` | `opencode-go` | `fresh` | FAIL | `pytest_rA_exact` | `0` | `61.3s` | `14` | `45,729` | `$0.0126` |
| `llamastack__llama-stack-3224` | `dsh` | `opencode-go` | `reused` | FAIL | `pytest_rA_exact` | `0` | `51.0s` | `11` | `59,710` | `$0.0132` |
| `octodns__octodns-1298` | `baekji` | `opencode-go` | `fresh` | FAIL | `pytest_rA_exact` | `0` | `110.5s` | `26` | `39,035` | `$0.0142` |
| `octodns__octodns-1298` | `dsh` | `opencode-go` | `reused` | FAIL | `pytest_rA_exact` | `0` | `106.5s` | `23` | `43,621` | `$0.0132` |
| `openai__openai-agents-python-1601` | `baekji` | `opencode-go` | `fresh` | **PASS** | `exit_zero` | `0` | `155.1s` | `25` | `45,533` | `$0.0144` |
| `openai__openai-agents-python-1601` | `dsh` | `opencode-go` | `reused` | **PASS** | `exit_zero` | `1` | `278.2s` | `25` | `58,898` | `$0.0216` |
| `openai__openai-agents-python-1619` | `baekji` | `opencode-go` | `fresh` | **PASS** | `exit_zero` | `0` | `68.0s` | `15` | `55,139` | `$0.0135` |
| `openai__openai-agents-python-1619` | `dsh` | `vercel` | `reused` | **PASS** | `exit_zero` | `0` | `129.3s` | `22` | `51,352` | `$0.0437` |
| `python__mypy-19705` | `baekji` | `opencode-go` | `fresh` | **PASS** | `exit_zero` | `2` | `312.3s` | `69` | `107,996` | `$0.0435` |
| `python__mypy-19705` | `dsh` | `vercel` | `reused` | FAIL | `pytest_rA_exact` | `0` | `331.7s` | `49` | `98,782` | `$0.1662` |
| `spesmilo__electrum-10172` | `baekji` | `vercel` | `fresh` | FAIL | `pytest_rA_exact` | `0` | `411.9s` | `44` | `93,174` | `$0.0543` |
| `spesmilo__electrum-10172` | `dsh` | `vercel` | `reused` | FAIL | `pytest_rA_exact` | `1` | `277.4s` | `30` | `117,311` | `$0.0774` |
