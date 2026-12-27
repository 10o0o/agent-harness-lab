# 4군 통제 A/B 벤치마크 실측 보고서 (Cost-of-Pass · 속도 · 컨텍스트 위생)

- 총 스케줄 실행 횟수: **72회** (유효 완료 **65회**, 구독 주간 쿼터 소진 중도 차단 **7회** 분리 제외) (호스트 단일 Trial 순차 격리 실행, `bwrap` 클린룸 + 숨김 Oracle 채점)
- 비용 기준: `bench/price_sheet.json` (`2026-12-27` 공식 API 종량제 환산 단가 고정, `session_v2` 부모+자식 트리 전체 합산)

## 1. 비교군 전체 집계 (유효 실행 기준 중앙값 및 사분위수 범위 IQR)

| 비교군 (Arm) | 유효 통과율 (쿼터차단) | 과제당 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 (IQR) | 저가 오프로딩 비중 | 부모 피크 컨텍스트 | 캐시 적중률 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `heavy-harness` | **15/15 (100.0%)** (+쿼터차단 3) | `$0.7315` (`±$0.9055`) | **$0.9061** | `215.0s` (`±115.4s`) | `12.8%` | `71,395` tok | `94.7%` |
| `thin-harness` | **16/16 (100.0%)** (+쿼터차단 2) | `$0.2641` (`±$0.4127`) | **$0.4784** | `169.5s` (`±166.5s`) | `31.2%` | `38,088` tok | `90.5%` |
| `vanilla-flash` | **18/18 (100.0%)** | `$0.0044` (`±$0.0022`) | **$0.0047** | `31.0s` (`±17.9s`) | `100.0%` | `12,165` tok | `83.7%` |
| `vanilla-frontier` | **16/16 (100.0%)** (+쿼터차단 2) | `$0.0847` (`±$0.0235`) | **$0.0848** | `33.9s` (`±14.8s`) | `0.0%` | `18,446` tok | `84.4%` |

## 2. 대응 표본 부트스트랩 비교 (Paired Bootstrap 95% CI, 5,000회 재표집)

- **`thin_vs_vanilla_frontier`**: 평균 환산 비용 변화 **`-453.1%`** (95% CI `[-683.55%, -222.0%]`), 소요 시간 변화 **`-430.35%`** (95% CI `[-545.84%, -289.15%]`)
  - 부모 세션 최대 컨텍스트 피크 절감률: **`-120.83%`** (95% CI `[-157.93%, -85.76%]`)
- **`thin_vs_heavy_harness`**: 평균 환산 비용 변화 **`47.9%`** (95% CI `[31.56%, 64.18%]`), 소요 시간 변화 **`22.76%`** (95% CI `[5.11%, 42.88%]`)
  - 부모 세션 최대 컨텍스트 피크 절감률: **`44.37%`** (95% CI `[38.96%, 49.64%]`)

## 3. 난이도 계층(Tier 1–3)별 통과율 · Cost-of-Pass · 속도

