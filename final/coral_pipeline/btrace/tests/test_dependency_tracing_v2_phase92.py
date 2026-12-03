"""V2 Phase 9.2: replay failure semantics and counterfactual validation integrity."""

from __future__ import annotations

import json

import pytest

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.causal_evidence import (
    EVIDENCE_CONTRACT,
    CausalEvidenceEntry,
    CausalEvidenceLedger,
    CausalEvidenceReconciler,
)
from btrace.shared.counterfactual_escalation import CounterfactualEscalationAnalysis
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.executable_replay import (
    INIT_VERIFIED,
    INT_INSERT_BEHAVIOR,
    INT_REMOVE_EFFECT_FAULT,
    INT_REMOVE_EXECUTION_FAULT,
    OUTCOME_FAILURE,
    OUTCOME_SUCCESS,
    OUTCOME_TIMEOUT,
    VAL_CONFIRMS,
    VAL_CONTRADICTS,
    VAL_EXECUTION_ERROR,
    VAL_INCONCLUSIVE,
    VAL_UNSUPPORTED,
    ExecutableReplayAnalysis,
    ExecutableReplayAnalyzer,
    ExecutableReplayResult,
    InMemoryCounterfactualExecutor,
    ReplayIntervention,
)
from btrace.shared.replay_validation_semantics import (
    AUTHORITY_NEGATIVE,
    AUTHORITY_NONE,
    AUTHORITY_POSITIVE,
    FIDELITY_BROADER,
    FIDELITY_EXACT,
    FINAL_AC2_INCONCLUSIVE,
    FINAL_AC2_MIXED_INCONCLUSIVE,
    SEM_NEGATIVE,
    SEM_POSITIVE,
    SEM_UNAVAILABLE,
    apply_v2_replay_validation_integrity,
    build_replay_contract,
    classify_intervention_fidelity,
    replay_positive_evidence_requires,
)
from btrace.shared.semantic_causality import (
    VAR_BEHAVIOR_EFFECT_REALIZATION,
    VAR_BEHAVIOR_OUTCOME,
    SemanticActualCauseAnalysis,
    SemanticActualCauseResult,
    SemanticCausalVariable,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_EXECUTION,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)
from btrace.shared.state_model import add_effect, eq_true


def _fn(name: str, parent: str = "Root") -> FailureNode:
    return FailureNode(name, -1, "Action", 1, 0, 1, parent, "Sequence", [], [])


def _rec(tick: int, events: list, state: dict) -> TickRecord:
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    cf = [ControlFlowEntry("Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)]
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=cf,
        blackboard_state=dict(state),
    )


def _var(vid: str, vtype: str, subject: str, *, actual=False, effect_key=None) -> SemanticCausalVariable:
    return SemanticCausalVariable(
        variable_id=vid,
        variable_type=vtype,
        subject=subject,
        actual_value=actual,
        counterfactual_value=True if vtype != VAR_BEHAVIOR_EFFECT_REALIZATION else True,
        effect_key=effect_key,
        ac1_supported=True,
    )


def _sem_row(hid: str, hyp_type: str, variables: list) -> SemanticActualCauseResult:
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
        evidence_method=EVIDENCE_CONTRACT,
        counterfactual_result={"counterfactual_validation": "PREVENTS_FAILURE"},
    )


def _ledger(*rows: SemanticActualCauseResult) -> CausalEvidenceLedger:
    return CausalEvidenceReconciler().build([], SemanticActualCauseAnalysis(results=list(rows)))


def _apply_v2(ledger, ac_rows, replay_results):
    replay = ExecutableReplayAnalysis(results=replay_results)
    ac = SemanticActualCauseAnalysis(results=ac_rows)
    hyps = SemanticHypothesisAnalysis(
        hypotheses=[
            SemanticFaultHypothesis(
                hypothesis_id=r.hypothesis_id,
                hypothesis_type=r.hypothesis_type,
            )
            for r in ac_rows
        ]
    )
    return apply_v2_replay_validation_integrity(
        ledger, ac, replay, CounterfactualEscalationAnalysis(), hyps
    )


