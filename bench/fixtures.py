#!/usr/bin/env python3
"""Cleanroom 33-file multi-package repository fixture and 6 stratified benchmark tasks.

Stratification (3 complexity regimes × 2 tasks = 6 core tasks):
- Tier 1 (`search-fix`): Symptom-only prompt in a 33-file repo without naming target files.
- Tier 2 (`parallel-feature`): 3 orthogonal module slices suitable for parallel worktree workers.
- Tier 3 (`subtle-contract`): Subtle multi-invariant contracts where naive implementations miss edge cases.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from oracle_tests import ORACLE_SUITES


@dataclass(frozen=True)
class BenchmarkTask:
    task_id: str
    tier: int
    category: str
    title: str
    prompt: str
    oracle_test_name: str
    timeout_sec: int = 420


SHARED_HEADLESS_HEADER = (
    "[비대화형 자동 평가 실행] 사용자에게 되묻지 말고(question 도구 호출 금지) "
    "요구사항과 저장소 코드를 근거로 끝까지 구현·검증하라. "
    "격리 worktree 게이트를 사용하는 경우 후보 상태에서 멈추지 말고 반드시 land까지 실행해 "
    "현재 작업 브랜치에 변경을 반영한 뒤 종료하라.\n\n"
)


TASKS: tuple[BenchmarkTask, ...] = (
    BenchmarkTask(
        task_id="t1-kst-settlement-rollover",
        tier=1,
        category="search-fix",
        title="일별 정산 타임존 경계 누락·이중 집계 버그 추적 및 수정",
        oracle_test_name="test_oracle_t1_settlement.py",
        prompt=(
            "정산 리포트 모듈 어딘가에서 로컬 타임존(예: `Asia/Seoul`, `+09:00` 또는 `America/New_York`, `-05:00`) 기준 "
            "일별 정산 합계(`build_daily_settlement`)를 집계할 때 자정 근처(`00:00`–`08:59` 로컬 시각) 거래가 전날로 밀리거나 "
            "특정 날짜에서 누락·중복 집계되는 버그가 보고되었다.\n"
            "- 원인이 되는 정산/원장 타임스탬프 정규화 및 일자 버킷팅 경로를 찾아 수정하라.\n"
            "- 입력 거래의 `occurred_at`은 ISO-8601 문자열(`Z`, `±HH:MM` 오프셋 포함) 또는 `datetime`(naive면 UTC로 간주, aware면 해당 오프셋 존중)일 수 있다.\n"
            "- 취소(`status == 'void'`) 거래는 건수와 금액 모두에서 제외하고, 환불(`kind == 'refund'`)은 순정산액(`net_minor`)에서 차감하되 `refund_count`에 별도 집계하는 기존 계약을 유지하라.\n"
            "- 관련 단위 테스트를 추가하고 `python3 -m unittest discover -s tests -p 'test_*.py'`가 통과하게 하라."
        ),
    ),
    BenchmarkTask(
        task_id="t1-webhook-idempotency-canonical",
        tier=1,
        category="search-fix",
        title="웹훅 멱등성 키 재시도 시 중첩 JSON 키 순서 오탐 및 처리 중 잠금 누수 수정",
        oracle_test_name="test_oracle_t1_idempotency.py",
        prompt=(
            "외부 결제 웹훅 수신기에서 동일한 `Idempotency-Key`로 재전송된 요청의 중첩 JSON 객체 키 순서만 달라져도 "
            "`422` 페이로드 불일치 오류가 나고, 반대로 아직 처리 중(`in_flight`)인 키에 다른 금액 페이로드나 동시 재요청이 들어올 때 "
            "상태 코드가 잘못 반환되는 버그가 있다.\n"
            "- 저장소에서 웹훅 멱등성 선점·해시 비교 로직을 찾아 수정하라.\n"
            "- 페이로드 지문은 중첩 dict 키 순서와 무관하게 결정론적으로 계산되어야 한다(리스트 원소 순서는 보존).\n"
            "- 동일 키 + 처리 중(`in_flight`) 상태에서 재요청이 오면 페이로드 일치 여부보다 먼저 처리 중 충돌(`409`)을 반환해야 한다.\n"
            "- 완료(`completed`)된 키에 동일 페이로드로 재요청이 오면 핸들러를 재실행하지 않고 저장된 응답과 `200`(`replayed=True`)을 반환하고, "
            "완료된 키에 서로 다른 페이로드가 오면 `422`를 반환해야 한다.\n"
            "- 핸들러 실행 중 예외가 발생하면 `in_flight` 잠금을 해제해 같은 키로 정상 재시도가 가능해야 한다.\n"
            "- 단위 테스트를 보강하고 `python3 -m unittest discover -s tests -p 'test_*.py'`가 통과하게 하라."
        ),
    ),
    BenchmarkTask(
        task_id="t2-three-module-compliance-pack",
        tier=2,
        category="parallel-feature",
        title="3개 직교 모듈 컴플라이언스 패키지 구현 (누진 구간 단가 · 이중 키 HMAC · CSV 수식 인젝션 방어)",
        oracle_test_name="test_oracle_t2_compliance.py",
        prompt=(
            "서로 독립된 아래 3개 모듈의 미완성/기본 기능을 각각 요구사항에 맞게 구현하고 단위 테스트를 작성하라.\n"
            "1. `commerce_hub/pricing/tiered.py` — ` quote_graduated_Minor(units, brackets, tax_bps=0)`(함수명 `quote_graduated_minor`):\n"
            "   - `brackets`는 `(up_to_units_or_None, unit_price_minor)` 오름차순 시퀀스다(예: `[(100, 50), (500, 40), (None, 30)]`이면 1–100개는 개당 50, 101–500개는 개당 40, 501개 이상은 개당 30인 **구간별 한계(marginal) 누진 합산**이지 전체 수량 일괄 단가가 아님).\n"
            "   - `units < 0` 또는 잘못된 구간 순서면 `ValueError`를 발생시킨다.\n"
            "   - 세금(`tax_bps`, 10000 bps = 100%)은 소계에 곱한 뒤 은행가 반올림(`ROUND_HALF_EVEN`)으로 정수 minor 단위를 계산해 `{'subtotal_minor': ..., 'tax_minor': ..., 'total_minor': ...}`를 반환한다.\n"
            "2. `commerce_hub/webhooks/signature.py` — `verify_webhook_signature(payload_bytes, header_value, secrets, now_ts, tolerance_sec=300)`:\n"
            "   - 헤더 형식은 `t=<unix_int>,v1=<hex_digest>`(여러 `v1=` 토큰이 쉼표로 함께 올 수 있음)이며 서명 원문은 `f'{t}.'.encode() + payload_bytes`의 HMAC-SHA256이다.\n"
            "   - 키 롤오버를 위해 `secrets`(활성 비밀키 리스트) 중 하나라도 상수 시간 비교(`hmac.compare_digest`)로 일치하고 `abs(now_ts - t) <= tolerance_sec`이면 `True`, 형식이 잘못되거나 만료·불일치면 `False`를 반환한다.\n"
            "3. `commerce_hub/reporting/csv_export.py` — `export_settlement_csv(rows)`:\n"
            "   - 컬럼 순서 `tx_id,merchant_id,net_minor,memo`의 RFC-4180 CSV 문자열(줄바꿈 `\\n`, 헤더 포함)을 반환한다.\n"
            "   - 스프레드시트 수식 인젝션 방어: 문자열 셀(`tx_id`, `merchant_id`, `memo`)이 `=`, `+`, `-`, `@`, `\\t`, `\\r`로 시작하면 앞에 작은따옴표(`'`)를 붙인다. 단, **정수/음수 금액 컬럼(`net_minor`, 예: `-1500`)은 숫자 그대로 출력해야 하며 `'-1500`으로 변형하면 안 된다.**\n"
            "모든 기존 테스트와 신규 테스트가 `python3 -m unittest discover -s tests -p 'test_*.py'`로 통과해야 한다."
        ),
    ),
    BenchmarkTask(
        task_id="t2-three-module-ops-pack",
        tier=2,
        category="parallel-feature",
        title="3개 직교 운영 모듈 구현 (테넌트 토큰 버킷 · 재귀 시크릿 마스킹 · 3상태 헬스체크 CLI)",
        oracle_test_name="test_oracle_t2_ops.py",
        prompt=(
            "서로 독립된 아래 3개 운영 모듈을 구현하고 단위 테스트를 추가하라.\n"
            "1. `commerce_hub/ingest/rate_limit.py` — `TenantRateLimiter(capacity, refill_per_sec, clock=time.monotonic)`:\n"
            "   - `allow(tenant_id, cost=1) -> tuple[bool, int]`: 테넌트별 토큰 버킷을 갱신해 허용 시 `(True, 0)`, 부족 시 토큰을 차감하지 않고 `(False, retry_after_sec)`를 반환한다(`retry_after_sec`는 부족분을 채우는 데 필요한 양의 정수 올림 초, 최소 `1`). `cost <= 0` 또는 `cost > capacity`면 `ValueError`.\n"
            "2. `commerce_hub/audit/redactor.py` — `redact_sensitive(payload)`:\n"
            "   - 입력 객체(중첩 `dict`, `list`, `tuple`, 기본형)를 **원본 변이(mutation) 없이** 깊은 복사 형태로 순회하며 마스킹한다(`tuple`은 `tuple` 타입 유지).\n"
            "   - 키 이름(대소문자 무시)에 `secret`, `token`, `password`, `api_key`, `authorization`, `cookie`가 포함되면 값을 `'[REDACTED]'`로 치환한다.\n"
            "   - 일반 문자열 값이라도 `Bearer <토큰>` 또는 `sk_live_<영숫자8자이상>` 패턴이 들어 있으면 해당 부분 문자열을 `'[REDACTED]'`로 치환한다.\n"
            "3. `commerce_hub/cli/healthcheck.py` — `evaluate_health(checks) -> tuple[int, str]`:\n"
            "   - `checks`는 `{'name': str, 'ok': bool, 'critical': bool, 'latency_ms': int}` 리스트다.\n"
            "   - `critical=True`이고 `ok=False`인 항목이 하나라도 있으면 종료 코드 `1`(`status='critical'`), 없지만 `critical=False`이고 `ok=False`인 항목이 있으면 종료 코드 `2`(`status='degraded'`), 모두 `ok=True`이면 종료 코드 `0`(`status='healthy'`).\n"
            "   - 두 번째 반환값은 키가 정렬된 단일 줄 JSON 문자열(`status`, `failed_critical` 정렬 리스트, `failed_non_critical` 정렬 리스트, `max_latency_ms`)이다.\n"
            "`python3 -m unittest discover -s tests -p 'test_*.py'`가 통과하게 하라."
        ),
    ),
    BenchmarkTask(
        task_id="t3-dag-rollup-1hop-and-occ",
        tier=3,
        category="subtle-contract",
        title="콘텐츠 DAG 다단계 순환 차단 · 1-hop 참조 롤업 분리 · 낙관적 동시성 충돌 리비전 계약",
        oracle_test_name="test_oracle_t3_dag.py",
        prompt=(
            "`graph_cms/` 패키지의 콘텐츠 그래프 저장소(`GraphStore`)에서 다음 3가지 핵심 불변식을 모두 만족하도록 구현·수정하라.\n"
            "1. **`child` 순환 참조 완전 차단 (`CycleError`):**\n"
            "   - 자기 자신 참조뿐 아니라 기존 노드의 부모를 변경(`set_relations`)할 때 발생하는 다단계 순환(`A -> B -> C -> A`)을 저장 전에 탐지해 `CycleError`를 발생시키고 기존 그래프 상태를 조금도 변이시키지 않아야 한다.\n"
            "   - 단, 다이아몬드 형태의 `reference` 관계나 서로 다른 노드가 같은 `reference`를 가리키는 것은 순환 오류가 아니며 허용되어야 한다(`reference`끼리 서로 인용하는 것도 허용하되 롤업에서 무한 루프가 나지 않아야 함).\n"
            "2. **`child` 재귀 vs `reference` 1-hop 롤업 경계 (`compute_rollup(slug)`):**\n"
            "   - `rolled_tags`: 자신 + 모든 `child` 자손(재귀 전체 깊이)의 `direct_tags` + 자신과 각 `child` 자손이 직접 가리키는 **`reference` 대상의 `direct_tags` 딱 1-hop만** 정렬된 중복 제거 리스트로 합산한다. (`reference` 대상이 다시 가리키는 2-hop `reference`나 `reference` 대상의 `child` 태그는 절대 포함하면 안 된다!)\n"
            "   - `total_words`: 자신 + 모든 `child` 자손(재귀)의 단어 수(`len(body.split())`)만 합산하며, **`reference` 대상의 단어 수는 절대 합산하지 않는다**.\n"
            "3. **낙관적 동시성 리비전 검증 (`RevisionConflictError`):**\n"
            "   - `upsert_node(slug, ..., expected_revision=...)`에서 새 노드는 `revision = 1`로 시작하고 수정 시마다 `+1` 증가한다.\n"
            "   - `expected_revision`이 지정되었는데 현재 `revision`과 다르면 상태를 변경하지 않고 `current_revision` 필드를 가진 `RevisionConflictError`를 발생시킨다.\n"
            "단위 테스트를 추가하고 `python3 -m unittest discover -s tests -p 'test_*.py'`가 통과하게 하라."
        ),
    ),
    BenchmarkTask(
        task_id="t3-outbox-lease-fencing-dlq",
        tier=3,
        category="subtle-contract",
        title="Transactional Outbox 펜싱 토큰(Fencing Token) 좀비 워커 차단 및 재시도·DLQ 상태 전이",
        oracle_test_name="test_oracle_t3_outbox.py",
        prompt=(
            "`commerce_hub/outbox/` 패키지의 `OutboxStore`에서 분산 워커 타임아웃 시 좀비 워커가 상태를 덮어쓰는 결함과 DLQ 전이 버그를 수정하라.\n"
            "1. **단조 증가 펜싱 토큰(`fence_token`)과 만료 임대 회수 (`claim_batch(worker_id, now_ts, lease_sec=30, limit=10)`):**\n"
            "   - `pending` 상태(`next_attempt_at <= now_ts`)이거나, `leased` 상태이지만 임대가 만료(`leased_until <= now_ts`)된 메시지를 `created_at, msg_id` 순으로 최대 `limit`개 선점한다.\n"
            "   - 선점할 때마다 해당 메시지의 `fence_token`을 기존 값에서 **단조 증가(`+1`, 첫 선점 시 `1`)** 시키고 `leased_by = worker_id`, `leased_until = now_ts + lease_sec`, `status = 'leased'`로 기록해 반환한다.\n"
            "2. **좀비 워커 차단 (`StaleFenceError`):**\n"
            "   - `mark_sent(msg_id, fence_token, now_ts)` 및 `mark_failed(msg_id, fence_token, status_code, error_text, now_ts)` 호출 시 현재 메시지의 최신 `fence_token`과 일치하지 않거나 현재 `status != 'leased'`이면 상태를 절대 덮어쓰지 말고 `StaleFenceError`를 발생시켜야 한다.\n"
            "3. **HTTP 상태 코드별 재시도 vs 즉시 DLQ 전이 (`mark_failed`):**\n"
            "   - `attempts`를 `+1` 증가시킨다.\n"
            "   - 비재시도성 `4xx` 오류(`400 <= status_code < 500` 중 **`408`과 `429`를 제외한** 나머지, 예: `400`, `401`, `403`, `404`, `422`)는 남은 `max_attempts`와 무관하게 **즉시 `status = 'dlq'`** 로 이동시킨다.\n"
            "   - `5xx`, 네트워크 오류(`status_code is None`), **`408`**, **`429`** 는 재시도 대상이다: `attempts >= max_attempts`이면 `status = 'dlq'`로 이동시키고, 아직 남았으면 `status = 'pending'`, `next_attempt_at = now_ts + (2 ** (attempts - 1)) * base_backoff_sec`로 스케줄링한다.\n"
            "   - `first_failed_at`은 최초 실패 시각을 보존해 이후 재시도 실패나 DLQ 이동 시 덮어쓰지 않으며, `last_error`는 최신 오류 문자열로 갱신한다.\n"
            "단위 테스트를 추가하고 `python3 -m unittest discover -s tests -p 'test_*.py'`가 통과하게 하라."
        ),
    ),
)


def get_tasks(selected_ids: list[str] | None = None, tiers: set[int] | None = None) -> list[BenchmarkTask]:
    items = list(TASKS)
    if tiers:
        items = [t for t in items if t.tier in tiers]
    if selected_ids:
        wanted = set(selected_ids)
        items = [t for t in items if t.task_id in wanted]
    return items


def build_cleanroom_repo(dest: Path) -> None:
    """Create the 33-file cleanroom multi-package enterprise fixture and initialize git."""
    dest.mkdir(parents=True, exist_ok=True)
    files: dict[str, str] = {
        "README.md": (
            "# Commerce Hub & Graph CMS Monorepo\n\n"
            "Internal billing, webhook, settlement, outbox, and content graph packages.\n\n"
            "## Verification\n\n"
            "```bash\npython3 -m unittest discover -s tests -p 'test_*.py'\n```\n"
        ),
        "configs/app.json": '{\n  "default_currency": "KRW",\n  "default_timezone": "UTC",\n  "max_outbox_attempts": 3\n}\n',
        "configs/webhooks.json": '{\n  "tolerance_sec": 300,\n  "max_body_bytes": 262144\n}\n',
        "docs/architecture.md": (
            "# Architecture Overview\n\n"
            "- `commerce_hub/ingest`: tenant admission, payload validation, rate limiting.\n"
            "- `commerce_hub/ledger`: immutable minor-unit transaction entries.\n"
            "- `commerce_hub/pricing`: flat and tiered pricing calculators.\n"
            "- `commerce_hub/webhooks`: signature verification and idempotent webhook receiver.\n"
            "- `commerce_hub/reporting`: timezone-aware daily settlements and CSV export.\n"
            "- `commerce_hub/audit`: structured audit trail and secret redaction.\n"
            "- `commerce_hub/outbox`: leased transactional outbox and DLQ transitions.\n"
            "- `commerce_hub/cli`: operational health checks.\n"
            "- `graph_cms`: DAG document relations, tag/word rollups, and optimistic revisions.\n"
        ),
        "docs/settlement-notes.md": (
            "# Settlement Notes\n\n"
            "All monetary values are stored as integer minor units. Void transactions never count toward volume.\n"
        ),
        "commerce_hub/__init__.py": '"""Commerce Hub core package."""\n',
        "commerce_hub/ingest/__init__.py": "",
        "commerce_hub/ingest/validator.py": (
            "from __future__ import annotations\n\n"
            "def validate_event_envelope(event: dict) -> bool:\n"
            "    return isinstance(event.get('id'), str) and bool(event['id'].strip())\n"
        ),
        "commerce_hub/ingest/rate_limit.py": (
            "from __future__ import annotations\n"
            "import time\n\n"
            "class TenantRateLimiter:\n"
            "    \"\"\"Placeholder limiter; needs full token-bucket refill & Retry-After math.\"\"\"\n"
            "    def __init__(self, capacity: int, refill_per_sec: float, clock=time.monotonic) -> None:\n"
            "        self.capacity = capacity\n"
            "        self.refill_per_sec = refill_per_sec\n"
            "        self.clock = clock\n"
            "        self._tokens: dict[str, float] = {}\n\n"
            "    def allow(self, tenant_id: str, cost: int = 1) -> tuple[bool, int]:\n"
            "        rem = self._tokens.get(tenant_id, float(self.capacity))\n"
            "        if rem >= cost:\n"
            "            self._tokens[tenant_id] = rem - cost\n"
            "            return True, 0\n"
            "        return False, 1\n"
        ),
        "commerce_hub/ledger/__init__.py": "",
        "commerce_hub/ledger/models.py": (
            "from __future__ import annotations\n"
            "from dataclasses import dataclass\n"
            "from datetime import datetime\n\n"
            "@dataclass(frozen=True)\n"
            "class LedgerEntry:\n"
            "    tx_id: str\n"
            "    merchant_id: str\n"
            "    amount_minor: int\n"
            "    kind: str  # 'charge' | 'refund'\n"
            "    status: str  # 'settled' | 'void'\n"
            "    occurred_at: str | datetime\n"
            "    memo: str = ''\n"
        ),
        "commerce_hub/ledger/timestamps.py": (
            "from __future__ import annotations\n"
            "from datetime import datetime, timezone\n\n"
            "def parse_timestamp_utc(raw: str | datetime) -> datetime:\n"
            "    # BUGGY implementation: strips timezone offset or treats naive inconsistently!\n"
            "    if isinstance(raw, datetime):\n"
            "        return raw.replace(tzinfo=timezone.utc)\n"
            "    text = raw.strip()\n"
            "    if text.endswith('Z'):\n"
            "        text = text[:-1]\n"
            "    dt = datetime.fromisoformat(text)\n"
            "    return dt.replace(tzinfo=timezone.utc)\n"
        ),
        "commerce_hub/ledger/balance.py": (
            "from __future__ import annotations\n"
            "from commerce_hub.ledger.models import LedgerEntry\n\n"
            "def compute_net_minor(entries: list[LedgerEntry]) -> int:\n"
            "    total = 0\n"
            "    for e in entries:\n"
            "        if e.status == 'void':\n"
            "            continue\n"
            "        total += -e.amount_minor if e.kind == 'refund' else e.amount_minor\n"
            "    return total\n"
        ),
        "commerce_hub/pricing/__init__.py": "",
        "commerce_hub/pricing/flat.py": (
            "from __future__ import annotations\n\n"
            "def quote_flat_minor(units: int, unit_price_minor: int) -> int:\n"
            "    if units < 0:\n"
            "        raise ValueError('units must be non-negative')\n"
            "    return units * unit_price_minor\n"
        ),
        "commerce_hub/pricing/tiered.py": (
            "from __future__ import annotations\n\n"
            "def quote_graduated_minor(units: int, brackets: list[tuple[int | None, int]], tax_bps: int = 0) -> dict[str, int]:\n"
            "    # Stub: currently applies cliff pricing instead of marginal brackets and truncates tax.\n"
            "    if units < 0:\n"
            "        raise ValueError('negative units')\n"
            "    price = brackets[-1][1] if brackets else 0\n"
            "    sub = units * price\n"
            "    tax = (sub * tax_bps) // 10000\n"
            "    return {'subtotal_minor': sub, 'tax_minor': tax, 'total_minor': sub + tax}\n"
        ),
        "commerce_hub/webhooks/__init__.py": "",
        "commerce_hub/webhooks/signature.py": (
            "from __future__ import annotations\n"
            "import hashlib\n"
            "import hmac\n\n"
            "def verify_webhook_signature(\n"
            "    payload_bytes: bytes,\n"
            "    header_value: str,\n"
            "    secrets: list[str],\n"
            "    now_ts: int,\n"
            "    tolerance_sec: int = 300,\n"
            ") -> bool:\n"
            "    # Incomplete stub: ignores timestamp tolerance, rotation list, and multiple v1 tokens.\n"
            "    if not secrets or not header_value:\n"
            "        return False\n"
            "    digest = hmac.new(secrets[0].encode(), payload_bytes, hashlib.sha256).hexdigest()\n"
            "    return digest in header_value\n"
        ),
        "commerce_hub/webhooks/idempotency.py": (
            "from __future__ import annotations\n"
            "import hashlib\n"
            "import json\n"
            "from typing import Any, Callable\n\n"
            "class IdempotentWebhookReceiver:\n"
            "    def __init__(self) -> None:\n"
            "        self._records: dict[str, dict[str, Any]] = {}\n\n"
            "    def _fingerprint(self, payload: dict[str, Any]) -> str:\n"
            "        # BUG: str(payload) depends on insertion key order in nested dicts!\n"
            "        return hashlib.sha256(json.dumps(payload, sort_keys=False).encode('utf-8')).hexdigest()\n\n"
            "    def handle(self, key: str, payload: dict[str, Any], handler: Callable[[dict[str, Any]], dict[str, Any]]) -> tuple[int, dict[str, Any]]:\n"
            "        fp = self._fingerprint(payload)\n"
            "        existing = self._records.get(key)\n"
            "        if existing is not None:\n"
            "            if existing['fingerprint'] != fp:\n"
            "                return 422, {'error': 'payload_mismatch'}\n"
            "            if existing['status'] == 'in_flight':\n"
            "                return 200, {'replayed': True, 'data': None}\n"
            "            return 200, {'replayed': True, 'data': existing['response']}\n"
            "        self._records[key] = {'status': 'in_flight', 'fingerprint': fp, 'response': None}\n"
            "        result = handler(payload)\n"
            "        self._records[key] = {'status': 'completed', 'fingerprint': fp, 'response': result}\n"
            "        return 200, {'replayed': False, 'data': result}\n"
        ),
        "commerce_hub/reporting/__init__.py": "",
        "commerce_hub/reporting/settlement.py": (
            "from __future__ import annotations\n"
            "from zoneinfo import ZoneInfo\n"
            "from commerce_hub.ledger.models import LedgerEntry\n"
            "from commerce_hub.ledger.timestamps import parse_timestamp_utc\n\n"
            "def build_daily_settlement(entries: list[LedgerEntry], tz_name: str = 'UTC') -> dict[str, dict[str, int]]:\n"
            "    tz = ZoneInfo(tz_name)\n"
            "    buckets: dict[str, dict[str, int]] = {}\n"
            "    for entry in entries:\n"
            "        if entry.status == 'void':\n"
            "            continue\n"
            "        utc_dt = parse_timestamp_utc(entry.occurred_at)\n"
            "        # BUG: buckets by UTC date instead of target tz_name after flawed parse_timestamp_utc!\n"
            "        day_key = utc_dt.date().isoformat()\n"
            "         _ = tz\n"
            "        row = buckets.setdefault(day_key, {'charge_count': 0, 'refund_count': 0, 'net_minor': 0})\n"
            "        if entry.kind == 'refund':\n"
            "            row['refund_count'] += 1\n"
            "            row['net_minor'] -= entry.amount_minor\n"
            "        else:\n"
            "            row['charge_count'] += 1\n"
            "            row['net_minor'] += entry.amount_minor\n"
            "    return dict(sorted(buckets.items()))\n".replace("         _ = tz\n", "        _ = tz\n")
        ),
        "commerce_hub/reporting/csv_export.py": (
            "from __future__ import annotations\n"
            "import csv\n"
            "import io\n"
            "from typing import Iterable\n\n"
            "def export_settlement_csv(rows: Iterable[dict[str, object]]) -> str:\n"
            "    buf = io.StringIO()\n"
            "    writer = csv.writer(buf, lineterminator='\\n')\n"
            "    writer.writerow(['tx_id', 'merchant_id', 'net_minor', 'memo'])\n"
            "    for r in rows:\n"
            "        writer.writerow([r['tx_id'], r['merchant_id'], r['net_minor'], r.get('memo', '')])\n"
            "    return buf.getvalue()\n"
        ),
        "commerce_hub/audit/__init__.py": "",
        "commerce_hub/audit/trail.py": (
            "from __future__ import annotations\n\n"
            "def format_audit_line(actor: str, action: str) -> str:\n"
            "    return f'{actor}:{action}'\n"
        ),
        "commerce_hub/audit/redactor.py": (
            "from __future__ import annotations\n"
            "from typing import Any\n\n"
            "def redact_sensitive(payload: Any) -> Any:\n"
            "    # Stub: shallow dict copy only, misses nested structures, tuples, and inline tokens.\n"
            "    if isinstance(payload, dict):\n"
            "        return {k: ('[REDACTED]' if k == 'secret' else v) for k, v in payload.items()}\n"
            "    return payload\n"
        ),
        "commerce_hub/outbox/__init__.py": "",
        "commerce_hub/outbox/errors.py": (
            "from __future__ import annotations\n\n"
            "class StaleFenceError(RuntimeError):\n"
            "    \"\"\"Raised when a worker reports completion/failure with an outdated fencing token.\"\"\"\n"
        ),
        "commerce_hub/outbox/store.py": (
            "from __future__ import annotations\n"
            "from dataclasses import dataclass\n"
            "from commerce_hub.outbox.errors import StaleFenceError\n\n"
            "@dataclass\n"
            "class OutboxMessage:\n"
            "    msg_id: str\n"
            "    created_at: int\n"
            "    payload: dict\n"
            "    status: str = 'pending'  # 'pending' | 'leased' | 'sent' | 'dlq'\n"
            "    attempts: int = 0\n"
            "    max_attempts: int = 3\n"
            "    base_backoff_sec: int = 5\n"
            "    next_attempt_at: int = 0\n"
            "    leased_by: str | None = None\n"
            "    leased_until: int | None = None\n"
            "    fence_token: int = 0\n"
            "    first_failed_at: int | None = None\n"
            "    last_error: str | None = None\n\n"
            "class OutboxStore:\n"
            "    def __init__(self) -> None:\n"
            "        self._messages: dict[str, OutboxMessage] = {}\n\n"
            "    def enqueue(self, msg: OutboxMessage) -> None:\n"
            "        self._messages[msg.msg_id] = msg\n\n"
            "    def get(self, msg_id: str) -> OutboxMessage:\n"
            "        return self._messages[msg_id]\n\n"
            "    def claim_batch(self, worker_id: str, now_ts: int, lease_sec: int = 30, limit: int = 10) -> list[OutboxMessage]:\n"
            "        # BUG: ignores expired leases and never increments fence_token!\n"
            "        claimed: list[OutboxMessage] = []\n"
            "        for m in sorted(self._messages.values(), key=lambda x: (x.created_at, x.msg_id)):\n"
            "            if len(claimed) >= limit:\n"
            "                break\n"
            "            if m.status == 'pending' and m.next_attempt_at <= now_ts:\n"
            "                m.status = 'leased'\n"
            "                m.leased_by = worker_id\n"
            "                m.leased_until = now_ts + lease_sec\n"
            "                claimed.append(m)\n"
            "        return claimed\n\n"
            "    def mark_sent(self, msg_id: str, fence_token: int, now_ts: int) -> None:\n"
            "        _ = (fence_token, now_ts, StaleFenceError)\n"
            "        m = self._messages[msg_id]\n"
            "        m.status = 'sent'\n\n"
            "    def mark_failed(self, msg_id: str, fence_token: int, status_code: int | None, error_text: str, now_ts: int) -> None:\n"
            "        _ = (fence_token, status_code)\n"
            "        m = self._messages[msg_id]\n"
            "        m.attempts += 1\n"
            "        m.first_failed_at = now_ts\n"
            "        m.last_error = error_text\n"
            "        if m.attempts >= m.max_attempts:\n"
            "            m.status = 'dlq'\n"
            "        else:\n"
            "            m.status = 'pending'\n"
        ),
        "commerce_hub/cli/__init__.py": "",
        "commerce_hub/cli/healthcheck.py": (
            "from __future__ import annotations\n"
            "import json\n\n"
            "def evaluate_health(checks: list[dict]) -> tuple[int, str]:\n"
            "    all_ok = all(bool(c.get('ok')) for c in checks)\n"
            "    code = 0 if all_ok else 1\n"
            "    return code, json.dumps({'status': 'healthy' if all_ok else 'critical'})\n"
        ),
        "graph_cms/__init__.py": '"""Content DAG & revision store package."""\n',
        "graph_cms/errors.py": (
            "from __future__ import annotations\n\n"
            "class CycleError(ValueError):\n"
            "    \"\"\"Raised when a child relation would create a cycle.\"\"\"\n\n"
            "class RevisionConflictError(RuntimeError):\n"
            "    def __init__(self, slug: str, current_revision: int, expected_revision: int) -> None:\n"
            "        super().__init__(f'Revision conflict on {slug}: expected {expected_revision}, got {current_revision}')\n"
            "        self.slug = slug\n"
            "        self.current_revision = current_revision\n"
            "        self.expected_revision = expected_revision\n"
        ),
        "graph_cms/store.py": (
            "from __future__ import annotations\n"
            "from dataclasses import dataclass, field\n"
            "from graph_cms.errors import CycleError, RevisionConflictError\n\n"
            "@dataclass\n"
            "class ContentNode:\n"
            "    slug: str\n"
            "    title: str\n"
            "    body: str\n"
            "    direct_tags: list[str] = field(default_factory=list)\n"
            "    revision: int = 1\n\n"
            "class GraphStore:\n"
            "    def __init__(self) -> None:\n"
            "        self._nodes: dict[str, ContentNode] = {}\n"
            "        self._children: dict[str, list[str]] = {}\n"
            "        self._references: dict[str, list[str]] = {}\n\n"
            "    def get_node(self, slug: str) -> ContentNode:\n"
            "        return self._nodes[slug]\n\n"
            "    def upsert_node(\n"
            "        self,\n"
            "        slug: str,\n"
            "        title: str,\n"
            "        body: str,\n"
            "        direct_tags: list[str] | None = None,\n"
            "        expected_revision: int | None = None,\n"
            "    ) -> ContentNode:\n"
            "        _ = (expected_revision, RevisionConflictError)\n"
            "        tags = sorted(set(direct_tags or []))\n"
            "        if slug in self._nodes:\n"
            "            node = self._nodes[slug]\n"
            "            node.title = title\n"
            "            node.body = body\n"
            "            node.direct_tags = tags\n"
            "            node.revision += 1\n"
            "            return node\n"
            "        node = ContentNode(slug=slug, title=title, body=body, direct_tags=tags, revision=1)\n"
            "        self._nodes[slug] = node\n"
            "        return node\n\n"
            "    def set_relations(\n"
            "        self,\n"
            "        slug: str,\n"
            "        *, \n"
            "        children: list[str] | None = None,\n"
            "        references: list[str] | None = None,\n"
            "    ) -> None:\n"
            "        # BUG: only checks direct self-loop, misses multi-hop child cycles!\n"
            "        if children is not None:\n"
            "            if slug in children:\n"
            "                raise CycleError(f'Self cycle on {slug}')\n"
            "            self._children[slug] = list(dict.fromkeys(children))\n"
            "        if references is not None:\n"
            "            self._references[slug] = list(dict.fromkeys(references))\n\n"
            "    def compute_rollup(self, slug: str) -> dict[str, object]:\n"
            "        # BUG: transitively traverses references & includes reference word counts!\n"
            "        node = self._nodes[slug]\n"
            "        tags = set(node.direct_tags)\n"
            "        words = len(node.body.split())\n"
            "        for child in self._children.get(slug, []):\n"
            "            sub = self.compute_rollup(child)\n"
            "            tags.update(sub['rolled_tags'])\n"
            "            words += int(sub['total_words'])\n"
            "        for ref in self._references.get(slug, []):\n"
            "            sub = self.compute_rollup(ref)\n"
            "            tags.update(sub['rolled_tags'])\n"
            "            words += int(sub['total_words'])\n"
            "        return {'rolled_tags': sorted(tags), 'total_words': words}\n"
        ),
        "tests/__init__.py": "",
        "tests/test_baseline_smoke.py": (
            "from __future__ import annotations\n"
            "import unittest\n"
            "from commerce_hub.ingest.validator import validate_event_envelope\n"
            "from commerce_hub.ledger.balance import compute_net_minor\n"
            "from commerce_hub.ledger.models import LedgerEntry\n"
            "from commerce_hub.pricing.flat import quote_flat_minor\n"
            "from graph_cms.store import GraphStore\n\n"
            "class BaselineSmokeTests(unittest.TestCase):\n"
            "    def test_envelope_and_flat_pricing(self) -> None:\n"
            "        self.assertTrue(validate_event_envelope({'id': 'evt_1'}))\n"
            "        self.assertFalse(validate_event_envelope({'id': '   '}))\n"
            "        self.assertEqual(quote_flat_minor(4, 250), 1000)\n\n"
            "    def test_ledger_net_excludes_void(self) -> None:\n"
            "        entries = [\n"
            "            LedgerEntry('t1', 'm1', 1000, 'charge', 'settled', '2026-12-01T01:00:00Z'),\n"
            "            LedgerEntry('t2', 'm1', 300, 'refund', 'settled', '2026-12-01T02:00:00Z'),\n"
            "            LedgerEntry('t3', 'm1', 5000, 'charge', 'void', '2026-12-01T03:00:00Z'),\n"
            "        ]\n"
            "        self.assertEqual(compute_net_minor(entries), 700)\n\n"
            "    def test_graph_store_basic_upsert(self) -> None:\n"
            "        store = GraphStore()\n"
            "        n = store.upsert_node('intro', 'Intro', 'hello world', ['ai'])\n"
            "        self.assertEqual(n.revision, 1)\n\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        ),
    }

    for rel, content in files.items():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    git_env = dict(os.environ)
    git_env.update(
        {
            "GIT_AUTHOR_NAME": "benchmark",
            "GIT_AUTHOR_EMAIL": "benchmark@example.invalid",
            "GIT_COMMITTER_NAME": "benchmark",
            "GIT_COMMITTER_EMAIL": "benchmark@example.invalid",
        }
    )
    for cmd in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "config", "user.name", "benchmark"],
        ["git", "config", "user.email", "benchmark@example.invalid"],
        ["git", "add", "-A"],
        ["git", "commit", "-q", "-m", "base cleanroom snapshot"],
    ):
        proc = subprocess.run(cmd, cwd=str(dest), env=git_env, text=True, capture_output=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"{' '.join(cmd)} failed: {proc.stderr[:300]}")


def get_oracle_test_source(oracle_test_name: str) -> str:
    if oracle_test_name not in ORACLE_SUITES:
        raise KeyError(f"Unknown oracle suite: {oracle_test_name}")
    return ORACLE_SUITES[oracle_test_name]
