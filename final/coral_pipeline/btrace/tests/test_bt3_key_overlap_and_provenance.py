"""BT3 — blackboard key-overlap data dependency, aggregated and provenance-based.

Topology
--------
    root_seq  (Sequence, no parent)
        ├── WriteGoal  (Action, child_index=0, writes "goal")  ← fails tick 2
        └── Navigate   (Action, child_index=1, reads  "goal")  ← fails tick 3

Non-provenance path (aggregated key sets)
-----------------------------------------
- _key_overlap: WriteGoal.blackboard_writes ∩ Navigate.blackboard_reads = {"goal"}
- _sibling_sequence_block: same Sequence parent, child_index 0 < 1
- Both criteria satisfied → edge WriteGoal→Navigate with shared_keys=["goal"]
- HP confirms WriteGoal (responsibility 1.0)
- HP rejects Navigate: flipping Navigate leaves WriteGoal FAILURE → root stays FAILURE

Provenance path (build_provenance_edges)
-----------------------------------------
- BlackboardDelta(tick=2, key="goal", writer_node="WriteGoal") recorded
- BlackboardReadRef(node_name="Navigate", key="goal") recorded at tick 3
- build_provenance_edges emits ProvenanceEdge(writer_node=WriteGoal,
  reader_node=Navigate, key="goal", write_tick=2, read_tick=3)
- CausalGraphBuilder with provenance_edges produces edge with provenance=True
  and provenance_details entry {key:"goal", write_tick:2, read_tick:3}
"""
from __future__ import annotations

from btrace.shared.data_types import (
    BlackboardDelta,
    BlackboardReadRef,
    ControlFlowEntry,
    FailureNode,
    NodeEvent,
    TickRecord,
)
from btrace.step1_tick_capture.structure_extractor import build_provenance_edges
from btrace.step3_causal_graph.graph_builder import CausalGraphBuilder
from btrace.step4_causality_testing import HalpernPearlTester, build_chain_ordering

ROOT = "root_seq"
WRITER = "WriteGoal"
READER = "Navigate"
KEY = "goal"


def _build():
    # ROOT composite is intentionally absent from structure_map.
    # inject_blocked_siblings step 2 would otherwise promote ROOT into
    # failure_nodes, creating a spurious HP candidate.
    # root_node_name=ROOT is passed explicitly to HalpernPearlTester instead.
    smap = {
        WRITER: FailureNode(WRITER, -1, "Action", 1, 0, 2, ROOT, "Sequence", [], [KEY]),
        READER: FailureNode(READER, -1, "Action", 1, 1, 2, ROOT, "Sequence", [KEY], []),
    }
    records = [
        TickRecord(
            tick=2,
            node_events=[
                NodeEvent(WRITER, "Action", "FAILURE"),
                NodeEvent(ROOT, "Sequence", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry(ROOT, "Sequence", [WRITER, READER], "FAILURE", WRITER),
            ],
            blackboard_updates=[
                BlackboardDelta(tick=2, key=KEY, new_value="shelf_A", writer_node=WRITER),
            ],
        ),
        TickRecord(
            tick=3,
            node_events=[
                NodeEvent(WRITER, "Action", "FAILURE"),
                NodeEvent(READER, "Action", "FAILURE"),
                NodeEvent(ROOT, "Sequence", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry(ROOT, "Sequence", [WRITER, READER], "FAILURE", WRITER),
            ],
            blackboard_reads=[
                BlackboardReadRef(READER, KEY),
            ],
        ),
    ]
    return records, smap


# ── aggregated key-overlap path ───────────────────────────────────────────────

def test_bt3_edge_exists_via_key_overlap():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert cg.graph.has_edge(WRITER, READER)


def test_bt3_edge_evidence_shared_keys():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    ev = cg.edge_evidence.get((WRITER, READER))
    assert ev is not None
    assert KEY in ev.get("shared_keys", [])


def test_bt3_edge_evidence_key_overlap_criterion():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    ev = cg.edge_evidence[(WRITER, READER)]
    assert ev["criterion2"]["key_overlap"] is True


def test_bt3_no_reverse_edge():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert not cg.graph.has_edge(READER, WRITER)


# ── Halpern-Pearl (non-provenance) ────────────────────────────────────────────

def test_bt3_hp_writer_is_actual_cause():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT, use_legacy_propagation=True)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    writer_r = next(r for r in results if r.node_name == WRITER)
    assert writer_r.is_actual_cause is True
    assert writer_r.responsibility == 1.0


def test_bt3_hp_reader_is_not_actual_cause():
    """Navigate cannot be confirmed: flipping it leaves WriteGoal FAILURE → root FAILURE."""
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT, use_legacy_propagation=True)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    reader_r = next(r for r in results if r.node_name == READER)
    assert reader_r.is_actual_cause is False


