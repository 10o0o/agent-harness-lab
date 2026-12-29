# 10. `OpenCode` (`Vanilla` · `Heavy` · `Ultra-Thin`) vs `pi-lean` v1 동일 8과제 정면 대조 (2026-12-29)

- **작성일:** 2026-12-29
- **선행 결산:** [09-decomposed-ablation-results-2026.md](09-decomposed-ablation-results-2026.md)
- **신규 실측 원장:** [summary.md](../../bench/results/exp6-opencode-ultrathin-vs-pi-lean-20261229/summary.md) (`16` 신규 트라이얼, 누적 **`962`회**)
- **구현 프로토타입:** [prototypes/pi-lean/README.md](../../prototypes/pi-lean/README.md)

---

## 1. 실험 목적 및 설계

[09-decomposed-ablation-results-2026.md](09-decomposed-ablation-results-2026.md)에서 확정된 5대 다이어트 처방(`OpenCode Ultra-Thin`)과, 동일 교훈을 `Pi v1.12.0` 코어 위에 무의존성으로 재구축한 극경량 하네스(`pi-lean-v1`)를 **동일 모델(`opencode-go/deepseek-v4.1-flash#high`)·동일 `bwrap` 클린룸·동일 `bench/price_sheet.json` 단가·라틴 방진 교차 스케줄**로 `1:1` 검증하고, 기존 동일 8과제 원장인 **`OpenCode Vanilla`(`A0` / `vanilla-flash`)** 및 **`OpenCode Heavy Subagent`(`flash-S3`)** 와 4자 나란히 대조했다.

---

## 2. 동일 8과제 4자 종합 비교 (`opencode-go/deepseek-v4.1-flash#high` 고정)

| 하네스 구성 (출처) | 통과율 (`8`과제) | **1턴 초기 프롬프트** (일반 레포 기준) | 합산 비용 (`8`과제) | **Cost-of-Pass** | KV-Cache 히트율 (중앙값) | 소요 시간 (중앙값) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`OpenCode Heavy Subagent` (`flash-S3`)** *(exp2)* | `7/8 (87.5%)` | 약 `11,570` tok | `$0.1706` | `$0.0244` (`+74%`) | `91.2%` | `105.3s` |
| **`OpenCode Vanilla` (`A0` / `vanilla-flash`)** *(suite3 + exp1)* | `7/8 (87.5%)` | `5,697–6,097` tok | **`$0.0977`** | **`$0.0140`** | `88.6–94.3%` | `96.4s` |
| **`OpenCode Ultra-Thin`** *(exp6 신규, `exp2 flash-S0` 동급)* | `6/8 (75.0%)`<br>*(S0 런 `7/8`)* | `7,386–7,865` tok | **`$0.0945`**<br>*(S0 `$0.1044`)* | `$0.0157`<br>*(S0 `$0.0149`)* | `90.4%` | **`76.2s`**<br>*(S0 `108.2s`)* |
| **`pi-lean-v1`** *(exp6 신규 — `Oppi` I/O + `repo_map` + `fatal-lint`)* | **`7/8 (87.5%)`** | **`1,801–2,933` tok**<br>*(레포 `AGENTS.md` 포함 시 `4.6k`)* | `$0.1142` | `$0.0163` | **`91.5%`** *(최고 `95.8%`)* | `131.6s` |

*(참고: 위 `Vanilla`는 이미 동일 8과제 원장이 확보된 `OpenCode Vanilla`(`A0`/`vanilla-flash`) 기준이며, `pi-lean` 확장을 제거한 순정 `Pi Vanilla`는 본 1차 헤드투헤드에는 미포함.)*

---

## 3. 과제별 4자 1:1 상세 원장 대조

