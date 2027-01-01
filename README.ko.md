# Agent Harness Lab

[![CI](https://github.com/10o0o/agent-harness-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/10o0o/agent-harness-lab/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**[English](README.md)** | **한국어**

[`baekji`](https://github.com/10o0o/baekji)를 설계하기 위해 수행한 누적 1,954회 단일 변인 분해 실험(제외한 기능과 실패 실험 포함 36편) 연구 아카이브이자, 공식 Harbor 0.32.0 재현 어댑터와 원본 실행 증거 보관소입니다.

> **제품 저장소 분리:** 이 연구의 결과물인 초경량 Rust 코딩 에이전트 [`baekji`](https://github.com/10o0o/baekji)는 별도 오픈소스 저장소에서 관리합니다. 외부 L2 공개 평가는 순정 `harbor run`으로 표준화했고, 이 저장소에는 공식 Harbor 어댑터, 호스트 네이티브 기초 체급 측정기, 50초 `bwrap` L1 스모크, 전체 원본 원장을 보관합니다.

**빠른 검증 안내**
- 공식 Harbor 0.32.0 재현 (`Terminal-Bench 2.1 Verified`): `PYTHONPATH=. harbor run -d terminal-bench/terminal-bench-2-1 --agent bench.harbor_baekji_agent:BaekjiAgent --model opencode-go/deepseek-v4.1-flash#high`
- 원본 실행 원장과 JSON 트레이스: [`bench/results/`](bench/results/README.md) (누적 1,954회)
- 4종 하네스 기초 체급과 1턴 고정 비용 측정: [`bench/run_footprint_bench.py`](bench/run_footprint_bench.py)
- 전체 성적표와 치팅 차단 규약: [`BENCHMARKS.md`](BENCHMARKS.md), [`METHODOLOGY.md`](METHODOLOGY.md)

[핵심 결과](#핵심-실측-결과-누적-1954회) | [성적표](#주요-성적표-요약) | [5분 재현](#5분-빠른-재현) | [문서 지도](#문서와-저장소-지도) | [BENCHMARKS.md](BENCHMARKS.md) | [METHODOLOGY.md](METHODOLOGY.md)

---

## 핵심 실측 결과 (누적 1,954회)

- **공식 Harbor 0.32.0 Terminal-Bench 2.1 Verified (Full-89, DeepSeek V4.1 Flash high, 178런):** 순정 `harbor run`으로 Harbor 공식 내장 `deepseek-harness`(`@deepseek-ai/dsh` 0.4.0-rc.2)와 100% OpenCode Go 동일 조건(인프라와 HTTP 429 미복구 오류 0건, 대칭 `max_tokens=65536`)에서 정면 비교했습니다. 정적 `musl` `baekji` 0.0.6은 **72/89 (80.9%) vs 70/89 (78.7%)** (Exact McNemar `p = 0.791`)를 기록하면서 순수 에이전트 실행 시간 **-16.8%**, 평균 피크 컨텍스트 **-31.3%**, 스텝 **-18.3%**, 총비용 **-32.6%** ($1.7292 vs $2.5644)를 줄였습니다.
- **공식 Harbor 0.32.0 Terminal-Bench 2.1 Verified Hard-30 (GPT-6.2 Sol medium, 직렬 60런):** 공식 `difficulty = "hard"` 30문항 전수를 `-n 1` 과제 단위 교차 실행(쿼터와 인프라 오류 0건)으로 Harbor 내장 Codex CLI 0.180.0과 대조했습니다. 무편집 전수 **26/30 (86.7%) vs 25/30 (83.3%)** (`p = 1.000`)에서 평균 피크 **-39.1%**, API 환산 비용 **-7.0%** ($3.3880 vs $3.6427)를 줄였습니다(실행 시간은 Codex CLI의 `unified_exec`와 `code-mode` 체이닝이 빨라 `baekji` +30.9%). 대칭 2:2 1턴 안전 거절 4문항을 제외한 실수행 26쌍에서는 **24/26 (92.3%) vs 23/26 (88.5%)** (`p = 1.000`), 피크 **-40.6%**, 비용 **-11.5%** (공동 통과 23쌍 비용 **-20.8%**)를 기록했습니다.
- **인간 검수 리포지토리 벤치마크와 핵심 114과제 합계 (228런, 프로바이더 100% 일치):** Senior SWE-bench Full-25 (`429 = 0`)에서 `baekji` 0.0.4는 **11/25 (44.0%) vs 9/25 (36.0%)** (`p = 0.625`), 피크 **-15.0%**, 비용 **-40.6%**를 기록했습니다. 인간 검수 DeepSeek 핵심 **114과제 (228런)** 합계는 **83/114 (72.8%) vs 79/114 (69.3%)** (`p = 0.481`), 순수 실행 시간 **-8.2%**, 피크 **-24.0%**, 비용 **-37.0%**입니다. 보조 오염 방지 점검(미검수 자동 수집 스트림 SWE-bench-Live Core-12: 6/12 vs 5/12)을 포함한 전체 126과제(252런) 합계는 **89/126 (70.6%) vs 84/126 (66.7%)** (`p = 0.359`, 비용 **-38.3%**)입니다.
- **경량 Rust 체급과 1/4–1/11 프롬프트 고정 비용:** `baekji` 0.0.7은 콜드 기동 **1.9 ms**, 최대 RSS **5.4 MB**, 단일 바이너리 **9.5 MB** (npm 0개)로 기존 CLI(49.4–115.3 ms, 59.1–84.4 MB, 258.7–738.8 MB)보다 가볍습니다. 1턴 입력 토큰도 **1,100–1,346 tok**으로 다른 하네스(5,064–12,070 tok, 3.76x–10.97x)보다 적습니다.
- **GPT-6.2 Sol과 GPT-6.3 Astra 기준 Codex CLI 대비 비용 -7.0%–-62.2%:** TB-2.1 Hard-30, 행동 마이크로 검사, 3턴 세션 연속성, 3계층 풀스택, 고난도 9과제, 극한 과제, 대칭 GPT-6.3 Astra 검증(medium, high, 25분 max 추론) 모두 통과율과 서브테스트에서 동률 또는 우세를 유지하면서 비용 **-7.0%–-62.2%** (Astra max **-49.8%**), 피크 컨텍스트 **-36.2%–-86.5%** (Astra max **-54.8%**, 스텝 **-50.8%**)를 줄였습니다.
- **단일 변인 분해 실험에서 확인한 설계 원칙:** 결정론적 안전 가드, 치명 구문 전용 편집 린트, 15.0초 단일 기준 비동기 `bash` 분리, HTTP 429 재시도 복구(`pass^3` 100%)는 실측 이득이 있었습니다. 반면 상시 주입 스킬 목록(완료 시간 중앙값 +51.3%), 단일 과제 `build`의 미사용 `subagent` 스키마(통과율 -12.5%p), 자동 `/plan`, 백그라운드 사후 검증, GPT-6.3 Astra 자동 3단 승격(비용 5.6–7.4배 상승 대비 시니어 루트코즈 복구 한계)은 효율을 떨어뜨려 제외했습니다.

---

## 주요 성적표 요약

전체 정량 표, Batch 1 콜드 대비 Batch 2–9 읽기 전용 프리워밍 셋업 내역, 원본 원장 링크, 실패 원인 분석은 [BENCHMARKS.md](BENCHMARKS.md)에 정리했습니다.

![4종 하네스 기초 체급과 1턴 프롬프트 고정 비용 비교](bench/assets/footprint-prompt-tax.svg)

| 캠페인 | 스위트와 위계 | 비교 대상 | 통과율 / 동률 | 효율 격차 (`baekji` 기준) | 원장 |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **제1 메인 (Verified)** | **Terminal-Bench 2.1 Verified Full-89** (공식 Harbor 0.32.0, 178런) | `baekji` 0.0.6 (`musl`) vs 내장 `dsh` 0.4.0-rc.2 | **72/89 (80.9%)** vs 70/89 (78.7%) (`p = 0.791`) | 순수 실행 **-16.8%**, 피크 **-31.3%**, 스텝 **-18.3%**, 비용 **-32.6%** (프로바이더 100% 일치, 429 0건) | [리포트 32](docs/research/32-exp37-harbor-tb21-full89-and-126-task-scorecard-2026.md) |
| **핵심 리포지토리 (Verified)** | **Senior SWE-bench Full-25** (50 봉쇄 런) | `baekji` 0.0.4 vs 공식 `dsh` 0.4.0-rc.2 | **11/25 (44.0%)** vs 9/25 (36.0%) (`p = 0.625`) | 피크 **-15.0%**, 비용 **-40.6%**, 실행 +11.3% (프로바이더 100% 일치, 429 0건) | [senior-swe-25](bench/results/exp34a-senior-swebench-full25-v004-vs-dsh/summary.md) |
| **인간 검수 핵심 합계** | **114과제** (TB-2.1 89 + Senior SWE 25, 228런) | `baekji` vs 공식 `dsh` | **83/114 (72.8%)** vs 79/114 (69.3%) (`p = 0.481`) | 순수 실행 **-8.2%**, 피크 **-24.0%**, 비용 **-37.0%** (프로바이더 100% 일치) | [BENCHMARKS.md](BENCHMARKS.md#3-uncurated-full-split-benchmarks-baekji-vs-official-dsh-deepseek-v41-flash-high) |
| 보조 오염 방지 점검 | SWE-bench-Live Core-12 (미검수 자동 수집 PR, 24런) | `baekji` 0.0.4 vs 공식 `dsh` | 6/12 (50.0%) vs 5/12 (41.7%) (`p = 1.000`) | 피크 -11.8%, 비용 -53.6% (Go 폴백 4건), 전체 126과제 합계 **89/126 vs 84/126** (`p = 0.359`) | [swe-live-12](bench/results/exp34b-swebench-live-core12-v004-vs-dsh/summary.md) |
| **제1 메인 (Verified, GPT-6.2)** | **Terminal-Bench 2.1 Verified Hard-30** (공식 Harbor 0.32.0, 직렬 60런) | `baekji` 0.0.6 (`musl`) vs 내장 Codex CLI 0.180.0 | **26/30 (86.7%)** vs 25/30 (83.3%) (`p = 1.000`) | 피크 **-39.1%**, 비용 **-7.0%**, 실행 +30.9%, 2:2 1턴 안전 거절 제외 **24/26 (92.3%) vs 23/26 (88.5%)** (피크 **-40.6%**, 비용 **-11.5%**) | [리포트 33](docs/research/33-exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex-2027.md) |
| GPT-6.2 / 6.3 Astra 기타 대조 | L1, L3, 고난도 9과제, 풀스택, 극한, Astra med/high/max | `baekji` vs Codex CLI 0.180.0 | 통과율과 서브테스트 동률 | 비용 **-11.0%–-62.2%** (Astra max **-49.8%**), 피크 **-36.2%–-86.5%** (max **-54.8%**) | [BENCHMARKS.md](BENCHMARKS.md#5-frontier-head-to-head-baekji-vs-official-codex-cli-gpt-62-sol-and-gpt-63-astra) |
| 기초 체급 | 콜드 기동 15회 + 1턴 고정 비용 | `baekji` 0.0.7 vs OpenCode, Codex CLI, `dsh` | 100% | **1.9 ms**, **5.4 MB**, **9.5 MB**, **1,100 / 1,346 tok** (3.76x–10.97x 절감) | [footprint](bench/results/footprint-4way/summary.md) |
| L1 `k=3` 반복성 | 6개 자동 검사 x 3반복 (36런) | `baekji` vs 공식 `dsh` | **`pass^3` 100%** vs 16.7% | 피크 **-59.1%**, `dsh` HTTP 429 중단 5건 | [l1-k3](bench/results/exp31b-l1-k3-baekji-vs-dsh/summary.md) |

*Harbor TB-2.1 셋업 안내: Batch 1(10문항)은 컨테이너 콜드 설치(`dsh` npm 설치 1,890.3s vs `baekji` 정적 바이너리 업로드 2.3s)를 그대로 측정했습니다. Batch 2–9(79문항)는 반복 npm 설치 시간만 제거하기 위해 공식 Harbor `--mounts`로 읽기 전용 동결 Node 24 + `dsh` 번들을 마운트(컨테이너 기본 PATH 오염 0%, 셋업 20.4s vs 20.1s)했으며, 순수 `agent_execution` 실행 시간과 토큰, 비용은 셋업과 분리 집계했습니다.*

### Terminal-Bench 4.1 CPU-Only (GPT-6.3 Astra high): Early Prefix Checkpoint (10/63쌍, 진행 중)

문항 쌍당 높은 GPT-6.3 Astra high 추론 토큰 소모로 인해, 개인 단일 구독의 주간 쿼터 한도 안에서 무편집 10쌍 체크포인트(알파벳순 앞 9문항 + 비루트 사전 카나리아 `risk-scorer-replay`, 순정 Harbor 0.32.0 직렬 20런, 인프라와 쿼터 오류 0건)를 우선 공개합니다. 나머지 문항은 쿼터 회복 시 `state.json` 체크포인트(10번 문항 `data-anonymization`)부터 이어서 완주할 예정입니다.

| 범위 | `baekji` 0.0.7 (`musl`) | Codex CLI 0.180.0 (`musl`) | 격차 (`baekji` vs Codex CLI) | 보고서 |
| :--- | :--- | :--- | :--- | :--- |
| 무편집 선행 체크포인트 (10/63쌍, 20런) | 6/10 (60.0%), 296 st, 피크 **47,444**, **$14.46** | 7/10 (70.0%), 468 st, 피크 71,576, $24.07 | `p = 1.000`, 스텝 **-36.8%**, 피크 **-33.7%**, 비용 **-40.0%** | [리포트 35](docs/research/35-exp39-harbor-tb41-astra-high-canary10-2027.md) |
| 업스트림 서열 라벨 버그 `atrx-vep-crispr` 제외 (9/9쌍, 18런) | **6/9 (66.7%)**, 277 st, 피크 **49,116**, **$13.69** | 6/9 (66.7%), 447 st, 피크 73,479, $23.07 | 9/9 전 문항 동률, 스텝 **-38.0%**, 피크 **-33.2%**, 비용 **-40.6%** (공동 통과 6/6 비용 **-44.3%**) | [tb41-canary10](bench/results/exp39-harbor-tb41-cpu63-astra-high-baekji-vs-codex/summary.md) |

*업스트림 이슈: [harbor-framework/terminal-bench#1646](https://github.com/harbor-framework/terminal-bench/issues/1646), [PR #2852](https://github.com/harbor-framework/terminal-bench/pull/2852). 48시간 실시간 시뮬레이터 `ctr-optimization` (양군 PASS, $2.88 vs $4.73)과 `skills_dir` 문항 `cumulative-layout-shift` (양군 PASS, $4.22 vs $9.22, -54.2%)를 포함합니다.*

---

## 5분 빠른 재현

외부 L2 공개 평가는 공식 Harbor 0.32.0(Linux, macOS Docker 지원)으로 직접 실행합니다. 호스트 네이티브 기초 체급 측정과 50초 `bwrap` L1 스모크는 Linux에서 로컬로 실행합니다.

```bash
# 1. 공식 Harbor 0.32.0 재현 (Terminal-Bench 2.1 Verified, Linux/macOS Docker 지원)
PYTHONPATH=. harbor run \
  -d terminal-bench/terminal-bench-2-1 \
  -i terminal-bench/code-from-image \
  --agent bench.harbor_baekji_agent:BaekjiAgent \
  --model opencode-go/deepseek-v4.1-flash#high \
  --agent-setup-timeout-multiplier 3.0 --delete

# 2. 호스트 네이티브 4종 하네스 기초 체급과 1턴 프롬프트 고정 비용 실측
python3 bench/run_footprint_bench.py --runs 15

# 3. 50초 오프라인 L1 행동 자동 검사 (Linux bwrap, Docker 0 GB)
python3 bench/run_l1_micro_eval.py --arms baekji-flash --k 1 --workers 2

# 4. 호스트 도구 점검과 단위 테스트 (LLM 토큰 소비 0)
python3 bench/ab.py doctor
python3 -m unittest discover -s bench/tests -p 'test_*.py'
```

---

## 문서와 저장소 지도

- [BENCHMARKS.md](BENCHMARKS.md): 126개 DeepSeek 공개 과제와 TB-2.1 Hard-30 GPT-6.2/6.3 vs Codex CLI 통합 성적표, 차트, 단일 변인 판정표, 실패 원인 분석 (영문).
- [METHODOLOGY.md](METHODOLOGY.md): Harbor-First 평가 구조, 호스트 `bwrap` 클린룸, 3중 치팅 차단, 통계와 과금 규약, 타당성 한계 (영문).
- [CONTRIBUTING.md](CONTRIBUTING.md): 신규 하네스 어댑터, 데이터셋 어댑터, 벤치마크 결과 PR 제출 가이드 (영문).
- [docs/README.md](docs/README.md): 36편 한국어 1차 리서치 아카이브 5단계 카탈로그, 표준 템플릿(`docs/templates/`), Rust 아키텍처([docs/architecture.md](docs/architecture.md)).
- [bench/README.md](bench/README.md)와 [bench/results/README.md](bench/results/README.md): Harbor-First 전면 도구, `bench/archive/` 과거 러너 보관소, 핵심 원본 원장 안내.
- [prototypes/pi-lean/README.md](prototypes/pi-lean/README.md): 동결된 경량 Pi 확장 프로토타입.

```text
.
├── README.md / README.ko.md   # 영문 기본 쇼케이스 및 한국어 미러 진입점
├── BENCHMARKS.md              # 표준 통합 성적표 및 실패 분석
├── METHODOLOGY.md             # Harbor-First 구조, 3중 치팅 차단, 통계 규약
├── CONTRIBUTING.md            # 재현 가능한 벤치마크 기여 가이드
├── configs/                   # 비시크릿 YAML 설정 (harness.yaml, profiles.yaml)
├── bench/
│   ├── harbor_baekji_agent.py          # 공식 Harbor 0.32.0 BaseInstalledAgent 어댑터
│   ├── run_harbor_tb21_full89.py       # TB-2.1 Verified Full-89 교차 배치 러너
│   ├── run_harbor_tb21_gpt62_hard30.py # 직렬 쿼터 안전 TB-2.1 Hard-30 GPT-6.2 러너
│   ├── run_harbor_tb41_cpu63_astra_high.py # 재개형 TB-4.1 CPU-Only Astra high 러너
│   ├── run_footprint_bench.py          # 호스트 네이티브 4종 체급과 1턴 고정 비용 측정기
│   ├── run_l1_micro_eval.py            # 50초 오프라인 bwrap L1 행동 스모크 러너
│   ├── ab.py                           # 환경 점검과 선언형 CLI
│   ├── generate_oss_charts.py          # 순수 파이썬 SVG 차트 생성기
│   ├── archive/                        # 과거 자체 L2/L3 러너 보관소 (감사 및 재현 보존)
│   └── results/                        # 누적 1,954회 원본 원장과 JSON 트레이스
├── prototypes/pi-lean/                 # 동결된 경량 Pi 확장 프로토타입
└── docs/
    ├── README.md                       # 36편 연구 아카이브 5단계 카탈로그
    ├── architecture.md                 # Rust 4계층 자체 하네스 설계도
    ├── templates/                      # 표준 템플릿 (EXPERIMENT_BRIEF.md, BENCHMARK_REPORT.md)
    └── research/                       # 36편 한국어 1차 리서치 기록 (원본 보존)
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
