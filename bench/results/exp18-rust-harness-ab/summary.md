# 실험 18: Rust `ah` (`rust-sync` · `rust-async-shadow`) vs `pi-lean v1.5` vs `Codex CLI` (workers=4 동시)

| 과제 | 비교군 | 당락 | 총시간 | LLM | 도구 | 고정오버헤드 | 스텝 | Shadow합류 | Async분리 | 비용 |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gh-ralph` | `rust-sync` | **PASS** | `199.0s` | `130.7s` | `68.2s` | `0.04s` | `16` | `0` | `0` | `$0.1222` |
| `gh-ralph` | `rust-async-shadow` | **PASS** | `191.0s` | `163.1s` | `27.9s` | `0.03s` | `21` | `0` | `1` | `$0.1459` |
| `gh-ralph` | `pi-lean-v1.5` | **PASS** | `190.7s` | `133.9s` | `48.5s` | `8.35s` | `21` | `0` | `0` | `$0.1311` |
| `gh-ralph` | `codex-cli-vanilla` | **PASS** | `139.5s` | `118.6s` | `18.8s` | `2.16s` | `21` | `0` | `0` | `$0.1733` |
| `tb-cython` | `rust-sync` | **PASS** | `244.9s` | `162.2s` | `82.7s` | `0.04s` | `28` | `0` | `0` | `$0.1596` |
| `tb-cython` | `rust-async-shadow` | **PASS** | `220.8s` | `180.2s` | `40.6s` | `0.04s` | `37` | `0` | `1` | `$0.1855` |
| `tb-cython` | `pi-lean-v1.5` | **PASS** | `250.8s` | `165.6s` | `77.8s` | `7.40s` | `33` | `0` | `0` | `$0.1632` |
| `tb-cython` | `codex-cli-vanilla` | **PASS** | `142.2s` | `102.1s` | `38.4s` | `1.70s` | `30` | `0` | `0` | `$0.2397` |
| `better-auth-fix-api-key-run` | `rust-sync` | **PASS** | `223.8s` | `199.8s` | `23.8s` | `0.09s` | `23` | `0` | `0` | `$0.1692` |
| `better-auth-fix-api-key-run` | `rust-async-shadow` | **PASS** | `218.4s` | `204.2s` | `14.1s` | `0.04s` | `21` | `0` | `0` | `$0.1666` |
| `better-auth-fix-api-key-run` | `pi-lean-v1.5` | **PASS** | `295.7s` | `260.4s` | `25.5s` | `9.78s` | `25` | `0` | `0` | `$0.2212` |
| `better-auth-fix-api-key-run` | `codex-cli-vanilla` | **PASS** | `191.1s` | `165.3s` | `23.7s` | `2.09s` | `23` | `0` | `0` | `$0.2677` |
