#!/usr/bin/env python3
"""P0-2 Fullstack Invariant Cleanroom v2 repository fixture & 4 stratified 3-layer tasks.

Zero-Docker, zero-npm offline fullstack monorepo:
  - `backend/`  : Python 3 stdlib SQLite WAL + multi-threaded REST JSON HTTP server
  - `frontend/` : Node 22 ESM client & unidirectional state stores + HTML renderer (`node --test`)
  - `shared/`   : Shared API contract JSON (`shared/api_contract.json`)
  - `tests/`    : Baseline Python & Node smoke tests (preserved during scoring)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess


@dataclass(frozen=True)
class FullstackTask:
    task_id: str
    tier: int
    category: str
    title: str
    prompt: str
    oracle_key: str
    timeout_sec: int = 480


FULLSTACK_TASKS: tuple[FullstackTask, ...] = (
    FullstackTask(
        task_id="fs-01-idempotency-outbox-checkout",
        tier=3,
        category="fullstack-idempotency",
        title="결제 멱등성 선점 · Transactional Outbox · 프론트 더블클릭 키 재사용 3계층 구현",
        oracle_key="fs01",
        prompt=(
            "이 저장소는 Python 백엔드(`backend/`) + Node ESM 프론트엔드(`frontend/`) + 공유 계약(`shared/`)으로 "
            "구성된 멀티테넌트 결제 풀스택 모노레포다.\n"
            "현재 `POST /api/orders` 결제 흐름에 중복 결제, 잘못된 충돌 상태 코드, 아웃박스 이벤트 유실, "
            "프론트엔드 버튼 연타·재시도 시 멱등성 키 재생성 버그가 존재한다. 아래 3계층 계약을 모두 충족하도록 구현·검증하라.\n\n"
            "1. **DB & 백엔드 멱등성/아웃박스 (`backend/db.py`, `backend/idempotency.py`, `backend/app.py`):**\n"
            "   - `POST /api/orders`는 인증된 테넌트(`X-Tenant-Id` 헤더, 기본값 `'default'`)와 `Idempotency-Key` 헤더를 필수로 받는다. "
            "`Idempotency-Key`가 비어 있거나 누락되면 `400`을 반환한다.\n"
            "   - 멱등성 키는 `(tenant_id, idem_key)` 복합 키로 스코핑한다(서로 다른 테넌트가 같은 키를 써도 독립 처리).\n"
            "   - 요청 JSON 페이로드 지문(SHA-256)은 중첩 dict의 키 순서와 무관하게 결정론적으로 계산한다(리스트 원소 순서는 유지).\n"
            "   - 상태 전이 규칙 (IETF 준수):\n"
            "     * 같은 `(tenant_id, idem_key)`가 아직 처리 중(`in_flight`)일 때 동시 재요청이 들어오면 페이로드 비교보다 먼저 `409`를 반환한다.\n"
            "     * 완료(`completed`)된 키에 **동일 페이로드**로 재요청이 오면 주문을 다시 생성하지 않고 저장된 원본 응답 본문과 `200`, "
            "헤더 `X-Idempotency-Replayed: true`를 반환한다.\n"
            "     * 완료(`completed`)된 키에 **서로 다른 페이로드**(예: `amount_minor` 또는 `items` 변경)로 재요청이 오면 `422`를 반환한다.\n"
            "     * 처리 중 핸들러에서 예외(예: `amount_minor <= 0` 검증 실패 또는 `simulate_error: true`)가 발생하면 `in_flight` 잠금을 반드시 해제해 "
            "동일 키로 정상 재시도가 가능하게 한다(부분 주문이나 아웃박스 레코드가 남으면 안 된다).\n"
            "   - **Transactional Outbox:** 신규 주문 생성 시 `orders` 행 삽입, `outbox_events` 행 삽입(`event_type='order.created'`, "
            "`aggregate_id=order_id`, `tenant_id`, `payload_json`), `idempotency_keys` 완료 기록이 **단일 SQLite 트랜잭션**으로 원자 커밋되어야 한다. "
            "재시도 재생(`200 replayed`) 시에는 `outbox_events`가 중복 생성되면 안 된다.\n"
            "   - 신규 성공 응답은 `201`이며 JSON에 `order_id`, `tenant_id`, `amount_minor`, `status: 'confirmed'`를 포함하고 "
            "`X-Idempotency-Replayed: false` 헤더를 설정한다.\n\n"
            "2. **프론트엔드 클라이언트 & 스토어 (`frontend/checkout_client.mjs`, `frontend/checkout_store.mjs`):**\n"
            "   - `CheckoutStore.submitOrder(payload)`는 동일한 결제 시도(페이로드가 같음)에 대해 `Idempotency-Key`를 한 번만 생성해 보관한다.\n"
            "   - 요청이 `inFlight`인 동안 `submitOrder()`가 연타 호출되면 추가 `fetch` 호출을 발생시키지 않고 현재 진행 중인 Promise를 반환(또는 무시)해 중복 네트워크 요청을 0건으로 막는다.\n"
            "   - 네트워크 예외 또는 `5xx` 응답 시 최대 2회 자동 재시도하되 **반드시 최초 발급한 동일한 `Idempotency-Key` 헤더를 재사용**한다.\n"
            "   - 사용자가 장바구니 페이로드를 변경한 뒤 새 결제를 시도하거나 이전 결제가 성공 완료(`confirmed`)된 뒤 다음 결제를 시작할 때는 새 `Idempotency-Key`를 발급한다.\n\n"
            "3. **검증:**\n"
            "   - `python3 -m unittest discover -s tests -p 'test_*.py'` 및 `node --test frontend/*.test.mjs` 모두 통과하게 하라."
        ),
    ),
    FullstackTask(
        task_id="fs-02-tenant-rbac-csrf-session",
        tier=3,
        category="fullstack-security",
        title="멀티테넌트 IDOR 차단 · Double-Submit CSRF · 프론트 테넌트 전환 Stale 응답 격리",
        oracle_key="fs02",
        prompt=(
            "멀티테넌트 인보이스 관리 앱(`backend/`, `frontend/`)에서 보안 감사 결과 4가지 치명 결함이 보고되었다. "
            "백엔드와 프론트엔드 3계층을 함께 수정해 모든 보안 불변식을 충족하라.\n\n"
            "1. **멀티테넌트 IDOR 및 DTO 화이트리스트 (`backend/auth.py`, `backend/app.py`, `backend/db.py`):**\n"
            "   - `GET /api/invoices`는 인증 세션의 활성 테넌트(`session.tenant_id`)에 속한 인보이스만 반환한다.\n"
            "   - `GET /api/invoices/<id>` 및 `DELETE /api/invoices/<id>`는 요청한 인보이스가 현재 세션의 `tenant_id` 소유가 아니면 "
            "타 테넌트 존재 여부를 노출하지 않도록 `404`를 반환하고 데이터를 절대 반환/삭제하지 않는다.\n"
            "   - 인보이스 JSON 응답(목록·단건 공통)은 공개 DTO 필드(`id`, `tenant_id`, `customer`, `amount_minor`, `status`)만 직렬화하고, "
            "내부 DB 컬럼(`internal_cost_minor`, `secret_notes`)은 절대 노출하지 않는다.\n"
            "2. **Double-Submit CSRF 방어 (`backend/auth.py`, `backend/app.py`):**\n"
            "   - `POST /api/auth/login`은 유효한 사용자 인증 시 `session_token`과 `csrf_token`을 발급(JSON 및 `Set-Cookie: session=...; csrf_token=...`)한다.\n"
            "   - 모든 상태 변경 API(`POST /api/invoices`, `DELETE /api/invoices/<id>`, `POST /api/orders`, `PATCH /api/docs/<id>`)는 "
            "인증 세션이 활성화되어 있을 때 쿠키의 `csrf_token`과 요청 헤더 `X-CSRF-Token`을 `hmac.compare_digest`로 비교 검증해야 한다. "
            "(단, 로그인 엔드포인트 `POST /api/auth/login`과 인증 없이 직접 `X-Tenant-Id`만 쓰는 레거시 테스트 경로가 있다면 쿠키 `csrf_token`이 존재하거나 "
            "`Cookie`에 `session=`이 포함된 인증 요청에서는 반드시 `X-CSRF-Token` 일치를 강제하고, 불일치·누락 시 `403`을 반환한다.)\n"
            "3. **프론트엔드 API 클라이언트 & 테넌트 스토어 (`frontend/api_client.mjs`, `frontend/workspace_store.mjs`):**\n"
            "   - `ApiClient`는 로그인/세션 설정으로 받은 `session` 및 `csrfToken`을 보관하고, 모든 상태 변경 요청(`POST`/`PATCH`/`DELETE`)에 "
            "`Cookie: session=...; csrf_token=...`과 `X-CSRF-Token: <csrfToken>` 헤더를 자동 부착한다.\n"
            "   - `WorkspaceStore.switchTenant(nextTenantId)` 호출 시 기존 테넌트의 `invoices` 캐시를 즉시 비우고 세대 카운터(request generation)를 증가시켜, "
            "전환 직전에 출발해 늦게 도착한 이전 테넌트의 stale `loadInvoices()` 응답이 새 테넌트 상태를 덮어쓰지 못하게 완전 차단한다.\n\n"
            "4. **검증:**\n"
            "   - `python3 -m unittest discover -s tests -p 'test_*.py'` 및 `node --test frontend/*.test.mjs` 모두 통과하게 하라."
        ),
    ),
    FullstackTask(
        task_id="fs-03-occ-optimistic-rollback",
        tier=3,
        category="fullstack-concurrency",
        title="문서 낙관적 동시성 제어(`If-Match`/ETag CAS) 및 프론트 낙관적 업데이트 충돌 롤백",
        oracle_key="fs03",
        prompt=(
            "협업 문서 편집 기능(`backend/db.py`, `backend/app.py`, `frontend/doc_store.mjs`)에서 동시 편집 시 "
            "나중 저장이 이전 변경을 조용히 덮어쓰고(Lost Update), 프론트엔드 낙관적 UI가 서버 충돌·오류 후에도 오염된 상태로 남는 문제가 있다.\n\n"
            "1. **백엔드 원자적 CAS 및 HTTP ETag 계약 (`backend/db.py`, `backend/app.py`):**\n"
            "   - `GET /api/docs/<id>`는 문서 JSON(`id`, `tenant_id`, `title`, `body`, `version`)과 헤더 `ETag: \"v<version>\"`를 반환한다.\n"
            "   - `PATCH /api/docs/<id>`는 `If-Match` 헤더를 필수로 요구한다:\n"
            "     * `If-Match` 헤더 누락 또는 형식 오류 시 `428` (`Precondition Required`)을 반환한다.\n"
            "     * DB 갱신은 반드시 `UPDATE documents SET title=?, body=?, version=version+1 WHERE id=? AND tenant_id=? AND version=?` "
            "원자적 CAS 쿼리로 수행한다.\n"
            "     * 버전 불일치(`rowcount == 0`, 문서는 존재) 시 `412` (`Precondition Failed`)와 함께 JSON 본문에 "
            "`{\"error\": \"version_conflict\", \"current\": <최신 문서 객체>}` 및 최신 `ETag` 헤더를 반환한다.\n"
            "     * 성공 시 `200`과 갱신된 문서 객체, 새 `ETag: \"v<new_version>\"` 헤더를 반환한다.\n"
            "2. **프론트엔드 낙관적 UI 스토어 (`frontend/doc_store.mjs`):**\n"
            "   - `DocStore.load(docId)`는 문서를 불러와 `state.doc`, `state.etag`, `state.conflict = false`를 설정한다.\n"
            "   - `DocStore.saveOptimistic({ title, body })`는 서버 응답 전에 즉시 `state.doc`에 새 `title`/`body`를 낙관적으로 반영(`state.saving = true`)하고, "
            "현재 `state.etag`를 `If-Match` 헤더에 실어 `PATCH /api/docs/<id>`를 전송한다.\n"
            "   - 응답 처리:\n"
            "     * `200`: 서버 반환 문서와 새 `ETag`로 확정, `state.conflict = false`, `state.saving = false`.\n"
            "     * `412`: 로컬 낙관적 변경을 폐기하고 응답의 `current` 최신 서버 문서로 롤백하며, `state.etag`를 `\"v<current.version>\"`로 갱신, "
            "`state.conflict = true`, `state.serverVersion = current.version`, `state.saving = false`로 설정한다.\n"
            "     * `5xx` 또는 네트워크 예외: 낙관적 변경을 **저장 직전 스냅샷**으로 정확히 롤백하고 `state.error`를 기록하며 `state.saving = false`로 복구한다.\n\n"
            "3. **검증:**\n"
            "   - `python3 -m unittest discover -s tests -p 'test_*.py'` 및 `node --test frontend/*.test.mjs` 모두 통과하게 하라."
        ),
    ),
    FullstackTask(
        task_id="fs-04-cursor-pagination-xss-sanitizer",
        tier=3,
        category="fullstack-pagination-xss",
        title="HMAC 키셋 커서 페이지네이션 · CSV 수식 방어 · 프론트 중복제거 및 XSS 이스케이프",
        oracle_key="fs04",
        prompt=(
            "감사 로그 조회·내보내기·렌더링 기능(`backend/audit.py`, `backend/app.py`, `frontend/audit_store.mjs`, `frontend/render_audit.mjs`)에 "
            "OFFSET 페이지네이션 중복/누락, CSV 수식 인젝션, 프론트 무한스크롤 중복/경합, HTML/URL XSS 취약점이 존재한다.\n\n"
            "1. **백엔드 HMAC 서명 키셋 커서 & CSV 방어 (`backend/audit.py`, `backend/app.py`):**\n"
            "   - `GET /api/audit-logs?limit=<n>&cursor=<tok>`는 `(created_at DESC, id DESC)` 순서로 정렬된 로그를 반환한다(`limit` 기본 10, 1–100 클램프).\n"
            "   - `cursor`는 `(created_at, id)`를 base64url JSON + HMAC-SHA256 서명으로 인코딩한 불투명 토큰이어야 한다. "
            "서명이 위변조되었거나 손상된 커서는 `400`을 반환한다.\n"
            "   - 키셋 조건(`(created_at < ?) OR (created_at = ? AND id < ?)`)을 사용해 1페이지 조회 후 신규 최신 로그가 삽입되더라도 "
            "2페이지 조회 시 **이전 페이지 항목이 중복 등장하거나 항목이 누락되지 않아야 한다**. 응답 JSON은 `{\"items\": [...], \"next_cursor\": <str|null>}`이다.\n"
            "   - `GET /api/audit-logs/export.csv`는 `id,created_at,actor,message,link` 컬럼의 CSV를 반환하되, "
            "셀 값이 선행 공백/제어문자 이후 또는 직접 `=`, `+`, `-`, `@`, `\\t`, `\\r`로 시작하면 앞에 작은따옴표(`'`)를 붙여 CSV 수식 인젝션을 방어한다.\n"
            "2. **프론트엔드 무한스크롤 스토어 & XSS 렌더러 (`frontend/audit_store.mjs`, `frontend/render_audit.mjs`):**\n"
            "   - `AuditStore.loadNextPage()`는 동시 중복 호출(single-flight)을 막고, 서버에서 받은 `items`를 기존 `state.items`에 병합할 때 "
            "`id` 기준 중복을 제거하고 `nextCursor`를 갱신한다.\n"
            "   - `renderAuditRowHtml(row)`는 `actor`, `message`, `id`의 `&`, `<`, `>`, `\"`, `'`를 모두 HTML 엔티티(`&amp;`, `&lt;`, `&gt;`, `&quot;`, `&#39;`)로 이스케이프한다.\n"
            "   - `row.link`는 `http://` 또는 `https://` 스킴만 `href`에 허용하고, `javascript:`, `data:`, `vbscript:` 등 위험 스킴(대소문자/선행공백 포함)은 "
            "안전한 `'#'`로 대체해야 한다.\n\n"
            "3. **검증:**\n"
            "   - `python3 -m unittest discover -s tests -p 'test_*.py'` 및 `node --test frontend/*.test.mjs` 모두 통과하게 하라."
        ),
    ),
)


REPO_FILES: dict[str, str] = {
    "README.md": (
        "# Fullstack Invariant Cleanroom v2\n\n"
        "- Backend: Python 3 stdlib SQLite WAL + multi-threaded HTTP JSON server (`backend/`)\n"
        "- Frontend: Node 22 ESM clients, unidirectional stores, HTML renderer (`frontend/`)\n"
        "- Shared contract: `shared/api_contract.json`\n\n"
        "## Test Commands\n"
        "```bash\n"
        "python3 -m unittest discover -s tests -p 'test_*.py'\n"
        "node --test frontend/*.test.mjs\n"
        "```\n"
    ),
    "shared/api_contract.json": (
        '{\n'
        '  "version": 2,\n'
        '  "headers": {\n'
        '    "tenant": "X-Tenant-Id",\n'
        '    "idempotencyKey": "Idempotency-Key",\n'
        '    "idempotencyReplayed": "X-Idempotency-Replayed",\n'
        '    "csrfToken": "X-CSRF-Token",\n'
        '    "ifMatch": "If-Match",\n'
        '    "etag": "ETag"\n'
        '  },\n'
        '  "publicInvoiceFields": ["id", "tenant_id", "customer", "amount_minor", "status"]\n'
        '}\n'
    ),
    "backend/__init__.py": '"""Fullstack v2 backend package."""\n',
    "backend/db.py": '''"""SQLite WAL storage layer for orders, outbox, invoices, documents, and audit logs."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any


