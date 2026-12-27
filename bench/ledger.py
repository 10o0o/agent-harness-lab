#!/usr/bin/env python3
"""Read-only SQLite session-tree token & API-equivalent dollar cost ledger.

Aggregates root + full descendant (`parent_id`) session trees from OpenCode v2
SQLite (`session_v2`, `session_message`, `session_part`) without reading or
storing credentials, prompts, file contents, or secret values.
"""

from __future__ import annotations

import json
import sqlite3
from collections import deque
from pathlib import Path
from typing import Any
from urllib.parse import quote


def load_price_sheet(path: Path | None = None) -> dict[str, dict[str, Any]]:
    sheet_path = path or (Path(__file__).resolve().parent / "price_sheet.json")
    raw = json.loads(sheet_path.read_text(encoding="utf-8"))
    return dict(raw.get("models", {}))


def normalize_model_key(raw: Any) -> str:
    if isinstance(raw, str) and raw.strip():
        base, _, _variant = raw.strip().partition("#")
        return base
    if isinstance(raw, dict):
        provider = raw.get("providerID") or raw.get("provider")
        model_id = raw.get("id") or raw.get("modelID")
        if isinstance(provider, str) and provider and isinstance(model_id, str) and model_id:
            return f"{provider}/{model_id}".partition("#")[0]
        if isinstance(model_id, str) and model_id:
            return model_id.partition("#")[0]
    return "unknown"


def _parse_json(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def compute_token_cost_usd(tokens: dict[str, int], price_entry: dict[str, Any] | None) -> float:
    if not price_entry:
        return 0.0
    uncached_in = int(tokens.get("input", 0))
    out_and_reason = int(tokens.get("output", 0)) + int(tokens.get("reasoning", 0))
    cache_read = int(tokens.get("cache_read", 0))
    cache_write = int(tokens.get("cache_write", 0))
    usd = (
        uncached_in * float(price_entry.get("input", 0.0))
        + out_and_reason * float(price_entry.get("output", 0.0))
        + cache_read * float(price_entry.get("cache_read", 0.0))
        + cache_write * float(price_entry.get("cache_write", 0.0))
    ) / 1_000_000.0
    return round(usd, 6)


def parse_stdout_events(stdout: str) -> dict[str, Any]:
    totals = {
        "input": 0,
        "output": 0,
        "reasoning": 0,
        "cache_read": 0,
        "cache_write": 0,
    }
    steps = 0
    root_session_id: str | None = None
    tool_counts: dict[str, int] = {}
    max_step_context = 0

    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        sid = ev.get("sessionID")
        if isinstance(sid, str) and sid and root_session_id is None:
            root_session_id = sid
        kind = str(ev.get("type", ""))
        part = ev.get("part") if isinstance(ev.get("part"), dict) else {}
        if kind == "step_finish":
            steps += 1
            tok = part.get("tokens") if isinstance(part.get("tokens"), dict) else {}
            if not tok and isinstance(ev.get("tokens"), dict):
                tok = ev["tokens"]
            cache = tok.get("cache") if isinstance(tok.get("cache"), dict) else {}
            inp = int(tok.get("input") or 0)
            cr = int(cache.get("read") or 0)
            cw = int(cache.get("write") or 0)
            totals["input"] += inp
            totals["output"] += int(tok.get("output") or 0)
            totals["reasoning"] += int(tok.get("reasoning") or 0)
            totals["cache_read"] += cr
            totals["cache_write"] += cw
            max_step_context = max(max_step_context, inp + cr + cw)
        elif kind == "tool_use":
            tool = part.get("tool")
            if isinstance(tool, str) and tool:
                tool_counts[tool] = tool_counts.get(tool, 0) + 1

    total_tokens = sum(totals.values())
    return {
        "root_session_id": root_session_id,
        "steps": steps,
        "tokens": totals,
        "total_tokens": total_tokens,
        "max_step_context": max_step_context,
        "tool_counts": dict(sorted(tool_counts.items())),
    }


def _open_readonly(db_path: Path) -> sqlite3.Connection:
    uri = f"file:{quote(str(db_path.resolve()))}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA query_only = ON")
    except sqlite3.Error:
        pass
    return conn


