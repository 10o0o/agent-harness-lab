> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# `1,143–1,172`트라이얼 최종 졸업 회고 — `exp19` 고난도 9과제 변별 3자 대결, `rust-async-shadow` 기본값 확정 및 `ah` 전역 배포

- **작성 일자:** `2026-12-30`
- **대상 범위:** `exp19` (`bench/run_exp19_hard_discriminating_ab.py`, `30` 신규 트라이얼, 누적 `1,172`트라이얼, 커밋 `bd4ac69` · `cdb1761`), `bench/adapters/featurebench.py` 채점 패치 및 `fb-xarray-chunks` 3자 재실측, `docs/research/21-exp19-hard-discriminating-ab-2026.md`, 전역 `~/.local/bin/ah` 링크 배포
- **이전 로그:** `docs/logs/2026-12-30-1142-trials-rust-ah-and-codex-third-party-forensics.md` (`1,119–1,142`트라이얼)

---

## 1. 배경 및 문제 정의 (Why)

`exp18`에서 자체 Rust 경량 하네스 `ah`가 `pi-lean v1.5`를 전 지표에서 완승하고 순정 `Codex CLI` 대비 비용 `-33.7%`·도구 대기 `-43.6%`·오버헤드 54배 축소를 기록했지만, 3과제 모두 전원 통과(`12/12 PASS`)한 천장 효과 때문에 두 질문이 남아 있었다.

1. **진짜 실패가 나오는 고난도 문제에서도 초경량 4툴 Rust `ah`가 12.6k 프롬프트의 순정 `Codex CLI`와 해결률이 같은가?**
2. **`rust-sync`(최저 비용)와 `rust-async-shadow`(무폴링 15초 비동기 `bash` 가속) 중 고난도 실전에서 무엇을 `configs/harness.yaml` 기본값으로 확정해야 하는가?**

---

## 2. 검토한 대안과 설계 결정 (Trade-offs)

- **3자 집중 대조 (`pi-lean` 제외):** `rust-sync`, `rust-async-shadow`, `codex-cli-vanilla` 3개만 `--workers 3`으로 동일 시각 동시 실행해 API 시간대 교란을 제거.
- **고난도 변별 스위트 구성, 현장 피벗 및 패치 후 재실측:**
  - 초기 6과제 중 `tb-feal-diff`는 서드파티 `codex/responses` 공통 과민 거절(`reasoning=0`, 공식 `Pi`에서도 동일 재현)로 코딩 변별이 불가능해 별도 분리했다.
  - `fb-xarray-chunks` 1차 실행에서 30GB대 Docker Hub 이미지 `docker pull` `900s` 타임아웃과 `bench/adapters/featurebench.py`의 채점 버그(에이전트가 작성한 동명 테스트 파일이 숨겨진 F2P 파일과 `git apply` 충돌 → `MODEL_PATCH_APPLY_FAILED`)를 적발했다.
  - `bench/adapters/featurebench.py`에서 `git apply /eval/model.patch` 직전 숨김 F2P 파일을 `rm -f`한 뒤 직후 `git checkout -- <tests>`로 복원하고 `docker pull` 타임아웃을 `1800s`로 상향했다.
  - 빌드 15초–2분·무거절·100% 결정론 채점의 고난도 5과제(`ssb-prefect-race`, `tb-git-web`, `tb-fix-ocaml-gc`, `tb-write-comp`, `tb-llm-sched`)를 확장 완료한 뒤, 패치된 채점기로 `fb-xarray-chunks`까지 3자 동시 재실측(Docker 캐시 적중 4분 6초, `3/3` 정상 F2P/P2P 채점)해 **3축 유효 고난도 9과제(27개 완전 대조 런)** 를 완성했다.

---

## 3. 핵심 구현 요약 (How)

