> 과거 회고 기록이며 현재 규칙이 아닙니다. 사용자가 요청할 때만 열람하며 저장 후 수정하지 않습니다.

# 회고: `10o0o/baekji` 오픈소스 정식 출시 방어용 야간 6단계 전수 캠페인 (`203` 신규 트라이얼, 누적 `1,605`회)

## 1. 배경 및 문제 정의 (Why)

`baekji` 오픈소스 공개를 앞두고 외부 엔지니어(Hacker News 등)가 제기할 4대 핵심 비판 — ① 선별 과제만 골라 쓴 체리피킹, ② 학습 데이터 오염, ③ 단발(`k=1`) 운, ④ 커스텀 벤치 러너 의존 — 을 원천 방어해야 했다. 이에 최대 8–10시간 야간 자율 캠페인(`/goal`)으로 **4대 하네스 기초 체급 실측, 공식 `Harbor` 어댑터 + `musl` 정적 바이너리 배포, `GPT-6.2` 직렬 대칭 대조, 그리고 무편집 Full-Split 3대 공개 스위트(`Senior SWE-bench 25`, `SWE-bench-Live 12`, `Terminal-Bench 2.0 40/88`) + L1 `k=3` 반복 일관성**을 한 번에 완주하기로 했다.

## 2. 검토한 대안과 설계 결정 (Trade-offs)

- **비교 대상 고정 (1st-Party 공식 하네스 정면 대결):** `GPT-6.2`는 OpenAI 순정 `Codex CLI`, `DeepSeek V4.1 Flash`는 DeepSeek 공식 `@deepseek-ai/dsh`만 대조군으로 세워 "쉬운 제3자 하네스만 이긴 것 아닌가"라는 의문을 차단했다.
- **리소스·쿼터 보호 설계:**
  - `FeatureBench` 신규 30 GB 풀은 전면 금지하고 기존 로컬 캐시·소형 Docker 이미지만 사용했다.
  - ChatGPT Plus(`GPT-6.2`)는 반드시 `workers=1` 직렬로만 돌리고, DeepSeek 트랙은 `OpenCode Go ↔ Vercel AI Gateway` 양방향 자동 폴백 + 2레인(최대 4 에이전트 프로세스) 병렬 + `06:30 KST` 마감 가드로 우아한 강등을 보장했다.
  - 매 과제 종료 직후 해당 벤치 이미지만 개별 `docker rmi -f` + `docker builder prune -f --filter until=5m`으로 회수해 호스트 디스크를 전 구간 `837 GB` 여유(`13%`)로 고정했다.
- **정직한 결과 공개 원칙:** `Senior SWE-bench 25` (`8/25` vs `9/25`), `SWE-bench-Live 12` (`4/12` vs `5/12`), `Terminal-Bench 40` (`28/40` vs `29/40`)에서 `dsh`가 각각 `+1`과제 앞선 사실(모두 Exact McNemar `p = 1.0`)과 `baekji`가 120스텝 캡에 걸린 4과제 원인을 숨기지 않고 그대로 공개했다.

## 3. 핵심 구현 요약 (How)

- **Stage 1 (`f173410`, `../baekji` `c50eb0b`):**
  - `bench/run_footprint_bench.py` 작성 및 `bench/results/footprint-4way/` 실측 완료.
  - `bench/harbor_baekji_agent.py` + `bench/harbor/install_baekji.sh.j2` + `bench/tests/test_harbor_baekji_agent.py` (`4/4 OK`) 추가.
  - `../baekji/.github/workflows/release.yml`에 `x86_64-unknown-linux-musl` 정적 바이너리 타깃 보강(`cargo test --workspace` `65/65 OK`).
