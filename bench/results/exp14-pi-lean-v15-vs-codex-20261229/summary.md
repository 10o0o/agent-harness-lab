# 실험 14: `pi-lean v1.5` (`GPT-6.2 medium`) 7과제 재실측 (vs 순정 `Codex CLI Vanilla`)

- 총 기록: **7회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `pi-lean-v1.5-gpt62` | **3/7 (42.9%)** | `$0.2159` (`±$0.0761`) | **$0.4357** | `234.9s` | `0.0%` | `37,102` tok |

## 상세 원장 (`pi-lean-v1.5-gpt62`, `gpt-6.2-sol` / `medium`)

| 세트 | 과제 (`short`) | 당락 | 세부 통과 | 타임아웃 | 비용 | 시간 | 1턴 tok | 피크 컨텍스트 | 캐시 | 스텝 | 도구 호출 |
| :--- | :--- | :---: | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `set_a_frontier4` | `gh-ralph` | **PASS** | `PASS` | `-` | `$0.1198` | `182.4s` | `4,504` | `22,777` | `90.8%` | `16` | `{'apply_patch': 3, 'bash': 12}` |
| `set_a_frontier4` | `live-a2a-443` | FAIL | `f2p=0/25, p2p=75/75` | `-` | `$0.2159` | `218.1s` | `2,263` | `37,102` | `94.5%` | `28` | `{'apply_patch': 4, 'bash': 24}` |
| `set_a_frontier4` | `live-authlib-802` | FAIL | `f2p=3/4, p2p=18/18` | `-` | `$0.1352` | `142.1s` | `2,849` | `29,615` | `90.5%` | `17` | `{'apply_patch': 2, 'bash': 14}` |
| `set_a_frontier4` | `tb-cython` | **PASS** | `PASS` | `-` | `$0.1517` | `234.9s` | `2,123` | `26,895` | `94.6%` | `32` | `{'bash': 23, 'read': 8}` |
| `set_b_senior3` | `better-auth-fix-api-key-run` | **PASS** | `verify=4/4` | `-` | `$0.2219` | `262.5s` | `3,619` | `44,800` | `92.7%` | `24` | `{'apply_patch': 5, 'bash': 13, 'read': 8}` |
| `set_b_senior3` | `gitea-fix-diff-highlight-overlap` | FAIL | `verify=2/7` | `-` | `$0.2456` | `355.3s` | `2,982` | `43,687` | `95.0%` | `32` | `{'apply_patch': 4, 'bash': 25, 'read': 2}` |
| `set_b_senior3` | `prefect-fix-task-run-recorder` | FAIL | `verify=2/4` | `-` | `$0.2170` | `306.6s` | `4,897` | `43,949` | `93.4%` | `25` | `{'apply_patch': 3, 'bash': 19, 'read': 2}` |
