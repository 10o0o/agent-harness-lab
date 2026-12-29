# `pi-lean` v1.4 — 1,018트라이얼 실증 기반 극경량 Pi 하네스

[09-decomposed-ablation-results-2026.md](../../docs/research/09-decomposed-ablation-results-2026.md) 단일 변인 분해 실험(`exp1`–`exp5`) 최종 판정, `/grill-me` 5대 합의, [10-opencode-ultrathin-vs-pi-lean-2026.md](../../docs/research/10-opencode-ultrathin-vs-pi-lean-2026.md) 헤드투헤드 포렌식(`v1.0 → v1.2`), [11-frontier-pi-lean-and-handoff-2026.md](../../docs/research/11-frontier-pi-lean-and-handoff-2026.md)(`v1.3 → v1.4`)에 맞춰 확정한 **무의존성(`node_modules` 0개) `Pi` 코어 확장 및 프리셋 패키지**입니다.

---

## 1. 실험 1–8 최종 반영 내역 (`ADOPT` vs `DROP`)

| 영역 | 폐기한 기존 장치 (`DROP`) | `pi-lean` v1.4 채택 방식 (`ADOPT` / `KEEP`) | 상시 프롬프트 세금 |
| :--- | :--- | :--- | :---: |
| **스킬 & 스키마** (`exp1`·`exp8`) | 14종 공유 스킬 상시 프롬프트 주입(`+2,508` tok, 시간 `+27.5%`), 미사용 서브에이전트·MCP 스키마, `edit`+`write` 5툴 분산 | `stripAutoInjectedSkills`로 시스템 프롬프트 `<available_skills>` 자동 노출 제거(TUI `/skill:이름` 수동 호출 100% 유지) + `-builtin:mcp` + **전 모델 기본 4툴(`read`, `bash`, `grep`, `apply_patch`) 단일화**(로컬 소형 모델용 `enableHashlineRead: true` 시 `edit`+`write` 자동 폴백) | **`+0` tok** |
| **편집 구문 체크** (`exp1`) | 스타일·포매터 잔소리가 섞인 구형 `edit-lint` | [fatal-lint.mjs](src/fatal-lint.mjs): 치명 구문·미정의 심볼(`ruff E9,F821,F822,F823`, `bash -n`, `node --check`)만 검사해 **오류 시에만 스니펫 하단 1–4줄 첨부**(정상 시 `0`바이트) | **`+0` tok** |
| **탐색 & 로그 보호** (`exp2`·`exp6`·`exp8`) | `explore` 강제 브레이크(`CoP +68%`), `general` 테스트 요약 비서(`CoP +119%`, 회귀), `hint.mjs`, 상시 `Hashline` 열람 세금(`+15–25%`), 무거운 `tree-sitter` WASM 의존성 | 단일 세션 KV-Cache 직주행 + 내장 `grep` + `Read` 탭 구분자(`42\t`)·대형 파일 절단 심볼 아웃라인·미수정 중복 `Read` 가드(`-13.6%` 비용, `-61.9%` 시간) + `Pass-Quiet`(`exit=0` 테스트 20줄 압축) + 다중 파일 원자적 **`apply_patch`**(`-16.2%`–`-22.8%` 피크 컨텍스트, 중앙 비용 `$0.0096`) + `.env*` 읽기/쓰기 가드 | **약 `730` tok**<br>*(2턴부터 92.7% 캐시 적중)* |
| **체급 라우팅** (`exp3`·`exp7`) | `단문 Spec → Flash` 분업 (`83.3% → 16.7%` 급락), 실패 세션 `Warm /handoff` (`+91.7%` 앵커 오염), `GPT-6.2 high` (`+26%` 비용) | `opencode-go/deepseek-v4.1-flash`(`high`) 기본 고정 → 한도 시 `Ctrl+P`(`Vercel Flash`), 실패 승격 시 `git checkout` 후 백지 **`GPT-6.2 medium` Solo** 직행(`/handoff`는 성공 완료 단계 이관 전용) | **`+0` tok** |
| **사후 검증 & 루프** (`exp4`·`exp5`) | 무실행 정적 LLM `Gate 3` diff 심판(`Recall 0.0%`) 및 사문화된 `stuck-detector`(`0/5` 발동) | 추가 LLM 턴 없이 하단 푸터에 미검증 편집 상태(**`verify: pending` / `verify: ok`**)만 표시 + 헤드리스용 `$0` [post-run-gate.py](bin/post-run-gate.py) | **`+0` tok** |
| **공식 `0ms` 확장** | 매 턴 `git stash` I/O가 드는 무거운 훅 배제 | 공식 `/handoff`(성공 단계 이관), `/plan`(모호한 백지 기획 수동 토글), `!vim` 대화형 셸, WSL 완료 토스트 알림 + `.env*`/`.git/`/`node_modules/` 쓰기 원천 차단 내장 | **`+0` tok** |

