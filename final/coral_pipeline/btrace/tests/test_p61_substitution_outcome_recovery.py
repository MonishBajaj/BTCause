"""P6.1 — generic substitution outcome-predicate (q) recovery tests."""

from __future__ import annotations

from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_MISSING,
    HYP_ORDER,
    HYP_PARAM,
    HYP_SUBSTITUTION,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.state_model import add_effect, eq_true


def _fn(name, node_type="Action", parent="Root", index=0, composite="Sequence"):
    return FailureNode(
        name, -1, node_type, 0 if parent is None else 1, index, 1, parent, composite, [], []
    )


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


def _entry(bid, contract, parameter_schema=None):
    return CatalogueEntry(
        behavior_id=bid,
        contract=contract,
        parameter_schema=list(parameter_schema or ["user"]),
    )


def _analyze(smap, records, provider, cat, *, behavior_tree=None):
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
        behavior_tree=behavior_tree,
    ).generate(analysis, forest)
    return hyps


def _subs(hyps):
    return [h for h in hyps.hypotheses if h.hypothesis_type == HYP_SUBSTITUTION]


def _slot_tree(*, selector_schema: str, action_schema: str, target: str | None, args: str):
    sel = f"selector: {selector_schema}({args})"
    seq = f"sequence: {selector_schema}({args})"
    act = f"action: {action_schema}({args})"
    smap = {
        sel: _fn(sel, "Selector", parent=None, index=0, composite="Selector"),
        seq: _fn(seq, "Sequence", parent=sel, index=1),
        act: _fn(act, parent=seq, index=3),
    }
    if target is not None:
        smap[f"target: {target}"] = _fn(f"target: {target}", "Target", parent=sel, index=0)
    return smap


# ---------------------------------------------------------------------------
# Positive: non-is_*_to / cross-domain
# ---------------------------------------------------------------------------


