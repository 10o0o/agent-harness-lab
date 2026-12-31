from __future__ import annotations

import sys
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1]
ARCHIVE_DIR = BENCH_DIR / "archive"
for p in (BENCH_DIR, ARCHIVE_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from run_overnight_fullsplit import choose_provider_pair, select_reusable_records


class FullsplitRunnerTests(unittest.TestCase):
    def test_select_reusable_records_filters_strictly_by_reuse_arms(self) -> None:
        data = [
            {"task_id": "t1", "arm": "baekji", "active_provider": "opencode-go"},
            {"task_id": "t1", "arm": "dsh", "active_provider": "vercel"},
            {"task_id": "t2", "arm": "dsh", "active_provider": "opencode-go"},
            {"task_id": "t_other", "arm": "dsh", "active_provider": "vercel"},
        ]
        selected = select_reusable_records(
            data=data,
            valid_ids={"t1", "t2"},
            allowed_arms={"dsh"},
            existing_keys=set(),
            reused_from_name="exp30-sealed",
        )
        self.assertEqual(len(selected), 2)
        self.assertTrue(all(r["arm"] == "dsh" for r in selected))
        self.assertTrue(all(r["reused_from"] == "exp30-sealed" for r in selected))
        self.assertEqual({r["task_id"] for r in selected}, {"t1", "t2"})

    def test_choose_provider_pair_matches_reused_provider_and_falls_back_on_exhaustion(self) -> None:
        # Matches reused dsh provider even when default primary differs.
        self.assertEqual(
            choose_provider_pair("opencode-go", set(), matched_provider="vercel"),
            ("vercel", "opencode-go"),
        )
        self.assertEqual(
            choose_provider_pair("vercel", set(), matched_provider="opencode-go"),
            ("opencode-go", "vercel"),
        )
        # Falls back cleanly when matched provider is exhausted.
        self.assertEqual(
            choose_provider_pair("opencode-go", {"vercel"}, matched_provider="vercel"),
            ("opencode-go", "vercel"),
        )
        # Returns None when both providers are exhausted.
        self.assertIsNone(
            choose_provider_pair("opencode-go", {"opencode-go", "vercel"}, matched_provider="vercel")
        )


if __name__ == "__main__":
    unittest.main()