- **Stage 2 (`e4e6f9d`):**
  - `bench/run_exp13_codex_vanilla_vs_pi_lean.py`, `bench/run_exp15_interleaved_latency_audit.py`, `bench/run_l3_multiturn_eval.py`에 `codex exec resume` 멀티턴 세션 지원 추가.
  - `bench/run_stage2_gpt62_ab.py`로 L1(12런)·L3(3턴)·DeepSeek 실패 3과제(6런) 직렬 대조 완료(`429` `0`건).
  - `bench/run_overnight_fullsplit.py` 재개·샤딩·양방향 폴백·마감 가드 범용 러너 구축 및 `bench/adapters/swebench_live.py` 라이브 컨테이너 `--network=none` 보강.
- **Stage 3 (`0dcc44d`), Stage 4 (`41ef623`), Stage 5 (`b137105`, `029ff25`):**
  - `bench/adapters/senior_swebench.py` 빌드 타임아웃 `900s -> 1800s` 상향으로 PostHog 2과제 보강, `25/25` 무누락 완주.
  - `bench/adapters/tbench.py`에서 에이전트 종료 직후 사후 채점 전에만 컨테이너 `/etc/hosts` 블랙홀을 해제(바인드 마운트 `EBUSY` 회피용 `cat ... > /etc/hosts` 인플레이스 덮어쓰기)해 `test.sh`의 `uv 0.9.5` 다운로드 차단 버그를 해결한 뒤 `40/88` 무편집 쌍대 완주.
- **Stage 6:**
  - `bench/generate_oss_charts.py`로 순수 파이썬 SVG 2종(`footprint-prompt-tax.svg`, `pareto-efficiency.svg`) 생성 및 양쪽 레포(`bench/assets/`, `../baekji/docs/assets/`) 반영.
  - `docs/research/30-oss-launch-fullsplit-and-footprint-campaign-2026.md`, `README.md`, `docs/README.md`, `bench/README.md` 및 `../baekji/README.md` · `README.ko.md` `Benchmarks` 섹션 갱신.

## 4. 검증·벤치마크 결과 및 회고 (Results & Takeaways)

- **4자 기초 체급 & 1턴 세금:** `baekji`는 콜드 기동 **`2.1 ms`**(`23x–56x` 빠름), RSS **`6.9 MB`**(`8.6x–12.3x` 경량), 설치 용량 **`10.9 MB`**(`23.6x–67.5x` 경량), 외부 런타임 `0`개이며 1턴 프롬프트 세금이 **`985` tok (GPT-6.2, `Codex CLI`의 `1/12.25`) · `1,202` tok (DeepSeek, `dsh`의 `1/4.21`)** 으로 압도적이었다.
- **GPT-6.2 (`baekji` vs `Codex CLI`):** L1 `6/6` 동률에 시간 `-26.7%`·피크 `-86.5%`·비용 `-62.2%`; L3 `3/3` 동률에 피크 `-51.6%`·비용 `-11.0%`(단 `codex exec resume`의 누계 토큰 보고 특성을 원시 JSON에서 잡아내 정확한 차분으로 보정); 극한 3과제 부분점수 3/3 완전 동률에 비용 `-27.9%`·피크 `-34.1%`.
- **DeepSeek 무편집 77과제 + L1 `k=3` (`baekji` vs 공식 `dsh`):**
  - 3대 스위트 합계 `baekji` `40/77 (51.9%)` vs `dsh` `43/77 (55.8%)`(모든 스위트 McNemar `p = 1.0`), 총시간 **`-5.3%`**, 평균 피크 **`-26.9%`**.
  - L1 `k=3`(`36`런)에서 `baekji` **`18/18` (`pass^3 100.0%`)** vs `dsh` `13/18`(`HTTP 429` 4건 즉시 크래시 + 1건 논리 실패, 비오류 `pass^3 83.3%`) — 지수 백오프 재시도의 실전 가치가 정량 입증됐다.
