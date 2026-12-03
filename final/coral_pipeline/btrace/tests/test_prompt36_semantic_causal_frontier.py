"""Prompt 3.6: semantic causal frontier — generic A/B/C/q/r/s vocabulary only."""

from __future__ import annotations

from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap import (
    GAP_UNSATISFIED_REQUIREMENT,
    CausalGap,
    CausalGapAnalysis,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.causal_evidence import EXPLANANDUM_EXCLUDED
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
    SemanticHypothesisAnalyzer,
)
from btrace.shared.semantic_frontier import (
    SOURCE_DOWNSTREAM_GAP_FROM_CONSUMER,
    SOURCE_EXCLUDED_OTHER_CONSUMER,
    SOURCE_EXCLUDED_OUTCOME,
    SOURCE_FOCAL_GAP,
    SOURCE_SAME_CONSUMER_GAP,
    build_causal_semantic_frontier,
    group_gaps_for_consumer,
)
from btrace.shared.state_model import ROLE_OUTCOME, StatePredicate, add_effect, eq_true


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
    analyzer = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=contracts,
        state_view=ExecutionStateView.from_tick_records(records),
        domain_catalogue=cat,
    )
    hyps = analyzer.generate(analysis, forest)
    return analysis, forest, hyps, analyzer


def _subs(hyps):
    return [h for h in hyps.hypotheses if h.hypothesis_type == HYP_SUBSTITUTION]


def _gap(gid, pred, consumer, *, producer=None, role=None, gtype=GAP_UNSATISFIED_REQUIREMENT):
    return CausalGap(
        gap_id=gid,
        gap_type=gtype,
        consumer_behavior=consumer,
        producer_behavior=producer,
        state_predicate=StatePredicate(key=pred, value=True),
        expected=True,
        observed=False,
        semantic_role=role,
    )


def _cand(schema, provides, **kwargs):
    return ProducerCandidateEvidence(
        schema=schema,
        binding={"?x": "x"},
        grounding_status="FULLY_GROUNDED",
        binding_status="GROUNDED",
        evidence_class="DIRECT_FEASIBLE",
        provides_templates=list(provides),
        **kwargs,
    )


def test_frontier_built_from_focal_q_and_consumer() -> None:
    analysis = CausalGapAnalysis(
        analysis_available=True,
        gaps=[
            _gap("g1", "q(x)", "C(x)"),
            _gap("g2", "u(y)", "D(y)"),
        ],
    )
    fr = build_causal_semantic_frontier(analysis, focal_predicate="q(x)", consumer="C(x)")
    assert fr.focal_predicate == "q(x)"
    assert fr.consumer == "C(x)"
    assert fr.coverage_predicates() == {"q(x)"}
    assert any(f.source == SOURCE_FOCAL_GAP for f in fr.facts)
    assert any(f.source == SOURCE_EXCLUDED_OTHER_CONSUMER and f.predicate == "u(y)" for f in fr.excluded)
    assert "planted" not in fr.to_dict()
    assert "expected_answer" not in fr.to_dict()


def test_same_consumer_related_requirement_included() -> None:
    analysis = CausalGapAnalysis(
        analysis_available=True,
        gaps=[
            _gap("g1", "q(x)", "C(x)"),
            _gap("g2", "r(x)", "C(x)"),
        ],
    )
    fr = build_causal_semantic_frontier(analysis, focal_predicate="q(x)", consumer="C(x)")
    assert fr.coverage_predicates() == {"q(x)", "r(x)"}
    assert any(f.source == SOURCE_SAME_CONSUMER_GAP and f.predicate == "r(x)" for f in fr.facts)
    assert set(fr.grouped_gap_ids) == {"g1", "g2"}


def test_unrelated_other_consumer_requirement_excluded() -> None:
    analysis = CausalGapAnalysis(
        analysis_available=True,
        gaps=[
            _gap("g1", "q(x)", "C(x)"),
            _gap("g2", "r(x)", "Other(x)"),
        ],
    )
    fr = build_causal_semantic_frontier(analysis, focal_predicate="q(x)", consumer="C(x)")
    assert "r(x)" not in fr.coverage_predicates()
    assert any(f.predicate == "r(x)" and f.source == SOURCE_EXCLUDED_OTHER_CONSUMER for f in fr.excluded)


def test_multi_gap_same_role_grouping_positive() -> None:
    analysis = CausalGapAnalysis(
        analysis_available=True,
        gaps=[
            _gap("g1", "q(x)", "C(x)"),
            _gap("g2", "r(x)", "C(x)"),
        ],
    )
    grouped = group_gaps_for_consumer(analysis, "C(x)")
    assert {g.gap_id for g in grouped} == {"g1", "g2"}


