"""Prompt-4: REPLACE_BEHAVIOR intervention planning, admissibility, structural ops.

Generic A/B/C/q vocabulary only — no domain lamp/screw names.
"""

from __future__ import annotations

from btrace.shared.executable_replay import (
    INT_INSERT_BEHAVIOR,
    INT_REPLACE_BEHAVIOR,
    INT_REBIND_PARAMETER,
    INT_REMOVE_EFFECT_FAULT,
    INT_REMOVE_EXECUTION_FAULT,
    INT_STATE_INIT_REPAIR,
    INT_UNSUPPORTED,
    InMemoryCounterfactualExecutor,
    ReplayIntervention,
    SUPPORTED_INTERVENTION_KINDS,
    CounterfactualReplayRequest,
)
from btrace.shared.hypothesis_intervention import (
    ADM_ADMISSIBLE,
    ADM_AMBIGUOUS,
    ADM_REJECTED,
    HYP_TO_REPLAY_KIND,
    HYP_TO_SYMBOLIC_INTERVENTION_TYPE,
    InterventionAdmissibilityEvaluator,
    HypothesisInterventionPlanner,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_MISSING,
    HYP_PARAM,
    HYP_STATE,
    HYP_SUBSTITUTION,
    SemanticFaultHypothesis,
)
from btrace.shared.structural_tree_ops import (
    DictStructuralAdapter,
    clone_tree,
    find_exact_name,
    insert_before_name,
    replace_at_path,
    resolve_behavior_unit_path,
)


def _sub_hyp(**kwargs) -> SemanticFaultHypothesis:
    ev = {
        "existing_behavior": kwargs.get("a", "action: A(x)"),
        "candidate_behavior": kwargs.get("b", "B"),
        "required_predicate": kwargs.get("q", "q(x)"),
        "consumer": kwargs.get("c", "action: C(x)"),
        "role_evidence": kwargs.get("role_evidence", {"same_parent": True}),
        "existing_executed": True,
    }
    ev.update(kwargs.get("extra_ev") or {})
    return SemanticFaultHypothesis(
        kwargs.get("hid", "Hs"),
        HYP_SUBSTITUTION,
        subject=ev["existing_behavior"],
        related_behavior=ev["candidate_behavior"],
        related_requirement=ev["required_predicate"],
        proposed_binding=dict(kwargs.get("binding") or {"p": "x"}),
        evidence=ev,
    )


def test_replace_in_supported_taxonomy() -> None:
    assert INT_REPLACE_BEHAVIOR in SUPPORTED_INTERVENTION_KINDS
    assert HYP_TO_REPLAY_KIND[HYP_SUBSTITUTION] == INT_REPLACE_BEHAVIOR
    assert HYP_TO_SYMBOLIC_INTERVENTION_TYPE[HYP_SUBSTITUTION] == "ReplaceBehavior"


def test_substitution_hyp_maps_to_one_replace() -> None:
    plan = HypothesisInterventionPlanner().plan_hypothesis(_sub_hyp())
    assert len(plan.proposals) == 1
    prop = plan.primary_proposal
    assert prop.kind == INT_REPLACE_BEHAVIOR
    assert prop.subject == "action: A(x)"
    assert prop.replacement_behavior == "B"
    assert prop.binding == {"p": "x"}
    assert prop.metadata.get("hypothesis_id") == "Hs"
    assert prop.metadata.get("inferred_not_planted_restore") is True
    assert prop.metadata.get("existing_behavior") == "action: A(x)"
    assert prop.metadata.get("candidate_behavior") == "B"


def test_other_hyps_do_not_generate_replace() -> None:
    planner = HypothesisInterventionPlanner()
    cases = [
        (HYP_MISSING, "B", INT_INSERT_BEHAVIOR),
        (HYP_EXECUTION, "A", INT_REMOVE_EXECUTION_FAULT),
        (HYP_EFFECT, "A", INT_REMOVE_EFFECT_FAULT),
        (HYP_PARAM, "A", INT_REBIND_PARAMETER),
        (HYP_STATE, "q", INT_STATE_INIT_REPAIR),
    ]
    for hyp_type, subject, kind in cases:
        hyp = SemanticFaultHypothesis(
            "H",
            hyp_type,
            subject=subject,
            related_behavior=subject,
            proposed_binding={"p": "x"},
            evidence={
                "consumer": "C",
                "observed_binding": {},
                "alternative_binding": {"p": "y"},
                "predicate": {"key": "q", "value": True},
            },
        )
        plan = planner.plan_hypothesis(hyp)
        assert plan.primary_proposal.kind != INT_REPLACE_BEHAVIOR
        assert plan.primary_proposal.kind == kind


