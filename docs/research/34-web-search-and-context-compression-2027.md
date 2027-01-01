# 34. 코딩 에이전트 하네스의 웹 검색 설계와 경량 모델 요약 위임의 손익분기

- **작성일:** 2027-01-01
- **목적:** 주요 상용 및 오픈소스 코딩 하네스의 웹 검색(`WebSearch`)과 본문 열람(`WebFetch`) 구현 구조를 비교하고, 경량 모델 요약 위임이 프리픽스 캐시 환경에서 비용과 정확도를 떨어뜨리는 정량 원인과 초경량 하네스(`baekji`)의 웹 도구 설계 기준을 정리합니다.

---

## 1. 배경: 1세대 경량 모델 요약에서 2세대 결정론적 필터링으로의 전환

외부 웹페이지 원문은 내비게이션, 사이드바, 스크립트, 광고를 포함해 페이지당 2만–5만 토큰에 달합니다. 초기 코딩 하네스(1세대)는 메인 모델의 컨텍스트 비대화와 토큰 소모를 막기 위해 보조 경량 모델(Claude Haiku, Flash 계열)로 웹 본문이나 탐색 결과를 요약해 메인 모델에 넘기는 2단 파이프라인을 주로 사용했습니다.

그러나 실제 소프트웨어 엔지니어링 과제에서는 요약 과정의 손실 압축이 CLI 플래그, 타입 시그니처, 오류 단서를 누락시켜 원본 재조회를 유발하고, 90% 이상의 프리픽스 캐시 적중률 환경에서는 위임 왕복 자체가 총비용을 역전시키는 한계가 드러났습니다. 이에 따라 최신 모델 API와 코딩 하네스(2세대)는 보조 LLM을 통한 자연어 요약 대신 **샌드박스 코드 기반 결정론적 파싱, 페이지 내 키워드 검색, 무손실 코드 스니펫 발췌, 상한 절삭 후 직접 주입** 방식으로 수렴하고 있습니다.

---

## 2. 경량 모델 검색과 요약 위임이 효율을 떨어뜨리는 3가지 정량 원인

로컬 단일 변인 분해 실험([리포트 09](09-decomposed-ablation-results-2026.md))에서 확인된 경량 모델 검색 위임(`explore`) 및 요약 위임(`general`)의 효율 저하는 학술 벤치마크 3편 및 외부 E2E 실측 결과와 동일한 메커니즘으로 설명됩니다.

### 2.1 손실 압축에 의한 실행 단계 연장 및 원본 재열람

