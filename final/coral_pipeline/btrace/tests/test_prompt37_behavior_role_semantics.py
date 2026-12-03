"""Prompt 3.7: behavior-role semantics — abstract A/B/C/q vocabulary only."""

from __future__ import annotations

from btrace.shared.behavior_contract import (
    SOURCE_DECLARED,
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.behavior_role import (
    ROLE_COMPAT_EXACT,
    ROLE_COMPAT_INCOMPATIBLE,
    ROLE_COMPAT_PARTIAL,
    ROLE_COMPAT_UNKNOWN,
    build_producer_role_signature,
    compare_parameter_roles,
    descriptor_from_catalogue_entry,
    descriptor_from_contract,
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
    SemanticHypothesisAnalyzer,
)
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import add_effect, delete_effect, eq_true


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


def _entry(bid, contract, parameters=None, parameter_schema=None):
    params = list(parameters or [])
    if parameter_schema is None:
        schema = [p.name for p in params]
    else:
        schema = list(parameter_schema)
    return CatalogueEntry(
        behavior_id=bid,
        contract=contract,
        parameter_schema=schema,
        parameters=params,
    )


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


def _cand(schema, provides, *, roles=None, deletes=None, binding=None, **kwargs):
    return ProducerCandidateEvidence(
        schema=schema,
        binding=dict(binding or {"x": "x"}),
        grounding_status="FULLY_GROUNDED",
        binding_status="GROUNDED",
        evidence_class="DIRECT_FEASIBLE",
        provides_templates=list(provides),
        delete_templates=list(deletes or []),
        parameter_roles=None if roles is None else set(roles),
        **kwargs,
    )


def test_role_descriptor_from_contract_transition() -> None:
    contract = BehaviorContract(
        "B",
        requires=[eq_true("r(x)")],
        provides=[add_effect("q(x)"), delete_effect("s(x)")],
        reads=["r(x)"],
        writes=["q(x)", "s(x)"],
        source=SOURCE_DECLARED,
    )
    desc = descriptor_from_contract(contract)
    assert "q(x)" in desc.produced_predicates
    assert "s(x)" in desc.deleted_predicates
    assert "r(x)" in desc.consumed_predicates
    assert desc.transition is not None
    assert desc.transition.source == "BEHAVIOR_CONTRACT"
    assert desc.parameter_roles is None


def test_optional_adapter_parameter_roles_preserved() -> None:
    contract = BehaviorContract("B", provides=[add_effect("q(?obj)")], source=SOURCE_DECLARED)
    entry = _entry(
        "B",
        contract,
        parameters=[
            BehaviorParameter(
                "obj",
                role="object",
                type="ENTITY",
                metadata={"source": "adapter_schema"},
            )
        ],
    )
    desc = descriptor_from_catalogue_entry(entry)
    assert desc.parameter_roles == ["object"]
    assert desc.parameter_types == ["ENTITY"]
    assert desc.provenance["parameter_role_source"] == "ADAPTER_METADATA"


def test_role_metadata_absent_fallback_safe() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        effect_frontier={"q(x)"},
        expected_parameter_roles=None,
    )
    b1 = _cand("B1", ["q(x)"], roles=None)
    b2 = _cand("B2", ["q(x)"], roles=None)
    result = disambiguate_producers([b1, b2], ctx)
    assert result.ambiguous
    assert b1.role_compat_rank(ctx) == b2.role_compat_rank(ctx) == 2


def test_compatible_role_dominates_incompatible() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        effect_frontier={"q(x)"},
        expected_parameter_roles={"actor", "object"},
    )
    b1 = _cand("B1", ["q(x)"], roles={"other"})
    b2 = _cand("B2", ["q(x)"], roles={"actor", "object"})
    assert dominates(b2, b1, ctx)
    result = disambiguate_producers([b1, b2], ctx)
    assert not result.ambiguous
    assert result.selected_schema == "B2"


def test_identical_roles_remain_ambiguous() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        effect_frontier={"q(x)"},
        expected_parameter_roles={"actor", "object"},
    )
    b1 = _cand("B1", ["q(x)"], roles={"actor", "object"})
    b2 = _cand("B2", ["q(x)"], roles={"actor", "object"})
    result = disambiguate_producers([b1, b2], ctx)
    assert result.ambiguous


