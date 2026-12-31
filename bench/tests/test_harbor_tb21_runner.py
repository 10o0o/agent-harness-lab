#!/usr/bin/env python3
"""Unit tests for the official Harbor TB-2.1 Full-89 interleaved runner (`bench/run_harbor_tb21_full89.py`)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent.parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from run_harbor_tb21_full89 import (
    _classify_trial,
    build_harbor_command,
    effective_batch_concurrency,
    exact_mcnemar_p,
    extract_trial_metrics,
    partition_batches,
)


class HarborTB21RunnerTests(unittest.TestCase):
    def test_partition_batches_covers_89_tasks_across_9_batches(self) -> None:
        slugs = [f"task-{i:02d}" for i in range(89)]
        batches = partition_batches(slugs, 9)
        self.assertEqual(len(batches), 9)
        self.assertEqual([len(b) for b in batches], [10, 10, 10, 10, 10, 10, 10, 10, 9])
        self.assertEqual([s for b in batches for s in b], slugs)

    def test_build_harbor_command_is_symmetric_across_providers(self) -> None:
        cmd_b = build_harbor_command(
            arm="baekji",
            provider="opencode-go",
            task_slugs=["code-from-image"],
            jobs_dir=Path("/tmp/jobs"),
            job_name="b01-baekji",
            n_concurrent=2,
        )
        self.assertIn("bench.harbor_baekji_agent:BaekjiAgent", cmd_b)
        self.assertIn("opencode-go/deepseek-v4.1-flash#high", cmd_b)
        self.assertIn("--delete", cmd_b)
        self.assertIn("--cpus", cmd_b)
        self.assertIn("--retry-include", cmd_b)

        cmd_d = build_harbor_command(
            arm="dsh",
            provider="vercel",
            task_slugs=["code-from-image"],
            jobs_dir=Path("/tmp/jobs"),
            job_name="b01-dsh",
            n_concurrent=2,
        )
        self.assertIn("deepseek-harness", cmd_d)
        self.assertIn("https://ai-gateway.vercel.sh", cmd_d)
        self.assertIn("AI_GATEWAY_API_KEY", cmd_d)
        self.assertIn("anthropic_messages", cmd_d)
        self.assertIn("version=0.4.0-rc.2", cmd_d)
        self.assertIn("disable_web_search=true", cmd_d)
        self.assertIn("enable_vision=true", cmd_d)
        self.assertIn("max_tokens=65536", cmd_d)

        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "bundle"
            shim = Path(tmp) / "shim"
            bundle.mkdir()
            (shim / "bin").mkdir(parents=True)
            (shim / "bin/dsh").write_text("#!/bin/sh\n", encoding="utf-8")
            cmd_pre = build_harbor_command(
                arm="dsh",
                provider="opencode-go",
                task_slugs=["code-from-image"],
                jobs_dir=Path("/tmp/jobs"),
                job_name="b02-dsh",
                n_concurrent=4,
                dsh_bundle=bundle,
                dsh_shim=shim,
            )
            self.assertIn("--mounts", cmd_pre)
            mounts = json.loads(cmd_pre[cmd_pre.index("--mounts") + 1])
            self.assertEqual(len(mounts), 2)
            self.assertEqual(mounts[0]["target"], "/opt/harbor-dsh-bundle")
            self.assertTrue(mounts[0]["read_only"])
            self.assertEqual(mounts[1]["target"], "/root/.local/node")
            self.assertTrue(mounts[1]["read_only"])

    def test_effective_batch_concurrency_throttles_high_memory_batches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "terminal-bench-2-1"
            for slug, mem in (("t1", 8192), ("t2", 8192), ("t3", 4096), ("t4", 2048)):
                (root / slug).mkdir(parents=True)
                (root / slug / "task.toml").write_text(f"[environment]\nmemory_mb = {mem}\n", encoding="utf-8")
            eff, top = effective_batch_concurrency(["t1", "t2", "t3", "t4"], Path(tmp), 4, mem_limit_mb=16384)
            self.assertEqual(eff, 2)
            self.assertEqual(top, 22528)
            eff_low, top_low = effective_batch_concurrency(["t3", "t4"], Path(tmp), 4, mem_limit_mb=16384)
            self.assertEqual(eff_low, 4)
            self.assertEqual(top_low, 6144)

    def test_classify_trial_distinguishes_clean_timeout_and_quota(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp) / "t1__abc"
            (td / "agent").mkdir(parents=True)
            (td / "result.json").write_text(
                json.dumps(
                    {
                        "task_name": "terminal-bench/t1",
                        "verifier_result": {"rewards": {"reward": 0.0}},
                        "exception_info": {"exception_type": "AgentTimeoutError", "exception_message": "timed out"},
                    }
                ),
                encoding="utf-8",
            )
            info = _classify_trial(td)
            self.assertTrue(info["clean"])
            self.assertFalse(info["quota_exhausted"])

            (td / "result.json").write_text(
                json.dumps(
                    {
                        "task_name": "terminal-bench/t1",
                        "verifier_result": None,
                        "exception_info": {"exception_type": "ApiUsageLimitError", "exception_message": "GoUsageLimit"},
                    }
                ),
                encoding="utf-8",
            )
            info_q = _classify_trial(td)
            self.assertFalse(info_q["clean"])
            self.assertTrue(info_q["quota_exhausted"])

    def test_extract_trial_metrics_computes_cost_and_peak_from_atif(self) -> None:
        price_sheet = {
            "opencode-go/deepseek-v4.1-flash": {
                "input": 0.15,
                "output": 0.60,
                "cache_read": 0.003,
                "cache_write": 0.0,
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp) / "demo__xyz"
            (td / "agent").mkdir(parents=True)
            (td / "result.json").write_text(
                json.dumps(
                    {
                        "task_name": "terminal-bench/demo",
                        "started_at": "2026-12-31T10:00:00Z",
                        "finished_at": "2026-12-31T10:00:30Z",
                        "agent_setup": {"started_at": "2026-12-31T10:00:00Z", "finished_at": "2026-12-31T10:00:01Z"},
                        "agent_execution": {"started_at": "2026-12-31T10:00:01Z", "finished_at": "2026-12-31T10:00:25Z"},
                        "verifier_result": {"rewards": {"reward": 1.0}},
                        "exception_info": None,
                        "agent_info": {"name": "baekji", "version": "0.0.6"},
                    }
                ),
                encoding="utf-8",
            )
            (td / "agent/trajectory.json").write_text(
                json.dumps(
                    {
                        "schema_version": "ATIF-v1.7",
                        "steps": [
                            {"step_id": 1, "source": "user", "message": "solve"},
                            {
                                "step_id": 2,
                                "source": "agent",
                                "message": "done",
                                "reasoning_content": "thinking",
                                "tool_calls": [{"tool_call_id": "c1", "function_name": "bash", "arguments": {}}],
                                "metrics": {"prompt_tokens": 10000, "completion_tokens": 1000, "cached_tokens": 6000},
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            out = extract_trial_metrics(td, "baekji", "opencode-go", price_sheet)
            rec = out["record"]
            self.assertTrue(rec["judge"]["passed"])
            self.assertEqual(rec["duration_sec"], 24.0)
            self.assertEqual(rec["agent_setup_sec"], 1.0)
            self.assertEqual(rec["ledger"]["parent_max_context_tokens"], 10000)
            self.assertEqual(rec["ledger"]["tokens"]["input"], 4000)
            self.assertEqual(rec["ledger"]["tokens"]["cache_read"], 6000)
            self.assertEqual(rec["ledger"]["tokens"]["output"], 1000)
            # (4000*0.15 + 6000*0.003 + 1000*0.60) / 1e6 = 0.001218
            self.assertAlmostEqual(rec["ledger"]["run_cost_usd"], 0.001218, places=6)
            self.assertEqual(rec["ledger"]["unpriced_models"], [])
            self.assertAlmostEqual(exact_mcnemar_p(5, 5), 1.0, places=4)


if __name__ == "__main__":
    unittest.main()
