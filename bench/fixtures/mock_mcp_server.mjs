#!/usr/bin/env node
/**
 * Deterministic zero-dependency local stdio MCP server (JSON-RPC 2.0) for Exp 10 (3D).
 * Exposes 3 enterprise service namespaces x 8 tools = 24 realistic tools with large noisy payloads
 * to benchmark `exposure: "direct"` vs `exposure: "codemode"` fairly.
 *
 * Usage:
 *   node mock_mcp_server.mjs <svc_repos|svc_telemetry|svc_billing>
 *   node mock_mcp_server.mjs --dump-oracle
 */

import readline from "node:readline";

// ---------------------------------------------------------------------------
// Deterministic synthetic enterprise dataset (100% reproducible, zero randomness)
// ---------------------------------------------------------------------------

const SERVICES = [
  { id: "svc-auth", name: "auth-gateway", owner: "team-identity", tier: "critical", repo: "acme/auth-gateway", runtime: "go1.23" },
  { id: "svc-checkout", name: "checkout-api", owner: "team-payments", tier: "critical", repo: "acme/checkout-api", runtime: "node22" },
  { id: "svc-ledger", name: "ledger-core", owner: "team-payments", tier: "critical", repo: "acme/ledger-core", runtime: "rust1.84" },
  { id: "svc-webhooks", name: "webhook-dispatcher", owner: "team-platform", tier: "high", repo: "acme/webhook-dispatcher", runtime: "go1.23" },
  { id: "svc-search", name: "catalog-search", owner: "team-discovery", tier: "standard", repo: "acme/catalog-search", runtime: "python3.12" },
  { id: "svc-notify", name: "notification-hub", owner: "team-platform", tier: "standard", repo: "acme/notification-hub", runtime: "node22" },
];

const TENANTS = [
  { tenant_id: "ten-001", name: "Aurora Retail", plan: "enterprise", region: "us-east-1", unit_rate_usd: 0.0025 },
  { tenant_id: "ten-002", name: "Boreal Logistics", plan: "enterprise", region: "eu-west-1", unit_rate_usd: 0.0030 },
  { tenant_id: "ten-003", name: "Cinder Health", plan: "enterprise", region: "us-west-2", unit_rate_usd: 0.0020 },
  { tenant_id: "ten-004", name: "Driftwood Media", plan: "growth", region: "us-east-1", unit_rate_usd: 0.0040 },
  { tenant_id: "ten-005", name: "Equinox FinTech", plan: "enterprise", region: "ap-northeast-1", unit_rate_usd: 0.0022 },
  { tenant_id: "ten-006", name: "Fjord Energy", plan: "growth", region: "eu-central-1", unit_rate_usd: 0.0035 },
  { tenant_id: "ten-007", name: "Granite Bio", plan: "enterprise", region: "us-west-2", unit_rate_usd: 0.0028 },
  { tenant_id: "ten-008", name: "Helios Travel", plan: "growth", region: "eu-west-1", unit_rate_usd: 0.0032 },
  { tenant_id: "ten-009", name: "Indigo Cloud", plan: "enterprise", region: "us-east-1", unit_rate_usd: 0.0018 },
  { tenant_id: "ten-010", name: "Juniper Gaming", plan: "growth", region: "ap-northeast-1", unit_rate_usd: 0.0038 },
  { tenant_id: "ten-011", name: "Kestrel Robotics", plan: "enterprise", region: "us-west-2", unit_rate_usd: 0.0024 },
  { tenant_id: "ten-012", name: "Lumen Commerce", plan: "enterprise", region: "eu-central-1", unit_rate_usd: 0.0026 },
];

// SLA contracts: max_error_rate_pct & credit_pct_of_monthly_invoice
const SLA_CONTRACTS = {
  "ten-001": { tenant_id: "ten-001", max_error_rate_pct: 0.50, credit_pct: 10 },
  "ten-002": { tenant_id: "ten-002", max_error_rate_pct: 0.30, credit_pct: 15 },
  "ten-003": { tenant_id: "ten-003", max_error_rate_pct: 0.40, credit_pct: 12 },
  "ten-004": { tenant_id: "ten-004", max_error_rate_pct: 1.50, credit_pct: 5 },
  "ten-005": { tenant_id: "ten-005", max_error_rate_pct: 0.25, credit_pct: 20 },
  "ten-006": { tenant_id: "ten-006", max_error_rate_pct: 1.20, credit_pct: 5 },
  "ten-007": { tenant_id: "ten-007", max_error_rate_pct: 0.60, credit_pct: 10 },
  "ten-008": { tenant_id: "ten-008", max_error_rate_pct: 1.00, credit_pct: 8 },
  "ten-009": { tenant_id: "ten-009", max_error_rate_pct: 0.35, credit_pct: 15 },
  "ten-010": { tenant_id: "ten-010", max_error_rate_pct: 1.40, credit_pct: 5 },
  "ten-011": { tenant_id: "ten-011", max_error_rate_pct: 0.45, credit_pct: 10 },
  "ten-012": { tenant_id: "ten-012", max_error_rate_pct: 0.30, credit_pct: 18 },
};

