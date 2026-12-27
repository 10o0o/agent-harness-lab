#!/usr/bin/env python3
"""Unit tests for the 4-Arm Harness Benchmark suite (`ledger`, `fixtures`, `analyze`)."""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from analyze import paired_bootstrap_saving_ci, summarize_results
from fixtures import TASKS, build_cleanroom_repo
from ledger import collect_tree_ledger, load_price_sheet
from runner import judge_cleanroom_repo


class BenchmarkSuiteUnitTests(unittest.TestCase):
    def test_recursive_sqlite_tree_ledger_prices_each_subagent_by_its_own_model(self) -> None:
        sheet = load_price_sheet()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "opencode.db"
            conn = sqlite3.connect(db_path)
            conn.executescript(
                """
                CREATE TABLE session_v2 (
                    id TEXT PRIMARY KEY,
                    parent_id TEXT,
                    agent TEXT,
                    model TEXT,
                    tokens_input INTEGER,
                    tokens_output INTEGER,
                    tokens_reasoning INTEGER,
                    tokens_cache_read INTEGER,
                    tokens_cache_write INTEGER,
                    time_created INTEGER
                );
                CREATE TABLE session_message (
                    id TEXT PRIMARY KEY,
                    session_id TEXT,
                    type TEXT,
                    time_created INTEGER,
                    data TEXT
                );
                CREATE TABLE session_part (
                    id TEXT PRIMARY KEY,
                    message_id TEXT,
                    session_id TEXT,
                    type TEXT,
                    data TEXT
                );
                """
            )
            # Root orchestrator on claude-agent/sonnet: 10k uncached in, 20k cache write, 40k cache read, 2k out
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("ses_root", None, "orchestrator", "claude-agent/sonnet", 10_000, 2_000, 0, 40_000, 20_000, 1000),
            )
            # Child explore on deepseek-v4.1-flash: 50k in, 100k cache read, 3k out
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("ses_exp", "ses_root", "explore", "opencode-go/deepseek-v4.1-flash", 50_000, 3_000, 1_000, 100_000, 0, 1010),
            )
            # Grandchild/child worker on deepseek-v4.1-flash: 80k in, 200k cache read, 5k out
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("ses_wrk", "ses_root", "worker", "opencode-go/deepseek-v4.1-flash", 80_000, 5_000, 2_000, 200_000, 0, 1020),
            )
            # Unrelated session that MUST NOT be included
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("ses_other", None, "build", "claude-agent/opus", 999_999, 999_999, 0, 0, 0, 1030),
            )
            conn.execute(
                "INSERT INTO session_message VALUES (?, ?, ?, ?, ?)",
                (
                    "msg_1",
                    "ses_root",
                    "assistant",
                    1005,
                    json.dumps({"model": {"providerID": "claude-agent", "id": "sonnet"}, "tokens": {"input": 5000, "cache": {"read": 22000, "write": 4000}}}),
                ),
            )
            conn.execute(
                "INSERT INTO session_part VALUES (?, ?, ?, ?, ?)",
                ("prt_1", "msg_1", "ses_root", "tool", json.dumps({"tool": "subagent"})),
            )
            conn.commit()
            conn.close()

            ledger = collect_tree_ledger(db_path, "ses_root", sheet, "claude-agent/sonnet#medium")
            self.assertEqual(ledger["session_count"], 3)
            self.assertEqual(ledger["child_session_count"], 2)
            self.assertEqual(ledger["parent_max_context_tokens"], 31_000)
            self.assertGreater(ledger["offloaded_token_share_pct"], 80.0)
            # Root cost: (10k*2 + 2k*10 + 40k*0.1 + 20k*2.5)/1e6 = (20000+20000+4000+50000)/1e6 = $0.094
            self.assertAlmostEqual(ledger["frontier_cost_usd"], 0.094, places=5)
            self.assertLess(ledger["flash_cost_usd"], 0.03)
            self.assertEqual(ledger["tool_counts"], {"subagent": 1})

    def test_all_six_cleanroom_tasks_pass_baseline_and_fail_hidden_oracle_initially(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            build_cleanroom_repo(repo)
            self.assertEqual(len(TASKS), 6)
            for task in TASKS:
                res = judge_cleanroom_repo(repo, task, root)
                self.assertTrue(res["baseline_passed"], f"Baseline failed for {task.task_id}")
                self.assertFalse(res["oracle_passed"], f"Hidden oracle passed prematurely for {task.task_id}")
                self.assertFalse(res["passed"])

    def test_cost_of_pass_and_paired_bootstrap_ci(self) -> None:
        records = []
        for idx, tid in enumerate(("t1", "t2", "t3", "t4")):
            records.append(
                {
                    "task_id": tid,
                    "tier": 1,
                    "arm": "vanilla-frontier",
                    "duration_sec": 100.0 + idx * 10,
                    "judge": {"passed": True, "baseline_passed": True},
                    "ledger": {
                        "run_cost_usd": 0.40,
                        "total_tokens": 200_000,
                        "offloaded_token_share_pct": 0.0,
                        "parent_max_context_tokens": 85_000,
                        "cache_hit_pct": 80.0,
                        "total_tree_steps": 18,
                    },
                }
            )
            records.append(
                {
                    "task_id": tid,
                    "tier": 1,
                    "arm": "thin-harness",
                    "duration_sec": 60.0 + idx * 5,
                    "judge": {"passed": True, "baseline_passed": True},
                    "ledger": {
                        "run_cost_usd": 0.12,
                        "total_tokens": 240_000,
                        "offloaded_token_share_pct": 82.5,
                        "parent_max_context_tokens": 29_000,
                        "cache_hit_pct": 88.0,
                        "total_tree_steps": 22,
                    },
                }
            )
        summary = summarize_results(records, arm_order=["vanilla-frontier", "thin-harness"])
        self.assertAlmostEqual(summary["arms"]["vanilla-frontier"]["cost_of_pass_usd"], 0.40)
        self.assertAlmostEqual(summary["arms"]["thin-harness"]["cost_of_pass_usd"], 0.12)
        ci = paired_bootstrap_saving_ci(
            records, "vanilla-frontier", "thin-harness", lambda r: r["ledger"]["run_cost_usd"]
        )
        self.assertAlmostEqual(ci["saving_pct_point"], 70.0)
        self.assertAlmostEqual(ci["ci95_low"], 70.0)

        # Verify quota-censored records are separated and do not skew medians or pass rates
        records.append(
            {
                "task_id": "t4",
                "tier": 1,
                "arm": "thin-harness",
                "returncode": 1,
                "stdout_tail": '{"type":"error","error":{"type":"provider.quota"}}',
                "duration_sec": 2.8,
                "judge": {"passed": False, "baseline_passed": True},
                "ledger": {
                    "run_cost_usd": 0.0,
                    "total_tokens": 0,
                    "offloaded_token_share_pct": 0.0,
                    "parent_max_context_tokens": 0,
                    "cache_hit_pct": 0.0,
                    "total_tree_steps": 1,
                },
            }
        )
        summary2 = summarize_results(records, arm_order=["vanilla-frontier", "thin-harness"])
        self.assertEqual(summary2["quota_censored_runs"], 1)
        self.assertEqual(summary2["arms"]["thin-harness"]["passed"], 4)
        self.assertEqual(summary2["arms"]["thin-harness"]["runs"], 4)
        self.assertEqual(summary2["arms"]["thin-harness"]["quota_censored_runs"], 1)
        self.assertAlmostEqual(summary2["arms"]["thin-harness"]["cost_of_pass_usd"], 0.12)


if __name__ == "__main__":
    unittest.main()
