"""BT1 — minimal single-leaf failure.

Topology
--------
    root_seq  (Sequence, no parent)
        └── SensorCheck  (Action, child_index=0)  ← fails at tick 1

Expectations
------------
- Exactly one FailureNode: SensorCheck
- No directed edges in causal graph (single isolated node)
- HP confirms SensorCheck with responsibility 1.0 and empty contingency set
- All three AC flags True on the confirmed result
- Chain ordering: propagation_depth=0, downstream_chain=[]
- CausalGraphResult.concurrent_causes is empty
- FailureNode.tick recorded as 1 (matching the tick record)

Verification of HP counterfactual:
    Flipping SensorCheck to SUCCESS leaves no failed leaf →
    _lift_root_if_no_failed_leaves sets root_seq to SUCCESS →
    recompute_mission_outcome returns SUCCESS → AC2 passes.
"""
from __future__ import annotations

from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.step3_causal_graph.graph_builder import CausalGraphBuilder
from btrace.step4_causality_testing import HalpernPearlTester, build_chain_ordering

ROOT = "root_seq"
LEAF = "SensorCheck"


def _build():
    # ROOT composite is intentionally absent from structure_map.
    # inject_blocked_siblings step 2 would otherwise promote ROOT into
    # failure_nodes, making it a spurious HP candidate.
    # root_node_name=ROOT is passed explicitly to HalpernPearlTester instead.
    smap = {
        LEAF: FailureNode(LEAF, -1, "Action", 1, 0, 1, ROOT, "Sequence", [], []),
    }
    records = [
        TickRecord(
            tick=1,
            node_events=[
                NodeEvent(LEAF, "Action", "FAILURE"),
                NodeEvent(ROOT, "Sequence", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry(ROOT, "Sequence", [LEAF], "FAILURE", LEAF),
            ],
        )
    ]
    return records, smap


# ── causal graph ──────────────────────────────────────────────────────────────

def test_bt1_graph_has_exactly_one_failure_node():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert len(cg.failure_nodes) == 1
    assert cg.failure_nodes[0].node_name == LEAF


def test_bt1_leaf_in_graph_nodes():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert LEAF in cg.graph.nodes()


def test_bt1_no_graph_edges():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert list(cg.graph.edges()) == []


def test_bt1_failure_node_tick_is_1():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    leaf_fn = cg.failure_nodes[0]
    assert leaf_fn.tick == 1


def test_bt1_no_concurrent_causes():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert cg.concurrent_causes == []


# ── Halpern-Pearl ─────────────────────────────────────────────────────────────

def test_bt1_hp_confirms_leaf_as_actual_cause():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    assert len(results) == 1
    assert results[0].is_actual_cause is True


def test_bt1_hp_responsibility_is_1():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    assert results[0].responsibility == 1.0


def test_bt1_hp_contingency_set_is_empty():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    assert results[0].contingency_set == []


def test_bt1_hp_all_ac_flags_true():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    r = results[0]
    assert r.ac1_passed is True
    assert r.ac2_passed is True
    assert r.ac3_passed is True


def test_bt1_hp_intervention_result_is_mission_success():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    assert results[0].intervention_result == "mission_success"


def test_bt1_hp_result_node_name_matches():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    assert results[0].node_name == LEAF


# ── chain ordering ────────────────────────────────────────────────────────────

def test_bt1_chain_ordering_depth_is_zero():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    confirmed = [
        fn for fn in cg.failure_nodes
        if any(r.is_actual_cause and r.node_name == fn.node_name for r in results)
    ]
    chain = build_chain_ordering(cg.graph, confirmed)
    assert chain.propagation_depth.get(LEAF, -1) == 0


def test_bt1_chain_ordering_downstream_is_empty():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    confirmed = [
        fn for fn in cg.failure_nodes
        if any(r.is_actual_cause and r.node_name == fn.node_name for r in results)
    ]
    chain = build_chain_ordering(cg.graph, confirmed)
    assert chain.downstream_chain.get(LEAF) == []