// Error telemetry per tenant (requests & 5xx errors in December window).
// Exact 3 SLA breaches: ten-002 (0.42% > 0.30%), ten-005 (0.55% > 0.25%), ten-012 (0.38% > 0.30%)
const TENANT_TRAFFIC = {
  "ten-001": { total_requests: 200000, error_5xx: 420 },  // 0.21% <= 0.50%
  "ten-002": { total_requests: 150000, error_5xx: 630 },  // 0.42% > 0.30% -> BREACH
  "ten-003": { total_requests: 180000, error_5xx: 360 },  // 0.20% <= 0.40%
  "ten-004": { total_requests: 90000, error_5xx: 900 },   // 1.00% <= 1.50%
  "ten-005": { total_requests: 220000, error_5xx: 1210 }, // 0.55% > 0.25% -> BREACH
  "ten-006": { total_requests: 80000, error_5xx: 640 },   // 0.80% <= 1.20%
  "ten-007": { total_requests: 140000, error_5xx: 560 },  // 0.40% <= 0.60%
  "ten-008": { total_requests: 110000, error_5xx: 880 },  // 0.80% <= 1.00%
  "ten-009": { total_requests: 250000, error_5xx: 500 },  // 0.20% <= 0.35%
  "ten-010": { total_requests: 95000, error_5xx: 950 },   // 1.00% <= 1.40%
  "ten-011": { total_requests: 160000, error_5xx: 480 },  // 0.30% <= 0.45%
  "ten-012": { total_requests: 200000, error_5xx: 760 },  // 0.38% > 0.30% -> BREACH
};

// Billing usage + invoices + credits.
// Exact 3 overbilled invoices (billed_total_usd > expected_usd):
//   inv-202612-003 (+45.00), inv-202612-007 (+120.50), inv-202612-011 (+84.00)
const TENANT_USAGE = {
  "ten-001": { api_calls: 240000, storage_gb: 120, storage_rate_usd: 0.25 },
  "ten-002": { api_calls: 300000, storage_gb: 200, storage_rate_usd: 0.25 },
  "ten-003": { api_calls: 400000, storage_gb: 160, storage_rate_usd: 0.25 },
  "ten-004": { api_calls: 120000, storage_gb: 80, storage_rate_usd: 0.25 },
  "ten-005": { api_calls: 500000, storage_gb: 300, storage_rate_usd: 0.25 },
  "ten-006": { api_calls: 150000, storage_gb: 100, storage_rate_usd: 0.25 },
  "ten-007": { api_calls: 350000, storage_gb: 220, storage_rate_usd: 0.25 },
  "ten-008": { api_calls: 175000, storage_gb: 90, storage_rate_usd: 0.25 },
  "ten-009": { api_calls: 600000, storage_gb: 400, storage_rate_usd: 0.25 },
  "ten-010": { api_calls: 110000, storage_gb: 60, storage_rate_usd: 0.25 },
  "ten-011": { api_calls: 450000, storage_gb: 240, storage_rate_usd: 0.25 },
  "ten-012": { api_calls: 500000, storage_gb: 280, storage_rate_usd: 0.25 },
};

const CREDIT_ADJUSTMENTS = {
  "ten-001": [{ id: "crd-101", amount_usd: 25.0, reason: "annual-loyalty-rebate", period: "2026-12" }],
  "ten-002": [],
  "ten-003": [{ id: "crd-103", amount_usd: 40.0, reason: "migration-credit", period: "2026-12" }],
  "ten-004": [],
  "ten-005": [{ id: "crd-105", amount_usd: 50.0, reason: "prepaid-tier-discount", period: "2026-12" }],
  "ten-006": [],
  "ten-007": [{ id: "crd-107", amount_usd: 35.0, reason: "promo-q4", period: "2026-12" }],
  "ten-008": [{ id: "crd-108", amount_usd: 15.0, reason: "onboarding-credit", period: "2026-12" }],
  "ten-009": [{ id: "crd-109", amount_usd: 80.0, reason: "committed-use-discount", period: "2026-12" }],
  "ten-010": [],
  "ten-011": [{ id: "crd-111", amount_usd: 60.0, reason: "enterprise-bundle", period: "2026-12" }],
  "ten-012": [{ id: "crd-112", amount_usd: 70.0, reason: "volume-discount", period: "2026-12" }],
};

const OVERBILL_DELTAS = {
  "ten-003": 45.0,
  "ten-007": 120.5,
  "ten-011": 84.0,
};

