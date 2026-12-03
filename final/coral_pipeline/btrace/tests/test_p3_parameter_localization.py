"""P3 — generic consumer-induced parameter localization tests."""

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
    HYP_PARAM,
    HYP_SUBSTITUTION,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.semantic_types import BehaviorParameter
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


def _entry(bid, contract, parameter_schema=None, parameters=None):
    names = list(parameter_schema or [])
    params = list(parameters or [BehaviorParameter(n, role=n) for n in names])
    return CatalogueEntry(
        behavior_id=bid,
        contract=contract,
        parameter_schema=names,
        parameters=params,
    )


def _analyze(smap, records, provider, cat):
    # Mirror KIOS: condition nodes declare the grounded predicate they check.
    for name in smap:
        if str(name).startswith("precondition:") or str(name).startswith("target:"):
            pred = str(name).split(":", 1)[1].strip()
            if not pred:
                continue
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
    hyps = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=contracts,
        state_view=ExecutionStateView.from_tick_records(records),
        domain_catalogue=cat,
    ).generate(analysis, forest)
    return hyps


def _params(hyps):
    return [h for h in hyps.hypotheses if h.hypothesis_type == HYP_PARAM]


def test_correct_behavior_localization_consumer_induced() -> None:
    """Wrong param on Publish destination; upstream Load is not blamed."""
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "Load",
            BehaviorContract(
                "Load",
                provides=[add_effect("ready(?channel)")],
                parameters={"channel": "?channel"},
            ),
            parameter_schema=["channel"],
        )
    )
    cat.add(
        _entry(
            "Publish",
            BehaviorContract(
                "Publish",
                requires=[eq_true("ready(?channel)"), eq_true("approved(?document)")],
                provides=[add_effect("sent(?document, ?channel)")],
                parameters={"document": "?document", "channel": "?channel"},
            ),
            parameter_schema=["document", "channel"],
            parameters=[
                BehaviorParameter("document", role="document"),
                BehaviorParameter("channel", role="destination"),
            ],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Load(alpha)",
            provides=[add_effect("ready(alpha)")],
            parameters={"channel": "alpha"},
            metadata={"schema_id": "Load", "predicate": "Load"},
        )
    )
    provider.add(
        BehaviorContract(
            "action: Publish(doc1, beta)",
            requires=[eq_true("ready(beta)"), eq_true("approved(doc1)")],
            parameters={"document": "doc1", "channel": "beta"},
            metadata={"schema_id": "Publish", "predicate": "Publish"},
        )
    )
    sel = "selector: Publish(doc1, beta)"
    seq = "sequence: Publish(doc1, beta)"
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "selector: Load(alpha)": _fn("selector: Load(alpha)", "Selector", "Root", 0),
        "sequence: Load(alpha)": _fn("sequence: Load(alpha)", "Sequence", "selector: Load(alpha)", 1),
        "action: Load(alpha)": _fn("action: Load(alpha)", parent="sequence: Load(alpha)", index=0),
        sel: _fn(sel, "Selector", "Root", 1),
        seq: _fn(seq, "Sequence", sel, 1),
        "precondition: ready(beta)": _fn(
            "precondition: ready(beta)", "Condition", seq, 0, "Sequence"
        ),
        "action: Publish(doc1, beta)": _fn("action: Publish(doc1, beta)", parent=seq, index=1),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("action: Load(alpha)", "Action", "SUCCESS")],
            control_flow=[
                ControlFlowEntry("Root", "Sequence", ["action: Load(alpha)"], "RUNNING", None)
            ],
            blackboard_state={"ready(alpha)": True, "approved(doc1)": True, "ready(beta)": False},
        ),
        TickRecord(
            tick=1,
            node_events=[
                NodeEvent("precondition: ready(beta)", "Condition", "FAILURE"),
                NodeEvent(sel, "Selector", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry(
                    "Root",
                    "Sequence",
                    ["precondition: ready(beta)"],
                    "FAILURE",
                    "precondition: ready(beta)",
                )
            ],
            blackboard_state={"ready(alpha)": True, "approved(doc1)": True, "ready(beta)": False},
        ),
    ]
    hyps = _analyze(smap, records, provider, cat)
    params = _params(hyps)
    assert params
    # P6.2: symmetric producer/consumer evidence may emit both; consumer must remain.
    consumer = [
        h
        for h in params
        if (h.evidence or {}).get("localization") == "consumer_induced_requirement"
    ]
    assert consumer
    hit = consumer[0]
    assert hit.related_behavior == "Publish"
    assert "Publish" in (hit.subject or "")
    assert "Load" not in (hit.subject or "")
    ev = hit.evidence or {}
    assert ev.get("parameter_name") == "channel"
    assert ev.get("parameter_role") == "destination"
    assert ev.get("observed_binding", {}).get("channel") == "beta"
    assert ev.get("required_binding", {}).get("channel") == "alpha"
    assert ev.get("localization") == "consumer_induced_requirement"
    producer = [
        h
        for h in params
        if (h.evidence or {}).get("localization") == "producer_executed_grounding"
    ]
    if producer:
        assert (producer[0].evidence or {}).get("ambiguity_group_id") == (
            hit.evidence or {}
        ).get("ambiguity_group_id")
        assert (hit.evidence or {}).get("parameter_classification") == (
            "PRODUCER_CONSUMER_AMBIGUOUS"
        )


