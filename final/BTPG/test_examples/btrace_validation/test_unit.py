"""
test_unit.py — Unit tests for each gap in isolation.

These tests target the exact functions identified in the gap analysis.
They run standalone using fixture data but also import from the real
codebase when available (detected at runtime).

Run:
    python test_unit.py
    python test_unit.py -v     # verbose
"""
from __future__ import annotations

import sys
import os
import unittest
from typing import Dict, List, Optional

# ── Try to import from real codebase; fall back to fixture stubs ──────────────
CODEBASE_AVAILABLE = False
try:
    # Adjust this path to match where your codebase lives relative to this file
    # When running from inside the repo: coral_pipeline must be on PYTHONPATH
    sys.path.insert(0, os.environ.get("BTRACE_ROOT", ""))
    from btrace.shared.data_types import (
        FailureNode, NodeEvent, TickRecord, CausalityResult
    )
    from btrace.step3_causal_graph.failure_collector import (
        collect_failure_events,
        build_failure_nodes,
    )
    from btrace.step4_causality_testing.halpern_pearl import (
        _infer_root_name,
        recompute_mission_outcome,
        HalpernPearlTester,
    )
    from btrace.step5_explanation.explainer import Explainer
    CODEBASE_AVAILABLE = True
    print("✅ Real codebase imported successfully")
except ImportError as e:
    print(f"⚠️  Codebase not on PYTHONPATH ({e}). Running structural tests only.")
    print("   Set BTRACE_ROOT env var to coral_pipeline/ directory to run full tests.\n")
    # Import fixture stubs so structural tests still work
    from fixtures import FailureNode, NodeEvent, TickRecord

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
    NodeEvent as FixtureNodeEvent,
    TickRecord as FixtureTickRecord,
    FailureNode as FixtureFailureNode,
)


# ═══════════════════════════════════════════════════════════════════════════════
# GAP 1 TESTS — Anonymous ?fails nodes in failure_collector.py
# ═══════════════════════════════════════════════════════════════════════════════

class TestGap1_AnonymousNodeCollection(unittest.TestCase):
    """
    BEFORE fix: collect_failure_events drops ?fails (not in structure_map).
    AFTER fix:  collect_anonymous_failure_events captures it.

    These tests document both the CURRENT broken behavior and the EXPECTED
    fixed behavior so we can verify the fix worked.
    """

    def setUp(self):
        self.smap = make_vh_structure_map()
        self.ticks_remove_isopen = make_remove_isopen_microwave_ticks()
        self.ticks_remove_leftholding = make_remove_isleftholding_ticks()

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_current_behavior_drops_anonymous_node(self):
        """
        DOCUMENTS CURRENT (BROKEN) BEHAVIOR.
        collect_failure_events must currently return empty for ?fails scenarios.
        This test PASSES before the fix and FAILS after the fix is applied.
        Remove/invert this test after applying Cursor Prompt 1.
        """
        result = collect_failure_events(self.ticks_remove_isopen, self.smap)
        self.assertEqual(
            result, {},
            "CURRENT BEHAVIOR: ?fails is silently dropped. "
            "This test documents the bug — it should fail after the fix."
        )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_after_fix_anonymous_collection_captures_fails_node(self):
        """
        TARGET BEHAVIOR (after Cursor Prompt 1).
        collect_anonymous_failure_events must return {"?fails": 4}.
        This test FAILS before the fix and PASSES after.
        """
        try:
            from btrace.step3_causal_graph.failure_collector import (
                collect_anonymous_failure_events
            )
        except ImportError:
            self.skipTest("collect_anonymous_failure_events not yet implemented — apply Cursor Prompt 1 first")

        result = collect_anonymous_failure_events(self.ticks_remove_isopen, self.smap)
        self.assertIn(
            "?fails", result,
            "?fails must appear in anonymous failure collection"
        )
        self.assertEqual(result["?fails"], 4,
            "?fails should be recorded at tick 4"
        )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_after_fix_build_failure_nodes_includes_anonymous(self):
        """
        TARGET BEHAVIOR (after Cursor Prompt 1).
        build_failure_nodes with anonymous_failures must include a synthetic
        FailureNode for ?fails with depth=999.
        """
        try:
            from btrace.step3_causal_graph.failure_collector import (
                collect_anonymous_failure_events,
                ANONYMOUS_NODE_SENTINEL_DEPTH,
            )
        except ImportError:
            self.skipTest("Not yet implemented — apply Cursor Prompt 1 first")

        anon = collect_anonymous_failure_events(self.ticks_remove_isopen, self.smap)
        nodes = build_failure_nodes({}, self.smap, anonymous_failures=anon)

        names = [n.node_name for n in nodes]
        self.assertIn("?fails", names, "?fails must appear in built FailureNode list")

        fails_node = next(n for n in nodes if n.node_name == "?fails")
        self.assertEqual(fails_node.tick, 4)
        self.assertEqual(fails_node.node_type, "Condition")
        self.assertEqual(fails_node.depth, ANONYMOUS_NODE_SENTINEL_DEPTH)
        self.assertIsNone(fails_node.parent_name)

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_existing_nodes_unaffected_by_anonymous_collection(self):
        """
        REGRESSION: existing structure-map nodes must still be collected
        correctly after the fix. Nothing that currently works should break.
        """
        ticks = make_block_open_microwave_ticks()
        result = collect_failure_events(ticks, self.smap)
        self.assertIn("Open(microwave)", result,
            "Known nodes must still be collected after fix"
        )
        self.assertEqual(result["Open(microwave)"], 2)

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_anonymous_collection_empty_when_no_anonymous_failures(self):
        """
        REGRESSION: collect_anonymous_failure_events must return empty dict
        when all failures are known nodes (no false positives).
        """
        try:
            from btrace.step3_causal_graph.failure_collector import (
                collect_anonymous_failure_events
            )
        except ImportError:
            self.skipTest("Not yet implemented")

        ticks = make_block_open_microwave_ticks()
        result = collect_anonymous_failure_events(ticks, self.smap)
        self.assertEqual(result, {},
            "No anonymous failures expected when all nodes are in structure_map"
        )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_both_anonymous_scenarios_captured(self):
        """Both remove_predicate GAP 1 scenarios emit ?fails and must be captured."""
        try:
            from btrace.step3_causal_graph.failure_collector import (
                collect_anonymous_failure_events
            )
        except ImportError:
            self.skipTest("Not yet implemented")

        r1 = collect_anonymous_failure_events(self.ticks_remove_isopen, self.smap)
        r2 = collect_anonymous_failure_events(self.ticks_remove_leftholding, self.smap)
        self.assertIn("?fails", r1, "remove_isopen scenario must capture ?fails")
        self.assertIn("?fails", r2, "remove_isleftholding scenario must capture ?fails")