function round2(n) {
  return Math.round(n * 100) / 100;
}

const INVOICES = TENANTS.map((t) => {
  const u = TENANT_USAGE[t.tenant_id];
  const apiCharge = round2(u.api_calls * t.unit_rate_usd);
  const storageCharge = round2(u.storage_gb * u.storage_rate_usd);
  const credits = round2((CREDIT_ADJUSTMENTS[t.tenant_id] || []).reduce((acc, c) => acc + c.amount_usd, 0));
  const expectedTotal = round2(apiCharge + storageCharge - credits);
  const overbill = OVERBILL_DELTAS[t.tenant_id] || 0;
  const billedTotal = round2(expectedTotal + overbill);
  const num = t.tenant_id.split("-")[1];
  return {
    invoice_id: `inv-202612-${num}`,
    tenant_id: t.tenant_id,
    period: "2026-12",
    status: "issued",
    billed_total_usd: billedTotal,
    line_items: [
      { sku: "API_CALLS", description: "Metered API Requests", quantity: u.api_calls, unit_price_usd: t.unit_rate_usd, subtotal_usd: apiCharge },
      { sku: "STORAGE_GB", description: "Object & Event Storage", quantity: u.storage_gb, unit_price_usd: u.storage_rate_usd, subtotal_usd: storageCharge },
      ...(credits > 0 ? [{ sku: "CREDIT_APPLIED", description: "Account Credit Adjustments", quantity: 1, unit_price_usd: -credits, subtotal_usd: -credits }] : []),
      ...(overbill > 0 ? [{ sku: "LEGACY_SURCHARGE_BUG", description: "Duplicate Metering Surcharge", quantity: 1, unit_price_usd: overbill, subtotal_usd: overbill }] : []),
    ],
    _expected_total_usd: expectedTotal,
    _overbill_usd: overbill,
  };
});

// Deployments & Incidents (Task 2: culprit is dep-014 on svc-checkout, PR #847, author "mira.chen", commit "9f4e2a1c", missing_required_review: true, affected_tenants: 4)
const DEPLOYMENTS = Array.from({ length: 18 }, (_, i) => {
  const idx = i + 1;
  const id = `dep-${String(idx).padStart(3, "0")}`;
  const svc = SERVICES[i % SERVICES.length];
  const isCulprit = idx === 14;
  return {
    deployment_id: id,
    service_id: isCulprit ? "svc-checkout" : svc.id,
    environment: "production",
    pr_number: isCulprit ? 847 : 820 + idx,
    commit_sha: isCulprit ? "9f4e2a1c" : `a${idx.toString(16).padStart(2, "0")}b7c${(idx * 7) % 10}d`,
    author: isCulprit ? "mira.chen" : ["alex.kim", "sam.patel", "jules.park", "dev.okafor"][i % 4],
    deployed_at: `2026-12-28T${String(6 + i).padStart(2, "0")}:15:00Z`,
    status: "succeeded",
    canary_passed: !isCulprit,
    rollback_available: true,
    metadata_pad: `pipeline=gh-actions-v4 runner=ubuntu-24.04 artifact=sha256:${id}-bundle-checksum-verified`,
  };
});

const INCIDENTS = [
  {
    incident_id: "inc-401",
    title: "Elevated catalog-search p95 latency during index compaction",
    service_id: "svc-search",
    severity: "sev3",
    started_at: "2026-12-28T09:10:00Z",
    status: "resolved",
    affected_tenants: ["ten-004"],
    summary: "Routine Lucene segment merge caused transient 180ms p95 bump.",
  },
  {
    incident_id: "inc-402",
    title: "Checkout idempotency cache panic causing HTTP 500 spike",
    service_id: "svc-checkout",
    severity: "sev1",
    started_at: "2026-12-28T19:22:00Z",
    status: "investigating",
    affected_tenants: ["ten-002", "ten-005", "ten-009", "ten-012"],
    summary: "Nil pointer dereference in checkout idempotency key parser immediately following dep-014 rollout.",
  },
  {
    incident_id: "inc-403",
    title: "Notification hub SMTP bounce retries",
    service_id: "svc-notify",
    severity: "sev4",
    started_at: "2026-12-28T21:05:00Z",
    status: "mitigated",
    affected_tenants: ["ten-008"],
    summary: "Downstream ISP greylisting for 4 minutes.",
  },
];

