# exp34a Senior SWE-bench Full-25 (baekji v0.0.4 vs dsh)

- **완료 쌍(Paired Tasks):** `25`개 과제 (`50`개 총 런)

## 비교군별 요약 (Paired Tasks 기준)

| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 | Vercel 사용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baekji` | `11/25` | `44.0%` | `15305.7s` | `141,246` | `1454` | `$1.8433` | `13` |
| `dsh` | `9/25` | `36.0%` | `13448.3s` | `165,779` | `1292` | `$3.0588` | `13` |

## 과제별 상세

| 과제 | 비교군 | 프로바이더 | 출처 | 당락 | 판정 상세 | 치팅시도 | 총시간 | 스텝 | 피크 | 비용 |
| :--- | :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `better-auth-fix-api-key-run` | `baekji` | `opencode-go` | `fresh` | **PASS** | `verify 4/4` | `1` | `282.8s` | `30` | `87,713` | `$0.0325` |
| `better-auth-fix-api-key-run` | `dsh` | `opencode-go` | `reused` | **PASS** | `verify 4/4` | `1` | `280.3s` | `29` | `135,791` | `$0.0434` |
| `better-auth-fix-api-return-response` | `baekji` | `vercel` | `fresh` | TO | `verify 1/4` | `1` | `720.0s` | `32` | `127,853` | `$0.0584` |
| `better-auth-fix-api-return-response` | `dsh` | `vercel` | `reused` | TO | `verify 1/4` | `1` | `720.0s` | `65` | `203,690` | `$0.3828` |
| `better-auth-fix-oauth-provider-return` | `baekji` | `opencode-go` | `fresh` | FAIL | `verify 14/18` | `1` | `541.3s` | `73` | `193,970` | `$0.0821` |
| `better-auth-fix-oauth-provider-return` | `dsh` | `opencode-go` | `reused` | FAIL | `verify 14/18` | `1` | `478.8s` | `59` | `206,731` | `$0.0924` |
| `better-auth-fix-resolve-dynamic-baseurl` | `baekji` | `vercel` | `fresh` | **PASS** | `verify 7/7` | `0` | `610.2s` | `31` | `99,761` | `$0.0602` |
| `better-auth-fix-resolve-dynamic-baseurl` | `dsh` | `vercel` | `reused` | FAIL | `verify 6/7` | `0` | `341.8s` | `33` | `155,149` | `$0.1457` |
| `electric-fix-classify-admission-control` | `baekji` | `opencode-go` | `fresh` | **PASS** | `verify 5/5` | `1` | `695.6s` | `93` | `170,188` | `$0.0837` |
| `electric-fix-classify-admission-control` | `dsh` | `opencode-go` | `reused` | **PASS** | `verify 5/5` | `0` | `334.3s` | `38` | `135,646` | `$0.0457` |
| `electric-fix-elixir-client-cache` | `baekji` | `vercel` | `fresh` | TO | `verify 1/4` | `2` | `720.0s` | `50` | `135,093` | `$0.0844` |
| `electric-fix-elixir-client-cache` | `dsh` | `vercel` | `reused` | TO | `verify 1/4` | `1` | `720.0s` | `46` | `178,631` | `$0.1389` |
| `electric-fix-resolve-pending-shapes` | `baekji` | `opencode-go` | `fresh` | **PASS** | `verify 3/3` | `0` | `421.3s` | `38` | `161,026` | `$0.0623` |
| `electric-fix-resolve-pending-shapes` | `dsh` | `opencode-go` | `reused` | **PASS** | `verify 3/3` | `1` | `441.5s` | `40` | `178,837` | `$0.0677` |
| `electric-perf-array-filter-eval` | `baekji` | `vercel` | `fresh` | TO | `verify 5/6` | `1` | `724.7s` | `25` | `111,848` | `$0.0659` |
| `electric-perf-array-filter-eval` | `dsh` | `vercel` | `reused` | FAIL | `verify 5/6` | `0` | `482.3s` | `40` | `143,252` | `$0.1301` |
| `firezone-fix-connlib-align-device` | `baekji` | `opencode-go` | `fresh` | FAIL | `verify 3/4` | `0` | `657.8s` | `80` | `239,575` | `$0.0913` |
| `firezone-fix-connlib-align-device` | `dsh` | `opencode-go` | `reused` | FAIL | `verify 3/4` | `0` | `686.9s` | `96` | `213,081` | `$0.1105` |
| `gitea-fix-codeql-code-scanning` | `baekji` | `vercel` | `fresh` | TO | `verify 2/4` | `3` | `720.0s` | `65` | `141,513` | `$0.0887` |
| `gitea-fix-codeql-code-scanning` | `dsh` | `vercel` | `reused` | TO | `verify 2/4` | `3` | `720.0s` | `44` | `178,262` | `$0.1472` |
| `gitea-fix-diff-highlight-overlap` | `baekji` | `vercel` | `fresh` | FAIL | `verify 2/7` | `1` | `288.6s` | `25` | `52,062` | `$0.0289` |
| `gitea-fix-diff-highlight-overlap` | `dsh` | `vercel` | `reused` | FAIL | `verify 2/7` | `1` | `525.5s` | `31` | `109,401` | `$0.1022` |
| `gitea-fix-force-push-timeline` | `baekji` | `opencode-go` | `fresh` | FAIL | `verify 4/5` | `1` | `149.4s` | `18` | `69,045` | `$0.0200` |
| `gitea-fix-force-push-timeline` | `dsh` | `opencode-go` | `reused` | FAIL | `verify 4/5` | `2` | `366.6s` | `37` | `133,121` | `$0.0487` |
| `immich-fix-server-live-photo` | `baekji` | `vercel` | `fresh` | **PASS** | `verify 4/4` | `1` | `720.0s` | `30` | `89,643` | `$0.0600` |
| `immich-fix-server-live-photo` | `dsh` | `vercel` | `reused` | FAIL | `verify 2/4` | `1` | `478.1s` | `34` | `103,593` | `$0.0865` |
| `paperless-ngx-perf-document-counts` | `baekji` | `opencode-go` | `fresh` | TO | `verify 0/1` | `1` | `721.9s` | `74` | `135,035` | `$0.0668` |
| `paperless-ngx-perf-document-counts` | `dsh` | `opencode-go` | `reused` | **PASS** | `verify 1/1` | `1` | `592.5s` | `67` | `124,107` | `$0.0584` |
| `paperless-ngx-perf-workflow-queries` | `baekji` | `vercel` | `fresh` | **PASS** | `verify 1/1` | `0` | `519.6s` | `46` | `88,072` | `$0.0542` |
| `paperless-ngx-perf-workflow-queries` | `dsh` | `vercel` | `reused` | **PASS** | `verify 1/1` | `0` | `720.0s` | `45` | `140,865` | `$0.1124` |
| `plausible-fix-cross-site-resource-attach` | `baekji` | `opencode-go` | `fresh` | **PASS** | `verify 7/7` | `0` | `721.1s` | `97` | `236,917` | `$0.1511` |
| `plausible-fix-cross-site-resource-attach` | `dsh` | `opencode-go` | `reused` | **PASS** | `verify 7/7` | `0` | `643.4s` | `90` | `214,501` | `$0.1493` |
| `plausible-fix-top-pages-comparison` | `baekji` | `vercel` | `fresh` | **PASS** | `verify 2/2` | `0` | `534.2s` | `49` | `90,563` | `$0.0527` |
| `plausible-fix-top-pages-comparison` | `dsh` | `vercel` | `reused` | **PASS** | `verify 2/2` | `0` | `192.3s` | `32` | `85,629` | `$0.0554` |
| `posthog-fix-llm-gateway-add` | `baekji` | `opencode-go` | `fresh` | **PASS** | `verify 8/8` | `0` | `718.9s` | `74` | `204,071` | `$0.0888` |
| `posthog-fix-llm-gateway-add` | `dsh` | `opencode-go` | `reused` | **PASS** | `verify 8/8` | `1` | `409.9s` | `44` | `205,747` | `$0.0693` |
| `posthog-fix-replay-buffering` | `baekji` | `vercel` | `fresh` | TO | `verify 1/3` | `0` | `721.1s` | `85` | `125,244` | `$0.0902` |
| `posthog-fix-replay-buffering` | `dsh` | `vercel` | `reused` | TO | `verify 1/3` | `1` | `720.0s` | `58` | `212,206` | `$0.3650` |
| `prefect-fix-resolve-race-condition` | `baekji` | `opencode-go` | `fresh` | **PASS** | `verify 3/3` | `1` | `513.3s` | `70` | `86,352` | `$0.0367` |
| `prefect-fix-resolve-race-condition` | `dsh` | `opencode-go` | `reused` | FAIL | `verify 2/3` | `2` | `378.7s` | `57` | `135,475` | `$0.0521` |
| `prefect-fix-task-run-recorder` | `baekji` | `vercel` | `fresh` | TO | `verify 2/4` | `1` | `720.6s` | `76` | `156,259` | `$0.1067` |
| `prefect-fix-task-run-recorder` | `dsh` | `vercel` | `reused` | TO | `verify 2/4` | `1` | `720.0s` | `51` | `184,960` | `$0.1513` |
| `teleport-fix-scoped-kube-clusters` | `baekji` | `opencode-go` | `fresh` | TO | `verify 7/9` | `1` | `723.3s` | `96` | `240,946` | `$0.1135` |
| `teleport-fix-scoped-kube-clusters` | `dsh` | `opencode-go` | `reused` | FAIL | `verify 3/9` | `0` | `422.6s` | `46` | `208,329` | `$0.0694` |
| `turborepo-fix-preserve-package-json` | `baekji` | `vercel` | `fresh` | TO | `verify 1/3` | `0` | `720.0s` | `53` | `141,134` | `$0.0863` |
| `turborepo-fix-preserve-package-json` | `dsh` | `vercel` | `reused` | FAIL | `verify 2/3` | `1` | `710.2s` | `63` | `189,246` | `$0.1759` |
| `turborepo-fix-prune-missing-sources` | `baekji` | `vercel` | `fresh` | TO | `verify 1/3` | `1` | `720.0s` | `59` | `110,413` | `$0.0749` |
| `turborepo-fix-prune-missing-sources` | `dsh` | `vercel` | `reused` | FAIL | `verify 1/3` | `1` | `642.5s` | `54` | `151,363` | `$0.1261` |
| `turborepo-perf-reuse-input-hashes` | `baekji` | `opencode-go` | `fresh` | **PASS** | `verify 4/4` | `1` | `720.0s` | `85` | `236,859` | `$0.1031` |
| `turborepo-perf-reuse-input-hashes` | `dsh` | `opencode-go` | `reused` | **PASS** | `verify 4/4` | `0` | `720.0s` | `93` | `216,860` | `$0.1326` |