# ═══════════════════════════════════════════════════════════════════════════════
# GAP 2 TESTS — HP Root Node Inference
# ═══════════════════════════════════════════════════════════════════════════════

class TestGap2_HPRootInference(unittest.TestCase):
    """
    BEFORE fix: _infer_root_name falls back to frequency counting on longer traces,
                picking Walk(microwave) instead of root_sequence.
    AFTER fix:  Option 1 (parent_name=None) or depth-based search finds root_sequence.
    """

    def setUp(self):
        self.smap = make_vh_structure_map()

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_infer_root_finds_structure_map_root(self):
        """
        CORE: _infer_root_name must return 'root_sequence' (the node with
        parent_name=None) regardless of tick trace length.
        This is the key fix — must pass AFTER Cursor Prompt 3.
        """
        # Use the longest trace (10 ticks, Walk(microwave) appears twice)
        ticks = make_block_switchon_tv_ticks()
        root = _infer_root_name(ticks, self.smap)
        self.assertEqual(root, "root_sequence",
            f"Root must be 'root_sequence' (parent_name=None), got '{root}'. "
            "Frequency heuristic is picking Walk(microwave) instead."
        )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_infer_root_consistent_across_trace_lengths(self):
        """
        Root must be the same node regardless of how many ticks the trace has.
        Short trace (2 ticks) and long trace (10 ticks) must agree.
        """
        short_ticks = make_block_walk_microwave_ticks()
        long_ticks = make_block_switchon_tv_ticks()

        short_root = _infer_root_name(short_ticks, self.smap)
        long_root = _infer_root_name(long_ticks, self.smap)

        self.assertEqual(short_root, long_root,
            f"Root inference must be consistent: short='{short_root}', long='{long_root}'"
        )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_recompute_outcome_uses_correct_root(self):
        """
        recompute_mission_outcome must return FAILURE for all block_action scenarios
        when the last tick contains a FAILURE event.
        """
        scenarios = [
            ("block_walk_microwave",   make_block_walk_microwave_ticks()),
            ("block_open_microwave",   make_block_open_microwave_ticks()),
            ("block_close_microwave",  make_block_close_microwave_ticks()),
            ("block_switchon_tv",      make_block_switchon_tv_ticks()),
        ]
        for name, ticks in scenarios:
            with self.subTest(scenario=name):
                outcome = recompute_mission_outcome(ticks, self.smap)
                self.assertEqual(outcome, "FAILURE",
                    f"{name}: recompute_mission_outcome must return FAILURE"
                )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_recompute_outcome_success_for_baseline(self):
        """Baseline (no fault) must return SUCCESS."""
        ticks = make_baseline_ticks()
        outcome = recompute_mission_outcome(ticks, self.smap)
        self.assertEqual(outcome, "SUCCESS",
            "Baseline scenario must return SUCCESS"
        )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_hp_confirms_late_block_action_root_cause(self):
        """
        CORE GAP 2 TEST: HP must confirm Close(microwave) as actual cause
        for block_close_microwave scenario (8 ticks — previously failing).
        This test FAILS before Cursor Prompt 3 and PASSES after.
        """
        ticks = make_block_close_microwave_ticks()
        # Build failure node manually (simulating what CausalGraphBuilder would produce)
        candidate = FailureNode(
            node_name="Close(microwave)",
            tick=7,
            node_type="Action",
            depth=1,
            child_index=6,
            sibling_count=11,
            parent_name="root_sequence",
            parent_type="Sequence",
        )
        tester = HalpernPearlTester(ticks, self.smap)
        results = tester.test_all_candidates([candidate])
        confirmed = [r for r in results if r.is_actual_cause]
        self.assertTrue(
            len(confirmed) > 0,
            "Close(microwave) must be confirmed as actual cause after Gap 2 fix. "
            "Currently fails because Walk(microwave) frequency wins over root_sequence."
        )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_hp_confirms_switchon_tv_root_cause(self):
        """
        CORE GAP 2 TEST: HP must confirm SwitchOn(tv) as actual cause
        for block_switchon_tv scenario (10 ticks — previously failing).
        """
        ticks = make_block_switchon_tv_ticks()
        candidate = FailureNode(
            node_name="SwitchOn(tv)",
            tick=9,
            node_type="Action",
            depth=1,
            child_index=8,
            sibling_count=11,
            parent_name="root_sequence",
            parent_type="Sequence",
        )
        tester = HalpernPearlTester(ticks, self.smap)
        results = tester.test_all_candidates([candidate])
        confirmed = [r for r in results if r.is_actual_cause]
        self.assertTrue(
            len(confirmed) > 0,
            "SwitchOn(tv) must be confirmed as actual cause after Gap 2 fix."
        )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_hp_still_works_for_early_cases(self):
        """
        REGRESSION: The 3 currently-passing HP cases must still pass after fix.
        Walk(microwave), Open(microwave), LeftGrab(cutlets) must still be confirmed.
        """
        passing_cases = [
            ("Walk(microwave)",  0,  make_block_walk_microwave_ticks(),  0),
            ("Open(microwave)",  2,  make_block_open_microwave_ticks(),   1),
            ("LeftGrab(cutlets)", 4, make_block_leftgrab_cutlets_ticks(), 3),
        ]
        for node_name, fail_tick, ticks, child_idx in passing_cases:
            with self.subTest(node=node_name):
                candidate = FailureNode(
                    node_name=node_name,
                    tick=fail_tick,
                    node_type="Action",
                    depth=1,
                    child_index=child_idx,
                    sibling_count=11,
                    parent_name="root_sequence",
                    parent_type="Sequence",
                )
                tester = HalpernPearlTester(ticks, self.smap)
                results = tester.test_all_candidates([candidate])
                confirmed = [r for r in results if r.is_actual_cause]
                self.assertTrue(
                    len(confirmed) > 0,
                    f"REGRESSION: {node_name} must still be confirmed after Gap 2 fix"
                )