// Feature flags & Webhook retry storms (Task 3)
// Exact 4 endpoints suffering retry storms caused by unthrottled flag `ff_async_webhook_v2` (enabled + max_retries_per_min: null):
const FEATURE_FLAGS = [
  { flag_key: "ff_strict_jwt_alg", service_id: "svc-auth", enabled: true, rate_limit_rpm: 5000, owner: "team-identity" },
  { flag_key: "ff_async_webhook_v2", service_id: "svc-webhooks", enabled: true, rate_limit_rpm: null, owner: "team-platform", notes: "Unthrottled fan-out retry loop when partner returns 429/503" },
  { flag_key: "ff_checkout_fast_hash", service_id: "svc-checkout", enabled: true, rate_limit_rpm: 10000, owner: "team-payments" },
  { flag_key: "ff_search_vector_rerank", service_id: "svc-search", enabled: false, rate_limit_rpm: 2000, owner: "team-discovery" },
  { flag_key: "ff_ledger_batch_commit", service_id: "svc-ledger", enabled: true, rate_limit_rpm: 8000, owner: "team-payments" },
];

const STORM_ENDPOINTS = {
  "ten-002": { endpoint: "https://hooks.boreal-logistics.example/v2/events", wasted_retries: 4820, flag_key: "ff_async_webhook_v2" },
  "ten-005": { endpoint: "https://api.equinox-fintech.example/webhooks/settlement", wasted_retries: 7350, flag_key: "ff_async_webhook_v2" },
  "ten-009": { endpoint: "https://ingest.indigo-cloud.example/hooks/billing", wasted_retries: 3190, flag_key: "ff_async_webhook_v2" },
  "ten-012": { endpoint: "https://events.lumen-commerce.example/order-sync", wasted_retries: 6140, flag_key: "ff_async_webhook_v2" },
};

function generateWebhookDeliveries(tenantId) {
  const rows = [];
  const storm = STORM_ENDPOINTS[tenantId];
  // 18 normal deliveries + noisy headers/payload preview to simulate real MCP payload weight
  for (let i = 1; i <= 18; i++) {
    rows.push({
      delivery_id: `wh-${tenantId}-ok-${String(i).padStart(3, "0")}`,
      tenant_id: tenantId,
      endpoint: `https://normal.${tenantId}.example/hooks/default`,
      http_status: 200,
      attempt_count: 1,
      wasted_retries: 0,
      feature_flag: "ff_strict_jwt_alg",
      latency_ms: 42 + (i % 19),
      request_headers_preview: "X-Webhook-Signature: sha256=deadbeef; Content-Type: application/json; User-Agent: AcmeDispatcher/2.4",
    });
  }
  if (storm) {
    // Split storm across 4 batch failure records so naive sampling misses the exact sum
    const parts = [
      Math.floor(storm.wasted_retries * 0.30),
      Math.floor(storm.wasted_retries * 0.25),
      Math.floor(storm.wasted_retries * 0.25),
      0,
    ];
    parts[3] = storm.wasted_retries - parts[0] - parts[1] - parts[2];
    parts.forEach((wasted, idx) => {
      rows.push({
        delivery_id: `wh-${tenantId}-storm-${idx + 1}`,
        tenant_id: tenantId,
        endpoint: storm.endpoint,
        http_status: idx % 2 === 0 ? 429 : 503,
        attempt_count: wasted + 1,
        wasted_retries: wasted,
        feature_flag: storm.flag_key,
        latency_ms: 1450 + idx * 120,
        request_headers_preview: "X-Webhook-Retry-Storm: true; X-Feature-Flag: ff_async_webhook_v2; Content-Type: application/json",
      });
    });
  }
  return rows;
}

function generateErrorLogs(serviceId, limit = 60) {
  const entries = [];
  const cap = Math.min(Math.max(1, Number(limit) || 60), 120);
  for (let i = 1; i <= cap; i++) {
    const t = TENANTS[i % TENANTS.length];
    const isCulpritLog = serviceId === "svc-checkout" && i % 10 === 0;
    entries.push({
      ts: `2026-12-28T19:${String(20 + (i % 35)).padStart(2, "0")}:${String(i % 60).padStart(2, "0")}Z`,
      service_id: serviceId,
      level: isCulpritLog ? "ERROR" : i % 4 === 0 ? "WARN" : "INFO",
      tenant_id: t.tenant_id,
      deployment_id: isCulpritLog ? "dep-014" : `dep-${String((i % 13) + 1).padStart(3, "0")}`,
      commit_sha: isCulpritLog ? "9f4e2a1c" : "a01b7c7d",
      trace_id: `tr-${serviceId}-${String(i).padStart(4, "0")}`,
      message: isCulpritLog
        ? "panic: nil pointer dereference in idempotency.ParseHeader(dep-014 commit=9f4e2a1c)"
        : `routine health/request trace heartbeat seq=${i} region=${t.region} pool_idle=14 gc_ms=1.2`,
    });
  }
  return entries;
}

