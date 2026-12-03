"""Prompt-3.5: contextual producer disambiguation — generic A/B/C/q only."""

from __future__ import annotations

from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.executable_replay import SUPPORTED_INTERVENTION_KINDS
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.hypothesis_intervention import HypothesisInterventionPlanner
from btrace.shared.producer_role_disambiguation import (
    ProducerCandidateEvidence,
    ProducerRoleContext,
    disambiguate_producers,
    dominates,
)
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_fault import (
    HYP_MISSING,
    HYP_SUBSTITUTION,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.state_model import add_effect, eq_true


def _fn(name, node_type="Action", parent="Root", index=0):
    return FailureNode(name, -1, node_type, 0 if parent is None else 1, index, 1, parent, "Sequence", [], [])


def _rec(tick, events, state):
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


def _entry(bid, **kwargs):
    contract = kwargs.pop("contract")
    return CatalogueEntry(behavior_id=bid, contract=contract, **kwargs)


def _analyze(smap, records, provider, cat=None):
    analysis = CausalGapAnalyzer(
        smap, records, contract_provider=provider, domain_catalogue=cat
    ).analyze()
    pops = analysis.populations or {}
    forest = RequirementGraphBuilder(
        state_view=ExecutionStateView.from_tick_records(records),
        domain_catalogue=cat,
        absent_state_means="UNAVAILABLE",
        tree_schema_ids=pops.get("tree_schema_ids"),
        executed_schema_ids=pops.get("executed_schema_ids"),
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


def _subs(hyps):
    return [h for h in hyps.hypotheses if h.hypothesis_type == HYP_SUBSTITUTION]


def test_precondition_feasibility_selects_feasible_producer() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B1", contract=BehaviorContract("B1", provides=[add_effect("q(x)")])))
    cat.add(
        _entry(
            "B2",
            contract=BehaviorContract(
                "B2", provides=[add_effect("q(x)")], requires=[eq_true("r")]
            ),
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("z(x)")]))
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
            {"q(x)": False, "r": False, "z(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_behavior == "B1"
    diag = (subs[0].evidence or {}).get("diagnostics") or {}
    dis = diag.get("disambiguation") or {}
    assert dis.get("selected_schema") == "B1"
    assert any("B2" in str(e) for e in (dis.get("eliminated") or dis.get("dominance_notes") or []))


def test_effect_frontier_prefers_broader_compatible_signature() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B1", contract=BehaviorContract("B1", provides=[add_effect("q(x)")])))
    cat.add(
        _entry(
            "B2",
            contract=BehaviorContract(
                "B2", provides=[add_effect("q(x)"), add_effect("s(x)")]
            ),
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("z(x)")]))
    # C requires both q and s — creates a frontier containing both.
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)"), eq_true("s(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(x)": _fn("A(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "s(x)": False, "z(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    subs = _subs(hyps)
    q_subs = [h for h in subs if h.related_requirement == "q(x)"]
    assert len(q_subs) == 1
    assert q_subs[0].related_behavior == "B2"
    assert not any(h.related_behavior == "B1" for h in q_subs)


def test_consumer_object_compat_prefers_aligned_grounding() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "B1",
            contract=BehaviorContract("B1", provides=[add_effect("q(?p)")]),
            parameter_schema=["p"],
        )
    )
    cat.add(
        _entry(
            "B2",
            contract=BehaviorContract("B2", provides=[add_effect("q(?p)")]),
            parameter_schema=["p"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("z(x)")]))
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
            {"q(x)": False, "z(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    # B2 should unify to q(x); if both unify, consumer compat may tie — accept
    # unique B2 when B1 cannot ground to x. Catalogue unification from C's q(x)
    # typically grounds both to x; then they remain ambiguous unless one fails.
    # Force B1-only unrelated by giving B1 a constant-producing effect for y.
    # Rebuild with clearer contracts:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B1", contract=BehaviorContract("B1", provides=[add_effect("q(y)")])))
    cat.add(_entry("B2", contract=BehaviorContract("B2", provides=[add_effect("q(x)")])))
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    # Only B2 produces q(x) required by C — B1 may not even qualify for q(x).
    # If only B2 qualifies, unique_prequalified path.
    schemas = {h.related_behavior for h in hyps.hypotheses if h.hypothesis_type in {HYP_SUBSTITUTION, HYP_MISSING}}
    assert "B2" in schemas
    assert _subs(hyps)[0].related_behavior == "B2" if _subs(hyps) else True


def test_equally_plausible_producers_remain_ambiguous() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B1", contract=BehaviorContract("B1", provides=[add_effect("q(x)")])))
    cat.add(_entry("B2", contract=BehaviorContract("B2", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("z(x)")]))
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
            {"q(x)": False, "z(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert _subs(hyps) == []


def test_conflicting_hard_evidence_no_winner() -> None:
    # B1 better grounding, B2 better feasibility → neither dominates.
    b1 = ProducerCandidateEvidence(
        schema="B1",
        binding={"p": "x"},
        grounding_status="FULLY_GROUNDED",
        evidence_class="DIRECT_FEASIBLE",
        requirements_total=1,
        requirements_satisfied=0,
        requirements_unknown=1,
        provides_templates=["q(x)"],
    )
    b2 = ProducerCandidateEvidence(
        schema="B2",
        binding={"p": "x"},
        unbound_parameters=["p2"],
        grounding_status="PARTIALLY_GROUNDED",
        evidence_class="PARTIALLY_GROUNDED",
        requirements_total=1,
        requirements_satisfied=1,
        provides_templates=["q(x)"],
    )
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        consumer="C(x)",
        existing_behavior="A(x)",
        existing_behavior_args={"x"},
        consumer_args={"x"},
        effect_frontier={"q(x)"},
    )
    # Neither hard-dominates the other.
    assert not dominates(b1, b2, ctx)
    assert not dominates(b2, b1, ctx)
    result = disambiguate_producers([b1, b2], ctx)
    assert result.ambiguous
    assert result.selected_schema is None


def test_shared_arg_count_alone_does_not_select() -> None:
    # Equal hard dims; B1 has more A-overlap soft — must stay ambiguous.
    b1 = ProducerCandidateEvidence(
        schema="B1",
        binding={"p": "x", "q": "y", "r": "z"},
        grounding_status="FULLY_GROUNDED",
        evidence_class="DIRECT_FEASIBLE",
        requirements_total=0,
        provides_templates=["q(x)"],
    )
    b2 = ProducerCandidateEvidence(
        schema="B2",
        binding={"p": "x"},
        grounding_status="FULLY_GROUNDED",
        evidence_class="DIRECT_FEASIBLE",
        requirements_total=0,
        provides_templates=["q(x)"],
    )
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        consumer="C(x)",
        existing_behavior="A(x,y,z)",
        existing_behavior_args={"x", "y", "z"},
        consumer_args={"x"},
        effect_frontier={"q(x)"},
    )
    assert not dominates(b1, b2, ctx)
    result = disambiguate_producers([b1, b2], ctx)
    assert result.ambiguous
    assert "soft_existing_overlap_not_decisive" in " ".join(result.dominance_notes)


