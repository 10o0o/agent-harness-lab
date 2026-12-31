# Agent Harness Lab

코딩 에이전트 하네스(`OpenCode`, `Pi`, `Codex CLI`, `dsh`, 자체 Rust 하네스 `baekji`) 비교·정량 벤치마크 프레임워크(`1,612`회 실측 원장), 31편 리서치 기록, 공식 `Harbor 0.32.0` 라이브 검증 어댑터, 동결된 극경량 `Pi` 기준선(`prototypes/pi-lean/`)을 관리하는 **벤치마크·리서치 저장소**입니다.

> **제품 코드 분리:** 이 연구의 최종 산출물인 초경량 멀티-프로바이더 Rust 코딩 에이전트 **`baekji` (구 코드명 `ah`)** 는 독립 오픈소스 저장소([10o0o/baekji](https://github.com/10o0o/baekji))로 분리되었습니다. 벤치마크 러너(`bench/`)는 `$PATH`에 설치된 `baekji` 바이너리를 참조합니다.

## 고민의 출발점과 핵심 결론

1. **전환 검토 결론:** 현재 구축한 커스텀 `OpenCode` 하네스(5종 구독 피크 라우터, 프롬프트 캐시 적중률 93.53%, `bwrap` Worktree 격리, 이종 모델 교차 검수, 2분할 TUI)는 순정 `OpenCode`의 비효율을 이미 대부분 해결한 상태이므로, 주력 하네스를 `Pi`로 전면 교체하는 것은 매몰 비용 대비 순손실입니다.
2. **정량 벤치마크의 교훈:** 순정 `Pi`의 초저비용은 4툴 미니멀 상태에서만 유지되며, 서브에이전트·LSP·다중 도구를 무겁게 얹은 `Oh My Pi`는 비용과 속도가 `OpenCode` 수준으로 회귀합니다. 진짜 해결률을 가른 부품은 하네스 브랜드가 아니라 **`Hashline` 편집기, 영속 PTY, `Script Mode(PTC)`, Root 캐시 고정 `Cascade`/`Critique`** 4가지입니다.
3. **자체 Rust 하네스 방향:** 일상 주력 생산성은 현재 `OpenCode` 체제를 유지하되, 학습과 극한 최적화를 위해 **Rust(`tokio`)로 코어 루프와 4대 핵심 부품을 밑바닥부터 직접 구현**하고 5종 구독은 약관 준수(ToS-compliant) 경로로만 이원화해 연결합니다.

## 문서 인덱스

전체 색인은 [docs/README.md](docs/README.md)에서 관리합니다.

- **아키텍처 & 구현 로드맵**
  - [Rust 4계층 하네스 설계 및 합법 구독 연동 계약](docs/architecture.md)
- **심층 리서치 및 실측 벤치마크 기록 (2026-12-26 – 2026-12-31)**
  - [01. 고민의 배경과 현재 커스텀 OpenCode 하네스 손익 진단](docs/research/01-motivation-and-current-harness.md)
  - [02. 2026 코딩 에이전트 하네스 생태계 및 통제 정량 벤치마크](docs/research/02-ecosystem-and-benchmarks-2026.md)
  - [03. 언어 런타임(TS vs Rust), 5종 구독 약관 경계선 및 agy IPC 분석](docs/research/03-subscription-tos-and-agy-ipc.md)
  - [04. Thin Harness 대수술 전후 4군 통제 벤치마크 및 2트랙 분업 검증 (30회 실측)](docs/research/04-thin-harness-30-run-benchmark.md)
  - [05. 2026 코딩 에이전트 벤치마크 결함 감사 및 실측 포렌식 (`SWE-bench Verified` · `Pro` · `Terminal-Bench`)](docs/research/05-coding-benchmark-flaws-and-audit-2026.md)
  - [06. 701트라이얼 벤치마크 포트폴리오 전수 재감사 — 스펙 확정형 벤치의 중복 기획 세금과 살아남은 하네스 부품](docs/research/06-benchmark-portfolio-re-audit-2026.md)
  - [07. 4단계 후속 실측 캠페인 (`TB-2.0 Hard` 3-Way · `Pro` 미검증 5레포 · `SWE-bench-Live` · `FeatureBench`, 누적 759트라이얼)](docs/research/07-4stage-campaign-results-2026.md)
  - [08. 단일 변인 분해 A/B 실험 사전 등록 계획서 및 신규 벤치마크 로드맵 Top 4](docs/research/08-decomposed-ablation-plan-2026.md)
  - [09. 단일 변인 분해 A/B 캠페인 최종 결산 및 Ultra-Thin 하네스 설계 확정 (누적 946트라이얼)](docs/research/09-decomposed-ablation-results-2026.md)
  - [10. OpenCode (Vanilla · Heavy · Ultra-Thin) vs Pi (Vanilla · pi-lean v1.0–v1.2) 동일 8과제 정면 대조 (누적 986트라이얼)](docs/research/10-opencode-ultrathin-vs-pi-lean-2026.md)
  - [11. 프론티어 체급(GPT-6.2) × pi-lean v1.2–v1.3, Warm /handoff 대 Clean Solo 및 5대 효율화·apply_patch 통일 분해 (누적 1,018트라이얼)](docs/research/11-frontier-pi-lean-and-handoff-2026.md)
  - [12. 3단계·3.5단계 실측: codemode(로컬 on/only & 24툴 멀티-MCP) & 영속 셸 A/B (누적 1,050트라이얼)](docs/research/12-step3-codemode-and-persistent-bash-2026.md)
  - [13. 5단계 실측: Twin-Spec (Complete vs Blank) × (Direct vs /plan) 2×2 팩토리얼 — 자동 /plan 기각 확정 (누적 1,074트라이얼)](docs/research/13-step5-twin-spec-plan-threshold-2026.md)
  - [14. 2026 고난도 외부 벤치 실측: Senior SWE-bench (Py/TS/Go) & SWE-EVO 및 .git 치팅 포렌식 (누적 1,088트라이얼)](docs/research/14-hard-2026-swe-evo-and-senior-swebench.md)
  - [15. 프론티어 최종 대결: 순정 Codex CLI Vanilla vs pi-lean v1.4 및 심층 포렌식 (누적 1,095트라이얼)](docs/research/15-codex-cli-vanilla-vs-pi-lean-2026.md)
  - [16. pi-lean v1.5 포렌식 대수술 및 순정 Codex CLI 재대결 — 단일 하네스 통일 확정 (누적 1,102트라이얼)](docs/research/16-pi-lean-v15-vs-codex-cli-2026.md)
  - [17. exp15 workers=1 교차 원시 명령·시간 분해 감사 — Codex 비동기 unified_exec 오버랩 규명 (누적 1,108트라이얼)](docs/research/17-exp15-interleaved-latency-audit-2026.md)
  - [18. exp16 옵트인 비동기 bash Yield 파이프라이닝 교차 A/B — 전 모델 DROP 및 순수 v1.5 확정 (누적 1,118트라이얼)](docs/research/18-exp16-async-bash-yield-ab-2026.md)
  - [19. exp17 2단계 순차 OFAT 벽시계 단축 검증 — transport: "sse" & 무폴링 Push 비동기 bash 모두 DROP, v1.5 동결 유지 (누적 1,130트라이얼)](docs/research/19-exp17-ofat-sse-and-push-async-bash-2026.md)
  - [20. exp18 자체 Rust 경량 하네스(ah) vs pi-lean v1.5 vs 순정 Codex CLI 4-Way 동시 실측 — 12/12 PASS·pi-lean 전 지표 완승 및 unified_exec 오버랩 보정 분해 (누적 1,142트라이얼)](docs/research/20-exp18-rust-harness-vs-pi-and-codex-2026.md)
  - [21. exp19 고난도 변별 3자 대결 (rust-sync · rust-async-shadow vs 순정 Codex CLI) — 9과제 5/9 동률·PASS 벽시계 무승부·비용 반값으로 Rust ah 최종 졸업 (누적 1,172트라이얼)](docs/research/21-exp19-hard-discriminating-ab-2026.md)
  - [22. exp20 비-OpenAI 2대 네이티브 와이어 실측 (OpenCode Go · Vercel Token Pass 저가 모델 & 거절 폴백) — 25/25 PASS·Vercel 캐시 96.0%·pi-lean 대비 시간 -14.9% (누적 1,197트라이얼)](docs/research/22-exp20-non-openai-wires-and-lowcost-ab-2026.md)
  - [23. exp21 ShadowVerifier 단일 변인 OFAT A/B — 실합류 0/2(0.0%)·이론 상한 0.24%로 기본값 OFF DROP 확정 (누적 1,209트라이얼)](docs/research/23-exp21-shadow-verify-ofat-2026.md)
  - [23b. exp21b Codex unified_exec 오버랩 계측 보정 및 인과 분리 플로어(1.5s)·WAIT_BG 0토큰 배리어 동시 A/B — 단일 에이전트 <15s 조기 분리 한계 증명 및 15.0s 플로어 유지 확정 (누적 1,217트라이얼)](docs/research/23b-exp21b-codex-overlap-correction-and-causal-detach-ab-2026.md)
  - [24. exp22 (P0-2) 풀스택 3계층 불변식 클린룸 v2 (Docker 0 GB) — 12/12 PASS·ah-gpt62 순정 Codex CLI 전 축 완승·ah-flash 16배 저렴 완파 (누적 1,229트라이얼)](docs/research/24-exp22-p02-fullstack-v2-2026.md)
  - [25. exp23 Rust 타깃 워크로드 미니 검증 (FFI·unsafe·클로저 라이프타임) — 9/9 PASS·비용 -23.0%·피크 -56.3% 및 1,238트라이얼 캠페인 최종 졸업](docs/research/25-exp23-rust-target-mini-validation-2026.md)
  - [26. exp24–27 GPT-6.3 Astra (#medium/#high/#xhigh/#max) · prompt.rs 카나리아 KEEP — #max 전 사다리 천장 확증 및 동일 #max에서 ah 비용 -49.8%·피크 -54.8% 완승 (누적 1,264트라이얼)](docs/research/26-exp24-gpt63-astra-rescue-ab-2026.md)
  - [27. exp28 Docker 0 GB 3계층 평가(L1·L2·L3) 구축 및 DeepSeek v4.1 Flash 기준 baekji vs opencode-vanilla 전방위 비교 — L1 k=3 HTTP 429 재시도 결함 적발·복구(pass^3 100%) 및 Hard 3과제 3/3 완승 (누적 1,361트라이얼)](docs/research/27-exp28-l1-l3-and-deepseek-baekji-vs-opencode-2026.md)
  - [28. exp29 DeepSeek 공식 하네스(dsh) vs baekji 정면 대결 (L1·L3·극한 벤치) 및 FeatureBench Lv2 위양성 버그 패치 (누적 1,392트라이얼)](docs/research/28-exp29-extreme-baekji-vs-dsh-2026.md)
  - [29. exp30 3중 치팅 봉쇄(bwrap hosts·Git 프로토콜·Docker 에어갭) 구축 및 청정 극한 7과제 baekji vs 공식 dsh 최종 결산 — PASS 42.9% vs 28.6% · 시간 -21.3% · 비용 -27.8% (누적 1,402트라이얼)](docs/research/29-exp30-anti-cheat-seal-and-clean-baekji-vs-dsh-2026.md)
  - [30. OSS 출시 검증 야간 6단계 캠페인 — 4자 기초 체급·1턴 세금, 공식 Harbor 0.32.0 라이브 3/3 교차검증, GPT-6.2 대칭 대조 및 무편집 Full-Split 77과제(Senior SWE-25·SWE-Live-12·TB-2.0 40) + L1 k=3 (누적 1,612트라이얼)](docs/research/30-oss-launch-fullsplit-and-footprint-campaign-2026.md)
- **극경량 `Pi` 프로토타입 (`prototypes/pi-lean/`)**
  - [`Oppi` I/O · 엄격 스키마 + 내장 `grep` · `$0` `repo_map` · `fatal-lint` · 실시간 `cache %` 배지 무의존성 확장](prototypes/pi-lean/README.md)
- **재사용형 A/B 벤치마크 프레임워크**
  - [다중 데이터셋(SWE-bench · Polyglot · Terminal-Bench) · 부품 분해 `bench/ab.py` 및 원장 (`bench/`)](bench/README.md)

## 최상위 구조

```text
.
├── AGENTS.md          # 저장소 불변식, 문서 소유권, 검증 게이트
├── README.md          # 프로젝트 개요, 결론 요약, 문서 진입점
├── configs/           # 벤치마크용 비시크릿 2계층 YAML 설정 (`harness.yaml`, `profiles.yaml`)
├── bench/             # 현역 벤치마크 진입점 8종, core/ 공용 러너, 11종 adapters/, harbor/, archive/(과거 23종), 원장
├── prototypes/        # 벤치마크 검증 기반 극경량 Pi 확장 기준선(pi-lean v1.5)
└── docs/
    ├── README.md      # 문서 카테고리 인덱스
    ├── architecture.md# Rust 자체 하네스(baekji) 4계층 설계도 및 마일스톤
    └── research/      # 하네스 비교·정량 벤치마크·약관 조사·실측·분해 결산 리포트 31편
```

## 검증 명령

문서 위생 감사, 벤치마크 단위 테스트 및 어댑터 헬스체크를 기본 검증 게이트로 실행합니다. (`baekji` Rust 워크스페이스 검증은 독립 저장소 `baekji`에서 수행합니다.)

```bash
git diff --check
python3 ~/.gemini/config/skills/doc-gardening/scripts/audit_docs.py . --strict
python3 -m unittest discover -s bench/tests -p 'test_*.py'
python3 bench/ab.py doctor
```
