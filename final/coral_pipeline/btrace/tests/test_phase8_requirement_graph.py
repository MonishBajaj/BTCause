"""Phase 8: generic Requirement Graph (no KIOS)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.requirement_graph import (
    BINDING_AMBIGUOUS,
    BINDING_UNSATISFIABLE,
    NODE_CYCLE,
    NODE_DEAD_END,
    NODE_ENVIRONMENTAL,
    NODE_OBSERVED_STATE,
    NO_REQUIREMENT_GAP,
    SATISFIED_OBSERVED,
    RequirementGraphBuilder,
)
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import VARIABLE_ENVIRONMENTAL, add_effect, eq_true

_CORAL = Path(__file__).resolve().parents[2]


def _entry(bid: str, **kwargs) -> CatalogueEntry:
    contract = kwargs.pop("contract")
    return CatalogueEntry(behavior_id=bid, contract=contract, **kwargs)


def _view(state: dict, tick: int = 0) -> ExecutionStateView:
    return ExecutionStateView({tick: dict(state)})


def _builder(cat, state: dict, **kwargs) -> RequirementGraphBuilder:
    return RequirementGraphBuilder(
        state_view=_view(state),
        domain_catalogue=cat,
        absent_state_means="UNAVAILABLE",
        **kwargs,
    )


def test_single_satisfied_producer() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "A",
            contract=BehaviorContract("A", provides=[add_effect("q2")], requires=[eq_true("q1")]),
        )
    )
    forest = _builder(cat, {"q1": True, "q2": False}).expand_predicate(eq_true("q2"), 0)
    text = forest.to_text()
    assert "q2" in text
    assert "A" in text
    assert "q1" in text
    obs = [n for n in forest.nodes.values() if n.node_type == NODE_OBSERVED_STATE]
    assert obs and obs[0].satisfaction_status == SATISFIED_OBSERVED
    q1 = [n for n in forest.nodes.values() if n.label == "q1"]
    assert q1 and q1[0].satisfaction_status == SATISFIED_OBSERVED
    assert not any(n.node_type == NODE_DEAD_END and n.label == "MISSING_BEHAVIOR" for n in forest.nodes.values())


def test_additional_behavior_required() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "B",
            contract=BehaviorContract("B", provides=[add_effect("q3")], requires=[eq_true("q2")]),
        )
    )
    cat.add(
        _entry(
            "A",
            contract=BehaviorContract("A", provides=[add_effect("q2")], requires=[eq_true("q1")]),
        )
    )
    forest = _builder(cat, {"q1": True, "q2": False, "q3": False}).expand_predicate(eq_true("q3"), 0)
    schemas = [n.behavior_schema for n in forest.nodes.values() if n.behavior_schema]
    assert "B" in schemas and "A" in schemas
    assert any(n.label == "q1" and n.satisfaction_status == SATISFIED_OBSERVED for n in forest.nodes.values())


def test_alternative_producers_no_winner() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("A", contract=BehaviorContract("A", provides=[add_effect("q2")])))
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q2")])))
    forest = _builder(cat, {"q2": False}).expand_predicate(eq_true("q2"), 0)
    schemas = sorted({n.behavior_schema for n in forest.nodes.values() if n.behavior_schema})
    assert schemas == ["A", "B"]
    assert forest.metrics["behavior_nodes"] >= 2


def test_requirement_binding_derives_x() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "B",
            contract=BehaviorContract(
                "B",
                provides=[add_effect("q(?y)")],
                requires=[eq_true("r(?x)"), eq_true("s(?x)")],
            ),
            parameter_schema=["x", "y"],
            parameters=[BehaviorParameter("x"), BehaviorParameter("y")],
        )
    )
    forest = _builder(cat, {"q(v2)": False, "r(v1)": True, "s(v1)": True}).expand_predicate(
        eq_true("q(v2)"), 0
    )
    beh = [n for n in forest.nodes.values() if n.behavior_schema == "B" and n.binding_status != "AMBIGUOUS_BINDING"]
    assert beh
    assert beh[0].binding.get("y") == "v2"
    assert beh[0].binding.get("x") == "v1"


def test_ambiguous_binding_keeps_alternatives() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "B",
            contract=BehaviorContract(
                "B",
                provides=[add_effect("q(?y)")],
                requires=[eq_true("r(?x)"), eq_true("s(?x)")],
            ),
            parameter_schema=["x", "y"],
        )
    )
    state = {"q(v2)": False, "r(a)": True, "s(a)": True, "r(b)": True, "s(b)": True}
    forest = _builder(cat, state).expand_predicate(eq_true("q(v2)"), 0)
    xs = set()
    for n in forest.nodes.values():
        if n.behavior_schema == "B" and n.binding.get("x"):
            xs.add(n.binding["x"])
        xs.update(b.get("x") for b in n.surviving_bindings if b.get("x"))
    assert xs == {"a", "b"}
    assert any(n.binding_status == BINDING_AMBIGUOUS for n in forest.nodes.values())


def test_inconsistent_binding_unsatisfiable() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "B",
            contract=BehaviorContract(
                "B",
                provides=[add_effect("q(?y)")],
                requires=[eq_true("r(?x)"), eq_true("s(?x)")],
            ),
            parameter_schema=["x", "y"],
        )
    )
    forest = _builder(cat, {"q(v2)": False, "r(a)": True, "s(b)": True}).expand_predicate(
        eq_true("q(v2)"), 0
    )
    assert any(n.binding_status == BINDING_UNSATISFIABLE for n in forest.nodes.values())


def test_cycle_is_bounded() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "A",
            contract=BehaviorContract("A", provides=[add_effect("q1")], requires=[eq_true("q2")]),
        )
    )
    cat.add(
        _entry(
            "B",
            contract=BehaviorContract("B", provides=[add_effect("q2")], requires=[eq_true("q1")]),
        )
    )
    forest = _builder(cat, {"q1": False, "q2": False}).expand_predicate(eq_true("q1"), 0)
    assert any(n.node_type == NODE_CYCLE for n in forest.nodes.values())
    assert forest.metrics["node_count"] < 40


def test_environmental_requirement_is_leaf() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("P", contract=BehaviorContract("P", provides=[add_effect("q")])))
    forest = RequirementGraphBuilder(
        state_view=_view({"q": False}),
        domain_catalogue=cat,
        variable_types={"q": VARIABLE_ENVIRONMENTAL},
    ).expand_predicate(eq_true("q"), 0)
    assert any(n.node_type == NODE_ENVIRONMENTAL for n in forest.nodes.values())
    assert not any(n.behavior_schema == "P" for n in forest.nodes.values())


def test_dead_end_is_not_missing_behavior() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    forest = _builder(cat, {"q": False}).expand_predicate(eq_true("q"), 0)
    assert any(n.node_type == NODE_DEAD_END for n in forest.nodes.values())
    types = {n.node_type for n in forest.nodes.values()}
    assert "MISSING_BEHAVIOR" not in types


def test_graph_not_fed_to_hp() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[eq_true("q1")]))
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("P", contract=BehaviorContract("P", provides=[add_effect("q1")])))
    smap = {
        "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A"], "FAILURE", "A")],
            blackboard_state={"q1": False},
        )
    ]
    without = BTRACERunner().run(records, smap, root_node_name="Root", behavior_contract_provider=provider)
    with_g = BTRACERunner().run(
        records,
        smap,
        root_node_name="Root",
        behavior_contract_provider=provider,
        domain_catalogue=cat,
    )
    assert [(r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in without.causality_results] == [
        (r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in with_g.causality_results
    ]
    assert without.explanation.root_cause == with_g.explanation.root_cause
    assert with_g.requirement_graph is not None
    assert with_g.requirement_graph.get("consumed_by_hp") is False


def test_no_requirement_gap_when_only_execution() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", provides=[add_effect("q1")]))
    smap = {
        "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A"], "FAILURE", "A")],
            blackboard_state={"q1": False},
        )
    ]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    forest = RequirementGraphBuilder(
        state_view=ExecutionStateView.from_tick_records(records),
        absent_state_means="UNAVAILABLE",
    ).build(analysis)
    assert forest.no_requirement_gap is True
    assert any(g.get("gap_type") == NO_REQUIREMENT_GAP for g in forest.root_gaps)


def test_builder_runs_with_kios_blocked() -> None:
    script = r"""
import sys
class _BlockKios:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _BlockKios())
from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.requirement_graph import RequirementGraphBuilder, NODE_DEAD_END
from btrace.shared.state_model import add_effect, eq_true
cat = InMemoryDomainBehaviorCatalogue()
forest = RequirementGraphBuilder(
    state_view=ExecutionStateView({0: {"q": False}}),
    domain_catalogue=cat,
).expand_predicate(eq_true("q"), 0)
assert any(n.node_type == NODE_DEAD_END for n in forest.nodes.values())
print("OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_CORAL) + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    proc = subprocess.run(
        [sys.executable, "-c", script], cwd=str(_CORAL), env=env, capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OK" in proc.stdout