def test_only_mismatched_parameter_selected() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "Load",
            BehaviorContract("Load", provides=[add_effect("ready(?channel)")]),
            parameter_schema=["channel"],
        )
    )
    cat.add(
        _entry(
            "Publish",
            BehaviorContract(
                "Publish",
                requires=[eq_true("ready(?channel)")],
                parameters={"document": "?document", "channel": "?channel"},
            ),
            parameter_schema=["document", "channel"],
            parameters=[
                BehaviorParameter("document", role="document"),
                BehaviorParameter("channel", role="destination"),
            ],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Load(alpha)",
            provides=[add_effect("ready(alpha)")],
            parameters={"channel": "alpha"},
            metadata={"schema_id": "Load"},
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
    seq = "sequence: Publish(doc1, beta)"
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "action: Load(alpha)": _fn("action: Load(alpha)", index=0),
        "selector: Publish(doc1, beta)": _fn(
            "selector: Publish(doc1, beta)", "Selector", "Root", 1
        ),
        seq: _fn(seq, "Sequence", "selector: Publish(doc1, beta)", 1),
        "precondition: ready(beta)": _fn("precondition: ready(beta)", "Condition", seq, 0),
        "action: Publish(doc1, beta)": _fn("action: Publish(doc1, beta)", parent=seq, index=1),
    }
    records = [
        _rec(0, [("action: Load(alpha)", "Action", "SUCCESS")], {"ready(alpha)": True, "ready(beta)": False}),
        _rec(
            1,
            [("precondition: ready(beta)", "Condition", "FAILURE")],
            {"ready(alpha)": True, "ready(beta)": False},
        ),
    ]
    hyps = _analyze(smap, records, provider, cat)
    params = _params(hyps)
    consumer = [
        h
        for h in params
        if (h.evidence or {}).get("localization") == "consumer_induced_requirement"
    ]
    assert len(consumer) == 1
    assert consumer[0].evidence.get("mismatched_parameters") == ["channel"]
    assert "document" not in (consumer[0].evidence.get("mismatched_parameters") or [])
    for h in params:
        assert "document" not in ((h.evidence or {}).get("mismatched_parameters") or [])


def test_producer_side_parameter_still_works() -> None:
    """Canonical phase9: producer A wrong binding — still localizes to A."""
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "A",
            BehaviorContract("A", provides=[add_effect("q(?x)")]),
            parameter_schema=["x"],
            parameters=[BehaviorParameter("x", role="x")],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[add_effect("q(v1)")],
            parameters={"x": "v1"},
            metadata={"schema_id": "A", "predicate": "A"},
        )
    )
    provider.add(BehaviorContract("C", requires=[eq_true("q(v2)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A": _fn("A", index=0),
        "C": _fn("C", index=1),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "SUCCESS")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A", "C"], "RUNNING", None)],
            blackboard_state={"q(v1)": True, "q(v2)": False},
        ),
        TickRecord(
            tick=1,
            node_events=[NodeEvent("C", "Action", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A", "C"], "FAILURE", "C")],
            blackboard_state={"q(v1)": True, "q(v2)": False},
        ),
    ]
    hyps = _analyze(smap, records, provider, cat)
    params = _params(hyps)
    assert params
    assert params[0].related_behavior == "A" or params[0].subject == "A"
    assert params[0].evidence.get("observed_binding", {}).get("x") == "v1"
    assert params[0].evidence.get("required_binding", {}).get("x") == "v2"


def test_neighbor_same_role_not_blamed() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "Load",
            BehaviorContract("Load", provides=[add_effect("ready(?channel)")]),
            parameter_schema=["channel"],
        )
    )
    cat.add(
        _entry(
            "Publish",
            BehaviorContract(
                "Publish",
                requires=[eq_true("ready(?channel)")],
                parameters={"document": "?document", "channel": "?channel"},
            ),
            parameter_schema=["document", "channel"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Load(alpha)",
            provides=[add_effect("ready(alpha)")],
            parameters={"channel": "alpha"},
            metadata={"schema_id": "Load"},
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
    seq = "sequence: Publish(doc1, beta)"
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "action: Load(alpha)": _fn("action: Load(alpha)", index=0),
        "selector: Publish(doc1, beta)": _fn(
            "selector: Publish(doc1, beta)", "Selector", "Root", 1
        ),
        seq: _fn(seq, "Sequence", "selector: Publish(doc1, beta)", 1),
        "precondition: ready(beta)": _fn("precondition: ready(beta)", "Condition", seq, 0),
        "action: Publish(doc1, beta)": _fn("action: Publish(doc1, beta)", parent=seq, index=1),
    }
    records = [
        _rec(0, [("action: Load(alpha)", "Action", "SUCCESS")], {"ready(alpha)": True, "ready(beta)": False}),
        _rec(
            1,
            [("precondition: ready(beta)", "Condition", "FAILURE")],
            {"ready(alpha)": True, "ready(beta)": False},
        ),
    ]
    hyps = _analyze(smap, records, provider, cat)
    params = _params(hyps)
    # Consumer locus must be present. Symmetric producer Load may also appear (P6.2).
    consumer = [
        h
        for h in params
        if (h.evidence or {}).get("localization") == "consumer_induced_requirement"
    ]
    assert consumer
    assert all("Publish" in (h.subject or "") for h in consumer)
    # No unrelated Publish/document-only blame; only channel.
    for h in params:
        m = (h.evidence or {}).get("mismatched_parameters") or []
        assert "document" not in m


def test_correct_instance_among_duplicates() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "Load",
            BehaviorContract("Load", provides=[add_effect("ready(?channel)")]),
            parameter_schema=["channel"],
        )
    )
    cat.add(
        _entry(
            "Publish",
            BehaviorContract(
                "Publish",
                requires=[eq_true("ready(?channel)")],
                parameters={"document": "?document", "channel": "?channel"},
            ),
            parameter_schema=["document", "channel"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Load(alpha)",
            provides=[add_effect("ready(alpha)")],
            parameters={"channel": "alpha"},
            metadata={"schema_id": "Load"},
        )
    )
    provider.add(
        BehaviorContract(
            "action: Publish(docOK, alpha)",
            requires=[eq_true("ready(alpha)")],
            parameters={"document": "docOK", "channel": "alpha"},
            metadata={"schema_id": "Publish"},
        )
    )
    provider.add(
        BehaviorContract(
            "action: Publish(docBad, beta)",
            requires=[eq_true("ready(beta)")],
            parameters={"document": "docBad", "channel": "beta"},
            metadata={"schema_id": "Publish"},
        )
    )
    seq_ok = "sequence: Publish(docOK, alpha)"
    seq_bad = "sequence: Publish(docBad, beta)"
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "action: Load(alpha)": _fn("action: Load(alpha)", index=0),
        "selector: Publish(docOK, alpha)": _fn(
            "selector: Publish(docOK, alpha)", "Selector", "Root", 1
        ),
        seq_ok: _fn(seq_ok, "Sequence", "selector: Publish(docOK, alpha)", 1),
        "action: Publish(docOK, alpha)": _fn("action: Publish(docOK, alpha)", parent=seq_ok, index=0),
        "selector: Publish(docBad, beta)": _fn(
            "selector: Publish(docBad, beta)", "Selector", "Root", 2
        ),
        seq_bad: _fn(seq_bad, "Sequence", "selector: Publish(docBad, beta)", 1),
        "precondition: ready(beta)": _fn("precondition: ready(beta)", "Condition", seq_bad, 0),
        "action: Publish(docBad, beta)": _fn("action: Publish(docBad, beta)", parent=seq_bad, index=1),
    }
    records = [
        _rec(0, [("action: Load(alpha)", "Action", "SUCCESS")], {"ready(alpha)": True, "ready(beta)": False}),
        _rec(
            1,
            [("precondition: ready(beta)", "Condition", "FAILURE")],
            {"ready(alpha)": True, "ready(beta)": False},
        ),
    ]
    hyps = _analyze(smap, records, provider, cat)
    params = _params(hyps)
    assert params
    consumer = [
        h
        for h in params
        if (h.evidence or {}).get("localization") == "consumer_induced_requirement"
    ]
    assert consumer
    assert "docBad" in (consumer[0].subject or "")
    assert "docOK" not in (consumer[0].subject or "")
    # Producer Load may also appear under ambiguity; it must not point at docOK Publish.
    for h in params:
        assert "docOK" not in (h.subject or "")


def test_no_parameter_for_missing_behavior() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("Only", BehaviorContract("Only", provides=[add_effect("q(x)")])))
    provider = InMemoryBehaviorContractProvider()
    smap = {"Root": _fn("Root", "Sequence", None), "C(x)": _fn("C(x)", parent="Root", index=0)}
    records = [_rec(0, [("C(x)", "Action", "FAILURE")], {"q(x)": False})]
    hyps = _analyze(smap, records, provider, cat)
    assert HYP_PARAM not in {h.hypothesis_type for h in hyps.hypotheses} or not _params(hyps)


