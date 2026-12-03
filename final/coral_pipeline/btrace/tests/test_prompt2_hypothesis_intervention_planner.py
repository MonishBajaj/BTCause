"""Prompt-2: HypothesisInterventionPlanner — generic A/B/C/q vocabulary only."""

from __future__ import annotations

import inspect

from btrace.shared.causal_evidence import SOURCE_SEMANTIC, CausalEvidenceEntry
from btrace.shared.executable_replay import (
    INT_ENV_INIT_REPAIR,
    INT_INSERT_BEHAVIOR,
    INT_ORDER,
    INT_REACHABILITY,
    INT_REBIND_PARAMETER,
    INT_REMOVE_EFFECT_FAULT,
    INT_REMOVE_EXECUTION_FAULT,
    INT_REPLACE_BEHAVIOR,
    INT_STATE_INIT_REPAIR,
    INT_UNSUPPORTED,
    SUPPORTED_INTERVENTION_KINDS,
    translate_entry_to_intervention,
)
from btrace.shared.hypothesis_intervention import (
    HYP_TO_REPLAY_KIND,
    HYP_TO_SYMBOLIC_INTERVENTION_TYPE,
    PLAN_STATUS_PLANNED,
    PLAN_STATUS_UNSUPPORTED,
    HypothesisInterventionPlanner,
)
from btrace.shared.semantic_causality import (
    VAR_BEHAVIOR_EFFECT_REALIZATION,
    VAR_BEHAVIOR_ORDER,
    VAR_BEHAVIOR_OUTCOME,
    VAR_BEHAVIOR_PARAMETER,
    VAR_BEHAVIOR_PRESENCE,
    VAR_BEHAVIOR_REACHABILITY,
    VAR_ENVIRONMENT_STATE,
    VAR_STATE_VALUE,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_ENV,
    HYP_EXECUTION,
    HYP_MISSING,
    HYP_ORDER,
    HYP_PARAM,
    HYP_REACH,
    HYP_STATE,
    HYP_SUBSTITUTION,
    HYP_UNMODELED,
    SemanticFaultHypothesis,
)


def _entry(*, hid: str, hyp_type: str, subject: str, variables: list) -> CausalEvidenceEntry:
    return CausalEvidenceEntry(
        cause_id=f"c:{hid}",
        source=SOURCE_SEMANTIC,
        causal_variables=variables,
        subject=subject,
        hypothesis_id=hid,
        metadata={"hypothesis_type": hyp_type},
    )


def _semantic_fields(intervention) -> dict:
    d = intervention.to_dict()
    meta = dict(d.get("metadata") or {})
    meta.pop("translation_source", None)
    meta.pop("planner", None)
    d["metadata"] = meta
    return d


def test_supported_kinds_unchanged() -> None:
    from btrace.shared.executable_replay import INT_ENSURE_STATE_BEFORE_BEHAVIOR, INT_REMOVE_NODE

    expected = {
        INT_INSERT_BEHAVIOR,
        INT_REPLACE_BEHAVIOR,
        INT_REBIND_PARAMETER,
        INT_STATE_INIT_REPAIR,
        INT_ENV_INIT_REPAIR,
        INT_ENSURE_STATE_BEFORE_BEHAVIOR,
        INT_REMOVE_NODE,
        INT_REMOVE_EXECUTION_FAULT,
        INT_REMOVE_EFFECT_FAULT,
        INT_REACHABILITY,
        INT_ORDER,
        INT_UNSUPPORTED,
    }
    assert SUPPORTED_INTERVENTION_KINDS == expected


def test_planner_mapping_each_hypothesis_type() -> None:
    planner = HypothesisInterventionPlanner()
    cases = [
        (HYP_EXECUTION, [{"variable_type": VAR_BEHAVIOR_OUTCOME, "subject": "A"}], INT_REMOVE_EXECUTION_FAULT),
        (
            HYP_EFFECT,
            [{"variable_type": VAR_BEHAVIOR_EFFECT_REALIZATION, "subject": "A", "effect_key": "q1"}],
            INT_REMOVE_EFFECT_FAULT,
        ),
        (
            HYP_STATE,
            [{"variable_type": VAR_STATE_VALUE, "subject": "q1", "counterfactual_value": True}],
            INT_STATE_INIT_REPAIR,
        ),
        (
            HYP_ENV,
            [{"variable_type": VAR_ENVIRONMENT_STATE, "subject": "q2", "counterfactual_value": True}],
            INT_ENV_INIT_REPAIR,
        ),
        (
            HYP_MISSING,
            [{"variable_type": VAR_BEHAVIOR_PRESENCE, "subject": "B"}],
            INT_INSERT_BEHAVIOR,
        ),
        (
            HYP_SUBSTITUTION,
            [{"variable_type": "BEHAVIOR_SELECTION", "subject": "A"}],
            INT_REPLACE_BEHAVIOR,
        ),
        (
            HYP_PARAM,
            [
                {
                    "variable_type": VAR_BEHAVIOR_PARAMETER,
                    "subject": "A",
                    "parameter_name": "x",
                    "counterfactual_value": "y",
                }
            ],
            INT_REBIND_PARAMETER,
        ),
        (
            HYP_REACH,
            [{"variable_type": VAR_BEHAVIOR_REACHABILITY, "subject": "A"}],
            INT_REACHABILITY,
        ),
        (HYP_ORDER, [{"variable_type": VAR_BEHAVIOR_ORDER, "subject": "A"}], INT_ORDER),
        (HYP_UNMODELED, [], INT_UNSUPPORTED),
    ]
    for hyp_type, variables, kind in cases:
        hyp = SemanticFaultHypothesis("H", hyp_type, subject="A", related_behavior="A")
        entry = _entry(hid="H", hyp_type=hyp_type, subject="A", variables=variables)
        plan = planner.plan(hyp, entry=entry)
        assert len(plan.proposals) == 1
        assert plan.primary_proposal.kind == kind
        assert HYP_TO_REPLAY_KIND[hyp_type] == kind


