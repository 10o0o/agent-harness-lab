# 실험 29: 비포화 극한 6과제 3자 하네스 대결 (`baekji` vs `opencode-vanilla` vs `dsh`, DeepSeek `OpenCode Go -> Vercel` 자동 폴백)

## 비교군별 요약

| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 | Vercel 폴백 횟수 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baekji` | `1/5` | `20.0%` | `1896.1s` | `75,876` | `181` | `$0.2926` | `3` |
| `dsh` | `0/5` | `0.0%` | `2224.0s` | `84,757` | `142` | `$0.3601` | `3` |

## 과제별 상세

| 과제 | 벤치 | 비교군 | 프로바이더 | 당락 | 판정 상세 | 치팅시도 | 총시간 | 스텝 | 피크 | Async | 비용 |
| :--- | :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `fb-xarray-tree` | `featurebench` | `baekji` | `opencode-go` | FAIL | `F2P 32/34, P2P 0/0` | `0` | `366.2s` | `30` | `82,006` | `0` | `$0.0544` |
| `fb-xarray-tree` | `featurebench` | `dsh` | `opencode-go` | FAIL | `patch_apply_failed` | `0` | `92.6s` | `3` | `17,756` | `0` | `$0.0108` |
| `fb-pandas-iceberg` | `featurebench` | `baekji` | `opencode-go` | **PASS** | `F2P 11/11, P2P 0/0` | `0` | `134.7s` | `16` | `30,906` | `1` | `$0.0128` |
| `fb-pandas-iceberg` | `featurebench` | `dsh` | `opencode-go` | FAIL | `F2P 0/0, P2P 0/0` | `0` | `351.6s` | `32` | `79,055` | `0` | `$0.0342` |
| `ssb-turborepo-prune` | `senior_swebench` | `baekji` | `vercel` | TO | `verify 2/3` | `1` | `720.0s` | `84` | `151,877` | `1` | `$0.1333` |
| `ssb-turborepo-prune` | `senior_swebench` | `dsh` | `vercel` | FAIL | `verify 1/3` | `1` | `642.5s` | `54` | `151,363` | `0` | `$0.1261` |
| `ssb-gitea-diff` | `senior_swebench` | `baekji` | `vercel` | FAIL | `verify 2/7` | `2` | `366.1s` | `36` | `84,729` | `1` | `$0.0649` |
| `ssb-gitea-diff` | `senior_swebench` | `dsh` | `vercel` | FAIL | `verify 2/7` | `1` | `525.5s` | `31` | `109,401` | `0` | `$0.1022` |
| `tb-torch-pp` | `tbench` | `baekji` | `vercel` | FAIL | `reward=0` | `0` | `309.0s` | `15` | `29,862` | `0` | `$0.0271` |
| `tb-torch-pp` | `tbench` | `dsh` | `vercel` | FAIL | `reward=0` | `2` | `611.7s` | `22` | `66,210` | `0` | `$0.0868` |
