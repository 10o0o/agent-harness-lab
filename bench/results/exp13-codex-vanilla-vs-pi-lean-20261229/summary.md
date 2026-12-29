# 실험 13: 순정 `Codex CLI Vanilla (0.180.0)` (`GPT-6.2 medium`) 7과제 실측

- 총 기록: **7회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `codex-cli-vanilla` | **4/7 (57.1%)** | `$0.2098` (`±$0.0833`) | **$0.4274** | `154.2s` | `0.0%` | `51,396` tok |

## 상세 원장 (`codex-cli-vanilla`, `gpt-6.2-sol` / `medium`)

| 세트 | 과제 (`short`) | 당락 | 세부 통과 | 비용 | 시간 | 1턴 tok | 피크 컨텍스트 | 캐시 | 스텝 | 도구 호출 |
| :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `set_a_frontier4` | `gh-ralph` | **PASS** | `PASS` | `$0.1506` | `132.7s` | `13,955` | `38,212` | `93.9%` | `15` | `{'exec': 14, 'file_change': 2}` |
| `set_a_frontier4` | `live-a2a-443` | **PASS** | `f2p=0/25, p2p=0/75` | `$0.2314` | `118.8s` | `12,460` | `64,710` | `93.0%` | `18` | `{'exec': 17}` |
| `set_a_frontier4` | `live-authlib-802` | FAIL | `f2p=3/4, p2p=18/18` | `$0.2009` | `123.7s` | `12,706` | `50,521` | `93.5%` | `17` | `{'exec': 16, 'file_change': 3}` |
| `set_a_frontier4` | `tb-cython` | **PASS** | `PASS` | `$0.2098` | `154.2s` | `12,635` | `45,875` | `96.2%` | `32` | `{'exec': 31}` |
| `set_b_senior3` | `better-auth-fix-api-key-run` | **PASS** | `verify=4/4` | `$0.1993` | `158.6s` | `12,549` | `51,396` | `92.7%` | `16` | `{'exec': 15}` |
| `set_b_senior3` | `gitea-fix-diff-highlight-overlap` | FAIL | `verify=2/7` | `$0.3821` | `297.5s` | `12,612` | `66,823` | `97.1%` | `45` | `{'exec': 44}` |
| `set_b_senior3` | `prefect-fix-task-run-recorder` | FAIL | `verify=2/4` | `$0.3355` | `271.0s` | `14,475` | `56,107` | `97.0%` | `35` | `{'exec': 34}` |
