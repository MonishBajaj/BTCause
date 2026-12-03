"""
Stage 4 — feed Stage 3's captured hardware evidence into BTCause Steps 9–16.

Calls shared/*.py modules directly (not BTRACERunner.run()), avoiding the
legacy Steps 2–7 path that was never audited for HeRo domain neutrality.

Verified against current scaffold (see module docstring table in README):

  CausalGapAnalyzer(structure_map, tick_records, contract_provider=...)
  RequirementGraphBuilder(state_view=...).build(gap_analysis)
  SemanticHypothesisAnalyzer(...).generate(gap_analysis, requirement_graph)
  SemanticCounterfactualEngine(...).evaluate_all(hypotheses)
  SemanticActualCauseAnalyzer(...).analyze(hypotheses, cf_analysis)
  CausalEvidenceReconciler(...).build(causality_results=[], semantic=...)
  FinalCausalDiagnosisSynthesizer().synthesize(ledger, hypotheses=..., ...)

FinalCausalDiagnosis fields (NOT confirmed_root_cause / final_status):
  primary_root_cause, co_root_causes, validation_class, explanandum_excluded,
  inconclusive_causes, …  structural_interventions live on the KIOS repair
  package adapter, not on this shared synthesizer return value.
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
from btrace.shared.semantic_fault import SemanticHypothesisAnalyzer  # noqa: E402
from contracts import make_stage2_provider  # noqa: E402

CAPTURES_DIR = _DEMO / "captures"
TICK_RECORDS_PATH = CAPTURES_DIR / "hero_stage2_tick_records.json"
STRUCTURE_MAP_PATH = CAPTURES_DIR / "hero_stage2_structure_map.json"
DIAGNOSIS_PATH = CAPTURES_DIR / "hero_stage4_diagnosis.json"


def tick_record_from_dict(payload: Mapping[str, Any]) -> TickRecord:
    """Rehydrate Stage-3 JSON into TickRecord dataclasses."""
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
            f"Missing Stage-3 artifacts. Expected:\n  {tick_path}\n  {map_path}\n"
            "Run stage3_capture_faulty_run.py first."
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
        f"subject={getattr(hyp, 'subject', None) or getattr(hyp, 'related_behavior', None)}"
    )


def _derive_remove_hint(diagnosis: FinalCausalDiagnosis) -> Optional[Dict[str, Any]]:
    """
    Shared FinalCausalDiagnosis has no structural_interventions field.
    Emit a lightweight REMOVE_NODE hint when the primary cause points at
    heading_check — for Stage-4 reporting only (not the kios_repair package).
    """
    primary = diagnosis.primary_root_cause or {}
    blob = json.dumps(primary, default=str)
    if "heading_check" not in blob:
        return None
    return {
        "intervention_kind": "REMOVE_NODE",
        "subject": "heading_check",
        "note": (
            "Derived hint from primary_root_cause; full structural_interventions "
            "payloads are produced by btrace.integrations.kios_repair, not "
            "FinalCausalDiagnosisSynthesizer."
        ),
    }


def run_diagnosis(
    tick_records: Sequence[TickRecord],
    structure_map: Mapping[str, FailureNode],
    *,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Execute Steps 9–14 + 16 (skipping executable replay / escalation)."""
    provider = make_stage2_provider()
    contracts = collect_contracts(provider, structure_map.values())
    state_view = ExecutionStateView.from_tick_records(tick_records)
    root_name = _infer_root_name(structure_map)

    # --- Step 9: Causal Gap Analysis ---
    # Real signature: (structure_map, tick_records, *, contract_provider=...)
    gap_analysis = CausalGapAnalyzer(
        structure_map,
        tick_records,
        contract_provider=provider,
        state_view=state_view,
        causality_results=[],  # no legacy Step-4 HP results
    ).analyze()
    if verbose:
        print(
            f"Step 9 -- Causal gaps found: {len(gap_analysis.gaps)} "
            f"(available={gap_analysis.analysis_available})"
        )

    # --- Step 10: Requirement Graph ---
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

    # --- Step 11: Typed Hypothesis Generation ---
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

    # --- Step 12: Symbolic Counterfactual Evaluation ---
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

    # --- Step 13: Adapted Actual-Causality Testing ---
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

    # --- Step 14: Evidence Ledger ---
    # Empty legacy causality_results is safe: reconciler only iterates them;
    # FinalCausalDiagnosisSynthesizer consumes ledger.entries from semantic rows.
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

    # --- Step 16: Final Synthesis (skip Step 15 executable replay) ---
    diagnosis = FinalCausalDiagnosisSynthesizer().synthesize(
        ledger,
        hypotheses=semantic_hypotheses,
        mission_failure=True,
        v2_active=False,
    )
    remove_hint = _derive_remove_hint(diagnosis)

    if verbose:
        print("\n=== DIAGNOSIS (FinalCausalDiagnosis — shared synthesizer) ===")
        print(f"validation_class: {diagnosis.validation_class}")
        print(f"cause_type: {diagnosis.cause_type}")
        print(f"primary_root_cause: {diagnosis.primary_root_cause}")
        print(f"co_root_causes: {diagnosis.co_root_causes}")
        print(f"explanandum_excluded: {diagnosis.explanandum_excluded}")
        print(f"inconclusive_causes: {diagnosis.inconclusive_causes}")
        print(
            "structural_interventions: "
            "(not on FinalCausalDiagnosis; see derived_remove_hint)"
        )
        print(f"derived_remove_hint: {remove_hint}")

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
            }
            for h in semantic_hypotheses.hypotheses
        ],
        "semantic_actual_causes": ac_analysis.to_dict(),
        "ledger": ledger.to_dict(),
        "final_causal_diagnosis": diagnosis.to_dict(),
        "derived_remove_hint": remove_hint,
        "field_map_note": {
            "draft_final_status": "use validation_class",
            "draft_confirmed_root_cause": "use primary_root_cause",
            "draft_possible_root_causes": "use co_root_causes / alternative_actual_causes",
            "draft_excluded_root_causes": "use explanandum_excluded",
            "draft_structural_interventions": (
                "kios_repair package only; derived_remove_hint is advisory"
            ),
        },
    }


def main() -> None:
    tick_records, structure_map = load_capture()
    print(f"Loaded {len(tick_records)} tick records from {TICK_RECORDS_PATH}")
    print(f"Structure map nodes: {len(structure_map)}")
    print("Running Steps 9–14 + 16 against captured evidence...\n")

    payload = run_diagnosis(tick_records, structure_map, verbose=True)

    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    DIAGNOSIS_PATH.write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )
    print(f"\nSaved to {DIAGNOSIS_PATH}")


if __name__ == "__main__":
    main()