def test_admissible_grounded_replacement() -> None:
    hyp = _sub_hyp()
    prop = HypothesisInterventionPlanner().plan_hypothesis(hyp).primary_proposal
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_ADMISSIBLE


def test_reject_condition_target() -> None:
    hyp = _sub_hyp(a="precondition: q(x)")
    prop = HypothesisInterventionPlanner().plan_hypothesis(hyp).primary_proposal
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_REJECTED
    assert "condition" in adm.reason


def test_reject_a_equals_b() -> None:
    hyp = _sub_hyp(a="action: A(x)", b="action: A(x)")
    prop = HypothesisInterventionPlanner().plan_hypothesis(hyp).primary_proposal
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_REJECTED


def test_ungrounded_b_ambiguous() -> None:
    hyp = _sub_hyp(binding={})
    hyp.proposed_binding = {}
    prop = HypothesisInterventionPlanner().plan_hypothesis(hyp).primary_proposal
    assert "ungrounded" in " ".join(prop.limitations)
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_AMBIGUOUS


def test_replace_requires_substitution_hyp() -> None:
    hyp = SemanticFaultHypothesis("Hm", HYP_MISSING, subject="B", related_behavior="B")
    prop = ReplayIntervention(
        kind=INT_REPLACE_BEHAVIOR,
        subject="action: A(x)",
        replacement_behavior="B",
        binding={"p": "x"},
    )
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_REJECTED


def test_exact_structural_replace_preserves_siblings() -> None:
    tree = {
        "name": "sequence: root",
        "type_name": "sequence",
        "children": [
            {"name": "action: X()", "type_name": "action"},
            {
                "name": "selector: A(x)",
                "type_name": "selector",
                "children": [
                    {"name": "sequence: A(x)", "type_name": "sequence", "children": [
                        {"name": "action: A(x)", "type_name": "action"}
                    ]}
                ],
            },
            {"name": "action: Y()", "type_name": "action"},
        ],
    }
    original = clone_tree(tree)
    path, reason = resolve_behavior_unit_path(tree, "action: A(x)")
    assert path is not None
    assert reason.startswith("exact")
    replacement = {"name": "selector: B(x)", "type_name": "selector", "children": []}
    meta = replace_at_path(tree, path, replacement)
    assert meta["child_index"] == 1
    names = [c["name"] for c in tree["children"]]
    assert names == ["action: X()", "selector: B(x)", "action: Y()"]
    assert "action: A(x)" not in str(tree)
    assert original != tree
    assert [c["name"] for c in original["children"]] == [
        "action: X()",
        "selector: A(x)",
        "action: Y()",
    ]


def test_insert_structurally_distinct_from_replace() -> None:
    tree = {
        "name": "sequence: root",
        "type_name": "sequence",
        "children": [
            {"name": "action: A(x)", "type_name": "action"},
            {"name": "action: C(x)", "type_name": "action"},
        ],
    }
    insert_tree = clone_tree(tree)
    replace_tree = clone_tree(tree)
    b_node = {"name": "action: B(x)", "type_name": "action"}
    insert_before_name(insert_tree, "action: C(x)", dict(b_node))
    path, _ = resolve_behavior_unit_path(replace_tree, "action: A(x)")
    replace_at_path(replace_tree, path, dict(b_node))
    assert [c["name"] for c in insert_tree["children"]] == [
        "action: A(x)",
        "action: B(x)",
        "action: C(x)",
    ]
    assert [c["name"] for c in replace_tree["children"]] == [
        "action: B(x)",
        "action: C(x)",
    ]
    assert insert_tree != replace_tree


def test_ambiguous_same_name_without_hint_rejects() -> None:
    tree = {
        "name": "sequence: root",
        "type_name": "sequence",
        "children": [
            {"name": "action: A(x)", "type_name": "action"},
            {"name": "action: A(x)", "type_name": "action"},
        ],
    }
    path, reason = resolve_behavior_unit_path(tree, "action: A(x)")
    assert path is None
    assert "ambiguous" in reason


