# 실험 21: `ShadowVerifier` 단일 변인 OFAT A/B (`async_bash=true` 고정)

| 모델 | 과제 | 출처 | 비교군 | 당락 | 총시간 | LLM | 도구 | 오버헤드 | 스텝 | Shadow발사 | Shadow합류 | Async | 비용 |
| :--- | :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `flash` | `gh-ralph` | `git_history` | `shadow-on` | **PASS** | `118.6s` | `87.5s` | `31.1s` | `0.04s` | `19` | `0` | `0` | `2` | `$0.0140` |
| `flash` | `gh-ralph` | `git_history` | `shadow-off` | **PASS** | `129.4s` | `85.1s` | `31.1s` | `13.25s` | `19` | `0` | `0` | `2` | `$0.0135` |
| `gpt62` | `gh-ralph` | `git_history` | `shadow-on` | **PASS** | `155.7s` | `135.0s` | `20.6s` | `0.03s` | `18` | `0` | `0` | `1` | `$0.1151` |
| `gpt62` | `gh-ralph` | `git_history` | `shadow-off` | **PASS** | `160.4s` | `133.2s` | `27.2s` | `0.03s` | `21` | `0` | `0` | `1` | `$0.1265` |
| `flash` | `gh-plugin` | `git_history` | `shadow-off` | **PASS** | `50.5s` | `45.5s` | `5.0s` | `0.03s` | `12` | `0` | `0` | `0` | `$0.0116` |
| `flash` | `gh-plugin` | `git_history` | `shadow-on` | **PASS** | `64.9s` | `56.4s` | `8.5s` | `0.03s` | `16` | `0` | `0` | `0` | `$0.0108` |
| `flash` | `live-a2a-443` | `swebench_live` | `shadow-off` | **PASS** | `146.0s` | `124.3s` | `21.6s` | `0.04s` | `32` | `0` | `0` | `1` | `$0.0216` |
| `flash` | `live-a2a-443` | `swebench_live` | `shadow-on` | **PASS** | `184.2s` | `90.8s` | `33.2s` | `60.24s` | `23` | `1` | `0` | `2` | `$0.0170` |
| `flash` | `live-authlib-802` | `swebench_live` | `shadow-off` | FAIL | `53.4s` | `50.7s` | `2.6s` | `0.04s` | `14` | `0` | `0` | `0` | `$0.0113` |
| `gpt62` | `live-authlib-802` | `swebench_live` | `shadow-on` | FAIL | `159.7s` | `129.4s` | `30.3s` | `0.03s` | `17` | `1` | `0` | `0` | `$0.1565` |
| `flash` | `live-authlib-802` | `swebench_live` | `shadow-on` | FAIL | `183.6s` | `69.4s` | `22.4s` | `91.80s` | `20` | `0` | `0` | `1` | `$0.0154` |
| `gpt62` | `live-authlib-802` | `swebench_live` | `shadow-off` | FAIL | `213.0s` | `186.7s` | `26.3s` | `0.03s` | `23` | `0` | `0` | `0` | `$0.1423` |