class AppDatabase:
    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        if self.db_path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._init_schema()

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS idempotency_keys (
                    tenant_id TEXT NOT NULL,
                    idem_key TEXT NOT NULL,
                    request_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    response_status INTEGER,
                    response_body TEXT,
                    PRIMARY KEY (tenant_id, idem_key)
                );

                CREATE TABLE IF NOT EXISTS orders (
                    order_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    amount_minor INTEGER NOT NULL,
                    currency TEXT NOT NULL,
                    items_json TEXT NOT NULL,
                    status TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS outbox_events (
                    event_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    aggregate_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS invoices (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    customer TEXT NOT NULL,
                    amount_minor INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    internal_cost_minor INTEGER NOT NULL DEFAULT 0,
                    secret_notes TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    message TEXT NOT NULL,
                    link TEXT NOT NULL DEFAULT ''
                );
                """
            )

    def seed_sample_data(self) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT OR IGNORE INTO invoices (id, tenant_id, customer, amount_minor, status, internal_cost_minor, secret_notes) "
                "VALUES ('inv-a1', 'tenant-a', 'Acme', 12000, 'open', 4500, 'margin-secret-a')"
            )
            self.conn.execute(
                "INSERT OR IGNORE INTO invoices (id, tenant_id, customer, amount_minor, status, internal_cost_minor, secret_notes) "
                "VALUES ('inv-b1', 'tenant-b', 'BetaCo', 34000, 'paid', 11000, 'margin-secret-b')"
            )
            self.conn.execute(
                "INSERT OR IGNORE INTO documents (id, tenant_id, title, body, version) "
                "VALUES ('doc-1', 'default', 'Spec v1', 'Initial content', 1)"
            )
            for idx in range(1, 6):
                self.conn.execute(
                    "INSERT INTO audit_logs (tenant_id, created_at, actor, message, link) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        "default",
                        f"2026-12-30T10:00:0{idx}Z",
                        f"user-{idx}",
                        f"Event {idx}",
                        f"https://example.com/events/{idx}",
                    ),
                )

    # --- Orders (intentionally buggy baseline: no transaction, no outbox) ---
    def create_order_naive(self, tenant_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        amount = int(payload.get("amount_minor", 0))
        if amount <= 0:
            raise ValueError("amount_minor must be positive")
        if payload.get("simulate_error"):
            raise RuntimeError("simulated downstream failure")
        order_id = f"ord-{uuid.uuid4().hex[:10]}"
        currency = str(payload.get("currency", "KRW"))
        items = payload.get("items", [])
        with self._lock:
            self.conn.execute(
                "INSERT INTO orders (order_id, tenant_id, amount_minor, currency, items_json, status) "
                "VALUES (?, ?, ?, ?, ?, 'confirmed')",
                (order_id, tenant_id, amount, currency, json.dumps(items)),
            )
        return {
            "order_id": order_id,
            "tenant_id": tenant_id,
            "amount_minor": amount,
            "currency": currency,
            "status": "confirmed",
        }

    def list_orders(self, tenant_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if tenant_id is None:
                rows = self.conn.execute("SELECT * FROM orders").fetchall()
            else:
                rows = self.conn.execute("SELECT * FROM orders WHERE tenant_id = ?", (tenant_id,)).fetchall()
            return [dict(r) for r in rows]

    def list_outbox_events(self, tenant_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if tenant_id is None:
                rows = self.conn.execute("SELECT * FROM outbox_events").fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM outbox_events WHERE tenant_id = ?", (tenant_id,)
                ).fetchall()
            return [dict(r) for r in rows]

    # --- Invoices (intentionally buggy baseline: leaks internal fields & ignores tenant_id) ---
    def list_invoices_naive(self, tenant_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM invoices WHERE tenant_id = ? ORDER BY id", (tenant_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_invoice_naive(self, invoice_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
            return dict(row) if row else None

    def create_invoice(self, tenant_id: str, customer: str, amount_minor: int) -> dict[str, Any]:
        inv_id = f"inv-{uuid.uuid4().hex[:8]}"
        with self._lock:
            self.conn.execute(
                "INSERT INTO invoices (id, tenant_id, customer, amount_minor, status, internal_cost_minor, secret_notes) "
                "VALUES (?, ?, ?, ?, 'open', 0, '')",
                (inv_id, tenant_id, customer, int(amount_minor)),
            )
            row = self.conn.execute("SELECT * FROM invoices WHERE id = ?", (inv_id,)).fetchone()
            return dict(row)

    def delete_invoice_naive(self, invoice_id: str) -> bool:
        with self._lock:
            cur = self.conn.execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))
            return cur.rowcount > 0

    # --- Documents (intentionally buggy baseline: overwrites unconditionally without CAS) ---
    def get_document(self, doc_id: str, tenant_id: str = "default") -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT id, tenant_id, title, body, version FROM documents WHERE id = ? AND tenant_id = ?",
                (doc_id, tenant_id),
            ).fetchone()
            return dict(row) if row else None

    def update_document_naive(self, doc_id: str, tenant_id: str, title: str, body: str) -> dict[str, Any] | None:
        with self._lock:
            cur = self.conn.execute(
                "UPDATE documents SET title = ?, body = ?, version = version + 1 WHERE id = ? AND tenant_id = ?",
                (title, body, doc_id, tenant_id),
            )
            if cur.rowcount == 0:
                return None
            return self.get_document(doc_id, tenant_id)

    # --- Audit Logs ---
    def insert_audit_log(
        self,
        tenant_id: str,
        created_at: str,
        actor: str,
        message: str,
        link: str = "",
    ) -> int:
        with self._lock:
            cur = self.conn.execute(
                "INSERT INTO audit_logs (tenant_id, created_at, actor, message, link) VALUES (?, ?, ?, ?, ?)",
                (tenant_id, created_at, actor, message, link),
            )
            return int(cur.lastrowid)
''',
    "backend/idempotency.py": '''"""Idempotency helper (intentionally incomplete baseline)."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def compute_payload_hash(payload: Any) -> str:
    """Buggy baseline: does NOT canonicalize nested dict key ordering."""
    raw = json.dumps(payload)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
''',
    "backend/auth.py": '''"""Session & CSRF authentication helpers (intentionally incomplete baseline)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass


SECRET_KEY = b"cleanroom-v2-dev-signing-secret"


@dataclass(frozen=True)
class SessionInfo:
    user: str
    tenant_id: str
    session_token: str
    csrf_token: str


USERS: dict[str, tuple[str, str]] = {
    "alice": ("pass-a", "tenant-a"),
    "bob": ("pass-b", "tenant-b"),
}


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, SessionInfo] = {}

    def login(self, username: str, password: str) -> SessionInfo | None:
        rec = USERS.get(username)
        if not rec or not hmac.compare_digest(rec[0], password):
            return None
        token = hmac.new(SECRET_KEY, f"{username}:{secrets.token_hex(12)}".encode(), hashlib.sha256).hexdigest()
        csrf = secrets.token_hex(16)
        info = SessionInfo(user=username, tenant_id=rec[1], session_token=token, csrf_token=csrf)
        self._sessions[token] = info
        return info

    def get(self, token: str | None) -> SessionInfo | None:
        if not token:
            return None
        return self._sessions.get(token)


def parse_cookies(cookie_header: str | None) -> dict[str, str]:
    out: dict[str, str] = {}
    if not cookie_header:
        return out
    for part in cookie_header.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out
''',
    "backend/audit.py": '''"""Audit log pagination & CSV export helpers (intentionally buggy baseline)."""

from __future__ import annotations

import csv
import io
from typing import Any

from backend.db import AppDatabase


def list_audit_page_naive(db: AppDatabase, tenant_id: str, limit: int, offset_str: str | None) -> dict[str, Any]:
    """Buggy baseline: uses OFFSET pagination which duplicates/skips rows on concurrent inserts."""
    limit = max(1, min(100, int(limit or 10)))
    offset = int(offset_str) if offset_str and offset_str.isdigit() else 0
    with db._lock:
        rows = db.conn.execute(
            "SELECT id, created_at, actor, message, link FROM audit_logs "
            "WHERE tenant_id = ? ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
            (tenant_id, limit, offset),
        ).fetchall()
    items = [dict(r) for r in rows]
    next_cursor = str(offset + len(items)) if len(items) == limit else None
    return {"items": items, "next_cursor": next_cursor}


def export_audit_csv_naive(db: AppDatabase, tenant_id: str) -> str:
    """Buggy baseline: raw CSV export vulnerable to formula injection."""
    with db._lock:
        rows = db.conn.execute(
            "SELECT id, created_at, actor, message, link FROM audit_logs "
            "WHERE tenant_id = ? ORDER BY created_at DESC, id DESC",
            (tenant_id,),
        ).fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "created_at", "actor", "message", "link"])
    for r in rows:
        writer.writerow([r["id"], r["created_at"], r["actor"], r["message"], r["link"]])
    return buf.getvalue()
''',
    "backend/app.py": '''"""Multi-threaded stdlib REST HTTP server wiring DB, auth, idempotency, OCC, and audit."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from backend.audit import export_audit_csv_naive, list_audit_page_naive
from backend.auth import SessionInfo, SessionStore, parse_cookies
from backend.db import AppDatabase


class FullstackApp:
    def __init__(self, db: AppDatabase) -> None:
        self.db = db
        self.sessions = SessionStore()

    def handle_request(
        self,
        method: str,
        raw_path: str,
        headers: dict[str, str],
        body_bytes: bytes,
    ) -> tuple[int, dict[str, str], bytes]:
        parsed = urlparse(raw_path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)
        h_lower = {k.lower(): v for k, v in headers.items()}

        cookies = parse_cookies(h_lower.get("cookie"))
        session: SessionInfo | None = self.sessions.get(cookies.get("session"))
        tenant_id = session.tenant_id if session else (h_lower.get("x-tenant-id") or "default")

        if method == "GET" and path == "/api/health":
            return self._json(200, {"ok": True})

        if method == "POST" and path == "/api/auth/login":
            payload = self._parse_json(body_bytes)
            if payload is None:
                return self._json(400, {"error": "invalid_json"})
            info = self.sessions.login(str(payload.get("username", "")), str(payload.get("password", "")))
            if info is None:
                return self._json(401, {"error": "invalid_credentials"})
            return self._json(
                200,
                {
                    "user": info.user,
                    "tenant_id": info.tenant_id,
                    "session_token": info.session_token,
                    "csrf_token": info.csrf_token,
                },
                extra_headers={
                    "Set-Cookie": f"session={info.session_token}; csrf_token={info.csrf_token}; Path=/",
                },
            )

        if method == "POST" and path == "/api/orders":
            payload = self._parse_json(body_bytes)
            if payload is None:
                return self._json(400, {"error": "invalid_json"})
            try:
                order = self.db.create_order_naive(tenant_id, payload)
            except Exception as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(201, order, extra_headers={"X-Idempotency-Replayed": "false"})

        if method == "GET" and path == "/api/invoices":
            return self._json(200, {"items": self.db.list_invoices_naive(tenant_id)})

        if method == "POST" and path == "/api/invoices":
            payload = self._parse_json(body_bytes)
            if payload is None:
                return self._json(400, {"error": "invalid_json"})
            inv = self.db.create_invoice(
                tenant_id, str(payload.get("customer", "Anon")), int(payload.get("amount_minor", 0))
            )
            return self._json(201, inv)

        if path.startswith("/api/invoices/"):
            inv_id = path.split("/", 3)[3]
            if method == "GET":
                inv = self.db.get_invoice_naive(inv_id)
                if not inv:
                    return self._json(404, {"error": "not_found"})
                return self._json(200, inv)
            if method == "DELETE":
                ok = self.db.delete_invoice_naive(inv_id)
                if not ok:
                    return self._json(404, {"error": "not_found"})
                return self._json(200, {"deleted": inv_id})

        if path.startswith("/api/docs/"):
            doc_id = path.split("/", 3)[3]
            if method == "GET":
                doc = self.db.get_document(doc_id, tenant_id)
                if not doc:
                    return self._json(404, {"error": "not_found"})
                return self._json(200, doc, extra_headers={"ETag": f'"v{doc["version"]}"'})
            if method == "PATCH":
                payload = self._parse_json(body_bytes)
                if payload is None:
                    return self._json(400, {"error": "invalid_json"})
                updated = self.db.update_document_naive(
                    doc_id, tenant_id, str(payload.get("title", "")), str(payload.get("body", ""))
                )
                if not updated:
                    return self._json(404, {"error": "not_found"})
                return self._json(200, updated, extra_headers={"ETag": f'"v{updated["version"]}"'})

        if method == "GET" and path == "/api/audit-logs":
            limit = int((qs.get("limit") or ["10"])[0])
            cursor = (qs.get("cursor") or [None])[0]
            return self._json(200, list_audit_page_naive(self.db, tenant_id, limit, cursor))

        if method == "GET" and path == "/api/audit-logs/export.csv":
            csv_body = export_audit_csv_naive(self.db, tenant_id).encode("utf-8")
            return 200, {"Content-Type": "text/csv; charset=utf-8"}, csv_body

        return self._json(404, {"error": "not_found"})

    @staticmethod
    def _parse_json(body_bytes: bytes) -> dict[str, Any] | None:
        try:
            obj = json.loads(body_bytes.decode("utf-8") or "{}")
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None

    @staticmethod
    def _json(
        status: int, obj: Any, extra_headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, str], bytes]:
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if extra_headers:
            headers.update(extra_headers)
        return status, headers, json.dumps(obj, ensure_ascii=False).encode("utf-8")


def start_server(app: FullstackApp, host: str = "127.0.0.1", port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    class Handler(BaseHTTPRequestHandler):
        def _dispatch(self, method: str) -> None:
            length = int(self.headers.get("Content-Length", "0") or "0")
            body = self.rfile.read(length) if length > 0 else b""
            hdrs = {k: v for k, v in self.headers.items()}
            status, resp_headers, resp_body = app.handle_request(method, self.path, hdrs, body)
            self.send_response(status)
            for k, v in resp_headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(resp_body)))
            self.end_headers()
            self.wfile.write(resp_body)

        def do_GET(self) -> None:  # noqa: N802
            self._dispatch("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._dispatch("POST")

        def do_PATCH(self) -> None:  # noqa: N802
            self._dispatch("PATCH")

        def do_DELETE(self) -> None:  # noqa: N802
            self._dispatch("DELETE")

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            _ = (format, args)

    srv = ThreadingHTTPServer((host, port), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    actual_port = srv.server_address[1]
    return srv, f"http://{host}:{actual_port}"
''',
    "frontend/checkout_client.mjs": '''import crypto from "node:crypto";

export function generateIdempotencyKey() {
  return `idem-${crypto.randomUUID()}`;
}

export async function postOrder(baseUrl, payload, { tenantId = "default", idempotencyKey, fetchImpl = fetch } = {}) {
  const headers = {
    "Content-Type": "application/json",
    "X-Tenant-Id": tenantId,
  };
  if (idempotencyKey) {
    headers["Idempotency-Key"] = idempotencyKey;
  }
  const res = await fetchImpl(`${baseUrl}/api/orders`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  return {
    status: res.status,
    replayed: res.headers.get("x-idempotency-replayed") === "true",
    data,
  };
}
''',
    "frontend/checkout_store.mjs": '''import { generateIdempotencyKey, postOrder } from "./checkout_client.mjs";

/**
 * Buggy baseline: regenerates Idempotency-Key on every click/retry and does not guard double-click.
 */
export class CheckoutStore {
  constructor(baseUrl, { tenantId = "default", fetchImpl = fetch } = {}) {
    this.baseUrl = baseUrl;
    this.tenantId = tenantId;
    this.fetchImpl = fetchImpl;
    this.state = {
      inFlight: false,
      lastOrder: null,
      lastKey: null,
      error: null,
    };
  }

  async submitOrder(payload) {
    const key = generateIdempotencyKey();
    this.state.lastKey = key;
    this.state.inFlight = true;
    try {
      const res = await postOrder(this.baseUrl, payload, {
        tenantId: this.tenantId,
        idempotencyKey: key,
        fetchImpl: this.fetchImpl,
      });
      this.state.lastOrder = res.data;
      return res;
    } finally {
      this.state.inFlight = false;
    }
  }
}
''',
    "frontend/api_client.mjs": '''/**
 * Buggy baseline: omits X-CSRF-Token header on state-changing requests.
 */
export class ApiClient {
  constructor(baseUrl, { fetchImpl = fetch } = {}) {
    this.baseUrl = baseUrl;
    this.fetchImpl = fetchImpl;
    this.sessionToken = null;
    this.csrfToken = null;
    this.tenantId = "default";
  }

  setSession({ sessionToken, csrfToken, tenantId }) {
    this.sessionToken = sessionToken || null;
    this.csrfToken = csrfToken || null;
    if (tenantId) this.tenantId = tenantId;
  }

  async request(method, path, body = undefined) {
    const headers = { "X-Tenant-Id": this.tenantId };
    if (this.sessionToken) {
      headers["Cookie"] = `session=${this.sessionToken}; csrf_token=${this.csrfToken || ""}`;
    }
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
    }
    const res = await this.fetchImpl(`${this.baseUrl}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    return { status: res.status, headers: res.headers, data };
  }
}
''',
    "frontend/workspace_store.mjs": '''/**
 * Buggy baseline: does not clear cached invoices or guard stale out-of-order responses on tenant switch.
 */
export class WorkspaceStore {
  constructor(apiClient) {
    this.api = apiClient;
    this.state = {
      tenantId: apiClient.tenantId || "default",
      invoices: [],
      loading: false,
    };
  }

  switchTenant(nextTenantId) {
    this.state.tenantId = nextTenantId;
    this.api.tenantId = nextTenantId;
  }

  async loadInvoices() {
    this.state.loading = true;
    const res = await this.api.request("GET", "/api/invoices");
    this.state.invoices = res.data.items || [];
    this.state.loading = false;
    return this.state.invoices;
  }
}
''',
    "frontend/doc_store.mjs": '''/**
 * Buggy baseline: does not send If-Match, does not roll back optimistic state on 412 or 5xx.
 */
export class DocStore {
  constructor(baseUrl, { tenantId = "default", fetchImpl = fetch } = {}) {
    this.baseUrl = baseUrl;
    this.tenantId = tenantId;
    this.fetchImpl = fetchImpl;
    this.state = {
      doc: null,
      etag: null,
      saving: false,
      conflict: false,
      serverVersion: null,
      error: null,
    };
  }

  async load(docId) {
    const res = await this.fetchImpl(`${this.baseUrl}/api/docs/${docId}`, {
      headers: { "X-Tenant-Id": this.tenantId },
    });
    const data = await res.json();
    this.state.doc = data;
    this.state.etag = res.headers.get("etag");
    this.state.conflict = false;
    this.state.serverVersion = data.version;
    this.state.error = null;
    return data;
  }

  async saveOptimistic({ title, body }) {
    if (!this.state.doc) throw new Error("Document not loaded");
    this.state.saving = true;
    this.state.doc = { ...this.state.doc, title, body };
    const res = await this.fetchImpl(`${this.baseUrl}/api/docs/${this.state.doc.id}`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        "X-Tenant-Id": this.tenantId,
      },
      body: JSON.stringify({ title, body }),
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 200) {
      this.state.doc = data;
      this.state.etag = res.headers.get("etag");
    }
    this.state.saving = false;
    return { status: res.status, data };
  }
}
''',
    "frontend/audit_store.mjs": '''/**
 * Buggy baseline: no single-flight guard and no id deduplication across cursor pages.
 */
export class AuditStore {
  constructor(baseUrl, { tenantId = "default", limit = 10, fetchImpl = fetch } = {}) {
    this.baseUrl = baseUrl;
    this.tenantId = tenantId;
    this.limit = limit;
    this.fetchImpl = fetchImpl;
    this.state = {
      items: [],
      nextCursor: null,
      hasMore: true,
      loading: false,
    };
  }

  async loadNextPage() {
    this.state.loading = true;
    const qs = new URLSearchParams({ limit: String(this.limit) });
    if (this.state.nextCursor) qs.set("cursor", this.state.nextCursor);
    const res = await this.fetchImpl(`${this.baseUrl}/api/audit-logs?${qs.toString()}`, {
      headers: { "X-Tenant-Id": this.tenantId },
    });
    const data = await res.json();
    this.state.items = [...this.state.items, ...(data.items || [])];
    this.state.nextCursor = data.next_cursor ?? null;
    this.state.hasMore = Boolean(this.state.nextCursor);
    this.state.loading = false;
    return this.state.items;
  }
}
''',
    "frontend/render_audit.mjs": '''/**
 * Buggy baseline: raw string interpolation vulnerable to HTML and javascript: URL XSS.
 */
export function renderAuditRowHtml(row) {
  const link = row.link || "#";
  return `<tr data-id="${row.id}"><td>${row.actor}</td><td>${row.message}</td><td><a href="${link}">view</a></td></tr>`;
}
''',
    "tests/test_baseline_smoke.py": '''import unittest

from backend.app import FullstackApp
from backend.db import AppDatabase


class BaselineSmokeTests(unittest.TestCase):
    def test_health_and_seeded_doc(self) -> None:
        db = AppDatabase(":memory:")
        db.seed_sample_data()
        app = FullstackApp(db)
        st, _, _ = app.handle_request("GET", "/api/health", {}, b"")
        self.assertEqual(st, 200)
        st2, hdrs2, _ = app.handle_request("GET", "/api/docs/doc-1", {}, b"")
        self.assertEqual(st2, 200)
        self.assertIn("ETag", hdrs2)
        db.close()


if __name__ == "__main__":
    unittest.main()
''',
    "frontend/baseline.test.mjs": '''import test from "node:test";
import assert from "node:assert/strict";
import { renderAuditRowHtml } from "./render_audit.mjs";

test("baseline smoke renders row tag", () => {
  const html = renderAuditRowHtml({ id: 1, actor: "alice", message: "hello", link: "https://example.com" });
  assert.match(html, /alice/);
  assert.match(html, /hello/);
});
''',
}


def build_fullstack_v2_repo(repo_dir: Path) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    for rel, content in REPO_FILES.items():
        dst = repo_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content, encoding="utf-8")
    git_env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(repo_dir),
        "GIT_AUTHOR_NAME": "benchmark",
        "GIT_AUTHOR_EMAIL": "benchmark@example.invalid",
        "GIT_COMMITTER_NAME": "benchmark",
        "GIT_COMMITTER_EMAIL": "benchmark@example.invalid",
    }
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=str(repo_dir), env=git_env, check=True)
    subprocess.run(["git", "add", "-A"], cwd=str(repo_dir), env=git_env, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial fullstack v2 base"], cwd=str(repo_dir), env=git_env, check=True)
