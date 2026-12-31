#!/usr/bin/env python3
"""Phase 0 contract tests: MECE verdict stats, orthogonal overrides + Node ESM syntax/runtime checks, and behavioral ledger."""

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

from core.ledger import collect_tree_ledger, load_price_sheet, merge_stage_ledgers
from core.models import ArmConfig, ArmOverrides, load_model_profiles
from core.overrides import prepare_isolated_home
from core.verdict import compute_occam_verdict, exact_mcnemar_p, paired_outcome_and_cop_ci, summarize_results

DOTFILES_REPO = Path(os.environ.get("BENCH_DOTFILES_REPO", Path.home() / "workspace/config/dotfiles"))


class Phase0VerdictStatsTests(unittest.TestCase):
    def test_percentage_scale_bug_fixed_and_mece_states(self) -> None:
        # 0.04%p micro noise must NOT trigger ADOPT
        v_noise = compute_occam_verdict(
            {"pass_rate_pct": 80.0, "cost_of_pass_usd": 0.10},
            {"pass_rate_pct": 80.04, "cost_of_pass_usd": 0.11},
            {"ci95_low": -12.0},
            paired_outcome={"paired_tasks": 10, "rescued": 0, "regressed": 0, "mcnemar_p": 1.0, "ci95_low": -12.0},
        )
        self.assertEqual(v_noise["verdict"], "KEEP_SIMPLER")

        # +1 net rescued out of 10 (+10%p) has McNemar p=1.0 and net_rescued < 3 -> INCONCLUSIVE
        records_1 = []
        for i in range(10):
            b_pass = i < 7
            c_pass = i < 8  # 1 rescued, 0 regressed
            records_1.append({"task_id": f"t{i}", "arm": "base", "duration_sec": 10.0, "judge": {"passed": b_pass}, "ledger": {"run_cost_usd": 0.05, "total_tokens": 1000, "offloaded_token_share_pct": 0.0, "parent_max_context_tokens": 1000, "cache_hit_pct": 0.0, "total_tree_steps": 3}})
            records_1.append({"task_id": f"t{i}", "arm": "cand", "duration_sec": 10.0, "judge": {"passed": c_pass}, "ledger": {"run_cost_usd": 0.05, "total_tokens": 1000, "offloaded_token_share_pct": 0.0, "parent_max_context_tokens": 1000, "cache_hit_pct": 0.0, "total_tree_steps": 3}})
        s1 = summarize_results(records_1, arm_order=["base", "cand"], baseline_arm="base")
        self.assertEqual(s1["occam_verdicts"]["cand_vs_base"]["verdict"], "INCONCLUSIVE")

        # +3 net rescued out of 10 (+30%p) -> ADOPT
        records_3 = []
        for i in range(10):
            b_pass = i < 5
            c_pass = i < 8  # 3 rescued, 0 regressed
            records_3.append({"task_id": f"t{i}", "arm": "base", "duration_sec": 10.0, "judge": {"passed": b_pass}, "ledger": {"run_cost_usd": 0.05, "total_tokens": 1000, "offloaded_token_share_pct": 0.0, "parent_max_context_tokens": 1000, "cache_hit_pct": 0.0, "total_tree_steps": 3}})
            records_3.append({"task_id": f"t{i}", "arm": "cand", "duration_sec": 10.0, "judge": {"passed": c_pass}, "ledger": {"run_cost_usd": 0.05, "total_tokens": 1000, "offloaded_token_share_pct": 0.0, "parent_max_context_tokens": 1000, "cache_hit_pct": 0.0, "total_tree_steps": 3}})
        s3 = summarize_results(records_3, arm_order=["base", "cand"], baseline_arm="base")
        self.assertEqual(s3["occam_verdicts"]["cand_vs_base"]["verdict"], "ADOPT")

    def test_zero_pass_bootstrap_safety_and_exact_mcnemar(self) -> None:
        self.assertEqual(exact_mcnemar_p(0, 0), 1.0)
        self.assertLess(exact_mcnemar_p(4, 0), 0.15)
        self.assertLess(exact_mcnemar_p(5, 0), 0.10)

        # All-fail small sample must never raise ZeroDivisionError in CoP bootstrap
        zero_records = [
            {"task_id": f"t{i}", "arm": arm, "judge": {"passed": False}, "ledger": {"run_cost_usd": 0.1}}
            for i in range(4)
            for arm in ("base", "cand")
        ]
        out = paired_outcome_and_cop_ci(zero_records, "base", "cand", n_boot=200)
        self.assertEqual(out["paired_tasks"], 4)
        self.assertIsNone(out["cop_saving_pct_point"])
        self.assertEqual(out["valid_draw_ratio"], 0.0)