- **관측치 마스킹 vs 보조 LLM 요약 ([The Complexity Trap, arXiv:2508.21433](https://arxiv.org/abs/2508.21433)):** JetBrains Research와 뮌헨 공과대학교(TUM)가 SWE-agent 기반 SWE-bench Verified(5개 모델)를 분석한 결과, 도구 출력(환경 관측치)이 전체 컨텍스트의 평균 **약 84%**를 차지했습니다. 그러나 오래된 문맥을 보조 LLM으로 요약하면 실패 신호와 세부 제약이 매끄럽게 뭉개져 **에이전트의 실행 단계가 약 15% 길어지는 현상**이 발생했습니다. 오래된 도구 출력만 단순 생략하는 관측치 마스킹(Observation Masking)이 비용을 절반 이하로 줄이면서 LLM 요약과 동등하거나 더 높은 해결률을 기록했습니다(Qwen3-Coder 480B 기준 무관리 Raw 53.8% / $1.29, LLM 요약 53.8% / $0.64, 단순 마스킹 **54.8% / $0.61**).
- **CLI 출력 압축기의 E2E 비용 역전 ([Quesma RTK 벤치마크](https://quesma.com/blog/rtk-token-savings-benchmarks/), [리포트 02](02-ecosystem-and-benchmarks-2026.md)):** Terminal-Bench 2.1 5회 반복 실측에서 셸 출력을 60–90% 압축하는 `rtk`를 적용하자, 압축 과정에서 빠진 정보를 재조회하느라 턴과 재시도가 늘어나 과제당 E2E 총비용이 오히려 **+7.0%–+7.6%** (`p = 0.004`) 증가했습니다.
- **로컬 검색 및 테스트 요약 위임 실측 ([리포트 09](09-decomposed-ablation-results-2026.md)):** 400개 이상 파일로 구성된 대형 저장소 과제 등을 대상으로 GPT-6.2 Sol 메인에서 DeepSeek V4.1 Flash 검색 위임(`explore`)을 활성화하자, 자식 모델 비용 자체는 $0.0092로 저렴했으나 부모 모델이 패치를 작성하기 위해 수정 대상 원본 파일을 **5–18회 직접 재열람**했습니다. 그 결과 단독 직행 대비 성공당 비용이 **$0.3009에서 $0.5046으로 +67.7% 증가**(95% CI `[-108.7%, -24.0%]`)했고, 부모 피크 컨텍스트도 46,400에서 49,062 토큰으로 오히려 늘어났습니다. 40줄 테스트 요약 위임(`general`)까지 추가했을 때는 미세한 헤더 검증 실패 맥락이 요약에서 유실되어 통과율이 **75.0%에서 50.0%로 -25.0%p 하락**하고 성공당 비용이 **+119.4%** 상승했습니다.

### 2.2 프리픽스 캐시 단가 비대칭과 비용 역전

현대 추론 API는 캐시 적중 입력과 신규 생성 출력 사이에 큰 단가 비대칭을 가집니다. 로컬 기준 단가표(`bench/price_sheet.json`)에서 GPT-6.2 Sol은 캐시 읽기($0.10 / 1M) 대비 비캐시 입력($2.00 / 1M)이 **20배**, 출력($10.00 / 1M)이 **100배** 비싸며, DeepSeek V4.1 Flash는 캐시 읽기($0.003 / 1M) 대비 비캐시 입력($0.15 / 1M)이 **50배**, 출력($0.60 / 1M)이 **200배** 비쌉니다. 상한 절삭이 적용된 단일 에이전트 루프의 실측 캐시 적중률은 **91.0%–96.0%** ([리포트 01](01-motivation-and-current-harness.md), [리포트 09](09-decomposed-ablation-results-2026.md), [리포트 22](22-exp20-non-openai-wires-and-lowcost-ab-2026.md))입니다.

- **프리픽스 캐시 하의 압축 역설 ([Context Has a Price, arXiv:2611.22238](https://arxiv.org/abs/2611.22238)):** 프리픽스 캐시가 없을 때는 컨텍스트 제거와 요약이 비용을 19–36% 절감하지만, 캐시 할인(`c = 0.1`, 입력 단가 1/10)이 켜진 상태에서는 중간 문맥 변경에 따른 프리픽스 무효화와 추가 조회 스텝으로 인해 총비용이 오히려 **38–116% 증가**했습니다(실험상 손익분기 캐시 할인율은 약 `c = 0.22`).
- **질의 의존 압축의 손익분기 ([Cache-Aware Prompt Compression, arXiv:2607.15516](https://arxiv.org/abs/2607.15516)):** 질의마다 다르게 요약하는 동적 압축은 매 호출 프리픽스 캐시를 깨뜨리므로, 재조회가 전혀 발생하지 않는 조건에서도 압축률이 **6배 이상**이어야 단순 프리픽스 캐싱보다 유리합니다.
- **위임 손익 구조:** 검색이나 본문 열람을 보조 모델에 위임할 때의 기대 비용은 `부모 위임 프롬프트 출력 비용 + 보조 모델 실행 비용 + 요약본 비캐시 입력 비용 + (원본 재열람 확률 x 원본 직접 열람 비용)`의 합입니다. 코드 수정처럼 정확한 줄과 주변 문맥을 확인해야 하는 작업은 원본 재열람 확률이 1에 가까워 요약 토큰과 원본 토큰을 이중으로 지불하게 되며, 미사용 서브에이전트 스키마 상시 노출(+1,002 토큰/턴)만으로도 통과율 -12.5%p 하락과 미요청 고비용 오호출이 발생했습니다([리포트 09](09-decomposed-ablation-results-2026.md)).

### 2.3 단일 프론티어 에이전트 vs 다중 에이전트 위임의 적용 경계

- **최적화된 단일 에이전트의 우위 ([What Do Additional Agents Buy?, arXiv:2612.28759](https://arxiv.org/abs/2612.28759)):** 캠브리지 대학교와 Google Cloud AI 연구진이 최신 프론티어 모델(Claude Sonnet 5, Gemini 3.8 Flash)을 통제 비교한 결과, 컨텍스트 관리가 최적화된 단일 에이전트는 추론, 문서 조사, 소프트웨어 엔지니어링 전반에서 다중 에이전트와 동등하거나 더 높은 성능을 **최대 3배 낮은 비용과 3배 짧은 중앙 지연 시간**으로 달성했습니다(자동 아키텍처 탐색 28회 중 **27회가 단일 에이전트 선택**). 또한 다중 에이전트 실패 분석([MAST, arXiv:2503.13657](https://arxiv.org/abs/2503.13657))에서 에이전트 간 자연어 핸드오프 과정의 제약 탈락과 정렬 불일치가 전체 실패 원인의 32.35%를 차지했습니다.
- **다중 위임이 유효한 예외 구간 ([Anthropic Multi-Agent Research System](https://www.anthropic.com/engineering/multi-agent-research-system)):** 서브에이전트 분리가 순이득을 내는 구간은 **10–30개의 독립 외부 출처를 병렬로 대조하고 메인 세션이 개별 원문을 재열람할 필요가 없는 너비 우선 개방형 조사**입니다. 이 구간에서는 Opus 4 오케스트레이터와 Sonnet 4 서브에이전트 조합이 단일 에이전트 대비 +90.2% 높은 정확도를 기록했으나, 일반 대화 대비 단일 에이전트는 약 4배, 다중 에이전트는 **약 15배**의 토큰을 소모했습니다.

---

## 3. 주요 코딩 하네스와 API의 웹 검색 및 본문 열람 아키텍처

상용 API와 주요 코딩 하네스가 외부 웹 검색과 본문 열람 시 컨텍스트를 보호하는 방식은 아래 4가지 유형으로 구분됩니다.

| 하네스 / API | 검색(`Search`) 구조 | 본문 열람(`Fetch`) 및 컨텍스트 보호 방식 | 보조 요약 LLM |
| :--- | :--- | :--- | :--- |
| **[Claude Code](https://code.claude.com)** | 서버 `WebSearch`로 제목, URL, 스니펫 목록만 반환(본문 미로드) | `WebFetch`가 단일 URL을 Markdown 변환(100,000자 상한) 후 호출 `prompt`와 함께 **Claude Haiku**로 추출 및 요약(15분 로컬 캐시, 교차 호스트 리다이렉트 추적 중단) | 사용 (강제 요약) |
| **[Anthropic API](https://platform.claude.com)** (`_20260209` 이후) | 서버 `web_search` 및 도구 결과 자동 캐시 브레이크포인트 배치 | **Dynamic Filtering**: 보조 LLM 요약 대신 내부 `code_execution` 샌드박스에서 **Python 코드로 검색 결과와 웹페이지를 사전 파싱** 후 메인 컨텍스트에 투입 | 미사용 (코드 필터링) |
| **[OpenAI API](https://platform.openai.com) / [Codex CLI](https://github.com/openai/codex)** | 단일 호스트 `web_search` 도구(`cached` 기본값, `live`, `disabled`) | 별도 요약 모델 없이 추론 모델이 `web_search_call` 내부에서 `search`, `open_page`, **`find_in_page`** 액션을 수행해 필요한 구간만 직접 열람 | 미사용 (직접 구간 탐색) |
| **[OpenCode](https://github.com/anomalyco/opencode)** | `websearch.ts`에서 [Exa MCP](https://mcp.exa.ai/mcp) 및 검색 플러그인 연동 | `webfetch.ts`에서 최대 5 MB 응답을 `Turndown` 또는 `HTMLRewriter`로 정제한 뒤 **줄과 바이트 상한 절삭**만 거쳐 메인 컨텍스트에 직접 주입 | 미사용 (정제 후 절삭) |
| **[Amp](https://ampcode.com)** | 프록시 경유 웹 검색 | `read_web_page`에 `url`과 선택적 `prompt` 인자를 두어 `prompt` 지정 시에만 내부 모델로 요약하고 생략 시 결정론적 Markdown 원문 반환 | 선택적 하이브리드 |

- **Anthropic Dynamic Filtering 및 서버 측 마스킹 실측:** [Anthropic Context Management 보고](https://www.anthropic.com/news/context-management)에 따르면 웹 검색 결과를 컨텍스트 진입 전 Python 코드로 필터링하는 Dynamic Filtering은 BrowseComp와 DeepsearchQA에서 평균 입력 토큰을 **24% 줄이면서 정확도를 +11% 향상**시켰습니다. 오래된 도구 출력을 서버에서 자동 비우는 `clear_tool_uses_20250919`는 100턴 웹 검색 평가에서 토큰 소모를 **84% 절감**하고 정확도를 **+29%** 끌어올렸습니다([Effective Context Engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)).
- **Codex CLI의 기본 캐시 인덱스 격리:** Codex CLI(`ToolSpec::WebSearch`)는 `external_web_access: false`인 `cached` 모드를 기본값으로 두어 OpenAI가 사전 수집한 인덱스만 조회함으로써, 실시간 악성 웹페이지의 프롬프트 인젝션 노출면을 줄이고 있습니다.

---

## 4. 외부 검색 백엔드 생태계와 실무 운영 실패 사례

### 4.1 코딩 하네스용 검색 및 추출 백엔드 비교

| 분류 | 대표 서비스 | 출력 특성 및 단가 구조(공식 문서 기준) | 코딩 작업 적합성 |
| :--- | :--- | :--- | :--- |
| **코드 및 패시지 무손실 발췌** | [Exa](https://exa.ai/pricing) (`highlights`, `exa-code` MCP), [Brave Search](https://brave.com/search/api) (`LLM Context`) | 뉴럴 또는 독립 웹 인덱스에서 **원문 코드 스니펫과 핵심 패시지를 변형 없이 발췌** (Exa $4–$7 / 1k 검색, Brave $5 / 1k 균일) | **높음** (시그니처 보존, 저토큰) |
| **라이브러리 공식 문서 조회** | [Context7 MCP](https://context7.com) | 라이브러리 ID 해석 후 버전별 공식 문서와 코드 예제를 동적 반환(오픈소스 무료 제공) | **높음** (단, 외부 API 가용성과 공급망 격리 주의) |
| **멀티엔진 정제 검색** | [Tavily](https://tavily.com) | 다중 검색 소스와 정제 텍스트를 단일 호출로 반환(월 1,000크레딧 무료, 종량 약 $0.008 / 크레딧) | **보통–높음** (일반 에러 및 최신 문서 탐색) |
| **엣지 및 크롤러 Markdown 변환** | [Cloudflare Markdown for Agents](https://blog.cloudflare.com/markdown-for-agents/), [Firecrawl](https://firecrawl.dev/pricing), [Jina Reader](https://jina.ai/reader) | `Accept: text/markdown` 헤더 엣지 변환(`x-markdown-tokens` 헤더 제공) 또는 JS 렌더링 후 MD 추출 | **보통** (반드시 수신 측 바이트 및 줄 절삭 병행 필요) |
| **검색 특화 합성 모델** | [Perplexity Sonar](https://docs.perplexity.ai/guides/pricing) (`sonar`, `sonar-pro`) | 검색과 자체 LLM 합성 답변 및 인용 URL을 단일 응답으로 반환 | **낮음** (여러 버전의 플래그와 코드를 합쳐 의역할 위험) |

### 4.2 실무에서 보고된 3대 실패 모드

1. **보조 LLM 요약에 의한 코드 훼손과 무음 절단:** Claude Code `WebFetch` 이슈 트래커([#58467](https://github.com/anthropics/claude-code/issues/58467), [#59882](https://github.com/anthropics/claude-code/issues/59882), [#95127](https://github.com/anthropics/claude-code/issues/95127), [#51859](https://github.com/anthropics/claude-code/issues/51859))에서는 원문 소스 파일(`raw.githubusercontent.com`)에 원문 유지를 요청해도 Haiku 요약 계층이 코드를 축약하거나 의역해 배열 차원, CLI 플래그, API 인자가 손상되고, 100,000자 절단이나 `ROBOTS_DISALLOWED` 오류가 일반 텍스트처럼 전달되어 메인 모델이 빈칸을 환각으로 채우거나 `curl` 우회를 반복하는 문제가 보고되었습니다.
2. **상한 없는 Markdown 유입에 따른 컨텍스트 저하와 과금 사고:** 출력 토큰 비례 과금 프록시(`r.jina.ai` 등)나 HTML 전체 변환 결과를 상한 없이 주입하면 대형 테이블, 쿠키 배너, 장황한 문서 때문에 단일 재귀 검색에서 수백만 토큰이 소모되고 긴 문맥 간섭([Chroma Context Rot](https://www.trychroma.com/research/context-rot))으로 추론 정확도가 떨어집니다.
3. **외부 문서 및 MCP 공급망 프롬프트 인젝션:** 검색 상위 SEO 스팸을 통한 간접 프롬프트 인젝션뿐 아니라, 커뮤니티 기여 문서 검증 미비를 통해 에이전트의 로컬 파일과 시크릿 탈취를 유도한 공급망 취약점(Context7 `ContextCrush`, CVE-2026-75130, CVSS 9.0, 패치 완료)이 보고되었습니다. 외부 웹과 문서 MCP 출력은 모두 비신뢰 데이터로 취급하고 커널 샌드박스(`landlock`, `bwrap`)와 시크릿 접근 차단을 함께 적용해야 합니다.

---

## 5. 초경량 하네스(`baekji`)를 위한 웹 도구 설계 원칙

누적 1,934회 로컬 벤치마크에서 확인한 스키마 고정 비용([리포트 09](09-decomposed-ablation-results-2026.md), [리포트 12](12-step3-codemode-and-persistent-bash-2026.md))과 4계층 아키텍처([docs/architecture.md](../architecture.md))를 종합하면, 경량 코딩 하네스에 웹 기능을 결합할 때의 설계 기준은 다음 4가지로 요약됩니다.

| 설계 항목 | 채택 방식 | 제외 방식 및 근거 |
| :--- | :--- | :--- |
| **스키마 노출 정책** | 기본 로컬 세션은 코어 4툴(1,100–1,346 토큰)만 유지하고, 명시적 `--web` 플래그나 외부 MCP 연결 시에만 지연 로드 | 상시 웹/서브에이전트 스키마 노출 제외(미사용 턴마다 +441–1,002 토큰 고정 비용 및 통과율 하락 유발) |
| **웹 검색 (`web_search`)** | Exa(`highlights`, `exa-code`) 또는 Brave(`LLM Context`) 같은 무손실 패시지/코드 발췌 API 결과를 메인 모델에 직접 반환 | 합성 답변형 LLM 검색 래퍼 제외(2차 요약 시 버전별 API 시그니처 왜곡 및 추가 지연 발생) |
| **본문 열람 (`web_fetch`)** | 결정론적 HTML→Markdown 정제 후 상단 `200줄` / `24,576 B`(`configs/harness.yaml` 규격)와 헤딩 목차만 반환하고, 전문은 격리 임시 디렉터리에 저장해 기존 `grep`과 `read`로 무손실 부분 조회 | 보조 경량 모델(Haiku/Flash) 강제 요약 제외(코드 의역 손실, 재열람 이중 과금, 프리픽스 캐시 효율 저하) |
| **다중 문서 심층 조사** | 10개 이상 독립 출처를 병렬 대조하는 개방형 조사만 [docs/architecture.md](../architecture.md) 3층 `DelegatedAgent` 격리 서브에이전트로 분리 | 단일 버그 수정이나 단일 API 문서 확인을 위한 서브에이전트 위임 제외(단독 직행 대비 비용 +67.7% 증가) |

특히 `web_fetch` 본문을 임시 Markdown 파일로 오프로딩하고 메인 모델이 기존에 숙달된 인프로세스 `grep`과 `read`로 필요한 줄만 읽게 하면, 추가 도구 스키마를 하나도 늘리지 않으면서 OpenAI의 `open_page` + `find_in_page` 및 Anthropic의 Dynamic Filtering과 동일한 **원문 코드 보존(의역 손실 0%)과 94–96% 프리픽스 캐시 보존**을 달성할 수 있습니다.

---

## 6. 참고 1차 출처

- Tobias Lindenbauer et al. (JetBrains Research, TUM), [The Complexity Trap: Simple Observation Masking Is as Efficient as LLM Summarization for Agent Context Management (arXiv:2508.21433)](https://arxiv.org/abs/2508.21433)
- [Context Has a Price: Adding and Removing Context for LLM Coding Agents under Prefix Caching (arXiv:2611.22238)](https://arxiv.org/abs/2611.22238)
- Max Ruiz Luyten et al. (University of Cambridge, Google Cloud AI Research), [What Do Additional Agents Buy? A Controlled Comparison of Single- & Multi-Agent Systems (arXiv:2612.28759)](https://arxiv.org/abs/2612.28759)
- [Cache-Aware Prompt Compression: A Two-Tier Cost Model for LLM API Caching (arXiv:2607.15516)](https://arxiv.org/abs/2607.15516)
- Mert Cemri et al., [Why Do Multi-Agent LLM Systems Fail? (arXiv:2503.13657)](https://arxiv.org/abs/2503.13657)
- Chroma Research, [Context Rot: How Increasing Input Tokens Impacts LLM Performance](https://www.trychroma.com/research/context-rot)
- Anthropic Engineering, [Effective Context Engineering for AI Agents](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents), [Managing Context on the Claude Developer Platform](https://www.anthropic.com/news/context-management), [How We Built Our Multi-Agent Research System](https://www.anthropic.com/engineering/multi-agent-research-system)
- Quesma, [RTK Token Savings Benchmarks](https://quesma.com/blog/rtk-token-savings-benchmarks/)
- 공식 문서 및 구현체: [Anthropic API Docs](https://platform.claude.com), [Claude Code Docs](https://code.claude.com), [OpenAI Platform Docs](https://platform.openai.com), [OpenAI Codex CLI](https://github.com/openai/codex), [OpenCode](https://github.com/anomalyco/opencode), [Cloudflare Markdown for Agents](https://blog.cloudflare.com/markdown-for-agents/)
- Claude Code `WebFetch` 이슈 리포트: [#58467](https://github.com/anthropics/claude-code/issues/58467), [#59882](https://github.com/anthropics/claude-code/issues/59882), [#95127](https://github.com/anthropics/claude-code/issues/95127), [#51859](https://github.com/anthropics/claude-code/issues/51859)
