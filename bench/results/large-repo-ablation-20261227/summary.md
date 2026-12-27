# 4군 통제 A/B 벤치마크 실측 보고서 (Cost-of-Pass · 속도 · 컨텍스트 위생)

- 총 스케줄 실행 횟수: **18회** (유효 완료 **10회**, 구독 주간 쿼터 소진 중도 차단 **8회** 분리 제외) (호스트 단일 Trial 순차 격리 실행, `bwrap` 클린룸 + 숨김 Oracle 채점)
- 비용 기준: `bench/price_sheet.json` (`2026-12-27` 공식 API 종량제 환산 단가 고정, `session_v2` 부모+자식 트리 전체 합산)

## 1. 비교군 전체 집계 (유효 실행 기준 중앙값 및 사분위수 범위 IQR)

| 비교군 (Arm) | 유효 통과율 (쿼터차단) | 과제당 비용 중앙값 (IQR) | **Cost-of-Pass ($)** | 소요 시간 중앙값 (IQR) | 저가 오프로딩 비중 | 부모 피크 컨텍스트 | 캐시 적중률 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `thin-flash-default` | **6/6 (100.0%)** | `$0.0127` (`±$0.0088`) | **$0.0164** | `116.7s` (`±83.4s`) | `100.0%` | `47,068` tok | `88.3%` |
| `thin-opus-explore` | **2/2 (100.0%)** (+쿼터차단 4) | `$0.5381` (`±$0.0843`) | **$0.5381** | `327.1s` (`±156.5s`) | `0.0%` | `59,496` tok | `83.3%` |
| `vanilla-opus` | **2/2 (100.0%)** (+쿼터차단 4) | `$0.4283` (`±$0.0929`) | **$0.4283** | `138.1s` (`±37.0s`) | `0.0%` | `53,789` tok | `81.4%` |

## 2. 대응 표본 부트스트랩 비교 (Paired Bootstrap 95% CI, 5,000회 재표집)

- **`thin_opus_explore_vs_vanilla_opus`**: 평균 환산 비용 변화 **`-25.64%`** (95% CI `[-35.32%, -19.42%]`), 소요 시간 변화 **`-136.78%`** (95% CI `[-378.1%, 2.62%]`)
  - 부모 세션 최대 컨텍스트 피크 절감률: **`-10.61%`** (95% CI `[-27.67%, -0.69%]`)
- **`thin_flash_default_vs_vanilla_opus`**: 평균 환산 비용 변화 **`96.18%`** (95% CI `[93.52%, 97.89%]`), 소요 시간 변화 **`15.4%`** (95% CI `[-63.0%, 60.68%]`)

## 3. 난이도 계층(Tier 1–3)별 통과율 · Cost-of-Pass · 속도

| 비교군 | 계층 | 통과 | Cost-of-Pass ($) | 비용 중앙값 ($) | 소요 시간 중앙값 (s) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `thin-flash-default` | Tier 1 (미지 위치 탐색+수정) | `3/3` | `$0.0217` | `$0.0220` | `174.4s` |
| `thin-flash-default` | Tier 2 (3모듈 직교 병렬 구현) | `3/3` | `$0.0110` | `$0.0108` | `82.4s` |
| `thin-opus-explore` | Tier 1 (미지 위치 탐색+수정) | `1/1` | `$0.4538` | `$0.4538` | `483.6s` |
| `thin-opus-explore` | Tier 2 (3모듈 직교 병렬 구현) | `1/1` | `$0.6224` | `$0.6224` | `170.5s` |
| `vanilla-opus` | Tier 1 (미지 위치 탐색+수정) | `1/1` | `$0.3354` | `$0.3354` | `101.2s` |
| `vanilla-opus` | Tier 2 (3모듈 직교 병렬 구현) | `1/1` | `$0.5212` | `$0.5212` | `175.1s` |

## 4. 개별 Trial 원장

| # | 과제 | 계층 | 비교군 | 통과 | 비용 ($) | 시간 (s) | 트리 세션(자식) | 오프로딩 (%) | 부모 피크 (tok) |
| ---: | :--- | :---: | :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `large-ralph-ignored-exclude` | T1 | `vanilla-opus` | **PASS** | `$0.3354` | `101.2` | `1 (0)` | `0.0%` | `39,563` |
| 2 | `large-ralph-ignored-exclude` | T1 | `thin-opus-explore` | **PASS** | `$0.4538` | `483.6` | `1 (0)` | `0.0%` | `50,511` |
| 3 | `large-ralph-ignored-exclude` | T1 | `thin-flash-default` | **PASS** | `$0.0118` | `145.4` | `1 (0)` | `100.0%` | `38,514` |
| 4 | `large-plugin-dir-packaging` | T2 | `thin-opus-explore` | **PASS** | `$0.6224` | `170.5` | `1 (0)` | `0.0%` | `68,482` |
| 5 | `large-plugin-dir-packaging` | T2 | `thin-flash-default` | **PASS** | `$0.0108` | `82.4` | `1 (0)` | `100.0%` | `44,222` |
| 6 | `large-plugin-dir-packaging` | T2 | `vanilla-opus` | **PASS** | `$0.5212` | `175.1` | `1 (0)` | `0.0%` | `68,015` |
| 7 | `large-ralph-ignored-exclude` | T1 | `thin-flash-default` | **PASS** | `$0.0220` | `174.4` | `1 (0)` | `100.0%` | `58,398` |
| 8 | `large-ralph-ignored-exclude` | T1 | `vanilla-opus` | **QUOTA_LIMIT** | `$0.0000` | `2.9` | `1 (0)` | `0.0%` | `0` |
| 9 | `large-ralph-ignored-exclude` | T1 | `thin-opus-explore` | **QUOTA_LIMIT** | `$0.0000` | `3.1` | `1 (0)` | `0.0%` | `0` |
| 10 | `large-plugin-dir-packaging` | T2 | `vanilla-opus` | **QUOTA_LIMIT** | `$0.0000` | `3.1` | `1 (0)` | `0.0%` | `0` |
| 11 | `large-plugin-dir-packaging` | T2 | `thin-opus-explore` | **QUOTA_LIMIT** | `$0.0000` | `2.9` | `1 (0)` | `0.0%` | `0` |
| 12 | `large-plugin-dir-packaging` | T2 | `thin-flash-default` | **PASS** | `$0.0087` | `36.3` | `1 (0)` | `100.0%` | `37,827` |
| 13 | `large-ralph-ignored-exclude` | T1 | `thin-opus-explore` | **QUOTA_LIMIT** | `$0.0000` | `3.3` | `1 (0)` | `0.0%` | `0` |
| 14 | `large-ralph-ignored-exclude` | T1 | `thin-flash-default` | **PASS** | `$0.0313` | `174.8` | `1 (0)` | `100.0%` | `58,923` |
| 15 | `large-ralph-ignored-exclude` | T1 | `vanilla-opus` | **QUOTA_LIMIT** | `$0.0000` | `2.9` | `1 (0)` | `0.0%` | `0` |
| 16 | `large-plugin-dir-packaging` | T2 | `thin-flash-default` | **PASS** | `$0.0135` | `87.9` | `1 (0)` | `100.0%` | `49,914` |
| 17 | `large-plugin-dir-packaging` | T2 | `vanilla-opus` | **QUOTA_LIMIT** | `$0.0000` | `3.2` | `1 (0)` | `0.0%` | `0` |
| 18 | `large-plugin-dir-packaging` | T2 | `thin-opus-explore` | **QUOTA_LIMIT** | `$0.0000` | `3.1` | `1 (0)` | `0.0%` | `0` |
