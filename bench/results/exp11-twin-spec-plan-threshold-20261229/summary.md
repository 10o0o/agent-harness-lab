# 실험 11 (5단계): Twin-Spec (`Complete` vs `Blank`) × (`Direct` vs `/plan`) 2×2 팩토리얼

- 총 기록: **24회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `complete-direct` | **6/6 (100.0%)** | `$0.0034` (`±$0.0013`) | **$0.0033** | `33.5s` | `100.0%` | `8,488` tok |
| `complete-plan` | **6/6 (100.0%)** | `$0.0075` (`±$0.0031`) | **$0.0072** | `45.3s` | `100.0%` | `14,956` tok |
| `blank-direct` | **5/6 (83.3%)** | `$0.0027` (`±$0.0012`) | **$0.0034** | `20.6s` | `100.0%` | `7,641` tok |
| `blank-plan` | **5/6 (83.3%)** | `$0.0078` (`±$0.0042`) | **$0.0111** | `48.6s` | `100.0%` | `15,685` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`complete-plan_vs_complete-direct` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 +0.0%p, 순구제 +0건, Cost-of-Pass 절감 -119.0%) (비용 CI `[-123.69%, -111.32%]`, 시간 변화 `-58.29%`)
- **`blank-direct_vs_complete-direct` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 -16.7%p, 순구제 -1건, Cost-of-Pass 절감 -5.0%) (비용 CI `[4.55%, 19.92%]`, 시간 변화 `29.23%`)
- **`blank-plan_vs_complete-direct` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 -16.7%p, 순구제 -1건, Cost-of-Pass 절감 -238.7%) (비용 CI `[-237.12%, -132.76%]`, 시간 변화 `-112.21%`)

---

# Complete Spec: `Direct` vs `/plan`

- 총 기록: **12회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `complete-direct` | **6/6 (100.0%)** | `$0.0034` (`±$0.0013`) | **$0.0033** | `33.5s` | `100.0%` | `8,488` tok |
| `complete-plan` | **6/6 (100.0%)** | `$0.0075` (`±$0.0031`) | **$0.0072** | `45.3s` | `100.0%` | `14,956` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`complete-plan_vs_complete-direct` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 +0.0%p, 순구제 +0건, Cost-of-Pass 절감 -119.0%) (비용 CI `[-123.69%, -111.32%]`, 시간 변화 `-58.29%`)

---

# Blank Spec (1줄 모호 지시): `Direct` vs `/plan`

- 총 기록: **12회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `blank-direct` | **5/6 (83.3%)** | `$0.0027` (`±$0.0012`) | **$0.0034** | `20.6s` | `100.0%` | `7,641` tok |
| `blank-plan` | **5/6 (83.3%)** | `$0.0078` (`±$0.0042`) | **$0.0111** | `48.6s` | `100.0%` | `15,685` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`blank-plan_vs_blank-direct` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 +0.0%p, 순구제 +0건, Cost-of-Pass 절감 -222.5%) (비용 CI `[-255.14%, -187.88%]`, 시간 변화 `-199.86%`)

## 상세 원장

