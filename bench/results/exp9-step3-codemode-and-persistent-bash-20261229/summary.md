# 실험 9 (3단계): Rust 하네스 잔여 2대 부품 (`codemode` Script Mode & `영속 셸`) 단일 변인 A/B

- 총 기록: **16회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `pi-lean-v1.4-codemode` | **7/8 (87.5%)** | `$0.0148` (`±$0.0074`) | **$0.0137** | `136.3s` | `100.0%` | `37,246` tok |
| `pi-lean-v1.4-persistent-bash` | **6/8 (75.0%)** | `$0.0147` (`±$0.0095`) | **$0.0185** | `128.2s` | `100.0%` | `42,335` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`pi-lean-v1.4-persistent-bash_vs_pi-lean-v1.4-codemode` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 -12.5%p, 순구제 -1건, Cost-of-Pass 절감 -35.0%) (비용 CI `[-38.1%, 8.18%]`, 시간 변화 `-46.21%`)

## 3. 비교군 · 과제별 상세 원장

| 비교군 (`arm`) | 과제 (`short`) | 당락 | 비용 | 시간 | 1턴 tok | 캐시 | 추론 tok | 도구 호출 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `pi-lean-v1.4-codemode` | `cr-ops-pack` | **PASS** | `$0.0033` | `37.6s` | `3,086` | `40.5%` | `1,243` | `{'apply_patch': 1, 'codemode': 1, 'read': 8}` |
| `pi-lean-v1.4-codemode` | `cr-outbox-dlq` | **PASS** | `$0.0031` | `35.9s` | `3,180` | `69.2%` | `688` | `{'apply_patch': 2, 'bash': 3}` |
| `pi-lean-v1.4-codemode` | `gh-plugin` | **PASS** | `$0.0143` | `118.0s` | `5,174` | `91.8%` | `3,920` | `{'apply_patch': 3, 'bash': 23, 'read': 1}` |
| `pi-lean-v1.4-codemode` | `gh-ralph` | **PASS** | `$0.0156` | `428.2s` | `5,305` | `92.0%` | `6,683` | `{'apply_patch': 1, 'bash': 21, 'grep': 1}` |
| `pi-lean-v1.4-codemode` | `tb-chess` | **PASS** | `$0.0153` | `222.0s` | `2,430` | `95.9%` | `17,702` | `{'bash': 40, 'codemode': 5, 'read': 1}` |
| `pi-lean-v1.4-codemode` | `tb-cython` | **PASS** | `$0.0101` | `154.6s` | `2,766` | `94.6%` | `3,561` | `{'bash': 50}` |
| `pi-lean-v1.4-codemode` | `live-a2a-443` | **PASS** | `$0.0182` | `116.0s` | `2,947` | `94.8%` | `7,021` | `{'apply_patch': 3, 'bash': 22, 'read': 13}` |
| `pi-lean-v1.4-codemode` | `live-authlib-802` | FAIL | `$0.0162` | `272.1s` | `3,566` | `91.1%` | `5,145` | `{'apply_patch': 1, 'bash': 25, 'read': 7}` |
| `pi-lean-v1.4-persistent-bash` | `cr-ops-pack` | **PASS** | `$0.0029` | `36.9s` | `2,658` | `37.7%` | `858` | `{'bash': 3}` |
| `pi-lean-v1.4-persistent-bash` | `cr-outbox-dlq` | **PASS** | `$0.0025` | `18.5s` | `2,751` | `76.7%` | `214` | `{'apply_patch': 1, 'bash': 2}` |
| `pi-lean-v1.4-persistent-bash` | `gh-plugin` | **PASS** | `$0.0108` | `107.0s` | `4,745` | `91.9%` | `2,275` | `{'apply_patch': 3, 'bash': 12, 'grep': 1, 'read': 8}` |
| `pi-lean-v1.4-persistent-bash` | `gh-ralph` | **PASS** | `$0.0167` | `149.4s` | `4,874` | `93.3%` | `8,109` | `{'bash': 28}` |
| `pi-lean-v1.4-persistent-bash` | `tb-chess` | FAIL | `$0.0235` | `900.1s` | `2,000` | `95.7%` | `20,002` | `{'bash': 33, 'read': 3}` |
| `pi-lean-v1.4-persistent-bash` | `tb-cython` | **PASS** | `$0.0157` | `207.8s` | `2,336` | `95.9%` | `5,900` | `{'bash': 45, 'read': 6}` |
| `pi-lean-v1.4-persistent-bash` | `live-a2a-443` | **PASS** | `$0.0252` | `540.1s` | `2,518` | `96.5%` | `8,239` | `{'bash': 39, 'read': 12}` |
| `pi-lean-v1.4-persistent-bash` | `live-authlib-802` | FAIL | `$0.0138` | `64.1s` | `3,136` | `90.9%` | `2,736` | `{'apply_patch': 1, 'bash': 23, 'read': 5}` |
