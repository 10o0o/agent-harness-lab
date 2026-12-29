# 실험 10 (3.5단계): `codemode` 공정 대결 — `mode: only` (3C) & 24툴 멀티-MCP (3D)

- 총 기록: **16회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `pi-lean-v1.4-codemode-only` | **6/8 (75.0%)** | `$0.0126` (`±$0.0093`) | **$0.0165** | `79.2s` | `100.0%` | `43,632` tok |
| `pi-lean-v1.4-mcp-direct` | **3/4 (75.0%)** | `$0.0042` (`±$0.0029`) | **$0.0056** | `24.4s` | `100.0%` | `13,795` tok |
| `pi-lean-v1.4-mcp-codemode` | **4/4 (100.0%)** | `$0.0040` (`±$0.0016`) | **$0.0038** | `28.5s` | `100.0%` | `16,249` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`pi-lean-v1.4-mcp-direct_vs_pi-lean-v1.4-codemode-only` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 +0.0%p, Cost-of-Pass 절감 +66.2%) (비용 CI `[None%, None%]`, 시간 변화 `None%`)
- **`pi-lean-v1.4-mcp-codemode_vs_pi-lean-v1.4-codemode-only` → `ADOPT`**: 해결률 상승 (75.0% → 100.0%, +25.0%p) (비용 CI `[None%, None%]`, 시간 변화 `None%`)

---

# 3D 전용 헤드투헤드: 24툴 멀티-MCP `direct` vs `codemode`

- 총 기록: **8회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `pi-lean-v1.4-mcp-direct` | **3/4 (75.0%)** | `$0.0042` (`±$0.0029`) | **$0.0056** | `24.4s` | `100.0%` | `13,795` tok |
| `pi-lean-v1.4-mcp-codemode` | **4/4 (100.0%)** | `$0.0040` (`±$0.0016`) | **$0.0038** | `28.5s` | `100.0%` | `16,249` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`pi-lean-v1.4-mcp-codemode_vs_pi-lean-v1.4-mcp-direct` → `INCONCLUSIVE`**: 양(+)의 순구제(+1건, +25.0%p) 관찰되었으나 검정력 임계값(순구제>=3 또는 p<0.10) 미달 (McNemar p=1.000) (비용 CI `[-7.99%, 17.29%]`, 시간 변화 `-25.58%`)

## 상세 원장

