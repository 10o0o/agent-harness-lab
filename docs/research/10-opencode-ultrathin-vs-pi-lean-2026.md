# 10. `OpenCode` (`Vanilla` · `Heavy` · `Ultra-Thin`) vs `pi-lean` (`v1.0` · `v1.1`) 동일 8과제 정면 대조 (2026-12-29)

- **작성일:** 2026-12-29
- **선행 결산:** [09-decomposed-ablation-results-2026.md](09-decomposed-ablation-results-2026.md)
- **신규 실측 원장:** [summary.md](../../bench/results/exp6-opencode-ultrathin-vs-pi-lean-20261229/summary.md) (`24` 신규 트라이얼, 누적 **`970`회**)
- **구현 프로토타입:** [prototypes/pi-lean/README.md](../../prototypes/pi-lean/README.md)

---

## 1. 실험 목적 및 설계

[09-decomposed-ablation-results-2026.md](09-decomposed-ablation-results-2026.md)에서 확정된 5대 다이어트 처방(`OpenCode Ultra-Thin`)과, 동일 교훈을 `Pi v1.12.0` 코어 위에 무의존성으로 재구축한 극경량 하네스(`pi-lean-v1` 및 스키마·내장 `grep`·`0ms` 종료 경로를 보강한 `pi-lean-v1.1`)를 **동일 모델(`opencode-go/deepseek-v4.1-flash#high`)·동일 `bwrap` 클린룸·동일 `bench/price_sheet.json` 단가**로 `1:1` 검증하고, 기존 동일 8과제 원장인 **`OpenCode Vanilla`(`A0` / `vanilla-flash`)** 및 **`OpenCode Heavy Subagent`(`flash-S3`)** 와 5자 나란히 대조했다.

---

## 2. 동일 8과제 5자 종합 비교 (`opencode-go/deepseek-v4.1-flash#high` 고정)

| 하네스 구성 (출처) | 통과율 (`8`과제) | **1턴 초기 프롬프트** (일반 레포 기준) | 합산 비용 (`8`과제) | **Cost-of-Pass** | KV-Cache 히트율 (중앙값 / 최고) | 도구 분포 (`bash` 외 인프로세스) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`OpenCode Heavy` (`flash-S3`)** *(exp2)* | `7/8 (87.5%)` | 약 `11,570` tok | `$0.1706` | `$0.0244` (`+74%`) | `91.2%` / `95.1%` | 서브에이전트 위임 중복 과금 |
| **`OpenCode Vanilla` (`A0` / `vanilla-flash`)** *(suite3 + exp1)* | `7/8 (87.5%)` | `5,697–6,097` tok | **`$0.0977`** | **`$0.0140`** | `88.6–94.3%` | `read`·`grep`·`edit` 정상 |
| **`OpenCode Ultra-Thin`** *(exp6 신규, `exp2 flash-S0` 동급)* | `6/8 (75.0%)`<br>*(S0 런 `7/8`)* | `7,386–7,865` tok | **`$0.0944`**<br>*(S0 `$0.1044`)* | **`$0.0157`**<br>*(S0 `$0.0149`)* | `90.4%` / `95.3%` | `shell: 145`, `read: 14`, `edit: 15`, `grep: 4` |
| **`pi-lean-v1`** *(exp6 1차 — 순수 4툴, 느슨한 스키마)* | **`7/8 (87.5%)`** | **`1,801–2,933` tok**<br>*(레포 `AGENTS.md` 포함 시 `4.6k`)* | `$0.1143` | `$0.0163` | `91.4%` / `95.8%` | `bash: 193`, **`read: 0`**, `edit: 7`, `write: 8` |
| **`pi-lean-v1.1`** *(exp6 최종 — 엄격 스키마 + 내장 `grep` + `0ms` 종료)* | **`7/8 (87.5%)`** | **`2,217–3,349` tok**<br>*(레포 `AGENTS.md` 포함 시 `5.0k`)* | `$0.1106` | **`$0.0158`** | **`92.7%` / `96.7%`** | `bash: 161`, **`read: 40`**, **`edit: 17`**, **`grep: 8`**, `write: 6` |

---

## 3. 과제별 5자 1:1 상세 원장 대조

