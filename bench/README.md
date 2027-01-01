# Harbor-First 재현 어댑터 · 호스트 측정기 · 원시 원장 (`bench/`)

[`baekji`](https://github.com/10o0o/baekji) 설계를 검증한 **누적 `1,934`트라이얼 실측 원장**과 공식 `Harbor 0.32.0` 재현 어댑터(`harbor_baekji_agent.py`), 호스트 네이티브 4종 체급 측정기(`run_footprint_bench.py`), 50초 `bwrap` L1 행동 스모크(`run_l1_micro_eval.py`)를 관리합니다. 외부 L2 공개 평가는 순정 `harbor run`으로 표준화했고, 과거 자체 L2/L3 일괄 러너는 `bench/archive/`에 원본 보존합니다.

---

## 1. Harbor-First 디렉터리 구조

```text
bench/
├── harbor_baekji_agent.py        # 공식 Harbor 0.32.0 BaseInstalledAgent 어댑터 (+ harbor/)
├── run_harbor_tb21_full89.py     # 공식 Harbor TB-2.1 Verified Full-89 교차 배치 러너 · 원장 생성기
├── run_harbor_tb21_gpt62_hard30.py # 직렬 쿼터 안전 Harbor TB-2.1 Hard-30 GPT-6.2 러너 · 원장 생성기
├── run_footprint_bench.py        # 호스트 네이티브 4종 하네스 기초 체급 · 1턴 고정 비용 실측
├── run_l1_micro_eval.py          # 50초 오프라인 bwrap L1 행동 스모크 & pass@k / pass^k (Docker 0 GB)
├── ab.py                         # 호스트 환경 점검(`doctor`) · 선언형 다중 스위트 CLI
├── generate_oss_charts.py        # 순수 파이썬 OSS 공개용 SVG 차트 생성기 (+ assets/)
├── core/                         # 공용 러너(baekji/codex/dsh)·치팅 차단·위생·원장·통계 엔진
├── adapters/                     # 11종 데이터셋 어댑터 (+ 루트 픽스처 fixtures/fullstack_*)
├── harbor/                       # Harbor 컨테이너용 정적 musl 설치 템플릿
├── experiments/                  # 선언형 5대 실험 스위트 정의 JSON
├── archive/                      # 과거 자체 L2/L3 일괄 러너 및 일회성 실험 스크립트 26종 보존
├── tests/                        # 프레임워크·어댑터·Harbor 단위 테스트
└── results/                      # 누적 1,934트라이얼 실측 원장 및 JSON 트레이스
```

- **공식 Harbor 0.32.0 외부 L2 실행 (`harbor_baekji_agent.py`, `run_harbor_tb21_full89.py`, `run_harbor_tb21_gpt62_hard30.py`):** `Terminal-Bench 2.1 Verified` Full-89 (`178`런, DeepSeek) 및 Hard-30 (`60`런, GPT-6.2) 등 공개 컨테이너 벤치마크를 순정 `harbor run`과 공식 `task.toml` 타임아웃, `--cpus auto --memory auto --delete`로 실행하며 ATIF `trajectory.json`에서 동일 `bench/price_sheet.json` 단가로 정규화 원장을 추출합니다.
- **호스트 네이티브 체급 & 50초 `bwrap` L1 스모크 (`run_footprint_bench.py`, `run_l1_micro_eval.py`):** Harbor가 다루지 않는 바이너리 기동 지연(`1.9 ms`), 콜드 RSS(`5.4 MB`), 빈 저장소 1턴 고정 비용(`1,100`–`1,346` tok) 및 6대 행동 자동 검사를 Linux `bubblewrap` 격리 `$HOME`에서 실행합니다.
- **보존 이관된 자체 L2/L3 러너 (`archive/`):** 과거 `Senior SWE-bench`, `SWE-bench-Live`, `GPT-6.2` 직렬 비교, `L3` 3턴 세션 평가 스크립트(`run_overnight_fullsplit.py`, `run_stage2_gpt62_ab.py`, `run_l3_multiturn_eval.py` 등 26종)와 3중 치팅 차단 코어(`core/cleanroom_net.py`)를 감사·재현 근거로 100% 보존합니다.

---

## 2. 누적 `1,934`트라이얼 주요 캠페인 요약

| 캠페인 | 스위트 / 조건 | 비교군 | 핵심 실측 결과 | 상세 보고서 |
| :--- | :--- | :--- | :--- | :--- |
| **`exp37` (제1 메인, Verified)** (`178`런) | **공식 Harbor 0.32.0 `Terminal-Bench 2.1 Verified` Full-89** (`100% opencode-go`, `max_tokens=65536`, `429=0`) | **`baekji 0.0.6` (`musl`) vs 내장 `dsh 0.4.0-rc.2`** | **`72/89 (80.9%)` vs `70/89 (78.7%)`** (`p=0.791`) · 순수 실행 **`-16.8%`** · 피크 **`-31.3%`** · 스텝 **`-18.3%`** · 비용 **`-32.6%`** (`$1.7292` vs `$2.5644`) | [32-exp37](../docs/research/32-exp37-harbor-tb21-full89-and-126-task-scorecard-2026.md) |
| **`exp38` (제1 메인, GPT-6.2)** (`60`런) | **공식 Harbor 0.32.0 `Terminal-Bench 2.1 Verified` Hard-30** (`GPT-6.2 Sol #medium`, `-n 1` 직렬, `429/쿼터=0`) | **`baekji 0.0.6` (`musl`) vs 내장 `codex 0.180.0`** | 무편집 **`26/30 (86.7%)` vs `25/30 (83.3%)`** (`p=1.000`, 피크 **`-39.1%`**, 비용 **`-7.0%`**) · 2:2 1턴 거절 제외 **`24/26 (92.3%)` vs `23/26 (88.5%)`** (피크 **`-40.6%`**, 비용 **`-11.5%`**) | [33-exp38](../docs/research/33-exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex-2027.md) |
| **`exp34a` (리포지토리, Verified)** (`50`런) | **`Senior SWE-bench Full-25`** (`100%` 프로바이더 일치, `teleport` `dsh` 429 클린 교체로 `429=0` 확정) | **`baekji 0.0.4` vs 공식 `dsh`** | **`11/25 (44.0%)` vs `9/25 (36.0%)`** (`p=0.625`) · 피크 **`-15.0%`** · 비용 **`-40.6%`** (`$1.8433` vs `$3.1054`) | [31-exp34](../docs/research/31-exp34-v004-fullsplit77-single-binary-vs-dsh-2026.md) |
| **`exp34b` (보조 오염 방지 점검)** (`24`런) | `SWE-bench-Live Core-12` (미검수 자동 수집 PR 스트림, `429=0`) | `baekji 0.0.4` vs 공식 `dsh` | `6/12 (50.0%)` vs `5/12 (41.7%)` (`p=1.000`) · 피크 `-11.8%` · 비용 `-53.6%` (Go 폴백 4건) | [31-exp34](../docs/research/31-exp34-v004-fullsplit77-single-binary-vs-dsh-2026.md) |
| **기초 체급 & L1 `k=3`** (`36`런+) | 4자 체급 (`baekji 0.0.7`, `15`회 기동·RSS·1턴 토큰) · L1 `k=3` 반복성 | `baekji` vs `OpenCode` / `Codex CLI` / `dsh` | 기동 **`1.9 ms`** · RSS **`5.4 MB`** · 1턴 **`1,100`/`1,346` tok** · L1 **`pass^3 100%`** vs `dsh` `429` 5건 중단 | [33-exp38](../docs/research/33-exp38-harbor-tb21-hard30-gpt62-baekji-vs-codex-2027.md), [30-oss-campaign](../docs/research/30-oss-launch-fullsplit-and-footprint-campaign-2026.md) |
| **GPT-6.2 / 6.3 Astra 대칭 대조** (`88`런) | L1 · L3 · `fullstack_v2` · Hard-9 · 극한 3과제 · Astra `med`/`high`/`max` | **`baekji` vs 순정 `Codex CLI`** | 통과율·서브테스트 완전 동률 · 비용 **`-11.0%`–`-62.2%`** (Astra `#max` **`-49.8%`**) · 피크 **`-36.2%`–`-86.5%`** (Astra `#max` **`-54.8%`**) | [26-exp24](../docs/research/26-exp24-gpt63-astra-rescue-ab-2026.md), [BENCHMARKS.md](../BENCHMARKS.md) |
| **봉쇄 극한 7과제 (`exp30`)** (`14`런) | 3중 치팅 차단 청정 극한 7과제 (`FeatureBench Lv2` · `Senior-SWE` · `Pro` · `TB-2.0`) | **`baekji` vs 공식 `dsh`** | **`3/7 (42.9%)` vs `2/7 (28.6%)`** · 시간 **`-21.3%`** · 피크 **`-18.5%`** · 비용 **`-27.8%`** (`7/7` 전 과제 우세) | [29-exp30](../docs/research/29-exp30-anti-cheat-seal-and-clean-baekji-vs-dsh-2026.md) |
| **단일 변인 분해 (`exp01`–`exp28`)** (`1,361`런) | OFAT 부품 분해 (`skill`, `subagent`, `/plan`, `codemode`, `shadow_verify`, `async_bash`, `lint`) | `OpenCode` · `Pi` · `Codex CLI` · `baekji` | 모든 KEEP / ADOPT / TRIM / DROP 판정 근거 원장 보존 | [docs/README.md](../docs/README.md) |

---

## 3. 자주 쓰는 실행 명령 (Harbor-First)

```bash
# 1. 공식 Harbor 0.32.0 단건/전체 재현 (Terminal-Bench 2.1 Verified, Linux/macOS Docker 지원)
PYTHONPATH=. harbor run \
  -d terminal-bench/terminal-bench-2-1 \
  -i terminal-bench/code-from-image \
  --agent bench.harbor_baekji_agent:BaekjiAgent \
  --model opencode-go/deepseek-v4.1-flash#high \
  --agent-setup-timeout-multiplier 3.0 --delete

# 2. 공식 Harbor TB-2.1 Full-89 (DeepSeek) / Hard-30 (GPT-6.2) 교차 러너
python3 bench/run_harbor_tb21_full89.py --n-concurrent 4 --num-batches 9 --primary-provider opencode-go
python3 bench/run_harbor_tb21_gpt62_hard30.py --start-idx 0 --limit 30

# 3. 호스트 네이티브 4종 체급 및 1턴 프롬프트 고정 비용 측정
python3 bench/run_footprint_bench.py --runs 15

# 4. 50초 오프라인 L1 행동 스모크 (Linux bwrap, Docker 0 GB)
python3 bench/run_l1_micro_eval.py --arms baekji-flash --k 1 --workers 2

# 5. 환경 점검, 차트 재생성 및 전체 단위 테스트 (LLM 토큰 소비 0)
python3 bench/ab.py doctor
python3 bench/generate_oss_charts.py
python3 -m unittest discover -s bench/tests -p 'test_*.py'
```