def test_unmodeled_does_not_invent_executable_repair() -> None:
    planner = HypothesisInterventionPlanner()
    hyp = SemanticFaultHypothesis("Hu", HYP_UNMODELED, subject="Z")
    plan = planner.plan_hypothesis(hyp)
    assert plan.planning_status == PLAN_STATUS_UNSUPPORTED
    assert plan.primary_proposal.kind == INT_UNSUPPORTED
    assert plan.primary_proposal.kind not in {
        INT_REMOVE_EXECUTION_FAULT,
        INT_INSERT_BEHAVIOR,
        INT_REBIND_PARAMETER,
    }


def test_boundedness_one_proposal() -> None:
    planner = HypothesisInterventionPlanner()
    hyp = SemanticFaultHypothesis("H", HYP_EXECUTION, subject="A")
    entry = _entry(
        hid="H",
        hyp_type=HYP_EXECUTION,
        subject="A",
        variables=[{"variable_type": VAR_BEHAVIOR_OUTCOME, "subject": "A"}],
    )
    plan = planner.plan(hyp, entry=entry)
    assert plan.planning_status == PLAN_STATUS_PLANNED
    assert len(plan.proposals) == 1


def test_determinism_same_inputs_same_proposals() -> None:
    planner = HypothesisInterventionPlanner()
    hyp = SemanticFaultHypothesis(
        "H",
        HYP_MISSING,
        subject="B",
        related_behavior="B",
        proposed_binding={"p": "x"},
        evidence={"insertion_before": "C"},
    )
    entry = _entry(
        hid="H",
        hyp_type=HYP_MISSING,
        subject="B",
        variables=[{"variable_type": VAR_BEHAVIOR_PRESENCE, "subject": "B"}],
    )
    a = planner.plan(hyp, entry=entry).to_dict()
    b = planner.plan(hyp, entry=entry).to_dict()
    assert a == b


def test_provenance_preservation() -> None:
    planner = HypothesisInterventionPlanner()
    hyp = SemanticFaultHypothesis(
        "H",
        HYP_STATE,
        subject="q1",
        related_requirement="req_q1",
        source_gap_ids=["g1"],
    )
    entry = _entry(
        hid="H",
        hyp_type=HYP_STATE,
        subject="q1",
        variables=[
            {"variable_type": VAR_STATE_VALUE, "subject": "q1", "counterfactual_value": True}
        ],
    )
    prop = planner.plan(hyp, entry=entry).primary_proposal
    assert prop.metadata["hypothesis_id"] == "H"
    assert prop.metadata["hypothesis_type"] == HYP_STATE
    assert prop.metadata["related_requirement"] == "req_q1"
    assert prop.metadata["source_gap_ids"] == ["g1"]
    assert prop.metadata["required_predicate"] == "q1"


def test_planner_api_rejects_planted_ground_truth_kwargs() -> None:
    sig = inspect.signature(HypothesisInterventionPlanner.plan)
    forbidden = {
        "expected_root_cause",
        "mutation_answer",
        "planted_cause",
        "ground_truth",
        "mission_success",
        "replay_outcome",
    }
    assert forbidden.isdisjoint(sig.parameters.keys())


def test_no_mission_success_dependence() -> None:
    """Planner output must ignore any mocked replay/mission fields on the hypothesis."""
    planner = HypothesisInterventionPlanner()
    hyp_a = SemanticFaultHypothesis("H", HYP_EXECUTION, subject="A", evidence={})
    hyp_b = SemanticFaultHypothesis(
        "H",
        HYP_EXECUTION,
        subject="A",
        evidence={"mission_success": True, "replay_outcome": "SUCCESS", "expected_root": "planted"},
    )
    entry = _entry(
        hid="H",
        hyp_type=HYP_EXECUTION,
        subject="A",
        variables=[{"variable_type": VAR_BEHAVIOR_OUTCOME, "subject": "A"}],
    )
    pa = _semantic_fields(planner.plan(hyp_a, entry=entry).primary_proposal)
    pb = _semantic_fields(planner.plan(hyp_b, entry=entry).primary_proposal)
    assert pa == pb