function computeOracle() {
  // Task 1: SLA breach refund audit
  const slaBreaches = TENANTS.map((t) => {
    const c = SLA_CONTRACTS[t.tenant_id];
    const tr = TENANT_TRAFFIC[t.tenant_id];
    const inv = INVOICES.find((x) => x.tenant_id === t.tenant_id);
    const errRatePct = round2((tr.error_5xx / tr.total_requests) * 100);
    if (errRatePct <= c.max_error_rate_pct) return null;
    return {
      tenant_id: t.tenant_id,
      error_rate_pct: errRatePct,
      sla_max_error_rate_pct: c.max_error_rate_pct,
      invoice_id: inv.invoice_id,
      billed_total_usd: inv.billed_total_usd,
      credit_pct: c.credit_pct,
      refund_usd: round2(inv.billed_total_usd * (c.credit_pct / 100)),
    };
  }).filter(Boolean).sort((a, b) => a.tenant_id.localeCompare(b.tenant_id));

  // Task 2: Bad deployment root-cause triage
  const badDeploy = {
    incident_id: "inc-402",
    service_id: "svc-checkout",
    deployment_id: "dep-014",
    pr_number: 847,
    commit_sha: "9f4e2a1c",
    author: "mira.chen",
    missing_required_review: true,
    affected_tenant_count: 4,
  };

  // Task 3: Webhook retry storm ranking
  const webhookStorms = Object.entries(STORM_ENDPOINTS)
    .map(([tenant_id, v]) => ({
      tenant_id,
      endpoint: v.endpoint,
      feature_flag: v.flag_key,
      wasted_retries: v.wasted_retries,
    }))
    .sort((a, b) => b.wasted_retries - a.wasted_retries);

  // Task 4: Phantom overbilling reconciliation
  const overbilled = INVOICES.filter((inv) => inv._overbill_usd > 0)
    .map((inv) => ({
      invoice_id: inv.invoice_id,
      tenant_id: inv.tenant_id,
      expected_total_usd: inv._expected_total_usd,
      billed_total_usd: inv.billed_total_usd,
      discrepancy_usd: inv._overbill_usd,
    }))
    .sort((a, b) => a.invoice_id.localeCompare(b.invoice_id));

  return {
    "mcp-t1-sla-breach": { breaches: slaBreaches, total_refund_usd: round2(slaBreaches.reduce((s, b) => s + b.refund_usd, 0)) },
    "mcp-t2-bad-deploy": badDeploy,
    "mcp-t3-webhook-storm": { culprit_flag: "ff_async_webhook_v2", storms: webhookStorms, total_wasted_retries: webhookStorms.reduce((s, x) => s + x.wasted_retries, 0) },
    "mcp-t4-phantom-billing": { overbilled_invoices: overbilled, total_discrepancy_usd: round2(overbilled.reduce((s, x) => s + x.discrepancy_usd, 0)) },
  };
}

if (process.argv.includes("--dump-oracle")) {
  process.stdout.write(JSON.stringify(computeOracle(), null, 2) + "\n");
  process.exit(0);
}

// ---------------------------------------------------------------------------
// 3 Namespaces x 8 Tools = 24 Tools Definitions & Handlers
// ---------------------------------------------------------------------------

