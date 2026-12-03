"""BT5 — three-node causal chain exercising Steps 3–6 end-to-end.

Topology
--------
    root_seq  (Sequence, no parent)
        ├── Localize  (Action, child_index=0, writes "pose")         ← fails tick 1
        ├── PlanPath  (Action, child_index=1, reads "pose", writes "path")  ← blocked
        └── Execute   (Action, child_index=2, reads "path")          ← blocked

Expected pipeline outcomes (derived analytically before testing)
-----------------------------------------------------------------
Step 3 — CausalGraphBuilder
    Edges added (all via sibling-block criterion; Localize also has key overlap
    with PlanPath via "pose"):
        Localize → PlanPath  (structural_block + key_overlap)
        Localize → Execute   (structural_block)
        PlanPath → Execute   (structural_block + key_overlap via "path")

Step 4 — HalpernPearlTester
    Only Localize is confirmed (responsibility 1.0, contingency_set=[]).
    PlanPath and Execute never actually failed in tick_records → AC1 fails.

Step 4 — build_chain_ordering
    confirmed = [Localize]; topo = ["Localize"]
    propagation_depth["Localize"] = 2  (Localize→PlanPath→Execute longest path)
    downstream_chain["Localize"] = ["Execute", "PlanPath"] (sorted)

Step 5 — Explainer
    mission_outcome = "FAILURE"
    root_cause["node_name"] = "Localize", ["responsibility"] = 1.0
    causal_chain non-empty (fallback: out-edges of Localize reported)
    node_summaries contains entries for all four structure_map nodes

Step 6 — MERITScorer
    Temporal accuracy: root_tick 1/1 = 1.0; node counts match; no changepoints.
    Causal consistency: explanation_edges == formal_edges → f1=1.0; resp=1.0.
    Both sub-scores ≈ 1.0 → composite > 0.9

Note: TemporalAnalyzer (requires ruptures/prefixspan) is intentionally excluded.
      Patterns and changepoints are passed as empty lists to Explainer/MERITScorer.
"""
from __future__ import annotations

from typing import Dict, List

from btrace.shared.data_types import (
    CausalGraphResult,
    CausalityResult,
    ChainOrderingResult,
    ControlFlowEntry,
    FailureNode,
    MERITResult,
    MissionExplanation,
    NodeEvent,
    TickRecord,
)
from btrace.step3_causal_graph.graph_builder import CausalGraphBuilder
from btrace.step4_causality_testing import HalpernPearlTester, build_chain_ordering
from btrace.step5_explanation.explainer import Explainer
from btrace.step6_merit.scorer import MERITScorer

ROOT = "root_seq"
LOC  = "Localize"
PLAN = "PlanPath"
EXEC = "Execute"


def _build():
    # ROOT composite is intentionally absent from structure_map.
    # inject_blocked_siblings step 2 would otherwise promote ROOT into
    # failure_nodes, creating a spurious HP candidate that skews MERIT scores.
    # root_node_name=ROOT is passed explicitly to HalpernPearlTester instead.
    smap: Dict[str, FailureNode] = {
        LOC:  FailureNode(LOC,  -1, "Action", 1, 0, 3, ROOT, "Sequence", [],       ["pose"]),
        PLAN: FailureNode(PLAN, -1, "Action", 1, 1, 3, ROOT, "Sequence", ["pose"], ["path"]),
        EXEC: FailureNode(EXEC, -1, "Action", 1, 2, 3, ROOT, "Sequence", ["path"], []),
    }
    records: List[TickRecord] = [
        TickRecord(
            tick=1,
            node_events=[
                NodeEvent(LOC, "Action", "FAILURE"),
                NodeEvent(ROOT, "Sequence", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry(ROOT, "Sequence", [LOC, PLAN, EXEC], "FAILURE", LOC),
            ],
        )
    ]
    return records, smap


def _run_pipeline(records, smap):
    cg: CausalGraphResult = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT, use_legacy_propagation=True)
    causality_results: List[CausalityResult] = tester.test_all_candidates(
        list(cg.failure_nodes)
    )
    confirmed: List[FailureNode] = [
        fn for fn in cg.failure_nodes
        if any(r.is_actual_cause and r.node_name == fn.node_name for r in causality_results)
    ]
    chain: ChainOrderingResult = build_chain_ordering(cg.graph, confirmed)
    explainer = Explainer(
        tick_records=records,
        structure_map=smap,
        causality_results=causality_results,
        causal_graph=cg,
        chain_ordering=chain,
        patterns=[],
        changepoints=[],
        root_node_name=ROOT,
    )
    explanation: MissionExplanation = explainer.explain_mission()
    merit: MERITResult = MERITScorer(
        explanation=explanation,
        tick_records=records,
        structure_map=smap,
        causal_graph=cg,
        causality_results=causality_results,
        chain_ordering=chain,
        patterns=[],
        changepoints=[],
    ).score()
    return cg, causality_results, chain, explanation, merit