| 비교군 | 계층 | 통과 | Cost-of-Pass ($) | 비용 중앙값 ($) | 소요 시간 중앙값 (s) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `heavy-harness` | Tier 1 (미지 위치 탐색+수정) | `6/6` | `$0.5752` | `$0.4513` | `155.7s` |
| `heavy-harness` | Tier 2 (3모듈 직교 병렬 구현) | `5/5` | `$1.5553` | `$1.5874` | `308.3s` |
| `heavy-harness` | Tier 3 (고위험 계약·경계 조건) | `4/4` | `$0.5911` | `$0.5653` | `212.8s` |
| `thin-harness` | Tier 1 (미지 위치 탐색+수정) | `6/6` | `$0.1744` | `$0.1461` | `74.2s` |
| `thin-harness` | Tier 2 (3모듈 직교 병렬 구현) | `6/6` | `$0.8396` | `$0.7503` | `274.0s` |
| `thin-harness` | Tier 3 (고위험 계약·경계 조건) | `4/4` | `$0.3926` | `$0.3976` | `180.6s` |
| `vanilla-flash` | Tier 1 (미지 위치 탐색+수정) | `6/6` | `$0.0034` | `$0.0032` | `22.5s` |
| `vanilla-flash` | Tier 2 (3모듈 직교 병렬 구현) | `6/6` | `$0.0065` | `$0.0061` | `49.0s` |
| `vanilla-flash` | Tier 3 (고위험 계약·경계 조건) | `6/6` | `$0.0042` | `$0.0042` | `30.6s` |
| `vanilla-frontier` | Tier 1 (미지 위치 탐색+수정) | `6/6` | `$0.0689` | `$0.0707` | `24.6s` |
| `vanilla-frontier` | Tier 2 (3모듈 직교 병렬 구현) | `6/6` | `$0.1006` | `$0.1010` | `41.3s` |
| `vanilla-frontier` | Tier 3 (고위험 계약·경계 조건) | `4/4` | `$0.0848` | `$0.0847` | `33.9s` |

## 4. 개별 Trial 원장

