# `pi-lean` v1.5 — 1,095+트라이얼 실증·포렌식 기반 극경량 Pi 하네스

[09-decomposed-ablation-results-2026.md](../../docs/research/09-decomposed-ablation-results-2026.md) 단일 변인 분해 실험(`exp1`–`exp5`), [10-opencode-ultrathin-vs-pi-lean-2026.md](../../docs/research/10-opencode-ultrathin-vs-pi-lean-2026.md)(`v1.0 → v1.2`), [11-frontier-pi-lean-and-handoff-2026.md](../../docs/research/11-frontier-pi-lean-and-handoff-2026.md)(`v1.3 → v1.4`), [15-codex-cli-vanilla-vs-pi-lean-2026.md](../../docs/research/15-codex-cli-vanilla-vs-pi-lean-2026.md) 순정 `Codex CLI` 포렌식(`v1.5`)까지 반영한 **무의존성(`node_modules` 0개) `Pi` 코어 확장 및 프리셋 패키지**입니다.

---

## 1. 실험 1–13 최종 반영 내역 (`ADOPT` vs `DROP`)

| 영역 | 폐기한 기존 장치 (`DROP`) | `pi-lean` v1.5 채택 방식 (`ADOPT` / `KEEP`) | 상시 프롬프트 세금 |
| :--- | :--- | :--- | :---: |
| **스킬 & 스키마** (`exp1`·`exp8`·`exp13`) | 14종 공유 스킬 상시 프롬프트 주입(`+2,508` tok, 시간 `+27.5%`), 미사용 서브에이전트·MCP 스키마, JSON-only `apply_patch` | `stripAutoInjectedSkills`로 `<available_skills>` 자동 노출 제거(TUI `/skill:이름` 100% 유지) + `-builtin:mcp`(멀티 MCP 연동 시에만 `codemode` ON) + **전 모델 기본 4툴(`read`, `bash`, `grep`, `apply_patch`) 단일화** + `GPT-6.2`/`openai-codex`용 **Pi 네이티브 OpenAI Lark Grammar (`constrainedSampling`)** 및 타 모델 자동 JSON 폴백 | **`+0` tok** |
| **편집·매칭 & 구문 체크** (`exp1`·`exp13`) | 스타일·포매터 잔소리가 섞인 구형 `edit-lint`, 2단계 매처 hunk 반려 | [apply-patch.mjs](src/apply-patch.mjs) **4단계 퍼지 매칭**(`exact` → `trimEnd` → `trim` → 유니코드 구두점 정규화 + `@@` 생략 묵시적 hunk 지원) + [fatal-lint.mjs](src/fatal-lint.mjs)(치명 구문·미정의 심볼 오류 시에만 1–4줄 첨부, 정상 시 `0`바이트) | **`+0` tok** |
| **셸 & 로그 보호** (`exp6`·`exp9`·`exp13`) | 영속 셸(`PersistentBashSession`, `+23.2%` 비용·`2.07x` 지연), `stdin` 미종료 `300s` 행 버그 | [bash-runner.mjs](src/bash-runner.mjs): 파괴적 명령 `0ms` 차단 + **`spawn` 직후 `child.stdin.end()` 즉시 EOF**(Oppi `&` 데몬 보호 유지 + `stdin` 대기 행 제거) + 기본 `120s` 포그라운드 타임아웃 + `Pass-Quiet`(`exit=0` 테스트 20줄 압축) + `1/3 Head + 2/3 Tail` 슬라이서 | **`+0` tok** |
| **탐색 & 컨텍스트** (`exp2`·`exp6`·`exp8`·`exp13`) | `explore` 브레이크(`CoP +68%`), `general` 요약 비서(`CoP +119%`), 상시 `Hashline` 세금(`+15–25%`), 자동 `/plan`(`+119%–222%`) | 단일 세션 KV-Cache 직주행 + 병렬 `read`/`grep`·단일 복합 `bash` 탐색 허용 + 기존 public/package 심볼 시그니처 보존·최소 diff 규율 + 탭 구분자·심볼 아웃라인·중복 `Read` 가드 + `$0 <repo_map>` + `.env*` 읽기/쓰기 가드 | **약 `750` tok**<br>*(2턴부터 92.7%+ 캐시 적중)* |
| **체급 라우팅 & 사후 검증** (`exp3`·`exp4`·`exp5`·`exp7`) | `단문 Spec → Flash`, 실패 `Warm /handoff`(`+91.7%`), 정적 LLM `Gate 3`, `stuck-detector` | `opencode-go/deepseek-v4.1-flash`(`high`) 기본 → 한도 시 `Ctrl+P`(`Vercel Flash`), 실패 승격 시 `git checkout` 후 백지 **`GPT-6.2 medium` Solo** 직행 + 푸터 `verify` 배지 + `$0` [post-run-gate.py](bin/post-run-gate.py) | **`+0` tok** |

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
