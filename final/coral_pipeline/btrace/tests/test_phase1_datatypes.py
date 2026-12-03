"""Tests for `btrace.shared.data_types` only (no pipeline / step1 imports)."""

from __future__ import annotations

import json
from dataclasses import asdict

import networkx as nx
import pytest

from btrace.shared.data_types import (
    BlackboardDelta,
    BlackboardReadRef,
    CausalGraphResult,
    CausalityResult,
    ChainOrderingResult,
    ChangePoint,
    ControlFlowEntry,
    FailureNode,
    FrequentPattern,
    MERITResult,
    MissionExplanation,
    NodeEvent,
    TickRecord,
)


def test_node_event_rejects_bogus_type() -> None:
    with pytest.raises(ValueError, match="Unsupported node_type"):
        NodeEvent("x", "BogusType", "SUCCESS")


def test_node_event_rejects_invalid_status() -> None:
    with pytest.raises(ValueError, match="Unsupported status"):
        NodeEvent("x", "Action", "INVALID")


def test_node_event_accepts_valid() -> None:
    ev = NodeEvent("move", "Action", "FAILURE")
    assert ev.node_name == "move"
    assert ev.node_type == "Action"
    assert ev.status == "FAILURE"


def test_tick_record_default_factories() -> None:
    tr = TickRecord(tick=0, node_events=[], control_flow=[])
    assert tr.blackboard_state == {}
    assert tr.blackboard_updates == []
    assert tr.blackboard_reads == []


def test_failure_node_stores_all_fields() -> None:
    fn = FailureNode(
        node_name="Pick",
        tick=42,
        node_type="Action",
        depth=2,
        child_index=1,
        sibling_count=3,
        parent_name="root_seq",
        parent_type="Sequence",
        blackboard_reads=["k1", "k2"],
        blackboard_writes=["k3"],
    )
    assert fn.node_name == "Pick"
    assert fn.tick == 42
    assert fn.node_type == "Action"
    assert fn.depth == 2
    assert fn.child_index == 1
    assert fn.sibling_count == 3
    assert fn.parent_name == "root_seq"
    assert fn.parent_type == "Sequence"
    assert fn.blackboard_reads == ["k1", "k2"]
    assert fn.blackboard_writes == ["k3"]


def test_causal_graph_get_candidates() -> None:
    g = nx.DiGraph()
    g.add_edge("A", "B")
    g.add_edge("A", "C")
    fa = FailureNode(
        "A", 1, "Action", 0, 0, 1, blackboard_reads=[], blackboard_writes=[]
    )
    fb = FailureNode(
        "B", 2, "Action", 0, 0, 1, blackboard_reads=[], blackboard_writes=[]
    )
    fc = FailureNode(
        "C", 3, "Action", 0, 0, 1, blackboard_reads=[], blackboard_writes=[]
    )
    cgr = CausalGraphResult(graph=g, failure_nodes=[fa, fb, fc], edge_evidence={})
    candidates = cgr.get_candidates()
    names = {f.node_name for f in candidates}
    assert names == {"B", "C"}
    assert "A" not in names


def test_causal_graph_get_candidates_empty() -> None:
    cgr = CausalGraphResult(graph=None, failure_nodes=[], edge_evidence={})
    assert cgr.get_candidates() == []


def test_phase1_json_verification(capsys: pytest.CaptureFixture[str]) -> None:
    """Print JSON for every shared dataclass (manual cross-check of names and shape).

    Run with ``pytest -s ...`` to print the JSON to the terminal; otherwise output is captured.
    """
    samples: list[tuple[str, object]] = [
        ("NodeEvent", NodeEvent("n1", "Condition", "RUNNING")),
        (
            "ControlFlowEntry",
            ControlFlowEntry("seq", "Sequence", ["a", "b"], "FAILURE", failed_child="a"),
        ),
        (
            "BlackboardDelta",
            BlackboardDelta(5, "flag", True, old_value=False, writer_node="WriteNode"),
        ),
        ("BlackboardReadRef", BlackboardReadRef("ReadNode", "flag")),
        (
            "TickRecord",
            TickRecord(
                tick=1,
                node_events=[NodeEvent("n1", "Action", "SUCCESS")],
                control_flow=[
                    ControlFlowEntry("root", "Sequence", ["n1"], "RUNNING"),
                ],
            ),
        ),
        (
            "FailureNode",
            FailureNode(
                node_name="Act",
                tick=10,
                node_type="Action",
                depth=1,
                child_index=0,
                sibling_count=2,
                parent_name="P",
                parent_type="Sequence",
                blackboard_reads=["x"],
                blackboard_writes=["y"],
            ),
        ),
        (
            "FrequentPattern",
            FrequentPattern(
                pattern=[("seq", None, "RUNNING"), ("seq", "c1", "FAILURE")],
                support=3,
                tick_ranges=[(1, 5), (10, 20)],
            ),
        ),
        ("ChangePoint", ChangePoint(7, 1.5, 0.1, 0.9)),
        (
            "CausalGraphResult",
            CausalGraphResult(
                graph=None,
                failure_nodes=[
                    FailureNode("X", 1, "Action", 0, 0, 1, blackboard_reads=[], blackboard_writes=[])
                ],
                # Tuple keys in edge_evidence are valid in Python but not JSON-serializable;
                # use string keys for a readable dump.
                edge_evidence={"X->Y": {"k": "v"}},
            ),
        ),
        (
            "CausalityResult",
            CausalityResult(
                node_name="root",
                tick=3,
                is_actual_cause=True,
                responsibility=1.0,
                contingency_set=[],
                ac1_passed=True,
                ac2_passed=True,
                ac3_passed=True,
                intervention_result="mission_success",
            ),
        ),
        (
            "ChainOrderingResult",
            ChainOrderingResult(
                topological_order=["a", "b"],
                propagation_depth={"a": 1, "b": 0},
                downstream_chain={"a": ["b"]},
            ),
        ),
        (
            "MissionExplanation",
            MissionExplanation(
                mission_outcome="FAILURE",
                root_cause={"node": "root", "tick": 1},
                causal_chain=[{"step": 1}],
                node_summaries=[{"name": "n"}],
                timeline=[{"tick": 1}],
                temporal_context={"t": 1},
                blackboard_narrative=["key k missing"],
            ),
        ),
        (
            "MERITResult",
            MERITResult(
                temporal_accuracy=0.9,
                causal_consistency=0.85,
                composite=0.875,
                details={"note": "sample"},
            ),
        ),
    ]

    for label, instance in samples:
        print(f"\n--- {label} ---")
        print(json.dumps(asdict(instance), indent=2, default=str))

    captured = capsys.readouterr()
    assert "--- NodeEvent ---" in captured.out
    assert "--- MERITResult ---" in captured.out