class Phase0OrthogonalOverridesTests(unittest.TestCase):
    def test_a0_a1_a2a_a2b_s2_s3_d1_b6_isolation_and_node_runtime(self) -> None:
        if not (DOTFILES_REPO / ".git").exists():
            self.skipTest("dotfiles checkout unavailable")
        profile = load_model_profiles()["openai-go"]

        with tempfile.TemporaryDirectory(prefix="test-phase0-ov-") as tmp:
            root = Path(tmp)
            staging = root / "staging"

            # A0: vanilla with runtime limits preserved
            a0 = ArmConfig("A0", "vanilla norm", "single", "build", "@worker_default", ArmOverrides(mode="vanilla", source="WORKTREE"))
            h_a0 = root / "a0"
            prepare_isolated_home(a0, profile, h_a0, DOTFILES_REPO, staging)
            oc_a0 = json.loads((h_a0 / ".config/opencode/opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(oc_a0["tool_output"]["max_lines"], 300)
            self.assertIn("compaction", oc_a0)
            self.assertEqual(len(oc_a0["plugins"]), 1)

            # A1: vanilla + pure fatal-edit-lint ONLY (zero hint/stuck/questionGuard hooks)
            a1 = ArmConfig("A1", "vanilla+lint", "single", "build", "@worker_default", ArmOverrides(mode="vanilla", source="WORKTREE", edit_lint=True))
            h_a1 = root / "a1"
            prepare_isolated_home(a1, profile, h_a1, DOTFILES_REPO, staging)
            oc_a1 = json.loads((h_a1 / ".config/opencode/opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(len(oc_a1["plugins"]), 2)
            srv_a1 = h_a1 / ".config/opencode/local-plugins/opencode-delegation-hint/server.js"
            srv_txt = srv_a1.read_text(encoding="utf-8")
            self.assertNotIn("createDelegationHint", srv_txt)
            self.assertNotIn("createStuckDetector", srv_txt)
            self.assertNotIn("createQuestionGuard", srv_txt)
            subprocess.run(["node", "--check", str(srv_a1)], check=True, capture_output=True)

            # A2a: instructions ONLY (skills and subagent schemas physically deleted)
            a2a = ArmConfig(
                "A2a",
                "instructions only",
                "single",
                "build",
                "@worker_default",
                ArmOverrides(
                    mode="harness",
                    source="WORKTREE",
                    include_instructions=True,
                    include_skills=False,
                    include_subagent_schemas=False,
                    edit_lint=False,
                    stuck_detector=False,
                    delegation_hint=False,
                ),
            )
            h_a2a = root / "a2a"
            prepare_isolated_home(a2a, profile, h_a2a, DOTFILES_REPO, staging)
            oc_a2a = json.loads((h_a2a / ".config/opencode/opencode.json").read_text(encoding="utf-8"))
            self.assertTrue((h_a2a / ".config/opencode/AGENTS.md").is_file())
            self.assertFalse((h_a2a / ".config/opencode/skills").exists())
            self.assertFalse((h_a2a / ".config/opencode/agents").exists())
            self.assertNotIn("skills", oc_a2a)
            self.assertNotIn("explore", oc_a2a.get("agents", {}))

            # S2 vs S3 + D1: Node ESM runtime check on patched plan-guard.mjs & stuck-detector.mjs
            has_pre_ut = (
                subprocess.run(
                    ["git", "-C", str(DOTFILES_REPO), "rev-parse", "--verify", "624b342"],
                    capture_output=True,
                    check=False,
                ).returncode
                == 0
            )
            plugin_src = "624b342" if has_pre_ut else "WORKTREE"
            s2 = ArmConfig(
                "S2",
                "explore + direct test",
                "single",
                "build",
                "@worker_default",
                ArmOverrides(
                    mode="harness",
                    source=plugin_src,
                    allow_general=False,
                    subagent_routing_mode="s2_explore_direct_test",
                    delegation_hint=False,
                    stuck_detector=False,
                ),
            )
            h_s2 = root / "s2"
            prepare_isolated_home(s2, profile, h_s2, DOTFILES_REPO, staging)
            pg_s2 = h_s2 / ".config/opencode/local-plugins/opencode-safety-guard/plan-guard.mjs"
            subprocess.run(["node", "--check", str(pg_s2)], check=True, capture_output=True)

            s3 = ArmConfig(
                "S3",
                "explore + general test summary + d1 pivot",
                "single",
                "build",
                "@worker_default",
                ArmOverrides(
                    mode="harness",
                    source=plugin_src,
                    general_read_only=True,
                    subagent_routing_mode="s3_explore_general_test",
                    stuck_detector=True,
                    stuck_prompt_mode="build_hypothesis_pivot",
                ),
            )
            h_s3 = root / "s3"
            prepare_isolated_home(s3, profile, h_s3, DOTFILES_REPO, staging)
            pg_s3 = h_s3 / ".config/opencode/local-plugins/opencode-safety-guard/plan-guard.mjs"
            sd_s3 = h_s3 / ".config/opencode/local-plugins/opencode-delegation-hint/stuck-detector.mjs"
            subprocess.run(["node", "--check", str(pg_s3)], check=True, capture_output=True)
            subprocess.run(["node", "--check", str(sd_s3)], check=True, capture_output=True)

            # Execute actual Node behavior assertions on S2, S3, and D1!
            node_probe = f"""
import {{ createPlanGuard }} from {json.dumps(pg_s3.as_uri())};
import {{ createPlanGuard as createS2 }} from {json.dumps(pg_s2.as_uri())};
import {{ createStuckDetector }} from {json.dumps(sd_s3.as_uri())};

// 1. S3 denies parent build running pytest directly, allows child general session
const ctxS3 = {{
  session: {{
    get: async ({{ sessionID }}) => sessionID === "child_gen"
      ? {{ agent: "general", parentID: "root_build" }}
      : {{ agent: "build" }}
  }}
}};
const g3 = createPlanGuard(ctxS3);
const denyParent = await g3.evaluate({{ action: "shell", sessionID: "root_build", resources: ["pytest -q"] }}, {{ command: "pytest -q" }});
if (!denyParent || denyParent.effect !== "deny" || !denyParent.reason.includes("general")) {{
  throw new Error("S3 failed to route parent pytest to general: " + JSON.stringify(denyParent));
}}
const allowChild = await g3.evaluate({{ action: "shell", sessionID: "child_gen", resources: ["pytest -q"] }}, {{ command: "pytest -q" }});
if (allowChild !== null) {{
  throw new Error("S3 blocked child general pytest: " + JSON.stringify(allowChild));
}}

// 2. S2 brakes search after 3 steps but exempts direct pytest run on parent build
const ctxS2 = {{ session: {{ get: async () => ({{ agent: "build" }}) }} }};
const g2 = createS2(ctxS2);
for (let i = 1; i <= 3; i++) {{
  await g2.after({{ tool: "grep", status: "completed", sessionID: "b1", messageID: "m" + i, input: {{ pattern: "foo" }} }});
}}
const brakedGrep = await g2.evaluate({{ action: "grep", sessionID: "b1" }}, {{ input: {{ pattern: "bar" }} }});
if (!brakedGrep || brakedGrep.effect !== "deny") {{
  throw new Error("S2 failed to brake 4th grep");
}}
const exemptPytest = await g2.evaluate({{ action: "shell", sessionID: "b1", resources: ["pytest -q"] }}, {{ command: "pytest -q" }});
if (exemptPytest !== null) {{
  throw new Error("S2 failed to exempt direct pytest: " + JSON.stringify(exemptPytest));
}}

// 3. D1 triggers on build after 3 identical failures WITHOUT surrender text
const sd = createStuckDetector();
let ev;
for (let i = 0; i < 3; i++) {{
  ev = {{ agent: "build", sessionID: "b1", tool: "shell", status: "completed", input: {{ command: "false" }}, result: {{ metadata: {{ exitCode: 1 }}, content: [{{ type: "text", text: "boom" }}] }} }};
  sd.after(ev);
}}
const injected = ev.result.content.map(c => c.text).join("\\n");
if (!injected.includes("[반복 실패 감지]") || injected.includes("NEED: model") || injected.includes("NEED: plan")) {{
  throw new Error("D1 stuck detector message invalid: " + injected);
}}
"""
            subprocess.run(["node", "--input-type=module", "-e", node_probe], check=True, capture_output=True, text=True)

            # B6: spec_only contract check
            b6 = ArmConfig("B6", "spec only", "single", "build", "@frontier_build", ArmOverrides(mode="harness", source="WORKTREE", spec_only=True))
            h_b6 = root / "b6"
            prepare_isolated_home(b6, profile, h_b6, DOTFILES_REPO, staging)
            oc_b6 = json.loads((h_b6 / ".config/opencode/opencode.json").read_text(encoding="utf-8"))
            b_perms = {(p["action"], p["resource"], p["effect"]) for p in oc_b6["agents"]["build"]["permissions"]}
            for act in ("edit", "write", "patch", "apply_patch", "multiedit"):
                self.assertIn((act, "*", "deny"), b_perms)
            self.assertIn("400단어 / 45줄 이내", oc_b6["agents"]["build"]["system"])


class Phase0BehavioralLedgerTests(unittest.TestCase):
    def test_behavioral_subagent_and_hook_metrics(self) -> None:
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
                ("root1", None, "build", "openai/gpt-6.2-sol", 15_000, 1_000, 0, 5_000, 0, 1000),
            )
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("exp1", "root1", "explore", "opencode-go/deepseek-v4.1-flash", 10_000, 500, 0, 0, 0, 1100),
            )
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("gen1", "root1", "general", "opencode-go/deepseek-v4.1-flash", 12_000, 400, 0, 0, 0, 1200),
            )
            conn.execute(
                "INSERT INTO session_message VALUES (?, ?, 'assistant', ?, ?)",
                ("m1", "root1", 1010, json.dumps({"model": "openai/gpt-6.2-sol", "tokens": {"input": 4200, "output": 120, "cache": {"read": 1800}}})),
            )
            conn.execute(
                "INSERT INTO session_message VALUES (?, ?, 'assistant', ?, ?)",
                ("m2", "root1", 1300, json.dumps({"model": "openai/gpt-6.2-sol", "tokens": {"input": 10800, "output": 880, "cache": {"read": 3200}}})),
            )
            parts = [
                ("p1", "m1", "root1", {"name": "subagent", "state": {"status": "completed", "input": {"agent": "explore", "prompt": "find files"}, "metadata": {"sessionID": "exp1"}}}),
                ("p2", "m1", "root1", {"name": "subagent", "state": {"status": "completed", "input": {"sessionID": "exp1", "prompt": "dig deeper into auth"}}}),
                ("p3", "m2", "root1", {"name": "read", "state": {"status": "completed", "input": {"path": "src/auth.py", "limit": 120}}}),
                ("p4", "m2", "root1", {"name": "edit", "state": {"status": "completed", "input": {"path": "src/auth.py"}, "content": [{"type": "text", "text": "ok\n[편집 직후 구문/린트 감지]\nF821 undefined"}]}}),
                ("p5", "m2", "root1", {"name": "subagent", "state": {"status": "completed", "input": {"agent": "general", "prompt": "run pytest and summarize"}, "metadata": {"sessionID": "gen1"}}}),
                ("p6", "m2", "gen1", {"name": "shell", "state": {"status": "completed", "input": {"command": "pytest -q"}, "metadata": {"exit": 0}}}),
            ]
            for pid, mid, sid, payload in parts:
                conn.execute("INSERT INTO session_part VALUES (?, ?, ?, 'tool', ?)", (pid, mid, sid, json.dumps(payload, ensure_ascii=False)))
            conn.commit()
            conn.close()

            lg = collect_tree_ledger(db_path, "root1", sheet, "openai/gpt-6.2-sol")
            self.assertEqual(lg["first_turn_input_tokens"], 6000)
            self.assertEqual(lg["explore_calls"], 2)
            self.assertEqual(lg["general_calls"], 1)
            self.assertEqual(lg["subagent_followup_calls"], 1)
            self.assertEqual(lg["post_delegate_direct_reads"], 1)
            self.assertEqual(lg["post_delegate_bounded_reads"], 1)
            self.assertEqual(lg["edit_lint_triggers"], 1)
            self.assertEqual(lg["parent_direct_test_runs"], 0)
            self.assertEqual(lg["subagent_test_runs"], 1)
            self.assertEqual(lg["root_edit_calls"], 1)
            self.assertEqual(lg["verify_calls_after_last_edit"], 1)

            merged = merge_stage_ledgers({"execute": lg})
            self.assertEqual(merged["first_turn_input_tokens"], 6000)
            self.assertEqual(merged["explore_calls"], 2)
            self.assertEqual(merged["subagent_test_runs"], 1)

    def test_go_build_and_go_vet_counted_as_post_edit_verification(self) -> None:
        from core.ledger import _is_test_or_verify_shell
        self.assertTrue(_is_test_or_verify_shell("go build ./...", strict_suite_only=False))
        self.assertTrue(_is_test_or_verify_shell("go vet ./lib/...", strict_suite_only=False))
        self.assertFalse(_is_test_or_verify_shell("git status --short", strict_suite_only=False))

    def test_detect_quota_error_ignores_local_tool_use_grep_outputs(self) -> None:
        from core.ledger import detect_quota_error
        tool_line = json.dumps({
            "type": "tool_use",
            "part": {
                "tool": "grep",
                "state": {"status": "completed", "output": 'for needle in (\'"type":"provider.quota"\', "hit your weekly limit")'},
            },
        })
        is_q, _ = detect_quota_error(tool_line, "", 0)
        self.assertFalse(is_q)

        err_line = json.dumps({"type": "error", "error": {"message": "You have hit your weekly limit"}})
        is_q2, detail2 = detect_quota_error(err_line, "", 1)
        self.assertTrue(is_q2)
        self.assertIn("hit your weekly limit", detail2)


if __name__ == "__main__":
    unittest.main()
