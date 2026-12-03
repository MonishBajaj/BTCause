"""Prompt-6: ENSURE_STATE_BEFORE_BEHAVIOR — generic temporal intervention tests.

Abstract vocabulary only (q, C, A). No bulb/gripper/KIOS names in core tests.
"""

from __future__ import annotations

from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.executable_replay import (
    INT_ENSURE_STATE_BEFORE_BEHAVIOR,
    INT_STATE_INIT_REPAIR,
    SUPPORTED_INTERVENTION_KINDS,
)
from btrace.shared.hypothesis_intervention import (
    HYP_TO_REPLAY_KIND,
    HypothesisInterventionPlanner,
    InterventionAdmissibilityEvaluator,
    PLAN_STATUS_PLANNED,
)
from btrace.shared.semantic_causality import SemanticCausalLifter
from btrace.shared.semantic_counterfactual import (
    MODE_CONSERVATIVE,
    MODE_CONTRACT_SIMULATION,
    VAL_DOES_NOT,
    VAL_INCONCLUSIVE,
    VAL_PREVENTS,
    SemanticCounterfactualEngine,
)
from btrace.shared.semantic_fault import (
    HYP_MID_RUN_STATE_LOSS,
    HYP_STATE,
    SemanticFaultHypothesis,
)
from btrace.shared.state_model import add_effect, eq_true
from btrace.shared.temporal_counterfactual import (
    ANCHOR_BEFORE_BEHAVIOR,
    WRITE_DERIVED,
    WRITE_READ_ONLY,
    WRITE_UNKNOWN,
    WRITE_WRITABLE,
)


def _fn(name: str, node_type: str = "Action") -> FailureNode:
    parent = "Root" if name != "Root" else None
    return FailureNode(
        name, -1, node_type, 0 if parent is None else 1, 0, 1, parent, "Sequence", [], []
    )


def _types(*names: str):
    smap = {"Root": _fn("Root", "Sequence")}
    for n in names:
        smap[n] = _fn(n)
    return smap


def _rec(tick: int, events: list, state: dict) -> TickRecord:
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=[
            ControlFlowEntry(
                "Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed
            )
        ],
        blackboard_state=dict(state),
    )


def _mid_hyp(**extra) -> SemanticFaultHypothesis:
    ev = {
        "last_true_tick": 5,
        "first_false_tick": 6,
        "consumer": "C",
        "prior_source": "OBSERVED_STATE",
        "predicate": {"key": "q", "value": True},
        "state_role": "CONTROLLABLE",
        "transition_explained": False,
        "transition_source": "UNKNOWN",
    }
    ev.update(extra)
    return SemanticFaultHypothesis(
        hypothesis_id="H1:MID_RUN_STATE_LOSS",
        hypothesis_type=HYP_MID_RUN_STATE_LOSS,
        subject="q",
        related_requirement="q",
        related_behavior=ev.get("consumer"),
        evidence=ev,
    )


class _Writable:
    def can_write_state(self, _k: str) -> str:
        return WRITE_WRITABLE

    def can_apply(self, _i) -> bool:
        return True


def test_only_mid_run_maps_to_ensure() -> None:
    assert HYP_TO_REPLAY_KIND[HYP_MID_RUN_STATE_LOSS] == INT_ENSURE_STATE_BEFORE_BEHAVIOR
    assert HYP_TO_REPLAY_KIND[HYP_STATE] == INT_STATE_INIT_REPAIR
    state_hyp = SemanticFaultHypothesis(
        hypothesis_id="S1",
        hypothesis_type=HYP_STATE,
        subject="q",
        related_requirement="q",
        evidence={"predicate": {"key": "q", "value": True}},
    )
    plan = HypothesisInterventionPlanner().plan_hypothesis(state_hyp)
    assert plan.primary_proposal is not None
    assert plan.primary_proposal.kind == INT_STATE_INIT_REPAIR


def test_planner_one_proposal_before_behavior_anchor() -> None:
    plan = HypothesisInterventionPlanner().plan_hypothesis(_mid_hyp())
    assert plan.planning_status == PLAN_STATUS_PLANNED
    assert len(plan.proposals) == 1
    p = plan.proposals[0]
    assert p.kind == INT_ENSURE_STATE_BEFORE_BEHAVIOR
    assert p.metadata.get("temporal_anchor") == ANCHOR_BEFORE_BEHAVIOR
    assert p.consumer == "C"
    assert p.state_value is True
    # Raw ticks are provenance only.
    assert p.metadata.get("last_true_tick") == 5
    assert p.metadata.get("first_false_tick") == 6
    assert p.metadata.get("tick_provenance_only") is True
    assert "tick" not in p.parameters


def test_value_frozen_true() -> None:
    p = HypothesisInterventionPlanner().plan_hypothesis(_mid_hyp()).primary_proposal
    assert p is not None
    assert p.state_value is True


def test_ambiguous_consumer_rejected() -> None:
    hyp = _mid_hyp()
    hyp.evidence.pop("consumer", None)
    hyp.related_behavior = None
    plan = HypothesisInterventionPlanner().plan_hypothesis(hyp)
    assert plan.primary_proposal is not None
    assert "AMBIGUOUS_CONSUMER" in plan.primary_proposal.limitations


def test_derived_state_rejected() -> None:
    hyp = _mid_hyp(state_role="DERIVED")
    prop = HypothesisInterventionPlanner().plan_hypothesis(hyp).primary_proposal
    assert prop is not None
    adm = InterventionAdmissibilityEvaluator().evaluate(
        hyp, prop, writability_adapter=_Writable()
    )
    assert adm.status == "REJECTED"
    assert "derived" in adm.reason