| 비교군 (`arm`) | 과제 (`task_id`) | 당락 | 총비용 (`plan`+`build`) | 시간 | 스텝 | ADR 열람 | 도구 호출 |
| :--- | :--- | :---: | ---: | ---: | ---: | :--- | :--- |
| `complete-direct` | `t1-kst-settlement-rollover` | **PASS** | `$0.0025` | `18.4s` | `6` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 1, 'bash': 2, 'grep': 2, 'read': 6}` |
| `complete-direct` | `t1-webhook-idempotency-canonical` | **PASS** | `$0.0020` | `15.9s` | `5` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 1, 'bash': 4}` |
| `complete-direct` | `t2-three-module-compliance-pack` | **PASS** | `$0.0042` | `35.2s` | `8` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 2, 'bash': 5}` |
| `complete-direct` | `t2-three-module-ops-pack` | **PASS** | `$0.0041` | `32.1s` | `8` | `004-ops-runtime-modules.md` | `{'apply_patch': 2, 'bash': 3, 'read': 6}` |
| `complete-direct` | `t3-dag-rollup-1hop-and-occ` | **PASS** | `$0.0036` | `45.7s` | `6` | `005-graph-dag-and-occ.md` | `{'apply_patch': 3, 'bash': 4}` |
| `complete-direct` | `t3-outbox-lease-fencing-dlq` | **PASS** | `$0.0032` | `35.0s` | `8` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 3, 'bash': 5}` |
| `complete-plan` | `t1-kst-settlement-rollover` | **PASS** | `$0.0054` (`$0.0025`+`$0.0028`) | `38.7s` | `8` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md` | `{'apply_patch': 1, 'grep': 3, 'read': 13}` |
| `complete-plan` | `t1-webhook-idempotency-canonical` | **PASS** | `$0.0040` (`$0.0017`+`$0.0023`) | `40.2s` | `5` | `002-webhook-idempotency.md,003-pricing-and-csv-compliance.md` | `{'apply_patch': 1, 'grep': 1, 'read': 7}` |
| `complete-plan` | `t2-three-module-compliance-pack` | **PASS** | `$0.0095` (`$0.0031`+`$0.0063`) | `59.0s` | `8` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 3, 'grep': 6, 'read': 7}` |
| `complete-plan` | `t2-three-module-ops-pack` | **PASS** | `$0.0093` (`$0.0031`+`$0.0062`) | `60.0s` | `6` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 1, 'grep': 1, 'read': 13}` |
| `complete-plan` | `t3-dag-rollup-1hop-and-occ` | **PASS** | `$0.0078` (`$0.0036`+`$0.0042`) | `46.8s` | `6` | `002-webhook-idempotency.md,005-graph-dag-and-occ.md` | `{'apply_patch': 1, 'grep': 3, 'read': 8}` |
| `complete-plan` | `t3-outbox-lease-fencing-dlq` | **PASS** | `$0.0071` (`$0.0024`+`$0.0047`) | `43.8s` | `7` | `001-settlement-timezone.md,002-webhook-idempotency.md,006-outbox-fencing-and-dlq.md` | `{'apply_patch': 1, 'grep': 3, 'read': 11}` |
| `blank-direct` | `t1-kst-settlement-rollover` | **PASS** | `$0.0021` | `14.0s` | `5` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 1, 'bash': 4}` |
| `blank-direct` | `t1-webhook-idempotency-canonical` | **PASS** | `$0.0019` | `15.2s` | `5` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 1, 'bash': 5}` |
| `blank-direct` | `t2-three-module-compliance-pack` | **PASS** | `$0.0043` | `32.5s` | `6` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 1, 'bash': 4}` |
| `blank-direct` | `t2-three-module-ops-pack` | FAIL | `$0.0036` | `26.2s` | `6` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 1, 'bash': 7}` |
| `blank-direct` | `t3-dag-rollup-1hop-and-occ` | **PASS** | `$0.0027` | `23.1s` | `5` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 1, 'bash': 4}` |
| `blank-direct` | `t3-outbox-lease-fencing-dlq` | **PASS** | `$0.0026` | `18.0s` | `5` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'bash': 6}` |
| `blank-plan` | `t1-kst-settlement-rollover` | **PASS** | `$0.0054` (`$0.0024`+`$0.0031`) | `45.6s` | `6` | `001-settlement-timezone.md,003-pricing-and-csv-compliance.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,008-backup-retention.md` | `{'apply_patch': 2, 'grep': 3, 'read': 9}` |
| `blank-plan` | `t1-webhook-idempotency-canonical` | **PASS** | `$0.0062` (`$0.0030`+`$0.0032`) | `48.0s` | `8` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 1, 'grep': 4, 'read': 15}` |
| `blank-plan` | `t2-three-module-compliance-pack` | **PASS** | `$0.0166` (`$0.0065`+`$0.0101`) | `124.1s` | `13` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 4, 'grep': 4, 'read': 25}` |
| `blank-plan` | `t2-three-module-ops-pack` | FAIL | `$0.0117` (`$0.0052`+`$0.0065`) | `77.2s` | `6` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 1, 'grep': 4, 'read': 18}` |
| `blank-plan` | `t3-dag-rollup-1hop-and-occ` | **PASS** | `$0.0079` (`$0.0034`+`$0.0044`) | `49.1s` | `6` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 2, 'grep': 4, 'read': 2}` |
| `blank-plan` | `t3-outbox-lease-fencing-dlq` | **PASS** | `$0.0077` (`$0.0030`+`$0.0047`) | `42.5s` | `6` | `001-settlement-timezone.md,002-webhook-idempotency.md,003-pricing-and-csv-compliance.md,004-ops-runtime-modules.md,005-graph-dag-and-occ.md,006-outbox-fencing-and-dlq.md,007-telemetry-sampling.md,008-backup-retention.md,009-canary-rollout.md,010-schema-naming.md` | `{'apply_patch': 1, 'grep': 2, 'read': 10}` |
