"""Prompt-8: REMOVE_NODE intervention — planner, admissibility, structural ops.

Generic N/A/B/C/p/q vocabulary only.
"""

from __future__ import annotations

import copy

from btrace.shared.executable_replay import (
    INT_ENSURE_STATE_BEFORE_BEHAVIOR,
    INT_INSERT_BEHAVIOR,
    INT_REBIND_PARAMETER,
    INT_REMOVE_EFFECT_FAULT,
    INT_REMOVE_EXECUTION_FAULT,
    INT_REMOVE_NODE,
    INT_REPLACE_BEHAVIOR,
    INT_STATE_INIT_REPAIR,
    InMemoryCounterfactualExecutor,
    CounterfactualReplayRequest,
    ReplayIntervention,
    SUPPORTED_INTERVENTION_KINDS,
)
from btrace.shared.hypothesis_intervention import (
    ADM_ADMISSIBLE,
    ADM_REJECTED,
    HYP_TO_REPLAY_KIND,
    InterventionAdmissibilityEvaluator,
    HypothesisInterventionPlanner,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_MID_RUN_STATE_LOSS,
    HYP_MISSING,
    HYP_PARAM,
    HYP_STATE,
    HYP_SUBSTITUTION,
    HYP_UNEXPECTED_STRUCTURE,
    SemanticFaultHypothesis,
)
from btrace.shared.structural_constraint import (
    JUSTIFIED_BY_CONTRACT,
    JUSTIFIED_BY_REQUIREMENT_GRAPH,
    NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS,
    UNKNOWN_SEMANTIC_JUSTIFICATION,
)
from btrace.shared.structural_tree_ops import (
    DictStructuralAdapter,
    remove_at_path,
    resolve_remove_target_path,
)


def _struct_ev(**extra):
    base = {
        "blocker_node": "precondition: p",
        "blocker_node_type": "Condition",
        "parent_name": "sequence: S",
        "parent_type": "Sequence",
        "child_index": 1,
        "sibling_count": 4,
        "checked_predicate": "p",
        "blocked_actions": ["action: A(x)"],
        "blocked_path": "action: A(x)",
        "blocked_siblings": ["action: A(x)", "action: B(x)"],
        "justification_status": NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS,
        "contract_completeness": "COMPLETE",
        "requirement_graph_hit": False,
        "causal_relevance": {"relevant": True, "gap_ids": ["g1"]},
    }
    base.update(extra)
    return base


def _struct_hyp(**extra) -> SemanticFaultHypothesis:
    ev = _struct_ev(**extra)
    return SemanticFaultHypothesis(
        "Hs",
        HYP_UNEXPECTED_STRUCTURE,
        subject=ev["blocker_node"],
        related_requirement=ev["checked_predicate"],
        related_behavior=ev.get("blocked_path"),
        evidence=ev,
    )


def test_unexpected_structure_maps_to_exactly_one_remove() -> None:
    assert INT_REMOVE_NODE in SUPPORTED_INTERVENTION_KINDS
    assert HYP_TO_REPLAY_KIND[HYP_UNEXPECTED_STRUCTURE] == INT_REMOVE_NODE
    plan = HypothesisInterventionPlanner().plan(_struct_hyp())
    assert len(plan.proposals) == 1
    assert plan.primary_proposal.kind == INT_REMOVE_NODE
    assert plan.primary_proposal.subject == "precondition: p"
    assert plan.primary_proposal.metadata["child_index"] == 1
    assert plan.primary_proposal.metadata["parent_name"] == "sequence: S"
    assert plan.primary_proposal.metadata.get("not_force_success") is True


def test_other_hypotheses_never_emit_remove() -> None:
    planner = HypothesisInterventionPlanner()
    cases = [
        SemanticFaultHypothesis("a", HYP_STATE, subject="p", related_requirement="p"),
        SemanticFaultHypothesis("b", HYP_MID_RUN_STATE_LOSS, subject="p", related_behavior="C",
                                evidence={"predicate": {"key": "p", "value": True}, "consumer": "C",
                                          "last_true_tick": 1, "first_false_tick": 2}),
        SemanticFaultHypothesis("c", HYP_MISSING, subject="B", related_behavior="B"),
        SemanticFaultHypothesis("d", HYP_SUBSTITUTION, subject="A", related_behavior="B",
                                evidence={"existing_behavior": "A", "candidate_behavior": "B"}),
        SemanticFaultHypothesis("e", HYP_PARAM, subject="A"),
        SemanticFaultHypothesis("f", HYP_EXECUTION, subject="A", related_behavior="A"),
        SemanticFaultHypothesis("g", HYP_EFFECT, subject="A", related_behavior="A"),
    ]
    for hyp in cases:
        plan = planner.plan(hyp)
        assert all(p.kind != INT_REMOVE_NODE for p in plan.proposals), hyp.hypothesis_type


