# 4군 통제 A/B 벤치마크 실측 보고서 (Cost-of-Pass · 속도 · 컨텍스트 위생)

- 총 실행 횟수: **24회** (호스트 단일 Trial 순차 격리 실행, `bwrap` 클린룸 + 숨김 Oracle 채점)
- 비용 기준: `bench/price_sheet.json` (`2026-12-27` 공식 API 종량제 환산 단가 고정, `session_v2` 부모+자식 트리 전체 합산)

## 1. 비교군 전체 집계 (중앙값 및 사분위수 범위 IQR)

| 비교군 (Arm) | 숨김 Oracle 통과율 | 과제당 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 (IQR) | 저가 오프로딩 비중 | 부모 피크 컨텍스트 | 캐시 적중률 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `vanilla-frontier` | **6/6 (100.0%)** | `$0.0867` (`±$0.0166`) | **$0.0863** | `31.3s` (`±11.7s`) | `0.0%` | `19,154` tok | `83.0%` |
| `vanilla-flash` | **6/6 (100.0%)** | `$0.0045` (`±$0.0026`) | **$0.0051** | `34.5s` (`±25.8s`) | `100.0%` | `12,733` tok | `82.3%` |
| `heavy-harness` | **6/6 (100.0%)** | `$0.8223` (`±$0.8593`) | **$0.9761** | `224.2s` (`±84.9s`) | `11.7%` | `73,407` tok | `94.6%` |
| `thin-harness` | **6/6 (100.0%)** | `$0.4546` (`±$0.7685`) | **$0.6501** | `139.5s` (`±214.2s`) | `18.6%` | `42,373` tok | `90.0%` |

## 2. 대응 표본 부트스트랩 비교 (Paired Bootstrap 95% CI, 5,000회 재표집)

- **`thin_vs_vanilla_frontier`**: 평균 환산 비용 변화 **`-652.89%`** (95% CI `[-1057.51%, -223.88%]`), 소요 시간 변화 **`-462.27%`** (95% CI `[-627.44%, -254.07%]`)
  - 부모 세션 최대 컨텍스트 피크 절감률: **`-133.81%`** (95% CI `[-196.57%, -77.96%]`)
- **`thin_vs_heavy_harness`**: 평균 환산 비용 변화 **`33.4%`** (95% CI `[19.11%, 55.82%]`), 소요 시간 변화 **`25.03%`** (95% CI `[7.15%, 50.58%]`)

## 3. 난이도 계층(Tier 1–3)별 통과율 · Cost-of-Pass · 속도

| 비교군 | 계층 | 통과 | Cost-of-Pass ($) | 비용 중앙값 ($) | 소요 시간 중앙값 (s) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `vanilla-frontier` | Tier 1 (미지 위치 탐색+수정) | `2/2` | `$0.0732` | `$0.0732` | `24.3s` |
| `vanilla-frontier` | Tier 2 (3모듈 직교 병렬 구현) | `2/2` | `$0.0991` | `$0.0991` | `40.1s` |
| `vanilla-frontier` | Tier 3 (고위험 계약·경계 조건) | `2/2` | `$0.0867` | `$0.0867` | `31.3s` |
| `vanilla-flash` | Tier 1 (미지 위치 탐색+수정) | `2/2` | `$0.0034` | `$0.0034` | `23.4s` |
| `vanilla-flash` | Tier 2 (3모듈 직교 병렬 구현) | `2/2` | `$0.0075` | `$0.0075` | `54.4s` |
| `vanilla-flash` | Tier 3 (고위험 계약·경계 조건) | `2/2` | `$0.0042` | `$0.0042` | `31.1s` |
| `heavy-harness` | Tier 1 (미지 위치 탐색+수정) | `2/2` | `$0.6288` | `$0.6288` | `164.0s` |
| `heavy-harness` | Tier 2 (3모듈 직교 병렬 구현) | `2/2` | `$1.6827` | `$1.6827` | `335.6s` |
| `heavy-harness` | Tier 3 (고위험 계약·경계 조건) | `2/2` | `$0.6169` | `$0.6169` | `218.1s` |
| `thin-harness` | Tier 1 (미지 위치 탐색+수정) | `2/2` | `$0.2289` | `$0.2289` | `72.1s` |
| `thin-harness` | Tier 2 (3모듈 직교 병렬 구현) | `2/2` | `$1.3338` | `$1.3338` | `326.4s` |
| `thin-harness` | Tier 3 (고위험 계약·경계 조건) | `2/2` | `$0.3875` | `$0.3875` | `139.5s` |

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
