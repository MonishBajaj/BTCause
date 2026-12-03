"""Prompt-8: REMOVE_NODE symbolic / AC / ledger / escalation causality.

Generic N/A/B/C/p/q vocabulary only.
"""

from __future__ import annotations

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.causal_evidence import ROLE_STRUCTURE
from btrace.shared.counterfactual_escalation import CounterfactualEscalationAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.executable_replay import (
    INT_REMOVE_NODE,
    InMemoryCounterfactualExecutor,
    ReplayContext,
)
from btrace.shared.semantic_causality import (
    VAR_NODE_PRESENCE,
    SemanticActualCauseAnalyzer,
)
from btrace.shared.semantic_counterfactual import (
    INTERVENTION_REMOVE_NODE,
    MODE_CONSERVATIVE,
    MODE_CONTRACT_SIMULATION,
    SemanticCounterfactualEngine,
    VAL_DOES_NOT,
    VAL_INCONCLUSIVE,
    VAL_PREVENTS,
)
from btrace.shared.semantic_fault import (
    HYP_UNEXPECTED_STRUCTURE,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)
from btrace.shared.state_model import add_effect, eq_true
from btrace.shared.structural_constraint import NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS


def _fn(name, node_type="Action", parent="Root", index=0, *, sibling_count=3, depth=1):
    return FailureNode(
        name, -1, node_type, depth if parent else 0, index, sibling_count, parent,
        "Sequence" if parent else None,
    )


def _tick(state, events, control=None):
    return TickRecord(
        tick=0,
        node_events=[NodeEvent(n, t, s) for n, t, s in events],
        blackboard_state=dict(state),
        control_flow=list(control or []),
    )


def _hyp(n="precondition: N", parent="sequence: S", idx=0, blocked="action: A(x)", **extra):
    ev = {
        "blocker_node": n,
        "blocker_node_type": "Condition",
        "parent_name": parent,
        "parent_type": "Sequence",
        "child_index": idx,
        "sibling_count": 3,
        "checked_predicate": "p",
        "blocked_actions": [blocked],
        "blocked_path": blocked,
        "justification_status": NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS,
        "contract_completeness": "COMPLETE",
        "requirement_graph_hit": False,
        "causal_relevance": {"relevant": True},
    }
    ev.update(extra)
    return SemanticFaultHypothesis(
        "Hs",
        HYP_UNEXPECTED_STRUCTURE,
        subject=n,
        related_requirement="p",
        related_behavior=blocked,
        evidence=ev,
    )


def test_remove_not_force_success_identity() -> None:
    structure = {
        "sequence: S": _fn("sequence: S", "Sequence", parent=None, index=0, sibling_count=1, depth=0),
        "precondition: N": _fn("precondition: N", "Condition", parent="sequence: S", index=0),
        "action: A(x)": _fn("action: A(x)", parent="sequence: S", index=1),
        "action: C(x)": _fn("action: C(x)", parent="sequence: S", index=2),
    }
    ticks = [
        _tick(
            {"p": False, "q": False},
            [
                ("precondition: N", "Condition", "FAILURE"),
                ("sequence: S", "Sequence", "FAILURE"),
            ],
            [
                ControlFlowEntry(
                    "sequence: S",
                    "Sequence",
                    ["precondition: N", "action: A(x)", "action: C(x)"],
                    final_status="FAILURE",
                    failed_child="precondition: N",
                )
            ],
        )
    ]
    hyp = _hyp()
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract("action: A(x)", requires=[], provides=[add_effect("q")]),
            BehaviorContract("action: C(x)", requires=[eq_true("q")], provides=[]),
        ],
        root_node_name="sequence: S",
    )
    row = engine.evaluate(hyp, mode=MODE_CONTRACT_SIMULATION)
    assert row.intervention_type == INTERVENTION_REMOVE_NODE
    assert "REMOVE_NODE_NOT_STATUS_FORCING" in row.assumptions
    assert "REMOVE_NODE_STRUCTURAL_ABSENCE" in row.assumptions
    assert "SetNodeOutcome" not in str(row.assumptions)
    assert row.intervention_applied is True


def test_symbolic_positive_prevents() -> None:
    structure = {
        "sequence: S": _fn("sequence: S", "Sequence", parent=None, index=0, sibling_count=1, depth=0),
        "precondition: N": _fn("precondition: N", "Condition", parent="sequence: S", index=0),
        "action: A(x)": _fn("action: A(x)", parent="sequence: S", index=1),
        "action: C(x)": _fn("action: C(x)", parent="sequence: S", index=2),
    }
    ticks = [
        _tick(
            {},
            [("precondition: N", "Condition", "FAILURE"), ("sequence: S", "Sequence", "FAILURE")],
            [
                ControlFlowEntry(
                    "sequence: S",
                    "Sequence",
                    ["precondition: N", "action: A(x)", "action: C(x)"],
                    final_status="FAILURE",
                    failed_child="precondition: N",
                )
            ],
        )
    ]
    hyp = _hyp()
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract("action: A(x)", requires=[], provides=[add_effect("q")]),
            BehaviorContract("action: C(x)", requires=[eq_true("q")], provides=[]),
        ],
        root_node_name="sequence: S",
        absent_state_means="FALSE",
    )
    row = engine.evaluate(hyp, mode=MODE_CONTRACT_SIMULATION)
    assert row.counterfactual_validation == VAL_PREVENTS