- `bench/run_exp19_hard_discriminating_ab.py`: `Senior SWE-bench` · `TB-2.0 Hard` · `FeatureBench` 3종 어댑터 통합, `bwrap` 동일 클린룸, `--workers 3` 동시 실행, `cleanup_task_image` 과제 종료 즉시 Docker 이미지 삭제(`0.0 GB` 디스크 누수).
- `bench/adapters/featurebench.py`: F2P 동명 테스트 충돌 차단(`rm -f` → `git apply` → `git checkout`) 및 `pull` 타임아웃 `1800s` 상향.
- `docs/research/21-exp19-hard-discriminating-ab-2026.md`, `docs/README.md`, `README.md`: `1,172`트라이얼 최종 결산 리포트 및 색인 반영.
- 전역 배포: `~/.local/bin/ah` → `target/release/ah` 심볼릭 링크 생성 및 외부 디렉터리(`/tmp`)에서 `configs/harness.yaml`·`configs/profiles.yaml` 자동 탐색(`std::env::current_exe()` 상위 탐색) 검증.

---

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

### 4.1. 유효 고난도 9과제 (27런) 최종 수치 (`Senior-SWE` 3 + `TB-2.0 Hard` 5 + `FeatureBench` 1)

| 비교군 | 통과율 | 9과제 총시간 | PASS 5과제 시간 | 9과제 도구 대기 | 9과제 스텝 | 평균 피크 | 9과제 총비용 (`CoP`) | PASS 5과제 비용 |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `rust-sync` | **5/9 (`55.6%`)** | `1,773.2s` | `945.9s` | `490.9s` | `169` | **`18,745`** | **`$1.0285`** (`$0.2057`) | **`$0.4590`** |
| **`rust-async-shadow`** | **5/9 (`55.6%`)** | **`1,581.9s`** | **`746.9s`** | **`300.8s`** | **`163`** | `23,374` | `$1.1516` (`$0.2303`) | `$0.4785` |
| `codex-cli-vanilla` | **5/9 (`55.6%`)** | `1,402.0s` | `739.4s` | `570.0s` | `217` | `40,438` | `$1.8014` (`$0.3603`) | `$0.9603` |

- `fb-xarray-chunks` 패치 후 재실측 상세(`P2P 101/101` 전원 통과): **`rust-async-shadow` `F2P 11/18`** (`234.7s`, `$0.1760`, 3자 중 최다 F2P 통과) vs `rust-sync` `F2P 9/18` (`207.0s`, `$0.1547`) vs `codex-cli-vanilla` `F2P 9/18` (`136.8s`, `$0.1373`).

### 4.2. 핵심 교훈
1. **해결력 100% 동률 (`5/9` 전원 동일 문항 PASS/FAIL, 부분 점수 우위):** 12.6k 프롬프트의 순정 `Codex CLI`가 초경량 4툴 Rust `ah`보다 고난도 문제를 단 1개도 더 풀지 못했고, `FeatureBench` 신규 기능 구현(`fb-xarray-chunks`)에서는 `rust-async-shadow`가 F2P 2건을 더 통과했다.
2. **Rust 커널 `AsyncBash`가 고난도에서 진가를 입증:** Node/`Pi`(`exp17b`)에서 WS 행과 비용 악화로 기각됐던 무폴링 15초 Push 비동기 `bash`가, Rust 커널 위 고난도 9과제에서는 `Async` 13회 발동으로 **`rust-sync` 대비 총시간 `-191.3s` (`-10.8%`, PASS 5과제 `-199.0s` `-21.0%`) · 도구 대기 `-38.7%` · 스텝 감소(`169 → 163`)** 를 달성했다.
3. **서버 고속 차선(`61.6` vs `37.1 tok/s`)을 하네스 실력으로 상쇄:** `rust-async-shadow`는 순정 `Codex CLI` 대비 비용 **`-36.1%`** (`95% CI [+17.5%, +49.2%]`, PASS 5과제 **`-50.2%` 반값**), 피크 컨텍스트 **`-42.2%`** (**9/9 전승**), 도구 대기 **`-47.2%`** (`[+35.3%, +54.3%]`), 스텝 **`-24.9%`** 를 달성하며 **총 벽시계 시간까지 통계적 동률(`-12.8%`, `95% CI [-31.5%, +2.3%]`, PASS 5과제 `+7.5초` `+1.0%`)** 에 올려놓았다.
4. **최종 졸업 결론:** `configs/harness.yaml`의 `async_bash.enabled: true`를 기본값으로 확정하고, `1,172`트라이얼의 하네스 연구·구현·실증 캠페인을 실전 전역 도구(`ah`) 배포로 완전 마무리한다.
