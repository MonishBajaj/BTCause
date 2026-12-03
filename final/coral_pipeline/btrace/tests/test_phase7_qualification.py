"""Phase 7: semantic producer qualification (generic, no KIOS)."""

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
from btrace.shared.semantic_ontology import InMemorySemanticOntology
from btrace.shared.semantic_producer import (
    PARTIAL_GROUNDING,
    QUALIFIED,
    QUALIFIED_WITH_UNKNOWN_TYPES,
    REJECTED_PREDICATE,
    REJECTED_ROLE,
    REJECTED_TYPE,
    REQUIRES_ADDITIONAL_STATE,
    SemanticProducerQualifier,
    FEASIBLE_IMMEDIATELY,
    FEASIBLE_REQUIRES_STATE,
    GROUNDING_FULLY_GROUNDED,
    HARD_REJECT,
)
from btrace.shared.semantic_types import (
    ROLE_INCOMPATIBLE,
    TYPE_UNKNOWN,
    TYPE_VALID,
    BehaviorParameter,
    SymbolType,
)
from btrace.shared.state_model import add_effect, delete_effect, eq_false, eq_true

_CORAL = Path(__file__).resolve().parents[2]


def _entry(bid: str, **kwargs) -> CatalogueEntry:
    contract = kwargs.pop("contract")
    return CatalogueEntry(behavior_id=bid, contract=contract, **kwargs)


def test_exact_producer_qualified() -> None:
    ontology = InMemorySemanticOntology(
        symbol_types={"v1": SymbolType("TYPE_A")},
        type_registry={"TYPE_A": SymbolType("TYPE_A")},
    )
    entry = _entry(
        "A",
        contract=BehaviorContract("A", provides=[add_effect("q(?x)")]),
        parameter_schema=["x"],
        parameters=[BehaviorParameter("x", type="TYPE_A")],
    )
    cand = SemanticProducerQualifier(ontology).qualify_entry(entry, eq_true("q(v1)"))
    assert cand.qualification == QUALIFIED
    assert cand.binding == {"x": "v1"}
    assert cand.grounding_status == GROUNDING_FULLY_GROUNDED
    assert cand.type_status == TYPE_VALID
    assert cand.is_actual_cause is False
    assert cand.actual_cause == "UNTESTED"


def test_incompatible_type_rejected() -> None:
    ontology = InMemorySemanticOntology(
        symbol_types={"v2": SymbolType("TYPE_B")},
        type_registry={
            "TYPE_A": SymbolType("TYPE_A"),
            "TYPE_B": SymbolType("TYPE_B"),
        },
    )
    entry = _entry(
        "A",
        contract=BehaviorContract("A", provides=[add_effect("q(?x)")]),
        parameter_schema=["x"],
        parameters=[BehaviorParameter("x", type="TYPE_A")],
    )
    cand = SemanticProducerQualifier(ontology).qualify_entry(entry, eq_true("q(v2)"))
    assert cand.qualification == REJECTED_TYPE


def test_unknown_type_retained() -> None:
    entry = _entry(
        "A",
        contract=BehaviorContract("A", provides=[add_effect("q(?x)")]),
        parameter_schema=["x"],
        parameters=[BehaviorParameter("x", type="TYPE_A")],
    )
    cand = SemanticProducerQualifier(None).qualify_entry(entry, eq_true("q(v)"))
    assert cand.qualification not in HARD_REJECT
    assert cand.type_status == TYPE_UNKNOWN


def test_partial_grounding_does_not_guess() -> None:
    entry = _entry(
        "A",
        contract=BehaviorContract("A", provides=[add_effect("q(?y)")]),
        parameter_schema=["x", "y"],
        parameters=[BehaviorParameter("x"), BehaviorParameter("y")],
    )
    cand = SemanticProducerQualifier().qualify_entry(entry, eq_true("q(v)"))
    assert cand.binding == {"y": "v"}
    assert "x" in cand.unbound_parameters
    assert cand.qualification == PARTIAL_GROUNDING
    assert "x" not in cand.binding