| 과제 (`short` · 데이터셋) | `OpenCode Vanilla` (`A0` / `vanilla-flash`) | `OpenCode Heavy` (`flash-S3`) | `OpenCode Ultra-Thin` (`exp6`) | `pi-lean-v1` (`exp6`) |
| :--- | :--- | :--- | :--- | :--- |
| **`cr-ops-pack`** (`cleanroom`) | **PASS** · `$0.0056` · `42.8s` | **PASS** · `$0.0177` · `88.6s` | **PASS** · `$0.0064` · `35.4s` (`7.8k` tok) | **PASS** · **`$0.0046`** · `35.4s` (**`2.5k` tok**) |
| **`cr-outbox-dlq`** (`cleanroom`) | **PASS** · `$0.0038` · `25.4s` | **PASS** · `$0.0171` · `74.4s` | **PASS** · `$0.0037` · `20.7s` (`7.9k` tok) | **PASS** · **`$0.0032`** · `22.4s` (**`2.5k` tok**) |
| **`gh-plugin`** (`git_history`) | **PASS** · `$0.0116` · `62.0s` | **PASS** · `$0.0241` · `122.1s` | **PASS** · `$0.0127` · `91.0s` (`7.6k` tok) | **PASS** · **`$0.0110`** · `98.2s` (**`4.5k` tok**) |
| **`gh-ralph`** (`git_history`) | **PASS** · `$0.0217` · `274.9s` | **PASS** · `$0.0309` · `206.8s` | **PASS** · **`$0.0152`** · `114.2s` (`7.5k` tok) | **PASS** · `$0.0189` · `203.5s` (**`4.7k` tok**) |
| **`tb-chess`** (`tbench`) | **PASS** · `$0.0077` · `173.8s` (`5.7k` tok) | **PASS** · `$0.0149` · `66.3s` | FAIL · `$0.0062` · `216.8s` (`7.4k` tok) | **PASS** · `$0.0231` · `394.2s` (**`1.8k` tok**) |
| **`tb-cython`** (`tbench`) | **PASS** · **`$0.0125`** · `142.5s` | **PASS** · `$0.0243` · `149.4s` | **PASS** · `$0.0240` · `193.8s` (`7.7k` tok) | **PASS** · `$0.0173` · `164.9s` (**`2.1k` tok**) |
| **`live-a2a-443`** (`swebench_live`) | **PASS** · **`$0.0130`** · `48.8s` (`5.8k` tok) | **PASS** · `$0.0209` · `145.6s` | **PASS** · `$0.0131` · `52.4s` (`7.6k` tok) | **PASS** · `$0.0252` · `496.9s` (**`2.3k` tok**) |
| **`live-authlib-802`** (`swebench_live`) | FAIL · `$0.0218` · `130.7s` (`6.1k` tok) | FAIL · `$0.0207` · `88.5s` | FAIL · `$0.0132` · `61.5s` (`7.9k` tok) | FAIL · **`$0.0109`** · `54.2s` (**`2.9k` tok**) |

---

## 4. 핵심 결론

1. **초기 프리필 무게 1위 (`1.8k–2.9k` tok):** `OpenCode Vanilla`(`5.7k–6.1k` tok)보다도 **절반 이상(`-55%`) 가볍고**, `OpenCode Ultra-Thin`(`7.4k–7.9k` tok) 대비 **`-68%`**, `Heavy`(`11.6k` tok) 대비 **`-79%`** 가벼워 단발 과제(`cr-ops-pack`, `cr-outbox-dlq`, `gh-plugin`, `live-authlib-802`)에서 4개 군 중 최저 단건 비용을 기록했고 로컬 GPU(8GB VRAM) 프리필 환경에서도 가장 유리하다.
2. **해결률 및 캐시 방어력 검증:** `OpenCode Vanilla`·`Heavy`와 동일한 최고 해결률(`7/8 = 87.5%`)을 회귀 `0`건으로 달성했고, 세션 내 바이트 고정 `<repo_map>` 덕분에 KV-Cache 히트율 중앙값 `91.5%`(최고 `95.8%`)를 유지했다.
3. **검색 도구 보완 포인트:** `OpenCode`(`Vanilla`/`Ultra-Thin`)는 내장 `grep` 도구를 직접 호출하는 반면 순수 4툴 `pi-lean-v1`은 모든 검색을 `bash` 프로세스 스폰으로 처리해 대형 레포·컨테이너 과제(`live-a2a-443`)에서 벽시계 시간이 길어졌다. 실사용 시 검색 응답성을 더 줄이고 싶다면 `settings.json` `defaultTools`에 내장 `grep` 1개(`+60` tok)만 추가하는 선택지가 유효하다.
