"""Phase 1: production and tests share one structural/execution representation.

Generic names only (Root, C1, C2, A1). No KIOS / lamp-task vocabulary.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path
from typing import Dict, List

import os

from btrace.integrations.provenance_runner import ProvenanceBTRACERunner
from btrace.runner import BTRACERunner
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.status_lookup import (
    ROOT_SOURCE_EXPLICIT,
    ROOT_SOURCE_INFERRED,
    get_node_status,
    structural_root_name,
)
from btrace.step1_tick_capture.structure_extractor import build_structure_map
from btrace.step4_causality_testing.halpern_pearl import HalpernPearlTester, _infer_root_name
from btrace.tests.e2e.bt_definitions import make_tree1

_CORAL = Path(__file__).resolve().parents[2]
_CORE_SCAN_ROOTS = [
    _CORAL / "btrace" / "shared",
    _CORAL / "btrace" / "step1_tick_capture",
    _CORAL / "btrace" / "step2_temporal_analysis",
    _CORAL / "btrace" / "step3_causal_graph",
    _CORAL / "btrace" / "step4_causality_testing",
    _CORAL / "btrace" / "step5_explanation",
    _CORAL / "btrace" / "runner.py",
    _CORAL / "btrace" / "integrations" / "provenance_runner.py",
]
_FORBIDDEN_TOKENS = (
    "kios",
    "world_definition",
    "ground_action",
    "lamp",
    "screw",
    "pick_up",
    "change_tool",
)


class Sequence:
    def __init__(self, name: str, children=None) -> None:
        self.name = name
        self.children = children or []
        self.blackboard_keys_read: List[str] = []
        self.blackboard_keys_write: List[str] = []


class Condition:
    def __init__(self, name: str) -> None:
        self.name = name
        self.children: List[object] = []
        self.blackboard_keys_read: List[str] = []
        self.blackboard_keys_write: List[str] = []


class Action:
    def __init__(self, name: str) -> None:
        self.name = name
        self.children: List[object] = []
        self.blackboard_keys_read: List[str] = []
        self.blackboard_keys_write: List[str] = []


class Selector:
    def __init__(self, name: str, children=None) -> None:
        self.name = name
        self.children = children or []
        self.blackboard_keys_read: List[str] = []
        self.blackboard_keys_write: List[str] = []


class Parallel:
    def __init__(self, name: str, children=None) -> None:
        self.name = name
        self.children = children or []
        self.blackboard_keys_read: List[str] = []
        self.blackboard_keys_write: List[str] = []


class Decorator:
    def __init__(self, name: str, child=None) -> None:
        self.name = name
        self.children = [child] if child is not None else []
        self.blackboard_keys_read: List[str] = []
        self.blackboard_keys_write: List[str] = []


def _fn(
    name: str,
    node_type: str,
    depth: int,
    child_index: int,
    sibling_count: int,
    parent_name: str | None,
    parent_type: str | None,
) -> FailureNode:
    return FailureNode(
        name, -1, node_type, depth, child_index, sibling_count, parent_name, parent_type, [], []
    )


def production_shaped_map() -> Dict[str, FailureNode]:
    return {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "C1": _fn("C1", "Condition", 1, 0, 3, "Root", "Sequence"),
        "C2": _fn("C2", "Condition", 1, 1, 3, "Root", "Sequence"),
        "A1": _fn("A1", "Action", 1, 2, 3, "Root", "Sequence"),
    }


def production_shaped_records(n_ticks: int = 5) -> List[TickRecord]:
    """KIOS-like ticks: Root is absent from node_events, present in control_flow."""
    records: List[TickRecord] = []
    for tick in range(n_ticks):
        records.append(
            TickRecord(
                tick=tick,
                node_events=[
                    NodeEvent("C1", "Condition", "SUCCESS"),
                    NodeEvent("C2", "Condition", "SUCCESS"),
                    NodeEvent("A1", "Action", "FAILURE"),
                ],
                control_flow=[
                    ControlFlowEntry(
                        composite_name="Root",
                        composite_type="Sequence",
                        children=["C1", "C2", "A1"],
                        final_status="FAILURE",
                        failed_child="A1",
                    )
                ],
            )
        )
    return records


def _spy_hp(monkeypatch, module_name: str):
    captured: Dict[str, object] = {}

    class Spy(HalpernPearlTester):
        def __init__(self, *args, **kwargs) -> None:
            captured["args"] = args
            captured["kwargs"] = kwargs
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(f"{module_name}.HalpernPearlTester", Spy)
    return captured


def test_explicit_root_from_structure() -> None:
    smap = production_shaped_map()
    assert structural_root_name(smap) == "Root"


def test_composites_in_causal_structure() -> None:
    tree = Sequence(
        "Root",
        [
            Condition("C1"),
            Selector("S1", [Condition("C2"), Action("A1")]),
            Parallel("P1", [Action("A2")]),
            Decorator("D1", Action("A3")),
        ],
    )
    smap = build_structure_map(tree)
    for name in ("Root", "S1", "P1", "D1", "C1", "C2", "A1", "A2", "A3"):
        assert name in smap
    assert smap["Root"].node_type == "Sequence"
    assert smap["S1"].node_type == "Selector"
    assert smap["P1"].node_type == "Parallel"
    assert smap["D1"].node_type == "Decorator"
    result = BTRACERunner().run(
        production_shaped_records(), production_shaped_map(), root_node_name="Root"
    )
    failure_names = {fn.node_name for fn in result.causal_graph.failure_nodes}
    assert "A1" in failure_names
    assert "Root" in failure_names


def test_composite_status_resolved_from_control_flow() -> None:
    rec = production_shaped_records(1)[0]
    assert get_node_status(rec, "Root") == "FAILURE"


def test_leaf_status_resolved_from_node_events() -> None:
    rec = production_shaped_records(1)[0]
    assert get_node_status(rec, "C1") == "SUCCESS"
    assert get_node_status(rec, "A1") == "FAILURE"


def test_node_events_precede_control_flow_on_conflict() -> None:
    rec = TickRecord(
        tick=0,
        node_events=[NodeEvent("Root", "Sequence", "SUCCESS")],
        control_flow=[
            ControlFlowEntry("Root", "Sequence", ["A1"], "FAILURE", "A1"),
        ],
    )
    assert get_node_status(rec, "Root") == "SUCCESS"


def test_explicit_root_preferred_over_inference() -> None:
    records = production_shaped_records()
    smap = production_shaped_map()
    tester = HalpernPearlTester(
        records, smap, root_node_name="Root"
    )
    inferred = _infer_root_name(records, {"A1": smap["A1"], "C1": smap["C1"]})
    assert tester.root_node_name == "Root"
    assert tester.root_source == ROOT_SOURCE_EXPLICIT
    assert inferred != "Root"


def test_legacy_root_inference_remains_supported() -> None:
    records = production_shaped_records()
    leaves_only = {
        "C1": production_shaped_map()["C1"],
        "C2": production_shaped_map()["C2"],
        "A1": production_shaped_map()["A1"],
    }
    inferred = _infer_root_name(records, leaves_only)
    tester = HalpernPearlTester(records, leaves_only, root_node_name=None)
    assert tester.root_source == ROOT_SOURCE_INFERRED
    assert tester.root_node_name == inferred
    assert inferred in {"C1", "C2", "A1"}


def test_runner_passes_dag_to_hp(monkeypatch) -> None:
    captured = _spy_hp(monkeypatch, "btrace.runner")
    BTRACERunner().run(
        production_shaped_records(), production_shaped_map(), root_node_name="Root"
    )
    dag = captured["kwargs"]["dag"]
    assert dag is not None
    assert hasattr(dag, "nodes")


def test_runner_passes_root_to_hp(monkeypatch) -> None:
    captured = _spy_hp(monkeypatch, "btrace.runner")
    result = BTRACERunner().run(
        production_shaped_records(), production_shaped_map(), root_node_name="Root"
    )
    assert captured["kwargs"]["root_node_name"] == "Root"
    assert result.root_source == ROOT_SOURCE_EXPLICIT
    assert result.root_node_name == "Root"
    assert result.hp_dag_passed is True


def test_provenance_runner_passes_dag_to_hp(monkeypatch) -> None:
    captured = _spy_hp(monkeypatch, "btrace.runner")
    ProvenanceBTRACERunner().run(
        production_shaped_records(), production_shaped_map(), root_node_name="Root"
    )
    assert captured["kwargs"]["dag"] is not None


def test_provenance_runner_passes_root_to_hp(monkeypatch) -> None:
    captured = _spy_hp(monkeypatch, "btrace.runner")
    result = ProvenanceBTRACERunner().run(
        production_shaped_records(), production_shaped_map(), root_node_name="Root"
    )
    assert captured["kwargs"]["root_node_name"] == "Root"
    assert result.root_source == ROOT_SOURCE_EXPLICIT


def test_production_shape_matches_e2e_shape() -> None:
    prod = BTRACERunner().run(
        production_shaped_records(),
        production_shaped_map(),
        root_node_name="Root",
    )
    tree = make_tree1()
    e2e = BTRACERunner().run(
        tree.tick_records,
        tree.structure_map,
        root_node_name=tree.known_structure_root,
    )
    assert prod.hp_dag_passed is True
    assert e2e.hp_dag_passed is True
    assert prod.root_source == ROOT_SOURCE_EXPLICIT
    assert e2e.root_source == ROOT_SOURCE_EXPLICIT
    assert prod.root_node_name == "Root"
    assert e2e.root_node_name == tree.known_structure_root
    assert "Root" not in {ev.node_name for rec in production_shaped_records(1) for ev in rec.node_events}
    assert any(ev.node_name == tree.known_structure_root for rec in tree.tick_records for ev in rec.node_events)


def test_upstream_root_walk_reachable_via_production_runner() -> None:
    records = []
    for tick in range(8):
        status = "SUCCESS" if tick < 2 else "FAILURE"
        records.append(
            TickRecord(
                tick=tick,
                node_events=[
                    NodeEvent("A1", "Action", status),
                    NodeEvent("Root", "Sequence", status),
                ],
                control_flow=[
                    ControlFlowEntry("Root", "Sequence", ["A1"], status, "A1" if status == "FAILURE" else None),
                ],
            )
        )
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "A1": _fn("A1", "Action", 1, 0, 1, "Root", "Sequence"),
    }
    result = BTRACERunner().run(records, smap, root_node_name="Root")
    assert result.hp_dag_passed is True
    assert result.find_root_cause_reachable is True
    assert any(cr.root_cause_result is not None for cr in result.causality_results)


def test_generic_representation_requires_no_kios() -> None:
    for path in _iter_py_files(_CORE_SCAN_ROOTS):
        text = path.read_text(encoding="utf-8-sig").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, f"{token!r} in generic BTRACE file {path}"
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("kios")
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("kios")

    script = r"""
