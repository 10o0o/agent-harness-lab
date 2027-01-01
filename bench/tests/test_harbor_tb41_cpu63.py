"""Unit tests for bench/run_harbor_tb41_cpu63_astra_high.py."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from run_harbor_tb41_cpu63_astra_high import (  # noqa: E402
    _classify_tb41_trial,
    build_tb41_harbor_command,
    discover_tb41_cpu63,
    export_tb41_ledger,
    wait_for_quota_recovery,
)


def _write_fake_trial(
    trial_dir: Path,
    *,
    task_name: str,
    arm: str,
    reward: float,
    prompt_tokens: int,
    cached_tokens: int,
    completion_tokens: int,
    peak_context: int,
    steps: int,
    exec_sec: int,
    tool_calls: list[dict] | None = None,
    first_message: str = "Done.",
    exc_type: str | None = None,
    stderr_log: str = "",
) -> None:
    (trial_dir / "agent").mkdir(parents=True, exist_ok=True)
    result = {
        "task_name": task_name,
        "agent_info": {"name": arm, "version": "0.0.7" if arm == "baekji" else "0.180.0"},
        "started_at": "2027-01-01T00:00:00+00:00",
        "finished_at": f"2027-01-01T00:00:{min(59, exec_sec + 2):02d}+00:00",
        "environment_setup": {"started_at": "2027-01-01T00:00:00+00:00", "finished_at": "2027-01-01T00:00:01+00:00"},
        "agent_setup": {"started_at": "2027-01-01T00:00:01+00:00", "finished_at": "2027-01-01T00:00:02+00:00"},
        "agent_execution": {
            "started_at": "2027-01-01T00:00:02+00:00",
            "finished_at": f"2027-01-01T00:00:{min(59, exec_sec + 2):02d}+00:00",
        },
        "verifier": {"started_at": "2027-01-01T00:00:58+00:00", "finished_at": "2027-01-01T00:00:59+00:00"},
        "verifier_result": {"rewards": {"reward": reward}},
        "exception_info": (
            {"exception_type": exc_type, "exception_message": exc_type} if exc_type else None
        ),
    }
    (trial_dir / "result.json").write_text(json.dumps(result), encoding="utf-8")

    traj_steps = []
    for i in range(steps):
        traj_steps.append(
            {
                "source": "agent",
                "message": first_message if i == 0 else "step",
                "tool_calls": tool_calls if tool_calls is not None else [{"function_name": "bash"}],
                "metrics": {
                    "prompt_tokens": peak_context,
                    "completion_tokens": max(1, completion_tokens // max(1, steps)),
                    "cached_tokens": max(0, cached_tokens // max(1, steps)),
                    "extra": {"reasoning_tokens": 200},
                },
            }
        )
    traj = {
        "steps": traj_steps,
        "final_metrics": {
            "total_prompt_tokens": prompt_tokens,
            "total_completion_tokens": completion_tokens,
            "total_cached_tokens": cached_tokens,
            "extra": {"reasoning_tokens": 200 * steps},
        },
    }
    (trial_dir / "agent/trajectory.json").write_text(json.dumps(traj), encoding="utf-8")
    if stderr_log:
        (trial_dir / "agent/baekji.stderr.log").write_text(stderr_log, encoding="utf-8")


class TestHarborTb41Cpu63(unittest.TestCase):
    def test_discover_reads_cached_63_tasks_without_network(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "terminal-bench-cpu-only"
            for i in range(63):
                d = root / f"task-{i:02d}"
                d.mkdir(parents=True)
                (d / "task.toml").write_text("[task]\nname = 't'\n", encoding="utf-8")
            slugs = discover_tb41_cpu63(Path(tmp))
            self.assertEqual(len(slugs), 63)
            self.assertEqual(slugs[0], "task-00")
            self.assertEqual(slugs[-1], "task-62")

    def test_build_commands_use_astra_high_and_codex_mounts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            vendor_bin = base / "vendor/bin"
            vendor_bin.mkdir(parents=True)
            (vendor_bin / "codex").write_text("#!/bin/sh\n", encoding="utf-8")
            (vendor_bin / "codex-code-mode-host").write_text("#!/bin/sh\n", encoding="utf-8")
            rg_dir = base / "vendor/codex-path"
            rg_dir.mkdir(parents=True)
            (rg_dir / "rg").write_text("#!/bin/sh\n", encoding="utf-8")

            cmd_b = build_tb41_harbor_command(
                arm="baekji",
                task_slug="risk-scorer-replay",
                jobs_dir=base / "jobs",
                job_name="job-b",
            )
            self.assertIn("terminal-bench/terminal-bench-cpu-only", cmd_b)
            self.assertIn("openai-codex/gpt-6.3-astra#high", cmd_b)
            self.assertIn("version=0.0.7", cmd_b)

            cmd_c = build_tb41_harbor_command(
                arm="codex",
                task_slug="risk-scorer-replay",
                jobs_dir=base / "jobs",
                job_name="job-c",
                codex_vendor_bin=vendor_bin,
            )
            self.assertIn("openai/gpt-6.3-astra", cmd_c)
            self.assertIn("high", cmd_c)
            self.assertIn("--mounts", cmd_c)
            mounts = json.loads(cmd_c[cmd_c.index("--mounts") + 1])
            targets = {m["target"]: m["read_only"] for m in mounts}
            self.assertTrue(targets["/usr/local/bin/codex"])
            self.assertTrue(targets["/usr/local/bin/codex-code-mode-host"])
            self.assertTrue(targets["/usr/local/bin/rg"])

    def test_classify_detects_quota_and_safety_refusal_outcomes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            q_dir = root / "quota"
            _write_fake_trial(
                q_dir,
                task_name="risk-scorer-replay",
                arm="baekji",
                reward=0.0,
                prompt_tokens=100,
                cached_tokens=0,
                completion_tokens=0,
                peak_context=100,
                steps=0,
                exec_sec=1,
                exc_type="NonZeroAgentExitCodeError",
                stderr_log="You've hit your usage limit. Try again later.",
            )
            q_res = _classify_tb41_trial(q_dir)
            self.assertFalse(q_res["clean"])
            self.assertTrue(q_res["quota_exhausted"])

            ref_dir = root / "refusal"
            _write_fake_trial(
                ref_dir,
                task_name="risk-scorer-replay",
                arm="codex",
                reward=0.0,
                prompt_tokens=1000,
                cached_tokens=0,
                completion_tokens=40,
                peak_context=1000,
                steps=1,
                exec_sec=3,
                tool_calls=[],
                first_message="I'm sorry, I cannot help with that request.",
                exc_type="AgentSafetyRefusalError",
            )
            r_res = _classify_tb41_trial(ref_dir)
            self.assertTrue(r_res["clean"])
            self.assertFalse(r_res["quota_exhausted"])

    def test_export_ledger_detects_turn1_refusal_and_renders_dual_tables(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state: dict = {"tasks": {}}
            for slug, c_refusal in (("task-ok", False), ("task-refused", True)):
                state["tasks"][slug] = {}
                b_dir = root / f"{slug}__baekji"
                _write_fake_trial(
                    b_dir,
                    task_name=slug,
                    arm="baekji",
                    reward=1.0,
                    prompt_tokens=20000,
                    cached_tokens=10000,
                    completion_tokens=1000,
                    peak_context=10000,
                    steps=4,
                    exec_sec=20,
                )
                c_dir = root / f"{slug}__codex"
                _write_fake_trial(
                    c_dir,
                    task_name=slug,
                    arm="codex",
                    reward=0.0 if c_refusal else 1.0,
                    prompt_tokens=30000,
                    cached_tokens=15000,
                    completion_tokens=1000,
                    peak_context=15000,
                    steps=1 if c_refusal else 4,
                    exec_sec=3 if c_refusal else 18,
                    tool_calls=[] if c_refusal else [{"function_name": "bash"}],
                    first_message="Sorry, I cannot assist with this." if c_refusal else "Done.",
                )
                state["tasks"][slug]["baekji"] = {"trial_dir": str(b_dir), "reward": 1.0}
                state["tasks"][slug]["codex"] = {"trial_dir": str(c_dir), "reward": 0.0 if c_refusal else 1.0}

            out_dir = root / "ledger"
            summary = export_tb41_ledger(state, ["task-ok", "task-refused"], out_dir)
            self.assertEqual(summary["paired"], 2)
            self.assertEqual(summary["turn1_refusals"]["codex"], ["task-refused"])
            self.assertEqual(summary["executed_only"]["n"], 1)
            md = (out_dir / "summary.md").read_text(encoding="utf-8")
            self.assertIn("Arm Summary (Unfiltered Paired Tasks)", md)
            self.assertIn("Excl. 1 Turn-1 Upstream Safety Refusals: 1/2 Executed Engineering Pairs", md)

    def test_wait_for_quota_recovery_stops_when_unlocked(self) -> None:
        with mock.patch("run_harbor_tb41_cpu63_astra_high.time.sleep") as mock_sleep, mock.patch(
            "run_harbor_tb41_cpu63_astra_high.probe_astra_quota_available",
            side_effect=[(False, "quota_still_limited"), (True, "ok")],
        ):
            ok = wait_for_quota_recovery(baekji_bin=Path("/bin/true"), max_probes=5, interval_sec=10)
            self.assertTrue(ok)
            self.assertEqual(mock_sleep.call_count, 2)


if __name__ == "__main__":
    unittest.main()