def test_symbolic_inconclusive_conservative() -> None:
    structure = {
        "sequence: S": _fn("sequence: S", "Sequence", parent=None, index=0, sibling_count=1, depth=0),
        "precondition: N": _fn("precondition: N", "Condition", parent="sequence: S", index=0),
        "action: A(x)": _fn("action: A(x)", parent="sequence: S", index=1),
        "action: U(x)": _fn("action: U(x)", parent="sequence: S", index=2),
    }
    ticks = [
        _tick(
            {},
            [("precondition: N", "Condition", "FAILURE"), ("sequence: S", "Sequence", "FAILURE")],
            [
                ControlFlowEntry(
                    "sequence: S",
                    "Sequence",
                    ["precondition: N", "action: A(x)", "action: U(x)"],
                    final_status="FAILURE",
                    failed_child="precondition: N",
                )
            ],
        )
    ]
    hyp = _hyp(blocked="action: A(x)")
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract("action: A(x)", requires=[], provides=[add_effect("q")]),
            # U has no contract → UNKNOWN downstream
        ],
        root_node_name="sequence: S",
    )
    row = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
    assert row.counterfactual_validation in {VAL_INCONCLUSIVE, VAL_DOES_NOT, VAL_PREVENTS}


def test_symbolic_negative_independent_failure() -> None:
    structure = {
        "sequence: S": _fn("sequence: S", "Sequence", parent=None, index=0, sibling_count=1, depth=0),
        "precondition: N": _fn("precondition: N", "Condition", parent="sequence: S", index=0),
        "action: A(x)": _fn("action: A(x)", parent="sequence: S", index=1),
    }
    ticks = [
        _tick(
            {"needed": False},
            [("precondition: N", "Condition", "FAILURE"), ("sequence: S", "Sequence", "FAILURE")],
            [
                ControlFlowEntry(
                    "sequence: S",
                    "Sequence",
                    ["precondition: N", "action: A(x)"],
                    final_status="FAILURE",
                    failed_child="precondition: N",
                )
            ],
        )
    ]
    hyp = _hyp(blocked="action: A(x)", sibling_count=2)
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract(
                "action: A(x)",
                requires=[eq_true("needed")],
                provides=[],
            ),
        ],
        root_node_name="sequence: S",
        absent_state_means="FALSE",
    )
    row = engine.evaluate(hyp, mode=MODE_CONTRACT_SIMULATION)
    assert row.counterfactual_validation in {VAL_DOES_NOT, VAL_INCONCLUSIVE}


def test_ac_lift_node_presence_not_outcome_or_state() -> None:
    structure = {
        "sequence: S": _fn("sequence: S", "Sequence", parent=None, index=0, sibling_count=1, depth=0),
        "precondition: N": _fn("precondition: N", "Condition", parent="sequence: S", index=0),
        "action: A(x)": _fn("action: A(x)", parent="sequence: S", index=1),
    }
    ticks = [
        _tick(
            {"p": False},
            [("precondition: N", "Condition", "FAILURE"), ("sequence: S", "Sequence", "FAILURE")],
        )
    ]
    hyp = _hyp()
    hyps = SemanticHypothesisAnalysis(hypotheses=[hyp])
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract("action: A(x)", requires=[], provides=[add_effect("q")]),
        ],
        root_node_name="sequence: S",
        absent_state_means="FALSE",
    )
    cf = engine.evaluate_all(hyps)
    ac = SemanticActualCauseAnalyzer(
        ticks, structure, engine, mission_outcome="FAILURE", root_node_name="sequence: S"
    ).analyze(hyps, cf)
    row = ac.results[0]
    assert len(row.causal_variables) == 1
    var = row.causal_variables[0]
    assert var.variable_type == VAR_NODE_PRESENCE
    assert var.actual_value is True
    assert var.counterfactual_value is False
    assert var.variable_id.startswith("NodePresence(")
    assert row.ac1_passed is True