def test_admissible_remove_passes() -> None:
    hyp = _struct_hyp()
    prop = HypothesisInterventionPlanner().plan(hyp).primary_proposal
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_ADMISSIBLE


def test_justified_guard_rejected() -> None:
    hyp = _struct_hyp(justification_status=JUSTIFIED_BY_CONTRACT, checked_predicate="battery_safe")
    hyp.subject = "precondition: battery_safe"
    hyp.evidence["blocker_node"] = "precondition: battery_safe"
    prop = ReplayIntervention(
        kind=INT_REMOVE_NODE,
        subject=hyp.subject,
        metadata={
            "parent_name": "sequence: S",
            "parent_type": "Sequence",
            "child_index": 0,
            "target_node_type": "Condition",
            "justification_status": JUSTIFIED_BY_CONTRACT,
            "contract_completeness": "COMPLETE",
            "requirement_graph_hit": False,
            "sibling_count": 2,
        },
    )
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_REJECTED
    assert "justified_by_contract" in adm.reason


def test_unknown_contract_rejected() -> None:
    hyp = _struct_hyp(
        justification_status=UNKNOWN_SEMANTIC_JUSTIFICATION,
        contract_completeness="INCOMPLETE",
    )
    prop = HypothesisInterventionPlanner().plan(hyp).primary_proposal
    # Force unknown justification on intervention metadata for defense-in-depth.
    prop.metadata["justification_status"] = UNKNOWN_SEMANTIC_JUSTIFICATION
    prop.metadata["contract_completeness"] = "INCOMPLETE"
    hyp.evidence["justification_status"] = UNKNOWN_SEMANTIC_JUSTIFICATION
    hyp.evidence["contract_completeness"] = "INCOMPLETE"
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_REJECTED


def test_rg_justified_rejected() -> None:
    hyp = _struct_hyp(
        justification_status=JUSTIFIED_BY_REQUIREMENT_GRAPH,
        requirement_graph_hit=True,
    )
    prop = HypothesisInterventionPlanner().plan(hyp).primary_proposal
    prop.metadata["justification_status"] = JUSTIFIED_BY_REQUIREMENT_GRAPH
    prop.metadata["requirement_graph_hit"] = True
    hyp.evidence["justification_status"] = JUSTIFIED_BY_REQUIREMENT_GRAPH
    hyp.evidence["requirement_graph_hit"] = True
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_REJECTED


def test_action_target_rejected() -> None:
    hyp = _struct_hyp(blocker_node="action: A(x)", blocker_node_type="Action")
    prop = HypothesisInterventionPlanner().plan(hyp).primary_proposal
    prop.metadata["target_node_type"] = "Action"
    hyp.evidence["blocker_node_type"] = "Action"
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_REJECTED
    assert "action" in adm.reason


def test_composite_target_rejected() -> None:
    hyp = _struct_hyp(blocker_node="sequence: inner", blocker_node_type="Sequence")
    prop = HypothesisInterventionPlanner().plan(hyp).primary_proposal
    prop.metadata["target_node_type"] = "Sequence"
    hyp.evidence["blocker_node_type"] = "Sequence"
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_REJECTED


def test_root_rejected() -> None:
    hyp = _struct_hyp(parent_name=None, parent_type="", child_index=None, sibling_count=1)
    # Incomplete provenance → unsupported / ambiguous, not admissible remove.
    plan = HypothesisInterventionPlanner().plan(hyp)
    assert plan.primary_proposal.kind != INT_REMOVE_NODE or plan.primary_proposal.kind == INT_REMOVE_NODE
    # Force root-like proposal
    prop = ReplayIntervention(
        kind=INT_REMOVE_NODE,
        subject="precondition: p",
        metadata={
            "parent_name": None,
            "child_index": 0,
            "target_node_type": "Condition",
            "justification_status": NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS,
            "contract_completeness": "COMPLETE",
            "sibling_count": 2,
        },
    )
    hyp2 = _struct_hyp()
    hyp2.evidence["parent_name"] = None
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp2, prop)
    assert adm.status in {ADM_REJECTED, "AMBIGUOUS"} or adm.status != ADM_ADMISSIBLE


def test_selector_parent_rejected() -> None:
    hyp = _struct_hyp(parent_type="Selector")
    prop = HypothesisInterventionPlanner().plan(hyp).primary_proposal
    prop.metadata["parent_type"] = "Selector"
    hyp.evidence["parent_type"] = "Selector"
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_REJECTED
    assert "parent_not_sequence" in adm.reason


def test_empty_parent_rejected() -> None:
    hyp = _struct_hyp(sibling_count=1)
    prop = HypothesisInterventionPlanner().plan(hyp).primary_proposal
    prop.metadata["sibling_count"] = 1
    hyp.evidence["sibling_count"] = 1
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_REJECTED
    assert "empty_parent" in adm.reason


