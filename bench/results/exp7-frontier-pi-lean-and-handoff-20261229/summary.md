# 실험 7 (2단계): 프론티어 GPT-6.2 × pi-lean v1.2 Solo & Warm /handoff 승격 검증

- 총 기록: **6회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `pi-lean-v1.2-gpt62-solo` | **2/4 (50.0%)** | `$0.1885` (`±$0.0368`) | **$0.3867** | `203.8s` | `0.0%` | `43,398` tok |
| `pi-lean-v1.2-warm-handoff` | **1/2 (50.0%)** | `$0.4546` (`±$0.2071`) | **$0.9091** | `555.9s` | `0.0%` | `69,051` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`pi-lean-v1.2-warm-handoff_vs_pi-lean-v1.2-gpt62-solo` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 +0.0%p, 순구제 +0건, Cost-of-Pass 절감 -135.1%) (비용 CI `[-2.68%, -2.68%]`, 시간 변화 `-7.32%`)

## 3. 과제별 상세 원장 (Part A Solo & Part B Warm /handoff)

| 비교군 (`arm`) | 과제 (`short`) | 당락 | Frontier 비용 | 총합 비용(Flash+Handoff 포함) | 소요 시간 | 1턴 tok | 캐시 | 도구 호출 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `pi-lean-v1.2-gpt62-solo` | `tb-cython` | **PASS** | `$0.1782` | `$0.1782` | `217.7s` | `1,951` | `92.3%` | `{'bash': 22}` |
| `pi-lean-v1.2-gpt62-solo` | `live-a2a-443` | FAIL | `$0.1988` | `$0.1988` | `157.1s` | `2,092` | `91.7%` | `{'bash': 12, 'edit': 13, 'grep': 1, 'read': 14}` |
| `pi-lean-v1.2-gpt62-solo` | `live-authlib-802` | FAIL | `$0.2410` | `$0.2410` | `190.0s` | `2,677` | `94.1%` | `{'bash': 4, 'edit': 10, 'grep': 5, 'read': 27}` |
| `pi-lean-v1.2-gpt62-solo` | `gh-ralph` | **PASS** | `$0.1555` | `$0.1555` | `540.0s` | `4,334` | `89.0%` | `{'bash': 13, 'read': 6}` |
| `pi-lean-v1.2-warm-handoff` | `live-authlib-802` | FAIL | `$0.2475` | `$0.2694` | `203.9s` | `3,405` | `94.0%` | `{'bash': 6, 'edit': 9, 'grep': 4, 'read': 24}` |
| `pi-lean-v1.2-warm-handoff` | `openlib-py-2` | **PASS** | `$0.6617` | `$0.7591` | `907.8s` | `5,438` | `96.7%` | `{'bash': 24, 'edit': 18, 'read': 13, 'write': 1}` |