def collect_tree_ledger(
    db_path: Path,
    root_session_id: str | None,
    price_sheet: dict[str, dict[str, Any]],
    fallback_model: str,
    stdout_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Traverse root + all descendant sessions in `session_v2` and price each by its own model."""
    fallback_key = normalize_model_key(fallback_model)
    if not root_session_id or not db_path.is_file():
        return _fallback_ledger(stdout_summary or {}, price_sheet, fallback_key)

    conn = _open_readonly(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, parent_id, agent, model,
                   tokens_input, tokens_output, tokens_reasoning,
                   tokens_cache_read, tokens_cache_write, time_created
            FROM session_v2
            """
        ).fetchall()
        by_id = {str(r["id"]): r for r in rows}
        if root_session_id not in by_id:
            return _fallback_ledger(stdout_summary or {}, price_sheet, fallback_key)

        children_of: dict[str, list[str]] = {}
        for r in rows:
            pid = r["parent_id"]
            if isinstance(pid, str) and pid:
                children_of.setdefault(pid, []).append(str(r["id"]))

        tree_ids: list[str] = []
        seen: set[str] = set()
        queue: deque[str] = deque([root_session_id])
        while queue:
            curr = queue.popleft()
            if curr in seen or curr not in by_id:
                continue
            seen.add(curr)
            tree_ids.append(curr)
            for child_id in children_of.get(curr, []):
                if child_id not in seen:
                    queue.append(child_id)

        placeholders = ",".join("?" for _ in tree_ids)
        msg_rows = conn.execute(
            f"""
            SELECT id, session_id, data
            FROM session_message
            WHERE type = 'assistant' AND session_id IN ({placeholders})
            ORDER BY time_created, id
            """,
            tree_ids,
        ).fetchall()

        part_rows = conn.execute(
            f"""
            SELECT session_id, data
            FROM session_part
            WHERE type = 'tool' AND session_id IN ({placeholders})
            """,
            tree_ids,
        ).fetchall()
    finally:
        conn.close()

    # Track per-session context peak and step counts from assistant messages
    steps_by_session: dict[str, int] = {sid: 0 for sid in tree_ids}
    peak_ctx_by_session: dict[str, int] = {sid: 0 for sid in tree_ids}
    observed_model_by_session: dict[str, str] = {}

    for m in msg_rows:
        sid = str(m["session_id"])
        steps_by_session[sid] = steps_by_session.get(sid, 0) + 1
        data = _parse_json(m["data"])
        m_key = normalize_model_key(data.get("model"))
        if m_key != "unknown":
            observed_model_by_session[sid] = m_key
        tok = data.get("tokens")
        if isinstance(tok, dict):
            cache = tok.get("cache") if isinstance(tok.get("cache"), dict) else {}
            ctx = int(tok.get("input") or 0) + int(cache.get("read") or 0) + int(cache.get("write") or 0)
            if ctx > peak_ctx_by_session.get(sid, 0):
                peak_ctx_by_session[sid] = ctx

    tool_counts: dict[str, int] = {}
    for p in part_rows:
        pdata = _parse_json(p["data"])
        tname = pdata.get("name") or pdata.get("tool")
        if isinstance(tname, str) and tname:
            tool_counts[tname] = tool_counts.get(tname, 0) + 1

    agg_tokens = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    frontier_tokens = 0
    flash_tokens = 0
    frontier_cost_usd = 0.0
    flash_cost_usd = 0.0
    unpriced_models: set[str] = set()
    sessions_breakdown: list[dict[str, Any]] = []
    agent_counts: dict[str, int] = {}

    for sid in tree_ids:
        r = by_id[sid]
        agent = str(r["agent"] or ("root" if sid == root_session_id else "subagent"))
        agent_counts[agent] = agent_counts.get(agent, 0) + 1
        raw_session_model = normalize_model_key(_parse_json(r["model"]) or r["model"])
        model_id = observed_model_by_session.get(sid) or (
            raw_session_model if raw_session_model != "unknown" else fallback_key
        )
        s_tok = {
            "input": int(r["tokens_input"] or 0),
            "output": int(r["tokens_output"] or 0),
            "reasoning": int(r["tokens_reasoning"] or 0),
            "cache_read": int(r["tokens_cache_read"] or 0),
            "cache_write": int(r["tokens_cache_write"] or 0),
        }
        for k, v in s_tok.items():
            agg_tokens[k] += v
        s_total = sum(s_tok.values())
        p_entry = price_sheet.get(model_id)
        if p_entry is None:
            unpriced_models.add(model_id)
            s_cost = 0.0
            tier = "frontier"
        else:
            s_cost = compute_token_cost_usd(s_tok, p_entry)
            tier = str(p_entry.get("tier", "frontier"))

        if tier == "flash":
            flash_tokens += s_total
            flash_cost_usd += s_cost
        else:
            frontier_tokens += s_total
            frontier_cost_usd += s_cost

        sessions_breakdown.append(
            {
                "session_id": sid,
                "is_root": sid == root_session_id,
                "agent": agent,
                "model": model_id,
                "tier": tier,
                "steps": steps_by_session.get(sid, 0),
                "max_context_tokens": peak_ctx_by_session.get(sid, 0),
                "tokens": s_tok,
                "total_tokens": s_total,
                "cost_usd": round(s_cost, 6),
            }
        )

    total_tokens = sum(agg_tokens.values())
    total_prompt = agg_tokens["input"] + agg_tokens["cache_read"] + agg_tokens["cache_write"]
    cache_hit_pct = round((agg_tokens["cache_read"] / total_prompt * 100.0), 2) if total_prompt > 0 else 0.0
    offload_pct = round((flash_tokens / total_tokens * 100.0), 2) if total_tokens > 0 else 0.0
    run_cost_usd = round(frontier_cost_usd + flash_cost_usd, 6)

    return {
        "source": "sqlite_tree",
        "root_session_id": root_session_id,
        "session_count": len(tree_ids),
        "child_session_count": max(0, len(tree_ids) - 1),
        "agent_session_counts": dict(sorted(agent_counts.items())),
        "parent_steps": steps_by_session.get(root_session_id, 0),
        "total_tree_steps": sum(steps_by_session.values()),
        "parent_max_context_tokens": peak_ctx_by_session.get(root_session_id, 0),
        "tree_max_context_tokens": max(peak_ctx_by_session.values(), default=0),
        "tokens": agg_tokens,
        "total_tokens": total_tokens,
        "frontier_tokens": frontier_tokens,
        "flash_tokens": flash_tokens,
        "offloaded_token_share_pct": offload_pct,
        "cache_hit_pct": cache_hit_pct,
        "run_cost_usd": run_cost_usd,
        "frontier_cost_usd": round(frontier_cost_usd, 6),
        "flash_cost_usd": round(flash_cost_usd, 6),
        "unpriced_models": sorted(unpriced_models),
        "tool_counts": dict(sorted(tool_counts.items())),
        "sessions": sessions_breakdown,
    }