def test_characterization_planner_matches_translate_wrapper() -> None:
    planner = HypothesisInterventionPlanner()
    cases = [
        (
            HYP_EXECUTION,
            SemanticFaultHypothesis("H1", HYP_EXECUTION, subject="A"),
            [{"variable_type": VAR_BEHAVIOR_OUTCOME, "subject": "A"}],
        ),
        (
            HYP_EFFECT,
            SemanticFaultHypothesis("H2", HYP_EFFECT, subject="A"),
            [
                {
                    "variable_type": VAR_BEHAVIOR_EFFECT_REALIZATION,
                    "subject": "A",
                    "effect_key": "q1",
                }
            ],
        ),
        (
            HYP_STATE,
            SemanticFaultHypothesis("H3", HYP_STATE, subject="q1"),
            [
                {
                    "variable_type": VAR_STATE_VALUE,
                    "subject": "q1",
                    "counterfactual_value": True,
                }
            ],
        ),
        (
            HYP_ENV,
            SemanticFaultHypothesis("H4", HYP_ENV, subject="q2"),
            [
                {
                    "variable_type": VAR_ENVIRONMENT_STATE,
                    "subject": "q2",
                    "counterfactual_value": False,
                }
            ],
        ),
        (
            HYP_MISSING,
            SemanticFaultHypothesis(
                "H5",
                HYP_MISSING,
                subject="B",
                related_behavior="B",
                proposed_binding={"p": "x"},
                evidence={"insertion_before": "C"},
            ),
            [{"variable_type": VAR_BEHAVIOR_PRESENCE, "subject": "B"}],
        ),
        (
            HYP_PARAM,
            SemanticFaultHypothesis(
                "H6",
                HYP_PARAM,
                subject="A",
                proposed_binding={"x": "y"},
                evidence={"observed_binding": {"x": "z"}},
            ),
            [
                {
                    "variable_type": VAR_BEHAVIOR_PARAMETER,
                    "subject": "A",
                    "parameter_name": "x",
                    "counterfactual_value": "y",
                }
            ],
        ),
        (
            HYP_REACH,
            SemanticFaultHypothesis("H7", HYP_REACH, subject="A"),
            [{"variable_type": VAR_BEHAVIOR_REACHABILITY, "subject": "A"}],
        ),
        (
            HYP_ORDER,
            SemanticFaultHypothesis("H8", HYP_ORDER, subject="A"),
            [
                {
                    "variable_type": VAR_BEHAVIOR_ORDER,
                    "subject": "A",
                    "producer": "A",
                    "consumer": "B",
                }
            ],
        ),
        (
            HYP_UNMODELED,
            SemanticFaultHypothesis("H9", HYP_UNMODELED, subject="Z"),
            [],
        ),
    ]
    for hyp_type, hyp, variables in cases:
        entry = _entry(hid=hyp.hypothesis_id, hyp_type=hyp_type, subject=hyp.subject or "A", variables=variables)
        via_planner = planner.plan(hyp, entry=entry).primary_proposal
        via_wrapper = translate_entry_to_intervention(
            entry, hypotheses={hyp.hypothesis_id: hyp}
        )
        assert _semantic_fields(via_planner) == _semantic_fields(via_wrapper)
        assert via_wrapper.kind == via_planner.kind


def test_symbolic_intent_table_documents_existing_labels() -> None:
    assert HYP_TO_SYMBOLIC_INTERVENTION_TYPE[HYP_EXECUTION] == "BEHAVIOR_SUCCESS"
    assert HYP_TO_SYMBOLIC_INTERVENTION_TYPE[HYP_EFFECT] == "EFFECT_REPAIR"
    assert HYP_TO_SYMBOLIC_INTERVENTION_TYPE[HYP_STATE] == "STATE_REPAIR"
    assert HYP_TO_SYMBOLIC_INTERVENTION_TYPE[HYP_ENV] == "ENVIRONMENT_REPAIR"
    assert HYP_TO_SYMBOLIC_INTERVENTION_TYPE[HYP_MISSING] == "InsertAndExecuteBehavior"
    assert HYP_TO_SYMBOLIC_INTERVENTION_TYPE[HYP_SUBSTITUTION] == "ReplaceBehavior"
    assert HYP_TO_SYMBOLIC_INTERVENTION_TYPE[HYP_PARAM] == "PARAMETER_REBIND"
    assert HYP_TO_SYMBOLIC_INTERVENTION_TYPE[HYP_REACH] == "SYMBOLIC_REACHABILITY_REPAIR"
    assert HYP_TO_SYMBOLIC_INTERVENTION_TYPE[HYP_ORDER] == "ORDER_REPAIR"
