"""V2 Phase 9.3: relation-aware causal synthesis and root eligibility."""

from __future__ import annotations

import copy
import json
from typing import Any, Dict, List, Optional

import pytest

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.causal_evidence import (
    ADMISSIBLE,
    CausalEvidenceEntry,
    CausalEvidenceLedger,
    CausalRelation,
)
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.executable_replay import INIT_VERIFIED, VAL_CONFIRMS, VAL_CONTRADICTS
from btrace.shared.final_causal_diagnosis import (
    ELIG_SUBSUMED,
    ELIG_FACTUALLY_INCONSISTENT,
    PRIMARY_MULTIPLE,
    PRIMARY_UNKNOWN,
    FinalCausalDiagnosisSynthesizer,
)
from btrace.shared.replay_validation_semantics import (
    AUTHORITY_NEGATIVE,
    AUTHORITY_NONE,
    AUTHORITY_POSITIVE,
)
from btrace.shared.semantic_causality import VAR_BEHAVIOR_EFFECT_REALIZATION, VAR_BEHAVIOR_OUTCOME, VAR_STATE_VALUE
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_STATE,
    HYP_UNEXPECTED_STRUCTURE,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)
from btrace.shared.synthesis_eligibility import (
    EXCL_FACTUALLY_INCONSISTENT,
    EXCL_SUBSUMED,
    ROLE_DOWNSTREAM,
    ROLE_ROOT,
    build_hypothesis_relations,
    resolve_v2_synthesis_context,
)