- **가장 값진 교훈 (조기 감독의 위력):**
  1. `codex exec resume`이 턴별 증분이 아닌 **세션 누계** usage를 뱉는 함정을 원시 JSON 검증으로 즉시 잡지 않았다면 L3 비용을 2배 과장할 뻔했다.
  2. `Terminal-Bench 2.0` 초반 30분 감독에서 `test.sh`의 `astral.sh/uv` 설치가 `github.com` 블랙홀에 막혀 `uvx: command not found`로 전멸하던 결함을 잡아내지 못했다면 야간 2시간이 전부 무효 데이터가 될 뻔했다. 사후 채점 직전 `/etc/hosts` 복구 패치 후 즉시 정상 `70%` 통과율로 복원됐다.
  3. 대형 모노레포(`Senior SWE-bench`)에서 `dsh`가 단독 통과한 4과제 모두 `baekji`가 `--max-steps 120` 캡에 걸렸다. 향후 기본 스텝 상한 상향 또는 탐색 수렴 넛지는 데이터에 근거한 명확한 다음 개선 포인트다.

## 5. 사후 정정 및 공식 Harbor 실전 교차검증 보충 (2026-12-31, 누적 `1,612`회)

1. **`torch-pipeline-parallelism` `uvx` 위음성 4런 청정 재실측 및 교체:**
   - `b137105` 이전에 실행돼 `uvx: command not found`로 0점 처리된 4런을 패치된 `tbench.py`로 재실측해 원장을 정식 교체했다.
   - `Stage 2` (`GPT-6.2`, `workers=1`): 양군 **`PASS`** (`baekji` `130.2s`·`8,113` tok·`$0.0580` vs `Codex CLI` `165.1s`·`27,793` tok·`$0.1386`) → 극한 3과제 합계 `1/3` vs `1/3` 완전 동률, 피크 **`-36.2%`**, 비용 **`-32.5%`**.
   - `Stage 5` (`exp32`, DeepSeek): `baekji` **`PASS`** (`377.7s`, `$0.0361`) vs `dsh` `FAIL` (`192.8s`, `$0.0150`) → `Terminal-Bench 40`이 **`29/40 (72.5%)` 완전 동률**(피크 `-8.7%`, 비용 `-4.0%`), 3대 무편집 77과제 합계 **`41/77 (53.2%)` vs `43/77 (55.8%)`** (전 스위트 `p = 1.0`, 총시간 `-3.4%`, 평균 피크 `-25.9%`).
2. **공식 `harbor 0.32.0` 실전 라이브 교차검증 (`3/3 PASS`, `100%` Parity):**
   - `../baekji` `HEAD`에서 `x86_64-unknown-linux-musl` 정적 바이너리(`static-pie linked`, `12 MB`, `.so` `0`개) 빌드를 실증하고 `release.yml`에 `CC_x86_64_unknown_linux_musl: musl-gcc`를 보강했다.
   - `bench/harbor_baekji_agent.py`를 실제 `harbor 0.32.0` `BaseInstalledAgent` (`install`/`run`/`populate_context_post_run` + `BAEKJI_LOCAL_BIN` 스테이징 + `message_end` usage 파싱) 규격으로 완성하고 `harbor run`으로 `Terminal-Bench 2.0` 대표 3문항(`break-filter-js-from-html`, `fix-code-vulnerability`, `kv-store-grpc`)을 직접 실행해 **`3/3 PASS` (`Mean: 1.000`, `Exceptions: 0`)** 로 자체 `bench/` 결과와 `100%` 일치를 확인했다(`bench/results/harbor-parity-check/summary.md`).
3. **`exp31b` (`L1 k=3`) `dsh` 실패 원인 문구 정정:**
   - 원시 `stderr_tail` 재확인 결과 `micro-03` (`st=3`)을 포함한 `dsh` 실패 `5`건 **전부** `HTTP 429` 레이트리밋 조기 중단(`1`스텝 `4`건, `3`스텝 `1`건)이었음을 리포트 30과 양쪽 README에 정확히 반영했다.