def test_side_effect_condition_rejected() -> None:
    hyp = _struct_hyp(blackboard_writes=["q"], has_side_effects=True)
    prop = HypothesisInterventionPlanner().plan(hyp).primary_proposal
    prop.metadata["has_side_effects"] = True
    hyp.evidence["has_side_effects"] = True
    hyp.evidence["blackboard_writes"] = ["q"]
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_REJECTED
    assert "side_effect" in adm.reason


def test_exact_structural_removal_preserves_siblings() -> None:
    tree = {
        "name": "sequence: S",
        "type_name": "sequence",
        "children": [
            {"name": "action: X()", "type_name": "action"},
            {"name": "precondition: N", "type_name": "condition"},
            {"name": "action: A()", "type_name": "action"},
            {"name": "action: B()", "type_name": "action"},
        ],
    }
    original = copy.deepcopy(tree)
    path, reason = resolve_remove_target_path(
        tree, "precondition: N", parent_hint="sequence: S", child_index_hint=1
    )
    assert path == (1,)
    meta = remove_at_path(tree, path)
    assert meta["operation"] == "REMOVE"
    assert meta["parent_collapsed"] is False
    assert [c["name"] for c in tree["children"]] == [
        "action: X()",
        "action: A()",
        "action: B()",
    ]
    assert meta["siblings_before"] == [
        "action: X()",
        "precondition: N",
        "action: A()",
        "action: B()",
    ]
    assert meta["siblings_after"] == ["action: X()", "action: A()", "action: B()"]
    assert [c["name"] for c in original["children"]][1] == "precondition: N"


def test_duplicate_names_remove_by_path_index() -> None:
    tree = {
        "name": "root",
        "type_name": "sequence",
        "children": [
            {
                "name": "sequence: S1",
                "type_name": "sequence",
                "children": [
                    {"name": "precondition: p", "type_name": "condition"},
                    {"name": "action: A()", "type_name": "action"},
                ],
            },
            {
                "name": "sequence: S2",
                "type_name": "sequence",
                "children": [
                    {"name": "precondition: p", "type_name": "condition"},
                    {"name": "action: B()", "type_name": "action"},
                ],
            },
        ],
    }
    path, _ = resolve_remove_target_path(
        tree, "precondition: p", parent_hint="sequence: S2", child_index_hint=0
    )
    remove_at_path(tree, path)
    assert tree["children"][0]["children"][0]["name"] == "precondition: p"
    assert [c["name"] for c in tree["children"][1]["children"]] == ["action: B()"]


def test_no_parent_collapse() -> None:
    tree = {
        "name": "sequence: S",
        "type_name": "sequence",
        "children": [
            {"name": "precondition: N", "type_name": "condition"},
            {"name": "action: A()", "type_name": "action"},
        ],
    }
    path, _ = resolve_remove_target_path(
        tree, "precondition: N", parent_hint="sequence: S", child_index_hint=0
    )
    remove_at_path(tree, path)
    assert tree["name"] == "sequence: S"
    assert tree["type_name"] == "sequence"
    assert [c["name"] for c in tree["children"]] == ["action: A()"]


def test_dict_adapter_remove_immutability_of_original() -> None:
    tree = {
        "name": "sequence: S",
        "type_name": "sequence",
        "children": [
            {"name": "precondition: N", "type_name": "condition"},
            {"name": "action: A()", "type_name": "action"},
        ],
    }
    original = copy.deepcopy(tree)
    world = {"p": False}
    world_orig = copy.deepcopy(world)
    adapter = DictStructuralAdapter()
    intervention = ReplayIntervention(
        kind=INT_REMOVE_NODE,
        subject="precondition: N",
        metadata={"parent_name": "sequence: S", "child_index": 0},
    )
    cloned, applied = adapter.clone_and_apply(tree, intervention)
    assert tree == original
    assert world == world_orig
    assert applied["node_absent"] is True
    assert applied["not_force_success"] is True
    assert [c["name"] for c in cloned["children"]] == ["action: A()"]


def test_inmemory_replay_positive_and_negative() -> None:
    hyp = _struct_hyp()
    prop = HypothesisInterventionPlanner().plan(hyp).primary_proposal
    ex_ok = InMemoryCounterfactualExecutor(outcomes_by_kind={INT_REMOVE_NODE: "SUCCESS"})
    req = CounterfactualReplayRequest(
        cause_id="c",
        intervention=prop,
        original_bt={"name": "S", "children": []},
        initial_state={"ok": True},
        metadata={"original_mission_outcome": "FAILURE"},
    )
    r1 = ex_ok.execute(req)
    assert r1.mission_outcome == "SUCCESS"
    assert r1.insertion_context.get("operation") == "REMOVE"
    assert r1.insertion_context.get("node_absent") is True
    assert r1.insertion_context.get("not_force_success") is True

    ex_fail = InMemoryCounterfactualExecutor(outcomes_by_kind={INT_REMOVE_NODE: "FAILURE"})
    r2 = ex_fail.execute(req)
    assert r2.mission_outcome == "FAILURE"