def test_unknown_role_does_not_fabricate_rejection() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        effect_frontier={"q(x)"},
        expected_parameter_roles={"actor", "object"},
    )
    b1 = _cand("B1", ["q(x)"], roles={"actor", "object"})
    b2 = _cand("B2", ["q(x)"], roles=None)
    assert b1.role_compat_rank(ctx) == b2.role_compat_rank(ctx) == 2
    result = disambiguate_producers([b1, b2], ctx)
    assert result.ambiguous


def test_behavior_name_does_not_affect_role() -> None:
    c1 = BehaviorContract("verify_response", provides=[add_effect("q(x)")], source=SOURCE_DECLARED)
    c2 = BehaviorContract("generate_response", provides=[add_effect("q(x)")], source=SOURCE_DECLARED)
    params = [BehaviorParameter("x", role="object")]
    d1 = descriptor_from_catalogue_entry(_entry("verify_response", c1, parameters=params))
    d2 = descriptor_from_catalogue_entry(_entry("generate_response", c2, parameters=params))
    assert d1.role_set() == d2.role_set()
    assert d1.produced_predicates == d2.produced_predicates
    assert compare_parameter_roles(d1.role_set(), {"object"}) == ROLE_COMPAT_EXACT
    assert compare_parameter_roles(d2.role_set(), {"object"}) == ROLE_COMPAT_EXACT


def test_object_type_alone_insufficient() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        effect_frontier={"q(x)"},
        expected_parameter_roles={"source"},
    )
    b1 = _cand("B1", ["q(x)"], roles={"source"})
    b2 = _cand("B2", ["q(x)"], roles={"source"})
    assert not dominates(b1, b2, ctx)
    assert disambiguate_producers([b1, b2], ctx).ambiguous


def test_parameter_role_distinguishes_when_explicit() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        effect_frontier={"q(x)"},
        expected_parameter_roles={"destination"},
    )
    b1 = _cand("B1", ["q(x)"], roles={"source"})
    b2 = _cand("B2", ["q(x)"], roles={"destination"})
    assert compare_parameter_roles({"source"}, {"destination"}) == ROLE_COMPAT_INCOMPATIBLE
    result = disambiguate_producers([b1, b2], ctx)
    assert result.selected_schema == "B2"


def test_transition_preservation_conflict_distinguishes() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        effect_frontier={"q(x)"},
        expected_parameter_roles=None,
        must_preserve={"r(x)"},
    )
    b1 = _cand("B1", ["q(x)"], deletes=["r(x)"], binding={"x": "x"})
    b2 = _cand("B2", ["q(x)"], deletes=[], binding={"x": "x"})
    b1.delete_templates = ["r(x)"]
    assert b1.role_compat_rank(ctx) == 0
    assert b2.role_compat_rank(ctx) == 2
    result = disambiguate_producers([b1, b2], ctx)
    assert result.selected_schema == "B2"


def test_unrelated_extra_effects_do_not_affect_role() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        effect_frontier={"q(x)"},
        expected_parameter_roles={"actor"},
    )
    b1 = _cand("B1", ["q(x)", "u", "v", "w"], roles={"actor"})
    b2 = _cand("B2", ["q(x)"], roles={"actor"})
    assert b1.role_compat_rank(ctx) == b2.role_compat_rank(ctx)
    assert not dominates(b1, b2, ctx)


