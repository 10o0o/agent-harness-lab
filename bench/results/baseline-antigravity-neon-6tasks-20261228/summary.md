# Antigravity 네이티브 `Gemini 4 Neon (xhigh)` 단독 6과제 기준선 대조 (2026-12-28)

- **실행 조건:** 이전 대화 맥락이 없는 격리 Antigravity 단독 서브에이전트(`gemini-4-neon-xhigh`, 웹·하위 위임·외부 MCP 전면 차단), 공식 `SWE-bench` Docker 채점기 및 `git_history` 숨김 테스트 채점, `transcript.jsonl` 실토큰을 `price_sheet.json` 공식 `gemini-4-neon`(`$3/$15/$0.15`) 단가로 환산.
- **비교 해석 주의:** Antigravity 단독은 `xhigh` 추론 강도 + Antigravity 내장 런타임 기준이며, OpenCode 하네스는 `GPT-6.3-astra#medium` + `DeepSeek Flash` 기준의 실전 체감 대조입니다.

| 과제 | Antigravity `Neon (xhigh)` 단독 | OpenCode `GPT-6.3#medium` 단독 | 우리 OpenCode `Thin Harness` (최종 기준) |
| :--- | :--- | :--- | :--- |
| **`pytest-dev__pytest-7982`** | `PASS` · \$1.0342 · `315.0s` · 피크 `89.3k` (`25`스텝) | `PASS` · \$0.2177 · `65.6s` · `13.1k` | Track 1 (`thin-flash`): **`PASS` · \$0.0069** (`150배` 저렴) · `29.2s` |
| **`django__django-16819`** | `PASS` · \$6.0075 · `1,471.0s` · 피크 `339.8k` (`67`스텝) | `PASS` · \$0.2147 · `60.0s` · `14.0k` | Track 1 (`thin-flash`): **`PASS` · \$0.0619** (`97배` 저렴) · `537.0s` |
| **`psf__requests-2931`** | `PASS` · \$1.6219 · `471.0s` · 피크 `128.1k` (`26`스텝) | `PASS` · \$0.2055 · `55.0s` · `14.3k` | Track 1 (`thin-flash`): **`PASS` · \$0.0150** (`108배` 저렴) · `205.7s` |
| **`sympy__sympy-19783`** | `PASS` · \$3.0113 · `829.0s` · 피크 `194.6k` (`53`스텝) | `PASS` · \$0.1781 · `52.0s` · `12.0k` | Track 2 (`explore-on` 수정 후): **`PASS` · \$0.5714** (`5.3배` 저렴) · `232.2s` |
| **`large-plugin-dir-packaging`** | `PASS` · \$0.8479 · `227.0s` · 피크 `98.5k` (`21`스텝) | Opus 단독: `PASS` · \$0.5212 · `175.1s` | Track 1 (`thin-flash-default`): **`PASS` · \$0.0108** (`79배` 저렴) · `82.4s` |
| **`matplotlib__matplotlib-14623`** | `PASS` · \$3.8293 · `1,029.0s` · 피크 `246.6k` (`51`스텝) | *(미측정)* | Track 2 (`[0,1]` 실전 기본): **`PASS` · \$0.8439** (`4.5배` 저렴) · `292.2s` |
| **6과제 합계 (`6/6 = 100%`)** | **\$16.3521** · `4,342.0s` (`72.4분`) · `32.57M` tok | — | **\$1.5099** (**`-90.8%`, `10.8배` 절감**) · `1,378.7s` (`23.0분`, **`3.15배` 고속**) |
