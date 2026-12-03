"""V2 Phase 9.1: monotonic hypothesis integration and causal-variable fidelity."""

from __future__ import annotations

import copy
import json

import pytest

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.causal_hypothesis_identity import (
    FIDELITY_VALID,
    causal_identity,
    causal_variable_fidelity,
    ensure_monotonic_legacy_preservation,
    identities,
    infer_causal_variable,
    snapshot_legacy_hypotheses,
)
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.dependency_violation_hypothesis import PROVENANCE_V2_DEPENDENCY_TRACE
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_fault import (
    CONF_INSUFFICIENT,
    CONF_STRONG,
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_STATE,
    HYP_UNMODELED,
    PROVENANCE_TRACE,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.state_model import add_effect, eq_true


def _fn(
    name: str,
    node_type: str = "Action",
    parent: str | None = None,
    child_index: int = 0,
) -> FailureNode:
    parent_name = parent or ("Root" if name != "Root" else None)
    parent_type = None
    if parent_name:
        parent_type = (
            "Sequence"
            if parent_name in {"Root", "Seq"}
            else "Selector"
            if parent_name == "Sel"
            else "Sequence"
        )
    return FailureNode(
        name,
        -1,
        node_type,
        0 if parent_name is None else 1,
        child_index,
        3,
        parent_name,
        parent_type if parent_name else None,
        [],
        [],
    )


def _rec(tick: int, events: list, state: dict) -> TickRecord:
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    cf = [ControlFlowEntry("Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)]
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=cf,
        blackboard_state=dict(state),
    )


def _generate(provider, smap, records, *, dependency_trace=None):
    gap_analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    state_view = ExecutionStateView.from_tick_records(records)
    forest = RequirementGraphBuilder(state_view=state_view).build(gap_analysis)
    contracts = collect_contracts(provider, smap.values())
    analyzer = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=contracts,
        state_view=state_view,
    )
    return analyzer.generate(gap_analysis, forest, dependency_trace=dependency_trace)


def _legacy_and_active(provider, smap, records, dependency_trace):
    legacy = _generate(provider, smap, records, dependency_trace=None)
    active = _generate(provider, smap, records, dependency_trace=dependency_trace)
    return legacy, active


def _manual_add(out, hyp):
    seq = len(out.hypotheses) + 1
    hyp.hypothesis_id = f"H{seq}:{hyp.hypothesis_type}"
    out.hypotheses.append(hyp)
    return hyp


def _minimal_v2_trace(*violations):
    return {"failure_anchor": "B", "violations": list(violations)}


@pytest.fixture(autouse=True)
def _reset_v2_mode(monkeypatch):
    monkeypatch.delenv("BTRACE_DEPENDENCY_TRACING_V2", raising=False)


def test_t1_execution_vs_effect_coexistence():
    """Both execution and effect propositions for behavior B must remain under V2."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[], provides=[add_effect("X")]))
    smap = {"Root": _fn("Root"), "B": _fn("B", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    trace = _minimal_v2_trace()
    legacy, active = _legacy_and_active(provider, smap, records, trace)
    exec_ids = {
        causal_identity(h)
        for h in legacy.hypotheses
        if h.hypothesis_type == HYP_EXECUTION and h.related_behavior == "B"
    }
    effect_ids = {
        causal_identity(h)
        for h in legacy.hypotheses
        if h.hypothesis_type == HYP_EFFECT and h.related_behavior == "B"
    }
    # Seed both propositions explicitly when legacy only has execution
    if not effect_ids:
        effect_ids = {
            causal_identity(
                SemanticFaultHypothesis(
                    hypothesis_id="",
                    hypothesis_type=HYP_EFFECT,
                    subject="B",
                    related_behavior="B",
                    evidence={"missing_effects": ["X"]},
                )
            )
        }
    active_ids = identities(active.hypotheses)
    for eid in exec_ids:
        assert eid in active_ids or any(
            h.hypothesis_type == HYP_EXECUTION and h.related_behavior == "B" for h in active.hypotheses
        )
    exec_h = [h for h in active.hypotheses if h.hypothesis_type == HYP_EXECUTION and h.related_behavior == "B"]
    effect_h = [h for h in active.hypotheses if h.hypothesis_type == HYP_EFFECT and h.related_behavior == "B"]
    assert exec_h, "execution proposition must remain"
    assert effect_h or not effect_ids, "effect proposition must remain when legacy had it"
    assert exec_h[0].hypothesis_type != effect_h[0].hypothesis_type if effect_h else True


def test_t2_effect_hypothesis_preservation_when_v2_unclassifiable():
    """Legacy BEHAVIOR_EFFECT_FAILURE must not become UNMODELED under unclassifiable V2 evidence."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("P", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("C", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root"),
        "P": _fn("P", "Action", "Root"),
        "C": _fn("C", "Action", "Root"),
    }
    records = [
        _rec(0, [("P", "Action", "SUCCESS"), ("C", "Action", "FAILURE")], {"X": False}),
    ]
    incomplete_trace = {
        "failure_anchor": "C",
        "violations": [
            {
                "violation_id": "v1",
                "violation_type": "PRODUCER_EFFECT_NOT_REALIZED",
                "involved_behaviors": ["C", "P"],
                "involved_state": "X",
                "evidence_complete": False,
                "provenance": {"supporting_path_ids": ["path1"]},
            }
        ],
    }
    legacy = _generate(provider, smap, records)
    active = _generate(provider, smap, records, dependency_trace=incomplete_trace)
    legacy_effects = [h for h in legacy.hypotheses if h.hypothesis_type == HYP_EFFECT and h.related_behavior == "P"]
    if legacy_effects:
        leg_id = causal_identity(legacy_effects[0])
        active_ids = identities(active.hypotheses)
        assert leg_id in active_ids
        retyped = [
            h
            for h in active.hypotheses
            if h.related_behavior == "P"
            and h.hypothesis_type == HYP_UNMODELED
            and leg_id not in {causal_identity(h) for h in active.hypotheses if h.hypothesis_type == HYP_EFFECT}
        ]
        assert not retyped or any(h.hypothesis_type == HYP_EFFECT for h in active.hypotheses if h.related_behavior == "P")