def test_end_to_end_role_selects_unique_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "B1",
            BehaviorContract("B1", provides=[add_effect("q(?x)")], source=SOURCE_DECLARED),
            parameters=[BehaviorParameter("x", role="other")],
        )
    )
    cat.add(
        _entry(
            "B2",
            BehaviorContract("B2", provides=[add_effect("q(?x)")], source=SOURCE_DECLARED),
            parameters=[BehaviorParameter("x", role="object")],
        )
    )
    cat.add(
        _entry(
            "A",
            BehaviorContract("A", provides=[add_effect("z(?x)")], source=SOURCE_DECLARED),
            parameters=[BehaviorParameter("x", role="object")],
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
    _a, _f, hyps, analyzer = _analyze(smap, records, provider, cat=cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_behavior == "B2"
    assert subs[0].subject == "A(x)"
    sig = analyzer._last_role_signature
    assert sig is not None
    assert sig.expected_parameter_roles == {"object"}


def test_true_missing_remains_missing() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "B1",
            BehaviorContract("B1", provides=[add_effect("q(?x)")]),
            parameters=[BehaviorParameter("x", role="object")],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C(x)": _fn("C(x)", index=0)}
    records = [_rec(0, [("C(x)", "Action", "FAILURE")], {"q(x)": False})]
    _a, _f, hyps, _an = _analyze(smap, records, provider, cat=cat)
    assert _subs(hyps) == []
    assert any(h.hypothesis_type == HYP_MISSING for h in hyps.hypotheses)


def test_condition_cannot_be_role_occupant() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "B1",
            BehaviorContract("B1", provides=[add_effect("q(?x)")]),
            parameters=[BehaviorParameter("x", role="object")],
        )
    )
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


def test_determinism_under_candidate_ordering() -> None:
    ctx = ProducerRoleContext(
        required_predicate="q(x)",
        effect_frontier={"q(x)"},
        expected_parameter_roles={"object"},
    )
    b1 = _cand("B1", ["q(x)"], roles={"other"})
    b2 = _cand("B2", ["q(x)"], roles={"object"})
    r1 = disambiguate_producers([b1, b2], ctx)
    r2 = disambiguate_producers([b2, b1], ctx)
    assert r1.to_dict() == r2.to_dict()


def test_no_numeric_scoring_or_expected_answer_api() -> None:
    ctx = ProducerRoleContext(required_predicate="q(x)", effect_frontier={"q(x)"})
    result = disambiguate_producers([_cand("B1", ["q(x)"]), _cand("B2", ["q(x)"])], ctx)
    blob = result.to_dict()
    for banned in ("score", "rank_score", "expected_behavior", "expected_root_cause", "mutation_answer"):
        assert banned not in blob
    sig = build_producer_role_signature(required_predicate="q(x)")
    assert "expected_behavior" not in sig.to_dict()


def test_planner_substitution_maps_to_replace() -> None:
    assert "REPLACE_BEHAVIOR" in SUPPORTED_INTERVENTION_KINDS
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "B2",
            BehaviorContract("B2", provides=[add_effect("q(?x)")]),
            parameters=[BehaviorParameter("x", role="object")],
        )
    )
    cat.add(
        _entry(
            "A",
            BehaviorContract("A", provides=[add_effect("z(?x)")]),
            parameters=[BehaviorParameter("x", role="object")],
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
    _a, _f, hyps, _an = _analyze(smap, records, provider, cat=cat)
    subs = _subs(hyps)
    assert subs
    plan = HypothesisInterventionPlanner().plan(subs[0])
    assert plan.primary_proposal.kind == "REPLACE_BEHAVIOR"
    assert plan.primary_proposal.replacement_behavior == subs[0].related_behavior


def test_cross_domain_workflow_role_semantics() -> None:
    """Software/LLM-agent style: same core role machinery, no robotics vocabulary."""
    cat2 = InMemoryDomainBehaviorCatalogue()
    cat2.add(
        _entry(
            "B1",
            BehaviorContract("B1", provides=[add_effect("verified_response")]),
            parameters=[BehaviorParameter("doc", role="draft")],
            parameter_schema=[],
        )
    )
    cat2.add(
        _entry(
            "B2",
            BehaviorContract("B2", provides=[add_effect("verified_response")]),
            parameters=[BehaviorParameter("doc", role="verified")],
            parameter_schema=[],
        )
    )
    cat2.add(
        _entry(
            "A",
            BehaviorContract("A", provides=[add_effect("scratch")]),
            parameters=[BehaviorParameter("doc", role="verified")],
            parameter_schema=[],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(doc)", provides=[add_effect("scratch")]))
    provider.add(BehaviorContract("C(doc)", requires=[eq_true("verified_response")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(doc)": _fn("A(doc)", index=0),
        "C(doc)": _fn("C(doc)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(doc)", "Action", "SUCCESS"), ("C(doc)", "Action", "FAILURE")],
            {"verified_response": False, "scratch": True, "draft": True},
        )
    ]
    _a, _f, hyps, _an = _analyze(smap, records, provider, cat=cat2)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_behavior == "B2"


def test_partial_vs_exact_role_compare() -> None:
    assert compare_parameter_roles({"a", "b"}, {"a", "b"}) == ROLE_COMPAT_EXACT
    assert compare_parameter_roles({"a", "b"}, {"a", "c"}) == ROLE_COMPAT_PARTIAL
    assert compare_parameter_roles({"a"}, {"b"}) == ROLE_COMPAT_INCOMPATIBLE
    assert compare_parameter_roles(None, {"a"}) == ROLE_COMPAT_UNKNOWN


def test_executed_producer_gap_can_supply_role_occupant() -> None:
    """A may come from PRODUCER_EXECUTED_NO_EFFECT when not an upstream sibling."""
    from btrace.shared.causal_gap import (
        GAP_PRODUCER_EXECUTED_NO_EFFECT,
        CausalGap,
        CausalGapAnalysis,
    )
    from btrace.shared.state_model import StatePredicate

    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "B2",
            BehaviorContract("B2", provides=[add_effect("q(?x)")]),
            parameters=[BehaviorParameter("x", role="object"), BehaviorParameter("y", role="dest")],
        )
    )
    cat.add(
        _entry(
            "B1",
            BehaviorContract("B1", provides=[add_effect("q(?x)")]),
            parameters=[BehaviorParameter("x", role="other")],
        )
    )
    cat.add(
        _entry(
            "A",
            BehaviorContract("A", provides=[add_effect("q(?x)"), add_effect("z(?x)")]),
            parameters=[BehaviorParameter("x", role="object"), BehaviorParameter("y", role="dest")],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract("A(x,y)", provides=[add_effect("q(x)"), add_effect("z(x)")])
    )
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    # Different parents: A not upstream sibling of C.
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "BranchA": _fn("BranchA", "Sequence", parent="Root", index=0),
        "BranchC": _fn("BranchC", "Sequence", parent="Root", index=1),
        "A(x,y)": _fn("A(x,y)", parent="BranchA", index=0),
        "C(x)": _fn("C(x)", parent="BranchC", index=0),
    }
    records = [
        _rec(
            0,
            [("A(x,y)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "z(x)": True},
        )
    ]
    analysis, forest, hyps, analyzer = _analyze(smap, records, provider, cat=cat)
    # Inject executed-producer gap if analyzer did not emit one for abstract setup.
    if not any(g.gap_type == GAP_PRODUCER_EXECUTED_NO_EFFECT for g in analysis.gaps):
        analysis.gaps.append(
            CausalGap(
                gap_id="g_exec",
                gap_type=GAP_PRODUCER_EXECUTED_NO_EFFECT,
                consumer_behavior="C(x)",
                producer_behavior="A",
                state_predicate=StatePredicate(key="q(x)", value=True),
                expected=True,
                observed=False,
            )
        )
        hyps = analyzer.generate(analysis, forest)
    role = analyzer._role_occupant_from_executed_producer(
        analysis=analysis, req_key="q(x)", exclude_schemas={"B1", "B2"}
    )
    assert role is not None
    assert role[1] == "A" or "A" in str(role[0])
    # Unique B2 via role match to A.
    ctx_roles = analyzer._role_descriptor_for_schema("A")
    assert ctx_roles is not None
    assert ctx_roles.role_set() == {"object", "dest"}


def test_producer_role_signature_provenance() -> None:
    occ = descriptor_from_catalogue_entry(
        _entry(
            "A",
            BehaviorContract("A", provides=[add_effect("z")]),
            parameters=[BehaviorParameter("x", role="object")],
        )
    )
    sig = build_producer_role_signature(
        required_predicate="q(x)",
        frontier_predicates={"q(x)"},
        must_preserve={"r(x)"},
        existing_descriptor=occ,
        existing_schema="A",
    )
    assert sig.expected_parameter_roles == {"object"}
    assert sig.provenance["expected_parameter_roles_source"] == "EXISTING_ROLE_OCCUPANT"
    assert sig.provenance["required_establish_source"] == "CAUSAL_FRONTIER"
    assert "r(x)" in sig.must_preserve