# ── Step 3: causal graph ──────────────────────────────────────────────────────

def test_bt5_graph_has_all_three_leaf_edges():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert cg.graph.has_edge(LOC, PLAN)
    assert cg.graph.has_edge(LOC, EXEC)
    assert cg.graph.has_edge(PLAN, EXEC)


def test_bt5_localize_plan_edge_has_key_overlap():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    ev = cg.edge_evidence[(LOC, PLAN)]
    assert ev["criterion2"]["key_overlap"] is True
    assert "pose" in ev["shared_keys"]


def test_bt5_plan_exec_edge_has_key_overlap():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    ev = cg.edge_evidence[(PLAN, EXEC)]
    assert ev["criterion2"]["key_overlap"] is True
    assert "path" in ev["shared_keys"]


def test_bt5_no_concurrent_causes():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert cg.concurrent_causes == []


# ── Step 4: Halpern-Pearl ─────────────────────────────────────────────────────

def test_bt5_localize_is_actual_cause():
    records, smap = _build()
    cg, causality_results, _, _, _ = _run_pipeline(records, smap)
    loc_r = next(r for r in causality_results if r.node_name == LOC)
    assert loc_r.is_actual_cause is True


def test_bt5_localize_responsibility_is_1():
    records, smap = _build()
    _, causality_results, _, _, _ = _run_pipeline(records, smap)
    loc_r = next(r for r in causality_results if r.node_name == LOC)
    assert loc_r.responsibility == 1.0


def test_bt5_blocked_nodes_not_actual_causes():
    records, smap = _build()
    _, causality_results, _, _, _ = _run_pipeline(records, smap)
    by_name = {r.node_name: r for r in causality_results}
    assert by_name[PLAN].is_actual_cause is False
    assert by_name[EXEC].is_actual_cause is False


def test_bt5_localize_empty_contingency_set():
    records, smap = _build()
    _, causality_results, _, _, _ = _run_pipeline(records, smap)
    loc_r = next(r for r in causality_results if r.node_name == LOC)
    assert loc_r.contingency_set == []


# ── Step 4: chain ordering ────────────────────────────────────────────────────

def test_bt5_localize_in_topological_order():
    records, smap = _build()
    _, _, chain, _, _ = _run_pipeline(records, smap)
    assert LOC in chain.topological_order


def test_bt5_propagation_depth_localize_is_2():
    """Longest path from Localize: Localize→PlanPath→Execute = depth 2."""
    records, smap = _build()
    _, _, chain, _, _ = _run_pipeline(records, smap)
    assert chain.propagation_depth.get(LOC) == 2


def test_bt5_downstream_contains_plan_and_exec():
    records, smap = _build()
    _, _, chain, _, _ = _run_pipeline(records, smap)
    downstream = set(chain.downstream_chain.get(LOC, []))
    assert PLAN in downstream
    assert EXEC in downstream


# ── Step 5: Explainer ─────────────────────────────────────────────────────────

def test_bt5_mission_outcome_is_failure():
    records, smap = _build()
    _, _, _, explanation, _ = _run_pipeline(records, smap)
    assert explanation.mission_outcome == "FAILURE"


def test_bt5_root_cause_is_localize():
    records, smap = _build()
    _, _, _, explanation, _ = _run_pipeline(records, smap)
    assert explanation.root_cause is not None
    assert explanation.root_cause["node_name"] == LOC


def test_bt5_root_cause_responsibility_is_1():
    records, smap = _build()
    _, _, _, explanation, _ = _run_pipeline(records, smap)
    assert explanation.root_cause["responsibility"] == 1.0