def _authority(entry: CausalEvidenceEntry) -> str:
    return (entry.metadata or {}).get("v2_replay_validation_integrity", {}).get(
        "executable_validation_authority"
    )


@pytest.fixture(autouse=True)
def _reset_v2_mode(monkeypatch):
    monkeypatch.delenv("BTRACE_DEPENDENCY_TRACING_V2", raising=False)


def test_t1_replay_positive_evidence():
    contract = build_replay_contract(
        replay_validation=VAL_CONFIRMS,
        intervention_applied=True,
        execution_completed=True,
        mission_outcome=OUTCOME_SUCCESS,
        hypothesis_type=HYP_EXECUTION,
        intervention_kind=INT_REMOVE_EXECUTION_FAULT,
    )
    assert contract.semantic_class == SEM_POSITIVE
    assert contract.executable_validation_authority == AUTHORITY_POSITIVE
    assert replay_positive_evidence_requires(
        intervention_applied=True,
        execution_completed=True,
        mission_observed=True,
        validation_semantics=VAL_CONFIRMS,
    )


def test_t2_replay_contradiction():
    contract = build_replay_contract(
        replay_validation=VAL_CONTRADICTS,
        intervention_applied=True,
        execution_completed=True,
        mission_outcome=OUTCOME_FAILURE,
        hypothesis_type=HYP_EXECUTION,
        intervention_kind=INT_REMOVE_EXECUTION_FAULT,
    )
    assert contract.semantic_class == SEM_NEGATIVE
    assert contract.executable_validation_authority == AUTHORITY_NEGATIVE


def test_t3_execution_error_not_confirm_or_contradict():
    contract = build_replay_contract(
        replay_validation=VAL_EXECUTION_ERROR,
        intervention_applied=False,
        execution_completed=False,
        mission_outcome=None,
        limitations=["runtime_error:RuntimeError:boom"],
    )
    assert contract.semantic_class == SEM_UNAVAILABLE
    assert contract.executable_validation_authority == AUTHORITY_NONE
    assert not replay_positive_evidence_requires(
        intervention_applied=False,
        execution_completed=False,
        mission_observed=False,
        validation_semantics=VAL_EXECUTION_ERROR,
    )


def test_t4_timeout_unavailable():
    contract = build_replay_contract(
        replay_validation=VAL_INCONCLUSIVE,
        intervention_applied=True,
        execution_completed=True,
        mission_outcome=OUTCOME_TIMEOUT,
        limitations=["timeout"],
    )
    assert contract.semantic_class == SEM_UNAVAILABLE
    assert contract.executable_validation_authority == AUTHORITY_NONE


def test_t5_unsupported_intervention_unavailable():
    contract = build_replay_contract(
        replay_validation=VAL_UNSUPPORTED,
        intervention_applied=False,
        execution_completed=False,
        mission_outcome=None,
    )
    assert contract.semantic_class == SEM_UNAVAILABLE
    assert contract.executable_validation_authority == AUTHORITY_NONE