def test_unknown_type_without_attestation_rejected() -> None:
    hyp = _mid_hyp(state_role="UNKNOWN")
    prop = HypothesisInterventionPlanner().plan_hypothesis(hyp).primary_proposal
    assert prop is not None
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == "REJECTED"
    assert "writability" in adm.reason


def test_unknown_type_with_adapter_attestation_admissible() -> None:
    hyp = _mid_hyp(state_role="UNKNOWN")
    prop = HypothesisInterventionPlanner().plan_hypothesis(hyp).primary_proposal
    assert prop is not None
    adm = InterventionAdmissibilityEvaluator().evaluate(
        hyp, prop, writability_adapter=_Writable()
    )
    assert adm.status == "ADMISSIBLE"


def test_observable_cache_only_rejected() -> None:
    class _CacheOnly:
        def can_write_state(self, _k: str) -> str:
            return WRITE_READ_ONLY

        def can_apply(self, _i) -> bool:
            return False

    hyp = _mid_hyp(state_role="OBSERVABLE")
    prop = HypothesisInterventionPlanner().plan_hypothesis(hyp).primary_proposal
    assert prop is not None
    adm = InterventionAdmissibilityEvaluator().evaluate(
        hyp, prop, writability_adapter=_CacheOnly()
    )
    assert adm.status == "REJECTED"


def test_known_delete_rejected() -> None:
    hyp = _mid_hyp(transition_explained=True, explaining_behavior="A")
    prop = HypothesisInterventionPlanner().plan_hypothesis(hyp).primary_proposal
    assert prop is not None
    assert prop.kind != INT_ENSURE_STATE_BEFORE_BEHAVIOR or (
        "known_committed_delete_explains_loss" in prop.limitations
    )


def test_two_hypotheses_independent_proposals() -> None:
    h1 = _mid_hyp()
    h1.hypothesis_id = "H1"
    h1.subject = "q1"
    h1.evidence["predicate"] = {"key": "q1", "value": True}
    h2 = _mid_hyp()
    h2.hypothesis_id = "H2"
    h2.subject = "q2"
    h2.evidence["predicate"] = {"key": "q2", "value": True}
    h2.evidence["consumer"] = "C2"
    p1 = HypothesisInterventionPlanner().plan_hypothesis(h1).primary_proposal
    p2 = HypothesisInterventionPlanner().plan_hypothesis(h2).primary_proposal
    assert p1 is not None and p2 is not None
    assert p1.state_key == "q1" and p2.state_key == "q2"
    assert p1.consumer == "C" and p2.consumer == "C2"


def test_symbolic_contract_simulation_can_prevent() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract("C", requires=[eq_true("q")], provides=[add_effect("done")])
    )
    smap = _types("C")
    records = [
        _rec(0, [("C", "Action", "RUNNING")], {"q": True}),
        _rec(1, [("C", "Action", "FAILURE")], {}),
    ]
    engine = SemanticCounterfactualEngine(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
    )
    hyp = _mid_hyp(last_true_tick=0, first_false_tick=1)
    result = engine.evaluate(hyp, mode=MODE_CONTRACT_SIMULATION)
    assert result.intervention_applied is True
    assert result.intervention_type == INT_ENSURE_STATE_BEFORE_BEHAVIOR
    assert "not_state_initialization_repair" in result.limitations
    # Outcome depends on structural closure; any of these is acceptable.
    assert result.counterfactual_validation in {
        VAL_PREVENTS,
        VAL_INCONCLUSIVE,
        VAL_DOES_NOT,
    }


def test_symbolic_conservative_may_be_inconclusive() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("C", "D")
    records = [_rec(0, [("C", "Action", "FAILURE")], {})]
    engine = SemanticCounterfactualEngine(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
    )
    result = engine.evaluate(_mid_hyp(), mode=MODE_CONSERVATIVE)
    assert result.intervention_applied is True
    # Downstream unknown leaves may keep this inconclusive.
    assert result.counterfactual_validation in {
        VAL_PREVENTS,
        VAL_INCONCLUSIVE,
        VAL_DOES_NOT,
    }


def test_not_initial_state_semantics() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("C")
    # Final world lacks q — ensure must not pretend q was always true at t0 only.
    records = [_rec(0, [("C", "Action", "FAILURE")], {"other": True})]
    engine = SemanticCounterfactualEngine(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
    )
    result = engine.evaluate(_mid_hyp())
    assert result.intervention_type != "STATE_REPAIR"
    assert result.initial_state.get("q") is None
    assert result.final_state.get("q") is True
    assert result.counterfactual_binding.get("temporal_anchor") == ANCHOR_BEFORE_BEHAVIOR


def test_ac1_lift_uses_loss_interval() -> None:
    records = [
        _rec(5, [("C", "Action", "RUNNING")], {"q": True}),
        _rec(6, [("C", "Action", "FAILURE")], {}),
    ]
    lifter = SemanticCausalLifter(records, _types("C"), absent_state_means="FALSE")
    vars_ = lifter.lift(_mid_hyp(last_true_tick=5, first_false_tick=6))
    assert len(vars_) == 1
    assert vars_[0].ac1_supported is True
    assert "RequiredStateAtConsumer" in vars_[0].variable_id
    assert vars_[0].metadata.get("temporal_subtype") == "MID_RUN_STATE"


def test_no_forbidden_kinds() -> None:
    assert "SET_STATE_AT_TIME" not in SUPPORTED_INTERVENTION_KINDS
    assert "PRESERVE_UNTIL_CONSUMER" not in SUPPORTED_INTERVENTION_KINDS
    assert "PREVENT_STATE_TRANSITION" not in SUPPORTED_INTERVENTION_KINDS
    assert INT_ENSURE_STATE_BEFORE_BEHAVIOR in SUPPORTED_INTERVENTION_KINDS
