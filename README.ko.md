# Agent Harness Lab

[![CI](https://github.com/10o0o/agent-harness-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/10o0o/agent-harness-lab/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**[English](README.md)** | **한국어**

코딩 에이전트 하네스(`baekji`, Codex CLI, `@deepseek-ai/dsh`, OpenCode, Pi)를 동일 `bwrap` 3중 치팅 차단 클린룸에서 정량 비교하는 벤치마크 프레임워크입니다. 누적 1,694회 통제 실측 원장, 공식 Harbor 0.32.0 라이브 교차검증 어댑터, 32편의 1차 리서치 기록을 관리합니다.

> **제품 저장소 분리:** 이 연구의 결과물인 초경량 Rust 코딩 에이전트 [`baekji`](https://github.com/10o0o/baekji)는 별도 오픈소스 저장소에서 관리합니다. `bench/` 러너는 `$PATH`에 설치된 `baekji` 바이너리를 실행합니다.

**빠른 검증 안내**
- 공식 Harbor 0.32.0 재현: `PYTHONPATH=. harbor run --dataset terminal-bench@2.0 --agent bench.harbor_baekji_agent:BaekjiAgent --model opencode-go/deepseek-v4.1-flash#high`
- 원본 실행 원장과 JSON 트레이스: [`bench/results/`](bench/results/README.md) (누적 1,694회)
- 4종 하네스 기초 체급과 1턴 고정 비용 측정: [`bench/run_footprint_bench.py`](bench/run_footprint_bench.py)
- 전체 성적표와 치팅 차단 규약: [`BENCHMARKS.md`](BENCHMARKS.md), [`METHODOLOGY.md`](METHODOLOGY.md)

[핵심 결과](#핵심-실측-결과-누적-1694회) · [성적표](#주요-성적표-요약) · [5분 재현](#5분-빠른-재현) · [문서 지도](#문서와-저장소-지도) · [BENCHMARKS.md](BENCHMARKS.md) · [METHODOLOGY.md](METHODOLOGY.md)

---

## 핵심 실측 결과 (누적 1,694회)

- **경량 Rust 체급과 1/4–1/11 프롬프트 고정 비용:** `baekji` 0.0.5는 콜드 기동 **1.9 ms**, 최대 RSS **5.3 MB**, 단일 바이너리 **9.3 MB** (npm 0개)로 기존 CLI(48.0–115.8 ms, 59.1–84.4 MB, 258.7–738.8 MB)보다 가볍습니다. 1턴 입력 토큰도 **1,101–1,345 tok**으로 다른 하네스(5,067–12,067 tok, 3.77x–10.96x)보다 적습니다.
- **무편집 공개 벤치마크 77과제 통계적 동률과 비용 -38.1%:** 선별 없이 실행한 Senior SWE-bench(25), SWE-bench-Live(12), Terminal-Bench 2.0(40) 총 **77과제(154 봉쇄 런)**에서 단일 동결 `baekji` 0.0.4 바이너리가 DeepSeek 공식 `dsh`와 통계적 동률을 기록했습니다(**44/77 vs 43/77**, 통합 Exact McNemar `p = 1.000`, Senior SWE-bench 11/25 vs 9/25). 평균 피크 컨텍스트는 **-14.2%**(최대 240k대 제어), 총비용은 **-38.1%**(동일 프로바이더 일치 65과제 기준 -36.3%) 줄었습니다.
- **GPT-6.2 Sol과 GPT-6.3 Astra 기준 Codex CLI 대비 비용 -11.0%–-62.2%:** 행동 마이크로 검사, 3턴 세션 연속성, 3계층 풀스택, 고난도 9과제, 극한 과제, 대칭 GPT-6.3 Astra 검증(medium, high, 25분 max 추론) 모두 통과율과 서브테스트 결과가 같았습니다. 같은 결과에서 비용은 **-11.0%–-62.2%**(Astra max **-49.8%**), 피크 컨텍스트는 **-36.2%–-86.5%**(Astra max **-54.8%**, 스텝 **-50.8%**) 절감했습니다.
- **단일 변인 분해 실험에서 확인한 설계 원칙:** 결정론적 안전 가드, 치명 구문 전용 편집 린트, 15.0초 단일 기준 비동기 `bash` 분리, HTTP 429 재시도 복구(`pass^3` 100%)는 실측 이득이 있었습니다. 반면 상시 주입 스킬 목록(완료 시간 중앙값 +51.3%), 단일 과제 `build`의 미사용 `subagent` 스키마(통과율 -12.5%p), 자동 `/plan`, 백그라운드 사후 검증, GPT-6.3 Astra 자동 3단 승격(비용 5.6–7.4배 상승 대비 시니어 루트코즈 구제 한계)은 효율을 떨어뜨려 제외했습니다.

---

## 주요 성적표 요약

전체 정량 표, 원본 원장 링크, 코어 4건 수정 전후 검증(0/5에서 4/5로 회복), 실패 원인 분석은 [BENCHMARKS.md](BENCHMARKS.md)에 정리했습니다.

![4종 하네스 기초 체급과 1턴 프롬프트 고정 비용 비교](bench/assets/footprint-prompt-tax.svg)

| 캠페인 | 스위트와 규모 | 비교 대상 | 통과율 / 동률 | 효율 격차 (`baekji` 기준) | 원장 |
| :--- | :--- | :--- | :---: | :--- | :--- |
| 기초 체급 | 콜드 기동 15회 + 1턴 고정 비용 | `baekji` 0.0.5 vs OpenCode, Codex CLI, `dsh` | 100% | **1.9 ms**, **5.3 MB**, **9.3 MB**, **1,101 / 1,345 tok** (3.77x–10.96x 절감) | [footprint](bench/results/footprint-4way/summary.md) |
| Harbor 교차검증 | 공식 Harbor 0.32.0 (TB-2.0 3과제) | 정적 `musl` `baekji` vs 자체 `bench/` | **3/3 (100% 일치)** | Mean 1.000, 예외 0건, 3m 58s | [harbor](bench/results/harbor-parity-check/summary.md) |
| 무편집 전체 분할 | 77과제 (154 봉쇄 런, DeepSeek V4.1 Flash) | `baekji` 0.0.4 vs 공식 `dsh` | **44/77 vs 43/77** (통합 `p = 1.000`) | 비용 **-38.1%** (65과제 일치 -36.3%), 피크 **-14.2%**, 시간 +22.6% | [리포트 31](docs/research/31-exp34-v004-fullsplit77-single-binary-vs-dsh-2026.md) |
| 봉쇄 극한 7과제 | 비포화 극한 7과제 (14런) | `baekji` vs 공식 `dsh` | **3/7 vs 2/7** (+14.3%p) | 시간 **-21.3%**, 피크 **-18.5%**, 비용 **-27.8%** (7/7 우세) | [sealed-extreme](bench/results/exp30-sealed-cleanroom-baekji-vs-dsh/summary.md) |
| L1 `k=3` 반복성 | 6개 자동 검사 x 3반복 (36런) | `baekji` vs 공식 `dsh` | **`pass^3` 100%** vs 16.7% | 피크 **-59.1%**, `dsh` HTTP 429 중단 5건 | [l1-k3](bench/results/exp31b-l1-k3-baekji-vs-dsh/summary.md) |
| GPT-6.2 / 6.3 Astra 대조 | L1(12), L3(6), 극한(6), 고난도 9과제(30), Astra med/high/max(20) | `baekji` vs Codex CLI | 통과율과 서브테스트 동률 | 비용 **-11.0%–-62.2%** (Astra max **-49.8%**), 피크 **-36.2%–-86.5%** (max **-54.8%**) | [BENCHMARKS.md](BENCHMARKS.md#5-frontier-head-to-head-baekji-vs-official-codex-cli-gpt-62-sol-and-gpt-63-astra) |
| 코어 수정 검증 | 기존 실패 5과제 (Senior SWE 3, TB-2.0 2) | `baekji` 4건 수정 전 vs 후 | **0/5 → 4/5** | 120스텝 상한과 컴팩션 문맥 유실 해소 | [core-fix-ssb](bench/results/exp33-core-fixes-after-ssb/summary.md) |

---

## 5분 빠른 재현

로컬 `bwrap` 클린룸 러너는 Linux(`bubblewrap`) 기준입니다. macOS 사용자는 Docker 기반 공식 `harbor run` 명령으로 재현할 수 있습니다.

```bash
# 1. 호스트 도구, 격리 bwrap 클린룸, 어댑터 사전 점검 및 단위 테스트 (LLM 토큰 소비 0)
python3 bench/ab.py doctor
python3 -m unittest discover -s bench/tests -p 'test_*.py'

# 2. Docker 0 GB 오프라인 L1 행동 자동 검사 (약 51초)
python3 bench/run_l1_micro_eval.py --arms baekji-flash --k 1 --workers 2

# 3. 4종 하네스 기초 체급과 1턴 프롬프트 고정 비용 실측
python3 bench/run_footprint_bench.py --runs 15

# 4. 제3자 공식 Harbor 0.32.0 재현 (Linux, macOS Docker 지원)
PYTHONPATH=. harbor run --dataset terminal-bench@2.0 \
  --agent bench.harbor_baekji_agent:BaekjiAgent \
  --model opencode-go/deepseek-v4.1-flash#high
```

---

## 문서와 저장소 지도

- [BENCHMARKS.md](BENCHMARKS.md): 표준 Eval Card 규격 통합 성적표, 차트, 단일 변인 판정표, 실패 원인 분석 (영문).
- [METHODOLOGY.md](METHODOLOGY.md): 호스트와 컨테이너 클린룸 분리, 3중 치팅 차단, L1/L2/L3 평가 계층, 통계와 과금 규약, 타당성 한계 (영문).
- [CONTRIBUTING.md](CONTRIBUTING.md): 신규 하네스 어댑터, 데이터셋 어댑터, 벤치마크 결과 PR 제출 가이드 (영문).
- [docs/README.md](docs/README.md): 32편 한국어 1차 리서치 아카이브 5단계 카탈로그, 표준 템플릿(`docs/templates/`), Rust 아키텍처([docs/architecture.md](docs/architecture.md)).
- [bench/README.md](bench/README.md)와 [bench/results/README.md](bench/results/README.md): 벤치마크 러너, 11종 데이터셋 어댑터, 핵심 원본 원장 안내.
- [prototypes/pi-lean/README.md](prototypes/pi-lean/README.md): 동결된 경량 Pi 확장 프로토타입.

```text
.
├── README.md / README.ko.md   # 영문 기본 쇼케이스 및 한국어 미러 진입점
├── BENCHMARKS.md              # 표준 통합 성적표 및 실패 분석
├── METHODOLOGY.md             # 클린룸, 3중 치팅 차단, 통계 규약
├── CONTRIBUTING.md            # 재현 가능한 벤치마크 기여 가이드
├── configs/                   # 비시크릿 YAML 설정 (harness.yaml, profiles.yaml)
├── bench/                     # 러너, 11종 어댑터, Harbor 어댑터, 테스트, 1,694회 원장
├── prototypes/pi-lean/        # 동결된 경량 Pi 확장 프로토타입
└── docs/
    ├── README.md              # 32편 연구 아카이브 5단계 카탈로그
    ├── architecture.md        # Rust 4계층 자체 하네스 설계도
    ├── templates/             # 표준 템플릿 (EXPERIMENT_BRIEF.md, BENCHMARK_REPORT.md)
    └── research/              # 32편 한국어 1차 리서치 기록 (원본 보존)
```

---

## 검증 명령

```bash
git diff --check
python3 -m unittest discover -s bench/tests -p 'test_*.py'
python3 bench/ab.py doctor
```

## 라이선스

[MIT](LICENSE)
