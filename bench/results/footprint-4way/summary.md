# 4대 코딩 에이전트 하네스 기초 체급 & 1턴 프롬프트 세금 실측 (`footprint-4way`)

- **측정 시각:** `2026-12-31T07:09:08.400920+00:00`
- **측정 환경:** 동일 호스트 Linux x86_64, 콜드 기동 `--version` 15회(워밍업 1회 제외), 1턴 프롬프트 `"Reply with ONLY OK. Do not run any tools."` (빈 Git 클린룸 저장소)

## 1. 바이너리 · 기동 속도 · 메모리 · 의존성 비교

| 하네스 | 버전 | 런타임 스택 | 콜드 기동 중앙값 | 콜드 기동 p95 | 콜드 최대 RSS | 설치 크기 (주 바이너리) | 외부 런타임 / npm 패키지 / 공유 라이브러리 |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| **`baekji`** | `baekji 0.0.5` | Native Rust (ELF) | `1.9 ms` | `2.3 ms` | `5.3 MB` | `9.3 MB` (`9.3 MB`) | 외부 런타임 `0` · npm `0` · `.so` `3` |
| **`codex-cli`** | `codex-cli 0.180.0` | Node.js launcher + Rust/musl binary | `77.9 ms` | `81.3 ms` | `59.1 MB` | `416.2 MB` (`302.7 MB`) | 외부 런타임 `1` · npm `1` · `.so` `0` |
| **`dsh`** | `0.4.0-rc.2` | Node.js + npm dependency tree | `115.8 ms` | `117.9 ms` | `77.5 MB` | `738.8 MB` (`0.0 MB`) | 외부 런타임 `1` · npm `824` · `.so` `0` |
| **`opencode`** | `opencode v2.6.7` | Bundled Bun/JS ELF | `48.0 ms` | `49.9 ms` | `84.4 MB` | `258.7 MB` (`258.7 MB`) | 외부 런타임 `0` · npm `0` · `.so` `4` |

## 2. 최소 1턴 입력 토큰 (시스템 프롬프트 + 도구 스키마 세금)

| 토크나이저 / 모델 군 | 하네스 | 1턴 입력 토큰 | `baekji` 대비 배율 | 소요 시간 | 비용 |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `deepseek` (`opencode-go/deepseek-v4.1-flash#high`) | **`baekji`** | `1,345` tok | `1.00x` | `1.26s` | `$0.00022` |
| `deepseek` (`opencode-go/deepseek-v4.1-flash#high`) | **`dsh`** | `5,067` tok | `3.77x` | `2.80s` | `$0.00073` |
| `deepseek` (`opencode-go/deepseek-v4.1-flash#high`) | **`opencode`** | `5,459` tok | `4.06x` | `4.04s` | `$0.00055` |
| `gpt62` (`openai-codex/gpt-6.2-sol#medium`) | **`baekji`** | `1,101` tok | `1.00x` | `1.68s` | `$0.00225` |
| `gpt62` (`openai-codex/gpt-6.2-sol#medium`) | **`codex-cli`** | `12,067` tok | `10.96x` | `2.76s` | `$0.00521` |