# ═══════════════════════════════════════════════════════════════════════════════
# GAP 3 TESTS — Step 5 vs Step 4 Outcome Consistency
# ═══════════════════════════════════════════════════════════════════════════════

class TestGap3_OutcomeConsistency(unittest.TestCase):
    """
    BEFORE fix: explainer._mission_outcome() and recompute_mission_outcome()
                can disagree, producing mission_outcome=FAILURE, root_cause=null.
    AFTER fix:  Both use identical logic — they always agree.
    """

    def setUp(self):
        self.smap = make_vh_structure_map()

    def _make_minimal_explainer(self, ticks):
        """Build a minimal Explainer with empty causality/graph data."""
        if not CODEBASE_AVAILABLE:
            self.skipTest("Requires real codebase")
        from btrace.shared.data_types import (
            CausalGraphResult, ChainOrderingResult
        )
        return Explainer(
            tick_records=ticks,
            structure_map=self.smap,
            causality_results=[],
            causal_graph=CausalGraphResult(),
            chain_ordering=ChainOrderingResult(
                topological_order=[],
                propagation_depth={},
                downstream_chain={},
            ),
            patterns=[],
            changepoints=[],
        )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_step5_and_step4_agree_on_failure_scenarios(self):
        """
        Step 5 (Explainer._mission_outcome) and Step 4 (recompute_mission_outcome)
        must return the same value for every scenario.
        This tests the consistency fix from Cursor Prompt 4.
        """
        scenarios = [
            ("baseline",             make_baseline_ticks(),             "SUCCESS"),
            ("block_walk_microwave", make_block_walk_microwave_ticks(), "FAILURE"),
            ("block_open_microwave", make_block_open_microwave_ticks(), "FAILURE"),
            ("block_close_microwave",make_block_close_microwave_ticks(),"FAILURE"),
            ("block_switchon_tv",    make_block_switchon_tv_ticks(),    "FAILURE"),
        ]
        for name, ticks, expected in scenarios:
            with self.subTest(scenario=name):
                step4_outcome = recompute_mission_outcome(ticks, self.smap)
                explainer = self._make_minimal_explainer(ticks)
                step5_outcome = explainer._mission_outcome()

                self.assertEqual(step4_outcome, expected,
                    f"{name}: Step 4 expected {expected}, got {step4_outcome}"
                )
                self.assertEqual(step5_outcome, expected,
                    f"{name}: Step 5 expected {expected}, got {step5_outcome}"
                )
                self.assertEqual(step4_outcome, step5_outcome,
                    f"{name}: Step 4 ({step4_outcome}) and Step 5 ({step5_outcome}) DISAGREE"
                )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_no_failure_with_null_root_cause_contradiction(self):
        """
        The contradiction 'mission_outcome=FAILURE, root_cause=null due to
        outcome mismatch' must not occur for any scenario where HP was given
        a valid candidate.

        Note: root_cause=null is still valid when HP genuinely finds no cause.
        What we're testing is that the REASON for null is not outcome disagreement.
        """
        # For the 3 currently-working cases, if Step 5 says FAILURE
        # then Step 4 must also say FAILURE (so HP even gets to run)
        for name, ticks, expected_outcome, expected_rc, _ in [
            ("block_walk_microwave", make_block_walk_microwave_ticks(), "FAILURE", "Walk(microwave)", None),
            ("block_open_microwave", make_block_open_microwave_ticks(), "FAILURE", "Open(microwave)", None),
        ]:
            with self.subTest(scenario=name):
                step4 = recompute_mission_outcome(ticks, self.smap)
                explainer = self._make_minimal_explainer(ticks)
                step5 = explainer._mission_outcome()
                self.assertEqual(step4, step5,
                    f"{name}: Steps 4 and 5 disagree — this causes spurious null root_cause"
                )