| 비교군 (`arm`) | 과제 (`short`) | 당락 | 비용 | 시간 | 1턴 tok | 피크 컨텍스트 | 캐시 | 스텝 | 도구 호출 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `pi-lean-v1.4-codemode-only` | `cr-ops-pack` | **PASS** | `$0.0044` | `49.5s` | `2,276` | `10,197` | `83.2%` | `5` | `{'apply_patch': 1, 'bash': 1, 'codemode': 4, 'read': 10}` |
| `pi-lean-v1.4-codemode-only` | `cr-outbox-dlq` | **PASS** | `$0.0056` | `39.7s` | `2,369` | `13,862` | `88.5%` | `8` | `{'apply_patch': 2, 'bash': 2, 'codemode': 7, 'read': 7}` |
| `pi-lean-v1.4-codemode-only` | `gh-plugin` | **PASS** | `$0.0119` | `69.9s` | `4,361` | `42,682` | `89.3%` | `12` | `{'bash': 20, 'codemode': 11}` |
| `pi-lean-v1.4-codemode-only` | `gh-ralph` | **PASS** | `$0.0228` | `214.4s` | `4,494` | `53,282` | `95.5%` | `32` | `{'apply_patch': 1, 'bash': 56, 'codemode': 31}` |
| `pi-lean-v1.4-codemode-only` | `tb-chess` | FAIL | `$0.0069` | `307.6s` | `1,620` | `19,558` | `85.8%` | `16` | `{'bash': 51, 'codemode': 15}` |
| `pi-lean-v1.4-codemode-only` | `tb-cython` | **PASS** | `$0.0197` | `263.7s` | `1,955` | `44,582` | `97.2%` | `54` | `{'bash': 70, 'codemode': 53}` |
| `pi-lean-v1.4-codemode-only` | `live-a2a-443` | **PASS** | `$0.0146` | `79.1s` | `2,139` | `53,625` | `92.3%` | `18` | `{'apply_patch': 2, 'bash': 20, 'codemode': 17, 'read': 15}` |
| `pi-lean-v1.4-codemode-only` | `live-authlib-802` | FAIL | `$0.0133` | `79.3s` | `2,753` | `51,108` | `93.6%` | `19` | `{'apply_patch': 4, 'bash': 19, 'codemode': 18, 'read': 15}` |
| `pi-lean-v1.4-mcp-direct` | `mcp-t1-sla-breach` | **PASS** | `$0.0027` | `16.3s` | `4,188` | `8,318` | `79.2%` | `6` | `{'apply_patch': 1, 'bash': 1, 'mcp__svc_billing__get_sla_contract': 12, 'mcp__svc_billing__get_tenant_usage': 12, 'mcp__svc_billing__list_invoices': 3, 'mcp__svc_billing__list_tenants': 1, 'read': 1}` |
| `pi-lean-v1.4-mcp-direct` | `mcp-t2-bad-deploy` | FAIL | `$0.0056` | `32.7s` | `4,068` | `18,302` | `85.5%` | `10` | `{'apply_patch': 1, 'bash': 2, 'mcp__svc_billing__get_tenant_usage': 12, 'mcp__svc_billing__list_tenants': 1, 'mcp__svc_repos__get_deployment_diff': 1, 'mcp__svc_repos__get_pr_reviews': 1, 'mcp__svc_repos__get_service_config': 1, 'mcp__svc_repos__list_deployments': 1, 'mcp__svc_repos__list_pull_requests': 1, 'mcp__svc_repos__list_services': 1, 'mcp__svc_telemetry__get_incident_detail': 1, 'mcp__svc_telemetry__get_latency_percentiles': 1, 'mcp__svc_telemetry__get_trace_spans': 1, 'mcp__svc_telemetry__list_alerts': 1, 'mcp__svc_telemetry__list_incidents': 2, 'mcp__svc_telemetry__list_oncall_rotations': 1, 'mcp__svc_telemetry__query_error_logs': 1}` |
| `pi-lean-v1.4-mcp-direct` | `mcp-t3-webhook-storm` | **PASS** | `$0.0058` | `13.8s` | `4,082` | `32,303` | `70.5%` | `5` | `{'apply_patch': 1, 'bash': 1, 'mcp__svc_billing__list_tenants': 1, 'mcp__svc_billing__list_webhook_deliveries': 12, 'mcp__svc_repos__list_feature_flags': 1, 'mcp__svc_telemetry__list_incidents': 1}` |
| `pi-lean-v1.4-mcp-direct` | `mcp-t4-phantom-billing` | **PASS** | `$0.0027` | `32.4s` | `4,217` | `9,288` | `84.7%` | `7` | `{'apply_patch': 1, 'bash': 1, 'mcp__svc_billing__get_invoice_line_items': 3, 'mcp__svc_billing__get_tenant_usage': 12, 'mcp__svc_billing__list_credit_adjustments': 13, 'mcp__svc_billing__list_invoices': 1, 'mcp__svc_billing__list_tenants': 1, 'read': 1}` |
| `pi-lean-v1.4-mcp-codemode` | `mcp-t1-sla-breach` | **PASS** | `$0.0033` | `23.6s` | `2,509` | `11,429` | `84.0%` | `10` | `{'apply_patch': 2, 'bash': 1, 'codemode': 6, 'mcp__svc_billing__get_invoice_line_items': 3, 'mcp__svc_billing__get_sla_contract': 12, 'mcp__svc_billing__get_tenant_usage': 12, 'mcp__svc_billing__list_credit_adjustments': 3, 'mcp__svc_billing__list_invoices': 3, 'mcp__svc_billing__list_tenants': 1, 'read': 1}` |
| `pi-lean-v1.4-mcp-codemode` | `mcp-t2-bad-deploy` | **PASS** | `$0.0048` | `23.9s` | `2,391` | `21,844` | `82.3%` | `9` | `{'apply_patch': 1, 'bash': 1, 'codemode': 6, 'mcp__svc_repos__get_deployment_diff': 1, 'mcp__svc_repos__get_pr_reviews': 1, 'mcp__svc_repos__list_deployments': 1, 'mcp__svc_repos__list_pull_requests': 1, 'mcp__svc_telemetry__get_incident_detail': 1, 'mcp__svc_telemetry__list_incidents': 2, 'mcp__svc_telemetry__query_error_logs': 1}` |
| `pi-lean-v1.4-mcp-codemode` | `mcp-t3-webhook-storm` | **PASS** | `$0.0047` | `39.1s` | `2,404` | `21,069` | `79.0%` | `11` | `{'apply_patch': 1, 'bash': 2, 'codemode': 8, 'mcp__svc_billing__list_tenants': 1, 'mcp__svc_billing__list_webhook_deliveries': 24, 'mcp__svc_repos__list_feature_flags': 1}` |
| `pi-lean-v1.4-mcp-codemode` | `mcp-t4-phantom-billing` | **PASS** | `$0.0024` | `33.0s` | `2,538` | `8,993` | `81.5%` | `7` | `{'apply_patch': 1, 'bash': 1, 'codemode': 4, 'mcp__svc_billing__get_invoice_line_items': 12, 'mcp__svc_billing__get_tenant_usage': 12, 'mcp__svc_billing__list_credit_adjustments': 12, 'mcp__svc_billing__list_invoices': 12, 'mcp__svc_billing__list_tenants': 1}` |