def test_polarity_reject_and_qualify() -> None:
    entry = _entry(
        "A",
        contract=BehaviorContract("A", provides=[delete_effect("q")]),
    )
    bad = SemanticProducerQualifier().qualify_entry(entry, eq_true("q"))
    good = SemanticProducerQualifier().qualify_entry(entry, eq_false("q"))
    assert bad.qualification == REJECTED_PREDICATE
    assert good.qualification in {QUALIFIED, QUALIFIED_WITH_UNKNOWN_TYPES}


def test_role_mismatch_rejected() -> None:
    required = eq_true("q(v)")
    required.metadata["argument_roles"] = ["ROLE_1"]
    entry = _entry(
        "A",
        contract=BehaviorContract(
            "A",
            provides=[add_effect("q(?x)")],
        ),
        parameter_schema=["x"],
        parameters=[BehaviorParameter("x", role="ROLE_2")],
    )
    entry.contract.provides[0].metadata["argument_roles"] = ["ROLE_2"]
    cand = SemanticProducerQualifier().qualify_entry(entry, required)
    assert cand.qualification == REJECTED_ROLE
    assert cand.role_status == ROLE_INCOMPATIBLE


def test_feasibility_does_not_recurse() -> None:
    entry = _entry(
        "A",
        contract=BehaviorContract(
            "A",
            requires=[eq_true("q1")],
            provides=[add_effect("q2")],
        ),
    )
    q = SemanticProducerQualifier()
    ok = q.qualify_entry(entry, eq_true("q2"), observe=lambda k: (True, True) if k == "q1" else (True, False))
    wait = q.qualify_entry(entry, eq_true("q2"), observe=lambda k: (True, False))
    assert ok.feasibility_status == FEASIBLE_IMMEDIATELY
    assert wait.feasibility_status == FEASIBLE_REQUIRES_STATE
    assert wait.qualification == REQUIRES_ADDITIONAL_STATE
    assert wait.qualification not in HARD_REJECT


def test_multiple_producers_hard_reject_only_incompatible() -> None:
    ontology = InMemorySemanticOntology(
        symbol_types={"v": SymbolType("TYPE_A")},
        type_registry={"TYPE_A": SymbolType("TYPE_A"), "TYPE_C": SymbolType("TYPE_C")},
    )
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "A",
            contract=BehaviorContract("A", provides=[add_effect("q(?x)")], requires=[eq_true("pre")]),
            parameter_schema=["x"],
            parameters=[BehaviorParameter("x", type="TYPE_A")],
        )
    )
    cat.add(
        _entry(
            "B",
            contract=BehaviorContract("B", provides=[add_effect("q(?x)")]),
            parameter_schema=["x"],
            parameters=[BehaviorParameter("x", type="TYPE_A")],
        )
    )
    cat.add(
        _entry(
            "C",
            contract=BehaviorContract("C", provides=[add_effect("q(?x)")]),
            parameter_schema=["x"],
            parameters=[BehaviorParameter("x", type="TYPE_C")],
        )
    )
    rows = SemanticProducerQualifier(ontology).qualify_catalogue(
        cat.iter_behaviors(),
        eq_true("q(v)"),
        observe=lambda k: (True, False),
    )
    by = {r.behavior_schema: r for r in rows}
    assert by["C"].qualification == REJECTED_TYPE
    assert by["A"].qualification not in HARD_REJECT
    assert by["B"].qualification not in HARD_REJECT
    assert by["A"].feasibility_status == FEASIBLE_REQUIRES_STATE
    assert by["B"].feasibility_status == FEASIBLE_IMMEDIATELY


