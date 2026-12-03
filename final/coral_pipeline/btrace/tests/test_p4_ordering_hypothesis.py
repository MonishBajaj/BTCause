"""P4 — generic structural sequence ordering hypothesis tests."""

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
    HYP_MISSING,
    HYP_ORDER,
    HYP_STATE,
    HYP_SUBSTITUTION,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import add_effect, eq_true


def _fn(name, node_type="Action", parent="Root", index=0, composite="Sequence"):
    return FailureNode(
        name, -1, node_type, 0 if parent is None else 1, index, 1, parent, composite, [], []
    )


def _rec(tick, events, state, failed=None):
    names = [e[0] for e in events]
    fail = failed or next((n for n, _t, st in events if st == "FAILURE"), None)
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=[
            ControlFlowEntry("Root", "Sequence", names, "FAILURE" if fail else "SUCCESS", fail)
        ],
        blackboard_state=dict(state),
    )


def _entry(bid, contract, parameter_schema=None):
    names = list(parameter_schema or [])
    return CatalogueEntry(
        behavior_id=bid,
        contract=contract,
        parameter_schema=names,
        parameters=[BehaviorParameter(n, role=n) for n in names],
    )


def _analyze(smap, records, provider, cat):
    for name in smap:
        if str(name).startswith("precondition:") or str(name).startswith("target:"):
            pred = str(name).split(":", 1)[1].strip()
            try:
                provider.add(BehaviorContract(name, requires=[eq_true(pred)]))
            except Exception:
                pass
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
    return SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=contracts,
        state_view=ExecutionStateView.from_tick_records(records),
        domain_catalogue=cat,
    ).generate(analysis, forest)


def _orders(hyps):
    return [h for h in hyps.hypotheses if h.hypothesis_type == HYP_ORDER]