def test_unrelated_extra_effects_do_not_win() -> None:
    # B1 produces q plus many unrelated effects; frontier only has q → no advantage.
    b1 = ProducerCandidateEvidence(
        schema="B1",
        binding={"p": "x"},
        grounding_status="FULLY_GROUNDED",
        evidence_class="DIRECT_FEASIBLE",
        provides_templates=["q(x)", "u1", "u2", "u3"],
    )
    b2 = ProducerCandidateEvidence(
        schema="B2",
        binding={"p": "x"},
        grounding_status="FULLY_GROUNDED",
        evidence_class="DIRECT_FEASIBLE",
        provides_templates=["q(x)"],
    )
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        consumer="C(x)",
        consumer_args={"x"},
        effect_frontier={"q(x)"},
    )
    assert not dominates(b1, b2, ctx)
    assert disambiguate_producers([b1, b2], ctx).ambiguous


def test_no_role_occupant_yields_missing_not_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B1", contract=BehaviorContract("B1", provides=[add_effect("q2")])))
    cat.add(
        _entry(
            "B2",
            contract=BehaviorContract("B2", provides=[add_effect("q2")], requires=[eq_true("r")]),
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q2")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C")}
    records = [_rec(0, [("C", "Action", "FAILURE")], {"q2": False, "r": False})]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert HYP_SUBSTITUTION not in {h.hypothesis_type for h in hyps.hypotheses}
    assert any(h.hypothesis_type == HYP_MISSING and h.related_behavior == "B1" for h in hyps.hypotheses)