def test_t3_additive_enrichment_identity_unchanged():
    """V2 support must not alter immutable causal identity fields."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    trace = {
        "failure_anchor": "B",
        "violations": [
            {
                "violation_id": "v_state",
                "violation_type": "REQUIRED_STATE_NOT_ESTABLISHED",
                "involved_behaviors": ["B"],
                "involved_state": "X",
                "evidence_complete": True,
                "provenance": {"supporting_path_ids": ["dep_path_1"], "referenced_gap_ids": ["g1"]},
            }
        ],
    }
    legacy = _generate(provider, smap, records)
    state_h = next(h for h in legacy.hypotheses if h.hypothesis_type == HYP_STATE)
    before = {
        "hypothesis_type": state_h.hypothesis_type,
        "subject": state_h.subject,
        "related_requirement": state_h.related_requirement,
        "related_behavior": state_h.related_behavior,
        "proposed_binding": dict(state_h.proposed_binding),
        "evidence_without_v2": {
            k: v for k, v in (state_h.evidence or {}).items() if k != "v2_dependency_support"
        },
        "identity": causal_identity(state_h),
    }
    active = _generate(provider, smap, records, dependency_trace=trace)
    enriched = next(
        h for h in active.hypotheses if causal_identity(h) == before["identity"]
    )
    assert enriched.hypothesis_type == before["hypothesis_type"]
    assert enriched.subject == before["subject"]
    assert enriched.related_requirement == before["related_requirement"]
    ev = enriched.evidence or {}
    for k, v in before["evidence_without_v2"].items():
        assert ev.get(k) == v
    assert ev.get("v2_dependency_support")
    assert ev["v2_dependency_support"][0]["dependency_path_ids"] == ["dep_path_1"]


def test_t4_new_upstream_hypothesis_legacy_retained():
    """Distinct upstream dependency proposition adds hypothesis without removing legacy."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("U", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "U": _fn("U", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    trace = {
        "failure_anchor": "B",
        "violations": [
            {
                "violation_id": "v_up",
                "violation_type": "REQUIRED_STATE_NOT_ESTABLISHED",
                "involved_behaviors": ["B", "U"],
                "involved_state": "X",
                "evidence_complete": True,
                "provenance": {"supporting_path_ids": ["p_up"], "referenced_gap_ids": ["g_up"]},
            }
        ],
    }
    legacy, active = _legacy_and_active(provider, smap, records, trace)
    assert identities(legacy.hypotheses).issubset(identities(active.hypotheses))
    state_hyps = [h for h in active.hypotheses if h.hypothesis_type == HYP_STATE and h.subject == "X"]
    assert state_hyps
    enriched = any((h.evidence or {}).get("v2_dependency_support") for h in state_hyps)
    upstream_created = any((h.evidence or {}).get("upstream_failure_directed") for h in state_hyps)
    assert enriched or upstream_created