def test_no_parameter_for_execution_failure() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "A",
            BehaviorContract("A", requires=[eq_true("pre")], provides=[add_effect("q")]),
            parameter_schema=["x"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(v)", requires=[eq_true("pre")], parameters={"x": "v"}))
    smap = {"Root": _fn("Root", "Sequence", None), "A(v)": _fn("A(v)")}
    records = [_rec(0, [("A(v)", "Action", "FAILURE")], {"pre": True, "q": False})]
    hyps = _analyze(smap, records, provider, cat)
    types = {h.hypothesis_type for h in hyps.hypotheses}
    assert HYP_EXECUTION in types or HYP_EFFECT in types or HYP_MISSING in types
    # No consumer-induced parameter hyp with unsupported candidate.
    for h in _params(hyps):
        assert h.evidence.get("localization") != "consumer_induced_requirement"


def test_parameter_not_substitution() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "Load",
            BehaviorContract("Load", provides=[add_effect("ready(?channel)")]),
            parameter_schema=["channel"],
        )
    )
    cat.add(
        _entry(
            "Publish",
            BehaviorContract(
                "Publish",
                requires=[eq_true("ready(?channel)")],
                parameters={"document": "?document", "channel": "?channel"},
            ),
            parameter_schema=["document", "channel"],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "action: Load(alpha)",
            provides=[add_effect("ready(alpha)")],
            parameters={"channel": "alpha"},
            metadata={"schema_id": "Load"},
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
    seq = "sequence: Publish(doc1, beta)"
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "action: Load(alpha)": _fn("action: Load(alpha)", index=0),
        "selector: Publish(doc1, beta)": _fn(
            "selector: Publish(doc1, beta)", "Selector", "Root", 1
        ),
        seq: _fn(seq, "Sequence", "selector: Publish(doc1, beta)", 1),
        "precondition: ready(beta)": _fn("precondition: ready(beta)", "Condition", seq, 0),
        "action: Publish(doc1, beta)": _fn("action: Publish(doc1, beta)", parent=seq, index=1),
    }
    records = [
        _rec(0, [("action: Load(alpha)", "Action", "SUCCESS")], {"ready(alpha)": True, "ready(beta)": False}),
        _rec(
            1,
            [("precondition: ready(beta)", "Condition", "FAILURE")],
            {"ready(alpha)": True, "ready(beta)": False},
        ),
    ]
    hyps = _analyze(smap, records, provider, cat)
    assert _params(hyps)
    assert not any(h.hypothesis_type == HYP_SUBSTITUTION for h in hyps.hypotheses)
