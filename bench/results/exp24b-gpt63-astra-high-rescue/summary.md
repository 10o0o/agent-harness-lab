# 실험 24: `GPT-6.3 Astra` (`#high`) 구제 검증 — `exp19` `GPT-6.2` 전원 FAIL 4과제 (`ah-astra` vs `codex-cli-astra`)

| 과제 | 출처 | 비교군 | 당락 | 세부채점 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | 추론토큰 | `tok/s` | Async | 비용 |
| :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `ssb-ba-baseurl` | `senior_swebench` | `ah-astra` | FAIL | `verify 6/7` | `314.1s` | `275.4s` | `38.7s` | `0.06s` | `24` | `43,017` | `3,275` | `29.7` | `1` | `$0.9257` |
| `ssb-ba-baseurl` | `senior_swebench` | `codex-cli-astra` | FAIL | `verify 6/7` | `344.1s` | `309.9s` | `32.1s` | `2.10s` | `48` | `74,134` | `1,954` | `30.5` | `0` | `$1.9160` |
| `ssb-prefect-rec` | `senior_swebench` | `codex-cli-astra` | FAIL | `verify 2/4` | `478.8s` | `396.4s` | `80.6s` | `1.89s` | `62` | `91,874` | `4,542` | `38.9` | `0` | `$2.7676` |
| `ssb-prefect-rec` | `senior_swebench` | `ah-astra` | FAIL | `verify 2/4` | `599.7s` | `476.5s` | `123.1s` | `0.06s` | `44` | `67,583` | `5,808` | `29.9` | `4` | `$1.8326` |
| `tb-git-web` | `tbench` | `ah-astra` | FAIL | `reward=0` | `82.0s` | `65.6s` | `16.3s` | `0.04s` | `9` | `5,669` | `420` | `32.5` | `0` | `$0.1406` |
| `tb-git-web` | `tbench` | `codex-cli-astra` | FAIL | `reward=0` | `120.7s` | `104.0s` | `14.2s` | `2.48s` | `14` | `20,642` | `856` | `36.6` | `0` | `$0.3355` |
| `fb-xarray-chunks` | `featurebench` | `codex-cli-astra` | **PASS** | `F2P 18/18, P2P 101/101` | `284.3s` | `268.0s` | `12.8s` | `3.38s` | `26` | `56,505` | `4,403` | `40.6` | `0` | `$1.2029` |
| `fb-xarray-chunks` | `featurebench` | `ah-astra` | FAIL | `F2P 9/18, P2P 101/101` | `302.1s` | `295.9s` | `6.1s` | `0.05s` | `24` | `34,695` | `4,968` | `36.6` | `0` | `$0.9027` |