import sys
class _BlockKios:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("kios must not be imported by generic BTRACE")
        return None
sys.meta_path.insert(0, _BlockKios())
from btrace.runner import BTRACERunner
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.status_lookup import get_node_status
records = [TickRecord(
    tick=0,
    node_events=[NodeEvent("A1", "Action", "FAILURE")],
    control_flow=[ControlFlowEntry("Root", "Sequence", ["A1"], "FAILURE", "A1")],
)]
smap = {
    "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
    "A1": FailureNode("A1", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
}
assert get_node_status(records[0], "Root") == "FAILURE"
result = BTRACERunner().run(records, smap, root_node_name="Root")
assert result.root_node_name == "Root"
assert result.hp_dag_passed is True
print("OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_CORAL) + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(_CORAL),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OK" in proc.stdout


def test_leaves_only_structure_map_still_available() -> None:
    tree = Sequence("Root", [Action("A1"), Condition("C1")])
    leaves = build_structure_map(tree, include_composites=False)
    assert set(leaves) == {"A1", "C1"}
    full = build_structure_map(tree)
    assert "Root" in full


def test_runner_legacy_inference_when_root_omitted() -> None:
    result = BTRACERunner().run(production_shaped_records(), production_shaped_map())
    assert result.root_source == ROOT_SOURCE_INFERRED
    assert result.root_node_name == "Root"


def _iter_py_files(roots: List[Path]):
    for root in roots:
        if root.is_file():
            yield root
            continue
        for path in root.rglob("*.py"):
            if path.name == "__pycache__":
                continue
            yield path
