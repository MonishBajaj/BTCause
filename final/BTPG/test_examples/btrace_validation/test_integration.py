"""
test_integration.py — Full pipeline integration tests.

These run the complete BTRACE pipeline (Steps 1-6) on each fault scenario
and verify the end-to-end output matches expectations.

These tests require the real codebase on PYTHONPATH.

Run:
    BTRACE_ROOT=/path/to/coral_pipeline python test_integration.py
    BTRACE_ROOT=/path/to/coral_pipeline python test_integration.py -v
"""
from __future__ import annotations

import sys
import os
import unittest
from typing import Dict, List, Optional

# ── Codebase import ───────────────────────────────────────────────────────────
BTRACE_ROOT = os.environ.get("BTRACE_ROOT", "")
if BTRACE_ROOT:
    sys.path.insert(0, BTRACE_ROOT)

CODEBASE_AVAILABLE = False
try:
    from btrace.integrations.provenance_runner import ProvenanceBTRACERunner
    from btrace.shared.data_types import FailureNode, TickRecord
    CODEBASE_AVAILABLE = True
    print("✅ ProvenanceBTRACERunner imported — integration tests will run")
except ImportError as e:
    print(f"⚠️  Cannot import ProvenanceBTRACERunner ({e})")
    print("   Set BTRACE_ROOT to coral_pipeline/ directory.\n")

from fixtures import (
    make_vh_structure_map,
    make_baseline_ticks,
    make_block_walk_microwave_ticks,
    make_block_open_microwave_ticks,
    make_block_leftgrab_cutlets_ticks,
    make_block_close_microwave_ticks,
    make_block_switchon_tv_ticks,
    make_remove_isopen_microwave_ticks,
    make_remove_isleftholding_ticks,
    make_noop_fridge_ticks,
    FailureNode as FixtureFailureNode,
    TickRecord as FixtureTickRecord,
)


def run_pipeline(ticks, smap):
    """Run ProvenanceBTRACERunner and return the result."""
    # Convert fixture types to real types if needed
    runner = ProvenanceBTRACERunner()
    return runner.run(ticks, smap)


@unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase — set BTRACE_ROOT")
class TestIntegration_Baseline(unittest.TestCase):
    """Baseline (no fault) must always pass cleanly."""

    def setUp(self):
        self.smap = make_vh_structure_map()
        self.result = run_pipeline(make_baseline_ticks(), self.smap)

    def test_mission_outcome_is_success(self):
        self.assertEqual(self.result.explanation.mission_outcome, "SUCCESS")

    def test_root_cause_is_none(self):
        self.assertIsNone(self.result.explanation.root_cause,
            "Baseline must have no root cause"
        )

    def test_merit_score_is_positive(self):
        self.assertGreater(self.result.merit.composite, 0.0)

    def test_tick_count_is_12(self):
        self.assertEqual(len(self.result.tick_records), 12)


@unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase — set BTRACE_ROOT")
class TestIntegration_EarlyBlockAction(unittest.TestCase):
    """
    Currently passing cases — must remain passing after every fix.
    These are the REGRESSION GUARD.
    """

    def setUp(self):
        self.smap = make_vh_structure_map()

    def _assert_correct_diagnosis(self, ticks, expected_root_cause, scenario_name):
        result = run_pipeline(ticks, self.smap)
        self.assertEqual(result.explanation.mission_outcome, "FAILURE",
            f"{scenario_name}: mission must be FAILURE"
        )
        rc = result.explanation.root_cause
        self.assertIsNotNone(rc,
            f"{scenario_name}: root_cause must not be None"
        )
        self.assertEqual(rc["node_name"], expected_root_cause,
            f"{scenario_name}: expected root_cause='{expected_root_cause}', "
            f"got '{rc['node_name'] if rc else None}'"
        )

    def test_block_walk_microwave(self):
        self._assert_correct_diagnosis(
            make_block_walk_microwave_ticks(),
            "Walk(microwave)",
            "block_walk_microwave"
        )

    def test_block_open_microwave(self):
        self._assert_correct_diagnosis(
            make_block_open_microwave_ticks(),
            "Open(microwave)",
            "block_open_microwave"
        )

    def test_block_leftgrab_cutlets(self):
        self._assert_correct_diagnosis(
            make_block_leftgrab_cutlets_ticks(),
            "LeftGrab(cutlets)",
            "block_leftgrab_cutlets"
        )


@unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase — set BTRACE_ROOT")
class TestIntegration_LateBlockAction_Gap2(unittest.TestCase):
    """
    Gap 2 cases — currently FAILING, must PASS after Cursor Prompt 3.
    These tests document the target state.
    """

    def setUp(self):
        self.smap = make_vh_structure_map()

    def test_block_close_microwave_detects_failure(self):
        """Step 1: At minimum, mission must be FAILURE (this should already work)."""
        result = run_pipeline(make_block_close_microwave_ticks(), self.smap)
        self.assertEqual(result.explanation.mission_outcome, "FAILURE",
            "block_close_microwave: mission outcome must be FAILURE"
        )

    def test_block_close_microwave_identifies_root_cause(self):
        """
        TARGET (after Gap 2 fix): root_cause must be Close(microwave).
        CURRENTLY FAILS — root_cause is None because HP picks wrong root.
        """
        result = run_pipeline(make_block_close_microwave_ticks(), self.smap)
        rc = result.explanation.root_cause
        self.assertIsNotNone(rc,
            "block_close_microwave: root_cause must not be None after Gap 2 fix"
        )
        self.assertEqual(rc["node_name"], "Close(microwave)",
            f"Expected 'Close(microwave)', got '{rc['node_name'] if rc else None}'"
        )

    def test_block_switchon_tv_detects_failure(self):
        result = run_pipeline(make_block_switchon_tv_ticks(), self.smap)
        self.assertEqual(result.explanation.mission_outcome, "FAILURE")

    def test_block_switchon_tv_identifies_root_cause(self):
        """
        TARGET (after Gap 2 fix): root_cause must be SwitchOn(tv).
        CURRENTLY FAILS.
        """
        result = run_pipeline(make_block_switchon_tv_ticks(), self.smap)
        rc = result.explanation.root_cause
        self.assertIsNotNone(rc,
            "block_switchon_tv: root_cause must not be None after Gap 2 fix"
        )
        self.assertEqual(rc["node_name"], "SwitchOn(tv)",
            f"Expected 'SwitchOn(tv)', got '{rc['node_name'] if rc else None}'"
        )


@unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase — set BTRACE_ROOT")
class TestIntegration_AnonymousNodes_Gap1(unittest.TestCase):
    """
    Gap 1 cases — ?fails node. Currently FAILING, must improve after Cursor Prompts 1+2.

    Note: These scenarios emit ?fails. After the fix, BTRACE will at minimum
    detect a failure candidate. Full root cause attribution may still be limited
    (Gap 6 — upstream provenance) but the pipeline must no longer silently drop
    the failure.
    """

    def setUp(self):
        self.smap = make_vh_structure_map()

    def test_remove_isopen_detects_failure(self):
        """Mission must be FAILURE (this already works via Step 5)."""
        result = run_pipeline(make_remove_isopen_microwave_ticks(), self.smap)
        self.assertEqual(result.explanation.mission_outcome, "FAILURE")

    def test_remove_isopen_has_failure_candidate_after_fix(self):
        """
        TARGET (after Gap 1 fix): causal_graph.failure_nodes must include ?fails.
        CURRENTLY FAILS — failure_nodes is empty.
        """
        result = run_pipeline(make_remove_isopen_microwave_ticks(), self.smap)
        failure_names = [fn.node_name for fn in result.causal_graph.failure_nodes]
        self.assertIn("?fails", failure_names,
            f"?fails must appear in failure_nodes after Gap 1 fix. "
            f"Currently: {failure_names}"
        )

    def test_remove_isleftholding_detects_failure(self):
        result = run_pipeline(make_remove_isleftholding_ticks(), self.smap)
        self.assertEqual(result.explanation.mission_outcome, "FAILURE")

    def test_remove_isleftholding_has_failure_candidate_after_fix(self):
        result = run_pipeline(make_remove_isleftholding_ticks(), self.smap)
        failure_names = [fn.node_name for fn in result.causal_graph.failure_nodes]
        self.assertIn("?fails", failure_names,
            f"?fails must appear in failure_nodes after Gap 1 fix. "
            f"Currently: {failure_names}"
        )

    def test_no_false_positives_from_anonymous_handling(self):
        """
        REGRESSION: adding anonymous node support must NOT cause baseline
        to report any failure candidates.
        """
        result = run_pipeline(make_baseline_ticks(), self.smap)
        failure_names = [fn.node_name for fn in result.causal_graph.failure_nodes]
        self.assertEqual(failure_names, [],
            f"Baseline must have no failure candidates, got: {failure_names}"
        )


@unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase — set BTRACE_ROOT")
class TestIntegration_NegativeControls(unittest.TestCase):
    """Negative controls must always be SUCCESS with no root cause."""

    def setUp(self):
        self.smap = make_vh_structure_map()

    def test_noop_fridge_is_success(self):
        result = run_pipeline(make_noop_fridge_ticks(), self.smap)
        self.assertEqual(result.explanation.mission_outcome, "SUCCESS")
        self.assertIsNone(result.explanation.root_cause)

    def test_noop_fridge_merit_unchanged(self):
        """Merit for no-op scenario should match baseline closely."""
        baseline = run_pipeline(make_baseline_ticks(), self.smap)
        noop = run_pipeline(make_noop_fridge_ticks(), self.smap)
        delta = abs(baseline.merit.composite - noop.merit.composite)
        self.assertLess(delta, 0.1,
            f"No-op merit delta too large: {delta:.3f}"
        )


if __name__ == "__main__":
    verbosity = 2 if "-v" in sys.argv else 1
    unittest.main(verbosity=verbosity)
