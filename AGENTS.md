# AGENTS.md

## Purpose

- 이 저장소는 코딩 에이전트 하네스(`OpenCode`, `Pi`, `Copilot Fusion`, `Factory Droid`, `Codex CLI` 등) 비교·정량 벤치마크 조사 기록과, `Cargo.toml` 5크레이트 워크스페이스로 구현한 **초경량 멀티-프로바이더 Rust 코딩 에이전트 `baekji` (v1.0.0, 구 코드명 `ah`)** 를 관리합니다.

## Hard Invariants

- **언어 및 표기:** 모든 설명 문서는 한국어로 간결하게 작성하며, 산문에서 bare ASCII `~`를 사용하지 않습니다(범위는 `–`, 근사치는 `약`, 홈 경로는 백틱 `` `~/...` `` 사용).
- **약관 및 인증 준수 (Sanctioned Paths Only):** 소비자 구독 OAuth Client ID 도용·스푸핑·토큰 파일 임의 추출·비인가 프록시 우회를 절대 구현하거나 문서에서 권장하지 않습니다. 공식 허용된 인증 경로(표준 API Key, 공식 허용 PKCE OAuth, 공식 CLI/SDK의 문서화된 IPC/ACP 인터페이스)만 사용합니다.
- **시크릿 보호:** `.env*`, API 키, OAuth 토큰, 로컬 인증 경로의 실제 값은 코드·문서·로그·테스트 어디에도 기록하지 않습니다.

## Doc Ownership

- `README.md`: 프로젝트 목적(고민의 출발점 요약), 핵심 결론, 문서 인덱스, 최상위 구조, 검증 명령만 유지합니다.
- `docs/README.md`: `docs/` 하위 문서의 카테고리별 1줄 색인만 유지합니다.
- `docs/architecture.md`: 직접 구현할 Rust 4계층 에이전트 하네스 구조, 모듈 경계, 5종 구독 합법 연동 계약, 마일스톤을 관리합니다.
- `docs/research/`: 하네스 전환 검토 동기, 2026년 정량 벤치마크 조사, 약관 경계선 및 30회 클린룸 통제 실측 분석 기록을 보관합니다.
- `bench/`: 재사용형 다중 데이터셋·부품 분해 A/B 벤치마크 프레임워크(`ab.py`, `core/`, `adapters/`, `experiments/`, `profiles.json`, `price_sheet.json`), 단위 테스트 및 실측 결과 원장을 보관합니다.

## Verification

- Fast Check (Rust 단위 테스트·문서 무결성 감사·벤치 단위 테스트):
  `cargo test --workspace && python3 ~/.gemini/config/skills/doc-gardening/scripts/audit_docs.py . --strict && python3 -m unittest discover -s bench/tests -p 'test_*.py'`
- Full Check:
  `git diff --check && cargo fmt --all -- --check && cargo clippy --workspace --all-targets -- -D warnings && cargo test --workspace && python3 ~/.gemini/config/skills/doc-gardening/scripts/audit_docs.py . --strict && python3 -m unittest discover -s bench/tests -p 'test_*.py' && python3 bench/ab.py doctor`