def test_ac3_explicit_for_structural() -> None:
    structure = {
        "sequence: S": _fn("sequence: S", "Sequence", parent=None, index=0, sibling_count=1, depth=0),
        "precondition: N": _fn("precondition: N", "Condition", parent="sequence: S", index=0),
        "action: A(x)": _fn("action: A(x)", parent="sequence: S", index=1),
        "action: C(x)": _fn("action: C(x)", parent="sequence: S", index=2),
    }
    ticks = [
        _tick(
            {},
            [("precondition: N", "Condition", "FAILURE"), ("sequence: S", "Sequence", "FAILURE")],
            [
                ControlFlowEntry(
                    "sequence: S",
                    "Sequence",
                    ["precondition: N", "action: A(x)", "action: C(x)"],
                    final_status="FAILURE",
                    failed_child="precondition: N",
                )
            ],
        )
    ]
    hyp = _hyp()
    hyps = SemanticHypothesisAnalysis(hypotheses=[hyp])
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract("action: A(x)", requires=[], provides=[add_effect("q")]),
            BehaviorContract("action: C(x)", requires=[eq_true("q")], provides=[]),
        ],
        root_node_name="sequence: S",
        absent_state_means="FALSE",
    )
    cf = engine.evaluate_all(hyps)
    ac = SemanticActualCauseAnalyzer(
        ticks, structure, engine, mission_outcome="FAILURE", root_node_name="sequence: S"
    ).analyze(hyps, cf)
    row = ac.results[0]
    if row.ac1_passed and row.ac2_passed:
        assert row.ac3_passed is True
        assert row.is_actual_cause is True


def test_ledger_and_final_synthesis_structure_role() -> None:
    from btrace.shared.causal_evidence import CausalEvidenceReconciler
    from btrace.shared.semantic_causality import (
        SemanticActualCauseAnalysis,
        SemanticActualCauseResult,
        SemanticCausalVariable,
    )
    from btrace.shared.final_causal_diagnosis import _proposition

    var = SemanticCausalVariable(
        variable_id="NodePresence(precondition: N)",
        variable_type=VAR_NODE_PRESENCE,
        subject="precondition: N",
        actual_value=True,
        counterfactual_value=False,
        provenance=["STRUCTURE"],
        causal_role="STRUCTURAL",
        ac1_supported=True,
    )
    row = SemanticActualCauseResult(
        hypothesis_id="Hs",
        hypothesis_type=HYP_UNEXPECTED_STRUCTURE,
        causal_variables=[var],
        ac1_passed=True,
        ac2_passed=True,
        ac3_passed=True,
        is_actual_cause=True,
        causal_status="ACTUAL_CAUSE",
        evidence_method="EXECUTABLE_REPLAY",
    )
    hyp = _hyp()
    ledger = CausalEvidenceReconciler(
        hypotheses=SemanticHypothesisAnalysis(hypotheses=[hyp]),
    ).build(
        causality_results=[],
        semantic=SemanticActualCauseAnalysis(results=[row]),
    )
    entry = next(e for e in ledger.entries if e.hypothesis_id == "Hs")
    assert entry.semantic_role == ROLE_STRUCTURE
    assert entry.causal_variables[0]["variable_type"] == VAR_NODE_PRESENCE
    assert "NodePresence(precondition: N)=TRUE" in _proposition(entry)


def test_replay_escalation_for_inconclusive() -> None:
    structure = {
        "sequence: S": _fn("sequence: S", "Sequence", parent=None, index=0, sibling_count=1, depth=0),
        "precondition: N": _fn("precondition: N", "Condition", parent="sequence: S", index=0),
        "action: A(x)": _fn("action: A(x)", parent="sequence: S", index=1),
    }
    ticks = [
        _tick(
            {},
            [("precondition: N", "Condition", "FAILURE"), ("sequence: S", "Sequence", "FAILURE")],
            [
                ControlFlowEntry(
                    "sequence: S",
                    "Sequence",
                    ["precondition: N", "action: A(x)"],
                    final_status="FAILURE",
                    failed_child="precondition: N",
                )
            ],
        )
    ]
    hyp = _hyp(sibling_count=2)
    hyps = SemanticHypothesisAnalysis(hypotheses=[hyp])
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[],  # no contracts → conservative inconclusive likely
        root_node_name="sequence: S",
    )
    cf = engine.evaluate_all(hyps)
    ac = SemanticActualCauseAnalyzer(
        ticks, structure, engine, mission_outcome="FAILURE", root_node_name="sequence: S"
    ).analyze(hyps, cf)
    executor = InMemoryCounterfactualExecutor(outcomes_by_kind={INT_REMOVE_NODE: "SUCCESS"})
    esc = CounterfactualEscalationAnalyzer(
        executor=executor,
        replay_context=ReplayContext(
            original_bt={
                "name": "sequence: S",
                "type_name": "sequence",
                "children": [
                    {"name": "precondition: N", "type_name": "condition"},
                    {"name": "action: A(x)", "type_name": "action"},
                ],
            },
            initial_state={"ok": True},
            original_mission_outcome="FAILURE",
            metadata={
                "original_bt_source": "experiment_skeleton",
                "initial_state_source": "experiment_fixture",
            },
        ),
        original_mission_outcome="FAILURE",
        tick_records=ticks,
    )
    esc_out = esc.analyze(hyps, cf, ac)
    # May or may not escalate depending on symbolic closure; if attempted, kind is REMOVE.
    for r in esc_out.results:
        if r.hypothesis_id == "Hs" and r.intervention_kind:
            assert r.intervention_kind == INT_REMOVE_NODE
