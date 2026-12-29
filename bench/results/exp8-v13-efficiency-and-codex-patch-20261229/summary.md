# 실험 8 (`pi-lean v1.3`): I/O 다이어트 · Codex `apply_patch` 스왑 · 중복 Read · 추론 강도 분해 검증

- 총 기록: **26회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `pi-lean-v1.3-core` | **7/8 (87.5%)** | `$0.0146` (`±$0.0108`) | **$0.0172** | `185.3s` | `100.0%` | `49,436` tok |
| `pi-lean-v1.3-dedup-read` | **3/4 (75.0%)** | `$0.0151` (`±$0.0038`) | **$0.0201** | `99.3s` | `100.0%` | `49,259` tok |
| `pi-lean-v1.3-flash-apply-patch` | **6/8 (75.0%)** | `$0.0096` (`±$0.0112`) | **$0.0150** | `80.3s` | `100.0%` | `41,436` tok |
| `pi-lean-v1.3-codex-patch-med` | **2/4 (50.0%)** | `$0.1762` (`±$0.0345`) | **$0.3781** | `223.3s` | `0.0%` | `33,512` tok |
| `pi-lean-v1.3-codex-patch-high` | **0/2 (0.0%)** | `$0.2776` (`±$0.0346`) | **N/A** | `258.5s` | `0.0%` | `57,898` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`pi-lean-v1.3-dedup-read_vs_pi-lean-v1.3-core` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 -12.5%p, 순구제 +0건, Cost-of-Pass 절감 -16.7%) (비용 CI `[5.06%, 21.73%]`, 시간 변화 `67.94%`)
- **`pi-lean-v1.3-flash-apply-patch_vs_pi-lean-v1.3-core` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 -12.5%p, 순구제 -1건, Cost-of-Pass 절감 +12.6%) (비용 CI `[-9.72%, 51.61%]`, 시간 변화 `53.38%`)
- **`pi-lean-v1.3-codex-patch-med_vs_pi-lean-v1.3-core` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 -37.5%p, 순구제 -1건, Cost-of-Pass 절감 -2098.5%) (비용 CI `[-1083.47%, -802.78%]`, 시간 변화 `19.09%`)
- **`pi-lean-v1.3-codex-patch-high_vs_pi-lean-v1.3-core` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 -87.5%p, 순구제 -1건, Cost-of-Pass 절감 +0.0%) (비용 CI `[-1495.92%, -1317.81%]`, 시간 변화 `51.9%`)

## 3. 비교군 · 과제별 상세 원장

