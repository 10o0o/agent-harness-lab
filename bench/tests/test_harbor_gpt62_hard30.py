"""Unit tests for bench/run_harbor_tb21_gpt62_hard30.py."""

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

from run_harbor_tb21_gpt62_hard30 import (  # noqa: E402
    _classify_gpt62_trial,
    build_gpt62_harbor_command,
    discover_tb21_hard30,
    export_gpt62_ledger,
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
    exc_type: str | None = None,
    codex_log: str = "",
) -> None:
    (trial_dir / "agent").mkdir(parents=True, exist_ok=True)
    result = {
        "task_name": task_name,
        "agent_info": {"name": arm, "version": "0.0.6" if arm == "baekji" else "0.180.0"},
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

    traj_steps = [
        {
            "source": "agent",
            "tool_calls": [{"function_name": "bash"}],
            "metrics": {
                "prompt_tokens": peak_context,
                "completion_tokens": max(1, completion_tokens // max(1, steps)),
                "cached_tokens": max(0, cached_tokens // max(1, steps)),
                "extra": {"reasoning_tokens": 100},
            },
        }
        for _ in range(steps)
    ]
    traj = {
        "steps": traj_steps,
        "final_metrics": {
            "total_prompt_tokens": prompt_tokens,
            "total_completion_tokens": completion_tokens,
            "total_cached_tokens": cached_tokens,
            "extra": {"reasoning_tokens": 100 * steps},
        },
    }
    (trial_dir / "agent/trajectory.json").write_text(json.dumps(traj), encoding="utf-8")
    if codex_log:
        (trial_dir / "agent/codex.txt").write_text(codex_log, encoding="utf-8")


class TestHarborGpt62Hard30(unittest.TestCase):
    def test_discover_tb21_hard30_filters_only_hard_tasks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "terminal-bench-2-1"
            for slug, diff in (
                ("z-hard", "hard"),
                ("a-hard", "HARD"),
                ("m-med", "medium"),
                ("e-easy", "easy"),
            ):
                tdir = root / slug
                tdir.mkdir(parents=True)
                (tdir / "task.toml").write_text(f'[metadata]\ndifficulty = "{diff}"\n', encoding="utf-8")

            with mock.patch(
                "run_harbor_tb21_gpt62_hard30.discover_tb21_tasks",
                return_value=["z-hard", "a-hard", "m-med", "e-easy"],
            ):
                self.assertEqual(discover_tb21_hard30(Path(tmp)), ["a-hard", "z-hard"])

    def test_build_commands_include_baekji_and_codex_readonly_mounts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            vendor_bin = base / "vendor/bin"
            vendor_bin.mkdir(parents=True)
            (vendor_bin / "codex").write_text("#!/bin/sh\n", encoding="utf-8")
            (vendor_bin / "codex-code-mode-host").write_text("#!/bin/sh\n", encoding="utf-8")
            rg_dir = base / "vendor/codex-path"
            rg_dir.mkdir(parents=True)
            (rg_dir / "rg").write_text("#!/bin/sh\n", encoding="utf-8")

            cmd_b = build_gpt62_harbor_command(
                arm="baekji",
                task_slug="video-processing",
                jobs_dir=base / "jobs",
                job_name="job-b",
                effort="medium",
            )
            self.assertIn("bench.harbor_baekji_agent:BaekjiAgent", cmd_b)
            self.assertIn("openai-codex/gpt-6.2-sol#medium", cmd_b)
            self.assertIn("-n", cmd_b)
            self.assertNotIn("--mounts", cmd_b)

            cmd_c = build_gpt62_harbor_command(
                arm="codex",
                task_slug="video-processing",
                jobs_dir=base / "jobs",
                job_name="job-c",
                effort="medium",
                codex_vendor_bin=vendor_bin,
            )
            self.assertIn("--agent", cmd_c)
            self.assertIn("codex", cmd_c)
            self.assertIn("--mounts", cmd_c)
            mounts = json.loads(cmd_c[cmd_c.index("--mounts") + 1])
            targets = {m["target"]: m["read_only"] for m in mounts}
            self.assertTrue(targets["/usr/local/bin/codex"])
            self.assertTrue(targets["/usr/local/bin/codex-code-mode-host"])
            self.assertTrue(targets["/usr/local/bin/rg"])
            if Path("/etc/ssl/certs/ca-certificates.crt").is_file():
                self.assertTrue(targets["/etc/ssl/certs/ca-certificates.crt"])

    def test_classify_trial_handles_pass_timeout_and_quota(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(_classify_gpt62_trial(root / "missing")["exception_type"], "MissingResult")

            ok_dir = root / "ok"
            _write_fake_trial(
                ok_dir,
                task_name="video-processing",
                arm="baekji",
                reward=1.0,
                prompt_tokens=10000,
                cached_tokens=5000,
                completion_tokens=1000,
                peak_context=4000,
                steps=3,
                exec_sec=20,
            )
            ok = _classify_gpt62_trial(ok_dir)
            self.assertTrue(ok["clean"])
            self.assertFalse(ok["quota_exhausted"])
            self.assertEqual(ok["reward"], 1.0)

            to_dir = root / "to"
            _write_fake_trial(
                to_dir,
                task_name="video-processing",
                arm="baekji",
                reward=0.0,
                prompt_tokens=10000,
                cached_tokens=5000,
                completion_tokens=1000,
                peak_context=4000,
                steps=3,
                exec_sec=50,
                exc_type="AgentTimeoutError",
            )
            to_res = _classify_gpt62_trial(to_dir)
            self.assertTrue(to_res["clean"])
            self.assertFalse(to_res["quota_exhausted"])

            q_dir = root / "quota"
            _write_fake_trial(
                q_dir,
                task_name="video-processing",
                arm="codex",
                reward=0.0,
                prompt_tokens=1000,
                cached_tokens=0,
                completion_tokens=0,
                peak_context=1000,
                steps=0,
                exec_sec=2,
                exc_type="NonZeroAgentExitCodeError",
                codex_log="Error: usage_limit_reached (status 429)",
            )
            q_res = _classify_gpt62_trial(q_dir)
            self.assertFalse(q_res["clean"])
            self.assertTrue(q_res["quota_exhausted"])

    def test_export_ledger_renders_unfiltered_and_refusal_excluded_tables(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state: dict = {"tasks": {}}
            for slug, b_rew, c_rew in (("video-processing", 1.0, 0.0), ("dna-assembly", 1.0, 0.0)):
                state["tasks"][slug] = {}
                for arm, rew, pk in (("baekji", b_rew, 10000), ("codex", c_rew, 20000)):
                    tdir = root / f"{slug}__{arm}"
                    _write_fake_trial(
                        tdir,
                        task_name=slug,
                        arm=arm,
                        reward=rew,
                        prompt_tokens=pk * 2,
                        cached_tokens=pk,
                        completion_tokens=1000,
                        peak_context=pk,
                        steps=4,
                        exec_sec=15,
                    )
                    state["tasks"][slug][arm] = {"trial_dir": str(tdir), "reward": rew}

            out_dir = root / "ledger"
            summary = export_gpt62_ledger(state, ["dna-assembly", "video-processing"], out_dir)
            self.assertEqual(summary["paired"], 2)
            self.assertEqual(summary["arms"]["baekji"]["passed"], 2)
            self.assertEqual(summary["arms"]["codex"]["passed"], 0)
            self.assertEqual(summary["executed_only"]["n"], 1)
            self.assertEqual(summary["executed_only"]["arms"]["baekji"]["passed"], 1)
            self.assertEqual(summary["executed_only"]["arms"]["codex"]["passed"], 0)

            md = (out_dir / "summary.md").read_text(encoding="utf-8")
            self.assertIn("Arm Summary (Unfiltered Paired Tasks)", md)
            self.assertIn("Excl. 4 Turn-1 Upstream Safety Refusals: 1/2 Executed Engineering Pairs", md)
            self.assertTrue((out_dir / "results.json").is_file())
            self.assertTrue((out_dir / "traces/video-processing__baekji.trace.json").is_file())


if __name__ == "__main__":
    unittest.main()
