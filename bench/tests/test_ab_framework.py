#!/usr/bin/env python3
"""Comprehensive unit & contract tests for the reusable A/B benchmark framework."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

import ab
from adapters import get_adapter, list_adapters
from adapters.base import SocketCommandBridge, init_git_repo, write_bridge_shim
from adapters.cleanroom import CleanroomAdapter
from adapters.git_history import GitHistoryAdapter
from adapters.polyglot import LANGUAGES, PolyglotAdapter
from adapters.swebench import (
    SWEBenchAdapter,
    _build_container_test_command,
    _grade_swebench_output,
    swebench_docker_image,
)
from adapters.tbench import TerminalBenchAdapter
from core.ledger import collect_tree_ledger, detect_quota_error, load_price_sheet, merge_stage_ledgers
from core.models import ArmConfig, ArmOverrides, SnapshotArtifact, WorkspaceHandle, load_model_profiles
from core.overrides import prepare_isolated_home
from core.pipeline import _detect_plan_review_failure, _extract_assistant_text
from core.snapshots import extract_pre_and_post_snapshots
from core.verdict import analyze_evaluator_2x2, compute_occam_verdict, render_suite_report, summarize_results

DOTFILES_REPO = Path(os.environ.get("BENCH_DOTFILES_REPO", Path.home() / "workspace/config/dotfiles"))


class OverridesAndIsolationTests(unittest.TestCase):
    def test_single_variable_overrides_and_worktree_snapshot_do_not_mutate_dotfiles(self) -> None:
        if not (DOTFILES_REPO / ".git").exists():
            self.skipTest("dotfiles checkout unavailable")
        profiles = load_model_profiles()
        no_claude = profiles["no-claude"]

        with tempfile.TemporaryDirectory(prefix="test-ab-overrides-") as tmp:
            root = Path(tmp)
            has_pre_ut = (
                subprocess.run(
                    ["git", "-C", str(DOTFILES_REPO), "rev-parse", "--verify", "624b342"],
                    capture_output=True,
                    check=False,
                ).returncode
                == 0
            )
            arm = ArmConfig(
                name="custom-ablation",
                description="test all override switches",
                execution_mode="single",
                agent="build",
                model_ref="@frontier_build",
                overrides=ArmOverrides(
                    mode="harness",
                    source="624b342" if has_pre_ut else "HEAD",
                    brake_agents=("build",),
                    allow_explore=False,
                    delegation_hint=False,
                    edit_lint=False,
                    stuck_detector=False,
                    allow_escalation=False,
                    opencode_patch={"tool_output": {"max_lines": 120}},
                ),
            )
            home = root / "home"
            prepare_isolated_home(arm, no_claude, home, DOTFILES_REPO, root / "staging")

            oc = json.loads((home / ".config/opencode/opencode.json").read_text(encoding="utf-8"))
            self.assertFalse(any("@slkiser/opencode-quota" in json.dumps(p) for p in oc.get("plugins", [])))
            self.assertEqual(oc["tool_output"]["max_lines"], 120)
            self.assertTrue(
                any(
                    p.get("action") == "subagent" and p.get("resource") == "explore" and p.get("effect") == "deny"
                    for p in oc["agents"]["build"]["permissions"]
                )
            )
            pg = (home / ".config/opencode/local-plugins/opencode-safety-guard/plan-guard.mjs").read_text(encoding="utf-8")
            self.assertIn('const BRAKE_AGENTS = new Set(["build"])', pg)

            srv = (home / ".config/opencode/local-plugins/opencode-delegation-hint/server.js").read_text(encoding="utf-8")
            self.assertIn("/* delegation_hint disabled */", srv)
            self.assertIn("/* edit_lint disabled */", srv)
            self.assertIn("/* stuck_detector disabled */", srv)

            # allow_escalation=False pins worker-strong to worker_default
            ws_md = (home / ".config/opencode/agents/worker-strong.md").read_text(encoding="utf-8")
            self.assertIn(f"model: {no_claude.worker_default}", ws_md)
            ev_md = (home / ".config/opencode/agents/evaluator.md").read_text(encoding="utf-8")
            self.assertIn(f"model: {no_claude.evaluator_final}", ev_md)

            # Non-invasive first_finalize snapshot marker injected into trial_home gate_finish.py ONLY
            gf = (home / ".config/opencode/scripts/gate_finish.py").read_text(encoding="utf-8")
            self.assertIn("first_finalize.json", gf)

            # Global cleanroom web/MCP/CLI isolation (default allow_web=False) applies to BOTH harness & vanilla!
            self.assertEqual(oc.get("mcp"), {"servers": {}})
            denied_build = {(p["action"], p["resource"], p["effect"]) for p in oc["agents"]["build"]["permissions"]}
            self.assertIn(("webfetch", "*", "deny"), denied_build)
            self.assertIn(("websearch", "*", "deny"), denied_build)
            self.assertIn(("subagent", "research-scout", "deny"), denied_build)
            self.assertIn(("subagent", "browser", "deny"), denied_build)
            self.assertFalse((home / ".config/opencode/agents/research-scout.md").exists())
            self.assertFalse((home / ".config/opencode/agents/browser.md").exists())
            self.assertIn("resource: research-scout\n    effect: deny", ev_md)
            self.assertTrue((home / ".local/bin/curl").is_file())
            self.assertTrue((home / ".local/bin/wget").is_file())
            self.assertTrue((home / ".local/bin/gh").is_file())

            # Vanilla mode strips everything except opencode-safety-guard AND still blocks web tools
            van_arm = ArmConfig(
                name="van",
                description="vanilla",
                execution_mode="single",
                agent="build",
                model_ref="@worker_default",
                overrides=ArmOverrides(mode="vanilla", source="HEAD"),
            )
            vhome = root / "vhome"
            prepare_isolated_home(van_arm, no_claude, vhome, DOTFILES_REPO, root / "staging")
            voc = json.loads((vhome / ".config/opencode/opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(len(voc["plugins"]), 1)
            self.assertIn("opencode-safety-guard", voc["plugins"][0])
            self.assertFalse((vhome / ".config/opencode/agents").exists())
            self.assertTrue(any(p.get("resource") == "webfetch" and p.get("effect") == "deny" for p in voc["policies"]))
            self.assertTrue((vhome / ".local/bin/curl").is_file())


class LedgerSnapshotsAndVerdictTests(unittest.TestCase):
    def test_split_ts_and_multi_stage_ledger_deduplication_and_quota_detection(self) -> None:
        sheet = load_price_sheet()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "opencode.db"
            conn = sqlite3.connect(db_path)
            conn.executescript(
                """
                CREATE TABLE session_v2 (
                    id TEXT PRIMARY KEY, parent_id TEXT, agent TEXT, model TEXT,
                    tokens_input INTEGER, tokens_output INTEGER, tokens_reasoning INTEGER,
                    tokens_cache_read INTEGER, tokens_cache_write INTEGER, time_created INTEGER
                );
                CREATE TABLE session_message (
                    id TEXT PRIMARY KEY, session_id TEXT, type TEXT, time_created INTEGER, data TEXT
                );
                CREATE TABLE session_part (
                    id TEXT PRIMARY KEY, message_id TEXT, session_id TEXT, type TEXT, data TEXT
                );
                """
            )
            # Stage 1 plan session
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("ses_plan", None, "plan", "openai/gpt-6.3-astra", 20_000, 1_000, 0, 0, 0, 1000),
            )
            # Stage 2 orchestrator session + post-finalize evaluator child session
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("ses_orch", None, "orchestrator", "openai/gpt-6.3-astra", 30_000, 2_000, 0, 0, 0, 2000),
            )
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("ses_eval", "ses_orch", "evaluator", "google-ai-plan/gemini-4-neon", 40_000, 2_000, 0, 0, 0, 3500),
            )
            # Messages before split (ts=2500) vs after split (ts=3600)
            conn.execute(
                "INSERT INTO session_message VALUES (?, ?, ?, ?, ?)",
                (
                    "m1",
                    "ses_orch",
                    "assistant",
                    2500,
                    json.dumps({"model": "openai/gpt-6.3-astra", "tokens": {"input": 30_000, "output": 2_000}}),
                ),
            )
            conn.execute(
                "INSERT INTO session_message VALUES (?, ?, ?, ?, ?)",
                (
                    "m2",
                    "ses_eval",
                    "assistant",
                    3600,
                    json.dumps({"model": "google-ai-plan/gemini-4-neon", "tokens": {"input": 40_000, "output": 2_000}}),
                ),
            )
            conn.commit()
            conn.close()

            l_plan = collect_tree_ledger(db_path, "ses_plan", sheet, "openai/gpt-6.3-astra")
            l_orch = collect_tree_ledger(db_path, "ses_orch", sheet, "openai/gpt-6.3-astra", split_ts_ms=3000)
            self.assertGreater(l_orch["pre_split_cost_usd"], 0.0)
            self.assertGreater(l_orch["post_split_cost_usd"], 0.0)

            # Duplicate stage referencing ses_plan again should NOT double-count tokens/cost
            merged = merge_stage_ledgers({"plan": l_plan, "plan_dup": l_plan, "orchestrator": l_orch})
            self.assertEqual(merged["session_count"], 3)
            self.assertAlmostEqual(merged["final_review_incremental_cost_usd"], l_orch["post_split_cost_usd"], places=5)
            self.assertAlmostEqual(
                merged["pre_final_review_cost_usd"] + merged["final_review_incremental_cost_usd"],
                merged["run_cost_usd"],
                places=5,
            )

        self.assertTrue(detect_quota_error('{"type":"provider.quota","msg":"limit"}', "", 1)[0])
        self.assertTrue(detect_quota_error("", "You have hit your weekly limit", 1)[0])
        self.assertFalse(detect_quota_error('{"type":"step_finish"}', "", 0)[0])

    def test_child_session_provider_quota_detected_in_tree_ledger(self) -> None:
        sheet = load_price_sheet()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "opencode.db"
            conn = sqlite3.connect(db_path)
            conn.executescript(
                """
                CREATE TABLE session_v2 (
                    id TEXT PRIMARY KEY, parent_id TEXT, agent TEXT, model TEXT,
                    tokens_input INTEGER, tokens_output INTEGER, tokens_reasoning INTEGER,
                    tokens_cache_read INTEGER, tokens_cache_write INTEGER, time_created INTEGER
                );
                CREATE TABLE session_message (
                    id TEXT PRIMARY KEY, session_id TEXT, type TEXT, time_created INTEGER, data TEXT
                );
                CREATE TABLE session_part (
                    id TEXT PRIMARY KEY, message_id TEXT, session_id TEXT, type TEXT, data TEXT
                );
                """
            )
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("ses_root", None, "orchestrator", "openai/gpt-6.3-astra", 10_000, 1_000, 0, 0, 0, 1000),
            )
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("ses_child_eval", "ses_root", "evaluator", "google-ai-plan/gemini-4-neon", 0, 0, 0, 0, 0, 1100),
            )
            conn.execute(
                "INSERT INTO session_message VALUES (?, ?, ?, ?, ?)",
                (
                    "m_idle",
                    "ses_child_eval",
                    "idle",
                    1105,
                    json.dumps(
                        {
                            "outcome": "failed",
                            "error": {
                                "type": "provider.quota",
                                "message": "You've reached your monthly Google AI Ultra allowance",
                            },
                        }
                    ),
                ),
            )
            conn.commit()
            conn.close()

            lg = collect_tree_ledger(db_path, "ses_root", sheet, "openai/gpt-6.3-astra")
            self.assertEqual(len(lg["quota_errors"]), 1)
            self.assertEqual(lg["quota_errors"][0]["agent"], "evaluator")
            self.assertEqual(lg["quota_errors"][0]["type"], "provider.quota")

    def test_pre_and_post_final_review_snapshot_extraction(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            home = root / "home"
            repo.mkdir()
            (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
            base = init_git_repo(repo, "base")

            # Commit 1 = pre-final-review candidate
            (repo / "app.py").write_text("x = 2\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "commit", "-am", "pre review"], check=True, capture_output=True)
            c1 = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True, capture_output=True, check=True).stdout.strip()

            marker = home / ".local/state/opencode/delegation-gate/first_finalize.json"
            marker.parent.mkdir(parents=True)
            marker.write_text(json.dumps({"head": c1, "baseHead": base, "ts_ms": 123456789}) + "\n", encoding="utf-8")

            # Commit 2 = post-final-review fix after evaluator caught edge case
            (repo / "app.py").write_text("x = 3\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "commit", "-am", "post review fix"], check=True, capture_output=True)

            ws = WorkspaceHandle(repo_dir=repo, base_commit=base)
            pre, post, ts = extract_pre_and_post_snapshots(ws, home, root)
            self.assertIsNotNone(pre)
            assert pre is not None
            self.assertEqual(ts, 123456789)
            self.assertEqual((pre.repo_dir / "app.py").read_text(encoding="utf-8"), "x = 2\n")
            self.assertEqual((post.repo_dir / "app.py").read_text(encoding="utf-8"), "x = 3\n")
            self.assertIn("+x = 2", pre.patch_diff)
            self.assertIn("+x = 3", post.patch_diff)

    def test_evaluator_2x2_matrix_rescue_regression_and_occam_verdicts(self) -> None:
        # 2 runs per arm -> 4 cells ([0,0], [0,1], [1,0], [1,1])
        records = [
            # plan OFF: task1 fails pre, RESCUED by final review! task2 passes both.
            {
                "arm": "run-plan-eval-off",
                "task_id": "t1",
                "duration_sec": 80.0,
                "judge_pre_final_review": {"passed": False, "baseline_passed": True},
                "judge": {"passed": True, "baseline_passed": True},
                "ledger": {
                    "run_cost_usd": 0.25,
                    "pre_final_review_cost_usd": 0.20,
                    "final_review_incremental_cost_usd": 0.05,
                    "total_tokens": 100_000,
                    "offloaded_token_share_pct": 50.0,
                    "parent_max_context_tokens": 20_000,
                    "cache_hit_pct": 80.0,
                    "total_tree_steps": 15,
                },
            },
            {
                "arm": "run-plan-eval-off",
                "task_id": "t2",
                "duration_sec": 70.0,
                "judge_pre_final_review": {"passed": True, "baseline_passed": True},
                "judge": {"passed": True, "baseline_passed": True},
                "ledger": {
                    "run_cost_usd": 0.22,
                    "pre_final_review_cost_usd": 0.18,
                    "final_review_incremental_cost_usd": 0.04,
                    "total_tokens": 90_000,
                    "offloaded_token_share_pct": 55.0,
                    "parent_max_context_tokens": 18_000,
                    "cache_hit_pct": 85.0,
                    "total_tree_steps": 14,
                },
            },
            # plan ON: task1 passes pre AND post; task2 passes pre, REGRESSED by final review!
            {
                "arm": "run-plan-eval-on",
                "task_id": "t1",
                "duration_sec": 95.0,
                "judge_pre_final_review": {"passed": True, "baseline_passed": True},
                "judge": {"passed": True, "baseline_passed": True},
                "ledger": {
                    "run_cost_usd": 0.30,
                    "pre_final_review_cost_usd": 0.26,
                    "final_review_incremental_cost_usd": 0.04,
                    "total_tokens": 120_000,
                    "offloaded_token_share_pct": 45.0,
                    "parent_max_context_tokens": 22_000,
                    "cache_hit_pct": 82.0,
                    "total_tree_steps": 18,
                },
            },
            {
                "arm": "run-plan-eval-on",
                "task_id": "t2",
                "duration_sec": 90.0,
                "judge_pre_final_review": {"passed": True, "baseline_passed": True},
                "judge": {"passed": False, "baseline_passed": True},
                "ledger": {
                    "run_cost_usd": 0.32,
                    "pre_final_review_cost_usd": 0.25,
                    "final_review_incremental_cost_usd": 0.07,
                    "total_tokens": 130_000,
                    "offloaded_token_share_pct": 42.0,
                    "parent_max_context_tokens": 25_000,
                    "cache_hit_pct": 79.0,
                    "total_tree_steps": 19,
                },
            },
        ]
        ev = analyze_evaluator_2x2(records)
        assert ev is not None
        self.assertEqual(ev["cells"]["00_no_review"]["passed"], 1)
        self.assertEqual(ev["cells"]["01_final_review_only"]["passed"], 2)
        self.assertEqual(ev["cells"]["10_plan_review_only"]["passed"], 2)
        self.assertEqual(ev["cells"]["11_plan_and_final_review"]["passed"], 1)
        self.assertEqual(ev["final_review_impact_without_plan_eval"]["rescued_tasks"], 1)
        self.assertEqual(ev["final_review_impact_with_plan_eval"]["regressed_tasks"], 1)

        summary = summarize_results(records, arm_order=["run-plan-eval-off", "run-plan-eval-on"], baseline_arm="run-plan-eval-off")
        md = render_suite_report(summary, records)
        self.assertIn("Evaluator 2×2", md)

        # Occam Verdict edge cases
        v_adopt_qual = compute_occam_verdict(
            {"pass_rate_pct": 70.0, "cost_of_pass_usd": 0.50},
            {"pass_rate_pct": 85.0, "cost_of_pass_usd": 0.55},
            {"ci95_low": -10.0},
        )
        self.assertEqual(v_adopt_qual["verdict"], "ADOPT")

        v_adopt_cost = compute_occam_verdict(
            {"pass_rate_pct": 100.0, "cost_of_pass_usd": 0.50},
            {"pass_rate_pct": 100.0, "cost_of_pass_usd": 0.35},
            {"ci95_low": 18.0},
        )
        self.assertEqual(v_adopt_cost["verdict"], "ADOPT")

        v_keep = compute_occam_verdict(
            {"pass_rate_pct": 100.0, "cost_of_pass_usd": 0.50},
            {"pass_rate_pct": 100.0, "cost_of_pass_usd": 0.45},
            {"ci95_low": 5.0},
        )
        self.assertEqual(v_keep["verdict"], "KEEP_SIMPLER")


class AdaptersAndCliTests(unittest.TestCase):
    def test_socket_command_bridge_roundtrip_and_long_path_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sock = root / "bridge.sock"
            shim = root / "bin/fake-exec"
            bridge = SocketCommandBridge(sock, lambda argv: (0, f"ECHO:{' '.join(argv)}\n", ""))
            try:
                write_bridge_shim(shim, bridge.sock_path)
                proc = subprocess.run([str(shim), "hello", "world"], text=True, capture_output=True, check=True)
                self.assertEqual(proc.stdout.strip(), "ECHO:hello world")
            finally:
                bridge.close()
            self.assertFalse(bridge.sock_path.exists())

            # Path > 108 bytes must automatically fall back to short /tmp socket with extra_binds
            long_sock = root / ("a" * 50) / ("b" * 50) / "too-long-socket-path.sock"
            bridge2 = SocketCommandBridge(long_sock, lambda argv: (0, "LONG_OK\n", ""))
            try:
                self.assertLess(len(str(bridge2.sock_path)), 100)
                self.assertEqual(len(bridge2.extra_binds), 1)
                write_bridge_shim(shim, bridge2.sock_path)
                proc2 = subprocess.run([str(shim)], text=True, capture_output=True, check=True)
                self.assertEqual(proc2.stdout.strip(), "LONG_OK")
            finally:
                bridge2.close()
            self.assertFalse(bridge2.sock_path.exists())

    def test_all_five_adapters_and_four_suites_registered(self) -> None:
        names = [n for n, _, _ in list_adapters()]
        self.assertEqual(
            names,
            [
                "cleanroom",
                "featurebench",
                "fullstack_v2",
                "git_history",
                "harness_micro",
                "polyglot",
                "swebench",
                "swebench_live",
                "swebench_pro",
                "tbench",
            ],
        )
        for suite_name in (
            "suite1_explore_collab",
            "suite2_evaluator_2x2",
            "suite3_worker_and_guards",
            "suite4_e2e_leaderboard",
        ):
            m = ab.load_suite_manifest(suite_name)
            arms = [ArmConfig.from_dict(a) for a in m["arms"]]
            tasks = CleanroomAdapter().load_tasks("quick")
            sched = ab.build_latin_schedule(tasks, arms, reps=1)
            self.assertEqual(len(sched), len(tasks) * len(arms))

    def test_swebench_stratified_loader_and_image_naming(self) -> None:
        self.assertEqual(
            swebench_docker_image("astropy__astropy-12318"),
            "swebench/sweb.eval.x86_64.astropy_1776_astropy-12318:latest",
        )
        dj_cmd = _build_container_test_command(
            "django/django",
            ["test_x (admin_views.tests.AdminViewTests)"],
            [],
            "",
        )
        self.assertIn("./tests/runtests.py", dj_cmd)
        self.assertIn("admin_views.tests", dj_cmd)
        # Ensure swebench restores test_patch target files before applying official test_patch
        swe_src = (BENCH_DIR / "adapters/swebench.py").read_text(encoding="utf-8")
        self.assertIn("git checkout -- {quoted_tf}", swe_src)

        # Official SWE-bench -rA grading ignores unrelated --network none failures outside FAIL_TO_PASS/PASS_TO_PASS
        pytest_out = (
            "PASSED test_requests.py::test_put_binary\n"
            "PASSED test_requests.py::test_basic\n"
            "FAILED test_requests.py::TestTimeout::test_connect_timeout\n"
        )
        ok_p, info_p = _grade_swebench_output(
            "psf/requests", pytest_out, 1, ["test_requests.py::test_put_binary"], ["test_requests.py::test_basic"]
        )
        self.assertTrue(ok_p)
        self.assertEqual(info_p["grade_mode"], "pytest_rA_exact")
        ok_f, _ = _grade_swebench_output(
            "psf/requests", pytest_out, 1, ["test_requests.py::test_missing"], ["test_requests.py::test_basic"]
        )
        self.assertFalse(ok_f)

        with tempfile.TemporaryDirectory() as tmp:
            jsonl = Path(tmp) / "swe.jsonl"
            rows = []
            repos = ("pytest-dev/pytest", "django/django", "sympy/sympy", "psf/requests", "pallets/flask")
            for i in range(30):
                repo = repos[i % len(repos)]
                n_files = (i % 4) + 1
                patch = "\n".join(f"diff --git a/src/f{k}.py b/src/f{k}.py" for k in range(n_files))
                rows.append(
                    {
                        "instance_id": f"{repo.replace('/', '__')}-{100 + i}",
                        "repo": repo,
                        "base_commit": "0" * 40,
                        "problem_statement": f"Fix issue {i}",
                        "patch": patch,
                        "test_patch": "diff --git a/tests/test_a.py b/tests/test_a.py",
                        "FAIL_TO_PASS": json.dumps(["tests/test_a.py::test_fix"]),
                        "PASS_TO_PASS": json.dumps([]),
                    }
                )
            jsonl.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

            ad = SWEBenchAdapter(dataset_path=jsonl)
            q1 = ad.load_tasks("quick")
            q2 = ad.load_tasks("quick")
            self.assertEqual(len(q1), 4)
            self.assertEqual([t.task_id for t in q1], [t.task_id for t in q2])
            core = ad.load_tasks("core")
            self.assertEqual(len(core), 18)
            full = ad.load_tasks("full")
            self.assertEqual(len(full), 30)

    def test_swebench_judge_uses_default_bridge_network(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ad = SWEBenchAdapter(dataset_path=root / "unused.jsonl")
            task = ad._row_to_task(
                {
                    "instance_id": "psf__requests-2931",
                    "repo": "psf/requests",
                    "base_commit": "0" * 40,
                    "problem_statement": "Fix binary put",
                    "patch": "diff --git a/requests/models.py b/requests/models.py\n",
                    "test_patch": "diff --git a/test_requests.py b/test_requests.py\n",
                    "FAIL_TO_PASS": json.dumps(["test_requests.py::TestRequests::test_binary_put"]),
                    "PASS_TO_PASS": json.dumps([
                        "test_requests.py::TestTimeout::test_connect_timeout",
                        "test_requests.py::TestRequests::test_basic_auth[test-test-Basic",
                    ]),
                }
            )
            captured: list[list[str]] = []

            def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                captured.append(list(cmd))
                out = (
                    "PASSED test_requests.py::TestRequests::test_binary_put\n"
                    "PASSED test_requests.py::TestTimeout::test_connect_timeout\n"
                    "PASSED test_requests.py::TestRequests::test_basic_auth[test-test-Basic dGVzdDp0ZXN0]\n"
                )
                return subprocess.CompletedProcess(cmd, 1, stdout=out, stderr="")

            with mock.patch("adapters.swebench.docker_info", return_value=(True, "29.7.2")), mock.patch(
                "adapters.swebench.subprocess.run", side_effect=fake_run
            ):
                verdict = ad.score_patch_or_workspace(
                    task,
                    SnapshotArtifact("final", root, "0" * 40, "diff --git a/requests/models.py b/requests/models.py\n", ("requests/models.py",)),
                    root,
                )

            self.assertTrue(verdict.passed)
            self.assertEqual(len(captured), 1)
            self.assertEqual(captured[0][:3], ["docker", "run", "--rm"])
            self.assertNotIn("--network", captured[0])

    def test_polyglot_six_language_loader_strips_reference_solutions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ds = root / "poly"
            for lang in LANGUAGES:
                for idx in range(4):
                    ex = ds / lang / "exercises" / "practice" / f"ex-{idx}"
                    (ex / ".docs").mkdir(parents=True)
                    (ex / ".meta").mkdir(parents=True)
                    (ex / ".docs/instructions.md").write_text(f"Solve {lang} ex-{idx}\n", encoding="utf-8")
                    (ex / ".meta/config.json").write_text(
                        json.dumps({"files": {"solution": ["sol.txt"], "test": ["test.txt"], "example": [".meta/example.txt"]}}),
                        encoding="utf-8",
                    )
                    (ex / ".meta/example.txt").write_text("SECRET ANSWER\n", encoding="utf-8")
                    (ex / "sol.txt").write_text("stub\n", encoding="utf-8")
                    (ex / "test.txt").write_text("test\n", encoding="utf-8")

            ad = PolyglotAdapter(dataset_dir=ds)
            q = ad.load_tasks("quick")
            self.assertEqual(len(q), 6)
            self.assertEqual({t.language for t in q}, set(LANGUAGES))
            core = ad.load_tasks("core")
            self.assertEqual(len(core), 18)

            # Verify prepare_workspace strips `.meta` reference solutions cleanly
            ws = ad.prepare_workspace(q[0], root / "run", root / "home")
            try:
                self.assertFalse((ws.repo_dir / ".meta").exists())
                self.assertTrue((ws.repo_dir / "sol.txt").is_file())
                self.assertTrue((root / "home/.local/bin/polyglot-test").is_file())
            finally:
                ws.cleanup()

    def test_tbench_parses_harbor_and_legacy_v1_formats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "tb"
            # Harbor format
            t1 = root / "tasks" / "harbor-fix"
            (t1 / "environment").mkdir(parents=True)
            (t1 / "tests").mkdir(parents=True)
            (t1 / "task.toml").write_text('[metadata]\ncategory = "build"\ndifficulty = "hard"\n', encoding="utf-8")
            (t1 / "instruction.md").write_text("Fix the broken CMake build.\n", encoding="utf-8")
            (t1 / "environment/Dockerfile").write_text("FROM alpine:3.20\n", encoding="utf-8")
            (t1 / "tests/test.sh").write_text("#!/bin/sh\necho 1 > /logs/verifier/reward.txt\n", encoding="utf-8")

            # Legacy v1 format
            t2 = root / "tasks" / "legacy-git"
            (t2 / "tests").mkdir(parents=True)
            (t2 / "task.yaml").write_text(
                "instruction: |\n  Recover the lost commit.\ncategory: git\ndifficulty: easy\n",
                encoding="utf-8",
            )
            (t2 / "Dockerfile").write_text("FROM alpine:3.20\n", encoding="utf-8")
            (t2 / "run-tests.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")

            ad = TerminalBenchAdapter(dataset_dir=root)
            tasks = ad.load_tasks("full")
            self.assertEqual({t.task_id for t in tasks}, {"harbor-fix", "legacy-git"})
            by_id = {t.task_id: t for t in tasks}
            self.assertEqual(by_id["harbor-fix"].tier, 3)
            self.assertEqual(by_id["harbor-fix"].metadata["format"], "harbor")
            self.assertEqual(by_id["legacy-git"].tier, 1)
            self.assertEqual(by_id["legacy-git"].metadata["format"], "v1")

    def test_git_history_custom_manifest_red_to_green_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_repo = root / "src"
            src_repo.mkdir()
            (src_repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
            (src_repo / "tests").mkdir()
            (src_repo / "tests/test_calc.py").write_text(
                "import unittest\nfrom calc import add\nclass T(unittest.TestCase):\n    def test_smoke(self): self.assertIsNotNone(add(1, 1))\n",
                encoding="utf-8",
            )
            c_start = init_git_repo(src_repo, "buggy")

            (src_repo / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            (src_repo / "tests/test_calc.py").write_text(
                "import unittest\nfrom calc import add\nclass T(unittest.TestCase):\n    def test_add(self): self.assertEqual(add(2, 3), 5)\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "-C", str(src_repo), "commit", "-am", "fix"], check=True, capture_output=True)
            c_sol = subprocess.run(["git", "-C", str(src_repo), "rev-parse", "HEAD"], text=True, capture_output=True, check=True).stdout.strip()

            manifest = root / "manifest.json"
            manifest.write_text(
                json.dumps(
                    [
                        {
                            "task_id": "calc-fix",
                            "repo_path": str(src_repo),
                            "start_commit": c_start,
                            "solution_commit": c_sol,
                            "prompt": "Fix add()",
                            "restore_test_prefix": "tests/",
                            "hidden_test_paths": ["tests/test_calc.py"],
                            "judge_commands": [["python3", "-m", "unittest", "discover", "-s", "tests"]],
                        }
                    ]
                ),
                encoding="utf-8",
            )
            ad = GitHistoryAdapter(manifest_path=manifest)
            task = ad.load_tasks("quick")[0]
            ws = ad.prepare_workspace(task, root / "run", root / "home")
            # Red initially
            v_red = ad.score_patch_or_workspace(
                task, SnapshotArtifact("init", ws.repo_dir, ws.base_commit, "", ()), root
            )
            self.assertFalse(v_red.passed)
            # Green after fix
            (ws.repo_dir / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            v_green = ad.score_patch_or_workspace(
                task, SnapshotArtifact("fixed", ws.repo_dir, ws.base_commit, "", ()), root
            )
            self.assertTrue(v_green.passed)

    def test_detect_plan_review_failure_reads_feature_state_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            state_file = (
                home
                / ".local/state/opencode/delegation-gate/repos/deadbeef12345678/features/bench-demo.json"
            )
            state_file.parent.mkdir(parents=True)
            state_file.write_text(
                json.dumps({"planReview": {"verdict": "pass", "summary": "ok"}}),
                encoding="utf-8",
            )
            self.assertEqual(_detect_plan_review_failure(home), (False, ""))

            state_file.write_text(
                json.dumps({"planReview": {"verdict": "fail", "summary": "비양수 대체 전 방향 판별 오류"}}),
                encoding="utf-8",
            )
            failed, summary = _detect_plan_review_failure(home)
            self.assertTrue(failed)
            self.assertIn("비양수", summary)

            ndjson = "\n".join(
                [
                    json.dumps({"type": "step_finish", "part": {"tokens": {"input": 10}}}),
                    json.dumps({"type": "text", "part": {"text": "[Major] 방향 복원 순서 수정 필요"}}),
                ]
            )
            self.assertEqual(_extract_assistant_text(ndjson), "[Major] 방향 복원 순서 수정 필요")

    def test_capture_workspace_snapshot_includes_untracked_new_files(self) -> None:
        from adapters.base import init_git_repo
        from core.models import WorkspaceHandle
        from core.snapshots import capture_workspace_snapshot

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            (repo / "existing.py").write_text("x = 1\n", encoding="utf-8")
            base = init_git_repo(repo, message="init")
            (repo / "existing.py").write_text("x = 2\n", encoding="utf-8")
            (repo / "brand_new.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")

            snap = capture_workspace_snapshot(WorkspaceHandle(repo_dir=repo, base_commit=base), label="test")
            self.assertIn("brand_new.py", snap.changed_files)
            self.assertIn("diff --git a/brand_new.py b/brand_new.py", snap.patch_diff)
            self.assertIn("new file mode", snap.patch_diff)
            self.assertIn("return 'hi'", snap.patch_diff)
            # Real git index must remain untouched (brand_new.py still untracked)
            status = subprocess.run(
                ["git", "-C", str(repo), "status", "--porcelain"],
                text=True,
                capture_output=True,
                check=True,
            ).stdout
            self.assertIn("?? brand_new.py", status)

    def test_swebench_pro_adapter_loads_harbor_tasks(self) -> None:
        from adapters.swebench_pro import SWEBenchProAdapter

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "pro"
            iid = "instance_flipt-io__flipt-2ca5dfb3513e4e786d2b037075617cccc286d5c3"
            tdir = root / "v2" / "tasks" / iid
            (tdir / "tests").mkdir(parents=True)
            (root / "v2" / "hard51_ids.txt").write_text(f"{iid}\n", encoding="utf-8")
            (tdir / "task.toml").write_text(
                '[environment]\ndocker_image = "ghcr.io/scaleapi/swe-bench_pro-v2:' + iid + '"\n'
                '[agent]\ntimeout_sec = 1200\n',
                encoding="utf-8",
            )
            (tdir / "instruction.md").write_text("Fix flag evaluation bug.\n", encoding="utf-8")
            (tdir / "tests" / "test.sh").write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
            (tdir / "tests" / "config.json").write_text(
                json.dumps({"selected_test_files_to_run": ["TestLoad"]}),
                encoding="utf-8",
            )

            ad = SWEBenchProAdapter(dataset_dir=root)
            tasks = ad.load_tasks(preset="quick")
            self.assertEqual(len(tasks), 1)
            self.assertEqual(tasks[0].task_id, iid)
            self.assertEqual(tasks[0].language, "go")
            self.assertTrue(tasks[0].metadata["hard"])
            self.assertEqual(tasks[0].metadata["repo"], "flipt-io/flipt")

    def test_featurebench_strips_runtime_boilerplate_and_preserves_f2p_failure_tail(self) -> None:
        from adapters.featurebench import _row_to_task, format_featurebench_output_tail

        row = {
            "instance_id": "pydata__xarray.test.lv1",
            "repo": "pydata/xarray",
            "image_name": "example/xarray:latest",
            "FAIL_TO_PASS": ["xarray/tests/test_backends_chunks.py"],
            "PASS_TO_PASS": ["xarray/tests/test_assertions.py"],
            "problem_statement": (
                "## Task\n"
                "- Implement chunk alignment.\n"
                "- We've already installed all the environments and dependencies you need, "
                "you don't need to install any dependencies, just focus on writing the code!\n"
                "All required dependencies are already installed; do not fetch or install additional packages.\n"
                "## Interface Descriptions\n"
                "def grid_rechunk(): pass\n"
            ),
        }
        task = _row_to_task(row)
        self.assertNotIn("already installed", task.prompt)
        self.assertNotIn("호스트에 프로젝트 의존성이 모두 설치되어 있지 않다면", task.prompt)
        self.assertIn("Implement chunk alignment.", task.prompt)
        self.assertIn("def grid_rechunk(): pass", task.prompt)

        f2p_out = "E   NameError: name '_contains_cftime_datetimes' is not defined\n=== 9 failed, 9 passed ==="
        p2p_out = "PASSED xarray/tests/test_assertions.py\n" * 80 + "=== 101 passed ==="
        tail = format_featurebench_output_tail(1, f2p_out, p2p_out, f2p_out + "\n" + p2p_out)
        self.assertIn("NameError: name '_contains_cftime_datetimes' is not defined", tail)
        self.assertIn("=== F2P TAIL ===", tail)
        self.assertIn("101 passed", tail)

    def test_doctor_passes_without_dotfiles_and_fails_with_strict_local(self) -> None:
        import contextlib
        import io
        from unittest import mock

        with tempfile.TemporaryDirectory(prefix="test-missing-dotfiles-") as tmp:
            missing = str(Path(tmp) / "nonexistent-dotfiles")
            with mock.patch.dict(os.environ, {"BENCH_DOTFILES_REPO": missing}, clear=False):
                buf_default = io.StringIO()
                with contextlib.redirect_stdout(buf_default):
                    rc_default = ab.main(["doctor"])
                out_default = buf_default.getvalue()
                self.assertEqual(rc_default, 0, out_default)
                self.assertIn("[SKIP] dotfiles_repo", out_default)
                self.assertIn("[SKIP] isolated_home_overrides", out_default)
                self.assertIn("[SKIP] adapter:git_history", out_default)

                buf_strict = io.StringIO()
                with contextlib.redirect_stdout(buf_strict):
                    rc_strict = ab.main(["doctor", "--strict-local"])
                out_strict = buf_strict.getvalue()
                self.assertEqual(rc_strict, 1, out_strict)
                self.assertIn("[FAIL] dotfiles_repo", out_strict)
                self.assertIn("[FAIL] adapter:git_history", out_strict)


if __name__ == "__main__":
    unittest.main()
