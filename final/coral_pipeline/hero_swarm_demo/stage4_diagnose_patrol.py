#!/usr/bin/env python3
"""
Stage 4 (patrol) — diagnose the captured faulty 3-checkpoint patrol run.

Same Steps 9–14 + 16 path as ``stage4_diagnose_from_capture.py``, pointed at
patrol capture artifacts and ``make_patrol_provider``.

Explicitly confirms the fault type that motivated this scenario:
  STATE_REQUIREMENT_FAILURE on route_clear_B_to_C, zero producers,
  REMOVE_NODE of route_clear_check — do not assume transfer from heading_check.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_DEMO = Path(__file__).resolve().parent
_CORAL = _DEMO.parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

from btrace.shared.behavior_contract import collect_contracts  # noqa: E402
from btrace.shared.causal_evidence import CausalEvidenceReconciler  # noqa: E402
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer  # noqa: E402
from btrace.shared.data_types import (  # noqa: E402
    BlackboardDelta,
    BlackboardReadRef,
    ControlFlowEntry,
    FailureNode,
    NodeEvent,
    TickRecord,
)
from btrace.shared.effect_commit import BehaviorEffectCommit  # noqa: E402
from btrace.shared.execution_state import ExecutionStateView  # noqa: E402
from btrace.shared.final_causal_diagnosis import (  # noqa: E402
    FinalCausalDiagnosis,
    FinalCausalDiagnosisSynthesizer,
)
from btrace.shared.requirement_graph import RequirementGraphBuilder  # noqa: E402
from btrace.shared.semantic_causality import SemanticActualCauseAnalyzer  # noqa: E402
from btrace.shared.semantic_counterfactual import SemanticCounterfactualEngine  # noqa: E402
from btrace.shared.semantic_fault import (  # noqa: E402
    HYP_STATE,
    SemanticHypothesisAnalyzer,
)
from contracts import (  # noqa: E402
    ROUTE_CLEAR_B_TO_C,
    ROUTE_CLEAR_CHECK,
    make_patrol_provider,
)

CAPTURES_DIR = _DEMO / "captures"
TICK_RECORDS_PATH = CAPTURES_DIR / "hero_patrol_tick_records.json"
STRUCTURE_MAP_PATH = CAPTURES_DIR / "hero_patrol_structure_map.json"
DIAGNOSIS_PATH = CAPTURES_DIR / "hero_patrol_stage4_diagnosis.json"


def tick_record_from_dict(payload: Mapping[str, Any]) -> TickRecord:
    return TickRecord(
        tick=int(payload["tick"]),
        node_events=[
            NodeEvent(
                node_name=str(e["node_name"]),
                node_type=str(e["node_type"]),
                status=str(e["status"]),
            )
            for e in payload.get("node_events") or []
        ],
        control_flow=[
            ControlFlowEntry(
                composite_name=str(c["composite_name"]),
                composite_type=str(c["composite_type"]),
                children=[str(x) for x in (c.get("children") or [])],
                final_status=str(c["final_status"]),
                failed_child=c.get("failed_child"),
            )
            for c in payload.get("control_flow") or []
        ],
        blackboard_state=dict(payload.get("blackboard_state") or {}),
        blackboard_updates=[
            BlackboardDelta(
                tick=int(u["tick"]),
                key=str(u["key"]),
                new_value=u.get("new_value"),
                old_value=u.get("old_value"),
                writer_node=u.get("writer_node"),
            )
            for u in payload.get("blackboard_updates") or []
        ],
        blackboard_reads=[
            BlackboardReadRef(node_name=str(r["node_name"]), key=str(r["key"]))
            for r in payload.get("blackboard_reads") or []
        ],
        effect_commits=[
            BehaviorEffectCommit.from_dict(c)
            for c in payload.get("effect_commits") or []
        ],
    )


def failure_node_from_dict(payload: Mapping[str, Any]) -> FailureNode:
    return FailureNode(
        node_name=str(payload["node_name"]),
        tick=int(payload.get("tick", -1)),
        node_type=str(payload["node_type"]),
        depth=int(payload.get("depth", 0)),
        child_index=int(payload.get("child_index", 0)),
        sibling_count=int(payload.get("sibling_count", 1)),
        parent_name=payload.get("parent_name"),
        parent_type=payload.get("parent_type"),
        blackboard_reads=list(payload.get("blackboard_reads") or []),
        blackboard_writes=list(payload.get("blackboard_writes") or []),
    )


def load_capture(
    tick_path: Path = TICK_RECORDS_PATH,
    map_path: Path = STRUCTURE_MAP_PATH,
) -> Tuple[List[TickRecord], Dict[str, FailureNode]]:
    if not tick_path.is_file() or not map_path.is_file():
        raise FileNotFoundError(
            f"Missing patrol Stage-3 artifacts. Expected:\n  {tick_path}\n  {map_path}\n"
            "Run stage3_capture_patrol_faulty.py first."
        )
    tick_raw = json.loads(tick_path.read_text(encoding="utf-8"))
    map_raw = json.loads(map_path.read_text(encoding="utf-8"))
    tick_records = [tick_record_from_dict(row) for row in tick_raw]
    structure_map = {
        str(name): failure_node_from_dict(node) for name, node in map_raw.items()
    }
    return tick_records, structure_map


def _infer_root_name(structure_map: Mapping[str, FailureNode]) -> str:
    for name, node in structure_map.items():
        if node.node_type == "Sequence" and node.parent_name is None:
            return name
    for name, node in structure_map.items():
        if node.node_type == "Sequence":
            return name
    return next(iter(structure_map))


def _hyp_summary(hyp: Any) -> str:
    return (
        f"{getattr(hyp, 'hypothesis_id', '?')} "
        f"type={getattr(hyp, 'hypothesis_type', '?')} "
        f"subject={getattr(hyp, 'subject', None) or getattr(hyp, 'related_behavior', None)} "
        f"related_behavior={getattr(hyp, 'related_behavior', None)}"
    )


def _derive_remove_hint(
    diagnosis: FinalCausalDiagnosis,
    hypotheses: Sequence[Any],
) -> Optional[Dict[str, Any]]:
    """REMOVE_NODE hint for the orphan route_clear_check precondition.

    Prefer primary_root_cause when it already names the fault. Otherwise derive
    from an eligible STATE_REQUIREMENT_FAILURE hypothesis that has zero
    producers / orphan_requirement and consumer ``route_clear_check`` — the
    synthesizer often leaves primary UNKNOWN here because AC1 sees the
    predicate as ``state_unobserved`` (never written), even though AC2
    (STATE_REPAIR) flips the mission to SUCCESS. For this fault type the
    correct structural intervention is still REMOVE_NODE of the consumer.
    """
    primary = diagnosis.primary_root_cause or {}
    blob = json.dumps(primary, default=str)
    if ROUTE_CLEAR_CHECK in blob or ROUTE_CLEAR_B_TO_C in blob:
        return {
            "intervention_kind": "REMOVE_NODE",
            "subject": ROUTE_CLEAR_CHECK,
            "note": (
                "Derived hint from primary_root_cause; full structural_interventions "
                "payloads are produced by btrace.integrations.kios_repair, not "
                "FinalCausalDiagnosisSynthesizer."
            ),
            "derivation": "primary_root_cause",
        }

    for hyp in hypotheses:
        if getattr(hyp, "hypothesis_type", None) != HYP_STATE:
            continue
        ev = getattr(hyp, "evidence", None) or {}
        pred = getattr(hyp, "subject", None) or getattr(hyp, "related_requirement", None)
        consumer = ev.get("consumer") or getattr(hyp, "related_behavior", None)
        producers = list(ev.get("producer_candidates") or [])
        orphan = bool(ev.get("orphan_requirement") or ev.get("no_known_producer"))
        if pred != ROUTE_CLEAR_B_TO_C:
            continue
        if consumer != ROUTE_CLEAR_CHECK:
            continue
        if producers or not orphan:
            continue
        return {
            "intervention_kind": "REMOVE_NODE",
            "subject": ROUTE_CLEAR_CHECK,
            "note": (
                "Derived from STATE_REQUIREMENT_FAILURE on "
                f"{ROUTE_CLEAR_B_TO_C} with zero producers / orphan_requirement "
                f"(consumer={ROUTE_CLEAR_CHECK}). Primary synthesizer may remain "
                "UNKNOWN when AC1 reports state_unobserved for a never-written key; "
                "AC2 still shows mission success under STATE_REPAIR. Structural "
                "repair for this fault type is REMOVE_NODE of the orphan check."
            ),
            "derivation": "orphan_state_requirement_failure",
            "source_hypothesis_id": getattr(hyp, "hypothesis_id", None),
        }
    return None


def confirm_orphan_remove_node(
    hypotheses: Sequence[Any],
    diagnosis: FinalCausalDiagnosis,
    remove_hint: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Explicit confirmation block — the whole point of this fault type.

    Checks STATE_REQUIREMENT_FAILURE on route_clear_B_to_C with zero
    producers / orphan_requirement, consumer route_clear_check, and
    derived REMOVE_NODE of that node.
    """
    state_hyps = [
        h
        for h in hypotheses
        if getattr(h, "hypothesis_type", None) == HYP_STATE
        and (
            getattr(h, "subject", None) == ROUTE_CLEAR_B_TO_C
            or getattr(h, "related_requirement", None) == ROUTE_CLEAR_B_TO_C
            or getattr(h, "related_behavior", None) == ROUTE_CLEAR_CHECK
        )
    ]
    producer_counts: List[int] = []
    orphan_flags: List[bool] = []
    consumers: List[Optional[str]] = []
    for hyp in state_hyps:
        ev = getattr(hyp, "evidence", None) or {}
        producers = list(ev.get("producer_candidates") or [])
        producer_counts.append(len(producers))
        orphan_flags.append(
            bool(ev.get("orphan_requirement") or ev.get("no_known_producer"))
        )
        consumers.append(ev.get("consumer") or getattr(hyp, "related_behavior", None))

    zero_producers = bool(state_hyps) and all(n == 0 for n in producer_counts)
    orphan_ok = bool(state_hyps) and all(orphan_flags)
    consumer_ok = any(c == ROUTE_CLEAR_CHECK for c in consumers)
    remove_ok = (
        remove_hint is not None
        and remove_hint.get("intervention_kind") == "REMOVE_NODE"
        and remove_hint.get("subject") == ROUTE_CLEAR_CHECK
    )
    primary_blob = json.dumps(diagnosis.primary_root_cause or {}, default=str)
    primary_implicates = (
        ROUTE_CLEAR_CHECK in primary_blob or ROUTE_CLEAR_B_TO_C in primary_blob
    )

    confirmed = bool(
        state_hyps and zero_producers and orphan_ok and consumer_ok and remove_ok
    )
    return {
        "confirmed": confirmed,
        "state_requirement_failure_hypotheses": len(state_hyps),
        "hypothesis_type_expected": HYP_STATE,
        "predicate": ROUTE_CLEAR_B_TO_C,
        "consumer_node": ROUTE_CLEAR_CHECK,
        "zero_producers": zero_producers,
        "producer_candidate_counts": producer_counts,
        "orphan_requirement": orphan_ok,
        "consumer_is_route_clear_check": consumer_ok,
        "primary_implicates_fault": primary_implicates,
        "derived_remove_node": remove_ok,
        "remove_hint_derivation": (remove_hint or {}).get("derivation"),
        "derived_remove_hint": remove_hint,
        "hypothesis_summaries": [_hyp_summary(h) for h in state_hyps],
        "note": (
            "Confirmation is based on Step-11 STATE_REQUIREMENT_FAILURE + "
            "zero producers + derived REMOVE_NODE. FinalCausalDiagnosis "
            "primary may stay UNKNOWN when AC1 reports state_unobserved."
        ),
    }


