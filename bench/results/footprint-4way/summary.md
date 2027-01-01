# 4대 코딩 에이전트 하네스 기초 체급 & 1턴 프롬프트 세금 실측 (`footprint-4way`)

- **측정 시각:** `2027-01-01T02:29:28.769758+00:00`
- **측정 환경:** 동일 호스트 Linux x86_64, 콜드 기동 `--version` 15회(워밍업 1회 제외), 1턴 프롬프트 `"Reply with ONLY OK. Do not run any tools."` (빈 Git 클린룸 저장소)

## 1. 바이너리 · 기동 속도 · 메모리 · 의존성 비교

| 하네스 | 버전 | 런타임 스택 | 콜드 기동 중앙값 | 콜드 기동 p95 | 콜드 최대 RSS | 설치 크기 (주 바이너리) | 외부 런타임 / npm 패키지 / 공유 라이브러리 |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| **`baekji`** | `baekji 0.0.7` | Native Rust (ELF) | `1.9 ms` | `2.3 ms` | `5.4 MB` | `9.5 MB` (`9.5 MB`) | 외부 런타임 `0` · npm `0` · `.so` `3` |
| **`codex-cli`** | `codex-cli 0.180.0` | Node.js launcher + Rust/musl binary | `80.2 ms` | `82.4 ms` | `59.1 MB` | `416.2 MB` (`302.7 MB`) | 외부 런타임 `1` · npm `1` · `.so` `0` |
| **`dsh`** | `0.4.0-rc.2` | Node.js + npm dependency tree | `115.3 ms` | `119.0 ms` | `77.6 MB` | `738.8 MB` (`0.0 MB`) | 외부 런타임 `1` · npm `824` · `.so` `0` |
| **`opencode`** | `opencode v2.6.7` | Bundled Bun/JS ELF | `49.4 ms` | `51.8 ms` | `84.4 MB` | `258.7 MB` (`258.7 MB`) | 외부 런타임 `0` · npm `0` · `.so` `4` |

## 2. 최소 1턴 입력 토큰 (시스템 프롬프트 + 도구 스키마 세금)

| 토크나이저 / 모델 군 | 하네스 | 1턴 입력 토큰 | `baekji` 대비 배율 | 소요 시간 | 비용 |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `deepseek` (`opencode-go/deepseek-v4.1-flash#high`) | **`baekji`** | `1,346` tok | `1.00x` | `1.79s` | `$0.00029` |
| `deepseek` (`opencode-go/deepseek-v4.1-flash#high`) | **`dsh`** | `5,064` tok | `3.76x` | `2.64s` | `$0.00065` |
| `deepseek` (`opencode-go/deepseek-v4.1-flash#high`) | **`opencode`** | `5,457` tok | `4.05x` | `3.80s` | `$0.00053` |
| `gpt62` (`openai-codex/gpt-6.2-sol#medium`) | **`baekji`** | `1,100` tok | `1.00x` | `1.86s` | `$0.00225` |
| `gpt62` (`openai-codex/gpt-6.2-sol#medium`) | **`codex-cli`** | `12,070` tok | `10.97x` | `4.35s` | `$0.00522` |
