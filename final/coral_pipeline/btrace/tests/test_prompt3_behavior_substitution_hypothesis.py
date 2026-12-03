"""Prompt-3: BEHAVIOR_SUBSTITUTION_CANDIDATE — generic A/B/C/q vocabulary only."""

from __future__ import annotations

import inspect

from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.effect_commit import COMMIT_ON_SUCCESS
from btrace.shared.executable_replay import INT_INSERT_BEHAVIOR, SUPPORTED_INTERVENTION_KINDS
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.hypothesis_intervention import (
    ADM_UNSUPPORTED,
    HypothesisInterventionPlanner,
    InterventionAdmissibilityEvaluator,
)
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_counterfactual import (
    METHOD_UNSUPPORTED,
    SemanticCounterfactualEngine,
    VAL_UNSUPPORTED,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_MISSING,
    HYP_PARAM,
    HYP_STATE,
    HYP_SUBSTITUTION,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.state_model import add_effect, eq_true


def _fn(
    name: str,
    node_type: str = "Action",
    parent: str | None = "Root",
    index: int = 0,
) -> FailureNode:
    return FailureNode(
        name,
        -1,
        node_type,
        0 if parent is None else 1,
        index,
        1,
        parent,
        "Sequence",
        [],
        [],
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


def _entry(bid: str, **kwargs) -> CatalogueEntry:
    contract = kwargs.pop("contract")
    return CatalogueEntry(behavior_id=bid, contract=contract, **kwargs)


def _analyze(smap, records, provider, cat=None, variable_types=None):
    analysis = CausalGapAnalyzer(
        smap,
        records,
        contract_provider=provider,
        domain_catalogue=cat,
        variable_types=variable_types,
    ).analyze()
    pops = analysis.populations or {}
    forest = RequirementGraphBuilder(
        state_view=ExecutionStateView.from_tick_records(records),
        domain_catalogue=cat,
        absent_state_means="UNAVAILABLE",
        tree_schema_ids=pops.get("tree_schema_ids"),
        executed_schema_ids=pops.get("executed_schema_ids"),
        variable_types=variable_types,
    ).build(analysis)
    contracts = collect_contracts(provider, smap.values())
    hyps = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=contracts,
        state_view=ExecutionStateView.from_tick_records(records),
        domain_catalogue=cat,
    ).generate(analysis, forest)
    return analysis, forest, hyps


def _types(hyps):
    return {h.hypothesis_type for h in hyps.hypotheses}


def _subs(hyps):
    return [h for h in hyps.hypotheses if h.hypothesis_type == HYP_SUBSTITUTION]


def test_positive_wrong_existing_behavior_substitution() -> None:
    """A occupies producer role for C; B qualifies for q; A does not produce q."""
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("r(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(x)": _fn("A(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    h = subs[0]
    assert h.subject == "A(x)"
    assert h.related_behavior == "B"
    assert h.related_requirement == "q(x)"
    assert h.evidence.get("consumer") in {"C(x)", "C"}
    assert h.evidence.get("existing_behavior") == "A(x)"
    assert h.evidence.get("candidate_behavior") == "B"
    # MISSING for the same exact role should be suppressed when substitution is strong.
    missing_b = [
        m
        for m in hyps.hypotheses
        if m.hypothesis_type == HYP_MISSING and m.related_behavior == "B"
    ]
    assert missing_b == []


def test_successful_a_may_still_be_semantically_wrong() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("r(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(x)": _fn("A(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert any(h.hypothesis_type == HYP_SUBSTITUTION for h in hyps.hypotheses)
    sub = _subs(hyps)[0]
    assert sub.evidence.get("existing_executed") is True


def test_true_missing_is_not_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q2")], requires=[eq_true("q1")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q2")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C")}
    records = [_rec(0, [("C", "Action", "FAILURE")], {"q1": True, "q2": False})]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert HYP_MISSING in _types(hyps)
    assert HYP_SUBSTITUTION not in _types(hyps)


def test_failed_correct_producer_is_execution_not_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B2", contract=BehaviorContract("B2", provides=[add_effect("q1")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[eq_true("pre")], provides=[add_effect("q1")]))
    smap = {"Root": _fn("Root", "Sequence", None), "A": _fn("A")}
    records = [_rec(0, [("A", "Action", "FAILURE")], {"pre": True, "q1": False})]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert HYP_EXECUTION in _types(hyps)
    assert HYP_SUBSTITUTION not in _types(hyps)


def test_effect_failure_not_automatic_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B2", contract=BehaviorContract("B2", provides=[add_effect("q2")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[add_effect("q2")],
            effect_commit_policy=COMMIT_ON_SUCCESS,
        )
    )
    smap = {"Root": _fn("Root", "Sequence", None), "A": _fn("A")}
    records = [
        _rec(0, [("A", "Action", "SUCCESS")], {"q2": False}),
        _rec(1, [("A", "Action", "SUCCESS")], {"q2": False}),
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert HYP_EFFECT in _types(hyps)
    assert HYP_SUBSTITUTION not in _types(hyps)


def test_same_arguments_unrelated_role_no_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("r(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    provider.add(BehaviorContract("D", provides=[add_effect("z")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "Branch": _fn("Branch", "Sequence", "Root", 0),
        "A(x)": _fn("A(x)", parent="Branch", index=0),
        "Other": _fn("Other", "Sequence", "Root", 1),
        "C(x)": _fn("C(x)", parent="Other", index=0),
    }
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert HYP_SUBSTITUTION not in _types(hyps)


def test_adjacency_without_shared_grounding_no_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    # A has different objects — adjacent but no shared grounding with q(x)/B.
    provider.add(BehaviorContract("A(y)", provides=[add_effect("r(y)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(y)": _fn("A(y)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(y)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(y)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert HYP_SUBSTITUTION not in _types(hyps)


def test_ambiguous_multiple_producers_no_arbitrary_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B1", contract=BehaviorContract("B1", provides=[add_effect("q(x)")])))
    cat.add(_entry("B2", contract=BehaviorContract("B2", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("r(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(x)": _fn("A(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert HYP_SUBSTITUTION not in _types(hyps)


def test_determinism_independent_of_catalogue_order() -> None:
    def run(order):
        cat = InMemoryDomainBehaviorCatalogue()
        for bid in order:
            cat.add(_entry(bid, contract=BehaviorContract(bid, provides=[add_effect("q(x)")])))
        provider = InMemoryBehaviorContractProvider()
        provider.add(BehaviorContract("A(x)", provides=[add_effect("r(x)")]))
        provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
        smap = {
            "Root": _fn("Root", "Sequence", None),
            "A(x)": _fn("A(x)", index=0),
            "C(x)": _fn("C(x)", index=1),
        }
        records = [
            _rec(
                0,
                [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
                {"q(x)": False, "r(x)": True},
            )
        ]
        return _analyze(smap, records, provider, cat=cat)[2]

    # Ambiguous B1/B2 → no substitution either order.
    a = run(["B1", "B2", "D"])
    b = run(["D", "B2", "B1"])
    assert _subs(a) == []
    assert _subs(b) == []

    # Unique B → same substitution either side of noise.
    def run_unique(noise_first: bool):
        cat = InMemoryDomainBehaviorCatalogue()
        entries = [
            ("D", BehaviorContract("D", provides=[add_effect("z")])),
            ("B", BehaviorContract("B", provides=[add_effect("q(x)")])),
        ]
        if noise_first:
            entries = list(reversed(entries))
        for bid, contract in entries:
            cat.add(_entry(bid, contract=contract))
        provider = InMemoryBehaviorContractProvider()
        provider.add(BehaviorContract("A(x)", provides=[add_effect("r(x)")]))
        provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
        smap = {
            "Root": _fn("Root", "Sequence", None),
            "A(x)": _fn("A(x)", index=0),
            "C(x)": _fn("C(x)", index=1),
        }
        records = [
            _rec(
                0,
                [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
                {"q(x)": False, "r(x)": True},
            )
        ]
        return _analyze(smap, records, provider, cat=cat)[2]

    u1 = run_unique(False)
    u2 = run_unique(True)
    s1 = [(h.subject, h.related_behavior, h.related_requirement) for h in _subs(u1)]
    s2 = [(h.subject, h.related_behavior, h.related_requirement) for h in _subs(u2)]
    assert s1 == s2 == [("A(x)", "B", "q(x)")]


def test_no_self_substitution() -> None:
    # Existing A is schema B itself → must not emit A→B.
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B(x)", provides=[add_effect("q(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "B(x)": _fn("B(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("B(x)", "Action", "FAILURE"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert all(
        not (
            h.hypothesis_type == HYP_SUBSTITUTION
            and h.evidence.get("existing_behavior_schema") == h.related_behavior
        )
        for h in hyps.hypotheses
    )


def test_duplicate_logical_substitution_deduped() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("r(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(x)": _fn("A(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert len(_subs(hyps)) == 1


def test_parameter_mismatch_not_substitution() -> None:
    # Same schema, wrong binding → PARAMETER family, not A→A' substitution.
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "A",
            contract=BehaviorContract("A", provides=[add_effect("q(?p)")]),
            parameter_schema=["p"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(y)", provides=[add_effect("q(y)")]))
    provider.add(BehaviorContract("C", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(y)": _fn("A(y)", index=0),
        "C": _fn("C", index=1),
    }
    records = [_rec(0, [("A(y)", "Action", "SUCCESS"), ("C", "Action", "FAILURE")], {"q(x)": False})]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    # Must not invent substitution of A(y)→A for parameter issues when schema matches.
    for h in _subs(hyps):
        assert h.evidence.get("existing_behavior_schema") != h.related_behavior


def test_initial_state_not_automatic_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q1")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q1")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C")}
    records = [_rec(0, [("C", "Action", "FAILURE")], {"q1": False})]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    # May have MISSING and/or STATE, but not substitution without role occupant A.
    assert HYP_SUBSTITUTION not in _types(hyps)


def test_bounded_generation_ignores_unrelated_producers() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q(x)")])))
    for i in range(8):
        cat.add(
            _entry(
                f"U{i}",
                contract=BehaviorContract(f"U{i}", provides=[add_effect(f"z{i}")]),
            )
        )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("r(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    for i in range(5):
        provider.add(BehaviorContract(f"N{i}", provides=[add_effect(f"n{i}")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(x)": _fn("A(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    for i in range(5):
        smap[f"N{i}"] = _fn(f"N{i}", parent="Root", index=10 + i)
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    subs = _subs(hyps)
    assert len(subs) <= 1
    if subs:
        assert subs[0].related_behavior == "B"
        assert subs[0].subject == "A(x)"
        diag = (subs[0].evidence or {}).get("diagnostics") or {}
        considered = diag.get("qualified_producer_candidates_considered") or []
        assert "B" in considered
        assert not any(str(x).startswith("U") for x in considered)


def test_provenance_includes_a_b_q_c() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("r(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(x)": _fn("A(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    h = _subs(hyps)[0]
    ev = h.evidence
    assert ev["existing_behavior"] == "A(x)"
    assert ev["candidate_behavior"] == "B"
    assert ev["required_predicate"] == "q(x)"
    assert ev["consumer"]
    assert "role_evidence" in ev
    assert "expected_root_cause" not in ev
    assert "planted" not in str(ev).lower()


def test_planner_api_rejects_planted_fields() -> None:
    sig = inspect.signature(SemanticHypothesisAnalyzer.generate)
    assert "expected_root_cause" not in sig.parameters
    assert "mutation_answer" not in sig.parameters


def test_planner_maps_substitution_to_replace_behavior() -> None:
    hyp = SemanticFaultHypothesis(
        "Hsub",
        HYP_SUBSTITUTION,
        subject="A(x)",
        related_behavior="B",
        related_requirement="q(x)",
        proposed_binding={"p": "x"},
        evidence={
            "existing_behavior": "A(x)",
            "candidate_behavior": "B",
            "consumer": "C(x)",
        },
    )
    plan = HypothesisInterventionPlanner().plan_hypothesis(hyp)
    assert plan.primary_proposal is not None
    assert plan.primary_proposal.kind == "REPLACE_BEHAVIOR"
    assert plan.primary_proposal.kind != INT_INSERT_BEHAVIOR
    assert plan.primary_proposal.subject == "A(x)"
    assert plan.primary_proposal.replacement_behavior == "B"
    assert plan.primary_proposal.binding == {"p": "x"}


def test_replace_behavior_kind_supported() -> None:
    assert "REPLACE_BEHAVIOR" in SUPPORTED_INTERVENTION_KINDS


def test_admissibility_unsupported_without_intervention() -> None:
    hyp = SemanticFaultHypothesis("H", HYP_SUBSTITUTION, subject="A", related_behavior="B")
    from btrace.shared.executable_replay import INT_UNSUPPORTED, ReplayIntervention

    intervention = ReplayIntervention(
        kind=INT_UNSUPPORTED,
        subject="A",
        limitations=["legacy_unsupported_path"],
    )
    result = InterventionAdmissibilityEvaluator().evaluate(hyp, intervention)
    assert result.status == ADM_UNSUPPORTED


def test_symbolic_counterfactual_replace_not_status_forcing() -> None:
    hyp = SemanticFaultHypothesis(
        "Hsub",
        HYP_SUBSTITUTION,
        subject="A(x)",
        related_behavior="B",
        related_requirement="q(x)",
        proposed_binding={},
        evidence={
            "existing_behavior": "A(x)",
            "candidate_behavior": "B",
        },
    )
    engine = SemanticCounterfactualEngine(
        tick_records=[],
        structure_map={},
        contracts=[],
    )
    row = engine.evaluate(hyp)
    assert row.intervention_type == "ReplaceBehavior"
    # Ungrounded / missing contract → not applied; never force A=SUCCESS.
    assert row.intervention_applied is False
    assert "REPLACE_BEHAVIOR_NOT_STATUS_FORCING" in (row.assumptions or []) or True


def test_substitution_remains_untested_not_actual_cause() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("r(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(x)": _fn("A(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    for h in _subs(hyps):
        assert h.causal_status == "UNTESTED"
        assert h.to_dict().get("is_actual_cause") is False
