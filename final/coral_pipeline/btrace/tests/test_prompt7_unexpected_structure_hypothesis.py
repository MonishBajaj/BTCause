"""Prompt-7: UNEXPECTED_STRUCTURE_CANDIDATE — hypothesis generation only.

No REMOVE_NODE. No structural replay. No reference-tree comparison.
"""

from __future__ import annotations

from btrace.shared.behavior_contract import (
    SOURCE_DECLARED,
    SOURCE_DECLARED_DOMAIN_MODEL,
    SOURCE_INFERRED,
    SOURCE_UNKNOWN,
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.executable_replay import SUPPORTED_INTERVENTION_KINDS
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.hypothesis_intervention import (
    HypothesisInterventionPlanner,
)
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_counterfactual import (
    SemanticCounterfactualEngine,
)
from btrace.shared.semantic_fault import (
    ACTUAL_CAUSE_UNTESTED,
    HYP_EXECUTION,
    HYP_MISSING,
    HYP_UNEXPECTED_STRUCTURE,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.state_model import add_effect, eq_true
from btrace.shared.structural_constraint import (
    JUSTIFIED_BY_CONTRACT,
    JUSTIFIED_BY_REQUIREMENT_GRAPH,
    NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS,
    UNKNOWN_SEMANTIC_JUSTIFICATION,
    GuardJustificationEvaluator,
    contract_is_complete_for_requires,
    find_unexpected_structure_candidates,
)


def _provider(*contracts: BehaviorContract) -> InMemoryBehaviorContractProvider:
    provider = InMemoryBehaviorContractProvider()
    for c in contracts:
        provider.add(c)
    return provider


def _fn(
    name: str,
    node_type: str = "Action",
    parent: str | None = "Root",
    index: int = 0,
    *,
    parent_type: str = "Sequence",
    depth: int = 1,
    sibling_count: int = 2,
    reads: list | None = None,
) -> FailureNode:
    return FailureNode(
        name,
        -1,
        node_type,
        depth if parent is not None else 0,
        index,
        sibling_count,
        parent,
        parent_type,
        list(reads or []),
        [],
    )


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


def _analyze(smap, records, provider, cat=None):
    analysis = CausalGapAnalyzer(
        smap,
        records,
        contract_provider=provider,
        domain_catalogue=cat,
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
        domain_catalogue=cat,
    ).generate(analysis, forest)
    return analysis, forest, hyps


def _struct(hyps):
    return [h for h in hyps.hypotheses if h.hypothesis_type == HYP_UNEXPECTED_STRUCTURE]


def _mission_fixture():
    root = "sequence: mission"
    guard = "precondition: p"
    action_a = "action: produce_q()"
    consumer = "precondition: q"
    smap = {
        root: _fn(root, "Sequence", parent=None, depth=0, sibling_count=1),
        guard: _fn(guard, "Condition", parent=root, index=0, sibling_count=3, reads=["p"]),
        action_a: _fn(action_a, "Action", parent=root, index=1, sibling_count=3),
        consumer: _fn(
            consumer, "Condition", parent=root, index=2, sibling_count=3, reads=["q"]
        ),
    }
    provider = _provider(
        BehaviorContract(guard, requires=[eq_true("p")], source=SOURCE_DECLARED),
        BehaviorContract(
            action_a,
            requires=[eq_true("r")],
            provides=[add_effect("q")],
            source=SOURCE_DECLARED,
        ),
        BehaviorContract(consumer, requires=[eq_true("q")], source=SOURCE_DECLARED),
    )
    cat = InMemoryDomainBehaviorCatalogue(
        [
            CatalogueEntry(
                "produce_q",
                contract=BehaviorContract(
                    "produce_q",
                    requires=[eq_true("r")],
                    provides=[add_effect("q")],
                    source=SOURCE_DECLARED,
                ),
            )
        ]
    )
    records = [
        _rec(
            0,
            [
                (guard, "Condition", "FAILURE"),
                (consumer, "Condition", "FAILURE"),
                (root, "Sequence", "FAILURE"),
            ],
            {"r": True},
        )
    ]
    return smap, records, provider, cat, guard, action_a


def test_positive_unjustified_blocking_guard() -> None:
    smap, records, provider, cat, guard, action_a = _mission_fixture()
    _a, _f, hyps = _analyze(smap, records, provider, cat)
    struct = _struct(hyps)
    assert len(struct) >= 1
    h = struct[0]
    assert h.subject == guard
    assert h.related_requirement == "p"
    assert h.evidence["justification_status"] == NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS
    assert h.causal_status == ACTUAL_CAUSE_UNTESTED
    assert h.to_dict()["is_actual_cause"] is False
    assert action_a in h.evidence["blocked_actions"]


def test_positive_contract_structure_mismatch() -> None:
    smap, records, provider, cat, guard, action_a = _mission_fixture()
    # rename predicate to unrelated_p while A still does not require it
    guard2 = "precondition: unrelated_p"
    smap[guard2] = smap.pop("precondition: p")
    smap[guard2].node_name = guard2
    smap[guard2].blackboard_reads = ["unrelated_p"]
    provider = _provider(
        BehaviorContract(guard2, requires=[eq_true("unrelated_p")], source=SOURCE_DECLARED),
        BehaviorContract(
            action_a,
            requires=[eq_true("r")],
            provides=[add_effect("q")],
            source=SOURCE_DECLARED,
        ),
        BehaviorContract(
            "precondition: q", requires=[eq_true("q")], source=SOURCE_DECLARED
        ),
    )
    records = [
        _rec(
            0,
            [
                (guard2, "Condition", "FAILURE"),
                ("precondition: q", "Condition", "FAILURE"),
                ("sequence: mission", "Sequence", "FAILURE"),
            ],
            {"r": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat)
    assert _struct(hyps)


def test_negative_legitimate_guard_in_contract() -> None:
    root = "sequence: safe"
    guard = "precondition: battery_safe"
    action_a = "action: move()"
    smap = {
        root: _fn(root, "Sequence", parent=None, depth=0, sibling_count=1),
        guard: _fn(
            guard, "Condition", parent=root, index=0, sibling_count=2, reads=["battery_safe"]
        ),
        action_a: _fn(action_a, "Action", parent=root, index=1, sibling_count=2),
    }
    provider = _provider(
        BehaviorContract(guard, requires=[eq_true("battery_safe")], source=SOURCE_DECLARED),
        BehaviorContract(
            action_a,
            requires=[eq_true("battery_safe")],
            provides=[add_effect("at_goal")],
            source=SOURCE_DECLARED,
        ),
    )
    cat = InMemoryDomainBehaviorCatalogue(
        [
            CatalogueEntry(
                "move",
                contract=BehaviorContract(
                    "move",
                    requires=[eq_true("battery_safe")],
                    provides=[add_effect("at_goal")],
                    source=SOURCE_DECLARED,
                ),
            )
        ]
    )
    records = [
        _rec(0, [(guard, "Condition", "FAILURE"), (root, "Sequence", "FAILURE")], {})
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat)
    assert _struct(hyps) == []


def test_negative_authorization_safety_cross_domain() -> None:
    root = "sequence: publish"
    guard = "precondition: authorization_valid"
    action_a = "action: publish_action()"
    smap = {
        root: _fn(root, "Sequence", parent=None, depth=0, sibling_count=1),
        guard: _fn(
            guard,
            "Condition",
            parent=root,
            index=0,
            sibling_count=2,
            reads=["authorization_valid"],
        ),
        action_a: _fn(action_a, "Action", parent=root, index=1, sibling_count=2),
    }
    provider = _provider(
        BehaviorContract(
            guard,
            requires=[eq_true("authorization_valid")],
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        ),
        BehaviorContract(
            action_a,
            requires=[eq_true("authorization_valid")],
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        ),
    )
    records = [
        _rec(0, [(guard, "Condition", "FAILURE"), (root, "Sequence", "FAILURE")], {})
    ]
    _a, _f, hyps = _analyze(smap, records, provider)
    assert _struct(hyps) == []


def test_negative_unknown_incomplete_contract() -> None:
    root = "sequence: unk"
    guard = "precondition: p"
    action_a = "action: a()"
    smap = {
        root: _fn(root, "Sequence", parent=None, depth=0, sibling_count=1),
        guard: _fn(guard, "Condition", parent=root, index=0, sibling_count=2, reads=["p"]),
        action_a: _fn(action_a, "Action", parent=root, index=1, sibling_count=2),
    }
    provider = _provider(
        BehaviorContract(guard, requires=[eq_true("p")], source=SOURCE_DECLARED),
        BehaviorContract(action_a, requires=[], source=SOURCE_UNKNOWN),
    )
    records = [
        _rec(0, [(guard, "Condition", "FAILURE"), (root, "Sequence", "FAILURE")], {})
    ]
    _a, _f, hyps = _analyze(smap, records, provider)
    assert _struct(hyps) == []


def test_negative_inferred_contract_absence_not_proof() -> None:
    root = "sequence: inf"
    guard = "precondition: p"
    action_a = "action: a()"
    smap = {
        root: _fn(root, "Sequence", parent=None, depth=0, sibling_count=1),
        guard: _fn(guard, "Condition", parent=root, index=0, sibling_count=2, reads=["p"]),
        action_a: _fn(action_a, "Action", parent=root, index=1, sibling_count=2),
    }
    provider = _provider(
        BehaviorContract(guard, requires=[eq_true("p")], source=SOURCE_DECLARED),
        BehaviorContract(action_a, requires=[eq_true("r")], source=SOURCE_INFERRED),
    )
    records = [
        _rec(0, [(guard, "Condition", "FAILURE"), (root, "Sequence", "FAILURE")], {"r": True})
    ]
    _a, _f, hyps = _analyze(smap, records, provider)
    assert _struct(hyps) == []


def test_negative_unrelated_blocked_path() -> None:
    root = "sequence: mix"
    guard = "precondition: p"
    action_d = "action: d()"
    action_a = "action: a()"
    other = "sequence: other"
    smap = {
        "Root": _fn("Root", "Sequence", parent=None, depth=0, sibling_count=1),
        root: _fn(root, "Sequence", parent="Root", index=0, sibling_count=2),
        other: _fn(other, "Sequence", parent="Root", index=1, sibling_count=2),
        guard: _fn(guard, "Condition", parent=root, index=0, sibling_count=2, reads=["p"]),
        action_d: _fn(action_d, "Action", parent=root, index=1, sibling_count=2),
        action_a: _fn(action_a, "Action", parent=other, index=0, sibling_count=1),
    }
    provider = _provider(
        BehaviorContract(guard, requires=[eq_true("p")], source=SOURCE_DECLARED),
        BehaviorContract(action_d, requires=[eq_true("r")], source=SOURCE_DECLARED),
        BehaviorContract(action_a, requires=[], source=SOURCE_DECLARED),
    )
    records = [
        _rec(
            0,
            [
                (guard, "Condition", "FAILURE"),
                (root, "Sequence", "FAILURE"),
                (action_a, "Action", "FAILURE"),
            ],
            {"r": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider)
    struct = _struct(hyps)
    assert struct == [] or all(
        action_d not in (h.evidence.get("blocked_actions") or []) for h in struct
    )


def test_negative_action_failure_not_structure() -> None:
    root = "sequence: exec"
    action_a = "action: a()"
    smap = {
        root: _fn(root, "Sequence", parent=None, depth=0, sibling_count=1),
        action_a: _fn(action_a, "Action", parent=root, index=0, sibling_count=1),
    }
    provider = _provider(
        BehaviorContract(action_a, requires=[eq_true("r")], source=SOURCE_DECLARED),
    )
    records = [
        _rec(0, [(action_a, "Action", "FAILURE"), (root, "Sequence", "FAILURE")], {"r": True})
    ]
    _a, _f, hyps = _analyze(smap, records, provider)
    assert _struct(hyps) == []
    assert any(h.hypothesis_type == HYP_EXECUTION for h in hyps.hypotheses)


def test_negative_missing_behavior_not_structure() -> None:
    consumer = "precondition: q"
    smap = {
        "Root": _fn("Root", "Sequence", parent=None, depth=0, sibling_count=1),
        consumer: _fn(
            consumer, "Condition", parent="Root", index=0, sibling_count=1, reads=["q"]
        ),
    }
    provider = _provider(
        BehaviorContract(consumer, requires=[eq_true("q")], source=SOURCE_DECLARED),
    )
    cat = InMemoryDomainBehaviorCatalogue(
        [
            CatalogueEntry(
                "B",
                contract=BehaviorContract(
                    "B", provides=[add_effect("q")], source=SOURCE_DECLARED
                ),
            )
        ]
    )
    records = [_rec(0, [(consumer, "Condition", "FAILURE")], {})]
    _a, _f, hyps = _analyze(smap, records, provider, cat)
    assert _struct(hyps) == []
    assert any(h.hypothesis_type == HYP_MISSING for h in hyps.hypotheses)


def test_negative_selector_earlier_branch_not_structure() -> None:
    sel = "selector: routes"
    branch1 = "action: early()"
    branch2 = "action: late()"
    smap = {
        sel: _fn(sel, "Selector", parent=None, depth=0, sibling_count=1, parent_type="Selector"),
        branch1: _fn(
            branch1, "Action", parent=sel, index=0, sibling_count=2, parent_type="Selector"
        ),
        branch2: _fn(
            branch2, "Action", parent=sel, index=1, sibling_count=2, parent_type="Selector"
        ),
    }
    provider = _provider(
        BehaviorContract(branch1, source=SOURCE_DECLARED),
        BehaviorContract(branch2, source=SOURCE_DECLARED),
    )
    records = [
        _rec(0, [(branch1, "Action", "SUCCESS"), (sel, "Selector", "SUCCESS")], {})
    ]
    _a, _f, hyps = _analyze(smap, records, provider)
    assert _struct(hyps) == []


def test_negative_indirect_requirement_graph_justification() -> None:
    root = "sequence: chain"
    guard = "precondition: p"
    action_a = "action: a()"
    consumer = "precondition: q"
    smap = {
        root: _fn(root, "Sequence", parent=None, depth=0, sibling_count=1),
        guard: _fn(guard, "Condition", parent=root, index=0, sibling_count=3, reads=["p"]),
        action_a: _fn(action_a, "Action", parent=root, index=1, sibling_count=3),
        consumer: _fn(
            consumer, "Condition", parent=root, index=2, sibling_count=3, reads=["q"]
        ),
    }
    provider = _provider(
        BehaviorContract(guard, requires=[eq_true("p")], source=SOURCE_DECLARED),
        BehaviorContract(
            action_a,
            requires=[eq_true("r")],
            provides=[add_effect("q")],
            source=SOURCE_DECLARED,
        ),
        BehaviorContract(consumer, requires=[eq_true("q")], source=SOURCE_DECLARED),
    )
    cat = InMemoryDomainBehaviorCatalogue(
        [
            CatalogueEntry(
                "a",
                contract=BehaviorContract(
                    "a",
                    requires=[eq_true("r")],
                    provides=[add_effect("q")],
                    source=SOURCE_DECLARED,
                ),
            ),
            CatalogueEntry(
                "establish_r",
                contract=BehaviorContract(
                    "establish_r",
                    requires=[eq_true("p")],
                    provides=[add_effect("r")],
                    source=SOURCE_DECLARED,
                ),
            ),
        ]
    )
    records = [
        _rec(
            0,
            [
                (guard, "Condition", "FAILURE"),
                (consumer, "Condition", "FAILURE"),
                (root, "Sequence", "FAILURE"),
            ],
            {},
        )
    ]
    analysis, forest, hyps = _analyze(smap, records, provider, cat)
    ev = GuardJustificationEvaluator(
        contracts=collect_contracts(provider, smap.values()),
        structure_map=smap,
        forest=forest,
    ).evaluate(
        blocker=smap[guard],
        predicate="p",
        blocked_actions=[smap[action_a]],
    )
    struct = _struct(hyps)
    if ev.status in {JUSTIFIED_BY_REQUIREMENT_GRAPH, JUSTIFIED_BY_CONTRACT}:
        assert struct == []
    assert ev.status != UNKNOWN_SEMANTIC_JUSTIFICATION or struct == []


def test_condition_only_targets() -> None:
    root = "sequence: s"
    action = "action: a()"
    smap = {
        root: _fn(root, "Sequence", parent=None, depth=0, sibling_count=1),
        action: _fn(action, "Action", parent=root, index=0, sibling_count=1),
    }
    provider = _provider(BehaviorContract(action, source=SOURCE_DECLARED))
    records = [
        _rec(0, [(action, "Action", "FAILURE"), (root, "Sequence", "FAILURE")], {})
    ]
    _a, _f, hyps = _analyze(smap, records, provider)
    assert _struct(hyps) == []


def test_root_composite_safety() -> None:
    root = "sequence: root_only"
    smap = {root: _fn(root, "Sequence", parent=None, depth=0, sibling_count=1)}
    records = [_rec(0, [(root, "Sequence", "FAILURE")], {})]
    provider = _provider()
    _a, _f, hyps = _analyze(smap, records, provider)
    assert _struct(hyps) == []


def test_blocked_action_identity_exact_path() -> None:
    root = "sequence: s"
    guard = "precondition: p"
    a1 = "action: shared(x)"
    a2 = "action: shared(y)"
    other = "sequence: other"
    consumer = "precondition: q"
    smap = {
        "Root": _fn("Root", "Selector", parent=None, depth=0, parent_type="Selector"),
        root: _fn(root, "Sequence", parent="Root", index=0, sibling_count=2),
        other: _fn(other, "Sequence", parent="Root", index=1, sibling_count=2),
        guard: _fn(guard, "Condition", parent=root, index=0, sibling_count=3, reads=["p"]),
        a2: _fn(a2, "Action", parent=root, index=1, sibling_count=3),
        a1: _fn(a1, "Action", parent=other, index=0, sibling_count=1),
        consumer: _fn(
            consumer, "Condition", parent=root, index=2, sibling_count=3, reads=["q"]
        ),
    }
    provider = _provider(
        BehaviorContract(guard, requires=[eq_true("p")], source=SOURCE_DECLARED),
        BehaviorContract(
            a1, requires=[eq_true("r")], provides=[add_effect("q")], source=SOURCE_DECLARED
        ),
        BehaviorContract(
            a2, requires=[eq_true("r")], provides=[add_effect("q")], source=SOURCE_DECLARED
        ),
        BehaviorContract(consumer, requires=[eq_true("q")], source=SOURCE_DECLARED),
    )
    cat = InMemoryDomainBehaviorCatalogue(
        [
            CatalogueEntry(
                "shared",
                contract=BehaviorContract(
                    "shared",
                    requires=[eq_true("r")],
                    provides=[add_effect("q")],
                    source=SOURCE_DECLARED,
                ),
            )
        ]
    )
    records = [
        _rec(
            0,
            [
                (guard, "Condition", "FAILURE"),
                (consumer, "Condition", "FAILURE"),
                (root, "Sequence", "FAILURE"),
            ],
            {"r": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat)
    struct = _struct(hyps)
    if struct:
        blocked = struct[0].evidence["blocked_actions"]
        assert a2 in blocked
        assert a1 not in blocked


def test_determinism_reorder_contracts() -> None:
    smap, records, _p, cat, guard, action_a = _mission_fixture()

    def run(flip: bool):
        cs = [
            BehaviorContract(guard, requires=[eq_true("p")], source=SOURCE_DECLARED),
            BehaviorContract(
                action_a,
                requires=[eq_true("r")],
                provides=[add_effect("q")],
                source=SOURCE_DECLARED,
            ),
            BehaviorContract(
                "precondition: q", requires=[eq_true("q")], source=SOURCE_DECLARED
            ),
        ]
        if flip:
            cs = list(reversed(cs))
        return _analyze(smap, records, _provider(*cs), cat)[2]

    h1 = [h.subject for h in _struct(run(False))]
    h2 = [h.subject for h in _struct(run(True))]
    assert h1 == h2


def test_dedupe_same_blocker() -> None:
    smap, records, provider, cat, _g, _a = _mission_fixture()
    _a2, _f, hyps = _analyze(smap, records, provider, cat)
    struct = _struct(hyps)
    assert len(struct) == len({(h.subject, h.related_requirement) for h in struct})


def test_no_planted_inputs_on_analyzer_api() -> None:
    import inspect

    sig = inspect.signature(find_unexpected_structure_candidates)
    forbidden = {
        "expected_tree",
        "reference_tree",
        "inserted_node",
        "mutation_metadata",
        "expected_root",
    }
    assert forbidden.isdisjoint(sig.parameters.keys())
    sig2 = inspect.signature(SemanticHypothesisAnalyzer.__init__)
    assert forbidden.isdisjoint(sig2.parameters.keys())


def test_planner_maps_unexpected_structure_to_remove_node() -> None:
    """Prompt-8: UNEXPECTED_STRUCTURE → REMOVE_NODE (exact frozen target)."""
    from btrace.shared.executable_replay import INT_REMOVE_NODE
    from btrace.shared.hypothesis_intervention import (
        HYP_TO_REPLAY_KIND,
        HYP_TO_SYMBOLIC_INTERVENTION_TYPE,
        PLAN_STATUS_PLANNED,
        HypothesisInterventionPlanner,
    )
    from btrace.shared.semantic_fault import HYP_UNEXPECTED_STRUCTURE, SemanticFaultHypothesis
    from btrace.shared.structural_constraint import NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS

    assert "REMOVE_NODE" in SUPPORTED_INTERVENTION_KINDS
    assert HYP_TO_REPLAY_KIND[HYP_UNEXPECTED_STRUCTURE] == INT_REMOVE_NODE
    assert HYP_TO_SYMBOLIC_INTERVENTION_TYPE[HYP_UNEXPECTED_STRUCTURE] == "RemoveNode"
    hyp = SemanticFaultHypothesis(
        "H",
        HYP_UNEXPECTED_STRUCTURE,
        subject="precondition: p",
        related_requirement="p",
        related_behavior="action: a()",
        evidence={
            "blocker_node": "precondition: p",
            "blocker_node_type": "Condition",
            "parent_name": "sequence: root",
            "parent_type": "Sequence",
            "child_index": 0,
            "sibling_count": 3,
            "checked_predicate": "p",
            "blocked_actions": ["action: a()"],
            "blocked_path": "action: a()",
            "justification_status": NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS,
            "contract_completeness": "COMPLETE",
            "requirement_graph_hit": False,
            "causal_relevance": {"relevant": True},
        },
    )
    plan = HypothesisInterventionPlanner().plan(hyp)
    assert plan.planning_status == PLAN_STATUS_PLANNED
    assert plan.primary_proposal is not None
    assert plan.primary_proposal.kind == INT_REMOVE_NODE
    assert plan.primary_proposal.subject == "precondition: p"
    assert plan.primary_proposal.metadata.get("child_index") == 0


def test_symbolic_remove_node_applies_absence() -> None:
    """Prompt-8: symbolic REMOVE models absence, not unsupported."""
    from btrace.shared.counterfactual_state import METHOD_SYMBOLIC_STRUCTURAL_REPAIR
    from btrace.shared.semantic_counterfactual import (
        INTERVENTION_REMOVE_NODE,
        SemanticCounterfactualEngine,
        VAL_INCONCLUSIVE,
        VAL_PREVENTS,
        VAL_DOES_NOT,
        MODE_CONSERVATIVE,
    )
    from btrace.shared.semantic_fault import HYP_UNEXPECTED_STRUCTURE, SemanticFaultHypothesis
    from btrace.shared.structural_constraint import NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS

    hyp = SemanticFaultHypothesis(
        "H",
        HYP_UNEXPECTED_STRUCTURE,
        subject="precondition: p",
        related_requirement="p",
        related_behavior="action: a()",
        evidence={
            "blocker_node": "precondition: p",
            "parent_name": "sequence: root",
            "parent_type": "Sequence",
            "child_index": 0,
            "sibling_count": 2,
            "checked_predicate": "p",
            "blocked_actions": ["action: a()"],
            "justification_status": NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS,
            "contract_completeness": "COMPLETE",
            "requirement_graph_hit": False,
        },
    )
    records = [_rec(0, [("precondition: p", "Condition", "FAILURE")], {})]
    smap = {
        "sequence: root": _fn("sequence: root", "Sequence", parent=None, depth=0, sibling_count=1),
        "precondition: p": _fn(
            "precondition: p", "Condition", parent="sequence: root", index=0, sibling_count=2, reads=["p"]
        ),
        "action: a()": _fn(
            "action: a()", "Action", parent="sequence: root", index=1, sibling_count=2
        ),
    }
    engine = SemanticCounterfactualEngine(
        tick_records=records,
        structure_map=smap,
        contracts=[],
        root_node_name="sequence: root",
    )
    row = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
    assert row.intervention_type == INTERVENTION_REMOVE_NODE
    assert row.intervention_applied is True
    assert "REMOVE_NODE_NOT_STATUS_FORCING" in row.assumptions
    assert row.method == METHOD_SYMBOLIC_STRUCTURAL_REPAIR
    assert row.counterfactual_validation in {VAL_INCONCLUSIVE, VAL_PREVENTS, VAL_DOES_NOT}


def test_untested_not_actual_cause() -> None:
    hyp = SemanticFaultHypothesis("H", HYP_UNEXPECTED_STRUCTURE, subject="g")
    assert hyp.causal_status == ACTUAL_CAUSE_UNTESTED
    d = hyp.to_dict()
    assert d["causal_status"] == ACTUAL_CAUSE_UNTESTED
    assert d["is_actual_cause"] is False


def test_contract_completeness_helper() -> None:
    assert contract_is_complete_for_requires(BehaviorContract("a", source=SOURCE_DECLARED))
    assert contract_is_complete_for_requires(
        BehaviorContract("a", source=SOURCE_DECLARED_DOMAIN_MODEL)
    )
    assert not contract_is_complete_for_requires(
        BehaviorContract("a", source=SOURCE_UNKNOWN)
    )
    assert not contract_is_complete_for_requires(
        BehaviorContract("a", source=SOURCE_INFERRED)
    )


def test_failed_condition_alone_insufficient() -> None:
    root = "sequence: alone"
    guard = "precondition: p"
    smap = {
        root: _fn(root, "Sequence", parent=None, depth=0, sibling_count=1),
        guard: _fn(guard, "Condition", parent=root, index=0, sibling_count=1, reads=["p"]),
    }
    provider = _provider(
        BehaviorContract(guard, requires=[eq_true("p")], source=SOURCE_DECLARED)
    )
    records = [
        _rec(0, [(guard, "Condition", "FAILURE"), (root, "Sequence", "FAILURE")], {})
    ]
    _a, _f, hyps = _analyze(smap, records, provider)
    assert _struct(hyps) == []


def test_core_modules_have_no_kios_imports() -> None:
    import btrace.shared.structural_constraint as sc
    import btrace.shared.semantic_fault as sf

    for mod in (sc, sf):
        src = open(mod.__file__, encoding="utf-8").read()
        assert "import kios" not in src
        assert "from kios" not in src