def test_bt3_hp_writer_contingency_is_empty():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT, use_legacy_propagation=True)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    writer_r = next(r for r in results if r.node_name == WRITER)
    assert writer_r.contingency_set == []


# ── provenance edge construction ──────────────────────────────────────────────

def test_bt3_provenance_edge_is_emitted():
    records, _ = _build()
    prov = build_provenance_edges(records)
    matches = [
        p for p in prov
        if p.writer_node == WRITER and p.reader_node == READER and p.key == KEY
    ]
    assert len(matches) == 1


def test_bt3_provenance_edge_ticks_correct():
    records, _ = _build()
    prov = build_provenance_edges(records)
    pe = next(
        p for p in prov
        if p.writer_node == WRITER and p.reader_node == READER and p.key == KEY
    )
    assert pe.write_tick == 2
    assert pe.read_tick == 3


def test_bt3_no_spurious_reverse_provenance_edge():
    """No edge Navigate→WriteGoal should be emitted (Navigate never writes)."""
    records, _ = _build()
    prov = build_provenance_edges(records)
    spurious = [p for p in prov if p.writer_node == READER and p.reader_node == WRITER]
    assert spurious == []


# ── provenance-based graph path ───────────────────────────────────────────────

def test_bt3_provenance_graph_edge_exists():
    records, smap = _build()
    prov = build_provenance_edges(records)
    cg = CausalGraphBuilder().build(records, smap, provenance_edges=prov)
    assert cg.graph.has_edge(WRITER, READER)


def test_bt3_provenance_edge_has_provenance_true():
    records, smap = _build()
    prov = build_provenance_edges(records)
    cg = CausalGraphBuilder().build(records, smap, provenance_edges=prov)
    ev = cg.edge_evidence.get((WRITER, READER))
    assert ev is not None
    assert ev.get("provenance") is True


def test_bt3_provenance_details_in_evidence():
    records, smap = _build()
    prov = build_provenance_edges(records)
    cg = CausalGraphBuilder().build(records, smap, provenance_edges=prov)
    ev = cg.edge_evidence[(WRITER, READER)]
    details = ev.get("provenance_details", [])
    assert any(
        d["key"] == KEY and d["write_tick"] == 2 and d["read_tick"] == 3
        for d in details
    )


def test_bt3_provenance_shared_keys_populated():
    records, smap = _build()
    prov = build_provenance_edges(records)
    cg = CausalGraphBuilder().build(records, smap, provenance_edges=prov)
    ev = cg.edge_evidence[(WRITER, READER)]
    assert KEY in ev.get("shared_keys", [])


# ── chain ordering ────────────────────────────────────────────────────────────

def test_bt3_writer_before_reader_in_topological_order():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT, use_legacy_propagation=True)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    confirmed = [
        fn for fn in cg.failure_nodes
        if any(r.is_actual_cause and r.node_name == fn.node_name for r in results)
    ]
    chain = build_chain_ordering(cg.graph, confirmed)
    # Only WRITER is confirmed; READER is a downstream descendant.
    assert WRITER in chain.topological_order
    assert READER in chain.downstream_chain.get(WRITER, [])
