"""P2 — generic selector-slot substitution discovery tests."""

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
        parameter_schema=list(parameter_schema or ["hand", "tool", "part1", "part2"]),
    )


def _analyze(smap, records, provider, cat):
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
    return hyps


def _subs(hyps):
    return [h for h in hyps.hypotheses if h.hypothesis_type == HYP_SUBSTITUTION]


def _slot_tree(*, selector_schema: str, action_schema: str, target: str, args: str):
    sel = f"selector: {selector_schema}({args})"
    seq = f"sequence: {selector_schema}({args})"
    act = f"action: {action_schema}({args})"
    return {
        sel: _fn(sel, "Selector", parent=None, index=0, composite="Selector"),
        f"target: {target}": _fn(f"target: {target}", "Target", parent=sel, index=0),
        seq: _fn(seq, "Sequence", parent=sel, index=1),
        act: _fn(act, parent=seq, index=3),
    }


def _kios_like_catalogue():
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "Alpha",
            BehaviorContract("Alpha", provides=[add_effect("is_gamma(?part1, ?part2)")]),
        )
    )
    cat.add(
        _entry(
            "Beta",
            BehaviorContract("Beta", provides=[add_effect("is_gamma(?part1, ?part2)")]),
        )
    )
    return cat


def test_selector_slot_insert_for_place_pattern() -> None:
    """Generic X/Y naming: selector declares Alpha, terminal executes Beta."""
    cat = _kios_like_catalogue()
    provider = InMemoryBehaviorContractProvider()
    smap = _slot_tree(
        selector_schema="Alpha",
        action_schema="Beta",
        target="is_gamma(obj1, hole1)",
        args="hand1, tool1, obj1, hole1",
    )
    records = [
        _rec(
            0,
            [("action: Beta(hand1, tool1, obj1, hole1)", "Action", "SUCCESS")],
            {"is_gamma(obj1, hole1)": False},
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_behavior == "Alpha"
    assert "Beta" in (subs[0].subject or "")
    assert subs[0].related_requirement == "is_gamma(obj1, hole1)"
    assert subs[0].evidence.get("role_evidence", {}).get("relation") == "selector_slot_action_mismatch"


def test_selector_slot_place_for_screw_pattern() -> None:
    cat = _kios_like_catalogue()
    provider = InMemoryBehaviorContractProvider()
    smap = _slot_tree(
        selector_schema="Beta",
        action_schema="Alpha",
        target="is_gamma(obj1, hole1)",
        args="hand1, tool1, obj1, hole1",
    )
    records = [
        _rec(
            0,
            [("action: Alpha(hand1, tool1, obj1, hole1)", "Action", "SUCCESS")],
            {"is_gamma(obj1, hole1)": False},
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_behavior == "Beta"
    assert "Alpha" in (subs[0].subject or "")


def test_no_substitution_when_selector_matches_action() -> None:
    cat = _kios_like_catalogue()
    provider = InMemoryBehaviorContractProvider()
    smap = _slot_tree(
        selector_schema="Alpha",
        action_schema="Alpha",
        target="is_gamma(obj1, hole1)",
        args="hand1, tool1, obj1, hole1",
    )
    records = [
        _rec(
            0,
            [("action: Alpha(hand1, tool1, obj1, hole1)", "Action", "FAILURE")],
            {"is_gamma(obj1, hole1)": False},
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    assert not _subs(hyps)


def test_missing_behavior_not_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "Only",
            BehaviorContract("Only", provides=[add_effect("q(x)")]),
        )
    )
    provider = InMemoryBehaviorContractProvider()
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "C(x)": _fn("C(x)", parent="Root", index=0),
    }
    records = [_rec(0, [("C(x)", "Action", "FAILURE")], {"q(x)": False})]
    hyps = _analyze(smap, records, provider, cat)
    types = {h.hypothesis_type for h in hyps.hypotheses}
    assert HYP_SUBSTITUTION not in types or not _subs(hyps)


def test_execution_failure_not_substitution() -> None:
    cat = _kios_like_catalogue()
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("Beta(h,t,p1,p2)", requires=[eq_true("pre(h,t)")]))
    smap = _slot_tree(
        selector_schema="Alpha",
        action_schema="Beta",
        target="is_gamma(obj1, hole1)",
        args="hand1, tool1, obj1, hole1",
    )
    records = [
        _rec(
            0,
            [("action: Beta(hand1, tool1, obj1, hole1)", "Action", "FAILURE")],
            {"is_gamma(obj1, hole1)": False, "pre(hand1, tool1)": True},
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    subs = _subs(hyps)
    assert not subs or all(
        h.evidence.get("role_evidence", {}).get("relation") != "selector_slot_action_mismatch"
        for h in subs
    )


def test_deterministic_substitution_order() -> None:
    cat = _kios_like_catalogue()
    provider = InMemoryBehaviorContractProvider()
    smap = _slot_tree(
        selector_schema="Alpha",
        action_schema="Beta",
        target="is_gamma(obj1, hole1)",
        args="hand1, tool1, obj1, hole1",
    )
    records = [
        _rec(
            0,
            [("action: Beta(hand1, tool1, obj1, hole1)", "Action", "SUCCESS")],
            {"is_gamma(obj1, hole1)": False},
        )
    ]
    h1 = _analyze(smap, records, provider, cat)
    h2 = _analyze(smap, records, provider, cat)
    assert [h.hypothesis_id for h in _subs(h1)] == [h.hypothesis_id for h in _subs(h2)]


def test_substitution_when_terminal_ends_failure_after_success() -> None:
    """BT retry may end in FAILURE after a successful wrong-schema terminal action."""
    cat = _kios_like_catalogue()
    provider = InMemoryBehaviorContractProvider()
    smap = _slot_tree(
        selector_schema="Beta",
        action_schema="Alpha",
        target="is_gamma(obj1, hole1)",
        args="hand1, tool1, obj1, hole1",
    )
    records = [
        _rec(
            0,
            [("action: Alpha(hand1, tool1, obj1, hole1)", "Action", "SUCCESS")],
            {"is_gamma(obj1, hole1)": False},
        ),
        _rec(
            1,
            [("action: Alpha(hand1, tool1, obj1, hole1)", "Action", "FAILURE")],
            {"is_gamma(obj1, hole1)": False},
        ),
    ]
    hyps = _analyze(smap, records, provider, cat)
    subs = _subs(hyps)
    assert len(subs) == 1
    assert subs[0].related_behavior == "Beta"
