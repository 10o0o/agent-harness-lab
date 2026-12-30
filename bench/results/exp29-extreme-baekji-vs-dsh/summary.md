# 실험 29: 비포화 극한 6과제 3자 하네스 대결 (`baekji` vs `opencode-vanilla` vs `dsh`, DeepSeek `OpenCode Go -> Vercel` 자동 폴백)

## 비교군별 요약

| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 | Vercel 폴백 횟수 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baekji` | `5/6` | `83.3%` | `1918.5s` | `69,849` | `217` | `$0.3177` | `4` |
| `dsh` | `5/6` | `83.3%` | `2084.8s` | `73,604` | `151` | `$0.3666` | `4` |

## 과제별 상세

| 과제 | 벤치 | 비교군 | 프로바이더 | 당락 | 판정 상세 | 총시간 | 스텝 | 피크 | Async | 비용 |
| :--- | :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `fb-xarray-tree` | `featurebench` | `baekji` | `opencode-go` | **PASS** | `F2P 34/34, P2P 0/0` | `404.3s` | `44` | `108,048` | `0` | `$0.0562` |
| `fb-xarray-tree` | `featurebench` | `dsh` | `opencode-go` | **PASS** | `F2P 34/34, P2P 0/0` | `87.5s` | `3` | `15,976` | `0` | `$0.0120` |
| `fb-pandas-iceberg` | `featurebench` | `baekji` | `opencode-go` | **PASS** | `F2P 11/11, P2P 0/0` | `141.2s` | `13` | `39,392` | `1` | `$0.0162` |
| `fb-pandas-iceberg` | `featurebench` | `dsh` | `opencode-go` | **PASS** | `F2P 11/11, P2P 0/0` | `366.1s` | `31` | `72,251` | `0` | `$0.0320` |
| `ssb-turborepo-prune` | `senior_swebench` | `baekji` | `vercel` | TO | `verify 1/3` | `720.0s` | `90` | `139,930` | `2` | `$0.1524` |
| `ssb-turborepo-prune` | `senior_swebench` | `dsh` | `vercel` | **PASS** | `verify 3/3` | `328.0s` | `40` | `95,071` | `0` | `$0.0757` |
| `ssb-gitea-diff` | `senior_swebench` | `baekji` | `vercel` | **PASS** | `verify 7/7` | `158.5s` | `24` | `43,398` | `0` | `$0.0256` |
| `ssb-gitea-diff` | `senior_swebench` | `dsh` | `vercel` | FAIL | `verify 2/7` | `489.9s` | `36` | `108,269` | `0` | `$0.1085` |
| `sbp-flipt-go` | `swebench_pro` | `baekji` | `vercel` | **PASS** | `harbor_reward` | `295.5s` | `26` | `47,355` | `4` | `$0.0321` |
| `sbp-flipt-go` | `swebench_pro` | `dsh` | `vercel` | **PASS** | `harbor_reward` | `426.9s` | `20` | `66,275` | `0` | `$0.0584` |
| `tb-llm-sched` | `tbench` | `baekji` | `vercel` | **PASS** | `reward=1` | `199.1s` | `20` | `40,970` | `0` | `$0.0352` |
| `tb-llm-sched` | `tbench` | `dsh` | `vercel` | **PASS** | `reward=1` | `386.4s` | `21` | `83,783` | `0` | `$0.0799` |
