# 실험 12: 2026 고난도 외부 벤치 (`SWE-EVO` + `Senior SWE-bench`) 실측 결산

- 총 기록: **14회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `pi-vanilla` | **3/4 (75.0%)** | `$0.0373` (`±$0.0219`) | **$0.0558** | `290.8s` | `100.0%` | `104,669` tok |
| `pi-lean-v1.4` | **1/4 (25.0%)** | `$0.0287` (`±$0.0129`) | **$0.1220** | `366.7s` | `100.0%` | `82,466` tok |
| `pi-lean-v1.4-flash` | **0/3 (0.0%)** | `$0.0512` (`±$0.0288`) | **N/A** | `491.6s` | `100.0%` | `111,436` tok |
| `pi-lean-v1.4-gpt62` | **1/3 (33.3%)** | `$0.2585` (`±$0.0075`) | **$0.7686** | `308.0s` | `0.0%` | `50,575` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`pi-lean-v1.4_vs_pi-vanilla` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 -50.0%p, 순구제 -2건, Cost-of-Pass 절감 -118.7%) (비용 CI `[-13.17%, 40.79%]`, 시간 변화 `-17.67%`)
- **`pi-lean-v1.4-flash_vs_pi-vanilla` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 -75.0%p, Cost-of-Pass 절감 +0.0%) (비용 CI `[None%, None%]`, 시간 변화 `None%`)
- **`pi-lean-v1.4-gpt62_vs_pi-vanilla` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 -41.7%p, Cost-of-Pass 절감 -1277.3%) (비용 CI `[None%, None%]`, 시간 변화 `None%`)

---

# Track A — `SWE-EVO` (9–23파일 다중 파일 진화): `Pi Vanilla` vs `pi-lean v1.4`

- 총 기록: **8회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `pi-vanilla` | **3/4 (75.0%)** | `$0.0373` (`±$0.0219`) | **$0.0558** | `290.8s` | `100.0%` | `104,669` tok |
| `pi-lean-v1.4` | **1/4 (25.0%)** | `$0.0287` (`±$0.0129`) | **$0.1220** | `366.7s` | `100.0%` | `82,466` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`pi-lean-v1.4_vs_pi-vanilla` → `KEEP_SIMPLER`**: 복잡도 대비 실익 미충족 (해결률 차이 -50.0%p, 순구제 -2건, Cost-of-Pass 절감 -118.7%) (비용 CI `[-13.17%, 40.79%]`, 시간 변화 `-17.67%`)

---

# Track B — `Senior SWE-bench` (Py/TS/Go 대형 모호 지시): `Flash` vs `GPT-6.2 medium`

- 총 기록: **6회**
- 단가 기준: `bench/price_sheet.json` 고정 공식 API 환산(`session_v2` 부모+자식 트리 전수 합산)

## 1. 비교군(Arm)별 핵심 지표

| 비교군 (Arm) | 통과율 | 과제 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 | 오프로딩 | 부모 피크 컨텍스트 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `pi-lean-v1.4-flash` | **0/3 (0.0%)** | `$0.0512` (`±$0.0288`) | **N/A** | `491.6s` | `100.0%` | `111,436` tok |
| `pi-lean-v1.4-gpt62` | **1/3 (33.3%)** | `$0.2585` (`±$0.0075`) | **$0.7686** | `308.0s` | `0.0%` | `50,575` tok |

## 2. 오컴의 면도날(Occam Verdict) 자동 판정 및 부트스트랩 95% CI

- **`pi-lean-v1.4-gpt62_vs_pi-lean-v1.4-flash` → `INCONCLUSIVE`**: 양(+)의 순구제(+1건, +33.3%p) 관찰되었으나 검정력 임계값(순구제>=3 또는 p<0.10) 미달 (McNemar p=1.000) (비용 CI `[-1194.48%, -218.02%]`, 시간 변화 `6.01%`)

## 상세 원장