| 과제 (`short` · 데이터셋) | `OpenCode Vanilla` | `OpenCode Heavy` (`S3`) | `OpenCode Ultra-Thin` | `pi-lean-v1` (1차) | `pi-lean-v1.1` (최종) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`cr-ops-pack`** (`cleanroom`) | **PASS** · `$0.0056` · `42.8s` | **PASS** · `$0.0177` · `88.6s` | **PASS** · `$0.0064` · `35.4s` | **PASS** · **`$0.0046`** · `35.4s` | **PASS** · `$0.0058` · `41.0s` (`2.9k` tok) |
| **`cr-outbox-dlq`** (`cleanroom`) | **PASS** · `$0.0038` · `25.4s` | **PASS** · `$0.0171` · `74.4s` | **PASS** · `$0.0037` · `20.7s` | **PASS** · `$0.0032` · `22.4s` | **PASS** · **`$0.0026`** · **`16.6s`** (`3.0k` tok) |
| **`gh-plugin`** (`git_history`) | **PASS** · `$0.0116` · `62.0s` | **PASS** · `$0.0241` · `122.1s` | **PASS** · `$0.0127` · `91.0s` | **PASS** · `$0.0110` · `98.2s` | **PASS** · **`$0.0108`** · `102.9s` (`5.0k` tok) |
| **`gh-ralph`** (`git_history`) | **PASS** · `$0.0217` · `274.9s` | **PASS** · `$0.0309` · `206.8s` | **PASS** · **`$0.0152`** · `114.2s` | **PASS** · `$0.0189` · `203.5s` | **PASS** · `$0.0228` · `215.3s` (`5.1k` tok) |
| **`tb-chess`** (`tbench`) | **PASS** · `$0.0077` · `173.8s` | **PASS** · `$0.0149` · `66.3s` | FAIL · `$0.0062` · `216.8s` | **PASS** · `$0.0231` · `394.2s` | **PASS** · `$0.0196` · `507.6s` (**`96.7%` cache**) |
| **`tb-cython`** (`tbench`) | **PASS** · **`$0.0125`** · `142.5s` | **PASS** · `$0.0243` · `149.4s` | **PASS** · `$0.0240` · `193.8s` | **PASS** · `$0.0173` · `164.9s` | **PASS** · `$0.0198` · `177.8s` (`2.6k` tok) |
| **`live-a2a-443`** (`swebench_live`) | **PASS** · **`$0.0130`** · `48.8s` | **PASS** · `$0.0209` · `145.6s` | **PASS** · `$0.0131` · `52.4s` | **PASS** · `$0.0252` · `496.9s` | **PASS** · `$0.0156` · **`79.3s`** (**`-84.0%`**) |
| **`live-authlib-802`** (`swebench_live`) | FAIL · `$0.0218` · `130.7s` | FAIL · `$0.0207` · `88.5s` | FAIL · `$0.0132` · `61.5s` | FAIL · **`$0.0109`** · `54.2s` | FAIL · `$0.0136` · `269.2s` *(5워커 동시 컨테이너 경합)* |

---

## 4. `v1.0` 지연 원인 포렌식 및 `v1.1` 최적화 검증

1. **엄격 JSON 스키마 누락으로 인한 `read: 0` 폴백 결함 해명 (`live-a2a-443` `496.9s → 79.3s`):**
   - `pi-lean-v1`은 별칭 허용을 위해 `additionalProperties: true`를 열어 두었으나, `@earendil-works/pi-ai`의 `makeStrictJsonSchema`가 이를 거부하면서 엄격 도구 샘플링이 비활성화되었고 내장 `grep`도 꺼져 있었다. 그 결과 8과제 전체에서 인프로세스 `read` 호출이 **`0`회**(`bash: 193`회)로 쏠리며 컨테이너 과제(`live-a2a-443`)에서 `496.9s`가 소요됐다.
   - `pi-lean-v1.1`에서 모든 도구 스키마를 `additionalProperties: false` + 명시적 `required`(선택 인자 `null` 허용)로 교정하고 내장 `grep` 활성화 및 정상 `bash` 종료 `0ms` 즉시 반환(`&` 백그라운드 데몬 잔류 시에만 `80ms` 드레인)을 적용하자, 인프로세스 도구 호출이 **`read: 40`, `edit: 17`, `grep: 8`**(`bash: 161`)로 정상화되며 `live-a2a-443` 소요 시간이 **`496.9s → 79.3s`(`-84.0%`)**, 비용이 **`$0.0252 → $0.0156`(`-38.1%`)** 으로 급감했다.
2. **잔여 시간 차이의 실체 = 추론(`reasoning`) 깊이 트레이드오프:**
   - 도구 병목 제거 후에도 `tb-chess`·`gh-ralph`의 벽시계 시간이 `OpenCode Ultra-Thin`보다 긴 이유는 하네스 I/O가 아니라 모델의 총 추론 토큰량(`pi-lean-v1.1` **`50,153` tok** vs `OpenCode Ultra-Thin` **`25,712` tok**) 차이였다. 특히 `tb-chess`에서 `OpenCode Ultra-Thin`은 `2,925` 추론 토큰 만에 조기 종료해 **FAIL**한 반면, `pi-lean`은 `v1.0`(`23,140` tok)과 `v1.1`(`16,135` tok) 두 번 모두 깊이 추론해 **2연속 PASS**를 거두면서도 높은 캐시 적중률(`92.7%` 중앙값, 최고 `96.7%`) 덕분에 **Cost-of-Pass(`$0.0158` vs `$0.0157`)는 사실상 동일**하게 수렴했다.
3. **카탈로그 `maxTokens` 원형 보존 원칙 확인:**
   - `Pi` 내장 카탈로그는 `opencode-go` 엔드포인트에 대해 이미 `detectCompat`으로 `supportsReasoningEffort: true`를 자동 활성화하고 있다. `maxTokens`(`384,000`)를 임의로 낮추는 오버라이드는 추론 속도를 줄이지 못한 채 장문 파일 작성·깊은 추론 시 하드 절단(truncation) 위험만 키우므로 내장 카탈로그 원형을 그대로 유지하는 것이 정답임을 확인했다.