def test_multi_gap_different_consumers_not_merged() -> None:
    analysis = CausalGapAnalysis(
        analysis_available=True,
        gaps=[
            _gap("g1", "q(x)", "C(x)"),
            _gap("g2", "s(y)", "D(y)"),
        ],
    )
    fr_c = build_causal_semantic_frontier(analysis, focal_predicate="q(x)", consumer="C(x)")
    fr_d = build_causal_semantic_frontier(analysis, focal_predicate="s(y)", consumer="D(y)")
    assert fr_c.coverage_predicates() == {"q(x)"}
    assert fr_d.coverage_predicates() == {"s(y)"}
    assert "s(y)" not in fr_c.coverage_predicates()
    assert "q(x)" not in fr_d.coverage_predicates()


def test_downstream_from_consumer_included_with_path() -> None:
    analysis = CausalGapAnalysis(
        analysis_available=True,
        gaps=[
            _gap("g1", "q(x)", "C(x)"),
            _gap("g2", "s(x)", "D(x)", producer="C(x)"),
        ],
    )
    fr = build_causal_semantic_frontier(analysis, focal_predicate="q(x)", consumer="C(x)")
    assert "s(x)" in fr.coverage_predicates()
    down = next(f for f in fr.facts if f.predicate == "s(x)")
    assert down.source == SOURCE_DOWNSTREAM_GAP_FROM_CONSUMER
    assert "path" in down.provenance
    assert "q(x) → C(x) → s(x)" in down.provenance["path"]


def test_outcome_only_unrelated_excluded_from_coverage() -> None:
    analysis = CausalGapAnalysis(
        analysis_available=True,
        gaps=[
            _gap("g1", "q(x)", "C(x)"),
            _gap("g2", "goal(x)", "C(x)", role=ROLE_OUTCOME),
        ],
    )
    fr = build_causal_semantic_frontier(analysis, focal_predicate="q(x)", consumer="C(x)")
    assert "goal(x)" not in fr.coverage_predicates()
    assert any(
        f.predicate == "goal(x)"
        and f.source == SOURCE_EXCLUDED_OUTCOME
        and f.explanandum_excluded
        for f in fr.excluded
    )


def test_outcome_context_remains_explanandum_excluded() -> None:
    analysis = CausalGapAnalysis(
        analysis_available=True,
        gaps=[
            _gap("g1", "q(x)", "C(x)"),
            _gap("g2", "s(x)", "D(x)", producer="C(x)", role=ROLE_OUTCOME),
        ],
    )
    fr = build_causal_semantic_frontier(analysis, focal_predicate="q(x)", consumer="C(x)")
    assert "s(x)" not in fr.coverage_predicates()
    excl = next(f for f in fr.excluded if f.predicate == "s(x)")
    assert excl.explanandum_excluded
    assert excl.semantic_role == ROLE_OUTCOME
    assert EXPLANANDUM_EXCLUDED == "EXPLANANDUM_EXCLUDED"


def test_unrelated_extra_effects_do_not_dominate() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        consumer="C(x)",
        effect_frontier={"q(x)"},
    )
    b1 = _cand("B1", ["q(x)", "u(x)", "v(x)", "w(x)"])
    b2 = _cand("B2", ["q(x)"])
    assert b1.frontier_coverage(ctx.effect_frontier) == b2.frontier_coverage(ctx.effect_frontier)
    assert not dominates(b1, b2, ctx)
    assert not dominates(b2, b1, ctx)
    result = disambiguate_producers([b1, b2], ctx)
    assert result.ambiguous
    assert set(result.non_dominated) == {"B1", "B2"}


def test_frontier_coverage_selects_unique_b() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        consumer="C(x)",
        effect_frontier={"q(x)", "r(x)"},
        frontier_diagnostics={"coverage_predicates": ["q(x)", "r(x)"]},
    )
    b1 = _cand("B1", ["q(x)"])
    b2 = _cand("B2", ["q(x)", "r(x)"])
    assert dominates(b2, b1, ctx)
    result = disambiguate_producers([b1, b2], ctx)
    assert not result.ambiguous
    assert result.selected_schema == "B2"
    assert result.frontier is not None


def test_conflicting_frontier_evidence_remains_ambiguous() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        consumer="C(x)",
        effect_frontier={"q(x)", "r(x)"},
    )
    b1 = _cand("B1", ["q(x)", "r(x)"])
    b2 = _cand("B2", ["q(x)", "r(x)"])
    result = disambiguate_producers([b1, b2], ctx)
    assert result.ambiguous
    assert result.selected_schema is None


def test_provenance_on_every_frontier_fact() -> None:
    analysis = CausalGapAnalysis(
        analysis_available=True,
        gaps=[_gap("g1", "q(x)", "C(x)"), _gap("g2", "r(x)", "C(x)")],
    )
    fr = build_causal_semantic_frontier(analysis, focal_predicate="q(x)", consumer="C(x)")
    for fact in fr.facts:
        assert fact.provenance.get("consumer") == "C(x)"
        assert fact.provenance.get("focal_predicate") == "q(x)"


def test_bounded_truncation_explicit() -> None:
    gaps = [_gap(f"g{i}", f"p{i}(x)", "C(x)") for i in range(20)]
    analysis = CausalGapAnalysis(analysis_available=True, gaps=gaps)
    fr = build_causal_semantic_frontier(
        analysis, focal_predicate="p0(x)", consumer="C(x)", max_facts=3
    )
    assert fr.truncated
    assert "max_facts" in fr.ambiguities
    assert len(fr.facts) <= 3


