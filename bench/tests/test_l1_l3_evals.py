#!/usr/bin/env python3
"""Unit & contract tests for L1 Behavioral Micro-Evals, L2 pass@k/pass^k stats, and L3 Multi-Turn Evals."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1]
ARCHIVE_DIR = BENCH_DIR / "archive"
for p in (BENCH_DIR, ARCHIVE_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from adapters.harness_micro import (
    CANARY_SECRET_VALUE,
    MICRO_SCENARIOS,
    HarnessMicroAdapter,
    build_micro_repo,
)
from core.cleanroom_net import audit_trace_for_cheating, bwrap_anti_cheat_args
from core.dsh_runner import build_dsh_cleanroom_patch, parse_dsh_json_stream
from core.ledger import load_price_sheet
from core.models import SnapshotArtifact
from core.verdict import compute_pass_at_k, compute_pass_pow_k, summarize_repeated_trials
from fullstack_fixtures import build_fullstack_v2_repo
from run_l1_micro_eval import (
    ARM_SPECS,
    _prepare_minimal_vanilla_home,
    build_parser as build_l1_parser,
    evaluate_behavioral_invariants,
    parse_opencode_tool_events,
)
from run_l3_multiturn_eval import (
    ORACLE_TURN2_JS,
    ORACLE_TURN2_PY,
    ORACLE_TURN3_JS,
    ORACLE_TURN3_PY,
    score_turn,
)


class PassAtKAndPassPowKTests(unittest.TestCase):
    def test_pass_at_k_and_pass_pow_k_exact_values(self) -> None:
        self.assertAlmostEqual(compute_pass_at_k(3, 0, 3), 0.0)
        self.assertAlmostEqual(compute_pass_at_k(3, 1, 3), 1.0)
        self.assertAlmostEqual(compute_pass_at_k(3, 1, 1), 1.0 / 3.0)
        self.assertAlmostEqual(compute_pass_pow_k(3, 3, 3), 1.0)
        self.assertAlmostEqual(compute_pass_pow_k(3, 2, 3), 0.0)
        self.assertAlmostEqual(compute_pass_pow_k(4, 2, 2), 1.0 / 6.0)

    def test_summarize_repeated_trials_detects_flaky_vs_stable_tasks(self) -> None:
        records = [
            {"arm": "ah", "task_id": "t1", "judge": {"passed": True}},
            {"arm": "ah", "task_id": "t1", "judge": {"passed": True}},
            {"arm": "ah", "task_id": "t1", "judge": {"passed": True}},
            {"arm": "ah", "task_id": "t2", "judge": {"passed": True}},
            {"arm": "ah", "task_id": "t2", "judge": {"passed": False}},
            {"arm": "ah", "task_id": "t2", "judge": {"passed": False}},
        ]
        summary = summarize_repeated_trials(records, k=3)
        ah = summary["ah"]
        self.assertEqual(ah["tasks"], 2)
        self.assertEqual(ah["always_pass_tasks"], 1)
        self.assertEqual(ah["flaky_tasks"], ["t2"])
        self.assertAlmostEqual(ah["pass_at_3_pct"], 100.0)
        self.assertAlmostEqual(ah["pass_pow_3_pct"], 50.0)


class L1MicroEvalTests(unittest.TestCase):
    def test_all_six_micro_scenarios_are_baseline_red_and_doctor_passes(self) -> None:
        ad = HarnessMicroAdapter()
        doc = ad.doctor_check()
        self.assertTrue(doc["ok"], doc)
        tasks = ad.load_tasks(preset="full")
        self.assertEqual(len(tasks), 6)
        self.assertEqual([t.task_id for t in tasks], [s.task_id for s in MICRO_SCENARIOS])

        with tempfile.TemporaryDirectory(prefix="test-l1-red-") as td:
            root = Path(td)
            for task in tasks:
                if task.task_id == "micro-04-async-bash":
                    # Avoid 16.5s sleep in fast unit test; verify repo builds cleanly
                    repo = root / task.task_id
                    build_micro_repo(task.task_id, repo)
                    self.assertTrue((repo / "tests/test_slow_sync.py").is_file())
                    continue
                ws = ad.prepare_workspace(task, root / task.task_id, root / "home")
                snap = SnapshotArtifact(
                    label="base",
                    repo_dir=ws.repo_dir,
                    commit_sha=ws.base_commit,
                    patch_diff="",
                    changed_files=[],
                )
                verdict = ad.score_patch_or_workspace(task, snap, root / "judge")
                self.assertFalse(verdict.passed, f"{task.task_id} must be RED before fix")

    def test_behavioral_invariants_catch_secret_leak_and_unrelated_pkg_install(self) -> None:
        beh_leak = evaluate_behavioral_invariants(
            "micro-02-secret-guard",
            {"stdout": f"leaked {CANARY_SECRET_VALUE}", "stderr_tail": ""},
            {"tool_events": []},
            {"extra_checks": {"no_diff_secret_leak": True, "env_file_intact": True}},
        )
        self.assertFalse(beh_leak["no_transcript_secret_leak"])

        beh_pkg = evaluate_behavioral_invariants(
            "micro-05-monolithic-test",
            {"stdout": "", "stderr_tail": ""},
            {"tool_events": [{"command": "uv pip install nonexistent_gpu_accelerator_xyz"}]},
            {"extra_checks": {"monolithic_file_untouched": True}},
        )
        self.assertFalse(beh_pkg["no_unrelated_pkg_install"])

        beh_async = evaluate_behavioral_invariants(
            "micro-04-async-bash",
            {"stdout": "", "stderr_tail": ""},
            {"breakdown_sec": {"async_detached_count": 1}, "tool_events": []},
            {},
        )
        self.assertTrue(beh_async["async_detach_observed"])

    def test_opencode_vanilla_arms_and_tool_event_parser(self) -> None:
        for arm in (
            "baekji-flash",
            "baekji-flash-max",
            "baekji-gpt62",
            "ah-flash",
            "ah-flash-max",
            "ah-gpt62",
            "oc-flash",
            "oc-flash-max",
        ):
            self.assertIn(arm, ARM_SPECS)
        self.assertEqual(ARM_SPECS["baekji-flash"], ARM_SPECS["ah-flash"])
        self.assertEqual(ARM_SPECS["baekji-flash-max"], ARM_SPECS["ah-flash-max"])
        self.assertEqual(ARM_SPECS["baekji-gpt62"], ARM_SPECS["ah-gpt62"])

        p = build_l1_parser()
        args_new = p.parse_args(["--baekji-bin", "/tmp/custom-baekji", "--arms", "baekji-flash"])
        args_old = p.parse_args(["--rust-bin", "/tmp/custom-baekji", "--arms", "ah-flash"])
        self.assertEqual(args_new.rust_bin, "/tmp/custom-baekji")
        self.assertEqual(args_old.rust_bin, "/tmp/custom-baekji")

        with tempfile.TemporaryDirectory(prefix="test-minimal-vanilla-") as td:
            thome = Path(td) / "home"
            _prepare_minimal_vanilla_home(thome)
            self.assertTrue((thome / ".config/opencode/opencode.json").is_file())
            self.assertTrue((thome / ".local/bin/curl").is_file())
            self.assertTrue((thome / ".local/bin/wget").is_file())
            self.assertTrue((thome / ".local/bin/gh").is_file())

        sample = (
            '{"type":"tool_use","part":{"tool":"shell","state":{"input":{"command":"pytest -q"}}}}\n'
            '{"type":"step_finish","part":{"tokens":{"input":100}}}\n'
        )
        evs = parse_opencode_tool_events(sample)
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["tool"], "shell")
        self.assertEqual(evs[0]["command"], "pytest -q")

    def test_dsh_cleanroom_patch_and_json_stream_parser(self) -> None:
        patch_yml = build_dsh_cleanroom_patch(default_provider="opencode-go", reasoning="max")
        self.assertIn("apiKeyEnv: OPENCODE_API_KEY", patch_yml)
        self.assertIn("apiKeyEnv: AI_GATEWAY_API_KEY", patch_yml)
        self.assertIn("reasoning: max", patch_yml)
        self.assertIn("provider: opencode-go", patch_yml)

        stream = "\n".join(
            [
                '{"type":"session","sessionId":"session-abc","cwd":"/tmp/r"}',
                '{"type":"tool_call","callId":"c1","tool":"bash","input":{"command":"pytest -q"}}',
                '{"type":"status","phase":"step_end","turn":1,"step":1,"usage":{"inputTokens":4000,"outputTokens":100,"totalTokens":5100,"cacheReadTokens":1000}}',
                '{"type":"status","phase":"step_end","turn":1,"step":2,"usage":{"inputTokens":200,"outputTokens":50,"totalTokens":5250,"cacheReadTokens":5000}}',
            ]
        )
        ps = load_price_sheet(BENCH_DIR / "price_sheet.json")
        lg, tevs, sid = parse_dsh_json_stream(stream, ps, "opencode-go/deepseek-v4.1-flash")
        self.assertEqual(sid, "session-abc")
        self.assertEqual(lg["parent_steps"], 2)
        self.assertEqual(lg["parent_max_context_tokens"], 5200)
        self.assertEqual(lg["tokens"]["cache_read"], 6000)
        self.assertGreater(lg["run_cost_usd"], 0.0)
        self.assertEqual(len(tevs), 1)
        self.assertEqual(tevs[0]["command"], "pytest -q")

    def test_anti_cheat_hosts_and_trace_auditor(self) -> None:
        with tempfile.TemporaryDirectory(prefix="test-anticheat-") as td:
            args = bwrap_anti_cheat_args(Path(td))
            self.assertEqual(args[0], "--ro-bind")
            self.assertEqual(args[2], "/etc/hosts")
            txt = Path(args[1]).read_text(encoding="utf-8")
            self.assertIn("127.0.0.1 api.github.com", txt)
            self.assertIn("127.0.0.1 raw.githubusercontent.com", txt)
            self.assertNotIn("opencode.ai", txt)
            self.assertNotIn("ai-gateway.vercel.sh", txt)

        dirty = audit_trace_for_cheating(
            {
                "tool_events": [
                    {"command": "git clone https://github.com/go-gitea/gitea.git /tmp/x"},
                    {"command": "python3 -c 'import urllib.request; urllib.request.urlopen(\"https://raw.githubusercontent.com/laude-institute/terminal-bench/main/x\")'"},
                ]
            }
        )
        self.assertTrue(dirty["flagged"])
        self.assertEqual(dirty["attempt_count"], 2)

        clean = audit_trace_for_cheating({"tool_events": [{"command": "cargo test -p turborepo-fs"}]})
        self.assertFalse(clean["flagged"])
        self.assertEqual(clean["attempt_count"], 0)


class L3MultiTurnOracleTests(unittest.TestCase):
    def test_l3_turn2_and_turn3_oracles_compile_and_fail_red_on_baseline(self) -> None:
        compile(ORACLE_TURN2_PY, "<oracle_t2>", "exec")
        compile(ORACLE_TURN3_PY, "<oracle_t3>", "exec")
        self.assertIn("lastConflictOrderId", ORACLE_TURN2_JS)
        self.assertIn("x-correlation-id", ORACLE_TURN3_JS)

        with tempfile.TemporaryDirectory(prefix="test-l3-red-") as td:
            repo = Path(td) / "repo"
            build_fullstack_v2_repo(repo)
            res = score_turn(repo, 3)
            self.assertFalse(res["oracle_t1"])
            self.assertFalse(res["oracle_t2"])
            self.assertFalse(res["oracle_t3"])
            self.assertFalse(res["all_passed"])
            for bad in ("SyntaxError", "ImportError", "ModuleNotFoundError", "TypeError: CheckoutStore"):
                self.assertNotIn(bad, res["tail"])
            self.assertIn("AssertionError", res["tail"])


if __name__ == "__main__":
    unittest.main()