def test_disambiguate_by_child_index_hint() -> None:
    tree = {
        "name": "sequence: root",
        "type_name": "sequence",
        "children": [
            {"name": "action: A(x)", "type_name": "action"},
            {"name": "action: A(x)", "type_name": "action"},
        ],
    }
    path, reason = resolve_behavior_unit_path(
        tree, "action: A(x)", parent_hint="sequence: root", child_index_hint=1
    )
    assert path == (1,)
    replacement = {"name": "action: B(x)", "type_name": "action"}
    replace_at_path(tree, path, replacement)
    assert tree["children"][0]["name"] == "action: A(x)"
    assert tree["children"][1]["name"] == "action: B(x)"


def test_adapter_replace_no_planted_restore() -> None:
    tree = {
        "name": "sequence: root",
        "type_name": "sequence",
        "children": [{"name": "action: A(x)", "type_name": "action"}],
    }
    original = clone_tree(tree)

    def build(interv: ReplayIntervention):
        return {
            "name": f"action: {interv.replacement_behavior}(x)",
            "type_name": "action",
            "metadata": {"constructed_from": "INFERRED_HYPOTHESIS"},
        }

    adapter = DictStructuralAdapter(build_replacement=build)
    interv = ReplayIntervention(
        kind=INT_REPLACE_BEHAVIOR,
        subject="action: A(x)",
        replacement_behavior="B",
        binding={"p": "x"},
    )
    cloned, meta = adapter.clone_and_apply(tree, interv)
    assert tree == original
    assert cloned["children"][0]["name"] == "action: B(x)"
    assert meta["not_planted_reference_restore"] is True


def test_translate_preserves_replacement_behavior() -> None:
    from btrace.shared.causal_evidence import SOURCE_SEMANTIC, CausalEvidenceEntry
    from btrace.shared.executable_replay import translate_entry_to_intervention
    from btrace.shared.semantic_causality import VAR_BEHAVIOR_SELECTION

    hyp = _sub_hyp()
    entry = CausalEvidenceEntry(
        cause_id="c:Hs",
        source=SOURCE_SEMANTIC,
        causal_variables=[
            {
                "variable_type": VAR_BEHAVIOR_SELECTION,
                "subject": hyp.subject,
                "actual_value": hyp.subject,
                "counterfactual_value": "B",
            }
        ],
        subject=hyp.subject,
        hypothesis_id=hyp.hypothesis_id,
        metadata={"hypothesis_type": HYP_SUBSTITUTION},
    )
    interv = translate_entry_to_intervention(entry, hypotheses={hyp.hypothesis_id: hyp})
    assert interv.kind == INT_REPLACE_BEHAVIOR
    assert interv.replacement_behavior == "B"
    assert interv.binding == {"p": "x"}


def test_inmemory_replay_replace_positive() -> None:
    executor = InMemoryCounterfactualExecutor(
        outcomes_by_kind={INT_REPLACE_BEHAVIOR: "SUCCESS"}
    )
    interv = ReplayIntervention(
        kind=INT_REPLACE_BEHAVIOR,
        subject="action: A(x)",
        replacement_behavior="B",
        binding={"p": "x"},
    )
    assert executor.supports(interv)
    result = executor.execute(
        CounterfactualReplayRequest(
            cause_id="c1",
            intervention=interv,
            initial_state={"q": False},
            metadata={"original_mission_outcome": "FAILURE"},
        )
    )
    assert result.intervention_applied
    assert result.mission_outcome == "SUCCESS"
    assert result.insertion_context["operation"] == "REPLACE"


def test_inmemory_replay_replace_negative() -> None:
    executor = InMemoryCounterfactualExecutor(
        outcomes_by_kind={INT_REPLACE_BEHAVIOR: "FAILURE"}
    )
    interv = ReplayIntervention(
        kind=INT_REPLACE_BEHAVIOR,
        subject="action: A(x)",
        replacement_behavior="B",
        binding={"p": "x"},
    )
    result = executor.execute(
        CounterfactualReplayRequest(
            cause_id="c1",
            intervention=interv,
            initial_state={"q": False},
            metadata={"original_mission_outcome": "FAILURE"},
        )
    )
    assert result.mission_outcome == "FAILURE"