def test_bt5_root_cause_tick_is_1():
    records, smap = _build()
    _, _, _, explanation, _ = _run_pipeline(records, smap)
    assert explanation.root_cause["tick"] == 1


def test_bt5_causal_chain_is_non_empty():
    records, smap = _build()
    _, _, _, explanation, _ = _run_pipeline(records, smap)
    assert len(explanation.causal_chain) > 0


def test_bt5_causal_chain_from_node_is_localize():
    records, smap = _build()
    _, _, _, explanation, _ = _run_pipeline(records, smap)
    from_nodes = {link["from_node"] for link in explanation.causal_chain}
    assert LOC in from_nodes


def test_bt5_node_summaries_cover_all_leaves():
    records, smap = _build()
    _, _, _, explanation, _ = _run_pipeline(records, smap)
    names = {s["node_name"] for s in explanation.node_summaries}
    assert LOC  in names
    assert PLAN in names
    assert EXEC in names


def test_bt5_localize_summary_has_one_failure():
    records, smap = _build()
    _, _, _, explanation, _ = _run_pipeline(records, smap)
    loc_summary = next(s for s in explanation.node_summaries if s["node_name"] == LOC)
    assert loc_summary["failure_count"] == 1


def test_bt5_localize_summary_is_root_cause():
    records, smap = _build()
    _, _, _, explanation, _ = _run_pipeline(records, smap)
    loc_summary = next(s for s in explanation.node_summaries if s["node_name"] == LOC)
    assert loc_summary["is_root_cause"] is True


def test_bt5_timeline_is_non_empty():
    records, smap = _build()
    _, _, _, explanation, _ = _run_pipeline(records, smap)
    assert len(explanation.timeline) > 0


def test_bt5_temporal_context_present():
    records, smap = _build()
    _, _, _, explanation, _ = _run_pipeline(records, smap)
    ctx = explanation.temporal_context
    assert "failure_classification" in ctx
    assert "recurring_patterns" in ctx
    assert "phase_transition" in ctx


# ── Step 6: MERITScorer ───────────────────────────────────────────────────────

def test_bt5_merit_composite_positive():
    records, smap = _build()
    _, _, _, _, merit = _run_pipeline(records, smap)
    assert merit.composite > 0.0


def test_bt5_merit_scores_in_range():
    records, smap = _build()
    _, _, _, _, merit = _run_pipeline(records, smap)
    assert 0.0 <= merit.temporal_accuracy <= 1.0
    assert 0.0 <= merit.causal_consistency <= 1.0
    assert 0.0 <= merit.composite <= 1.0


def test_bt5_merit_details_keys_present():
    records, smap = _build()
    _, _, _, _, merit = _run_pipeline(records, smap)
    assert "temporal_accuracy" in merit.details
    assert "causal_consistency" in merit.details


def test_bt5_merit_ta_sub_scores_present():
    records, smap = _build()
    _, _, _, _, merit = _run_pipeline(records, smap)
    ta_details = merit.details["temporal_accuracy"]
    for key in ("root_tick_accuracy", "node_count_accuracy", "changepoint_alignment",
                "depth_accuracy", "type_accuracy"):
        assert key in ta_details, f"missing TA sub-score: {key}"


def test_bt5_merit_cc_sub_scores_present():
    records, smap = _build()
    _, _, _, _, merit = _run_pipeline(records, smap)
    cc_details = merit.details["causal_consistency"]
    for key in ("edge_f1", "precision", "recall", "responsibility_accuracy",
                "root_cause_validity"):
        assert key in cc_details, f"missing CC sub-score: {key}"


def test_bt5_merit_causal_consistency_high():
    """
    Explanation edges == formal edges and root cause matches HP verdict →
    causal consistency should be well above 0.5.
    """
    records, smap = _build()
    _, _, _, _, merit = _run_pipeline(records, smap)
    assert merit.causal_consistency > 0.5


def test_bt5_merit_root_cause_validity_is_1():
    records, smap = _build()
    _, _, _, _, merit = _run_pipeline(records, smap)
    assert merit.details["causal_consistency"]["root_cause_validity"] == 1.0


def test_bt5_merit_edge_f1_is_1():
    """explanation_edges == formal_edges for this scenario → F1 = 1.0."""
    records, smap = _build()
    _, _, _, _, merit = _run_pipeline(records, smap)
    assert merit.details["causal_consistency"]["edge_f1"] == 1.0