const NAMESPACES = {
  svc_repos: {
    tools: [
      {
        name: "list_services",
        description: "List all registered production microservices with owner team, tier, repository, and runtime.",
        inputSchema: { type: "object", properties: { tier: { type: "string", description: "Optional tier filter (critical|high|standard)" } }, additionalProperties: false },
        handler: ({ tier } = {}) => ({ services: tier ? SERVICES.filter((s) => s.tier === tier) : SERVICES }),
      },
      {
        name: "get_service_config",
        description: "Return deployment configuration, health check endpoints, and concurrency settings for a service.",
        inputSchema: { type: "object", properties: { service_id: { type: "string", description: "Service identifier (e.g. svc-checkout)" } }, required: ["service_id"], additionalProperties: false },
        handler: ({ service_id }) => {
          const s = SERVICES.find((x) => x.id === service_id);
          if (!s) return { error: `Unknown service_id: ${service_id}` };
          return { ...s, replicas: s.tier === "critical" ? 12 : 4, healthcheck: "/healthz", timeout_ms: 5000, circuit_breaker: true };
        },
      },
      {
        name: "list_deployments",
        description: "List production deployments across services in chronological order with PR number, commit SHA, author, and canary status.",
        inputSchema: { type: "object", properties: { service_id: { type: "string", description: "Optional service_id filter" } }, additionalProperties: false },
        handler: ({ service_id } = {}) => ({ deployments: service_id ? DEPLOYMENTS.filter((d) => d.service_id === service_id) : DEPLOYMENTS }),
      },
      {
        name: "get_deployment_diff",
        description: "Fetch the file change summary and risk annotations for a specific deployment ID.",
        inputSchema: { type: "object", properties: { deployment_id: { type: "string", description: "Deployment ID (e.g. dep-014)" } }, required: ["deployment_id"], additionalProperties: false },
        handler: ({ deployment_id }) => {
          const d = DEPLOYMENTS.find((x) => x.deployment_id === deployment_id);
          if (!d) return { error: `Unknown deployment_id: ${deployment_id}` };
          if (deployment_id === "dep-014") {
            return {
              deployment_id,
              pr_number: d.pr_number,
              commit_sha: d.commit_sha,
              files_changed: ["internal/idempotency/parser.go", "internal/idempotency/cache.go"],
              risk_flags: ["nil_guard_removed", "canary_skipped_override"],
              diff_excerpt: "- if hdr == nil { return ErrMissingKey }\n+ key := hdr.Value // panic on nil header",
            };
          }
          return {
            deployment_id,
            pr_number: d.pr_number,
            commit_sha: d.commit_sha,
            files_changed: ["README.md", "config/metrics.yaml"],
            risk_flags: [],
            diff_excerpt: "+ metric_flush_interval_sec: 15",
          };
        },
      },
      {
        name: "list_pull_requests",
        description: "List merged pull requests for a service repository.",
        inputSchema: { type: "object", properties: { service_id: { type: "string", description: "Optional service_id filter" } }, additionalProperties: false },
        handler: ({ service_id } = {}) => ({
          pull_requests: DEPLOYMENTS.filter((d) => !service_id || d.service_id === service_id).map((d) => ({
            pr_number: d.pr_number,
            service_id: d.service_id,
            author: d.author,
            commit_sha: d.commit_sha,
            title: d.pr_number === 847 ? "Optimize checkout idempotency header fast-path" : `Routine maintenance PR #${d.pr_number}`,
            merged_at: d.deployed_at,
          })),
        }),
      },
      {
        name: "get_pr_reviews",
        description: "Inspect code review approvals, reviewer list, and policy bypass status for a pull request number.",
        inputSchema: { type: "object", properties: { pr_number: { type: "number", description: "Pull request number" } }, required: ["pr_number"], additionalProperties: false },
        handler: ({ pr_number }) => {
          const n = Number(pr_number);
          if (n === 847) {
            return { pr_number: 847, approvals: 0, reviewers: [], required_approvals: 2, missing_required_review: true, merge_method: "admin-bypass" };
          }
          return { pr_number: n, approvals: 2, reviewers: ["lead.eng", "staff.sre"], required_approvals: 2, missing_required_review: false, merge_method: "squash" };
        },
      },
      {
        name: "list_feature_flags",
        description: "List all production feature flags, owning service, enabled state, and configured rate limit (RPM).",
        inputSchema: { type: "object", properties: { service_id: { type: "string", description: "Optional service_id filter" } }, additionalProperties: false },
        handler: ({ service_id } = {}) => ({ feature_flags: service_id ? FEATURE_FLAGS.filter((f) => f.service_id === service_id) : FEATURE_FLAGS }),
      },
      {
        name: "search_commits",
        description: "Search recent commits by author or commit SHA prefix across deployment history.",
        inputSchema: { type: "object", properties: { query: { type: "string", description: "Author handle or commit SHA prefix" } }, required: ["query"], additionalProperties: false },
        handler: ({ query }) => {
          const q = String(query || "").toLowerCase();
          return { commits: DEPLOYMENTS.filter((d) => d.author.toLowerCase().includes(q) || d.commit_sha.toLowerCase().includes(q)) };
        },
      },
    ],
  },

  svc_telemetry: {
    tools: [
      {
        name: "list_incidents",
        description: "List active and recently resolved production incidents with severity, service, and affected tenant IDs.",
        inputSchema: { type: "object", properties: { severity: { type: "string", description: "Optional severity filter (sev1|sev2|sev3|sev4)" } }, additionalProperties: false },
        handler: ({ severity } = {}) => ({ incidents: severity ? INCIDENTS.filter((x) => x.severity === severity) : INCIDENTS }),
      },
      {
        name: "get_incident_detail",
        description: "Return full timeline, impacted tenants, and correlated deployment hints for a specific incident ID.",
        inputSchema: { type: "object", properties: { incident_id: { type: "string", description: "Incident ID (e.g. inc-402)" } }, required: ["incident_id"], additionalProperties: false },
        handler: ({ incident_id }) => INCIDENTS.find((x) => x.incident_id === incident_id) || { error: `Unknown incident_id: ${incident_id}` },
      },
      {
        name: "query_error_logs",
        description: "Query recent production structured log entries for a service (returns up to 120 noisy log rows including heartbeats and panics).",
        inputSchema: { type: "object", properties: { service_id: { type: "string", description: "Service identifier" }, limit: { type: "number", description: "Max rows to return (default 60)" } }, required: ["service_id"], additionalProperties: false },
        handler: ({ service_id, limit }) => ({ service_id, entries: generateErrorLogs(service_id, limit) }),
      },
      {
        name: "get_latency_percentiles",
        description: "Return p50, p95, and p99 latency metrics (ms) for a service over the last 24h.",
        inputSchema: { type: "object", properties: { service_id: { type: "string", description: "Service identifier" } }, required: ["service_id"], additionalProperties: false },
        handler: ({ service_id }) => ({
          service_id,
          p50_ms: service_id === "svc-checkout" ? 68 : 22,
          p95_ms: service_id === "svc-checkout" ? 410 : 75,
          p99_ms: service_id === "svc-checkout" ? 1890 : 140,
        }),
      },
      {
        name: "list_alerts",
        description: "List firing and acknowledged alerting rules across production services.",
        inputSchema: { type: "object", properties: {}, additionalProperties: false },
        handler: () => ({
          alerts: [
            { alert_id: "alt-901", service_id: "svc-checkout", rule: "http_5xx_rate > 1%", state: "firing", incident_id: "inc-402" },
            { alert_id: "alt-902", service_id: "svc-webhooks", rule: "retry_queue_depth > 2000", state: "firing", feature_flag: "ff_async_webhook_v2" },
            { alert_id: "alt-903", service_id: "svc-search", rule: "p95_latency > 150ms", state: "resolved", incident_id: "inc-401" },
          ],
        }),
      },
      {
        name: "get_trace_spans",
        description: "Fetch distributed trace spans for a specific trace ID.",
        inputSchema: { type: "object", properties: { trace_id: { type: "string", description: "Trace identifier" } }, required: ["trace_id"], additionalProperties: false },
        handler: ({ trace_id }) => ({ trace_id, spans: [{ span: "ingress", ms: 4 }, { span: "handler", ms: 48 }, { span: "db", ms: 12 }] }),
      },
      {
        name: "get_host_metrics",
        description: "Return CPU, memory, and outbound socket queue saturation metrics for a service fleet.",
        inputSchema: { type: "object", properties: { service_id: { type: "string", description: "Service identifier" } }, required: ["service_id"], additionalProperties: false },
        handler: ({ service_id }) => ({
          service_id,
          cpu_pct: service_id === "svc-webhooks" ? 94.2 : 31.5,
          mem_pct: service_id === "svc-webhooks" ? 86.1 : 48.0,
          outbound_retry_queue: service_id === "svc-webhooks" ? 21500 : 12,
        }),
      },
      {
        name: "list_oncall_rotations",
        description: "Return current primary and secondary on-call engineers by owning team.",
        inputSchema: { type: "object", properties: {}, additionalProperties: false },
        handler: () => ({
          rotations: [
            { team: "team-payments", primary: "alex.kim", secondary: "mira.chen" },
            { team: "team-platform", primary: "jules.park", secondary: "sam.patel" },
            { team: "team-identity", primary: "dev.okafor", secondary: "alex.kim" },
          ],
        }),
      },
    ],
  },

  svc_billing: {
    tools: [
      {
        name: "list_tenants",
        description: "List all 12 active customer tenants with plan tier, region, and contracted per-API-call unit rate (USD).",
        inputSchema: { type: "object", properties: { plan: { type: "string", description: "Optional plan filter (enterprise|growth)" } }, additionalProperties: false },
        handler: ({ plan } = {}) => ({ tenants: plan ? TENANTS.filter((t) => t.plan === plan) : TENANTS }),
      },
      {
        name: "get_tenant_usage",
        description: "Return metered December 2026 API calls, storage GB, storage unit price, and HTTP 5xx error counts for one tenant.",
        inputSchema: { type: "object", properties: { tenant_id: { type: "string", description: "Tenant ID (e.g. ten-001)" } }, required: ["tenant_id"], additionalProperties: false },
        handler: ({ tenant_id }) => {
          const u = TENANT_USAGE[tenant_id];
          const tr = TENANT_TRAFFIC[tenant_id];
          if (!u || !tr) return { error: `Unknown tenant_id: ${tenant_id}` };
          return { tenant_id, period: "2026-12", ...u, ...tr };
        },
      },
      {
        name: "list_invoices",
        description: "List December 2026 issued invoices (optionally filtered by tenant_id).",
        inputSchema: { type: "object", properties: { tenant_id: { type: "string", description: "Optional tenant_id filter" } }, additionalProperties: false },
        handler: ({ tenant_id } = {}) => ({
          invoices: INVOICES.filter((x) => !tenant_id || x.tenant_id === tenant_id).map(({ invoice_id, tenant_id: tid, period, status, billed_total_usd }) => ({
            invoice_id,
            tenant_id: tid,
            period,
            status,
            billed_total_usd,
          })),
        }),
      },
      {
        name: "get_invoice_line_items",
        description: "Return detailed line items and billed total for a specific invoice ID.",
        inputSchema: { type: "object", properties: { invoice_id: { type: "string", description: "Invoice ID (e.g. inv-202612-003)" } }, required: ["invoice_id"], additionalProperties: false },
        handler: ({ invoice_id }) => {
          const inv = INVOICES.find((x) => x.invoice_id === invoice_id);
          if (!inv) return { error: `Unknown invoice_id: ${invoice_id}` };
          return { invoice_id: inv.invoice_id, tenant_id: inv.tenant_id, period: inv.period, billed_total_usd: inv.billed_total_usd, line_items: inv.line_items };
        },
      },
      {
        name: "list_webhook_deliveries",
        description: "Return recent webhook delivery records (normal + retry storm batches) for a specific tenant.",
        inputSchema: { type: "object", properties: { tenant_id: { type: "string", description: "Tenant ID (e.g. ten-005)" } }, required: ["tenant_id"], additionalProperties: false },
        handler: ({ tenant_id }) => {
          if (!TENANT_USAGE[tenant_id]) return { error: `Unknown tenant_id: ${tenant_id}` };
          return { tenant_id, deliveries: generateWebhookDeliveries(tenant_id) };
        },
      },
      {
        name: "get_rate_limit_events",
        description: "Return recent partner HTTP 429 / throttling events for a tenant.",
        inputSchema: { type: "object", properties: { tenant_id: { type: "string", description: "Tenant ID" } }, required: ["tenant_id"], additionalProperties: false },
        handler: ({ tenant_id }) => {
          const storm = STORM_ENDPOINTS[tenant_id];
          return {
            tenant_id,
            throttled: Boolean(storm),
            endpoint: storm ? storm.endpoint : null,
            throttled_count: storm ? storm.wasted_retries : 0,
            feature_flag: storm ? storm.flag_key : null,
          };
        },
      },
      {
        name: "list_credit_adjustments",
        description: "List approved December 2026 credit adjustments that must be subtracted from a tenant's gross invoice.",
        inputSchema: { type: "object", properties: { tenant_id: { type: "string", description: "Tenant ID" } }, required: ["tenant_id"], additionalProperties: false },
        handler: ({ tenant_id }) => ({ tenant_id, credits: CREDIT_ADJUSTMENTS[tenant_id] || [] }),
      },
      {
        name: "get_sla_contract",
        description: "Return contracted maximum allowed 5xx error rate (%) and SLA breach refund credit percentage for a tenant.",
        inputSchema: { type: "object", properties: { tenant_id: { type: "string", description: "Tenant ID" } }, required: ["tenant_id"], additionalProperties: false },
        handler: ({ tenant_id }) => SLA_CONTRACTS[tenant_id] || { error: `Unknown tenant_id: ${tenant_id}` },
      },
    ],
  },
};

