# AGENTS.md

## Purpose

- 이 저장소는 코딩 에이전트 하네스(`OpenCode`, `Pi`, `Codex CLI`, `dsh`, `baekji` 등) 비교·정량 벤치마크 프레임워크(`bench/`), 36편 리서치 기록(`docs/research/`), 동결된 극경량 `Pi` 기준선(`prototypes/pi-lean/`)을 관리합니다.
- 제품 구현체인 초경량 Rust 코딩 에이전트 **`baekji` (구 코드명 `ah`)** 는 독립 저장소(`../baekji`, `10o0o/baekji`)로 분리되어 관리됩니다.

## Hard Invariants

- **언어 및 표기:** 최상위 OSS 쇼케이스 문서(`README.md`, `BENCHMARKS.md`, `METHODOLOGY.md`, `CONTRIBUTING.md`, `docs/templates/`, `bench/results/README.md`)는 **영문**으로 유지하고, 한국어 미러(`README.ko.md`) 및 1차 연구 아카이브(`docs/research/`)와 아키텍처(`docs/architecture.md`)는 **한국어**로 간결하게 관리합니다. 공개 문서와 차트 이미지 문구를 작성하거나 검수할 때는 로컬 스타일 가이드(`.oss-style.md`)를 따릅니다. 산문에서 bare ASCII `~`를 사용하지 않습니다(범위는 `–`, 근사치는 `약`/`approx.`, 홈 경로는 백틱 `` `~/...` `` 사용).
- **약관 및 인증 준수 (Sanctioned Paths Only):** 소비자 구독 OAuth Client ID 도용·스푸핑·토큰 파일 임의 추출·비인가 프록시 우회를 절대 구현하거나 문서에서 권장하지 않습니다. 공식 허용된 인증 경로(표준 API Key, 공식 허용 PKCE OAuth, 공식 CLI/SDK의 문서화된 IPC/ACP 인터페이스)만 사용합니다.
- **시크릿 보호:** `.env*`, API 키, OAuth 토큰, 로컬 인증 경로의 실제 값은 코드·문서·로그·테스트 어디에도 기록하지 않습니다.

## Doc Ownership

- `README.md` / `README.ko.md`: 프로젝트 개요, 최신 핵심 결론, 헤드라인 요약표, 5분 재현 가이드, 저장소 지도, 검증 명령만 유지합니다.
- `BENCHMARKS.md`: 표준 Eval Card 규격 통합 성적표, 차트, 단일 변인 판정표, 정직한 한계 및 실패 포렌식을 관리합니다.
- `METHODOLOGY.md`: 호스트/컨테이너 클린룸 분리, 3중 치팅 봉쇄, L1/L2/L3 스택, 통계·과금 규약 및 타당성 위협을 관리합니다.
- `CONTRIBUTING.md`: 신규 하네스·어댑터·벤치마크 결과 PR 제출 규약과 필수 템플릿 절차를 관리합니다.
- `docs/README.md`: `docs/` 하위 문서(아키텍처, 템플릿 2종, 36편 리서치 5-Phase 카탈로그) 색인을 유지합니다.
- `docs/templates/`: 신규 실험 설계서(`EXPERIMENT_BRIEF.md`)와 결과 보고서(`BENCHMARK_REPORT.md`) 표준 템플릿을 보관합니다.
- `docs/architecture.md`: 직접 구현할 Rust 4계층 에이전트 하네스 구조, 모듈 경계, 5종 구독 합법 연동 계약, 마일스톤을 관리합니다.
- `docs/research/`: 하네스 전환 검토 동기부터 공식 Harbor 0.32.0 TB-2.1 Full-89·Hard-30 GPT-6.2 검증, 웹 검색·컨텍스트 압축 설계, TB-4.1 Canary-10 Astra 프리뷰까지 36편의 한국어 1차 리서치 기록을 원본 보존합니다.
- `bench/`: 재사용형 다중 데이터셋·부품 분해 A/B 벤치마크 프레임워크(`ab.py`, `core/`, `adapters/`, `experiments/`, `harbor/`, `results/README.md`), 단위 테스트 및 실측 결과 원장을 보관합니다.

## Verification

- Fast Check (벤치 단위 테스트; 로컬에 `doc-gardening` 스킬이 설치된 유지보수 환경에서는 문서 위생 감사 병행):
  `python3 -m unittest discover -s bench/tests -p 'test_*.py'`
  *(로컬 선택 점검: `python3 ~/.gemini/config/skills/doc-gardening/scripts/audit_docs.py . --strict`)*
- Full Check:
  `git diff --check && python3 -m unittest discover -s bench/tests -p 'test_*.py' && python3 bench/ab.py doctor`
  *(로컬 선택 점검 포함 시 `audit_docs.py . --strict` 함께 실행)*