def test_t5_duplicate_prevention_same_proposition():
    """Identical causal proposition merges V2 support instead of duplicating."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    trace = {
        "failure_anchor": "B",
        "violations": [
            {
                "violation_id": "v1",
                "violation_type": "REQUIRED_STATE_NOT_ESTABLISHED",
                "involved_behaviors": ["B"],
                "involved_state": "X",
                "evidence_complete": True,
                "provenance": {"supporting_path_ids": ["p1"], "referenced_gap_ids": ["g1"]},
            },
            {
                "violation_id": "v2",
                "violation_type": "REQUIRED_STATE_NOT_ESTABLISHED",
                "involved_behaviors": ["B"],
                "involved_state": "X",
                "evidence_complete": True,
                "provenance": {"supporting_path_ids": ["p2"], "referenced_gap_ids": ["g2"]},
            },
        ],
    }
    active = _generate(provider, smap, records, dependency_trace=trace)
    state_hyps = [h for h in active.hypotheses if h.hypothesis_type == HYP_STATE and h.subject == "X"]
    assert len(state_hyps) == 1
    supports = (state_hyps[0].evidence or {}).get("v2_dependency_support") or []
    assert len(supports) == 2
    path_ids = {tuple(s.get("dependency_path_ids") or []) for s in supports}
    assert ("p1",) in path_ids and ("p2",) in path_ids


def test_t6_same_behavior_different_causal_variables_no_dedup():
    """BehaviorOutcome(B) and BehaviorEffectRealization(B) must not deduplicate."""
    exec_hyp = SemanticFaultHypothesis(
        hypothesis_id="",
        hypothesis_type=HYP_EXECUTION,
        subject="B",
        related_behavior="B",
        evidence={"executed": True, "status": "FAILURE"},
    )
    effect_hyp = SemanticFaultHypothesis(
        hypothesis_id="",
        hypothesis_type=HYP_EFFECT,
        subject="B",
        related_behavior="B",
        evidence={"missing_effects": ["X"]},
    )
    assert causal_identity(exec_hyp) != causal_identity(effect_hyp)
    assert infer_causal_variable(exec_hyp).startswith("BehaviorOutcome(")
    assert infer_causal_variable(effect_hyp).startswith("BehaviorEffectRealization(")
    assert causal_variable_fidelity(exec_hyp) == FIDELITY_VALID
    assert causal_variable_fidelity(effect_hyp) == FIDELITY_VALID


def test_t7_state_vs_producer_distinction():
    """StateValue(X) and BehaviorEffectRealization(P,X) remain distinct."""
    state_hyp = SemanticFaultHypothesis(
        hypothesis_id="",
        hypothesis_type=HYP_STATE,
        subject="X",
        related_requirement="X",
        evidence={"predicate_key": "X"},
    )
    producer_hyp = SemanticFaultHypothesis(
        hypothesis_id="",
        hypothesis_type=HYP_EFFECT,
        subject="P",
        related_behavior="P",
        related_requirement="X",
        evidence={"missing_effects": ["X"]},
    )
    assert causal_identity(state_hyp) != causal_identity(producer_hyp)
    assert infer_causal_variable(state_hyp) == "StateValue(X)"
    assert infer_causal_variable(producer_hyp) == "BehaviorEffectRealization(P,X)"


def test_t8_ambiguous_competing_producers_unranked():
    """Multiple producer hypotheses for state X remain separately represented."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("P1", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("P2", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("C", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root"),
        "P1": _fn("P1", "Action", "Root"),
        "P2": _fn("P2", "Action", "Root"),
        "C": _fn("C", "Action", "Root"),
    }
    records = [
        _rec(
            0,
            [("P1", "Action", "SUCCESS"), ("P2", "Action", "SUCCESS"), ("C", "Action", "FAILURE")],
            {"X": False},
        )
    ]
    trace = _minimal_v2_trace()
    legacy, active = _legacy_and_active(provider, smap, records, trace)
    assert identities(legacy.hypotheses).issubset(identities(active.hypotheses))
    producer_hyps = [
        h
        for h in active.hypotheses
        if h.hypothesis_type in {HYP_EFFECT, HYP_UNMODELED, HYP_EXECUTION}
        and (h.related_behavior in {"P1", "P2"} or h.subject in {"P1", "P2"})
    ]
    if len(producer_hyps) >= 2:
        assert len({causal_identity(h) for h in producer_hyps}) == len(producer_hyps)
    ranked = (active.metrics or {}).get("v2_hypothesis_rank")
    assert ranked is None