def test_t6_error_candidate_vs_confirmed_candidate_authority():
    exec_var = _var("Outcome(B)", VAR_BEHAVIOR_OUTCOME, "B", actual=False)
    pres_var = _var("Present(B)", "BEHAVIOR_PRESENCE", "B", actual=False)
    row_err = _sem_row("H1", HYP_EXECUTION, [exec_var])
    row_ok = _sem_row("H2", "MISSING_BEHAVIOR_CANDIDATE", [pres_var])
    ledger = _ledger(row_err, row_ok)
    ledger.entries[0].cause_id = "cause:H1"
    ledger.entries[1].cause_id = "cause:H2"
    ledger.entries[0].hypothesis_id = "H1"
    ledger.entries[1].hypothesis_id = "H2"
    ledger.entries[0].metadata = {"hypothesis_type": HYP_EXECUTION}
    ledger.entries[1].metadata = {"hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE"}

    replay_results = [
        ExecutableReplayResult(
            cause_id="cause:H1",
            replay_validation=VAL_EXECUTION_ERROR,
            replay_started=True,
            limitations=["execution_error"],
            metadata={"hypothesis_type": HYP_EXECUTION, "intervention_kind": INT_REMOVE_EXECUTION_FAULT},
        ),
        ExecutableReplayResult(
            cause_id="cause:H2",
            replay_validation=VAL_CONFIRMS,
            intervention_applied=True,
            replay_completed=True,
            mission_outcome=OUTCOME_SUCCESS,
            metadata={"hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE", "intervention_kind": INT_INSERT_BEHAVIOR},
        ),
    ]
    _apply_v2(ledger, [row_err, row_ok], replay_results)
    err_entry = next(e for e in ledger.entries if e.hypothesis_id == "H1")
    ok_entry = next(e for e in ledger.entries if e.hypothesis_id == "H2")
    assert _authority(err_entry) == AUTHORITY_NONE
    assert _authority(ok_entry) == AUTHORITY_POSITIVE
    assert err_entry.actual_cause is True
    assert ok_entry.actual_cause is True


def test_t7_two_confirmed_candidates_both_positive():
    v1 = _var("Outcome(B)", VAR_BEHAVIOR_OUTCOME, "B")
    v2 = _var("Outcome(C)", VAR_BEHAVIOR_OUTCOME, "C")
    r1 = _sem_row("H1", HYP_EXECUTION, [v1])
    r2 = _sem_row("H2", HYP_EXECUTION, [v2])
    ledger = _ledger(r1, r2)
    for i, hid in enumerate(("H1", "H2"), start=1):
        ledger.entries[i - 1].cause_id = f"cause:{hid}"
        ledger.entries[i - 1].hypothesis_id = hid
    replay_results = [
        ExecutableReplayResult(
            cause_id=f"cause:{hid}",
            replay_validation=VAL_CONFIRMS,
            intervention_applied=True,
            replay_completed=True,
            mission_outcome=OUTCOME_SUCCESS,
            metadata={"hypothesis_type": HYP_EXECUTION, "intervention_kind": INT_REMOVE_EXECUTION_FAULT},
        )
        for hid in ("H1", "H2")
    ]
    _apply_v2(ledger, [r1, r2], replay_results)
    assert all(_authority(e) == AUTHORITY_POSITIVE for e in ledger.entries)


def test_t8_execution_effect_independence_fidelity():
    exec_fidelity = classify_intervention_fidelity(
        hypothesis_type=HYP_EXECUTION,
        intervention_kind=INT_REMOVE_EXECUTION_FAULT,
    )
    effect_via_exec = classify_intervention_fidelity(
        hypothesis_type=HYP_EFFECT,
        intervention_kind=INT_REMOVE_EXECUTION_FAULT,
        causal_variables=[{"variable_type": VAR_BEHAVIOR_EFFECT_REALIZATION, "subject": "B", "effect_key": "X"}],
    )
    effect_exact = classify_intervention_fidelity(
        hypothesis_type=HYP_EFFECT,
        intervention_kind=INT_REMOVE_EFFECT_FAULT,
    )
    assert exec_fidelity == FIDELITY_EXACT
    assert effect_via_exec == FIDELITY_BROADER
    assert effect_exact == FIDELITY_EXACT

    broader_contract = build_replay_contract(
        replay_validation=VAL_CONFIRMS,
        intervention_applied=True,
        execution_completed=True,
        mission_outcome=OUTCOME_SUCCESS,
        hypothesis_type=HYP_EFFECT,
        intervention_kind=INT_REMOVE_EXECUTION_FAULT,
    )
    assert broader_contract.semantic_class == SEM_UNAVAILABLE
    assert broader_contract.executable_validation_authority == AUTHORITY_NONE