def run_diagnosis(
    tick_records: Sequence[TickRecord],
    structure_map: Mapping[str, FailureNode],
    *,
    verbose: bool = True,
) -> Dict[str, Any]:
    provider = make_patrol_provider()
    contracts = collect_contracts(provider, structure_map.values())
    state_view = ExecutionStateView.from_tick_records(tick_records)
    root_name = _infer_root_name(structure_map)

    gap_analysis = CausalGapAnalyzer(
        structure_map,
        tick_records,
        contract_provider=provider,
        state_view=state_view,
        causality_results=[],
    ).analyze()
    if verbose:
        print(
            f"Step 9 -- Causal gaps found: {len(gap_analysis.gaps)} "
            f"(available={gap_analysis.analysis_available})"
        )

    pops = gap_analysis.populations or {}
    requirement_graph = RequirementGraphBuilder(
        state_view=state_view,
        causality_results=[],
        tree_schema_ids=pops.get("tree_schema_ids"),
        executed_schema_ids=pops.get("executed_schema_ids"),
    ).build(gap_analysis)
    if verbose:
        print(
            f"Step 10 -- Requirement graph built "
            f"(nodes={len(requirement_graph.nodes)}, edges={len(requirement_graph.edges)})"
        )

    semantic_hypotheses = SemanticHypothesisAnalyzer(
        tick_records=tick_records,
        structure_map=structure_map,
        contracts=contracts,
        state_view=state_view,
    ).generate(gap_analysis, requirement_graph)
    if verbose:
        print(
            f"Step 11 -- Typed hypotheses generated: "
            f"{len(semantic_hypotheses.hypotheses)}"
        )
        for hyp in semantic_hypotheses.hypotheses:
            print(f"    - {_hyp_summary(hyp)}")

    cf_engine = SemanticCounterfactualEngine(
        tick_records=tick_records,
        structure_map=structure_map,
        contracts=contracts,
        state_view=state_view,
        requirement_graph=requirement_graph,
        root_node_name=root_name,
    )
    cf_analysis = cf_engine.evaluate_all(semantic_hypotheses)
    if verbose:
        print(
            f"Step 12 -- Counterfactual evaluation complete "
            f"(results={len(cf_analysis.results)})"
        )

    ac_analysis = SemanticActualCauseAnalyzer(
        tick_records,
        structure_map,
        cf_engine,
        requirement_graph=requirement_graph,
        gap_analysis=gap_analysis,
        mission_outcome="FAILURE",
        root_node_name=root_name,
    ).analyze(semantic_hypotheses, cf_analysis)
    if verbose:
        n_actual = sum(1 for r in ac_analysis.results if r.is_actual_cause)
        print(
            f"Step 13 -- AC1/AC2/AC3 testing complete "
            f"(actual_causes={n_actual}/{len(ac_analysis.results)})"
        )

    ledger = CausalEvidenceReconciler(
        structure_map=structure_map,
        contracts=contracts,
        requirement_graph=requirement_graph,
        gap_analysis=gap_analysis,
        hypotheses=semantic_hypotheses,
    ).build([], ac_analysis)
    if verbose:
        print(
            f"Step 14 -- Evidence ledger built "
            f"(entries={len(ledger.entries)}, inconclusive={len(ledger.inconclusive)}; "
            f"semantic only, no legacy path)"
        )

    diagnosis = FinalCausalDiagnosisSynthesizer().synthesize(
        ledger,
        hypotheses=semantic_hypotheses,
        mission_failure=True,
        v2_active=False,
    )
    remove_hint = _derive_remove_hint(diagnosis, semantic_hypotheses.hypotheses)
    confirmation = confirm_orphan_remove_node(
        semantic_hypotheses.hypotheses, diagnosis, remove_hint
    )

    if verbose:
        print("\n=== DIAGNOSIS (FinalCausalDiagnosis — shared synthesizer) ===")
        print(f"validation_class: {diagnosis.validation_class}")
        print(f"cause_type: {diagnosis.cause_type}")
        print(f"primary_root_cause: {diagnosis.primary_root_cause}")
        print(f"co_root_causes: {diagnosis.co_root_causes}")
        print(f"explanandum_excluded: {diagnosis.explanandum_excluded}")
        print(f"inconclusive_causes: {diagnosis.inconclusive_causes}")
        print(f"derived_remove_hint: {remove_hint}")
        print("\n=== ORPHAN / REMOVE_NODE CONFIRMATION (patrol) ===")
        print(json.dumps(confirmation, indent=2, default=str))
        if not confirmation["confirmed"]:
            print(
                "WARNING: expected STATE_REQUIREMENT_FAILURE + zero producers + "
                "REMOVE_NODE(route_clear_check) was NOT confirmed."
            )

    return {
        "gap_analysis": gap_analysis.to_dict(),
        "requirement_graph": {
            "node_count": len(requirement_graph.nodes),
            "edge_count": len(requirement_graph.edges),
        },
        "hypotheses": [
            {
                "hypothesis_id": h.hypothesis_id,
                "hypothesis_type": h.hypothesis_type,
                "subject": getattr(h, "subject", None),
                "related_behavior": getattr(h, "related_behavior", None),
                "related_requirement": getattr(h, "related_requirement", None),
                "evidence": getattr(h, "evidence", None),
            }
            for h in semantic_hypotheses.hypotheses
        ],
        "semantic_actual_causes": ac_analysis.to_dict(),
        "ledger": ledger.to_dict(),
        "final_causal_diagnosis": diagnosis.to_dict(),
        "derived_remove_hint": remove_hint,
        "orphan_remove_node_confirmation": confirmation,
        "field_map_note": {
            "draft_final_status": "use validation_class",
            "draft_confirmed_root_cause": "use primary_root_cause",
            "draft_structural_interventions": (
                "kios_repair package only; derived_remove_hint is advisory"
            ),
        },
    }


def main() -> None:
    tick_records, structure_map = load_capture()
    print(f"Loaded {len(tick_records)} tick records from {TICK_RECORDS_PATH}")
    print(f"Structure map nodes: {len(structure_map)}")
    print("Running Steps 9–14 + 16 against captured patrol evidence...\n")

    payload = run_diagnosis(tick_records, structure_map, verbose=True)

    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    DIAGNOSIS_PATH.write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )
    print(f"\nSaved to {DIAGNOSIS_PATH}")
    conf = payload.get("orphan_remove_node_confirmation") or {}
    if not conf.get("confirmed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
