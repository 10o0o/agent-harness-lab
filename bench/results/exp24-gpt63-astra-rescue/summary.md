# 실험 24: `GPT-6.3 Astra` (`#medium`) 구제 검증 — `exp19` `GPT-6.2` 전원 FAIL 4과제 (`ah-astra` vs `codex-cli-astra`)

| 과제 | 출처 | 비교군 | 당락 | 세부채점 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | `tok/s` | Async | 비용 |
| :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `ssb-ba-baseurl` | `senior_swebench` | `ah-astra` | FAIL | `verify 6/7` | `120.7s` | `94.3s` | `26.2s` | `0.18s` | `17` | `17,311` | `28.2` | `0` | `$0.3170` |
| `ssb-ba-baseurl` | `senior_swebench` | `codex-cli-astra` | FAIL | `verify 6/7` | `149.3s` | `147.2s` | `0.0s` | `2.06s` | `22` | `34,280` | `25.2` | `0` | `$0.5927` |
| `ssb-prefect-rec` | `senior_swebench` | `codex-cli-astra` | FAIL | `verify 2/4` | `228.5s` | `218.0s` | `8.5s` | `1.99s` | `36` | `40,956` | `28.6` | `0` | `$0.9500` |
| `ssb-prefect-rec` | `senior_swebench` | `ah-astra` | FAIL | `verify 2/4` | `366.8s` | `287.3s` | `79.4s` | `0.04s` | `30` | `37,542` | `35.1` | `4` | `$0.9224` |
| `tb-git-web` | `tbench` | `ah-astra` | FAIL | `reward=0` | `62.2s` | `45.5s` | `16.7s` | `0.03s` | `7` | `4,065` | `32.6` | `0` | `$0.0979` |
| `tb-git-web` | `tbench` | `codex-cli-astra` | FAIL | `reward=0` | `73.6s` | `55.6s` | `16.2s` | `1.85s` | `8` | `14,602` | `33.7` | `0` | `$0.1658` |
| `fb-xarray-chunks` | `featurebench` | `ah-astra` | FAIL | `F2P 9/18, P2P 101/101` | `135.1s` | `78.6s` | `30.6s` | `25.97s` | `13` | `10,121` | `28.1` | `1` | `$0.2064` |
| `fb-xarray-chunks` | `featurebench` | `codex-cli-astra` | FAIL | `F2P 9/18, P2P 101/101` | `148.9s` | `115.2s` | `31.8s` | `1.81s` | `17` | `25,307` | `36.8` | `0` | `$0.4323` |
