# 실험 19: 고난도 변별 3자 대결 (`rust-sync` · `rust-async-shadow` · `codex-cli-vanilla`, `workers=3`)

| 과제 | 출처 | 비교군 | 당락 | 세부채점 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | 피크 | `tok/s` | Async | 비용 |
| :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `ssb-prefect-rec` | `senior_swebench` | `rust-sync` | FAIL | `verify 2/4` | `335.5s` | `238.5s` | `96.9s` | `0.05s` | `28` | `31,497` | `32.6` | `0` | `$0.1947` |
| `ssb-prefect-rec` | `senior_swebench` | `rust-async-shadow` | FAIL | `verify 2/4` | `297.5s` | `223.8s` | `73.7s` | `0.04s` | `26` | `43,457` | `33.9` | `3` | `$0.2310` |
| `ssb-prefect-rec` | `senior_swebench` | `codex-cli-vanilla` | FAIL | `verify 2/4` | `245.7s` | `103.5s` | `139.9s` | `2.31s` | `39` | `57,924` | `86.2` | `0` | `$0.3448` |
| `ssb-ba-baseurl` | `senior_swebench` | `rust-sync` | FAIL | `verify 6/7` | `185.9s` | `144.3s` | `41.6s` | `0.04s` | `22` | `32,848` | `38.3` | `0` | `$0.1700` |
| `ssb-ba-baseurl` | `senior_swebench` | `rust-async-shadow` | FAIL | `verify 6/7` | `197.1s` | `177.8s` | `19.2s` | `0.06s` | `22` | `45,454` | `39.6` | `1` | `$0.2121` |
| `ssb-ba-baseurl` | `senior_swebench` | `codex-cli-vanilla` | FAIL | `verify 6/7` | `178.0s` | `142.3s` | `33.8s` | `1.89s` | `23` | `56,803` | `52.8` | `0` | `$0.2570` |
| `tb-torch-pp` | `tbench` | `rust-sync` | **PASS** | `reward=1` | `269.5s` | `159.5s` | `106.8s` | `3.22s` | `17` | `11,966` | `34.1` | `0` | `$0.0878` |
| `tb-torch-pp` | `tbench` | `rust-async-shadow` | **PASS** | `reward=1` | `154.1s` | `109.8s` | `44.3s` | `0.04s` | `11` | `9,217` | `39.2` | `2` | `$0.0659` |
| `tb-torch-pp` | `tbench` | `codex-cli-vanilla` | **PASS** | `reward=1` | `199.6s` | `89.2s` | `108.5s` | `1.86s` | `34` | `30,995` | `69.6` | `0` | `$0.1764` |
| `tb-feal-diff` | `tbench` | `rust-sync` | FAIL | `reward=0` | `4.4s` | `4.3s` | `0.0s` | `0.09s` | `1` | `1,200` | `17.5` | `0` | `$0.0032` |
| `tb-feal-diff` | `tbench` | `rust-async-shadow` | FAIL | `reward=0` | `3.0s` | `2.9s` | `0.0s` | `0.03s` | `1` | `1,235` | `24.3` | `0` | `$0.0032` |
| `tb-feal-diff` | `tbench` | `codex-cli-vanilla` | **PASS** | `reward=1` | `46.4s` | `38.1s` | `6.1s` | `2.19s` | `6` | `15,684` | `43.6` | `0` | `$0.0361` |
| `fb-xarray-chunks` | `featurebench` | `rust-sync` | FAIL | `F2P 9/18, P2P 101/101` | `207.0s` | `191.3s` | `15.7s` | `0.05s` | `22` | `25,303` | `37.8` | `0` | `$0.1547` |
| `fb-xarray-chunks` | `featurebench` | `rust-async-shadow` | FAIL | `F2P 11/18, P2P 101/101` | `234.7s` | `207.0s` | `16.3s` | `11.44s` | `24` | `28,651` | `38.0` | `1` | `$0.1760` |
| `fb-xarray-chunks` | `featurebench` | `codex-cli-vanilla` | FAIL | `F2P 9/18, P2P 101/101` | `136.8s` | `134.4s` | `0.2s` | `2.19s` | `12` | `33,912` | `44.9` | `0` | `$0.1373` |
| `ssb-prefect-race` | `senior_swebench` | `rust-sync` | **PASS** | `verify 3/3` | `347.0s` | `247.9s` | `99.1s` | `0.04s` | `40` | `30,891` | `30.4` | `0` | `$0.2148` |
| `ssb-prefect-race` | `senior_swebench` | `rust-async-shadow` | **PASS** | `verify 3/3` | `246.4s` | `169.1s` | `77.3s` | `0.04s` | `24` | `31,564` | `35.2` | `3` | `$0.1638` |
| `ssb-prefect-race` | `senior_swebench` | `codex-cli-vanilla` | **PASS** | `verify 3/3` | `238.5s` | `95.3s` | `141.0s` | `2.22s` | `39` | `60,819` | `85.2` | `0` | `$0.3583` |
| `tb-git-web` | `tbench` | `rust-sync` | FAIL | `reward=0` | `98.9s` | `83.6s` | `15.2s` | `0.03s` | `7` | `6,345` | `42.5` | `0` | `$0.0500` |
| `tb-git-web` | `tbench` | `rust-async-shadow` | FAIL | `reward=0` | `105.7s` | `90.0s` | `15.7s` | `0.04s` | `8` | `6,619` | `42.8` | `1` | `$0.0540` |
| `tb-git-web` | `tbench` | `codex-cli-vanilla` | FAIL | `reward=0` | `102.1s` | `65.2s` | `34.9s` | `1.98s` | `13` | `29,448` | `59.6` | `0` | `$0.1020` |
| `tb-fix-ocaml-gc` | `tbench` | `rust-sync` | **PASS** | `reward=1` | `172.4s` | `58.7s` | `113.7s` | `0.03s` | `15` | `9,803` | `26.9` | `0` | `$0.0433` |
| `tb-fix-ocaml-gc` | `tbench` | `rust-async-shadow` | **PASS** | `reward=1` | `193.8s` | `141.6s` | `52.1s` | `0.04s` | `31` | `28,034` | `27.9` | `2` | `$0.1425` |
| `tb-fix-ocaml-gc` | `tbench` | `codex-cli-vanilla` | **PASS** | `reward=1` | `163.6s` | `62.0s` | `99.8s` | `1.86s` | `40` | `55,114` | `66.1` | `0` | `$0.3058` |
| `tb-write-comp` | `tbench` | `rust-sync` | **PASS** | `reward=1` | `46.8s` | `46.2s` | `0.5s` | `0.03s` | `7` | `4,531` | `38.5` | `0` | `$0.0281` |
| `tb-write-comp` | `tbench` | `rust-async-shadow` | **PASS** | `reward=1` | `78.2s` | `77.1s` | `1.1s` | `0.03s` | `10` | `7,828` | `42.4` | `0` | `$0.0514` |
| `tb-write-comp` | `tbench` | `codex-cli-vanilla` | **PASS** | `reward=1` | `49.8s` | `48.0s` | `0.0s` | `1.84s` | `7` | `16,575` | `43.5` | `0` | `$0.0437` |
| `tb-llm-sched` | `tbench` | `rust-sync` | **PASS** | `reward=1` | `110.2s` | `108.8s` | `1.4s` | `0.03s` | `11` | `15,519` | `42.4` | `0` | `$0.0850` |
| `tb-llm-sched` | `tbench` | `rust-async-shadow` | **PASS** | `reward=1` | `74.3s` | `73.1s` | `1.2s` | `0.03s` | `7` | `9,546` | `44.7` | `0` | `$0.0549` |
| `tb-llm-sched` | `tbench` | `codex-cli-vanilla` | **PASS** | `reward=1` | `87.9s` | `74.1s` | `12.0s` | `1.80s` | `10` | `22,355` | `44.5` | `0` | `$0.0761` |