# ═══════════════════════════════════════════════════════════════════════════════
# NEGATIVE CONTROL TESTS — Nothing should break for no-op scenarios
# ═══════════════════════════════════════════════════════════════════════════════

class TestNegativeControls(unittest.TestCase):
    """
    Negative controls must always report SUCCESS with no root cause.
    These must pass BOTH before and after every fix.
    """

    def setUp(self):
        self.smap = make_vh_structure_map()

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_baseline_outcome_is_success(self):
        ticks = make_baseline_ticks()
        outcome = recompute_mission_outcome(ticks, self.smap)
        self.assertEqual(outcome, "SUCCESS")

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_noop_fridge_outcome_is_success(self):
        ticks = make_noop_fridge_ticks()
        outcome = recompute_mission_outcome(ticks, self.smap)
        self.assertEqual(outcome, "SUCCESS")

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_baseline_hp_finds_no_candidates(self):
        """In a SUCCESS run, HP should have no failure candidates to confirm."""
        ticks = make_baseline_ticks()
        # No failure nodes — test_all_candidates with empty list
        tester = HalpernPearlTester(ticks, self.smap)
        results = tester.test_all_candidates([])
        confirmed = [r for r in results if r.is_actual_cause]
        self.assertEqual(len(confirmed), 0,
            "Baseline run must produce zero confirmed causes"
        )

    @unittest.skipUnless(CODEBASE_AVAILABLE, "Requires real codebase")
    def test_anonymous_collection_empty_on_baseline(self):
        """Baseline emits no anonymous nodes."""
        try:
            from btrace.step3_causal_graph.failure_collector import (
                collect_anonymous_failure_events
            )
        except ImportError:
            self.skipTest("Not yet implemented")
        ticks = make_baseline_ticks()
        result = collect_anonymous_failure_events(ticks, self.smap)
        self.assertEqual(result, {})