def test_analyzer_attaches_qualified_producers_not_missing_behavior() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("A", contract=BehaviorContract("A", provides=[add_effect("q1")])))
    cat.add(_entry("C", contract=BehaviorContract("C", provides=[add_effect("q1")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = {
        "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
        "B": FailureNode("B", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("B", "Action", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["B"], "FAILURE", "B")],
            blackboard_state={"q1": False},
        )
    ]
    analysis = CausalGapAnalyzer(
        smap, records, contract_provider=provider, domain_catalogue=cat
    ).analyze()
    unest = next(g for g in analysis.gaps if g.gap_type == "UNESTABLISHED_REQUIRED_STATE")
    assert unest.evidence.get("qualified_domain_producers")
    assert "MISSING_BEHAVIOR" not in {g.gap_type for g in analysis.gaps}
    assert analysis.consumed_by_hp is False


def test_qualification_does_not_change_hp() -> None:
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
    with_q = BTRACERunner().run(
        records,
        smap,
        root_node_name="Root",
        behavior_contract_provider=provider,
        domain_catalogue=cat,
    )
    assert [(r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in without.causality_results] == [
        (r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in with_q.causality_results
    ]
    assert without.explanation.root_cause == with_q.explanation.root_cause


def test_subtype_is_type_valid() -> None:
    ontology = InMemorySemanticOntology(
        symbol_types={"v1": SymbolType("TYPE_B")},
        type_registry={
            "TYPE_A": SymbolType("TYPE_A"),
            "TYPE_B": SymbolType("TYPE_B", parent_type="TYPE_A"),
        },
    )
    entry = _entry(
        "A",
        contract=BehaviorContract("A", provides=[add_effect("q(?x)")]),
        parameter_schema=["x"],
        parameters=[BehaviorParameter("x", type="TYPE_A")],
    )
    cand = SemanticProducerQualifier(ontology).qualify_entry(entry, eq_true("q(v1)"))
    assert cand.type_status == TYPE_VALID
    assert cand.qualification == QUALIFIED


def test_executed_grounding_mismatch_is_not_hp() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "P",
            contract=BehaviorContract("P", provides=[add_effect("q(?x)")]),
            parameter_schema=["x"],
            parameters=[BehaviorParameter("x")],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "P",
            provides=[add_effect("q(B)")],
            parameters={"x": "B"},
            metadata={"schema_id": "P", "predicate": "P"},
        )
    )
    provider.add(BehaviorContract("C", requires=[eq_true("q(A)")]))
    smap = {
        "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
        "P": FailureNode("P", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
        "C": FailureNode("C", -1, "Action", 2, 0, 1, "Root", "Sequence", [], []),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("P", "Action", "SUCCESS")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["P", "C"], "RUNNING", None)],
            blackboard_state={"q(B)": True, "q(A)": False},
        ),
        TickRecord(
            tick=1,
            node_events=[NodeEvent("C", "Action", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["P", "C"], "FAILURE", "C")],
            blackboard_state={"q(B)": True, "q(A)": False},
        ),
    ]
    result = BTRACERunner().run(
        records,
        smap,
        root_node_name="Root",
        behavior_contract_provider=provider,
        domain_catalogue=cat,
    )
    analysis = result.causal_gap_analysis or {}
    gaps = analysis.get("gaps") or []
    types = {g.get("gap_type") for g in gaps}
    assert "PRODUCER_GROUNDING_MISMATCH" in types
    mismatch = next(g for g in gaps if g.get("gap_type") == "PRODUCER_GROUNDING_MISMATCH")
    assert mismatch.get("evidence", {}).get("mismatch")
    assert mismatch.get("evidence", {}).get("actual_cause") == "UNTESTED"
    assert not any(r.is_actual_cause and r.node_name == "P" for r in result.causality_results)


def test_qualifier_runs_with_kios_blocked() -> None:
    script = r"""
import sys
class _BlockKios:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _BlockKios())
from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.domain_catalogue import CatalogueEntry
from btrace.shared.semantic_producer import SemanticProducerQualifier, QUALIFIED_WITH_UNKNOWN_TYPES, PARTIAL_GROUNDING
from btrace.shared.state_model import add_effect, eq_true
entry = CatalogueEntry("A", BehaviorContract("A", provides=[add_effect("q(?x)")]), parameter_schema=["x","y"], parameters=[])
from btrace.shared.semantic_types import BehaviorParameter
entry.parameters = [BehaviorParameter("x"), BehaviorParameter("y")]
cand = SemanticProducerQualifier().qualify_entry(entry, eq_true("q(v1)"))
assert cand.qualification == PARTIAL_GROUNDING
assert cand.binding == {"x": "v1"}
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
