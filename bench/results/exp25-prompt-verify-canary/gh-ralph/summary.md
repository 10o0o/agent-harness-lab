# 실험 18: Rust `ah` (`rust-sync` · `rust-async-shadow`) vs `pi-lean v1.5` vs `Codex CLI` (workers=1 교차)

| 과제 | 비교군 | 당락 | 총시간 | LLM | 도구 | 고정오버헤드 | 스텝 | Shadow합류 | Async분리 | 비용 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gh-ralph` | `rust-async-shadow` | **PASS** | `224.4s` | `196.3s` | `28.0s` | `0.03s` | `18` | `0` | `1` | `$0.1450` |