# ═══════════════════════════════════════════════════════════════════════════════
# STRUCTURAL TESTS — Run without codebase, validate fixture consistency
# ═══════════════════════════════════════════════════════════════════════════════

class TestFixtureStructure(unittest.TestCase):
    """
    These tests always run (no codebase needed).
    They validate that our test fixtures are internally consistent.
    """

    def test_structure_map_has_single_root(self):
        smap = make_vh_structure_map()
        roots = [n for n, fn in smap.items() if fn.parent_name is None]
        self.assertEqual(len(roots), 1,
            f"Structure map must have exactly one root, found: {roots}"
        )
        self.assertEqual(roots[0], "root_sequence")

    def test_structure_map_root_is_sequence(self):
        smap = make_vh_structure_map()
        root = smap["root_sequence"]
        self.assertEqual(root.node_type, "Sequence")
        self.assertEqual(root.depth, 0)

    def test_all_action_nodes_have_sequence_parent(self):
        smap = make_vh_structure_map()
        actions = {n: fn for n, fn in smap.items() if fn.node_type == "Action"}
        for name, fn in actions.items():
            self.assertEqual(fn.parent_name, "root_sequence",
                f"{name} must have root_sequence as parent"
            )
            self.assertIn("equence", fn.parent_type,
                f"{name} parent_type must be Sequence, got {fn.parent_type}"
            )

    def test_baseline_ticks_are_all_success(self):
        ticks = make_baseline_ticks()
        # All action ticks should be SUCCESS (last tick is root SUCCESS)
        action_ticks = [t for t in ticks if any(
            e.node_type == "Action" for e in t.node_events
        )]
        for rec in action_ticks:
            for ev in rec.node_events:
                if ev.node_type == "Action":
                    self.assertEqual(ev.status, "SUCCESS",
                        f"Baseline tick {rec.tick} {ev.node_name} must be SUCCESS"
                    )

    def test_block_scenarios_end_with_failure(self):
        scenarios = {
            "block_walk_microwave":   make_block_walk_microwave_ticks(),
            "block_open_microwave":   make_block_open_microwave_ticks(),
            "block_leftgrab_cutlets": make_block_leftgrab_cutlets_ticks(),
            "block_close_microwave":  make_block_close_microwave_ticks(),
            "block_switchon_tv":      make_block_switchon_tv_ticks(),
        }
        for name, ticks in scenarios.items():
            with self.subTest(scenario=name):
                last = max(ticks, key=lambda r: r.tick)
                has_failure = any(e.status == "FAILURE" for e in last.node_events)
                self.assertTrue(has_failure,
                    f"{name}: last tick must contain a FAILURE event"
                )

    def test_remove_predicate_scenarios_have_anonymous_node(self):
        scenarios = {
            "remove_isopen_microwave": make_remove_isopen_microwave_ticks(),
            "remove_isleftholding":    make_remove_isleftholding_ticks(),
        }
        for name, ticks in scenarios.items():
            with self.subTest(scenario=name):
                last = max(ticks, key=lambda r: r.tick)
                has_anon = any(e.node_name == "?fails" for e in last.node_events)
                self.assertTrue(has_anon,
                    f"{name}: must contain ?fails anonymous node in last tick"
                )

    def test_walk_microwave_appears_twice_in_long_traces(self):
        """
        This is exactly the condition that breaks Gap 2 —
        Walk(microwave) at tick 0 and tick 4.
        """
        ticks = make_block_switchon_tv_ticks()
        walk_microw_count = sum(
            1 for rec in ticks
            for ev in rec.node_events
            if ev.node_name == "Walk(microwave)"
        )
        self.assertEqual(walk_microw_count, 2,
            "Walk(microwave) must appear exactly twice in 10-tick trace to trigger Gap 2"
        )


if __name__ == "__main__":
    verbosity = 2 if "-v" in sys.argv else 1
    unittest.main(verbosity=verbosity)