| 비교군 (`arm`) | 과제 (`short`) | 당락 | 비용 | 시간 | 1턴 tok | 캐시 | 추론 tok | 최종검증 | 도구 호출 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | :---: | :--- |
| `pi-lean-v1.3-core` | `cr-ops-pack` | **PASS** | `$0.0060` | `64.9s` | `2,913` | `92.2%` | `2,632` | `1` | `{'bash': 6, 'edit': 6, 'read': 1, 'write': 4}` |
| `pi-lean-v1.3-core` | `cr-outbox-dlq` | **PASS** | `$0.0039` | `28.3s` | `3,007` | `85.7%` | `854` | `1` | `{'bash': 4, 'edit': 1, 'write': 2}` |
| `pi-lean-v1.3-core` | `gh-plugin` | **PASS** | `$0.0117` | `115.1s` | `5,001` | `90.7%` | `2,023` | `2` | `{'bash': 17, 'edit': 6, 'write': 2}` |
| `pi-lean-v1.3-core` | `gh-ralph` | **PASS** | `$0.0207` | `178.5s` | `5,132` | `94.4%` | `12,130` | `3` | `{'bash': 30}` |
| `pi-lean-v1.3-core` | `tb-chess` | **PASS** | `$0.0269` | `446.8s` | `2,258` | `96.2%` | `25,317` | `4` | `{'bash': 32}` |
| `pi-lean-v1.3-core` | `tb-cython` | **PASS** | `$0.0140` | `192.1s` | `2,590` | `94.7%` | `4,164` | `71` | `{'bash': 74}` |
| `pi-lean-v1.3-core` | `live-a2a-443` | **PASS** | `$0.0220` | `342.7s` | `2,776` | `95.8%` | `4,869` | `12` | `{'bash': 35, 'read': 6}` |
| `pi-lean-v1.3-core` | `live-authlib-802` | FAIL | `$0.0152` | `732.1s` | `3,392` | `93.1%` | `3,290` | `2` | `{'bash': 31, 'edit': 2, 'read': 5}` |
| `pi-lean-v1.3-dedup-read` | `gh-plugin` | **PASS** | `$0.0115` | `100.5s` | `5,001` | `91.0%` | `1,444` | `3` | `{'bash': 11, 'edit': 10, 'read': 6, 'write': 2}` |
| `pi-lean-v1.3-dedup-read` | `gh-ralph` | **PASS** | `$0.0185` | `168.7s` | `5,136` | `96.3%` | `9,535` | `4` | `{'bash': 37, 'read': 3}` |
| `pi-lean-v1.3-dedup-read` | `live-a2a-443` | **PASS** | `$0.0165` | `98.1s` | `2,775` | `94.3%` | `5,031` | `5` | `{'bash': 21, 'edit': 7, 'read': 6}` |
| `pi-lean-v1.3-dedup-read` | `live-authlib-802` | FAIL | `$0.0138` | `71.3s` | `3,391` | `91.9%` | `3,844` | `2` | `{'bash': 27, 'read': 3}` |
| `pi-lean-v1.3-flash-apply-patch` | `cr-ops-pack` | **PASS** | `$0.0034` | `23.6s` | `2,643` | `79.5%` | `1,009` | `2` | `{'bash': 3}` |
| `pi-lean-v1.3-flash-apply-patch` | `cr-outbox-dlq` | **PASS** | `$0.0030` | `22.9s` | `2,740` | `81.8%` | `777` | `1` | `{'apply_patch': 1, 'bash': 3}` |
| `pi-lean-v1.3-flash-apply-patch` | `gh-plugin` | **PASS** | `$0.0085` | `89.2s` | `4,732` | `87.7%` | `1,486` | `2` | `{'apply_patch': 1, 'bash': 10, 'grep': 1, 'read': 6}` |
| `pi-lean-v1.3-flash-apply-patch` | `gh-ralph` | **PASS** | `$0.0178` | `185.7s` | `4,865` | `94.6%` | `8,207` | `2` | `{'apply_patch': 2, 'bash': 16, 'grep': 1, 'read': 9}` |
| `pi-lean-v1.3-flash-apply-patch` | `tb-chess` | FAIL | `$0.0068` | `71.5s` | `1,990` | `87.0%` | `8,782` | `3` | `{'bash': 6, 'read': 1}` |
| `pi-lean-v1.3-flash-apply-patch` | `tb-cython` | **PASS** | `$0.0230` | `241.6s` | `2,322` | `95.7%` | `7,548` | `62` | `{'bash': 64, 'read': 9}` |
| `pi-lean-v1.3-flash-apply-patch` | `live-a2a-443` | **PASS** | `$0.0169` | `300.2s` | `2,506` | `94.8%` | `3,324` | `13` | `{'apply_patch': 1, 'bash': 34, 'read': 8}` |
| `pi-lean-v1.3-flash-apply-patch` | `live-authlib-802` | FAIL | `$0.0108` | `44.6s` | `3,123` | `88.5%` | `1,895` | `3` | `{'apply_patch': 1, 'bash': 24, 'read': 4}` |
| `pi-lean-v1.3-codex-patch-med` | `gh-ralph` | **PASS** | `$0.1730` | `540.0s` | `4,268` | `92.6%` | `1,546` | `1` | `{'apply_patch': 6, 'bash': 9, 'grep': 1, 'read': 7}` |
| `pi-lean-v1.3-codex-patch-med` | `tb-cython` | **PASS** | `$0.1424` | `249.5s` | `1,882` | `93.7%` | `196` | `19` | `{'bash': 20, 'read': 8}` |
| `pi-lean-v1.3-codex-patch-med` | `live-a2a-443` | FAIL | `$0.2615` | `197.1s` | `2,022` | `93.2%` | `270` | `1` | `{'apply_patch': 4, 'bash': 7, 'grep': 11, 'read': 24}` |
| `pi-lean-v1.3-codex-patch-med` | `live-authlib-802` | FAIL | `$0.1793` | `182.8s` | `2,610` | `93.6%` | `1,517` | `1` | `{'apply_patch': 4, 'bash': 7, 'grep': 4, 'read': 25}` |
| `pi-lean-v1.3-codex-patch-high` | `live-a2a-443` | FAIL | `$0.3122` | `299.8s` | `2,023` | `92.0%` | `642` | `8` | `{'apply_patch': 4, 'bash': 12, 'grep': 9, 'read': 23}` |
| `pi-lean-v1.3-codex-patch-high` | `live-authlib-802` | FAIL | `$0.2431` | `217.2s` | `2,609` | `92.5%` | `3,225` | `2` | `{'apply_patch': 4, 'bash': 9, 'grep': 7, 'read': 31}` |