def _fallback_ledger(
    stdout_summary: dict[str, Any],
    price_sheet: dict[str, dict[str, Any]],
    model_id: str,
) -> dict[str, Any]:
    tok = dict(
        stdout_summary.get("tokens")
        or {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    )
    total_tokens = sum(int(v) for v in tok.values())
    p_entry = price_sheet.get(model_id)
    cost = compute_token_cost_usd(tok, p_entry)
    tier = str((p_entry or {}).get("tier", "frontier"))
    total_prompt = int(tok["input"]) + int(tok["cache_read"]) + int(tok["cache_write"])
    cache_hit_pct = round((int(tok["cache_read"]) / total_prompt * 100.0), 2) if total_prompt > 0 else 0.0
    return {
        "source": "stdout_fallback",
        "root_session_id": stdout_summary.get("root_session_id"),
        "session_count": 1,
        "child_session_count": 0,
        "agent_session_counts": {"root": 1},
        "parent_steps": int(stdout_summary.get("steps") or 0),
        "total_tree_steps": int(stdout_summary.get("steps") or 0),
        "parent_max_context_tokens": int(stdout_summary.get("max_step_context") or 0),
        "tree_max_context_tokens": int(stdout_summary.get("max_step_context") or 0),
        "tokens": tok,
        "total_tokens": total_tokens,
        "frontier_tokens": 0 if tier == "flash" else total_tokens,
        "flash_tokens": total_tokens if tier == "flash" else 0,
        "offloaded_token_share_pct": 100.0 if (tier == "flash" and total_tokens > 0) else 0.0,
        "cache_hit_pct": cache_hit_pct,
        "run_cost_usd": cost,
        "frontier_cost_usd": 0.0 if tier == "flash" else cost,
        "flash_cost_usd": cost if tier == "flash" else 0.0,
        "unpriced_models": [] if p_entry else [model_id],
        "tool_counts": dict(stdout_summary.get("tool_counts") or {}),
        "sessions": [],
    }