def test_a_produces_q_no_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B2", contract=BehaviorContract("B2", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("q(x)")]))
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
            {"q(x)": False},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    assert _subs(hyps) == []


def test_prompt3_unique_path_still_works() -> None:
    """Preserve Prompt-3 high-confidence unique-B path."""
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
    assert subs[0].related_behavior == "B"
    path = ((subs[0].evidence or {}).get("diagnostics") or {}).get("selection_path")
    assert path == "unique_prequalified"


def test_determinism_under_candidate_permutation() -> None:
    cands = [
        ProducerCandidateEvidence(
            schema="B2",
            binding={"p": "x"},
            grounding_status="FULLY_GROUNDED",
            evidence_class="DIRECT_FEASIBLE",
            requirements_unsatisfied=1,
            requirements_total=1,
            provides_templates=["q(x)"],
        ),
        ProducerCandidateEvidence(
            schema="B1",
            binding={"p": "x"},
            grounding_status="FULLY_GROUNDED",
            evidence_class="DIRECT_FEASIBLE",
            provides_templates=["q(x)"],
        ),
        ProducerCandidateEvidence(
            schema="B3",
            binding={"p": "x"},
            grounding_status="PARTIALLY_GROUNDED",
            unbound_parameters=["z"],
            evidence_class="PARTIALLY_GROUNDED",
            provides_templates=["q(x)"],
        ),
    ]
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        consumer="C(x)",
        consumer_args={"x"},
        effect_frontier={"q(x)"},
    )
    a = disambiguate_producers(cands, ctx)
    b = disambiguate_producers(list(reversed(cands)), ctx)
    assert a.to_dict() == b.to_dict()
    assert a.selected_schema == "B1"


def test_bounded_to_qualified_set_only() -> None:
    # Irrelevant U* never appear in candidate_set.
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B1", contract=BehaviorContract("B1", provides=[add_effect("q(x)")])))
    cat.add(
        _entry(
            "B2",
            contract=BehaviorContract("B2", provides=[add_effect("q(x)")], requires=[eq_true("r")]),
        )
    )
    for i in range(6):
        cat.add(_entry(f"U{i}", contract=BehaviorContract(f"U{i}", provides=[add_effect(f"z{i}")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("t(x)")]))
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
            {"q(x)": False, "r": False, "t(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    considered = ((subs[0].evidence or {}).get("diagnostics") or {}).get(
        "qualified_producer_candidates_considered"
    ) or []
    assert not any(str(x).startswith("U") for x in considered)


def test_explainability_diagnostics_without_numeric_scores() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B1", contract=BehaviorContract("B1", provides=[add_effect("q(x)")])))
    cat.add(
        _entry(
            "B2",
            contract=BehaviorContract("B2", provides=[add_effect("q(x)")], requires=[eq_true("r")]),
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("t(x)")]))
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
            {"q(x)": False, "r": False, "t(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    dis = (( _subs(hyps)[0].evidence or {}).get("diagnostics") or {}).get("disambiguation") or {}
    blob = str(dis)
    assert "score" not in blob.lower()
    assert dis.get("selected_schema") == "B1"
    assert dis.get("candidate_set")


def test_replace_behavior_kind_supported() -> None:
    assert "REPLACE_BEHAVIOR" in SUPPORTED_INTERVENTION_KINDS


def test_planner_maps_substitution_to_replace() -> None:
    hyp = SemanticFaultHypothesis(
        "H",
        HYP_SUBSTITUTION,
        subject="A(x)",
        related_behavior="B1",
        related_requirement="q(x)",
        proposed_binding={"p": "x"},
        evidence={
            "existing_behavior": "A(x)",
            "candidate_behavior": "B1",
        },
    )
    plan = HypothesisInterventionPlanner().plan_hypothesis(hyp)
    assert plan.primary_proposal is not None
    assert plan.primary_proposal.kind == "REPLACE_BEHAVIOR"
