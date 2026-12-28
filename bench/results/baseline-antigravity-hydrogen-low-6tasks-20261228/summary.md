# Antigravity 네이티브 `Gemini 4 Hydrogen (Low)` 단독 6과제 대조

- **목적:** `Gemini 4 Neon` (`XHigh` / `Low`) 대비 API 단가가 절반(`$1.50/$7.50/$0.075`)인 경량 모델 **`Gemini 4 Hydrogen (Low)`** 단독으로 동일 6과제를 대칭 실행해 비용 절감과 품질 하락 경계선을 검증했습니다.
- **실행 조건:** 구독 전용 Antigravity 네이티브 단독 에이전트(웹·검색·하위 위임 차단, 외부 종량제 사용 `0`), 공식 Docker SWE-bench(`-rA` 정밀 매칭) 및 `git_history` 숨김 테스트 채점.
- **단가 기준:** [price_sheet.json](../../price_sheet.json) 고정 `gemini-4-hydrogen`(`input \$1.50 / output \$7.50 / cache_read \$0.075` per 1M tokens).

| 과제 | 판정 | API 환산 비용 | 소요 시간 | 스텝 | 피크 컨텍스트 | 총 토큰 | 비고 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **`pytest-dev__pytest-7982`** | **`PASS`** | \$0.0892 | `22.0s` | `8` | `27.6k` | `206,903` | `1/1 F2P`, `78/78 P2P` |
| **`django__django-16819`** | **`PASS`** | \$0.1342 | `41.0s` | `13` | `30.0k` | `349,743` | `1/1 F2P`, `38/38 P2P` |
| **`sympy__sympy-19783`** | **`PASS`** | \$0.1107 | `31.0s` | `9` | `30.2k` | `246,376` | `2/2 F2P`, `9/9 P2P` |
| **`psf__requests-2931`** | **`FAIL`** | \$0.1109 | `32.0s` | `10` | `28.9k` | `265,983` | `1/1 F2P`, `83/84 P2P` (`prepare_url` `bytes` 변환 누락) |
| **`matplotlib__matplotlib-14623`** | **`PASS`** | \$0.1269 | `37.0s` | `12` | `30.5k` | `332,012` | `1/1 F2P`, `400/400 P2P` |
| **`large-plugin-dir-packaging`** | **`PASS`** | \$0.1309 | `43.0s` | `11` | `34.4k` | `314,903` | `dotfiles` 400파일 숨김 테스트 통과 |
| **합계** | **`5/6 (83.3%)`** | **\$0.7028** (`CoP \$0.1406`) | **`3.4분` (`206.0s`)** | `63` | `34.4k` | `1,715,920` (`1.72M`) | `Neon (Low)` 대비 `-63.4%` 저렴하나 1건 회귀 발생 |

- **핵심 관찰:**
  1. `matplotlib-14623` (`400/400`)과 `large-plugin-dir-packaging`까지 `37–43s` · \$0.13 수준으로 통과했으나, `psf__requests-2931`에서 `_encode_params()`의 `to_native_string`만 제거하고 `prepare_url()`의 `bytes` 쿼리 파라미터 변환을 이관하지 못해 기존 `PASS_TO_PASS` 1건(`83/84`) 회귀가 발생했습니다.
  2. 동일 단가 후속작 [Gemini Helium (Low)](../baseline-antigravity-helium-low-6tasks-20261228/summary.md)는 `psf__requests-2931`까지 정확히 보완해 `6/6 (100%)` · `CoP \$0.1233 (-12.3%)`로 전작을 완전 파레토 지배했습니다.