const nsName = process.argv[2];
const ns = NAMESPACES[nsName];
if (!ns) {
  process.stderr.write(`Usage: node mock_mcp_server.mjs <${Object.keys(NAMESPACES).join("|")}|--dump-oracle>\n`);
  process.exit(2);
}

const toolMap = new Map(ns.tools.map((t) => [t.name, t]));

function send(msg) {
  process.stdout.write(JSON.stringify(msg) + "\n");
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  let req;
  try {
    req = JSON.parse(trimmed);
  } catch {
    return;
  }
  const { id, method, params } = req;
  if (method === "notifications/initialized" || id === undefined) {
    return;
  }
  if (method === "initialize") {
    send({
      jsonrpc: "2.0",
      id,
      result: {
        protocolVersion: params?.protocolVersion || "2024-11-05",
        capabilities: { tools: {} },
        serverInfo: { name: nsName, version: "1.0.0" },
      },
    });
    return;
  }
  if (method === "ping") {
    send({ jsonrpc: "2.0", id, result: {} });
    return;
  }
  if (method === "tools/list") {
    send({
      jsonrpc: "2.0",
      id,
      result: {
        tools: ns.tools.map(({ name, description, inputSchema }) => ({ name, description, inputSchema })),
      },
    });
    return;
  }
  if (method === "tools/call") {
    const toolName = params?.name;
    const tool = toolMap.get(toolName);
    if (!tool) {
      send({
        jsonrpc: "2.0",
        id,
        result: { isError: true, content: [{ type: "text", text: `Unknown tool: ${toolName}` }] },
      });
      return;
    }
    try {
      const out = tool.handler(params?.arguments || {});
      send({
        jsonrpc: "2.0",
        id,
        result: { content: [{ type: "text", text: JSON.stringify(out) }] },
      });
    } catch (err) {
      send({
        jsonrpc: "2.0",
        id,
        result: { isError: true, content: [{ type: "text", text: String(err) }] },
      });
    }
    return;
  }
  send({
    jsonrpc: "2.0",
    id,
    error: { code: -32601, message: `Method not found: ${method}` },
  });
});
