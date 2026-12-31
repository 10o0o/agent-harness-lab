<div align="right">
  <a href="README.md">English</a> | <strong>한국어</strong>
</div>

# Agent Harness Lab

코딩 에이전트 하네스(`baekji`, `Codex CLI`, `@deepseek-ai/dsh`, `OpenCode`, `Pi` / `pi-lean v1.5`)를 동일 **`bwrap` 3중 치팅 봉쇄 클린룸** 위에서 정량 비교하는 벤치마크 프레임워크, **누적 `1,617`트라이얼 실측 원장**, 공식 **`Harbor 0.32.0` 라이브 교차검증 어댑터**, **31편의 1차 리서치 아카이브**를 관리하는 오픈소스 연구 저장소입니다.

> **제품 코드 분리:** 이 연구의 최종 산출물인 초경량 멀티-프로바이더 Rust 코딩 에이전트 **[`baekji`](https://github.com/10o0o/baekji)** (구 코드명 `ah`)는 독립 오픈소스 저장소에서 관리됩니다. `bench/` 러너는 `$PATH`의 `baekji` 바이너리를 호출합니다.

---

## 핵심 실측 결론 (`1,617`트라이얼)

1. **초경량 Rust 체급과 `1/4`–`1/12` 프롬프트 세금:** `baekji`는 콜드 기동 **`2.1 ms`** · RSS **`6.9 MB`** · 단일 바이너리 **`10.9 MB`** (`npm 0`)로 기존 CLI(`48.9`–`117.9 ms`, `59`–`85 MB`, `259`–`739 MB`)를 압도하며, 1턴 입력 토큰도 **`985`–`1,202` tok**으로 `dsh`·`opencode`·`codex-cli`(`5,063`–`12,067` tok) 대비 **`4.2x`–`12.3x`** 적습니다.
2. **무편집 Full-Split 77과제 통계적 동률 + 피크 컨텍스트 `-25.9%`:** 선별 `0`건으로 수행한 3대 공개 스위트(`Senior SWE-bench 25`, `SWE-bench-Live 12`, `Terminal-Bench 2.0 40`, 총 `154` 봉쇄 런)에서 DeepSeek 자사 공식 `dsh`와 전 스위트 통계적 동률(`41/77` vs `43/77`, **전 스위트 `p = 1.0`**, `TB-40` `29/40` 완전 동률)을 달성하면서 평균 피크 컨텍스트 **`-25.9%`**, 총시간 **`-3.4%`** 우위를 기록했습니다.
3. **프론티어 `GPT-6.2` 대칭 대조에서 `Codex CLI` 대비 비용 `-11%`–`-62%`:** 직렬(`workers=1`) 대조에서 L1·L3·극한 3과제·Hard 9과제·`fullstack_v2` 전 구간 통과율/서브테스트 동률을 유지하며 비용 **`-11%`–`-62%`**, 피크 컨텍스트 **`-36%`–`-86%`**를 절감했습니다.
4. **단일 변인 분해(OFAT)가 증명한 하네스 설계 원칙:** 결정론적 안전 가드, 슬림 `fatal-edit-lint`, `15.0s` 단일 플로어 `async_bash`, `HTTP 429` 재시도 복구(`pass^3 100%`)는 순이득인 반면, 상시 주입 스킬 목록(`+51.3%` 지연), 단일 과제 `build`의 미사용 `subagent` 스키마(`-12.5%p`), 자동 `/plan`, 백그라운드 `ShadowVerifier`는 비용과 지연만 악화시켰습니다.

---

## 주요 성적표 요약

전체 정량 표, 원시 원장 직링크, `exp33` 코어 4대 패치 검증(`0/5 → 4/5`), 정직한 한계와 실패 포렌식은 **[BENCHMARKS.md](BENCHMARKS.md)**에서 확인할 수 있습니다.

![4대 하네스 기초 체급 및 1턴 프롬프트 세금](bench/assets/footprint-prompt-tax.svg)

| 캠페인 | 스위트 / 규모 | 비교군 | 통과율 / 동률 | 효율 격차 (`baekji` 기준) | 원장 |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **기초 체급** | 콜드 기동 `15`회 + 1턴 세금 | `baekji` vs `opencode` / `codex-cli` / `dsh` | `100%` | **`2.1 ms`** · **`6.9 MB`** · **`985`/`1,202` tok** (`4.2x`–`12.3x` 절감) | [footprint](bench/results/footprint-4way/summary.md) |
| **Harbor 검증** | 공식 `harbor 0.32.0` (`TB-2.0` `3`과제) | 정적 `musl` `baekji` vs 자체 `bench/` | **`3/3` (`100%` 일치)** | `Mean 1.000`, `Exceptions 0`, `3m 58s` | [harbor](bench/results/harbor-parity-check/summary.md) |
| **무편집 77과제** | `77`과제 (`154` 봉쇄 런, `DeepSeek Flash`) | `baekji` vs 공식 `dsh` | `41/77` vs `43/77` (**전 스위트 `p = 1.0`**) | 피크 **`-25.9%`** · 시간 **`-3.4%`** (`TB-40` `29/40` 동률) | [리포트 30](docs/research/30-oss-launch-fullsplit-and-footprint-campaign-2026.md) |
| **청정 극한 7과제** | 비포화 극한 `7`과제 (`14`런) | `baekji` vs 공식 `dsh` | **`3/7` vs `2/7`** (`+14.3%p`) | 시간 **`-21.3%`** · 피크 **`-18.5%`** · 비용 **`-27.8%`** (`7/7`) | [exp30](bench/results/exp30-sealed-cleanroom-baekji-vs-dsh/summary.md) |
| **L1 `k=3` 신뢰성** | `6`불변식 × `3`반복 (`36`런) | `baekji` vs 공식 `dsh` | **`pass^3 100%`** vs `16.7%` | 피크 **`-59.1%`** · `dsh` `HTTP 429` 중단 `5`건 | [exp31b](bench/results/exp31b-l1-k3-baekji-vs-dsh/summary.md) |
| **프론티어 `GPT-6.2`** | L1(`12`) · L3(`6`) · 극한(`6`) · Hard(`30`) | `baekji` vs 공식 `Codex CLI` | 통과·서브테스트 완전 동률 | 비용 **`-11%`–`-62%`** · 피크 **`-36%`–`-86%`** | [BENCHMARKS.md](BENCHMARKS.md#5-frontier-model-showdown-baekji-vs-official-codex-cli-gpt-62-sol-medium-workers1) |
| **코어 패치 (`exp33`)** | 기존 실패 `5`과제 (`SSB` 3 + `TB` 2) | `baekji` 패치 전 vs 후 | **`0/5 → 4/5`** | `--max-steps 120` 상한·컴팩션 기억상실 해소 | [exp33-ssb](bench/results/exp33-core-fixes-after-ssb/summary.md) |

---

## 5분 빠른 재현

```bash
# 1. 환경·격리 bwrap·어댑터 사전 점검 및 단위 테스트 (LLM 토큰 소비 0)
python3 bench/ab.py doctor
python3 -m unittest discover -s bench/tests -p 'test_*.py'

# 2. Docker 0 GB L1 행동 불변식 평가 (약 51초)
python3 bench/run_l1_micro_eval.py --arms ah-flash,oc-flash --k 1 --workers 2

# 3. 4대 하네스 기초 체급 & 1턴 프롬프트 세금 실측
python3 bench/run_footprint_bench.py --runs 15

# 4. 제3자 공식 Harbor 0.32.0 재현
PYTHONPATH=. harbor run --dataset terminal-bench@2.0 \
  --agent bench.harbor_baekji_agent:BaekjiAgent \
  --model opencode-go/deepseek-v4.1-flash#high
```

---

## 문서 및 저장소 지도

- **[BENCHMARKS.md](BENCHMARKS.md):** 표준 Eval Card 규격 통합 성적표, 차트, 단일 변인 판정표, 정직한 한계·실패 포렌식 (영문).
- **[METHODOLOGY.md](METHODOLOGY.md):** 호스트/컨테이너 클린룸 분리, 3중 치팅 봉쇄, L1/L2/L3 스택, 통계·과금 규약 및 타당성 위협 (영문).
- **[CONTRIBUTING.md](CONTRIBUTING.md):** 신규 하네스·어댑터·벤치마크 결과 PR 제출 규약 및 필수 템플릿 안내 (영문).
- **[docs/README.md](docs/README.md):** 31편 한국어 1차 리서치 아카이브의 5-Phase 카탈로그, 표준 템플릿([docs/templates/](docs/templates/EXPERIMENT_BRIEF.md)), Rust 아키텍처([docs/architecture.md](docs/architecture.md)).
- **[bench/README.md](bench/README.md)** · **[bench/results/README.md](bench/results/README.md):** 벤치마크 러너, 11종 데이터셋 어댑터 및 핵심 원장 카탈로그.
- **[prototypes/pi-lean/README.md](prototypes/pi-lean/README.md):** 동결된 극경량 `Pi` 기준선(`pi-lean v1.5`).

```text
.
├── README.md / README.ko.md   # 영문 기본 쇼케이스 및 한국어 미러 진입점
├── BENCHMARKS.md              # 표준 통합 성적표 및 실패 포렌식
├── METHODOLOGY.md             # 클린룸·3중 치팅 봉쇄·통계 규약
├── CONTRIBUTING.md            # 재현 가능한 벤치마크 기여 가이드
├── configs/                   # 비시크릿 2계층 YAML 설정 (harness.yaml, profiles.yaml)
├── bench/                     # 러너, 11종 어댑터, Harbor 어댑터, 테스트, 1,617트라이얼 원장
├── prototypes/pi-lean/        # 동결된 극경량 Pi 기준선 (v1.5)
└── docs/
    ├── README.md              # 31편 연구 아카이브 5-Phase 카탈로그
    ├── architecture.md        # Rust 4계층 자체 하네스 설계도
    ├── templates/             # 표준 템플릿 (EXPERIMENT_BRIEF.md, BENCHMARK_REPORT.md)
    └── research/              # 31편 한국어 1차 리서치 기록 (원본 보존)
```

---

## 검증 명령

```bash
git diff --check
python3 ~/.gemini/config/skills/doc-gardening/scripts/audit_docs.py . --strict
python3 -m unittest discover -s bench/tests -p 'test_*.py'
python3 bench/ab.py doctor
```

## 라이선스

[MIT](LICENSE)
