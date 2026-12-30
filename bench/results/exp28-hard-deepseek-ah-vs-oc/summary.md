# 실험 28: Hard 티어 3과제 DeepSeek 정면 비교 (`baekji` vs `opencode-vanilla`, 실패 시 `#max` 재시도)

| 과제 | 비교군 | 당락 | 판정 상세 | 총시간 | 스텝 | 피크 | Async | 비용 |
| :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `fb-xarray-chunks` | `oc-flash` | FAIL | `F2P 9/18, P2P 101/101` | `276.1s` | `25` | `53,314` | `0` | `$0.0211` |
| `fb-xarray-chunks` | `ah-flash` | **PASS** | `F2P 18/18, P2P 101/101` | `556.5s` | `63` | `128,018` | `4` | `$0.0643` |
| `fb-xarray-chunks` | `oc-flash-max` | FAIL | `F2P 9/18, P2P 101/101` | `257.3s` | `29` | `53,265` | `0` | `$0.0171` |
| `tb-torch-pp` | `ah-flash` | **PASS** | `reward=1` | `405.8s` | `41` | `73,537` | `6` | `$0.0354` |
| `tb-torch-pp` | `oc-flash` | **PASS** | `reward=1` | `484.0s` | `32` | `94,134` | `0` | `$0.0355` |
| `ssb-prefect-race` | `ah-flash` | **PASS** | `verify 3/3` | `590.2s` | `102` | `111,662` | `4` | `$0.0776` |
| `ssb-prefect-race` | `oc-flash` | FAIL | `verify 2/3` | `672.9s` | `53` | `140,910` | `0` | `$0.0554` |
| `ssb-prefect-race` | `oc-flash-max` | **PASS** | `verify 3/3` | `720.0s` | `56` | `192,966` | `0` | `$0.0772` |