| # | 과제 | 계층 | 비교군 | 통과 | 비용 ($) | 시간 (s) | 트리 세션(자식) | 오프로딩 (%) | 부모 피크 (tok) |
| ---: | :--- | :---: | :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `t1-kst-settlement-rollover` | T1 | `vanilla-frontier` | **PASS** | `$0.0738` | `25.0` | `1 (0)` | `0.0%` | `17,723` |
| 2 | `t1-kst-settlement-rollover` | T1 | `vanilla-flash` | **PASS** | `$0.0038` | `27.7` | `1 (0)` | `100.0%` | `12,100` |
| 3 | `t1-kst-settlement-rollover` | T1 | `heavy-harness` | **PASS** | `$0.3446` | `113.0` | `2 (1)` | `17.7%` | `57,145` |
| 4 | `t2-three-module-compliance-pack` | T2 | `vanilla-frontier` | **PASS** | `$0.1025` | `41.0` | `1 (0)` | `0.0%` | `19,630` |
| 5 | `t2-three-module-compliance-pack` | T2 | `vanilla-flash` | **PASS** | `$0.0062` | `50.8` | `1 (0)` | `100.0%` | `16,114` |
| 6 | `t2-three-module-compliance-pack` | T2 | `heavy-harness` | **PASS** | `$1.7779` | `309.8` | `6 (5)` | `2.6%` | `92,951` |
| 7 | `t2-three-module-ops-pack` | T2 | `vanilla-flash` | **PASS** | `$0.0089` | `58.0` | `1 (0)` | `100.0%` | `17,150` |
| 8 | `t2-three-module-ops-pack` | T2 | `heavy-harness` | **PASS** | `$1.5874` | `361.3` | `7 (6)` | `10.7%` | `98,059` |
| 9 | `t2-three-module-ops-pack` | T2 | `vanilla-frontier` | **PASS** | `$0.0958` | `39.3` | `1 (0)` | `0.0%` | `18,679` |
| 10 | `t1-kst-settlement-rollover` | T1 | `thin-harness` | **PASS** | `$0.1441` | `72.9` | `2 (1)` | `33.0%` | `31,248` |
| 11 | `t2-three-module-compliance-pack` | T2 | `thin-harness` | **PASS** | `$1.5573` | `325.1` | `8 (7)` | `5.1%` | `60,809` |
| 12 | `t2-three-module-ops-pack` | T2 | `thin-harness` | **PASS** | `$1.1104` | `327.6` | `12 (11)` | `16.4%` | `65,999` |
| 13 | `t1-webhook-idempotency-canonical` | T1 | `vanilla-flash` | **PASS** | `$0.0031` | `19.1` | `1 (0)` | `100.0%` | `9,821` |
| 14 | `t1-webhook-idempotency-canonical` | T1 | `heavy-harness` | **PASS** | `$0.9130` | `215.0` | `3 (2)` | `0.0%` | `62,544` |
| 15 | `t1-webhook-idempotency-canonical` | T1 | `thin-harness` | **PASS** | `$0.3137` | `71.3` | `2 (1)` | `0.0%` | `30,422` |
| 16 | `t1-webhook-idempotency-canonical` | T1 | `vanilla-frontier` | **PASS** | `$0.0726` | `23.6` | `1 (0)` | `0.0%` | `20,652` |
| 17 | `t3-dag-rollup-1hop-and-occ` | T3 | `vanilla-frontier` | **PASS** | `$0.0870` | `29.3` | `1 (0)` | `0.0%` | `21,962` |
| 18 | `t3-dag-rollup-1hop-and-occ` | T3 | `vanilla-flash` | **PASS** | `$0.0053` | `41.3` | `1 (0)` | `100.0%` | `13,366` |
| 19 | `t3-dag-rollup-1hop-and-occ` | T3 | `heavy-harness` | **PASS** | `$0.5022` | `202.7` | `2 (1)` | `20.2%` | `73,213` |
| 20 | `t3-dag-rollup-1hop-and-occ` | T3 | `thin-harness` | **PASS** | `$0.1796` | `89.5` | `2 (1)` | `23.0%` | `39,135` |
| 21 | `t3-outbox-lease-fencing-dlq` | T3 | `vanilla-flash` | **PASS** | `$0.0032` | `21.0` | `1 (0)` | `100.0%` | `11,024` |
| 22 | `t3-outbox-lease-fencing-dlq` | T3 | `heavy-harness` | **PASS** | `$0.7315` | `233.4` | `3 (2)` | `12.8%` | `73,601` |
| 23 | `t3-outbox-lease-fencing-dlq` | T3 | `thin-harness` | **PASS** | `$0.5954` | `189.5` | `5 (4)` | `20.9%` | `45,612` |
| 24 | `t3-outbox-lease-fencing-dlq` | T3 | `vanilla-frontier` | **PASS** | `$0.0864` | `33.2` | `1 (0)` | `0.0%` | `18,214` |
| 25 | `t1-kst-settlement-rollover` | T1 | `heavy-harness` | **PASS** | `$0.3590` | `158.4` | `2 (1)` | `18.1%` | `61,031` |
| 26 | `t1-kst-settlement-rollover` | T1 | `thin-harness` | **PASS** | `$0.1481` | `81.7` | `2 (1)` | `33.5%` | `32,010` |
| 27 | `t1-kst-settlement-rollover` | T1 | `vanilla-frontier` | **PASS** | `$0.0764` | `29.7` | `1 (0)` | `0.0%` | `17,632` |
| 28 | `t1-kst-settlement-rollover` | T1 | `vanilla-flash` | **PASS** | `$0.0031` | `18.9` | `1 (0)` | `100.0%` | `10,007` |
| 29 | `t1-webhook-idempotency-canonical` | T1 | `thin-harness` | **PASS** | `$0.1345` | `75.6` | `2 (1)` | `27.5%` | `28,399` |
| 30 | `t1-webhook-idempotency-canonical` | T1 | `vanilla-frontier` | **PASS** | `$0.0687` | `26.2` | `1 (0)` | `0.0%` | `17,550` |
| 31 | `t1-webhook-idempotency-canonical` | T1 | `vanilla-flash` | **PASS** | `$0.0041` | `29.1` | `1 (0)` | `100.0%` | `11,514` |
| 32 | `t1-webhook-idempotency-canonical` | T1 | `heavy-harness` | **PASS** | `$0.9318` | `195.6` | `3 (2)` | `0.0%` | `64,092` |
| 33 | `t2-three-module-compliance-pack` | T2 | `vanilla-frontier` | **PASS** | `$0.1054` | `40.6` | `1 (0)` | `0.0%` | `21,702` |
| 34 | `t2-three-module-compliance-pack` | T2 | `vanilla-flash` | **PASS** | `$0.0056` | `43.2` | `1 (0)` | `100.0%` | `14,380` |
| 35 | `t2-three-module-compliance-pack` | T2 | `heavy-harness` | **PASS** | `$1.5944` | `288.4` | `6 (5)` | `4.0%` | `86,592` |
| 36 | `t2-three-module-compliance-pack` | T2 | `thin-harness` | **PASS** | `$0.3902` | `222.8` | `4 (3)` | `41.2%` | `41,702` |
| 37 | `t2-three-module-ops-pack` | T2 | `vanilla-flash` | **PASS** | `$0.0059` | `47.1` | `1 (0)` | `100.0%` | `14,785` |
| 38 | `t2-three-module-ops-pack` | T2 | `heavy-harness` | **PASS** | `$1.2582` | `294.6` | `6 (5)` | `12.2%` | `80,417` |
| 39 | `t2-three-module-ops-pack` | T2 | `thin-harness` | **PASS** | `$1.4437` | `332.3` | `8 (7)` | `11.2%` | `65,174` |
| 40 | `t2-three-module-ops-pack` | T2 | `vanilla-frontier` | **PASS** | `$0.0995` | `41.7` | `1 (0)` | `0.0%` | `19,106` |
| 41 | `t3-dag-rollup-1hop-and-occ` | T3 | `heavy-harness` | **PASS** | `$0.5038` | `222.9` | `2 (1)` | `20.5%` | `71,395` |
| 42 | `t3-dag-rollup-1hop-and-occ` | T3 | `thin-harness` | **PASS** | `$0.2145` | `171.7` | `3 (2)` | `40.1%` | `39,366` |
| 43 | `t3-dag-rollup-1hop-and-occ` | T3 | `vanilla-frontier` | **PASS** | `$0.0829` | `34.6` | `1 (0)` | `0.0%` | `17,604` |
| 44 | `t3-dag-rollup-1hop-and-occ` | T3 | `vanilla-flash` | **PASS** | `$0.0047` | `38.3` | `1 (0)` | `100.0%` | `12,230` |
| 45 | `t3-outbox-lease-fencing-dlq` | T3 | `thin-harness` | **PASS** | `$0.5807` | `318.2` | `6 (5)` | `36.1%` | `49,590` |
| 46 | `t3-outbox-lease-fencing-dlq` | T3 | `vanilla-frontier` | **PASS** | `$0.0829` | `35.4` | `1 (0)` | `0.0%` | `17,811` |
| 47 | `t3-outbox-lease-fencing-dlq` | T3 | `vanilla-flash` | **PASS** | `$0.0048` | `33.0` | `1 (0)` | `100.0%` | `15,472` |
| 48 | `t3-outbox-lease-fencing-dlq` | T3 | `heavy-harness` | **PASS** | `$0.6269` | `193.9` | `3 (2)` | `13.4%` | `69,381` |
| 49 | `t1-kst-settlement-rollover` | T1 | `vanilla-frontier` | **PASS** | `$0.0609` | `23.6` | `1 (0)` | `0.0%` | `17,206` |
| 50 | `t1-kst-settlement-rollover` | T1 | `vanilla-flash` | **PASS** | `$0.0034` | `24.6` | `1 (0)` | `100.0%` | `10,413` |
| 51 | `t1-kst-settlement-rollover` | T1 | `heavy-harness` | **PASS** | `$0.3765` | `132.9` | `2 (1)` | `14.6%` | `64,346` |
| 52 | `t1-kst-settlement-rollover` | T1 | `thin-harness` | **PASS** | `$0.1848` | `89.3` | `2 (1)` | `30.5%` | `33,963` |
| 53 | `t1-webhook-idempotency-canonical` | T1 | `vanilla-flash` | **PASS** | `$0.0029` | `20.3` | `1 (0)` | `100.0%` | `10,368` |
| 54 | `t1-webhook-idempotency-canonical` | T1 | `heavy-harness` | **PASS** | `$0.5262` | `153.1` | `3 (2)` | `13.3%` | `59,640` |
| 55 | `t1-webhook-idempotency-canonical` | T1 | `thin-harness` | **PASS** | `$0.1211` | `67.6` | `2 (1)` | `31.8%` | `27,802` |
| 56 | `t1-webhook-idempotency-canonical` | T1 | `vanilla-frontier` | **PASS** | `$0.0610` | `24.3` | `1 (0)` | `0.0%` | `16,970` |
| 57 | `t2-three-module-compliance-pack` | T2 | `heavy-harness` | **PASS** | `$1.5589` | `308.3` | `6 (5)` | `2.8%` | `100,179` |
| 58 | `t2-three-module-compliance-pack` | T2 | `thin-harness` | **PASS** | `$0.1867` | `208.9` | `2 (1)` | `52.8%` | `37,042` |
| 59 | `t2-three-module-compliance-pack` | T2 | `vanilla-frontier` | **PASS** | `$0.1042` | `45.4` | `1 (0)` | `0.0%` | `20,310` |
| 60 | `t2-three-module-compliance-pack` | T2 | `vanilla-flash` | **PASS** | `$0.0069` | `51.2` | `1 (0)` | `100.0%` | `18,413` |
| 61 | `t2-three-module-ops-pack` | T2 | `thin-harness` | **PASS** | `$0.3492` | `167.3` | `4 (3)` | `38.0%` | `34,539` |
| 62 | `t2-three-module-ops-pack` | T2 | `vanilla-frontier` | **PASS** | `$0.0962` | `43.6` | `1 (0)` | `0.0%` | `18,923` |
| 63 | `t2-three-module-ops-pack` | T2 | `vanilla-flash` | **PASS** | `$0.0056` | `38.4` | `1 (0)` | `100.0%` | `13,942` |
| 64 | `t2-three-module-ops-pack` | T2 | `heavy-harness` | **QUOTA_LIMIT** | `$1.1126` | `209.7` | `5 (4)` | `21.3%` | `75,976` |
| 65 | `t3-dag-rollup-1hop-and-occ` | T3 | `vanilla-frontier` | **QUOTA_LIMIT** | `$0.0000` | `3.0` | `1 (0)` | `0.0%` | `0` |
| 66 | `t3-dag-rollup-1hop-and-occ` | T3 | `vanilla-flash` | **PASS** | `$0.0036` | `28.2` | `1 (0)` | `100.0%` | `11,649` |
| 67 | `t3-dag-rollup-1hop-and-occ` | T3 | `heavy-harness` | **QUOTA_LIMIT** | `$0.0000` | `2.9` | `1 (0)` | `0.0%` | `0` |
| 68 | `t3-dag-rollup-1hop-and-occ` | T3 | `thin-harness` | **QUOTA_LIMIT** | `$0.0000` | `2.8` | `1 (0)` | `0.0%` | `0` |
| 69 | `t3-outbox-lease-fencing-dlq` | T3 | `vanilla-flash` | **PASS** | `$0.0035` | `25.3` | `1 (0)` | `100.0%` | `11,487` |
| 70 | `t3-outbox-lease-fencing-dlq` | T3 | `heavy-harness` | **QUOTA_LIMIT** | `$0.0000` | `2.9` | `1 (0)` | `0.0%` | `0` |
| 71 | `t3-outbox-lease-fencing-dlq` | T3 | `thin-harness` | **QUOTA_LIMIT** | `$0.0000` | `2.9` | `1 (0)` | `0.0%` | `0` |
| 72 | `t3-outbox-lease-fencing-dlq` | T3 | `vanilla-frontier` | **QUOTA_LIMIT** | `$0.0000` | `2.8` | `1 (0)` | `0.0%` | `0` |
