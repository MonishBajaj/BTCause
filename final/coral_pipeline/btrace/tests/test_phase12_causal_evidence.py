"""Phase 12: causal evidence ledger (generic, no KIOS)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any, List, Optional

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.causal_evidence import (
    EXPLANANDUM_EXCLUDED,
    POS_INTERMEDIATE,
    POS_PROXIMATE,
    POS_UPSTREAM,
    REC_CONFLICT,
    REC_EQUIVALENT,
    REC_SEMANTIC_ONLY,
    ROLE_EFFECT,
    ROLE_MECHANISM,
    ROLE_OUTCOME,
    ROLE_PARAMETER,
    ROLE_STATE,
    ROLE_STRUCTURE,
    SOURCE_LEGACY,
    SOURCE_SEMANTIC,
    CausalEvidenceReconciler,
)
from btrace.shared.counterfactual_state import METHOD_STRUCTURAL
from btrace.shared.data_types import CausalityResult, ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.semantic_causality import (
    EVIDENCE_CONTRACT,
    EVIDENCE_STRUCTURAL,
    VAR_BEHAVIOR_EFFECT_REALIZATION,
    VAR_BEHAVIOR_OUTCOME,
    VAR_BEHAVIOR_PARAMETER,
    VAR_BEHAVIOR_PRESENCE,
    VAR_STATE_VALUE,
    SemanticActualCauseAnalysis,
    SemanticActualCauseResult,
    SemanticCausalVariable,
)
from btrace.shared.semantic_fault import (
    HYP_EXECUTION,
    HYP_MISSING,
    HYP_STATE,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)
from btrace.shared.state_model import ROLE_OUTCOME as META_OUTCOME
from btrace.shared.state_model import StatePredicate, eq_true

_CORAL = Path(__file__).resolve().parents[2]


def _fn(name: str, node_type: str = "Action", parent: Optional[str] = "Root") -> FailureNode:
    return FailureNode(name, -1, node_type, 0 if parent is None else 1, 0, 1, parent, "Sequence", [], [])


def _legacy(
    name: str,
    *,
    actual: bool = True,
    ac1: bool = True,
    ac2: bool = True,
    method: str = METHOD_STRUCTURAL,
) -> CausalityResult:
    return CausalityResult(
        node_name=name,
        tick=0,
        is_actual_cause=actual,
        responsibility=1.0 if actual else 0.0,
        contingency_set=[],
        ac1_passed=ac1,
        ac2_passed=ac2,
        ac3_passed=True,
        intervention_result="mission_success" if actual else "no_effect",
        counterfactual_method=method,
        observed_status="FAILURE",
        intervened_status="SUCCESS",
    )


def _var(vid: str, vtype: str, subject: str, actual: Any = False) -> SemanticCausalVariable:
    return SemanticCausalVariable(
        variable_id=vid,
        variable_type=vtype,
        subject=subject,
        actual_value=actual,
        counterfactual_value=True,
        ac1_supported=True,
    )


def _sem(
    hid: str,
    variables: list,
    *,
    hyp_type: str = HYP_EXECUTION,
    evidence: str = EVIDENCE_STRUCTURAL,
    ancestry: Optional[list] = None,
    assumptions: Optional[list] = None,
) -> SemanticActualCauseResult:
    return SemanticActualCauseResult(
        hypothesis_id=hid,
        hypothesis_type=hyp_type,
        causal_variables=variables,
        ac1_passed=True,
        ac2_passed=True,
        ac3_passed=True,
        is_actual_cause=True,
        causal_status="ACTUAL_CAUSE",
        minimal_cause_set=[v.variable_id for v in variables],
        minimal_cause_sets=[[v.variable_id for v in variables]],
        evidence_method=evidence,
        assumptions=list(assumptions or []),
        ancestry=list(ancestry or []),
        eligibility="eligible",
    )


def test_outcome_explanandum_excluded() -> None:
    goal = BehaviorContract(
        "GoalCheck",
        requires=[StatePredicate(key="mission_goal", value=True, metadata={"semantic_role": META_OUTCOME})],
        metadata={"semantic_role": META_OUTCOME},
    )
    smap = {"GoalCheck": _fn("GoalCheck", "Condition", None)}
    ledger = CausalEvidenceReconciler(structure_map=smap, contracts=[goal]).build(
        [_legacy("GoalCheck")],
        SemanticActualCauseAnalysis(),
    )
    entry = next(e for e in ledger.entries if e.cause_id == "legacy:GoalCheck")
    assert entry.actual_cause is True
    assert entry.semantic_role == ROLE_OUTCOME
    assert entry.admissibility == EXPLANANDUM_EXCLUDED
    assert entry.cause_id in ledger.explanandum_excluded_actual_causes
    assert entry.cause_id not in ledger.admissible_actual_causes


def test_upstream_intermediate_retained() -> None:
    hyps = SemanticHypothesisAnalysis(
        hypotheses=[
            SemanticFaultHypothesis("Hpres", HYP_MISSING, subject="A", related_behavior="A", related_requirement="q"),
            SemanticFaultHypothesis("Hstate", HYP_STATE, subject="q", related_requirement="q"),
        ]
    )
    sem = SemanticActualCauseAnalysis(
        results=[
            _sem("Hpres", [_var("Present(A)", VAR_BEHAVIOR_PRESENCE, "A")], hyp_type=HYP_MISSING),
            _sem(
                "Hstate",
                [_var("State(q)", VAR_STATE_VALUE, "q")],
                hyp_type=HYP_STATE,
                ancestry=[{"from_hypothesis": "Hpres", "to_hypothesis": "Hstate", "relation": "produces_state"}],
            ),
        ]
    )
    ledger = CausalEvidenceReconciler(hypotheses=hyps).build([], sem)
    pres = next(e for e in ledger.entries if e.cause_id == "semantic:Hpres")
    state = next(e for e in ledger.entries if e.cause_id == "semantic:Hstate")
    assert pres.semantic_role == ROLE_STRUCTURE
    assert pres.causal_position == POS_UPSTREAM
    assert state.semantic_role == ROLE_STATE
    assert state.causal_position == POS_INTERMEDIATE
    assert pres.cause_id in ledger.admissible_actual_causes
    assert state.cause_id in ledger.admissible_actual_causes
    assert "semantic:Hpres" in state.ancestry


def test_proximate_execution_fault() -> None:
    sem = SemanticActualCauseAnalysis(
        results=[_sem("Hc", [_var("BehaviorOutcome(C)", VAR_BEHAVIOR_OUTCOME, "C", "FAILURE")])]
    )
    ledger = CausalEvidenceReconciler().build([], sem)
    entry = ledger.entries[0]
    assert entry.semantic_role == ROLE_MECHANISM
    assert entry.causal_position == POS_PROXIMATE
    assert entry.cause_id in ledger.proximate_actual_causes


def test_multiple_independent_roots() -> None:
    sem = SemanticActualCauseAnalysis(
        results=[
            _sem("Ha", [_var("Present(A)", VAR_BEHAVIOR_PRESENCE, "A")], hyp_type=HYP_MISSING),
            _sem("Hb", [_var("Present(B)", VAR_BEHAVIOR_PRESENCE, "B")], hyp_type=HYP_MISSING),
        ]
    )
    ledger = CausalEvidenceReconciler().build([], sem)
    ups = [e for e in ledger.entries if e.causal_position == POS_UPSTREAM]
    assert len(ups) == 2
    assert set(ledger.admissible_actual_causes) == {"semantic:Ha", "semantic:Hb"}


def test_conjunctive_minimal_set_not_flattened() -> None:
    vars_ = [
        _var("State(q1)", VAR_STATE_VALUE, "q1"),
        _var("State(q2)", VAR_STATE_VALUE, "q2"),
    ]
    sem = SemanticActualCauseAnalysis(results=[_sem("Hab", vars_, hyp_type="CONJUNCTIVE")])
    ledger = CausalEvidenceReconciler().build([], sem)
    entry = ledger.entries[0]
    assert entry.minimal_set_id == "minset:Hab"
    assert len(entry.causal_variables) == 2
    assert ledger.minimal_sets
    assert ledger.minimal_sets[0]["grouped"] is True


def test_legacy_semantic_equivalence() -> None:
    smap = {"B": _fn("B")}
    sem = SemanticActualCauseAnalysis(
        results=[_sem("H1", [_var("BehaviorOutcome(B)", VAR_BEHAVIOR_OUTCOME, "B", "FAILURE")])]
    )
    ledger = CausalEvidenceReconciler(structure_map=smap).build([_legacy("B")], sem)
    legacy = next(e for e in ledger.entries if e.source == SOURCE_LEGACY)
    semantic = next(e for e in ledger.entries if e.source == SOURCE_SEMANTIC)
    assert legacy.same_underlying_event is True
    assert semantic.same_underlying_event is True
    assert legacy.group_id == semantic.group_id
    assert any(r.status == REC_EQUIVALENT for r in ledger.reconciliation)


def test_disagreement_is_conflict() -> None:
    smap = {"B": _fn("B")}
    sem = SemanticActualCauseAnalysis(
        results=[
            _sem(
                "H1",
                [_var("BehaviorOutcome(B)", VAR_BEHAVIOR_OUTCOME, "B", "FAILURE")],
                evidence=EVIDENCE_CONTRACT,
                assumptions=["SUCCESSFUL_CONTRACT_EXECUTION"],
            )
        ]
    )
    ledger = CausalEvidenceReconciler(structure_map=smap).build([_legacy("B", actual=False, ac2=False)], sem)
    assert any(r.status == REC_CONFLICT for r in ledger.reconciliation)
    semantic = next(e for e in ledger.entries if e.source == SOURCE_SEMANTIC)
    assert semantic.needs_stronger_validation is True
    assert semantic.cause_id in ledger.needs_stronger_validation


def test_missing_behavior_is_semantic_only() -> None:
    sem = SemanticActualCauseAnalysis(
        results=[_sem("Hmiss", [_var("Present(A)", VAR_BEHAVIOR_PRESENCE, "A")], hyp_type=HYP_MISSING)]
    )
    ledger = CausalEvidenceReconciler().build([], sem)
    assert any(r.status == REC_SEMANTIC_ONLY for r in ledger.reconciliation)
    entry = ledger.entries[0]
    assert entry.semantic_role == ROLE_STRUCTURE
    assert entry.causal_position == POS_UPSTREAM


def test_effect_role_is_not_state() -> None:
    sem = SemanticActualCauseAnalysis(
        results=[
            _sem(
                "He",
                [_var("EffectRealized(B,e)", VAR_BEHAVIOR_EFFECT_REALIZATION, "B")],
                hyp_type="BEHAVIOR_EFFECT_FAILURE",
            )
        ]
    )
    ledger = CausalEvidenceReconciler().build([], sem)
    assert ledger.entries[0].semantic_role == ROLE_EFFECT


def test_parameter_role() -> None:
    var = _var("Parameter(B,p)", VAR_BEHAVIOR_PARAMETER, "B")
    var.parameter_name = "p"
    sem = SemanticActualCauseAnalysis(
        results=[_sem("Hp", [var], hyp_type="PARAMETER_GROUNDING_MISMATCH")]
    )
    ledger = CausalEvidenceReconciler().build([], sem)
    assert ledger.entries[0].semantic_role == ROLE_PARAMETER


def test_hp_and_root_cause_unchanged() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[eq_true("q1")], metadata={"semantic_role": "MECHANISM"}))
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
    with_led = BTRACERunner().run(records, smap, root_node_name="Root", behavior_contract_provider=provider)
    assert [(r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in without.causality_results] == [
        (r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in with_led.causality_results
    ]
    assert without.explanation.root_cause == with_led.explanation.root_cause
    ledger = with_led.causal_evidence_ledger or {}
    assert ledger.get("consumed_by_root_selection") is False
    causes = with_led.semantic_actual_causes or {}
    assert causes.get("consumed_by_hp") is False


def test_reconciler_runs_with_kios_blocked() -> None:
    script = r"""
import sys
class _BlockKios:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _BlockKios())
from btrace.shared.causal_evidence import CausalEvidenceReconciler, EXPLANANDUM_EXCLUDED
from btrace.shared.data_types import CausalityResult, FailureNode
from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.state_model import ROLE_OUTCOME, StatePredicate
from btrace.shared.semantic_causality import SemanticActualCauseAnalysis
goal = BehaviorContract("G", requires=[StatePredicate("g", True, metadata={"semantic_role": ROLE_OUTCOME})], metadata={"semantic_role": ROLE_OUTCOME})
row = CausalityResult("G", 0, True, 1.0, [], True, True, True, "mission_success")
ledger = CausalEvidenceReconciler(structure_map={"G": FailureNode("G", -1, "Condition", 0, 0, 1, None, None, [], [])}, contracts=[goal]).build([row], SemanticActualCauseAnalysis())
assert ledger.entries[0].admissibility == EXPLANANDUM_EXCLUDED
print("OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_CORAL)
    proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env=env, check=False)
    assert proc.returncode == 0, proc.stderr
    assert "OK" in proc.stdout