---

## 2. 디렉터리 구조

```text
prototypes/pi-lean/
├── index.ts                      # Pi 확장 진입점
├── configs/
│   ├── pi-lean.json              # 엄격 스키마 검증(미지 키 금지) 런타임 설정
│   ├── settings.template.json    # ~/.pi/agent/settings.json 3구독 + 4툴 apply_patch + 0ms 공식 확장 프리셋
│   └── models.template.json      # 로컬 PolyStrata Qwen4 연동용 선택 템플릿
├── bin/
│   ├── pi-lean-bwrap.sh          # Linux bubblewrap 샌드박스(.env* 마스킹) 실행 래퍼
│   └── post-run-gate.py          # 헤드리스 러너용 $0 결정론 사후 위생 판정기
├── src/
│   ├── config.mjs                # 설정 스키마 검증기
│   ├── cache-meter.mjs           # 실시간 KV-Cache 적중률(%) 푸터 계측기
│   ├── fatal-lint.mjs            # +0 토큰 치명 구문·미정의 심볼 검사기
│   ├── output-slicer.mjs         # \r 노이즈 제거 및 1/3 Head + 2/3 Tail 슬라이서
│   ├── apply-patch.mjs           # 전 모델 단일화 다중 파일 원자적 apply_patch (+ .env* 보호 · fatal-lint)
│   ├── bash-runner.mjs           # 파괴적 명령 가드 + Pass-Quiet(exit=0 압축) + 포그라운드 타임아웃 + 0ms 종료
│   ├── persistent-bash.mjs       # 선택적 영속 bash 세션(cd/export/venv 유지, 실험 3B 검증용 opt-in)
│   ├── file-tools.mjs            # .env* 읽기/쓰기 보호 + 탭 구분자·50KB 바이트 캡 read / write / edit (+ Hashline 폴백)
│   ├── read-intelligence.mjs     # 무의존성 대형 파일 절단 심볼 아웃라인 + 바이너리·이미지 멀티모달 감지기
│   ├── repo-map.mjs              # KV-Cache 고정 $0 repo_map 및 선택적 1회 scout
│   └── extension.mjs             # Pi ExtensionAPI 등록 코어
└── tests/
    └── pi-lean.test.mjs          # Node 22 내장 단위 테스트 스위트
```

---

## 3. 설치 반영 및 검증 명령

```bash
# 1. 전역 프리셋 및 전역 실행 링크 반영
cp ~/workspace/projects/agent-harness-lab/prototypes/pi-lean/configs/settings.template.json ~/.pi/agent/settings.json
ln -sf ~/workspace/projects/agent-harness-lab/prototypes/pi-lean/bin/pi-lean-bwrap.sh ~/.local/bin/pi-lean

# 2. 로컬 단위 테스트 실행
node --test prototypes/pi-lean/tests/pi-lean.test.mjs
```
