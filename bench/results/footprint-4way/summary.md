# 4대 코딩 에이전트 하네스 기초 체급 & 1턴 프롬프트 세금 실측 (`footprint-4way`)

- **측정 시각:** `2026-12-30T14:18:31.455639+00:00`
- **측정 환경:** 동일 호스트 Linux x86_64, 콜드 기동 `--version` 15회(워밍업 1회 제외), 1턴 프롬프트 `"Reply with ONLY OK. Do not run any tools."` (빈 Git 클린룸 저장소)

## 1. 바이너리 · 기동 속도 · 메모리 · 의존성 비교

| 하네스 | 버전 | 런타임 스택 | 콜드 기동 중앙값 | 콜드 기동 p95 | 콜드 최대 RSS | 설치 크기 (주 바이너리) | 외부 런타임 / npm 패키지 / 공유 라이브러리 |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| **`baekji`** | `baekji 0.0.1` | Native Rust (ELF) | `2.1 ms` | `4.6 ms` | `6.9 MB` | `10.9 MB` (`10.9 MB`) | 외부 런타임 `0` · npm `0` · `.so` `3` |
| **`codex-cli`** | `codex-cli 0.180.0` | Node.js launcher + Rust/musl binary | `75.9 ms` | `92.5 ms` | `59.1 MB` | `416.2 MB` (`302.7 MB`) | 외부 런타임 `1` · npm `1` · `.so` `0` |
| **`dsh`** | `0.4.0-rc.2` | Node.js + npm dependency tree | `117.9 ms` | `135.2 ms` | `77.5 MB` | `738.8 MB` (`0.0 MB`) | 외부 런타임 `1` · npm `824` · `.so` `0` |
| **`opencode`** | `opencode v2.6.7` | Bundled Bun/JS ELF | `48.9 ms` | `66.5 ms` | `84.5 MB` | `258.7 MB` (`258.7 MB`) | 외부 런타임 `0` · npm `0` · `.so` `4` |

## 2. 최소 1턴 입력 토큰 (시스템 프롬프트 + 도구 스키마 세금)

| 토크나이저 / 모델 군 | 하네스 | 1턴 입력 토큰 | `baekji` 대비 배율 | 소요 시간 | 비용 |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `deepseek` (`opencode-go/deepseek-v4.1-flash#high`) | **`baekji`** | `1,202` tok | `1.00x` | `1.52s` | `$0.00023` |
| `deepseek` (`opencode-go/deepseek-v4.1-flash#high`) | **`dsh`** | `5,063` tok | `4.21x` | `2.59s` | `$0.00006` |
| `deepseek` (`opencode-go/deepseek-v4.1-flash#high`) | **`opencode`** | `5,459` tok | `4.54x` | `3.97s` | `$0.00068` |
| `gpt62` (`openai-codex/gpt-6.2-sol#medium`) | **`baekji`** | `985` tok | `1.00x` | `2.52s` | `$0.00202` |
| `gpt62` (`openai-codex/gpt-6.2-sol#medium`) | **`codex-cli`** | `12,067` tok | `12.25x` | `4.40s` | `$0.00521` |