def test_hold_like_declared_add_without_structure_map_target() -> None:
    """change_tool-like: Y provides hold(...); no is_*_to; target absent from map."""
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "change_tool",
            BehaviorContract(
                "change_tool",
                provides=[add_effect("hold(?hand, ?tool2)")],
            ),
            parameter_schema=["hand", "tool1", "tool2"],
        )
    )
    cat.add(
        _entry(
            "pick_up",
            BehaviorContract(
                "pick_up",
                provides=[add_effect("hold(?tool, ?part)")],
            ),
            parameter_schema=["hand", "tool", "part"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    args = "left_hand, outwardgripper, clampgripper"
    smap = _slot_tree(
        selector_schema="change_tool",
        action_schema="pick_up",
        target=None,
        args=args,
    )
    records = [
        _rec(
            0,
            [(f"action: pick_up({args})", "Action", "RUNNING")],
            {"hold(left_hand, clampgripper)": False},
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_behavior == "change_tool"
    assert subs[0].related_requirement == "hold(left_hand, clampgripper)"
    assert subs[0].evidence.get("q_source") == "DECLARED_ADD_EFFECT"


def test_explicit_bt_target_preferred_over_declared_add() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "EstablishSession",
            BehaviorContract(
                "EstablishSession",
                provides=[
                    add_effect("authenticated(?user)"),
                    add_effect("session_open(?user)"),
                ],
            ),
        )
    )
    cat.add(
        _entry(
            "LogEvent",
            BehaviorContract("LogEvent", provides=[add_effect("logged(?user)")]),
        )
    )
    provider = InMemoryBehaviorContractProvider()
    args = "alice"
    sel = f"selector: EstablishSession({args})"
    smap = _slot_tree(
        selector_schema="EstablishSession",
        action_schema="LogEvent",
        target=None,
        args=args,
    )
    bt = {
        "name": "Root",
        "children": [
            {
                "name": sel,
                "children": [
                    {"name": "target: authenticated(alice)", "type_name": "target"},
                    {
                        "name": f"sequence: EstablishSession({args})",
                        "children": [
                            {"name": f"action: LogEvent({args})"},
                        ],
                    },
                ],
            }
        ],
    }
    records = [
        _rec(
            0,
            [(f"action: LogEvent({args})", "Action", "SUCCESS")],
            {"authenticated(alice)": False, "session_open(alice)": False},
        )
    ]
    hyps = _analyze(smap, records, provider, cat, behavior_tree=bt)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_requirement == "authenticated(alice)"
    assert subs[0].evidence.get("q_source") == "EXPLICIT_BT_TARGET"


def test_cross_domain_authenticate_vs_log_event() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "authenticate",
            BehaviorContract(
                "authenticate",
                provides=[add_effect("authorized(?user)")],
            ),
        )
    )
    cat.add(
        _entry(
            "log_event",
            BehaviorContract("log_event", provides=[add_effect("logged(?user)")]),
        )
    )
    provider = InMemoryBehaviorContractProvider()
    args = "bob"
    smap = _slot_tree(
        selector_schema="authenticate",
        action_schema="log_event",
        target="authorized(bob)",
        args=args,
    )
    records = [
        _rec(
            0,
            [(f"action: log_event({args})", "Action", "SUCCESS")],
            {"authorized(bob)": False},
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_behavior == "authenticate"
    assert "log_event" in (subs[0].subject or "")
    assert subs[0].related_requirement == "authorized(bob)"
    assert subs[0].evidence.get("q_source") == "STRUCTURE_MAP_TARGET"


# ---------------------------------------------------------------------------
# Multi-effect
# ---------------------------------------------------------------------------


def _multi_effect_catalogue():
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "Y",
            BehaviorContract(
                "Y",
                provides=[add_effect("q1(?user)"), add_effect("q2(?user)")],
            ),
        )
    )
    cat.add(
        _entry(
            "X",
            BehaviorContract("X", provides=[add_effect("noise(?user)")]),
        )
    )
    return cat


def test_multi_effect_explicit_target_selects_q2() -> None:
    cat = _multi_effect_catalogue()
    provider = InMemoryBehaviorContractProvider()
    smap = _slot_tree(
        selector_schema="Y", action_schema="X", target="q2(u1)", args="u1"
    )
    records = [
        _rec(0, [("action: X(u1)", "Action", "SUCCESS")], {"q1(u1)": False, "q2(u1)": False})
    ]
    hyps = _analyze(smap, records, provider, cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_requirement == "q2(u1)"
    assert subs[0].evidence.get("q_source") == "STRUCTURE_MAP_TARGET"


def test_multi_effect_only_q1_relevant_selects_q1() -> None:
    cat = _multi_effect_catalogue()
    provider = InMemoryBehaviorContractProvider()
    # No structure_map target; only q1 unsatisfied / relevant.
    smap = _slot_tree(selector_schema="Y", action_schema="X", target=None, args="u1")
    records = [
        _rec(0, [("action: X(u1)", "Action", "SUCCESS")], {"q1(u1)": False, "q2(u1)": True})
    ]
    hyps = _analyze(smap, records, provider, cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_requirement == "q1(u1)"
    assert subs[0].evidence.get("q_source") == "DECLARED_ADD_EFFECT"


def test_multi_effect_equally_relevant_is_ambiguous() -> None:
    cat = _multi_effect_catalogue()
    provider = InMemoryBehaviorContractProvider()
    smap = _slot_tree(selector_schema="Y", action_schema="X", target=None, args="u1")
    records = [
        _rec(0, [("action: X(u1)", "Action", "SUCCESS")], {"q1(u1)": False, "q2(u1)": False})
    ]
    analyzer = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
        state_view=ExecutionStateView.from_tick_records(records),
        domain_catalogue=cat,
    )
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
    hyps = analyzer.generate(analysis, forest)
    assert not _subs(hyps)
    assert analyzer._slot_outcome_ambiguities


# ---------------------------------------------------------------------------
# Negatives / family isolation
# ---------------------------------------------------------------------------


def test_missing_behavior_not_turned_into_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("Only", BehaviorContract("Only", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "C(x)": _fn("C(x)", parent="Root", index=0),
    }
    records = [_rec(0, [("C(x)", "Action", "FAILURE")], {"q(x)": False})]
    hyps = _analyze(smap, records, provider, cat)
    assert not _subs(hyps)


def test_same_schema_parameter_not_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "pick_up",
            BehaviorContract("pick_up", provides=[add_effect("hold(?tool, ?part)")]),
            parameter_schema=["hand", "tool", "part"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    smap = _slot_tree(
        selector_schema="pick_up",
        action_schema="pick_up",
        target="hold(toolA, part1)",
        args="hand1, toolA, part1",
    )
    # Terminal uses different tool arg but same schema — parameter, not substitution.
    act = "action: pick_up(hand1, toolB, part1)"
    smap[act] = smap.pop("action: pick_up(hand1, toolA, part1)")
    smap[act] = _fn(act, parent="sequence: pick_up(hand1, toolA, part1)", index=3)
    records = [_rec(0, [(act, "Action", "FAILURE")], {"hold(toolA, part1)": False})]
    hyps = _analyze(smap, records, provider, cat)
    assert not _subs(hyps)


def test_actual_x_also_produces_q_blocks_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "Alpha",
            BehaviorContract("Alpha", provides=[add_effect("q(?user)")]),
        )
    )
    cat.add(
        _entry(
            "Beta",
            BehaviorContract("Beta", provides=[add_effect("q(?user)")]),
        )
    )
    provider = InMemoryBehaviorContractProvider()
    # Attach contract on terminal so produces-q check sees Beta provides q.
    provider.add(BehaviorContract("action: Beta(u1)", provides=[add_effect("q(u1)")]))
    smap = _slot_tree(
        selector_schema="Alpha", action_schema="Beta", target="q(u1)", args="u1"
    )
    records = [_rec(0, [("action: Beta(u1)", "Action", "SUCCESS")], {"q(u1)": False})]
    hyps = _analyze(smap, records, provider, cat)
    assert not _subs(hyps)


def test_incomplete_contract_no_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("Y", BehaviorContract("Y", provides=[])))
    cat.add(_entry("X", BehaviorContract("X", provides=[add_effect("noise(u)")])))
    provider = InMemoryBehaviorContractProvider()
    smap = _slot_tree(selector_schema="Y", action_schema="X", target=None, args="u")
    records = [_rec(0, [("action: X(u)", "Action", "SUCCESS")], {"q(u)": False})]
    hyps = _analyze(smap, records, provider, cat)
    assert not _subs(hyps)


def test_execution_failure_only_not_slot_substitution() -> None:
    """Terminal never succeeds/running → execution path, not selector-slot sub."""
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry("Alpha", BehaviorContract("Alpha", provides=[add_effect("is_gamma(a, b)")]))
    )
    cat.add(
        _entry("Beta", BehaviorContract("Beta", provides=[add_effect("other(a, b)")]))
    )
    provider = InMemoryBehaviorContractProvider()
    smap = _slot_tree(
        selector_schema="Alpha",
        action_schema="Beta",
        target="is_gamma(a, b)",
        args="h, t, a, b",
    )
    records = [
        _rec(
            0,
            [("action: Beta(h, t, a, b)", "Action", "FAILURE")],
            {"is_gamma(a, b)": False},
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    assert not any(
        h.evidence.get("role_evidence", {}).get("relation") == "selector_slot_action_mismatch"
        for h in _subs(hyps)
    )


def test_is_star_to_pattern_still_works_via_declared_add() -> None:
    """Regression: insert/place-like is_*_to recovery without target in map."""
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "insert",
            BehaviorContract(
                "insert",
                provides=[add_effect("is_inserted_to(?part1, ?part2)")],
            ),
            parameter_schema=["part1", "part2", "tool", "hand"],
        )
    )
    cat.add(
        _entry(
            "place",
            BehaviorContract(
                "place",
                provides=[add_effect("is_placed_to(?part1, ?part2)")],
            ),
            parameter_schema=["part1", "part2", "tool", "hand"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    args = "shaft1, hole1, clamp, left"
    smap = _slot_tree(
        selector_schema="insert", action_schema="place", target=None, args=args
    )
    records = [
        _rec(
            0,
            [(f"action: place({args})", "Action", "RUNNING")],
            {"is_inserted_to(shaft1, hole1)": False},
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_behavior == "insert"
    assert subs[0].related_requirement == "is_inserted_to(shaft1, hole1)"
