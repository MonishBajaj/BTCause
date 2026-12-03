"""
Run the BTrace pipeline on a captured KIOS trace and write the standard artifacts.

Uses the same runner (``ProvenanceBTRACERunner``), the same step0–step7 exporter,
and the same evaluation matrix row as the BTPG/BTML path, so KIOS runs are directly
comparable with VirtualHome / RobotHow runs.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.baseline_matrix import build_baseline_row
from btrace.integrations.evaluation.export import write_matrix_csv, write_matrix_json
from btrace.integrations.generic_runtime_pipeline import (
    export_btrace_step_artifacts,
    to_jsonable,
)
from btrace.integrations.provenance_runner import ProvenanceBTRACERunner
from btrace.integrations.symbol_table import validate_tick_records_against_structure_map
from btrace.shared.data_types import FailureNode, TickRecord
from btrace.shared.status_lookup import structural_root_name


_KIOS_RUNTIME_OUTCOME = {
    "success": "SUCCESS",
    "failure": "FAILURE",
    "timeout": "TIMEOUT",
    "invalid": "ABORT",
    "error": "ERROR",
}

_KIOS_TERMINATION = {
    "timeout": "TIMEOUT",
    "invalid": "ABORT",
    "error": "ERROR",
}


def kios_runtime_evidence(kios_result: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """Adapter-only mapping. Core evaluator never sees KIOS result names."""
    if not kios_result:
        return None, None
    key = str(kios_result).strip().lower()
    return _KIOS_RUNTIME_OUTCOME.get(key), _KIOS_TERMINATION.get(key)


@dataclass
class KiosBtraceArtifacts:
    """Where the run landed and the headline numbers from it."""

    scenario: str
    out_dir: Path
    mission_outcome: str
    root_cause: Optional[Dict[str, Any]]
    merit_composite: Optional[float]
    tick_count: int
    failure_node_count: int
    causal_edge_count: int
    provenance_edge_count: int
    structure_map_coverage: Optional[float]
    runtime_outcome: Optional[str] = None
    btrace_outcome: Optional[str] = None
    outcome_alignment: Optional[bool] = None
    paths: Dict[str, Path] = field(default_factory=dict)
    baseline_row: Dict[str, Any] = field(default_factory=dict)

    def summary_lines(self) -> List[str]:
        return [
            f"scenario           : {self.scenario}",
            f"mission_outcome    : {self.mission_outcome}",
            f"root_cause         : {(self.root_cause or {}).get('node_name')}",
            f"tick_count         : {self.tick_count}",
            f"failure_nodes      : {self.failure_node_count}",
            f"causal_edges       : {self.causal_edge_count}",
            f"provenance_edges   : {self.provenance_edge_count}",
            f"structure_coverage : {self.structure_map_coverage}",
            f"runtime_outcome    : {self.runtime_outcome}",
            f"btrace_outcome     : {self.btrace_outcome}",
            f"outcome_alignment  : {self.outcome_alignment}",
            f"MERIT composite    : {self.merit_composite}",
            f"artifacts          : {self.out_dir}",
        ]


def _provenance_edge_count(btrace_result: Any) -> int:
    evidence = getattr(btrace_result.causal_graph, "edge_evidence", None) or {}
    count = 0
    for value in evidence.values():
        if isinstance(value, Mapping) and value.get("provenance"):
            count += 1
    return count


def run_btrace_on_kios_trace(
    *,
    tick_records: List[TickRecord],
    structure_map: Dict[str, FailureNode],
    out_dir: Path,
    scenario_name: str,
    metadata: Optional[Dict[str, Any]] = None,
    fault_type: str = "none",
    expected_root_cause: Optional[str] = None,
    openai_api_key: Optional[str] = None,
    write_matrix: bool = True,
    runtime_result: Optional[str] = None,
    replay_context: Optional[Any] = None,
    counterfactual_executor: Optional[Any] = None,
    behavior_tree: Optional[Any] = None,
) -> KiosBtraceArtifacts:
    """Analyze a KIOS trace and write step0–step7 artifacts plus a matrix row."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    root_node_name = structural_root_name(structure_map)
    kios_result = runtime_result
    if kios_result is None and metadata:
        kios_result = ((metadata.get("kios_tree_result") or {}) if isinstance(metadata, dict) else {}).get("result")
        kios_result = kios_result or metadata.get("kios_result")
    runtime_outcome, termination_status = kios_runtime_evidence(kios_result)
    goal_predicates = None
    if metadata:
        raw_goals = metadata.get("goal_predicates")
        if raw_goals:
            goal_predicates = list(raw_goals)
    from btrace.integrations.kios.contracts import KiosBehaviorContractProvider
    from btrace.integrations.kios.domain_catalogue import KiosDomainBehaviorCatalogue
    from btrace.integrations.kios.ontology import KiosSemanticOntology
    from btrace.shared.semantic_capabilities import LEVEL_WORLD_MODEL_AWARE

    provider = KiosBehaviorContractProvider(structure_map=structure_map)
    domain_catalogue = KiosDomainBehaviorCatalogue.from_world_definition()
    # R4: optional Registry-assisted producer discovery (explicit env; default off).
    from bt_registry.semantic.candidate_discovery import maybe_wrap_registry_discovery

    domain_catalogue = maybe_wrap_registry_discovery(domain_catalogue, domain_id="kios_lab")
    ontology = KiosSemanticOntology()
    executor = counterfactual_executor
    if replay_context is not None and executor is None:
        from btrace.integrations.kios.counterfactual_executor import KIOSCounterfactualExecutor

        executor = KIOSCounterfactualExecutor()
    result = ProvenanceBTRACERunner(openai_api_key=openai_api_key).run(
        tick_records,
        structure_map,
        root_node_name=root_node_name,
        goal_predicates=goal_predicates,
        termination_status=termination_status,
        runtime_outcome=runtime_outcome,
        behavior_contract_provider=provider,
        absent_state_means="FALSE",
        domain_catalogue=domain_catalogue,
        ontology_provider=ontology,
        counterfactual_executor=executor,
        replay_context=replay_context,
        behavior_tree=behavior_tree,
    )

    meta: Dict[str, Any] = dict(metadata or {})
    meta.setdefault("scenario", scenario_name)
    meta.setdefault("domain", "kios_assembly")
    meta.setdefault("tick_records_count", len(tick_records))
    meta.setdefault("structure_map_node_count", len(structure_map))
    meta["llm_enabled"] = bool(openai_api_key)
    meta["root_node_name"] = getattr(result, "root_node_name", None)
    meta["root_source"] = getattr(result, "root_source", None)
    meta["hp_dag_passed"] = getattr(result, "hp_dag_passed", None)
    meta["find_root_cause_reachable"] = getattr(result, "find_root_cause_reachable", None)
    meta["runtime_outcome"] = getattr(result, "runtime_outcome", None)
    meta["btrace_outcome"] = getattr(result, "btrace_outcome", None)
    meta["outcome_alignment"] = getattr(result, "outcome_alignment", None)
    meta["outcome_policy"] = getattr(result, "outcome_policy", None)
    meta["outcome_source"] = getattr(result, "outcome_source", None)
    meta["hp_mission_outcome"] = getattr(result, "btrace_outcome", None)
    meta["explainer_mission_outcome"] = getattr(result.explanation, "mission_outcome", None)
    caps = dict(getattr(result, "semantic_capabilities") or {})
    if caps.get("behavior_contracts"):
        caps["world_model"] = True
        caps["level"] = LEVEL_WORLD_MODEL_AWARE
    meta["semantic_capabilities"] = caps
    from bt_registry.semantic.candidate_discovery import (
        RegistryDiscoveryCatalogue,
        get_candidate_discovery_mode,
    )

    meta["candidate_discovery_mode"] = get_candidate_discovery_mode()
    if isinstance(domain_catalogue, RegistryDiscoveryCatalogue):
        meta["registry_discovery_stats"] = domain_catalogue.stats.to_dict()
        meta["registry_discovery_enabled"] = domain_catalogue.registry_discovery_enabled
    else:
        meta["registry_discovery_enabled"] = False
    meta["contract_coverage"] = getattr(result, "contract_coverage", None)
    gap = getattr(result, "causal_gap_analysis", None) or {}
    meta["causal_gap_analysis_available"] = bool(gap.get("analysis_available"))
    meta["causal_gap_metrics"] = gap.get("metrics")
    req = getattr(result, "requirement_graph", None) or {}
    meta["requirement_graph_available"] = bool(req)
    meta["requirement_graph_metrics"] = req.get("metrics") if isinstance(req, dict) else None
    hyp = getattr(result, "semantic_hypotheses", None) or {}
    meta["semantic_hypotheses_available"] = bool(hyp)
    meta["semantic_hypothesis_metrics"] = hyp.get("metrics") if isinstance(hyp, dict) else None
    cfact = getattr(result, "semantic_counterfactuals", None) or {}
    meta["semantic_counterfactuals_available"] = bool(cfact)
    meta["semantic_counterfactual_metrics"] = cfact.get("metrics") if isinstance(cfact, dict) else None
    causes = getattr(result, "semantic_actual_causes", None) or {}
    meta["semantic_actual_causes_available"] = bool(causes)
    meta["semantic_actual_cause_metrics"] = causes.get("metrics") if isinstance(causes, dict) else None
    ledger = getattr(result, "causal_evidence_ledger", None) or {}
    meta["causal_evidence_ledger_available"] = bool(ledger)
    meta["causal_evidence_ledger_metrics"] = ledger.get("metrics") if isinstance(ledger, dict) else None
    replay = getattr(result, "executable_replay", None) or {}
    meta["executable_replay_available"] = bool(replay.get("analysis_available"))
    meta["executable_replay_metrics"] = replay.get("metrics") if isinstance(replay, dict) else None
    diagnosis = getattr(result, "final_causal_diagnosis", None) or {}
    meta["final_causal_diagnosis_available"] = bool(diagnosis)
    meta["primary_root_cause_v2"] = diagnosis.get("primary_root_cause_v2") if isinstance(diagnosis, dict) else None
    meta["primary_root_cause_v2_display"] = (
        diagnosis.get("primary_root_cause_v2_display") if isinstance(diagnosis, dict) else None
    )
    meta["domain_catalogue_available"] = bool(getattr(result, "domain_catalogue_available", False))
    meta["domain_catalogue_size"] = len(domain_catalogue.iter_behaviors())

    paths = export_btrace_step_artifacts(
        out_dir=out_dir,
        tick_records=tick_records,
        structure_map=structure_map,
        btrace_result=result,
        metadata=meta,
        replay_title=f"BTrace KIOS replay — {scenario_name}",
    )

    matched, total, _missing = validate_tick_records_against_structure_map(
        tick_records, structure_map, print_report=False
    )
    coverage = (matched / total) if total else None

    row = build_baseline_row(
        scenario_name,
        fault_type,
        tick_records,
        structure_map,
        result,
        expected_root_cause=expected_root_cause,
        metadata=dict(meta),
    )

    if write_matrix:
        matrix_json = out_dir / "baseline_matrix.json"
        matrix_csv = out_dir / "baseline_matrix.csv"
        write_matrix_json([row], matrix_json)
        write_matrix_csv([row], matrix_csv)
        paths["baseline_matrix_json"] = matrix_json
        paths["baseline_matrix_csv"] = matrix_csv

    causal_edges = (
        len(list(result.causal_graph.graph.edges()))
        if result.causal_graph.graph is not None
        else 0
    )
    artifacts = KiosBtraceArtifacts(
        scenario=scenario_name,
        out_dir=out_dir,
        mission_outcome=result.explanation.mission_outcome,
        root_cause=result.explanation.root_cause,
        merit_composite=getattr(result.merit, "composite", None),
        tick_count=len(tick_records),
        failure_node_count=len(result.causal_graph.failure_nodes),
        causal_edge_count=causal_edges,
        provenance_edge_count=_provenance_edge_count(result),
        structure_map_coverage=coverage,
        runtime_outcome=getattr(result, "runtime_outcome", None),
        btrace_outcome=getattr(result, "btrace_outcome", None),
        outcome_alignment=getattr(result, "outcome_alignment", None),
        paths=paths,
        baseline_row=row,
    )

    index_path = out_dir / "pipeline_index.json"
    index_path.write_text(
        json.dumps(
            {
                "metadata": to_jsonable(meta),
                "outputs": {k: str(Path(v).resolve()) for k, v in paths.items()},
                "summary": {
                    "scenario": scenario_name,
                    "mission_outcome": artifacts.mission_outcome,
                    "root_cause": to_jsonable(artifacts.root_cause),
                    "tick_count": artifacts.tick_count,
                    "failure_nodes_count": artifacts.failure_node_count,
                    "causal_edges_count": artifacts.causal_edge_count,
                    "provenance_edges_count": artifacts.provenance_edge_count,
                    "structure_map_coverage": coverage,
                    "merit_composite": artifacts.merit_composite,
                },
            },
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    artifacts.paths["pipeline_index"] = index_path
    return artifacts
