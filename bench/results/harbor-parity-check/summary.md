# 공식 Harbor (`harbor 0.32.0`) 실전 라이브 교차검증 (`baekji`, 정적 `x86_64-unknown-linux-musl` 바이너리)

- **실행 명령:** `harbor run --path ~/.cache/agent-harness-bench/datasets/terminal-bench -i break-filter-js-from-html -i fix-code-vulnerability -i kv-store-grpc --agent bench.harbor_baekji_agent:BaekjiAgent --model opencode-go/deepseek-v4.1-flash#high --n-concurrent 1 --delete`
- **바이너리:** `x86_64-unknown-linux-musl` (`static-pie linked`, `12 MB`, 외부 `.so` `0`개)
- **결과:** **`3/3 PASS` (`Mean: 1.000`, `Exceptions: 0`, `3m 58s`)** — 자체 `bench/` 클린룸 결과(`exp32`, `3/3 PASS`)와 **`100%` 판정 일치(Parity)**.

| 과제 | 공식 `harbor 0.32.0` 판정 | Harbor 스텝 / 피크 | 자체 `bench/` (`exp32`) 판정 | `bench/` 스텝 / 피크 | Parity |
| :--- | :---: | ---: | :---: | ---: | :---: |
| `break-filter-js-from-html` | **PASS** (`reward=1.0`) | `6`st / `5,824` tok | **PASS** | `7`st / `7,023` tok | **일치** |
| `fix-code-vulnerability` | **PASS** (`reward=1.0`) | `11`st / `16,364` tok | **PASS** | `7`st / `6,082` tok | **일치** |
| `kv-store-grpc` | **PASS** (`reward=1.0`) | `6`st / `3,689` tok | **PASS** | `6`st / `4,025` tok | **일치** |