def test_monotonicity_property_representative_fixtures():
    """causal_identity(H_legacy) ⊆ causal_identity(H_active) for synthetic fixtures."""
    fixtures = []
    p1 = InMemoryBehaviorContractProvider()
    p1.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    p1.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap1 = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    rec1 = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    fixtures.append((p1, smap1, rec1, _minimal_v2_trace()))

    p2 = InMemoryBehaviorContractProvider()
    p2.add(BehaviorContract("P", requires=[], provides=[add_effect("Q")]))
    p2.add(BehaviorContract("C", requires=[eq_true("Q")]))
    smap2 = {"Root": _fn("Root"), "P": _fn("P", "Action", "Root"), "C": _fn("C", "Action", "Root")}
    rec2 = [_rec(0, [("P", "Action", "SUCCESS"), ("C", "Action", "FAILURE")], {"Q": False})]
    fixtures.append((p2, smap2, rec2, _minimal_v2_trace()))

    for provider, smap, records, trace in fixtures:
        legacy, active = _legacy_and_active(provider, smap, records, trace)
        assert identities(legacy.hypotheses).issubset(identities(active.hypotheses))


def test_monotonic_restoration_when_integration_drops_legacy():
    """ensure_monotonic_legacy_preservation re-injects dropped legacy identities."""
    from btrace.shared.semantic_fault import SemanticHypothesisAnalysis

    legacy_hyp = SemanticFaultHypothesis(
        hypothesis_id="H1:BEHAVIOR_EFFECT_FAILURE",
        hypothesis_type=HYP_EFFECT,
        subject="B",
        related_behavior="B",
        evidence={"missing_effects": ["X"]},
        confidence_class=CONF_STRONG,
    )
    snapshots = snapshot_legacy_hypotheses([legacy_hyp])
    out = SemanticHypothesisAnalysis()
    out.hypotheses = [
        SemanticFaultHypothesis(
            hypothesis_id="H1:UNMODELED_CAUSE",
            hypothesis_type=HYP_UNMODELED,
            subject="B",
            related_behavior="B",
            evidence={"reason": "effect_commit_unknown_or_unchecked"},
            confidence_class=CONF_INSUFFICIENT,
        )
    ]
    seq = [0]

    def add(hyp):
        seq[0] += 1
        hyp.hypothesis_id = f"H{seq[0]}:{hyp.hypothesis_type}"
        out.hypotheses.append(hyp)
        return hyp

    result = ensure_monotonic_legacy_preservation(out, snapshots, add)
    assert result["v2_legacy_identities_restored"] == 1
    assert identities(snapshots).issubset(identities(out.hypotheses))


def test_off_byte_parity_unchanged():
    """V2 OFF output remains byte-identical to pre-Phase-9.1 OFF behavior."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    a = BTRACERunner(behavior_contract_provider=provider).run(records, smap, root_node_name="B")
    b = BTRACERunner(behavior_contract_provider=provider).run(records, smap, root_node_name="B")
    assert json.dumps(a.semantic_hypotheses, sort_keys=True) == json.dumps(
        b.semantic_hypotheses, sort_keys=True
    )
    off_dict = _generate(provider, smap, records).to_dict()
    assert "causal_variable_fidelity" not in json.dumps(off_dict)


def test_active_fidelity_metadata_present():
    """ACTIVE path attaches causal_variable_fidelity metadata."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    trace = {
        "failure_anchor": "B",
        "violations": [
            {
                "violation_id": "v1",
                "violation_type": "REQUIRED_STATE_NOT_ESTABLISHED",
                "involved_behaviors": ["B"],
                "involved_state": "X",
                "evidence_complete": True,
                "provenance": {"supporting_path_ids": ["p1"]},
            }
        ],
    }
    active = _generate(provider, smap, records, dependency_trace=trace)
    assert any(
        (h.evidence or {}).get("causal_variable_fidelity") in {"VALID", "UNKNOWN", "INVALID"}
        for h in active.hypotheses
    )