def test_t9_broader_intervention_cannot_exact_confirm():
    contract = build_replay_contract(
        replay_validation=VAL_CONFIRMS,
        intervention_applied=True,
        execution_completed=True,
        mission_outcome=OUTCOME_SUCCESS,
        hypothesis_type=HYP_EFFECT,
        intervention_kind=INT_REMOVE_EXECUTION_FAULT,
        causal_variables=[
            {"variable_type": VAR_BEHAVIOR_EFFECT_REALIZATION, "subject": "B", "effect_key": "X"}
        ],
    )
    assert contract.executable_validation_authority == AUTHORITY_NONE


def test_symbolic_ac2_preserved_when_replay_errors():
    row = _sem_row("H1", HYP_EXECUTION, [_var("Outcome(B)", VAR_BEHAVIOR_OUTCOME, "B")])
    ledger = _ledger(row)
    ledger.entries[0].cause_id = "cause:H1"
    ledger.entries[0].hypothesis_id = "H1"
    replay_results = [
        ExecutableReplayResult(
            cause_id="cause:H1",
            replay_validation=VAL_EXECUTION_ERROR,
            replay_started=True,
            limitations=["forced"],
            metadata={"hypothesis_type": HYP_EXECUTION},
        )
    ]
    ac = SemanticActualCauseAnalysis(results=[row])
    _apply_v2(ledger, [row], replay_results)
    integrity = (row.counterfactual_result or {}).get("v2_replay_validation_integrity") or {}
    assert integrity.get("symbolic_ac2_passed") is True
    assert integrity.get("final_ac2_result") == FINAL_AC2_MIXED_INCONCLUSIVE
    assert integrity.get("executable_validation_authority") == AUTHORITY_NONE


def test_inmemory_executor_integration_positive():
    var = _var("Outcome(B)", VAR_BEHAVIOR_OUTCOME, "B")
    row = _sem_row("H1", HYP_EXECUTION, [var])
    ledger = _ledger(row)
    ledger.entries[0].needs_stronger_validation = True
    executor = InMemoryCounterfactualExecutor(
        outcomes_by_kind={INT_REMOVE_EXECUTION_FAULT: OUTCOME_SUCCESS},
        initial_equivalence=INIT_VERIFIED,
    )
    ExecutableReplayAnalyzer(
        executor,
        original_mission_outcome=OUTCOME_FAILURE,
        initial_state={"X": False},
    ).analyze(ledger)
    assert ledger.entries[0].replay_validation == VAL_CONFIRMS


def test_inmemory_executor_force_error():
    var = _var("Outcome(B)", VAR_BEHAVIOR_OUTCOME, "B")
    row = _sem_row("H1", HYP_EXECUTION, [var])
    ledger = _ledger(row)
    ledger.entries[0].needs_stronger_validation = True
    executor = InMemoryCounterfactualExecutor(force_error=True)
    ExecutableReplayAnalyzer(
        executor,
        original_mission_outcome=OUTCOME_FAILURE,
        initial_state={"X": False},
    ).analyze(ledger)
    assert ledger.entries[0].replay_validation == VAL_EXECUTION_ERROR


def test_off_byte_parity_without_v2_metadata():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "A": _fn("A"), "B": _fn("B")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    a = BTRACERunner(behavior_contract_provider=provider).run(records, smap, root_node_name="B")
    b = BTRACERunner(behavior_contract_provider=provider).run(records, smap, root_node_name="B")
    assert json.dumps(a.semantic_hypotheses, sort_keys=True) == json.dumps(
        b.semantic_hypotheses, sort_keys=True
    )
    assert "v2_replay_validation_integrity" not in json.dumps(a.causal_evidence_ledger)


def test_v2_active_stamps_replay_integrity(monkeypatch):
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "A": _fn("A"), "B": _fn("B")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    monkeypatch.setenv("BTRACE_DEPENDENCY_TRACING_V2", "ACTIVE")
    result = BTRACERunner(behavior_contract_provider=provider).run(records, smap, root_node_name="B")
    ledger_json = json.dumps(result.causal_evidence_ledger)
    assert "v2_replay_validation_stamped" in ledger_json or "v2_replay_validation_integrity" in ledger_json
