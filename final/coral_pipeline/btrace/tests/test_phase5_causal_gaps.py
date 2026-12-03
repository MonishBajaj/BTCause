"""Phase 5: observational causal-gap analysis (generic, no KIOS)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.causal_gap import (
    GAP_EXPECTED_EFFECT_MISSING,
    GAP_MISSING_OBSERVATION,
    GAP_PRODUCER_NOT_EXECUTED,
    GAP_UNESTABLISHED_REQUIRED_STATE,
    GAP_UNSATISFIED_REQUIREMENT,
    REASON_NO_CONTRACT_PROVIDER,
    CausalGapAnalysis,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.state_model import VARIABLE_ENVIRONMENTAL, add_effect, delete_effect, eq_true

_CORAL = Path(__file__).resolve().parents[2]


def _fn(name: str, node_type: str = "Action") -> FailureNode:
    parent = "Root" if name != "Root" else None
    return FailureNode(
        name, -1, node_type, 0 if parent is None else 1, 0, 1, parent, "Sequence", [], []
    )


def _rec(tick: int, events: list, state: dict) -> TickRecord:
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=[
            ControlFlowEntry("Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)
        ],
        blackboard_state=dict(state),
    )


def _types(*names: str):
    smap = {"Root": _fn("Root", "Sequence")}
    for name in names:
        if name != "Root":
            smap[name] = _fn(name)
    return smap


def test_no_provider_skips_analysis() -> None:
    smap = _types("B")
    records = [_rec(0, [("B", "Action", "FAILURE")], {})]
    result = CausalGapAnalyzer(smap, records, contract_provider=None).analyze()
    assert result.analysis_available is False
    assert result.reason == REASON_NO_CONTRACT_PROVIDER
    bare = BTRACERunner().run(records, smap, root_node_name="Root")
    assert bare.causal_gap_analysis["analysis_available"] is False


def test_a_satisfied_chain_has_no_requirement_or_effect_gap() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("q1")], writes=["q1"]))
    provider.add(BehaviorContract("B", requires=[eq_true("q1")], provides=[add_effect("q2")]))
    smap = _types("A", "B")
    records = [
        _rec(0, [("A", "Action", "SUCCESS")], {"q1": True}),
        _rec(1, [("B", "Action", "SUCCESS")], {"q1": True, "q2": True}),
    ]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    types = {g.gap_type for g in analysis.gaps}
    assert GAP_UNSATISFIED_REQUIREMENT not in types
    assert GAP_EXPECTED_EFFECT_MISSING not in types
    assert GAP_MISSING_OBSERVATION not in types
    assert analysis.metrics["requirements_unsatisfied"] == 0
    assert analysis.metrics["effects_missing"] == 0


def test_b_unsatisfied_requirement() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = _types("B")
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    types = [g.gap_type for g in analysis.gaps]
    assert GAP_UNSATISFIED_REQUIREMENT in types
    gap = next(g for g in analysis.gaps if g.gap_type == GAP_UNSATISFIED_REQUIREMENT)
    assert gap.consumer_behavior == "B"
    assert gap.observed is False
    assert gap.is_actual_cause is False
    assert gap.actual_cause == "UNTESTED"


def test_c_missing_observation_not_unsatisfied() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = _types("B")
    records = [_rec(0, [("B", "Action", "FAILURE")], {})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    types = [g.gap_type for g in analysis.gaps]
    assert GAP_MISSING_OBSERVATION in types
    assert GAP_UNSATISFIED_REQUIREMENT not in types


def test_d_expected_effect_missing() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", provides=[add_effect("q1")]))
    smap = _types("A")
    records = [
        _rec(0, [("A", "Action", "SUCCESS")], {"q1": False}),
        _rec(1, [("A", "Action", "SUCCESS")], {"q1": False}),
    ]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    assert any(g.gap_type == GAP_EXPECTED_EFFECT_MISSING for g in analysis.gaps)
    gap = next(g for g in analysis.gaps if g.gap_type == GAP_EXPECTED_EFFECT_MISSING)
    assert gap.producer_behavior == "A"
    assert gap.is_actual_cause is False


def test_e_valid_negative_effect_no_effect_gap() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", provides=[delete_effect("q1")]))
    smap = _types("A")
    records = [
        _rec(0, [("A", "Action", "RUNNING")], {"q1": True}),
        _rec(1, [("A", "Action", "SUCCESS")], {"q1": False}),
    ]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    assert not any(g.gap_type == GAP_EXPECTED_EFFECT_MISSING for g in analysis.gaps)


def test_f_producer_not_executed_not_missing_behavior() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", provides=[add_effect("q1")]))
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = _types("A", "B")
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    types = {g.gap_type for g in analysis.gaps}
    assert GAP_UNSATISFIED_REQUIREMENT in types
    assert GAP_PRODUCER_NOT_EXECUTED in types
    assert "MISSING_BEHAVIOR" not in types
    prod = next(g for g in analysis.gaps if g.gap_type == GAP_PRODUCER_NOT_EXECUTED)
    assert prod.producer_behavior == "A"


def test_g_environmental_skips_producer_search() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = _types("B")
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": False})]
    analysis = CausalGapAnalyzer(
        smap,
        records,
        contract_provider=provider,
        variable_types={"q1": VARIABLE_ENVIRONMENTAL},
    ).analyze()
    types = {g.gap_type for g in analysis.gaps}
    assert GAP_UNSATISFIED_REQUIREMENT in types
    gap = next(g for g in analysis.gaps if g.gap_type == GAP_UNSATISFIED_REQUIREMENT)
    assert gap.state_role == VARIABLE_ENVIRONMENTAL
    assert GAP_PRODUCER_NOT_EXECUTED not in types
    assert GAP_UNESTABLISHED_REQUIRED_STATE not in types


def test_h_unestablished_incomplete_not_missing_behavior() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = _types("B")
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    types = {g.gap_type for g in analysis.gaps}
    assert GAP_UNESTABLISHED_REQUIRED_STATE in types
    gap = next(g for g in analysis.gaps if g.gap_type == GAP_UNESTABLISHED_REQUIRED_STATE)
    assert gap.evidence["producer_knowledge"] == "INCOMPLETE"
    assert "MISSING_BEHAVIOR" not in types


def test_off_tree_catalogue_is_candidate_not_missing_behavior() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    provider.add_catalogue(BehaviorContract("A", provides=[add_effect("q1")]))
    smap = _types("B")
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    types = {g.gap_type for g in analysis.gaps}
    assert GAP_UNESTABLISHED_REQUIRED_STATE in types
    assert GAP_PRODUCER_NOT_EXECUTED not in types
    unest = next(g for g in analysis.gaps if g.gap_type == GAP_UNESTABLISHED_REQUIRED_STATE)
    assert "A" in unest.producer_candidates
    assert "MISSING_BEHAVIOR" not in types


def test_partial_coverage_skips_uncontracted_leaves() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = _types("A", "B")
    records = [_rec(0, [("A", "Action", "FAILURE"), ("B", "Action", "FAILURE")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    assert "A" in analysis.coverage["unanalyzable_behaviors"]
    assert "B" in analysis.coverage["analyzable_behaviors"]


def test_gap_json_roundtrip_and_never_actual_cause() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = _types("B")
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": False})]
    analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    blob = json.dumps(analysis.to_dict())
    restored = CausalGapAnalysis.from_dict(json.loads(blob))
    assert restored.gaps[0].is_actual_cause is False
    assert restored.consumed_by_hp is False


def test_hp_unchanged_when_gaps_present() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[eq_true("q1")]))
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
    bare = BTRACERunner().run(records, smap, root_node_name="Root")
    with_p = BTRACERunner().run(
        records, smap, root_node_name="Root", behavior_contract_provider=provider
    )
    assert [(r.node_name, r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause)
            for r in bare.causality_results] == [
        (r.node_name, r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause)
        for r in with_p.causality_results
    ]
    assert bare.explanation.root_cause == with_p.explanation.root_cause
    assert with_p.causal_gap_analysis["consumed_by_hp"] is False
    assert with_p.causal_gap_analysis["analysis_available"] is True


def test_analyzer_runs_with_kios_blocked() -> None:
    script = r"""
import sys
class _BlockKios:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _BlockKios())
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.state_model import eq_true
provider = InMemoryBehaviorContractProvider()
provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
smap = {
    "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
    "B": FailureNode("B", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
}
records = [TickRecord(
    tick=0,
    node_events=[NodeEvent("B", "Action", "FAILURE")],
    control_flow=[ControlFlowEntry("Root", "Sequence", ["B"], "FAILURE", "B")],
    blackboard_state={"q1": False},
)]
analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
assert analysis.analysis_available is True
assert any(g.gap_type == "UNSATISFIED_REQUIREMENT" for g in analysis.gaps)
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
