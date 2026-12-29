# OpenCode Ultra-Thin vs pi-lean 동일 과제 클린룸 실측

- 총 기록: **24회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `opencode-ultra-thin` | **6/8 (75.0%)** | `$0.0129` (`±$0.0073`) | **$0.0157** | `76.2s` | `100.0%` | `47,821` tok |
| `pi-lean-v1` | **7/8 (87.5%)** | `$0.0141` (`±$0.0106`) | **$0.0163** | `131.6s` | `100.0%` | `46,877` tok |
| `pi-lean-v1.1` | **7/8 (87.5%)** | `$0.0146` (`±$0.0100`) | **$0.0158** | `140.4s` | `100.0%` | `46,253` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`pi-lean-v1_vs_opencode-ultra-thin` → `INCONCLUSIVE`**: 양(+)의 순구제(+1건, +12.5%p) 관찰되었으나 검정력 임계값(순구제>=3 또는 p<0.10) 미달 (McNemar p=1.000) (비용 CI `[-82.35%, 18.02%]`, 시간 변화 `-87.02%`)
- **`pi-lean-v1.1_vs_opencode-ultra-thin` → `INCONCLUSIVE`**: 양(+)의 순구제(+1건, +12.5%p) 관찰되었으나 검정력 임계값(순구제>=3 또는 p<0.10) 미달 (McNemar p=1.000) (비용 CI `[-60.7%, 9.99%]`, 시간 변화 `-79.4%`)

## 3. 1턴 초기 프롬프트 토큰 · 캐시 히트율 · 과제별 1:1 대조

| 과제 (`short`) | 데이터셋 | `opencode-ultra-thin` (당락 · 비용 · 시간 · 1턴 tok · 캐시) | `pi-lean-v1` (당락 · 비용 · 시간 · 1턴 tok · 캐시) | `pi-lean-v1.1` (당락 · 비용 · 시간 · 1턴 tok · 캐시) |
| :--- | :--- | :--- | :--- | :--- |
| `cr-ops-pack` | `cleanroom` | **PASS** · `$0.0064` · `35.4s` · 1st `7,761` tok · cache `76.2%` | **PASS** · `$0.0046` · `35.4s` · 1st `2,454` tok · cache `88.4%` | **PASS** · `$0.0058` · `41.0s` · 1st `2,871` tok · cache `77.3%` |
| `cr-outbox-dlq` | `cleanroom` | **PASS** · `$0.0037` · `20.7s` · 1st `7,865` tok · cache `75.9%` | **PASS** · `$0.0032` · `22.4s` · 1st `2,549` tok · cache `77.3%` | **PASS** · `$0.0026` · `16.6s` · 1st `2,963` tok · cache `69.2%` |
| `gh-plugin` | `git_history` | **PASS** · `$0.0127` · `91.0s` · 1st `7,559` tok · cache `90.2%` | **PASS** · `$0.0110` · `98.2s` · 1st `4,545` tok · cache `90.0%` | **PASS** · `$0.0108` · `102.9s` · 1st `4,957` tok · cache `89.2%` |
| `gh-ralph` | `git_history` | **PASS** · `$0.0152` · `114.2s` · 1st `7,459` tok · cache `90.9%` | **PASS** · `$0.0189` · `203.5s` · 1st `4,676` tok · cache `95.8%` | **PASS** · `$0.0228` · `215.3s` · 1st `5,090` tok · cache `93.4%` |
| `tb-chess` | `tbench` | FAIL · `$0.0062` · `216.8s` · 1st `7,386` tok · cache `88.8%` | **PASS** · `$0.0231` · `394.2s` · 1st `1,801` tok · cache `92.0%` | **PASS** · `$0.0196` · `507.6s` · 1st `2,217` tok · cache `96.7%` |
| `tb-cython` | `tbench` | **PASS** · `$0.0240` · `193.8s` · 1st `7,731` tok · cache `95.3%` | **PASS** · `$0.0173` · `164.9s` · 1st `2,133` tok · cache `93.0%` | **PASS** · `$0.0198` · `177.8s` · 1st `2,550` tok · cache `94.3%` |
| `live-a2a-443` | `swebench_live` | **PASS** · `$0.0131` · `52.4s` · 1st `7,564` tok · cache `90.5%` | **PASS** · `$0.0252` · `496.9s` · 1st `2,317` tok · cache `94.7%` | **PASS** · `$0.0156` · `79.3s` · 1st `2,733` tok · cache `92.0%` |
| `live-authlib-802` | `swebench_live` | FAIL · `$0.0132` · `61.5s` · 1st `7,850` tok · cache `90.8%` | FAIL · `$0.0109` · `54.2s` · 1st `2,933` tok · cache `90.9%` | FAIL · `$0.0136` · `269.2s` · 1st `3,349` tok · cache `94.1%` |
