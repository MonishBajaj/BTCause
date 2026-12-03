"""BT2 — three-node sequence: first child fails, later siblings are blocked.

Topology
--------
    root_seq  (Sequence, no parent)
        ├── PickItem     (Action, child_index=0)  ← actually fails at tick 5
        ├── WeighItem    (Action, child_index=1)  ← never executes (blocked)
        └── PlaceItem    (Action, child_index=2)  ← never executes (blocked)

Expectations
------------
- inject_blocked_siblings adds WeighItem and PlaceItem with synthetic tick > max_tick
- Sibling-block directed edges: PickItem→WeighItem, PickItem→PlaceItem, WeighItem→PlaceItem
- HP confirms only PickItem (WeighItem and PlaceItem never appeared as FAILURE in records)
- PickItem responsibility == 1.0 (sole confirmed cause, no contingency needed)
- Chain ordering: propagation_depth[PickItem] == 2  (A→B→C gives longest path 2)
- CausalGraphResult.concurrent_causes is empty (Sequence, not Parallel)

Verification of HP for blocked siblings:
    _node_failed_in_trace for WeighItem/PlaceItem returns False (they have no
    events in tick_records) → AC1 fails → is_actual_cause=False.
"""
from __future__ import annotations

from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.step3_causal_graph.graph_builder import CausalGraphBuilder
from btrace.step4_causality_testing import HalpernPearlTester, build_chain_ordering

ROOT = "root_seq"
NODE_A = "PickItem"
NODE_B = "WeighItem"
NODE_C = "PlaceItem"


def _build():
    # ROOT composite is intentionally absent from structure_map.
    # inject_blocked_siblings step 2 would otherwise promote ROOT into
    # failure_nodes, creating a spurious HP candidate.
    # root_node_name=ROOT is passed explicitly to HalpernPearlTester instead.
    smap = {
        NODE_A: FailureNode(NODE_A, -1, "Action", 1, 0, 3, ROOT, "Sequence", [], []),
        NODE_B: FailureNode(NODE_B, -1, "Action", 1, 1, 3, ROOT, "Sequence", [], []),
        NODE_C: FailureNode(NODE_C, -1, "Action", 1, 2, 3, ROOT, "Sequence", [], []),
    }
    records = [
        TickRecord(
            tick=5,
            node_events=[
                NodeEvent(NODE_A, "Action", "FAILURE"),
                NodeEvent(ROOT, "Sequence", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry(ROOT, "Sequence", [NODE_A, NODE_B, NODE_C], "FAILURE", NODE_A),
            ],
        )
    ]
    return records, smap


# ── failure node collection ───────────────────────────────────────────────────

def test_bt2_all_three_nodes_in_failure_nodes():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    names = {fn.node_name for fn in cg.failure_nodes}
    assert NODE_A in names
    assert NODE_B in names
    assert NODE_C in names


def test_bt2_A_tick_is_actual_failure_tick():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    by_name = {fn.node_name: fn for fn in cg.failure_nodes}
    assert by_name[NODE_A].tick == 5


def test_bt2_blocked_siblings_have_synthetic_tick():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    max_tick = max(r.tick for r in records)
    by_name = {fn.node_name: fn for fn in cg.failure_nodes}
    assert by_name[NODE_B].tick > max_tick
    assert by_name[NODE_C].tick > max_tick


# ── graph edges ───────────────────────────────────────────────────────────────

def test_bt2_edge_A_to_B():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert cg.graph.has_edge(NODE_A, NODE_B)


def test_bt2_edge_A_to_C():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert cg.graph.has_edge(NODE_A, NODE_C)


def test_bt2_edge_B_to_C():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert cg.graph.has_edge(NODE_B, NODE_C)


def test_bt2_no_reverse_edges():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert not cg.graph.has_edge(NODE_B, NODE_A)
    assert not cg.graph.has_edge(NODE_C, NODE_A)
    assert not cg.graph.has_edge(NODE_C, NODE_B)


def test_bt2_edge_evidence_path_type_is_structural_block():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    ev = cg.edge_evidence.get((NODE_A, NODE_B))
    assert ev is not None
    assert ev["criterion2"]["structural_block"] is True


def test_bt2_no_concurrent_causes():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert cg.concurrent_causes == []


# ── Halpern-Pearl ─────────────────────────────────────────────────────────────

def test_bt2_hp_only_A_is_actual_cause():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT, use_legacy_propagation=True)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    by_name = {r.node_name: r for r in results}
    assert by_name[NODE_A].is_actual_cause is True
    assert by_name[NODE_B].is_actual_cause is False
    assert by_name[NODE_C].is_actual_cause is False


def test_bt2_A_responsibility_is_1():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT, use_legacy_propagation=True)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    a_result = next(r for r in results if r.node_name == NODE_A)
    assert a_result.responsibility == 1.0


def test_bt2_B_ac1_fails_because_never_observed():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT, use_legacy_propagation=True)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    b_result = next(r for r in results if r.node_name == NODE_B)
    assert b_result.ac1_passed is False


# ── chain ordering ────────────────────────────────────────────────────────────

def test_bt2_A_in_topological_order():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT, use_legacy_propagation=True)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    confirmed = [
        fn for fn in cg.failure_nodes
        if any(r.is_actual_cause and r.node_name == fn.node_name for r in results)
    ]
    chain = build_chain_ordering(cg.graph, confirmed)
    assert NODE_A in chain.topological_order


def test_bt2_propagation_depth_A_is_2():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT, use_legacy_propagation=True)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    confirmed = [
        fn for fn in cg.failure_nodes
        if any(r.is_actual_cause and r.node_name == fn.node_name for r in results)
    ]
    chain = build_chain_ordering(cg.graph, confirmed)
    # A→B→C is the longest path from A: depth 2.
    assert chain.propagation_depth.get(NODE_A) == 2


def test_bt2_downstream_chain_A_contains_B_and_C():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT, use_legacy_propagation=True)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    confirmed = [
        fn for fn in cg.failure_nodes
        if any(r.is_actual_cause and r.node_name == fn.node_name for r in results)
    ]
    chain = build_chain_ordering(cg.graph, confirmed)
    downstream = set(chain.downstream_chain.get(NODE_A, []))
    assert NODE_B in downstream
    assert NODE_C in downstream
