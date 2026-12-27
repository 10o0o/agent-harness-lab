# 벤치마크 리포트 (suite3-polyglot-quick-openai-go-20261227)

- 총 기록: **23회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `vanilla-flash` | **6/6 (100.0%)** | `$0.0024` (`±$0.0005`) | **$0.0023** | `19.0s` | `100.0%` | `9,541` tok |
| `thin-flash-guards` | **6/6 (100.0%)** | `$0.0044` (`±$0.0011`) | **$0.0046** | `16.9s` | `100.0%` | `16,194` tok |
| `orchestrator-flash-only` | **6/6 (100.0%)** | `$0.7063` (`±$0.0510`) | **$0.7011** | `429.5s` | `71.1%` | `17,932` tok |
| `orchestrator-with-escalation` | **5/5 (100.0%)** | `$0.7624` (`±$0.1740`) | **$0.7970** | `362.3s` | `51.1%` | `20,058` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`thin-flash-guards_vs_vanilla-flash` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 +0.0%p, Cost-of-Pass 절감 -102.2%) (비용 CI `[-161.07%, -53.67%]`, 시간 변화 `-162.73%`)
- **`orchestrator-flash-only_vs_vanilla-flash` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 +0.0%p, Cost-of-Pass 절감 -30463.9%) (비용 CI `[-36292.46%, -26020.99%]`, 시간 변화 `-2316.75%`)
- **`orchestrator-with-escalation_vs_vanilla-flash` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 +0.0%p, Cost-of-Pass 절감 -34640.9%) (비용 CI `[-40106.1%, -27365.78%]`, 시간 변화 `-1693.68%`)