| 데이터셋 | 비교군 (`arm`) | 과제 (`task_id`) | 당락 | 세부 통과 | 비용 | 시간 | 1턴 tok | 피크 컨텍스트 | 도구 호출 |
| :--- | :--- | :--- | :---: | :--- | ---: | ---: | ---: | ---: | :--- |
| `senior_swebench` | `pi-lean-v1.4-flash` | `better-auth-fix-api-key-run` | FAIL | `verify=3/4` | `$0.0512` | `491.6s` | `3,952` | `111,436` | `{'apply_patch': 8, 'bash': 54, 'read': 11}` |
| `senior_swebench` | `pi-lean-v1.4-flash` | `gitea-fix-diff-highlight-overlap` | FAIL | `verify=2/7` | `$0.0203` | `177.6s` | `3,271` | `50,248` | `{'apply_patch': 5, 'bash': 24, 'read': 1}` |
| `senior_swebench` | `pi-lean-v1.4-flash` | `prefect-fix-task-run-recorder` | FAIL | `verify=2/4` | `$0.0779` | `720.3s` | `5,199` | `185,547` | `{'bash': 77, 'grep': 1, 'read': 5}` |
| `senior_swebench` | `pi-lean-v1.4-gpt62` | `better-auth-fix-api-key-run` | **PASS** | `verify=4/4` | `$0.2585` | `278.0s` | `3,381` | `53,029` | `{'apply_patch': 6, 'bash': 6, 'grep': 8, 'read': 5}` |
| `senior_swebench` | `pi-lean-v1.4-gpt62` | `gitea-fix-diff-highlight-overlap` | FAIL | `verify=0/1` | `$0.2625` | `720.1s` | `2,746` | `38,346` | `{'apply_patch': 4, 'bash': 14, 'grep': 16, 'read': 13}` |
| `senior_swebench` | `pi-lean-v1.4-gpt62` | `prefect-fix-task-run-recorder` | FAIL | `verify=2/4` | `$0.2476` | `308.0s` | `4,665` | `50,575` | `{'apply_patch': 3, 'bash': 8, 'grep': 12, 'read': 16}` |
| `swe_evo` | `pi-vanilla` | `dask__dask_2023.6.1_2023.7.0` | **PASS** | `f2p=5/5, p2p=707/707` | `$0.0327` | `204.8s` | `2,103` | `108,680` | `{'bash': 71}` |
| `swe_evo` | `pi-vanilla` | `iterative__dvc_3.43.1_3.44.0` | **PASS** | `f2p=0/22, p2p=0/104` | `$0.0764` | `499.0s` | `2,009` | `188,407` | `{'bash': 118}` |
| `swe_evo` | `pi-vanilla` | `psf__requests_v2.4.0_v2.4.1` | FAIL | `f2p=2/2, p2p=135/136` | `$0.0164` | `96.5s` | `1,904` | `48,522` | `{'bash': 33, 'read': 9}` |
| `swe_evo` | `pi-vanilla` | `scikit-learn__scikit-learn_0.21.1_0.21.2` | **PASS** | `f2p=0/1, p2p=0/293` | `$0.0419` | `376.8s` | `2,152` | `100,658` | `{'bash': 41, 'read': 4}` |
| `swe_evo` | `pi-lean-v1.4` | `dask__dask_2023.6.1_2023.7.0` | **PASS** | `f2p=5/5, p2p=707/707` | `$0.0222` | `114.1s` | `2,605` | `76,176` | `{'apply_patch': 2, 'bash': 40, 'read': 14}` |
| `swe_evo` | `pi-lean-v1.4` | `iterative__dvc_3.43.1_3.44.0` | FAIL | `f2p=19/22, p2p=104/104` | `$0.0424` | `530.2s` | `2,671` | `105,862` | `{'apply_patch': 4, 'bash': 70, 'read': 2}` |
| `swe_evo` | `pi-lean-v1.4` | `psf__requests_v2.4.0_v2.4.1` | FAIL | `f2p=2/2, p2p=135/136` | `$0.0234` | `203.2s` | `2,225` | `61,216` | `{'apply_patch': 1, 'bash': 34, 'read': 6}` |
| `swe_evo` | `pi-lean-v1.4` | `scikit-learn__scikit-learn_0.21.1_0.21.2` | FAIL | `f2p=1/1, p2p=268/293` | `$0.0340` | `537.5s` | `3,209` | `88,756` | `{'apply_patch': 1, 'bash': 53}` |