def _entry(
    cause_id: str,
    *,
    actual: bool = True,
    admissibility: str = ADMISSIBLE,
    ancestry: Optional[List[str]] = None,
    descendants: Optional[List[str]] = None,
    variables: Optional[List[dict]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    hypothesis_id: Optional[str] = None,
    subject: Optional[str] = None,
    replay: Optional[str] = None,
    authority: str = AUTHORITY_NONE,
) -> CausalEvidenceEntry:
    meta = dict(metadata or {})
    meta.setdefault("hypothesis_type", meta.get("hypothesis_type"))
    meta["v2_replay_validation_integrity"] = {
        "executable_validation_authority": authority,
        "replay_semantic_class": "POSITIVE_CAUSAL_EVIDENCE"
        if authority == AUTHORITY_POSITIVE
        else "UNAVAILABLE_INCONCLUSIVE_EVIDENCE",
    }
    return CausalEvidenceEntry(
        cause_id=cause_id,
        source="SEMANTIC_HP",
        actual_cause=actual,
        ac1=True,
        ac2=True,
        ac3=True,
        admissibility=admissibility,
        ancestry=list(ancestry or []),
        descendants=list(descendants or []),
        causal_variables=list(variables or []),
        metadata=meta,
        hypothesis_id=hypothesis_id or cause_id,
        subject=subject,
        replay_validation=replay,
        initial_state_equivalence=INIT_VERIFIED if replay == VAL_CONFIRMS else None,
        symbolic_replay_conflict=(replay == VAL_CONTRADICTS),
    )


def _hyp(
    hid: str,
    htype: str,
    *,
    subject: str,
    requirement: Optional[str] = None,
    evidence: Optional[Dict[str, Any]] = None,
) -> SemanticFaultHypothesis:
    return SemanticFaultHypothesis(
        hypothesis_id=hid,
        hypothesis_type=htype,
        subject=subject,
        related_requirement=requirement or subject,
        related_behavior=subject,
        evidence=dict(evidence or {}),
    )


def _synthesize(
    entries: List[CausalEvidenceEntry],
    *,
    relations: Optional[List[CausalRelation]] = None,
    hypotheses: Optional[List[SemanticFaultHypothesis]] = None,
    v2_active: bool = True,
):
    ledger = CausalEvidenceLedger(entries=entries, relations=list(relations or []))
    hyp_analysis = SemanticHypothesisAnalysis(hypotheses=list(hypotheses or []))
    return FinalCausalDiagnosisSynthesizer().synthesize(
        ledger,
        hypotheses=hyp_analysis,
        v2_active=v2_active,
    )


@pytest.fixture(autouse=True)
def _reset_v2_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BTRACE_DEPENDENCY_TRACING_V2", raising=False)


def test_t1_same_chain_upstream_downstream() -> None:
    up = _entry(
        "semantic:H_up",
        metadata={"hypothesis_type": HYP_UNEXPECTED_STRUCTURE},
        hypothesis_id="H_up",
        subject="req:Q",
        variables=[{"variable_type": "NODE_PRESENCE", "subject": "blocker", "actual_value": False}],
    )
    down = _entry(
        "semantic:H_down",
        metadata={"hypothesis_type": HYP_STATE},
        hypothesis_id="H_down",
        subject="req:Q",
        variables=[
            {
                "variable_type": VAR_STATE_VALUE,
                "subject": "req:Q",
                "actual_value": False,
                "counterfactual_value": True,
            }
        ],
    )
    hyps = [
        _hyp(
            "H_up",
            HYP_UNEXPECTED_STRUCTURE,
            subject="blocker",
            requirement="req:Q",
            evidence={
                "checked_predicate": "req:Q",
                "blocker_node": "blocker",
                "blocked_path": "action:blocked",
                "blocker_status": "FAILURE",
            },
        ),
        _hyp("H_down", HYP_STATE, subject="req:Q", requirement="req:Q"),
    ]
    diag = _synthesize([up, down], hypotheses=hyps)
    assert diag.primary_root_cause_v2 == "semantic:H_up"
    assert diag.primary_root_cause_v2 != PRIMARY_MULTIPLE
    ctx = resolve_v2_synthesis_context(
        CausalEvidenceLedger(entries=[up, down]),
        [up, down],
        SemanticHypothesisAnalysis(hypotheses=hyps),
    )
    assert ctx.records["semantic:H_up"].root_eligible
    assert not ctx.records["semantic:H_down"].root_eligible
    assert ctx.records["semantic:H_down"].exclusion_reason == EXCL_SUBSUMED
    assert ctx.records["semantic:H_down"].relation_role == ROLE_DOWNSTREAM


def test_t2_independent_causes() -> None:
    a = _entry(
        "semantic:A",
        metadata={"hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE"},
        subject="alpha",
        variables=[{"variable_type": "BEHAVIOR_PRESENCE", "subject": "alpha", "actual_value": False}],
    )
    b = _entry(
        "semantic:B",
        metadata={"hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE"},
        subject="beta",
        variables=[{"variable_type": "BEHAVIOR_PRESENCE", "subject": "beta", "actual_value": False}],
    )
    diag = _synthesize([a, b])
    assert diag.primary_root_cause_v2 == PRIMARY_MULTIPLE


def test_t3_unknown_relationship_preserves_ambiguity() -> None:
    a = _entry(
        "semantic:A",
        metadata={"hypothesis_type": HYP_STATE},
        subject="q1",
        variables=[{"variable_type": VAR_STATE_VALUE, "subject": "q1", "actual_value": False}],
    )
    b = _entry(
        "semantic:B",
        metadata={"hypothesis_type": HYP_STATE},
        subject="q2",
        variables=[{"variable_type": VAR_STATE_VALUE, "subject": "q2", "actual_value": False}],
    )
    diag = _synthesize([a, b])
    assert diag.primary_root_cause_v2 == PRIMARY_MULTIPLE


def test_t4_replay_error_vs_positive_authority() -> None:
    h1 = _entry(
        "semantic:H1",
        metadata={"hypothesis_type": HYP_STATE},
        subject="q",
        authority=AUTHORITY_NONE,
        variables=[{"variable_type": VAR_STATE_VALUE, "subject": "q", "actual_value": False}],
    )
    h2 = _entry(
        "semantic:H2",
        metadata={"hypothesis_type": HYP_UNEXPECTED_STRUCTURE},
        subject="block",
        authority=AUTHORITY_POSITIVE,
        replay=VAL_CONFIRMS,
        variables=[{"variable_type": "NODE_PRESENCE", "subject": "block", "actual_value": False}],
    )
    ctx = resolve_v2_synthesis_context(
        CausalEvidenceLedger(entries=[h1, h2]),
        [h1, h2],
        None,
    )
    assert ctx.records["semantic:H1"].executable_validation_authority == AUTHORITY_NONE
    assert ctx.records["semantic:H2"].executable_validation_authority == AUTHORITY_POSITIVE
    assert ctx.records["semantic:H1"].executable_validation_authority != ctx.records["semantic:H2"].executable_validation_authority


def test_t5_two_authority_none_same_chain() -> None:
    up = _entry(
        "semantic:H_up",
        metadata={"hypothesis_type": HYP_UNEXPECTED_STRUCTURE},
        hypothesis_id="H_up",
        subject="req:Q",
        authority=AUTHORITY_NONE,
    )
    down = _entry(
        "semantic:H_down",
        metadata={"hypothesis_type": HYP_STATE},
        hypothesis_id="H_down",
        subject="req:Q",
        authority=AUTHORITY_NONE,
        variables=[{"variable_type": VAR_STATE_VALUE, "subject": "req:Q", "actual_value": False}],
    )
    hyps = [
        _hyp(
            "H_up",
            HYP_UNEXPECTED_STRUCTURE,
            subject="blocker",
            requirement="req:Q",
            evidence={
                "checked_predicate": "req:Q",
                "blocker_node": "blocker",
                "blocked_path": "action:blocked",
                "blocker_status": "FAILURE",
            },
        ),
        _hyp("H_down", HYP_STATE, subject="req:Q", requirement="req:Q"),
    ]
    diag = _synthesize([up, down], hypotheses=hyps)
    assert diag.primary_root_cause_v2 == "semantic:H_up"


def test_t6_factual_execution_contradiction() -> None:
    h = _entry(
        "semantic:H_exec",
        metadata={"hypothesis_type": HYP_EXECUTION, "executed": True},
        subject="action:B",
        variables=[
            {
                "variable_type": VAR_BEHAVIOR_OUTCOME,
                "subject": "action:B",
                "actual_value": "SUCCESS",
                "counterfactual_value": "SUCCESS",
            }
        ],
    )
    ctx = resolve_v2_synthesis_context(CausalEvidenceLedger(entries=[h]), [h], None)
    assert not ctx.records["semantic:H_exec"].root_eligible
    assert ctx.records["semantic:H_exec"].exclusion_reason == EXCL_FACTUALLY_INCONSISTENT
    diag = _synthesize([h])
    assert diag.primary_root_cause_v2 == PRIMARY_UNKNOWN
    assert any(
        c.get("cause_id") == "semantic:H_exec" for c in diag.replay_contradicted
    ) or any(
        c.get("selection_eligibility") == ELIG_FACTUALLY_INCONSISTENT
        for c in diag.replay_contradicted
    )


def test_t7_effect_failure_remains_eligible() -> None:
    h = _entry(
        "semantic:H_effect",
        metadata={"hypothesis_type": HYP_EFFECT},
        subject="action:B",
        variables=[
            {
                "variable_type": VAR_BEHAVIOR_EFFECT_REALIZATION,
                "subject": "action:B",
                "effect_key": "effect:X",
                "actual_value": False,
                "ac1_supported": True,
            }
        ],
    )
    ctx = resolve_v2_synthesis_context(CausalEvidenceLedger(entries=[h]), [h], None)
    assert ctx.records["semantic:H_effect"].root_eligible
    diag = _synthesize([h])
    assert diag.primary_root_cause_v2 == "semantic:H_effect"


def test_t8_execution_effect_coexistence() -> None:
    exec_h = _entry(
        "semantic:H_exec",
        metadata={"hypothesis_type": HYP_EXECUTION, "executed": True},
        subject="action:B",
        variables=[
            {
                "variable_type": VAR_BEHAVIOR_OUTCOME,
                "subject": "action:B",
                "actual_value": "SUCCESS",
            }
        ],
    )
    effect_h = _entry(
        "semantic:H_effect",
        metadata={"hypothesis_type": HYP_EFFECT},
        subject="action:B",
        variables=[
            {
                "variable_type": VAR_BEHAVIOR_EFFECT_REALIZATION,
                "subject": "action:B",
                "effect_key": "effect:X",
                "actual_value": False,
                "ac1_supported": True,
            }
        ],
    )
    diag = _synthesize([exec_h, effect_h])
    assert diag.primary_root_cause_v2 == "semantic:H_effect"
    ctx = resolve_v2_synthesis_context(
        CausalEvidenceLedger(entries=[exec_h, effect_h]),
        [exec_h, effect_h],
        None,
    )
    assert not ctx.records["semantic:H_exec"].root_eligible
    assert ctx.records["semantic:H_effect"].root_eligible


def test_t9_downstream_state_projection() -> None:
    producer = _entry(
        "semantic:H_prod",
        metadata={"hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE"},
        subject="producer:P",
        variables=[{"variable_type": "BEHAVIOR_PRESENCE", "subject": "producer:P", "actual_value": False}],
    )
    state = _entry(
        "semantic:H_state",
        metadata={"hypothesis_type": HYP_STATE},
        subject="req:Q",
        variables=[{"variable_type": VAR_STATE_VALUE, "subject": "req:Q", "actual_value": False}],
    )
    relations = [
        CausalRelation("semantic:H_prod", "semantic:H_state", "produces_state", "requirement_producer"),
    ]
    diag = _synthesize([producer, state], relations=relations)
    assert diag.primary_root_cause_v2 == "semantic:H_prod"


def test_t10_no_relation_overreach_same_behavior() -> None:
    exec_h = _entry(
        "semantic:H_exec",
        metadata={"hypothesis_type": HYP_EXECUTION},
        subject="action:B",
        variables=[{"variable_type": VAR_BEHAVIOR_OUTCOME, "subject": "action:B", "actual_value": "FAILURE"}],
    )
    effect_h = _entry(
        "semantic:H_effect",
        metadata={"hypothesis_type": HYP_EFFECT},
        subject="action:B",
        variables=[
            {
                "variable_type": VAR_BEHAVIOR_EFFECT_REALIZATION,
                "subject": "action:B",
                "effect_key": "X",
                "actual_value": False,
            }
        ],
    )
    rels = build_hypothesis_relations(
        CausalEvidenceLedger(entries=[exec_h, effect_h]),
        [exec_h, effect_h],
        None,
    )
    grounded_upstream = [
        r for r in rels if r.relation == "UPSTREAM_OF" and r.grounded and r.source_id == "semantic:H_exec"
    ]
    assert not grounded_upstream
    ctx = resolve_v2_synthesis_context(
        CausalEvidenceLedger(entries=[exec_h, effect_h]),
        [exec_h, effect_h],
        None,
    )
    assert ctx.records["semantic:H_exec"].root_eligible
    assert ctx.records["semantic:H_effect"].root_eligible


def test_replay_negative_not_root_eligible() -> None:
    h = _entry(
        "semantic:H",
        metadata={"hypothesis_type": HYP_STATE},
        subject="q",
        authority=AUTHORITY_NEGATIVE,
        replay=VAL_CONTRADICTS,
    )
    ctx = resolve_v2_synthesis_context(CausalEvidenceLedger(entries=[h]), [h], None)
    assert not ctx.records["semantic:H"].root_eligible


def test_off_byte_parity_unchanged() -> None:
    a = _entry(
        "semantic:A",
        metadata={"hypothesis_type": HYP_STATE},
        subject="q",
        variables=[{"variable_type": VAR_STATE_VALUE, "subject": "q", "actual_value": False}],
    )
    b = _entry(
        "semantic:B",
        metadata={"hypothesis_type": HYP_STATE},
        subject="q2",
        variables=[{"variable_type": VAR_STATE_VALUE, "subject": "q2", "actual_value": False}],
    )
    ledger = CausalEvidenceLedger(entries=[a, b])
    off = FinalCausalDiagnosisSynthesizer().synthesize(copy.deepcopy(ledger), v2_active=False)
    off2 = FinalCausalDiagnosisSynthesizer().synthesize(copy.deepcopy(ledger), v2_active=False)
    assert off.to_dict() == off2.to_dict()
    assert "v2_root_eligibility" not in off.evidence_summary


def test_v2_active_emits_provenance_metadata() -> None:
    h = _entry(
        "semantic:H",
        metadata={"hypothesis_type": HYP_STATE},
        subject="q",
        variables=[{"variable_type": VAR_STATE_VALUE, "subject": "q", "actual_value": False}],
    )
    diag = _synthesize([h])
    assert "v2_root_eligibility" in diag.evidence_summary
    assert "v2_hypothesis_relations" in diag.evidence_summary
    assert "v2_relation_roles" in diag.evidence_summary
