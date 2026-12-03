"""BT4 — two parallel children fail simultaneously with no shared state.

Topology
--------
    root_seq  (Sequence, no parent)
        └── par_node  (Parallel)
                ├── SensorCheck   (Action, child_index=0)  ← fails tick 4
                └── NetworkCheck  (Action, child_index=1)  ← fails tick 4

No blackboard writes or reads between SensorCheck and NetworkCheck.

Expectations
------------
- Both nodes appear in cg.failure_nodes (actually observed FAILURE)
- Both appear in cg.concurrent_causes after parallel arbitration
- G.nodes[node]["concurrent_cause"] == True for both
- No directed edge between them (arbitrate_parallel_failures returns no
  ordered pairs when no provenance links exist between parallel children)
- HP cannot confirm either node independently (both must fail; flipping
  one to SUCCESS leaves the other as FAILURE → root stays FAILURE because
  the other failed Action is still a leaf in structure_map)
- CausalGraphResult.edge_evidence has no entry for either sibling pair

Provenance-with-dependency variant (last two tests)
-----------------------------------------------------
- When a ProvenanceEdge SensorCheck→NetworkCheck is injected, arbitration
  produces an ordered pair and adds a directed edge with parallel_arbitrated=True.
- That node is removed from concurrent_causes; only the one with no
  in-degree (SensorCheck) could remain as concurrent.
"""
from __future__ import annotations

from btrace.shared.data_types import (
    ControlFlowEntry,
    FailureNode,
    NodeEvent,
    ProvenanceEdge,
    TickRecord,
)
from btrace.step3_causal_graph.graph_builder import CausalGraphBuilder
from btrace.step4_causality_testing import HalpernPearlTester

ROOT = "root_seq"
PAR = "par_node"
SENSOR = "SensorCheck"
NETWORK = "NetworkCheck"


def _build():
    # ROOT and PAR composites are intentionally absent from structure_map.
    # inject_blocked_siblings only acts on Sequence parents; Parallel parents
    # are ignored by that step.  root_node_name=ROOT is passed explicitly to
    # HalpernPearlTester so recompute_mission_outcome finds the right event.
    smap = {
        SENSOR:  FailureNode(SENSOR,  -1, "Action", 2, 0, 2, PAR, "Parallel", [], []),
        NETWORK: FailureNode(NETWORK, -1, "Action", 2, 1, 2, PAR, "Parallel", [], []),
    }
    records = [
        TickRecord(
            tick=4,
            node_events=[
                NodeEvent(SENSOR,  "Action", "FAILURE"),
                NodeEvent(NETWORK, "Action", "FAILURE"),
                NodeEvent(PAR,     "Parallel", "FAILURE"),
                NodeEvent(ROOT,    "Sequence", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry(PAR, "Parallel", [SENSOR, NETWORK], "FAILURE", SENSOR),
            ],
        )
    ]
    return records, smap


# ── failure node collection ───────────────────────────────────────────────────

def test_bt4_both_nodes_in_failure_nodes():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    names = {fn.node_name for fn in cg.failure_nodes}
    assert SENSOR in names
    assert NETWORK in names


def test_bt4_both_fail_at_same_tick():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    by_name = {fn.node_name: fn for fn in cg.failure_nodes}
    assert by_name[SENSOR].tick == 4
    assert by_name[NETWORK].tick == 4


# ── concurrent cause labelling ────────────────────────────────────────────────

def test_bt4_sensor_in_concurrent_causes():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert SENSOR in cg.concurrent_causes


def test_bt4_network_in_concurrent_causes():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert NETWORK in cg.concurrent_causes


def test_bt4_concurrent_cause_node_attribute_sensor():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert cg.graph.nodes[SENSOR].get("concurrent_cause") is True


def test_bt4_concurrent_cause_node_attribute_network():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert cg.graph.nodes[NETWORK].get("concurrent_cause") is True


# ── graph edge absence ────────────────────────────────────────────────────────

def test_bt4_no_edge_sensor_to_network():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert not cg.graph.has_edge(SENSOR, NETWORK)


def test_bt4_no_edge_network_to_sensor():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert not cg.graph.has_edge(NETWORK, SENSOR)


def test_bt4_no_sibling_edge_in_edge_evidence():
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    assert (SENSOR, NETWORK) not in cg.edge_evidence
    assert (NETWORK, SENSOR) not in cg.edge_evidence


# ── Halpern-Pearl: neither child confirmable alone ────────────────────────────

def test_bt4_hp_sensor_not_confirmed_independently():
    """Flipping SensorCheck alone leaves NetworkCheck FAILURE → root FAILURE."""
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    by_name = {r.node_name: r for r in results}
    assert by_name[SENSOR].is_actual_cause is False


def test_bt4_hp_network_not_confirmed_independently():
    """Flipping NetworkCheck alone leaves SensorCheck FAILURE → root FAILURE."""
    records, smap = _build()
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=ROOT)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    by_name = {r.node_name: r for r in results}
    assert by_name[NETWORK].is_actual_cause is False


# ── provenance-with-dependency variant ───────────────────────────────────────

def test_bt4_ordered_edge_added_when_provenance_links_children():
    """
    Inject a ProvenanceEdge SensorCheck→NetworkCheck (SensorCheck wrote a key
    that NetworkCheck read).  arbitrate_parallel_failures should now produce an
    ordered pair and add a directed edge with parallel_arbitrated=True.
    The downstream node (NetworkCheck) should no longer be in concurrent_causes.
    """
    records, smap = _build()
    prov = [
        ProvenanceEdge(
            writer_node=SENSOR,
            reader_node=NETWORK,
            key="sensor_status",
            write_tick=3,
            read_tick=4,
        )
    ]
    cg = CausalGraphBuilder().build(records, smap, provenance_edges=prov)
    assert cg.graph.has_edge(SENSOR, NETWORK)
    ev = cg.edge_evidence.get((SENSOR, NETWORK))
    assert ev is not None
    assert ev.get("parallel_arbitrated") is True


def test_bt4_downstream_node_not_concurrent_when_ordered():
    """After arbitration resolves ordering, NetworkCheck is no longer concurrent."""
    records, smap = _build()
    prov = [
        ProvenanceEdge(
            writer_node=SENSOR,
            reader_node=NETWORK,
            key="sensor_status",
            write_tick=3,
            read_tick=4,
        )
    ]
    cg = CausalGraphBuilder().build(records, smap, provenance_edges=prov)
    assert NETWORK not in cg.concurrent_causes