def test_producer_after_consumer_under_sequence() -> None:
    """Authenticate provides ready(?ch); Publish requires it; Publish before Authenticate."""
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "Authenticate",
            BehaviorContract("Authenticate", provides=[add_effect("ready(?channel)")]),
            ["channel"],
        )
    )
    cat.add(
        _entry(
            "Publish",
            BehaviorContract(
                "Publish",
                requires=[eq_true("ready(?channel)")],
                provides=[add_effect("sent(?document, ?channel)")],
            ),
            ["document", "channel"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Publish(doc1, beta)",
            requires=[eq_true("ready(beta)")],
            parameters={"document": "doc1", "channel": "beta"},
            metadata={"schema_id": "Publish"},
        )
    )
    provider.add(
        BehaviorContract(
            "action: Authenticate(beta)",
            provides=[add_effect("ready(beta)")],
            parameters={"channel": "beta"},
            metadata={"schema_id": "Authenticate"},
        )
    )
    root = "sequence: Mission()"
    smap = {
        root: _fn(root, "Sequence", None, 0),
        "selector: Publish(doc1, beta)": _fn(
            "selector: Publish(doc1, beta)", "Selector", root, 0
        ),
        "sequence: Publish(doc1, beta)": _fn(
            "sequence: Publish(doc1, beta)",
            "Sequence",
            "selector: Publish(doc1, beta)",
            1,
        ),
        "precondition: ready(beta)": _fn(
            "precondition: ready(beta)",
            "Condition",
            "sequence: Publish(doc1, beta)",
            0,
        ),
        "action: Publish(doc1, beta)": _fn(
            "action: Publish(doc1, beta)", parent="sequence: Publish(doc1, beta)", index=1
        ),
        "selector: Authenticate(beta)": _fn(
            "selector: Authenticate(beta)", "Selector", root, 1
        ),
        "sequence: Authenticate(beta)": _fn(
            "sequence: Authenticate(beta)",
            "Sequence",
            "selector: Authenticate(beta)",
            1,
        ),
        "action: Authenticate(beta)": _fn(
            "action: Authenticate(beta)", parent="sequence: Authenticate(beta)", index=0
        ),
    }
    records = [
        _rec(
            0,
            [("precondition: ready(beta)", "Condition", "FAILURE")],
            {"ready(beta)": False},
            failed="precondition: ready(beta)",
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    orders = [
        h
        for h in _orders(hyps)
        if (h.evidence or {}).get("localization") == "structural_sequence_ordering"
    ]
    assert len(orders) == 1
    ev = orders[0].evidence
    assert "Authenticate" in (ev.get("behavior_a") or "")
    assert "Publish" in (ev.get("behavior_b") or "")
    assert ev.get("dependency_predicate") == "ready(beta)"
    assert ev.get("dependency_type") == "PRODUCES_REQUIREMENT"
    states = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_STATE]
    assert states and (states[0].evidence or {}).get("derivative_of_ordering") is True


def test_deleter_before_consumer() -> None:
    from btrace.shared.state_model import delete_effect

    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "Invalidate",
            BehaviorContract("Invalidate", provides=[delete_effect("ready(?channel)")]),
            ["channel"],
        )
    )
    cat.add(
        _entry(
            "Publish",
            BehaviorContract("Publish", requires=[eq_true("ready(?channel)")]),
            ["document", "channel"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Invalidate(beta)",
            provides=[delete_effect("ready(beta)")],
            parameters={"channel": "beta"},
            metadata={"schema_id": "Invalidate"},
        )
    )
    provider.add(
        BehaviorContract(
            "action: Publish(doc1, beta)",
            requires=[eq_true("ready(beta)")],
            parameters={"document": "doc1", "channel": "beta"},
            metadata={"schema_id": "Publish"},
        )
    )
    root = "sequence: Mission()"
    smap = {
        root: _fn(root, "Sequence", None, 0),
        "selector: Invalidate(beta)": _fn(
            "selector: Invalidate(beta)", "Selector", root, 0
        ),
        "sequence: Invalidate(beta)": _fn(
            "sequence: Invalidate(beta)", "Sequence", "selector: Invalidate(beta)", 1
        ),
        "action: Invalidate(beta)": _fn(
            "action: Invalidate(beta)", parent="sequence: Invalidate(beta)", index=0
        ),
        "selector: Publish(doc1, beta)": _fn(
            "selector: Publish(doc1, beta)", "Selector", root, 1
        ),
        "sequence: Publish(doc1, beta)": _fn(
            "sequence: Publish(doc1, beta)", "Sequence", "selector: Publish(doc1, beta)", 1
        ),
        "precondition: ready(beta)": _fn(
            "precondition: ready(beta)", "Condition", "sequence: Publish(doc1, beta)", 0
        ),
        "action: Publish(doc1, beta)": _fn(
            "action: Publish(doc1, beta)", parent="sequence: Publish(doc1, beta)", index=1
        ),
    }
    # q initially true; sibling deleter runs; later consumer precondition fails.
    records = [
        _rec(0, [("Root", "Sequence", "RUNNING")], {"ready(beta)": True}),
        _rec(
            1,
            [("action: Invalidate(beta)", "Action", "SUCCESS")],
            {"ready(beta)": False},
        ),
        _rec(
            2,
            [("precondition: ready(beta)", "Condition", "FAILURE")],
            {"ready(beta)": False},
            failed="precondition: ready(beta)",
        ),
    ]
    hyps = _analyze(smap, records, provider, cat)
    orders = [
        h
        for h in _orders(hyps)
        if (h.evidence or {}).get("dependency_type") == "DELETES_REQUIREMENT"
    ]
    assert orders
    assert "Publish" in (orders[0].evidence.get("behavior_a") or "")
    assert "Invalidate" in (orders[0].evidence.get("behavior_b") or "")


def test_unrelated_behavior_no_ordering() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("Auth", BehaviorContract("Auth", provides=[add_effect("ready(?c)")]), ["c"]))
    cat.add(
        _entry("Publish", BehaviorContract("Publish", requires=[eq_true("ready(?c)")]), ["d", "c"])
    )
    cat.add(_entry("Log", BehaviorContract("Log", provides=[add_effect("logged(?x)")]), ["x"]))
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Publish(d, beta)",
            requires=[eq_true("ready(beta)")],
            parameters={"d": "d", "c": "beta"},
            metadata={"schema_id": "Publish"},
        )
    )
    provider.add(
        BehaviorContract(
            "action: Log(x1)",
            provides=[add_effect("logged(x1)")],
            parameters={"x": "x1"},
            metadata={"schema_id": "Log"},
        )
    )
    root = "sequence: Mission()"
    smap = {
        root: _fn(root, "Sequence", None),
        "selector: Publish(d, beta)": _fn("selector: Publish(d, beta)", "Selector", root, 0),
        "sequence: Publish(d, beta)": _fn(
            "sequence: Publish(d, beta)", "Sequence", "selector: Publish(d, beta)", 1
        ),
        "precondition: ready(beta)": _fn(
            "precondition: ready(beta)", "Condition", "sequence: Publish(d, beta)", 0
        ),
        "action: Publish(d, beta)": _fn(
            "action: Publish(d, beta)", parent="sequence: Publish(d, beta)", index=1
        ),
        "selector: Log(x1)": _fn("selector: Log(x1)", "Selector", root, 1),
        "action: Log(x1)": _fn("action: Log(x1)", parent="selector: Log(x1)", index=0),
    }
    records = [
        _rec(
            0,
            [("precondition: ready(beta)", "Condition", "FAILURE")],
            {"ready(beta)": False},
            failed="precondition: ready(beta)",
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    struct = [
        h
        for h in _orders(hyps)
        if (h.evidence or {}).get("localization") == "structural_sequence_ordering"
    ]
    assert not struct


def test_exact_instance_among_duplicates() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry("Auth", BehaviorContract("Auth", provides=[add_effect("ready(?c)")]), ["c"])
    )
    cat.add(
        _entry("Publish", BehaviorContract("Publish", requires=[eq_true("ready(?c)")]), ["d", "c"])
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Publish(dBad, beta)",
            requires=[eq_true("ready(beta)")],
            parameters={"d": "dBad", "c": "beta"},
            metadata={"schema_id": "Publish"},
        )
    )
    provider.add(
        BehaviorContract(
            "action: Auth(beta)",
            provides=[add_effect("ready(beta)")],
            parameters={"c": "beta"},
            metadata={"schema_id": "Auth"},
        )
    )
    provider.add(
        BehaviorContract(
            "action: Auth(alpha)",
            provides=[add_effect("ready(alpha)")],
            parameters={"c": "alpha"},
            metadata={"schema_id": "Auth"},
        )
    )
    root = "sequence: Mission()"
    smap = {
        root: _fn(root, "Sequence", None),
        "selector: Publish(dBad, beta)": _fn(
            "selector: Publish(dBad, beta)", "Selector", root, 0
        ),
        "sequence: Publish(dBad, beta)": _fn(
            "sequence: Publish(dBad, beta)", "Sequence", "selector: Publish(dBad, beta)", 1
        ),
        "precondition: ready(beta)": _fn(
            "precondition: ready(beta)", "Condition", "sequence: Publish(dBad, beta)", 0
        ),
        "action: Publish(dBad, beta)": _fn(
            "action: Publish(dBad, beta)", parent="sequence: Publish(dBad, beta)", index=1
        ),
        "selector: Auth(alpha)": _fn("selector: Auth(alpha)", "Selector", root, 1),
        "action: Auth(alpha)": _fn("action: Auth(alpha)", parent="selector: Auth(alpha)", index=0),
        "selector: Auth(beta)": _fn("selector: Auth(beta)", "Selector", root, 2),
        "action: Auth(beta)": _fn("action: Auth(beta)", parent="selector: Auth(beta)", index=0),
    }
    records = [
        _rec(
            0,
            [("precondition: ready(beta)", "Condition", "FAILURE")],
            {"ready(beta)": False},
            failed="precondition: ready(beta)",
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    orders = [
        h
        for h in _orders(hyps)
        if (h.evidence or {}).get("localization") == "structural_sequence_ordering"
    ]
    assert len(orders) == 1
    assert "Auth(beta)" in (orders[0].evidence.get("behavior_a") or "")
    assert "Auth(alpha)" not in (orders[0].evidence.get("behavior_a") or "")


def test_missing_producer_is_not_ordering() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("Auth", BehaviorContract("Auth", provides=[add_effect("ready(?c)")]), ["c"]))
    cat.add(
        _entry("Publish", BehaviorContract("Publish", requires=[eq_true("ready(?c)")]), ["d", "c"])
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Publish(d, beta)",
            requires=[eq_true("ready(beta)")],
            parameters={"d": "d", "c": "beta"},
            metadata={"schema_id": "Publish"},
        )
    )
    root = "sequence: Mission()"
    smap = {
        root: _fn(root, "Sequence", None),
        "selector: Publish(d, beta)": _fn("selector: Publish(d, beta)", "Selector", root, 0),
        "sequence: Publish(d, beta)": _fn(
            "sequence: Publish(d, beta)", "Sequence", "selector: Publish(d, beta)", 1
        ),
        "precondition: ready(beta)": _fn(
            "precondition: ready(beta)", "Condition", "sequence: Publish(d, beta)", 0
        ),
        "action: Publish(d, beta)": _fn(
            "action: Publish(d, beta)", parent="sequence: Publish(d, beta)", index=1
        ),
    }
    records = [
        _rec(
            0,
            [("precondition: ready(beta)", "Condition", "FAILURE")],
            {"ready(beta)": False},
            failed="precondition: ready(beta)",
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    struct = [
        h
        for h in _orders(hyps)
        if (h.evidence or {}).get("localization") == "structural_sequence_ordering"
    ]
    assert not struct
    assert any(h.hypothesis_type == HYP_MISSING for h in hyps.hypotheses)


def test_q_already_true_no_ordering() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("Auth", BehaviorContract("Auth", provides=[add_effect("ready(?c)")]), ["c"]))
    cat.add(
        _entry("Publish", BehaviorContract("Publish", requires=[eq_true("ready(?c)")]), ["d", "c"])
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Publish(d, beta)",
            requires=[eq_true("ready(beta)")],
            parameters={"d": "d", "c": "beta"},
            metadata={"schema_id": "Publish"},
        )
    )
    provider.add(
        BehaviorContract(
            "action: Auth(beta)",
            provides=[add_effect("ready(beta)")],
            parameters={"c": "beta"},
            metadata={"schema_id": "Auth"},
        )
    )
    root = "sequence: Mission()"
    smap = {
        root: _fn(root, "Sequence", None),
        "selector: Publish(d, beta)": _fn("selector: Publish(d, beta)", "Selector", root, 0),
        "sequence: Publish(d, beta)": _fn(
            "sequence: Publish(d, beta)", "Sequence", "selector: Publish(d, beta)", 1
        ),
        "precondition: ready(beta)": _fn(
            "precondition: ready(beta)", "Condition", "sequence: Publish(d, beta)", 0
        ),
        "action: Publish(d, beta)": _fn(
            "action: Publish(d, beta)", parent="sequence: Publish(d, beta)", index=1
        ),
        "selector: Auth(beta)": _fn("selector: Auth(beta)", "Selector", root, 1),
        "action: Auth(beta)": _fn("action: Auth(beta)", parent="selector: Auth(beta)", index=0),
    }
    # q already true — Publish should not fail; if we force a different failure path,
    # ordering must not fire for ready(beta).
    records = [
        _rec(
            0,
            [("action: Publish(d, beta)", "Action", "FAILURE")],
            {"ready(beta)": True},
            failed="action: Publish(d, beta)",
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    struct = [
        h
        for h in _orders(hyps)
        if (h.evidence or {}).get("dependency_predicate") == "ready(beta)"
        and (h.evidence or {}).get("localization") == "structural_sequence_ordering"
    ]
    assert not struct


def test_later_restorer_depending_on_consumer_not_ordering() -> None:
    """place provides ready-like resource but requires hold from pick_up — not ordering."""
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "pick_up",
            BehaviorContract(
                "pick_up",
                requires=[eq_true("is_empty(?tool)")],
                provides=[add_effect("hold(?tool, ?part)")],
            ),
            ["hand", "tool", "part"],
        )
    )
    cat.add(
        _entry(
            "place",
            BehaviorContract(
                "place",
                requires=[eq_true("hold(?tool, ?part)")],
                provides=[add_effect("is_empty(?tool)")],
            ),
            ["hand", "tool", "part", "dest"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: pick_up(h, t, p)",
            requires=[eq_true("is_empty(t)")],
            provides=[add_effect("hold(t, p)")],
            parameters={"hand": "h", "tool": "t", "part": "p"},
            metadata={"schema_id": "pick_up"},
        )
    )
    provider.add(
        BehaviorContract(
            "action: place(h, t, p, d)",
            requires=[eq_true("hold(t, p)")],
            provides=[add_effect("is_empty(t)")],
            parameters={"hand": "h", "tool": "t", "part": "p", "dest": "d"},
            metadata={"schema_id": "place"},
        )
    )
    root = "sequence: Mission()"
    smap = {
        root: _fn(root, "Sequence", None),
        "selector: pick_up(h, t, p)": _fn("selector: pick_up(h, t, p)", "Selector", root, 0),
        "sequence: pick_up(h, t, p)": _fn(
            "sequence: pick_up(h, t, p)", "Sequence", "selector: pick_up(h, t, p)", 1
        ),
        "precondition: is_empty(t)": _fn(
            "precondition: is_empty(t)", "Condition", "sequence: pick_up(h, t, p)", 0
        ),
        "action: pick_up(h, t, p)": _fn(
            "action: pick_up(h, t, p)", parent="sequence: pick_up(h, t, p)", index=1
        ),
        "selector: place(h, t, p, d)": _fn("selector: place(h, t, p, d)", "Selector", root, 1),
        "action: place(h, t, p, d)": _fn(
            "action: place(h, t, p, d)", parent="selector: place(h, t, p, d)", index=0
        ),
    }
    records = [
        _rec(
            0,
            [("precondition: is_empty(t)", "Condition", "FAILURE")],
            {"is_empty(t)": False},
            failed="precondition: is_empty(t)",
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    struct = [
        h
        for h in _orders(hyps)
        if (h.evidence or {}).get("localization") == "structural_sequence_ordering"
    ]
    assert not struct


def test_ordering_not_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("Auth", BehaviorContract("Auth", provides=[add_effect("ready(?c)")]), ["c"]))
    cat.add(
        _entry("Publish", BehaviorContract("Publish", requires=[eq_true("ready(?c)")]), ["d", "c"])
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Publish(d, beta)",
            requires=[eq_true("ready(beta)")],
            parameters={"d": "d", "c": "beta"},
            metadata={"schema_id": "Publish"},
        )
    )
    provider.add(
        BehaviorContract(
            "action: Auth(beta)",
            provides=[add_effect("ready(beta)")],
            parameters={"c": "beta"},
            metadata={"schema_id": "Auth"},
        )
    )
    root = "sequence: Mission()"
    smap = {
        root: _fn(root, "Sequence", None),
        "selector: Publish(d, beta)": _fn("selector: Publish(d, beta)", "Selector", root, 0),
        "sequence: Publish(d, beta)": _fn(
            "sequence: Publish(d, beta)", "Sequence", "selector: Publish(d, beta)", 1
        ),
        "precondition: ready(beta)": _fn(
            "precondition: ready(beta)", "Condition", "sequence: Publish(d, beta)", 0
        ),
        "action: Publish(d, beta)": _fn(
            "action: Publish(d, beta)", parent="sequence: Publish(d, beta)", index=1
        ),
        "selector: Auth(beta)": _fn("selector: Auth(beta)", "Selector", root, 1),
        "action: Auth(beta)": _fn("action: Auth(beta)", parent="selector: Auth(beta)", index=0),
    }
    records = [
        _rec(
            0,
            [("precondition: ready(beta)", "Condition", "FAILURE")],
            {"ready(beta)": False},
            failed="precondition: ready(beta)",
        )
    ]
    hyps = _analyze(smap, records, provider, cat)
    assert any(
        (h.evidence or {}).get("localization") == "structural_sequence_ordering"
        for h in _orders(hyps)
    )
    assert not any(h.hypothesis_type == HYP_SUBSTITUTION for h in hyps.hypotheses)