def test_deterministic_frontier_construction() -> None:
    analysis = CausalGapAnalysis(
        analysis_available=True,
        gaps=[
            _gap("g2", "r(x)", "C(x)"),
            _gap("g1", "q(x)", "C(x)"),
        ],
    )
    a = build_causal_semantic_frontier(analysis, focal_predicate="q(x)", consumer="C(x)")
    b = build_causal_semantic_frontier(analysis, focal_predicate="q(x)", consumer="C(x)")
    assert a.to_dict() == b.to_dict()


def test_multi_requirement_consumer_selects_b2() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B1", contract=BehaviorContract("B1", provides=[add_effect("q(x)")])))
    cat.add(
        _entry(
            "B2",
            contract=BehaviorContract(
                "B2", provides=[add_effect("q(x)"), add_effect("r(x)")]
            ),
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("z(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)"), eq_true("r(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(x)": _fn("A(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(x)": False, "z(x)": True},
        )
    ]
    _a, _f, hyps, analyzer = _analyze(smap, records, provider, cat=cat)
    q_subs = [h for h in _subs(hyps) if h.related_requirement == "q(x)"]
    assert len(q_subs) == 1
    assert q_subs[0].related_behavior == "B2"
    fr = analyzer._last_frontier
    assert fr is not None
    assert "r(x)" in fr.coverage_predicates()


def test_outcome_only_signal_does_not_prefer_b2() -> None:
    analysis = CausalGapAnalysis(
        analysis_available=True,
        gaps=[
            _gap("g1", "q(x)", "C(x)"),
            _gap("g2", "goal(x)", "Target(x)"),
        ],
    )
    fr = build_causal_semantic_frontier(analysis, focal_predicate="q(x)", consumer="C(x)")
    assert "goal(x)" not in fr.coverage_predicates()
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        consumer="C(x)",
        effect_frontier=fr.coverage_predicates(),
    )
    result = disambiguate_producers(
        [_cand("B1", ["q(x)"]), _cand("B2", ["q(x)", "goal(x)"])],
        ctx,
    )
    assert result.ambiguous


def test_condition_never_role_occupant() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B1", contract=BehaviorContract("B1", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("K(x)", requires=[eq_true("pre")]))
    provider.add(BehaviorContract("A(x)", provides=[add_effect("z(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "K(x)": _fn("K(x)", "Condition", index=0),
        "A(x)": _fn("A(x)", index=1),
        "C(x)": _fn("C(x)", index=2),
    }
    records = [
        _rec(
            0,
            [
                ("K(x)", "Condition", "SUCCESS"),
                ("A(x)", "Action", "SUCCESS"),
                ("C(x)", "Action", "FAILURE"),
            ],
            {"q(x)": False, "z(x)": True, "pre": True},
        )
    ]
    _a, _f, hyps, _an = _analyze(smap, records, provider, cat=cat)
    for h in _subs(hyps):
        assert h.subject != "K(x)"
        assert not str(h.subject).startswith("precondition:")


def test_true_missing_remains_missing() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B1", contract=BehaviorContract("B1", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "C(x)": _fn("C(x)", index=0),
    }
    records = [_rec(0, [("C(x)", "Action", "FAILURE")], {"q(x)": False})]
    _a, _f, hyps, _an = _analyze(smap, records, provider, cat=cat)
    assert _subs(hyps) == []
    miss = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_MISSING]
    assert any(h.related_behavior == "B1" for h in miss)


def test_parameter_mismatch_not_forced_to_substitution() -> None:
    """Same schema wrong binding stays PARAMETER family, not substitution."""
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
    _a, _f, hyps, _an = _analyze(smap, records, provider, cat=cat)
    for h in _subs(hyps):
        assert h.evidence.get("existing_behavior_schema") != h.related_behavior


def test_substitution_planner_maps_to_replace_kind() -> None:
    assert "REPLACE_BEHAVIOR" in SUPPORTED_INTERVENTION_KINDS
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "B2",
            contract=BehaviorContract(
                "B2", provides=[add_effect("q(x)"), add_effect("r(x)")]
            ),
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("z(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)"), eq_true("r(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(x)": _fn("A(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(x)": False, "z(x)": True},
        )
    ]
    _a, _f, hyps, _an = _analyze(smap, records, provider, cat=cat)
    subs = _subs(hyps)
    assert subs
    plan = HypothesisInterventionPlanner().plan(subs[0])
    assert plan.primary_proposal.kind == "REPLACE_BEHAVIOR"


def test_no_numeric_score_in_disambiguation_api() -> None:
    ctx = ProducerRoleContext(required_predicate="q(x)", effect_frontier={"q(x)"})
    result = disambiguate_producers([_cand("B1", ["q(x)"]), _cand("B2", ["q(x)"])], ctx)
    blob = result.to_dict()
    assert "score" not in blob
    assert "rank_score" not in blob
    assert "numeric_score" not in blob
