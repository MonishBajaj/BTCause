"""Phase 6: domain catalogue and effect-commit semantics (generic, no KIOS)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.domain_catalogue import (
    CatalogueEntry,
    InMemoryDomainBehaviorCatalogue,
    ground_behavior,
)
from btrace.shared.effect_commit import (
    COMMIT_DURING_EXECUTION,
    COMMIT_EXTERNAL_CONFIRMATION,
    COMMIT_ON_START,
    COMMIT_ON_SUCCESS,
    COMMIT_UNKNOWN,
    BehaviorEffectCommit,
    evaluate_commit,
)
from btrace.shared.state_model import add_effect, delete_effect, eq_false, eq_true

_CORAL = Path(__file__).resolve().parents[2]


def _fn(name: str, node_type: str = "Action") -> FailureNode:
    parent = "Root" if name != "Root" else None
    return FailureNode(
        name, -1, node_type, 0 if parent is None else 1, 0, 1, parent, "Sequence", [], []
    )


def _rec(tick: int, events: list, state: dict, commits=None) -> TickRecord:
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=[
            ControlFlowEntry("Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)
        ],
        blackboard_state=dict(state),
        effect_commits=list(commits or []),
    )


def _assembly_catalogue() -> InMemoryDomainBehaviorCatalogue:
    """Abstract assembly domain: A/B/C over q0,q1,q2."""
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        CatalogueEntry(
            behavior_id="A",
            contract=BehaviorContract(
                "A", requires=[eq_true("q0")], provides=[add_effect("q1")]
            ),
            parameter_schema=[],
        )
    )
    cat.add(
        CatalogueEntry(
            behavior_id="B",
            contract=BehaviorContract(
                "B", requires=[eq_true("q1")], provides=[add_effect("q2")]
            ),
            parameter_schema=[],
        )
    )
    cat.add(
        CatalogueEntry(
            behavior_id="C",
            contract=BehaviorContract("C", provides=[add_effect("q1")]),
            parameter_schema=[],
        )
    )
    return cat


def _transport_catalogue() -> InMemoryDomainBehaviorCatalogue:
    """Abstract transport domain: parameterized Move(?x, ?y) provides at(?y)."""
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        CatalogueEntry(
            behavior_id="Move",
            contract=BehaviorContract(
                "Move",
                provides=[add_effect("at(?y)")],
                parameters={"x": None, "y": None},
            ),
            parameter_schema=["x", "y"],
            signature="Move(?x, ?y)",
        )
    )
    return cat


def test_catalogue_off_tree_producers_not_missing_behavior() -> None:
    cat = _assembly_catalogue()
    producers = cat.find_producers(eq_true("q1"))
    names = {p.behavior for p in producers}
    assert names == {"A", "C"}
    assert all(p.in_current_tree is False for p in producers)
    assert all(p.in_domain_catalogue for p in producers)
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "B": _fn("B"),
    }
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": False})]
    analysis = CausalGapAnalyzer(
        smap, records, contract_provider=provider, domain_catalogue=cat
    ).analyze()
    types = {g.gap_type for g in analysis.gaps}
    assert "UNESTABLISHED_REQUIRED_STATE" in types
    unest = next(g for g in analysis.gaps if g.gap_type == "UNESTABLISHED_REQUIRED_STATE")
    assert set(unest.producer_candidates) >= {"A", "C"}
    assert "MISSING_BEHAVIOR" not in types
    assert analysis.domain_catalogue_available is True


def test_positive_and_negative_producers() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        CatalogueEntry(
            behavior_id="A",
            contract=BehaviorContract("A", provides=[add_effect("q")]),
        )
    )
    cat.add(
        CatalogueEntry(
            behavior_id="B",
            contract=BehaviorContract("B", provides=[delete_effect("q")]),
        )
    )
    pos = {p.behavior for p in cat.find_producers(eq_true("q"))}
    neg = {p.behavior for p in cat.find_producers(eq_false("q"))}
    assert pos == {"A"}
    assert neg == {"B"}


def test_parameterized_schema_stays_ungrounded_until_binding() -> None:
    cat = _transport_catalogue()
    entry = cat.get_behavior("Move")
    assert entry is not None
    assert "?y" in entry.contract.provides[0].key
    producers = cat.find_producers(eq_true("at(room2)"))
    assert producers
    cand = producers[0]
    assert cand.parameter_binding.get("y") == "room2"
    assert cand.parameter_grounding_status == "PARTIALLY_GROUNDED"
    assert "x" in cand.unbound_parameters
    still = ground_behavior(entry, {})
    assert still.provides[0].key == "at(?y)"
    grounded = ground_behavior(entry, {"y": "room2", "x": "dock"})
    assert grounded.provides[0].key == "at(room2)"


def test_on_success_running_is_insufficient() -> None:
    evidence = evaluate_commit(
        behavior_id="A",
        policy=COMMIT_ON_SUCCESS,
        events=[(0, "RUNNING")],
        commits=[],
    )
    assert evidence.checkable is False
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[add_effect("q1")],
            effect_commit_policy=COMMIT_ON_SUCCESS,
        )
    )
    smap = {"Root": _fn("Root", "Sequence"), "A": _fn("A")}
    records = [_rec(0, [("A", "Action", "RUNNING")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    gap = next(g for g in analysis.gaps if g.gap_type == "EXPECTED_EFFECT_MISSING")
    assert gap.status == "INSUFFICIENT_EVIDENCE"


def test_on_success_confirms_after_success() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[add_effect("q1")],
            effect_commit_policy=COMMIT_ON_SUCCESS,
        )
    )
    smap = {"Root": _fn("Root", "Sequence"), "A": _fn("A")}
    records = [
        _rec(0, [("A", "Action", "SUCCESS")], {"q1": False}),
        _rec(1, [("A", "Action", "SUCCESS")], {"q1": False}),
    ]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    gap = next(g for g in analysis.gaps if g.gap_type == "EXPECTED_EFFECT_MISSING")
    assert gap.status == "CONFIRMED_OBSERVATION"


def test_on_start_checks_first_tick() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[add_effect("q1")],
            effect_commit_policy=COMMIT_ON_START,
        )
    )
    smap = {"Root": _fn("Root", "Sequence"), "A": _fn("A")}
    records = [_rec(0, [("A", "Action", "RUNNING")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    gap = next(g for g in analysis.gaps if g.gap_type == "EXPECTED_EFFECT_MISSING")
    assert gap.status == "CONFIRMED_OBSERVATION"


def test_during_execution_without_event_is_insufficient() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[add_effect("q1")],
            effect_commit_policy=COMMIT_DURING_EXECUTION,
        )
    )
    smap = {"Root": _fn("Root", "Sequence"), "A": _fn("A")}
    records = [_rec(0, [("A", "Action", "RUNNING")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    gap = next(g for g in analysis.gaps if g.gap_type == "EXPECTED_EFFECT_MISSING")
    assert gap.status == "INSUFFICIENT_EVIDENCE"


def test_during_execution_with_commit_event_can_confirm() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[add_effect("q1")],
            effect_commit_policy=COMMIT_DURING_EXECUTION,
        )
    )
    smap = {"Root": _fn("Root", "Sequence"), "A": _fn("A")}
    commit = BehaviorEffectCommit(
        "A", 0, policy=COMMIT_DURING_EXECUTION, source="test", commit_observed=True
    )
    records = [_rec(0, [("A", "Action", "RUNNING")], {"q1": False}, commits=[commit])]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    gap = next(g for g in analysis.gaps if g.gap_type == "EXPECTED_EFFECT_MISSING")
    assert gap.status == "CONFIRMED_OBSERVATION"


def test_external_confirmation_without_event_is_insufficient() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[add_effect("q1")],
            effect_commit_policy=COMMIT_EXTERNAL_CONFIRMATION,
        )
    )
    smap = {"Root": _fn("Root", "Sequence"), "A": _fn("A")}
    records = [_rec(0, [("A", "Action", "SUCCESS")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    gap = next(g for g in analysis.gaps if g.gap_type == "EXPECTED_EFFECT_MISSING")
    assert gap.status == "INSUFFICIENT_EVIDENCE"


def test_unknown_policy_never_confirms_from_status_mismatch() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[add_effect("q1")],
            effect_commit_policy=COMMIT_UNKNOWN,
        )
    )
    smap = {"Root": _fn("Root", "Sequence"), "A": _fn("A")}
    records = [_rec(0, [("A", "Action", "SUCCESS")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    gap = next(g for g in analysis.gaps if g.gap_type == "EXPECTED_EFFECT_MISSING")
    assert gap.status == "INSUFFICIENT_EVIDENCE"
    assert gap.is_actual_cause is False


def test_no_catalogue_degrades_to_phase5() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = {"Root": _fn("Root", "Sequence"), "B": _fn("B")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    assert analysis.domain_catalogue_available is False
    assert any(g.gap_type == "UNSATISFIED_REQUIREMENT" for g in analysis.gaps)
    bare = BTRACERunner().run(records, smap, root_node_name="Root")
    assert bare.domain_catalogue_available is False
    assert bare.causal_gap_analysis["analysis_available"] is False


def test_catalogue_does_not_change_hp() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[eq_true("q1")]))
    cat = _assembly_catalogue()
    smap = {
        "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Action", "FAILURE"),
                NodeEvent("Root", "Sequence", "FAILURE"),
            ],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A"], "FAILURE", "A")],
            blackboard_state={"q1": False},
        )
    ]
    without = BTRACERunner().run(records, smap, root_node_name="Root", behavior_contract_provider=provider)
    with_cat = BTRACERunner().run(
        records,
        smap,
        root_node_name="Root",
        behavior_contract_provider=provider,
        domain_catalogue=cat,
    )
    assert [(r.node_name, r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause)
            for r in without.causality_results] == [
        (r.node_name, r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause)
        for r in with_cat.causality_results
    ]
    assert without.explanation.root_cause == with_cat.explanation.root_cause
    assert with_cat.causal_gap_analysis["consumed_by_hp"] is False


def test_capabilities_do_not_claim_world_model_from_catalogue() -> None:
    from btrace.shared.semantic_capabilities import LEVEL_CONTRACT_AWARE, detect_semantic_capabilities

    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[eq_true("q1")]))
    caps = detect_semantic_capabilities(
        structure_map={"A": _fn("A")},
        behavior_contract_provider=provider,
        domain_catalogue=_assembly_catalogue(),
    )
    assert caps["domain_catalogue"] is True
    assert caps["world_model"] is False
    assert caps["level"] == LEVEL_CONTRACT_AWARE


def test_generic_catalogue_works_with_kios_blocked() -> None:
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
from btrace.shared.state_model import add_effect, eq_true
cat = InMemoryDomainBehaviorCatalogue()
cat.add(CatalogueEntry("A", BehaviorContract("A", provides=[add_effect("q1")])))
cat.add(CatalogueEntry("C", BehaviorContract("C", provides=[add_effect("q1")])))
names = {p.behavior for p in cat.find_producers(eq_true("q1"))}
assert names == {"A", "C"}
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
