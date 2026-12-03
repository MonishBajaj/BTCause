"""
Phase 5G — Shared export path for goal-free generic BT runtime + BTRACE.
"""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from btrace.integrations.generic_bt_semantics import GenericBTSemantics
from btrace.integrations.generic_runtime_report import render_generic_runtime_report
from btrace.shared.data_types import (
    BlackboardDelta,
    BlackboardReadRef,
    ControlFlowEntry,
    NodeEvent,
    TickRecord,
)
from btrace.shared.effect_commit import BehaviorEffectCommit


def to_jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def tick_records_from_json(path: Path) -> List[TickRecord]:
    """Reconstruct TickRecord list from exported JSON."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "tick_records" in raw:
        raw = raw["tick_records"]
    records: List[TickRecord] = []
    for row in raw:
        node_events = [
            NodeEvent(
                node_name=str(e["node_name"]),
                node_type=str(e["node_type"]),
                status=str(e["status"]),
            )
            for e in row.get("node_events") or []
        ]
        control_flow = [
            ControlFlowEntry(
                composite_name=str(c["composite_name"]),
                composite_type=str(c["composite_type"]),
                children=list(c.get("children") or []),
                final_status=str(c["final_status"]),
                failed_child=c.get("failed_child"),
            )
            for c in row.get("control_flow") or []
        ]
        bb_updates = [
            BlackboardDelta(
                tick=int(d.get("tick", row.get("tick", 0))),
                key=str(d["key"]),
                new_value=d.get("new_value"),
                old_value=d.get("old_value"),
                writer_node=d.get("writer_node"),
            )
            for d in row.get("blackboard_updates") or []
        ]
        bb_reads = [
            BlackboardReadRef(
                node_name=str(r["node_name"]),
                key=str(r["key"]),
            )
            for r in row.get("blackboard_reads") or []
        ]
        effect_commits = [
            BehaviorEffectCommit.from_dict(item)
            if isinstance(item, dict)
            else item
            for item in row.get("effect_commits") or []
        ]
        records.append(
            TickRecord(
                tick=int(row["tick"]),
                node_events=node_events,
                control_flow=control_flow,
                blackboard_state=dict(row.get("blackboard_state") or {}),
                blackboard_updates=bb_updates,
                blackboard_reads=bb_reads,
                effect_commits=effect_commits,
            )
        )
    return records


def export_btrace_step_artifacts(
    *,
    out_dir: Path,
    tick_records: List[Any],
    structure_map: Dict[str, Any],
    btrace_result: Any,
    metadata: Dict[str, Any],
    generic_semantics: Optional[Dict[str, Any]] = None,
    replay_title: str = "BTrace generic BT runtime replay",
) -> Dict[str, Path]:
    """Write step0–step7 BTRACE artifacts (same content as full pipeline runs)."""
    from btrace.integrations.symbol_table import validate_tick_records_against_structure_map
    from btrace.step5_explanation.explainer import PipelineContextBuilder
    from btrace.step7_visualizer import (
        build_replay_payload,
        write_replay_html,
        write_replay_json,
    )

    out_dir = Path(out_dir)
    explanation = btrace_result.explanation
    patterns = btrace_result.patterns
    changepoints = btrace_result.changepoints
    causal_graph = btrace_result.causal_graph
    causality_results = btrace_result.causality_results
    chain_ordering = btrace_result.chain_ordering
    llm_report = btrace_result.llm_report
    merit = btrace_result.merit

    coverage_matched, coverage_total, missing_names = (
        validate_tick_records_against_structure_map(
            tick_records, structure_map, print_report=False
        )
    )
    cov_ratio = (coverage_matched / coverage_total) if coverage_total else 1.0
    metadata["structure_map_event_coverage"] = {
        "matched_node_events": coverage_matched,
        "total_node_events": coverage_total,
        "ratio": cov_ratio,
        "unique_missing_names": len(missing_names),
    }

    pipeline_context = PipelineContextBuilder().build_context(
        mission_explanation=explanation,
        tick_records=tick_records,
        patterns=patterns,
        changepoints=changepoints,
        dataflow_result=None,
        causal_graph_result=causal_graph,
        causality_results=causality_results,
        chain_ordering=chain_ordering,
    )

    paths = {
        "step0_metadata": out_dir / "step0_metadata.json",
        "step1_tick_capture": out_dir / "step1_tick_capture.json",
        "step2_temporal_analysis": out_dir / "step2_temporal_analysis.json",
        "step3_causal_graph": out_dir / "step3_causal_graph.json",
        "step4_causality_testing": out_dir / "step4_causality_testing.json",
        "step5_explanation": out_dir / "step5_explanation.json",
        "step5_llm_report": out_dir / "step5_llm_report.md",
        "step6_merit": out_dir / "step6_merit.json",
        "step7_replay_json": out_dir / "step7_replay.json",
        "step7_replay_html": out_dir / "step7_replay.html",
    }
    caps = getattr(btrace_result, "semantic_capabilities", None) or metadata.get(
        "semantic_capabilities"
    )
    contracts = getattr(btrace_result, "behavior_contracts", None)
    coverage = getattr(btrace_result, "contract_coverage", None) or metadata.get(
        "contract_coverage"
    )
    overlay = getattr(btrace_result, "declared_vs_observed", None)
    if caps is not None:
        metadata.setdefault("semantic_capabilities", caps)
    if coverage is not None:
        metadata.setdefault("contract_coverage", coverage)

    step1 = {
        "metadata": metadata,
        "tick_records_count": len(tick_records),
        "tick_records": to_jsonable(tick_records),
        "structure_map": to_jsonable(structure_map),
    }
    step2 = {
        "metadata": metadata,
        "patterns": to_jsonable(patterns),
        "changepoints": to_jsonable(changepoints),
    }
    step3 = {
        "metadata": metadata,
        "failure_nodes": to_jsonable(causal_graph.failure_nodes),
        "graph_nodes": list(causal_graph.graph.nodes())
        if causal_graph.graph is not None
        else [],
        "graph_edges": list(causal_graph.graph.edges())
        if causal_graph.graph is not None
        else [],
        "edge_evidence": to_jsonable(causal_graph.edge_evidence),
    }
    step4 = {
        "metadata": metadata,
        "causality_results": to_jsonable(causality_results),
        "chain_ordering": to_jsonable(chain_ordering),
    }
    step5 = {
        "metadata": metadata,
        "explanation": to_jsonable(explanation),
        "pipeline_context": to_jsonable(pipeline_context),
        "llm_report": llm_report,
    }
    step6 = {"metadata": metadata, "merit": to_jsonable(merit)}

    paths["step0_metadata"].write_text(
        json.dumps(metadata, indent=2, default=str), encoding="utf-8"
    )
    paths["step1_tick_capture"].write_text(
        json.dumps(step1, indent=2, default=str), encoding="utf-8"
    )
    paths["step2_temporal_analysis"].write_text(
        json.dumps(step2, indent=2, default=str), encoding="utf-8"
    )
    paths["step3_causal_graph"].write_text(
        json.dumps(step3, indent=2, default=str), encoding="utf-8"
    )
    paths["step4_causality_testing"].write_text(
        json.dumps(step4, indent=2, default=str), encoding="utf-8"
    )
    paths["step5_explanation"].write_text(
        json.dumps(step5, indent=2, default=str), encoding="utf-8"
    )
    if llm_report:
        paths["step5_llm_report"].write_text(llm_report, encoding="utf-8")
    else:
        placeholder = (
            "# BTRACE LLM Report\n\n"
            "_No LLM report was generated. Set `OPENAI_API_KEY` before running "
            "or check API logs for errors during `LLMReportWriter.generate_report()`._\n"
        )
        paths["step5_llm_report"].write_text(placeholder, encoding="utf-8")
    paths["step6_merit"].write_text(
        json.dumps(step6, indent=2, default=str), encoding="utf-8"
    )
    if caps is not None or contracts:
        paths["step8_semantics"] = out_dir / "step8_semantics.json"
        paths["step8_semantics"].write_text(
            json.dumps(
                {
                    "semantic_capabilities": caps,
                    "contract_coverage": coverage,
                    "behavior_contracts": to_jsonable(contracts or []),
                    "declared_vs_observed": to_jsonable(overlay or []),
                    "domain_catalogue_available": bool(
                        getattr(btrace_result, "domain_catalogue_available", False)
                    ),
                    "consumed_by_hp": False,
                },
                indent=2,
                default=str,
            ),
            encoding="utf-8",
        )

    gap_payload = getattr(btrace_result, "causal_gap_analysis", None)
    if gap_payload:
        metadata.setdefault("causal_gap_analysis_available", bool(gap_payload.get("analysis_available")))
        paths["step9_causal_gaps"] = out_dir / "step9_causal_gaps.json"
        paths["step9_causal_gaps"].write_text(
            json.dumps(to_jsonable(gap_payload), indent=2, default=str),
            encoding="utf-8",
        )

    dep_trace_payload = getattr(btrace_result, "failure_directed_dependency_trace", None)
    if dep_trace_payload:
        metadata.setdefault("failure_directed_dependency_trace_available", True)
        metadata.setdefault(
            "failure_directed_dependency_trace_metrics",
            (dep_trace_payload or {}).get("metrics"),
        )
        paths["step9b_failure_directed_dependency_trace"] = (
            out_dir / "step9b_failure_directed_dependency_trace.json"
        )
        paths["step9b_failure_directed_dependency_trace"].write_text(
            json.dumps(to_jsonable(dep_trace_payload), indent=2, default=str),
            encoding="utf-8",
        )

    req_payload = getattr(btrace_result, "requirement_graph", None)
    if req_payload:
        metadata.setdefault("requirement_graph_available", True)
        metadata.setdefault("requirement_graph_metrics", (req_payload or {}).get("metrics"))
        paths["step10_requirement_graph"] = out_dir / "step10_requirement_graph.json"
        paths["step10_requirement_graph"].write_text(
            json.dumps(to_jsonable(req_payload), indent=2, default=str),
            encoding="utf-8",
        )

    hyp_payload = getattr(btrace_result, "semantic_hypotheses", None)
    if hyp_payload:
        metadata.setdefault("semantic_hypotheses_available", True)
        metadata.setdefault("semantic_hypothesis_metrics", (hyp_payload or {}).get("metrics"))
        paths["step11_semantic_hypotheses"] = out_dir / "step11_semantic_hypotheses.json"
        paths["step11_semantic_hypotheses"].write_text(
            json.dumps(to_jsonable(hyp_payload), indent=2, default=str),
            encoding="utf-8",
        )

    cf_payload = getattr(btrace_result, "semantic_counterfactuals", None)
    if cf_payload:
        metadata.setdefault("semantic_counterfactuals_available", True)
        metadata.setdefault("semantic_counterfactual_metrics", (cf_payload or {}).get("metrics"))
        paths["step12_semantic_counterfactuals"] = out_dir / "step12_semantic_counterfactuals.json"
        paths["step12_semantic_counterfactuals"].write_text(
            json.dumps(to_jsonable(cf_payload), indent=2, default=str),
            encoding="utf-8",
        )

    cause_payload = getattr(btrace_result, "semantic_actual_causes", None)
    if cause_payload:
        metadata.setdefault("semantic_actual_causes_available", True)
        metadata.setdefault("semantic_actual_cause_metrics", (cause_payload or {}).get("metrics"))
        paths["step13_semantic_actual_causes"] = out_dir / "step13_semantic_actual_causes.json"
        paths["step13_semantic_actual_causes"].write_text(
            json.dumps(to_jsonable(cause_payload), indent=2, default=str),
            encoding="utf-8",
        )

    ledger_payload = getattr(btrace_result, "causal_evidence_ledger", None)
    if ledger_payload:
        metadata.setdefault("causal_evidence_ledger_available", True)
        metadata.setdefault("causal_evidence_ledger_metrics", (ledger_payload or {}).get("metrics"))
        paths["step14_causal_evidence_ledger"] = out_dir / "step14_causal_evidence_ledger.json"
        paths["step14_causal_evidence_ledger"].write_text(
            json.dumps(to_jsonable(ledger_payload), indent=2, default=str),
            encoding="utf-8",
        )

    replay_payload = getattr(btrace_result, "executable_replay", None)
    if replay_payload:
        metadata.setdefault("executable_replay_available", bool(replay_payload.get("analysis_available")))
        metadata.setdefault("executable_replay_metrics", (replay_payload or {}).get("metrics"))
        paths["step15_executable_replay"] = out_dir / "step15_executable_replay.json"
        paths["step15_executable_replay"].write_text(
            json.dumps(to_jsonable(replay_payload), indent=2, default=str),
            encoding="utf-8",
        )

    escalation_payload = getattr(btrace_result, "counterfactual_escalation", None)
    if escalation_payload:
        metadata.setdefault(
            "counterfactual_escalation_available",
            bool(escalation_payload.get("analysis_available")),
        )
        metadata.setdefault(
            "counterfactual_escalation_metrics",
            (escalation_payload or {}).get("metrics"),
        )
        paths["step15b_counterfactual_escalation"] = out_dir / "step15b_counterfactual_escalation.json"
        paths["step15b_counterfactual_escalation"].write_text(
            json.dumps(to_jsonable(escalation_payload), indent=2, default=str),
            encoding="utf-8",
        )

    diagnosis_payload = getattr(btrace_result, "final_causal_diagnosis", None)
    if diagnosis_payload:
        metadata.setdefault("final_causal_diagnosis_available", True)
        metadata.setdefault(
            "primary_root_cause_v2",
            (diagnosis_payload or {}).get("primary_root_cause_v2"),
        )
        paths["step16_final_causal_diagnosis"] = out_dir / "step16_final_causal_diagnosis.json"
        paths["step16_final_causal_diagnosis"].write_text(
            json.dumps(to_jsonable(diagnosis_payload), indent=2, default=str),
            encoding="utf-8",
        )

    step7_payload = build_replay_payload(
        tick_records=tick_records,
        structure_map=structure_map,
        explanation=explanation,
        causality_results=causality_results,
        chain_ordering=chain_ordering,
        merit=merit,
        metadata=metadata,
    )
    step7_payload["mission_outcome"] = explanation.mission_outcome
    step7_payload["btrace_reported_outcome"] = metadata.get("btrace_reported_outcome")
    step7_payload["inferred_outcome"] = (
        (generic_semantics or {}).get("inferred_outcome") or {}
    ).get("inferred_outcome")
    step7_payload["changepoints"] = to_jsonable(changepoints)
    if generic_semantics and generic_semantics.get("achievement_timeline"):
        step7_payload["achievement_timeline"] = generic_semantics["achievement_timeline"]
        step7_payload["mission_achievements"] = generic_semantics["achievement_timeline"]

    write_replay_json(step7_payload, paths["step7_replay_json"])
    write_replay_html(step7_payload, paths["step7_replay_html"], title=replay_title)

    metadata["step5_llm_report_written"] = bool(llm_report)
    metadata["step5_llm_report_path"] = str(paths["step5_llm_report"].resolve())
    return paths


def export_generic_runtime_artifacts(
    *,
    out_dir: Path,
    scenario_name: str,
    tick_records: List[Any],
    structure_map: Dict[str, Any],
    btrace_result: Any,
    metadata: Dict[str, Any],
    domain_semantics: Optional[Any] = None,
    tick_records_raw: Optional[List[Any]] = None,
) -> Dict[str, Any]:
    """
    Write Phase 5G outputs under ``out_dir`` and return paths + summary dict.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    explanation = btrace_result.explanation
    btrace_outcome = getattr(btrace_result, "btrace_outcome", None) or explanation.mission_outcome
    runtime_outcome = getattr(btrace_result, "runtime_outcome", None)
    metadata.setdefault("runtime_outcome", runtime_outcome)
    metadata.setdefault("btrace_outcome", btrace_outcome)
    metadata.setdefault("outcome_alignment", getattr(btrace_result, "outcome_alignment", None))

    generic = GenericBTSemantics().build_full_semantics(
        tick_records,
        structure_map,
        metadata,
        btrace_mission_outcome=btrace_outcome,
    )
    inferred_outcome = generic.get("inferred_outcome") or {}
    timeline = generic.get("achievement_timeline") or []

    domain_export: Optional[Dict[str, Any]] = None
    if domain_semantics is not None:
        try:
            domain_export = domain_semantics.build_domain_semantics_export(
                btrace_result=btrace_result,
                tick_records=tick_records,
                structure_map=structure_map,
                metadata=metadata,
                domain_aware_report_generated=False,
            )
        except Exception:
            domain_export = None

    btrace_step_paths = export_btrace_step_artifacts(
        out_dir=out_dir,
        tick_records=tick_records,
        structure_map=structure_map,
        btrace_result=btrace_result,
        metadata=metadata,
        generic_semantics=generic,
        replay_title=f"BTrace generic replay — {scenario_name}",
    )

    paths = {
        "tick_records_json": out_dir / "tick_records.json",
        "tick_records_raw_json": out_dir / "tick_records_raw.json",
        "structure_map_json": out_dir / "structure_map.json",
        "generic_semantics_json": out_dir / "generic_semantics.json",
        "inferred_outcome_json": out_dir / "inferred_outcome.json",
        "achievement_timeline_json": out_dir / "achievement_timeline.json",
        "btrace_result_json": out_dir / "btrace_result.json",
        "runtime_aware_report_md": out_dir / "runtime_aware_report.md",
        "pipeline_index_json": out_dir / "pipeline_index.json",
        **btrace_step_paths,
    }

    raw = tick_records_raw if tick_records_raw is not None else tick_records
    paths["tick_records_raw_json"].write_text(
        json.dumps(to_jsonable(raw), indent=2, default=str), encoding="utf-8"
    )
    paths["tick_records_json"].write_text(
        json.dumps(to_jsonable(tick_records), indent=2, default=str), encoding="utf-8"
    )
    paths["structure_map_json"].write_text(
        json.dumps(to_jsonable(structure_map), indent=2, default=str), encoding="utf-8"
    )
    paths["generic_semantics_json"].write_text(
        json.dumps(to_jsonable(generic), indent=2, default=str), encoding="utf-8"
    )
    paths["inferred_outcome_json"].write_text(
        json.dumps(to_jsonable(inferred_outcome), indent=2, default=str), encoding="utf-8"
    )
    paths["achievement_timeline_json"].write_text(
        json.dumps(to_jsonable(timeline), indent=2, default=str), encoding="utf-8"
    )

    btrace_bundle = {
        "mission_outcome": btrace_outcome,
        "runtime_outcome": runtime_outcome,
        "btrace_outcome": btrace_outcome,
        "outcome_alignment": getattr(btrace_result, "outcome_alignment", None),
        "root_cause": to_jsonable(explanation.root_cause),
        "explanation": to_jsonable(explanation),
        "patterns_count": len(btrace_result.patterns),
        "changepoints_count": len(btrace_result.changepoints),
        "merit_composite": getattr(btrace_result.merit, "composite", None),
    }
    paths["btrace_result_json"].write_text(
        json.dumps(btrace_bundle, indent=2, default=str), encoding="utf-8"
    )

    report_md = render_generic_runtime_report(
        generic_semantics=generic,
        metadata=metadata,
        btrace_mission_outcome=btrace_outcome,
    )
    if domain_export:
        report_md += "\n## Optional Domain Enrichment\n\n"
        report_md += (
            f"Domain plugin `{domain_export.get('domain_name', 'unknown')}` "
            f"provided supplementary semantics (not required for inference).\n"
        )
    paths["runtime_aware_report_md"].write_text(report_md, encoding="utf-8")

    index = {
        "scenario": scenario_name,
        "output_dir": str(out_dir.resolve()),
        "inference_mode": "goal_free",
        "inferred_outcome": inferred_outcome.get("inferred_outcome"),
        "inferred_outcome_confidence": inferred_outcome.get("confidence"),
        "runtime_outcome": runtime_outcome,
        "btrace_mission_outcome": btrace_outcome,
        "outcome_alignment": getattr(btrace_result, "outcome_alignment", None),
        "tick_records_count": len(tick_records),
        "achievement_timeline_count": len(timeline),
        "goal_candidates_count": len(generic.get("inferred_goal_candidates") or []),
        "llm_report_written": metadata.get("step5_llm_report_written", False),
        "step5_llm_report_path": metadata.get("step5_llm_report_path"),
        "outputs": {k: str(v.resolve()) for k, v in paths.items()},
        "metadata": {k: metadata[k] for k in metadata if not str(k).startswith("_")},
    }
    if domain_export:
        index["domain_semantics"] = domain_export
    paths["pipeline_index_json"].write_text(
        json.dumps(index, indent=2, default=str), encoding="utf-8"
    )

    return {
        "paths": paths,
        "generic_semantics": generic,
        "inferred_outcome": inferred_outcome,
        "index": index,
        "report_md": report_md,
    }
