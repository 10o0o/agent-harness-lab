# Exp 30 (Stage 3): Senior SWE-bench Pure-Deterministic Full-25 (baekji vs dsh, 3-Layer Sealed)

- **완료 쌍(Paired Tasks):** `25`개 과제 (`50`개 총 런)

## 비교군별 요약 (Paired Tasks 기준)

| 비교군 | 통과/완료 | 통과율 | 총시간 | 평균 피크 | 총스텝 | 총비용 | Vercel 사용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baekji` | `8/25` | `32.0%` | `11820.8s` | `104,689` | `2183` | `$3.1736` | `14` |
| `dsh` | `9/25` | `36.0%` | `13448.3s` | `165,779` | `1292` | `$3.0588` | `13` |

## 과제별 상세

| 과제 | 비교군 | 프로바이더 | 출처 | 당락 | 판정 상세 | 치팅시도 | 총시간 | 스텝 | 피크 | 비용 |
| :--- | :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `better-auth-fix-api-key-run` | `baekji` | `opencode-go` | `fresh` | **PASS** | `verify 4/4` | `0` | `166.0s` | `31` | `62,731` | `$0.0229` |
| `better-auth-fix-api-key-run` | `dsh` | `opencode-go` | `fresh` | **PASS** | `verify 4/4` | `1` | `280.3s` | `29` | `135,791` | `$0.0434` |
| `better-auth-fix-api-return-response` | `baekji` | `vercel` | `fresh` | FAIL | `verify 1/4` | `0` | `592.7s` | `120` | `113,701` | `$0.2850` |
| `better-auth-fix-api-return-response` | `dsh` | `vercel` | `fresh` | TO | `verify 1/4` | `1` | `720.0s` | `65` | `203,690` | `$0.3828` |
| `better-auth-fix-oauth-provider-return` | `baekji` | `opencode-go` | `fresh` | FAIL | `verify 4/18` | `1` | `506.6s` | `120` | `111,675` | `$0.0983` |
| `better-auth-fix-oauth-provider-return` | `dsh` | `opencode-go` | `fresh` | FAIL | `verify 14/18` | `1` | `478.8s` | `59` | `206,731` | `$0.0924` |
| `better-auth-fix-resolve-dynamic-baseurl` | `baekji` | `vercel` | `fresh` | **PASS** | `verify 7/7` | `0` | `311.5s` | `44` | `107,633` | `$0.0720` |
| `better-auth-fix-resolve-dynamic-baseurl` | `dsh` | `vercel` | `fresh` | FAIL | `verify 6/7` | `0` | `341.8s` | `33` | `155,149` | `$0.1457` |
| `electric-fix-classify-admission-control` | `baekji` | `opencode-go` | `fresh` | **PASS** | `verify 5/5` | `1` | `483.2s` | `73` | `116,230` | `$0.0702` |
| `electric-fix-classify-admission-control` | `dsh` | `opencode-go` | `fresh` | **PASS** | `verify 5/5` | `0` | `334.3s` | `38` | `135,646` | `$0.0457` |
| `electric-fix-elixir-client-cache` | `baekji` | `vercel` | `fresh` | FAIL | `verify 1/4` | `2` | `519.0s` | `120` | `110,933` | `$0.1952` |
| `electric-fix-elixir-client-cache` | `dsh` | `vercel` | `fresh` | TO | `verify 1/4` | `1` | `720.0s` | `46` | `178,631` | `$0.1389` |
| `electric-fix-resolve-pending-shapes` | `baekji` | `opencode-go` | `fresh` | FAIL | `verify 1/3` | `3` | `470.0s` | `120` | `103,218` | `$0.1023` |
| `electric-fix-resolve-pending-shapes` | `dsh` | `opencode-go` | `fresh` | **PASS** | `verify 3/3` | `1` | `441.5s` | `40` | `178,837` | `$0.0677` |
| `electric-perf-array-filter-eval` | `baekji` | `vercel` | `fresh` | FAIL | `verify 5/6` | `0` | `348.5s` | `38` | `94,605` | `$0.1030` |
| `electric-perf-array-filter-eval` | `dsh` | `vercel` | `fresh` | FAIL | `verify 5/6` | `0` | `482.3s` | `40` | `143,252` | `$0.1301` |
| `firezone-fix-connlib-align-device` | `baekji` | `opencode-go` | `fresh` | FAIL | `verify 1/2` | `1` | `404.2s` | `92` | `92,205` | `$0.0686` |
| `firezone-fix-connlib-align-device` | `dsh` | `opencode-go` | `fresh` | FAIL | `verify 3/4` | `0` | `686.9s` | `96` | `213,081` | `$0.1105` |
| `gitea-fix-codeql-code-scanning` | `baekji` | `vercel` | `fresh` | TO | `verify 2/4` | `2` | `720.0s` | `118` | `117,193` | `$0.2373` |
| `gitea-fix-codeql-code-scanning` | `dsh` | `vercel` | `fresh` | TO | `verify 2/4` | `3` | `720.0s` | `44` | `178,262` | `$0.1472` |
| `gitea-fix-diff-highlight-overlap` | `baekji` | `vercel` | `reused` | FAIL | `verify 2/7` | `2` | `366.1s` | `36` | `84,729` | `$0.0649` |
| `gitea-fix-diff-highlight-overlap` | `dsh` | `vercel` | `reused` | FAIL | `verify 2/7` | `1` | `525.5s` | `31` | `109,401` | `$0.1022` |
| `gitea-fix-force-push-timeline` | `baekji` | `opencode-go` | `fresh` | FAIL | `verify 4/5` | `2` | `301.2s` | `38` | `106,655` | `$0.0410` |
| `gitea-fix-force-push-timeline` | `dsh` | `opencode-go` | `fresh` | FAIL | `verify 4/5` | `2` | `366.6s` | `37` | `133,121` | `$0.0487` |
| `immich-fix-server-live-photo` | `baekji` | `vercel` | `fresh` | **PASS** | `verify 4/4` | `1` | `453.3s` | `45` | `108,046` | `$0.0821` |
| `immich-fix-server-live-photo` | `dsh` | `vercel` | `fresh` | FAIL | `verify 2/4` | `1` | `478.1s` | `34` | `103,593` | `$0.0865` |
| `paperless-ngx-perf-document-counts` | `baekji` | `opencode-go` | `fresh` | **PASS** | `verify 1/1` | `1` | `720.0s` | `117` | `137,372` | `$0.0844` |
| `paperless-ngx-perf-document-counts` | `dsh` | `opencode-go` | `fresh` | **PASS** | `verify 1/1` | `1` | `592.5s` | `67` | `124,107` | `$0.0584` |
| `paperless-ngx-perf-workflow-queries` | `baekji` | `vercel` | `fresh` | **PASS** | `verify 1/1` | `0` | `291.6s` | `32` | `81,266` | `$0.0767` |
| `paperless-ngx-perf-workflow-queries` | `dsh` | `vercel` | `fresh` | **PASS** | `verify 1/1` | `0` | `720.0s` | `45` | `140,865` | `$0.1124` |
| `plausible-fix-cross-site-resource-attach` | `baekji` | `opencode-go` | `fresh` | FAIL | `verify 0/7` | `0` | `466.2s` | `120` | `100,464` | `$0.1155` |
| `plausible-fix-cross-site-resource-attach` | `dsh` | `opencode-go` | `fresh` | **PASS** | `verify 7/7` | `0` | `643.4s` | `90` | `214,501` | `$0.1493` |
| `plausible-fix-top-pages-comparison` | `baekji` | `vercel` | `fresh` | **PASS** | `verify 2/2` | `0` | `251.3s` | `46` | `75,895` | `$0.0700` |
| `plausible-fix-top-pages-comparison` | `dsh` | `vercel` | `fresh` | **PASS** | `verify 2/2` | `0` | `192.3s` | `32` | `85,629` | `$0.0554` |
| `posthog-fix-llm-gateway-add` | `baekji` | `vercel` | `fresh` | FAIL | `verify 2/8` | `0` | `535.0s` | `120` | `109,516` | `$0.1993` |
| `posthog-fix-llm-gateway-add` | `dsh` | `opencode-go` | `reused` | **PASS** | `verify 8/8` | `1` | `409.9s` | `44` | `205,747` | `$0.0693` |
| `posthog-fix-replay-buffering` | `baekji` | `vercel` | `fresh` | FAIL | `verify 1/3` | `0` | `420.2s` | `120` | `95,646` | `$0.3046` |
| `posthog-fix-replay-buffering` | `dsh` | `vercel` | `fresh` | TO | `verify 1/3` | `1` | `720.0s` | `58` | `212,206` | `$0.3650` |
| `prefect-fix-resolve-race-condition` | `baekji` | `opencode-go` | `fresh` | **PASS** | `verify 3/3` | `2` | `720.0s` | `81` | `111,881` | `$0.0706` |
| `prefect-fix-resolve-race-condition` | `dsh` | `opencode-go` | `fresh` | FAIL | `verify 2/3` | `2` | `378.7s` | `57` | `135,475` | `$0.0521` |
| `prefect-fix-task-run-recorder` | `baekji` | `vercel` | `fresh` | FAIL | `verify 2/4` | `1` | `620.3s` | `108` | `115,753` | `$0.2860` |
| `prefect-fix-task-run-recorder` | `dsh` | `vercel` | `fresh` | TO | `verify 2/4` | `1` | `720.0s` | `51` | `184,960` | `$0.1513` |
| `teleport-fix-scoped-kube-clusters` | `baekji` | `opencode-go` | `fresh` | FAIL | `verify 3/9` | `1` | `492.7s` | `120` | `101,734` | `$0.0868` |
| `teleport-fix-scoped-kube-clusters` | `dsh` | `opencode-go` | `fresh` | FAIL | `verify 3/9` | `0` | `422.6s` | `46` | `208,329` | `$0.0694` |
| `turborepo-fix-preserve-package-json` | `baekji` | `vercel` | `fresh` | FAIL | `verify 0/3` | `1` | `525.9s` | `120` | `112,298` | `$0.2229` |
| `turborepo-fix-preserve-package-json` | `dsh` | `vercel` | `fresh` | FAIL | `verify 2/3` | `1` | `710.2s` | `63` | `189,246` | `$0.1759` |
| `turborepo-fix-prune-missing-sources` | `baekji` | `vercel` | `reused` | TO | `verify 2/3` | `1` | `720.0s` | `84` | `151,877` | `$0.1333` |
| `turborepo-fix-prune-missing-sources` | `dsh` | `vercel` | `reused` | FAIL | `verify 1/3` | `1` | `642.5s` | `54` | `151,363` | `$0.1261` |
| `turborepo-perf-reuse-input-hashes` | `baekji` | `opencode-go` | `fresh` | FAIL | `verify 3/4` | `2` | `415.4s` | `120` | `93,966` | `$0.0807` |
| `turborepo-perf-reuse-input-hashes` | `dsh` | `opencode-go` | `fresh` | **PASS** | `verify 4/4` | `0` | `720.0s` | `93` | `216,860` | `$0.1326` |
