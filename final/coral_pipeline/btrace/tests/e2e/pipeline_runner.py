from __future__ import annotations

import os
import sys
import traceback
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from btrace.shared.data_types import (
    CausalityResult,
    ChangePoint,
    FrequentPattern,
    MERITResult,
    MissionExplanation,
    ProvenanceEdge,
)
from btrace.tests.e2e.bt_definitions import TreeDefinition


@dataclass
class PipelineResult:
    tree_name: str
    structure_map_keys: List[str]
    provenance_edge_count: int
    provenance_edges: List[ProvenanceEdge]
    dag_nodes: List[str]
    dag_edges: List[Tuple[str, str]]
    edge_provenance_flags: Dict[Tuple[str, str], bool]
    concurrent_causes: List[str]
    hp_results: List[CausalityResult]
    proximate_cause: Optional[str]
    root_cause: Optional[str]
    is_concurrent: bool
    concurrent_root_causes: List[str]
    recursion_depth: int
    unresolvable_predecessors: List[str]
    patterns: List[FrequentPattern]
    changepoints: List[ChangePoint]
    explanation: Optional[MissionExplanation]
    llm_report: Optional[str]
    merit: Optional[MERITResult]
    merit_ta: Optional[float]
    merit_cc: Optional[float]
    merit_score: Optional[float]
    step_errors: Dict[str, str] = field(default_factory=dict)


def _print_separator(title: str) -> None:
    print("─" * 62)
    print(f"  {title}")
    print("─" * 62)


def _fmt_node_row(
    name: str,
    node_type: str,
    success: int,
    fail: int,
    running: int,
    first_fail: Optional[int],
    end_status: Optional[str],
    is_root: bool,
    in_chain: bool,
) -> str:
    first_fail_str = str(first_fail) if first_fail is not None else "None"
    end_status_str = end_status if end_status is not None else "None"
    root_str = "YES" if is_root else "NO"
    chain_str = "YES" if in_chain else "NO"
    return (
        f"    {name:<15} {node_type:<10} {success:<7} {fail:<5} {running:<8} "
        f"{first_fail_str:<11} {end_status_str:<11} {root_str:<5} {chain_str:<5}"
    )


def _safe_print_block(block) -> None:
    try:
        block()
    except Exception as exc:
        print(f"  [print error in this section: {exc}]")


def _json_default(obj: Any) -> Any:
    if isinstance(obj, (set, frozenset)):
        return sorted(list(obj))
    if hasattr(obj, "__dataclass_fields__"):
        import dataclasses

        return dataclasses.asdict(obj)
    if hasattr(obj, "nodes") and hasattr(obj, "edges"):
        return {
            "nodes": list(obj.nodes()),
            "edges": [
                {"from": u, "to": v, "evidence": d}
                for u, v, d in obj.edges(data=True)
            ],
        }
    if hasattr(obj, "__dict__"):
        return obj.__dict__
    return str(obj)


def _convert_tuple_keys(d: Any) -> Any:
    if isinstance(d, dict):
        return {
            (f"{k[0]}→{k[1]}" if isinstance(k, tuple) else k): _convert_tuple_keys(v)
            for k, v in d.items()
        }
    if isinstance(d, list):
        return [_convert_tuple_keys(i) for i in d]
    return d


def _print_json(label: str, data: Any) -> None:
    print(f"\n--- JSON OUTPUT: {label} ---")
    print(json.dumps(data, indent=2, default=_json_default))
    print(f"--- END {label} JSON ---\n")


def run_full_pipeline(tree_def: TreeDefinition) -> PipelineResult:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    step_errors: Dict[str, str] = {}
    from btrace.shared.mission_outcome import default_outcome_evaluator

    outcome_evaluator = default_outcome_evaluator()

    structure_map = dict(tree_def.structure_map)
    structure_map_keys = sorted(structure_map.keys())
    prov_edges: List[ProvenanceEdge] = []
    patterns: List[FrequentPattern] = []
    changepoints: List[ChangePoint] = []
    hp_results: List[CausalityResult] = []
    dag_nodes: List[str] = []
    dag_edges: List[Tuple[str, str]] = []
    edge_provenance_flags: Dict[Tuple[str, str], bool] = {}
    concurrent_causes: List[str] = []
    proximate_cause: Optional[str] = None
    root_cause: Optional[str] = None
    is_concurrent = False
    concurrent_root_causes: List[str] = []
    recursion_depth = 0
    unresolvable_predecessors: List[str] = []
    explanation: Optional[MissionExplanation] = None
    llm_report: Optional[str] = None
    merit: Optional[MERITResult] = None

    causal_graph = None
    chain = None
    pipeline_context = {}
    try:
        _print_json(
            "TICK RECORDS INPUT",
            {
                "tree_name": tree_def.name,
                "tick_count": len(tree_def.tick_records),
                "tick_records": [
                    {
                        "tick": rec.tick,
                        "node_events": [
                            {
                                "node_name": ev.node_name,
                                "node_type": ev.node_type,
                                "status": ev.status,
                            }
                            for ev in rec.node_events
                        ],
                        "control_flow": [
                            {
                                "composite_name": cf.composite_name,
                                "composite_type": cf.composite_type,
                                "children": cf.children,
                                "final_status": cf.final_status,
                                "failed_child": cf.failed_child,
                            }
                            for cf in rec.control_flow
                        ],
                        "blackboard_state": rec.blackboard_state,
                        "blackboard_updates": [
                            {
                                "tick": d.tick,
                                "key": d.key,
                                "new_value": str(d.new_value),
                                "old_value": str(d.old_value),
                                "writer_node": d.writer_node,
                            }
                            for d in rec.blackboard_updates
                        ],
                        "blackboard_reads": [
                            {"node_name": r.node_name, "key": r.key}
                            for r in rec.blackboard_reads
                        ],
                    }
                    for rec in tree_def.tick_records
                ],
            },
        )
    except Exception as e:
        print(f"  [JSON print error in this step: {e}]")

    try:
        from btrace.step1_tick_capture.structure_extractor import (
            build_provenance_edges,
            enrich_structure_map_from_runtime,
        )

        structure_map = enrich_structure_map_from_runtime(
            structure_map, tree_def.tick_records
        )
        structure_map_keys = sorted(structure_map.keys())
        prov_edges = build_provenance_edges(tree_def.tick_records)
        _print_separator("STEP 1 — STRUCTURE + PROVENANCE")

        def _print_structure() -> None:
            print(f"  structure_map nodes ({len(structure_map_keys)} total):")
            for node_name in structure_map_keys:
                node = structure_map[node_name]
                parent_name = node.parent_name if node.parent_name else "None"
                parent_type = node.parent_type if node.parent_type else ""
                parent_display = (
                    f"{parent_name}({parent_type})" if parent_type else parent_name
                )
                print(
                    f"    - {node.node_name:<14} [{node.node_type}]  "
                    f"depth={node.depth}  parent={parent_display}"
                )
                print(
                    f"      reads={list(node.blackboard_reads)}  "
                    f"writes={list(node.blackboard_writes)}"
                )

        def _print_provenance() -> None:
            sorted_edges = sorted(
                prov_edges,
                key=lambda e: (e.write_tick, e.read_tick, e.writer_node, e.reader_node, e.key),
            )
            print("")
            print(f"  provenance edges found: {len(sorted_edges)}")
            if not sorted_edges:
                print(f"  (no provenance edges — expected for {tree_def.name})")
                return
            for pe in sorted_edges:
                print(
                    f"    [tick {pe.write_tick:>2}\u2192{pe.read_tick:>2}] "
                    f"{pe.writer_node:<15} --{pe.key}-->  {pe.reader_node}"
                )

        _safe_print_block(_print_structure)
        _safe_print_block(_print_provenance)
        try:
            _print_json(
                "STEP 1: STRUCTURE + PROVENANCE",
                {
                    "structure_map": {
                        name: {
                            "node_name": fn.node_name,
                            "node_type": fn.node_type,
                            "depth": fn.depth,
                            "child_index": fn.child_index,
                            "sibling_count": fn.sibling_count,
                            "parent_name": fn.parent_name,
                            "parent_type": fn.parent_type,
                            "blackboard_reads": fn.blackboard_reads,
                            "blackboard_writes": fn.blackboard_writes,
                        }
                        for name, fn in structure_map.items()
                    },
                    "provenance_edges": [
                        {
                            "writer_node": pe.writer_node,
                            "reader_node": pe.reader_node,
                            "key": pe.key,
                            "write_tick": pe.write_tick,
                            "read_tick": pe.read_tick,
                        }
                        for pe in prov_edges
                    ],
                    "provenance_edge_count": len(prov_edges),
                },
            )
        except Exception as e:
            print(f"  [JSON print error in this step: {e}]")
    except Exception as exc:
        step_errors["step1"] = str(exc)
        print(traceback.format_exc())
        structure_map = dict(tree_def.structure_map)
        structure_map_keys = sorted(structure_map.keys())
        prov_edges = []

    try:
        from btrace.step2_temporal_analysis import TemporalAnalyzer

        ta = TemporalAnalyzer()
        for rec in tree_def.tick_records:
            ta.add_tick_data(rec)
        patterns = ta.analyze_patterns()
        changepoints = ta.detect_changepoints()
        _print_separator("STEP 2 — TEMPORAL ANALYSIS")

        def _print_patterns() -> None:
            print(f"  tick records fed: {len(tree_def.tick_records)}")
            print(f"  patterns found: {len(patterns)}")
            if not patterns:
                print("    (none detected)")
            for idx, pattern in enumerate(patterns, start=1):
                print(f"    pattern {idx} (support={pattern.support}):")
                print(f"      {pattern.pattern}")
                print(f"      tick_ranges={pattern.tick_ranges}")

        def _print_changepoints() -> None:
            print("")
            print(f"  changepoints found: {len(changepoints)}")
            if not changepoints:
                print("    (none detected)")
            else:
                for cp in sorted(changepoints, key=lambda c: c.tick):
                    print(
                        f"    tick={cp.tick}  magnitude={cp.magnitude:.2f}  "
                        f"before_mean={cp.before_mean:.2f}  after_mean={cp.after_mean:.2f}"
                    )

        _safe_print_block(_print_patterns)
        _safe_print_block(_print_changepoints)
        try:
            _print_json(
                "STEP 2: TEMPORAL ANALYSIS",
                {
                    "tick_count": len(tree_def.tick_records),
                    "patterns": [
                        {
                            "pattern": [list(t) for t in p.pattern],
                            "support": p.support,
                            "tick_ranges": p.tick_ranges,
                        }
                        for p in patterns
                    ],
                    "pattern_count": len(patterns),
                    "changepoints": [
                        {
                            "tick": cp.tick,
                            "magnitude": cp.magnitude,
                            "before_mean": cp.before_mean,
                            "after_mean": cp.after_mean,
                        }
                        for cp in changepoints
                    ],
                    "changepoint_count": len(changepoints),
                },
            )
        except Exception as e:
            print(f"  [JSON print error in this step: {e}]")
    except Exception as exc:
        step_errors["step2"] = str(exc)
        print(traceback.format_exc())
        patterns = []
        changepoints = []

    try:
        from btrace.step3_causal_graph import CausalGraphBuilder

        causal_graph = CausalGraphBuilder().build(
            tree_def.tick_records,
            structure_map,
            provenance_edges=prov_edges,
        )
        dag_nodes = sorted(list(causal_graph.graph.nodes()))
        dag_edges = sorted(list(causal_graph.graph.edges()))
        concurrent_causes = sorted(causal_graph.concurrent_causes)
        for edge in dag_edges:
            evidence = causal_graph.edge_evidence.get(edge, {})
            edge_provenance_flags[edge] = bool(evidence.get("provenance", False))
        _print_separator("STEP 3 — CAUSAL GRAPH")

        def _print_failure_nodes() -> None:
            failures = list(causal_graph.failure_nodes)
            print(f"  failure_nodes collected ({len(failures)} total):")
            for fn in sorted(failures, key=lambda item: (item.tick, item.node_name)):
                blocked_tag = "  [BLOCKED]" if fn.child_index > 0 else ""
                print(
                    f"    - {fn.node_name:<14} tick={fn.tick:<4} "
                    f"type={fn.node_type}  depth={fn.depth}{blocked_tag}"
                )

        def _print_graph() -> None:
            print("")
            print(f"  DAG nodes: {dag_nodes}")
            print("")
            print(f"  DAG edges ({len(dag_edges)} total):")
            if not dag_edges:
                print("    (none)")
            for src, dst in dag_edges:
                evidence = causal_graph.edge_evidence.get((src, dst), {})
                c2 = evidence.get("criterion2", {})
                c3 = evidence.get("criterion3", {})
                print(f"    {src} \u2192 {dst}")
                print(f"      provenance : {bool(evidence.get('provenance', False))}")
                print(f"      path_type  : {evidence.get('path_type')}")
                print(f"      shared_keys: {evidence.get('shared_keys', [])}")
                print(f"      temporal_gap: {evidence.get('temporal_gap')}")
                print(
                    "      criterion2 : "
                    f"structural_block={bool(c2.get('structural_block', False))}  "
                    f"key_overlap={bool(c2.get('key_overlap', False))}"
                )
                print(
                    "      criterion3 : "
                    f"structural_block={bool(c3.get('structural_block', False))}  "
                    f"key_overlap={bool(c3.get('key_overlap', False))}"
                )
            print("")
            print(f"  concurrent_causes: {concurrent_causes}")
            print("")
            print(
                f"  edge_evidence keys: "
                f"{sorted(list(causal_graph.edge_evidence.keys()), key=lambda x: (x[0], x[1]))}"
            )

        _safe_print_block(_print_failure_nodes)
        _safe_print_block(_print_graph)
        try:
            _print_json(
                "STEP 3: CAUSAL GRAPH",
                {
                    "dag_nodes": list(causal_graph.graph.nodes()),
                    "dag_edges": [
                        {
                            "from": u,
                            "to": v,
                            "evidence": _convert_tuple_keys(d),
                        }
                        for u, v, d in causal_graph.graph.edges(data=True)
                    ],
                    "dag_edge_count": causal_graph.graph.number_of_edges(),
                    "failure_nodes": [
                        {
                            "node_name": fn.node_name,
                            "tick": fn.tick,
                            "node_type": fn.node_type,
                            "depth": fn.depth,
                            "child_index": fn.child_index,
                            "sibling_count": fn.sibling_count,
                            "parent_name": fn.parent_name,
                            "parent_type": fn.parent_type,
                            "blackboard_reads": fn.blackboard_reads,
                            "blackboard_writes": fn.blackboard_writes,
                        }
                        for fn in causal_graph.failure_nodes
                    ],
                    "edge_evidence": _convert_tuple_keys(causal_graph.edge_evidence),
                    "concurrent_causes": causal_graph.concurrent_causes,
                },
            )
        except Exception as e:
            print(f"  [JSON print error in this step: {e}]")
    except Exception as exc:
        step_errors["step3"] = str(exc)
        print(traceback.format_exc())

    try:
        from btrace.step4_causality_testing.chain_ordering import build_chain_ordering
        from btrace.step4_causality_testing.halpern_pearl import HalpernPearlTester

        if causal_graph is None:
            raise RuntimeError("causal graph unavailable")
        tester = HalpernPearlTester(
            tick_records=tree_def.tick_records,
            structure_map=structure_map,
            root_node_name=tree_def.known_structure_root,
            dag=causal_graph.graph,
            outcome_evaluator=outcome_evaluator,
        )
        hp_results = tester.test_all_candidates(list(causal_graph.failure_nodes))
        confirmed = [
            fn
            for fn in causal_graph.failure_nodes
            if any(r.is_actual_cause and r.node_name == fn.node_name for r in hp_results)
        ]
        chain = build_chain_ordering(causal_graph.graph, confirmed)
        _print_separator("STEP 4 — CAUSALITY TESTING (Halpern-Pearl + Chain Ordering)")

        def _print_candidates() -> None:
            print(f"  candidates tested: {len(hp_results)}")
            if not hp_results:
                print("  (none)")
            for idx, result in enumerate(hp_results, start=1):
                print("")
                print(f"  [{idx}] {result.node_name}")
                print(f"      ac1_passed       : {result.ac1_passed}")
                print(f"      ac2_passed       : {result.ac2_passed}")
                print(f"      ac3_passed       : {result.ac3_passed}")
                print(f"      is_actual_cause  : {result.is_actual_cause}")
                print(f"      responsibility   : {result.responsibility}")
                print(f"      contingency_set  : {result.contingency_set}")
                print(f"      intervention_result: {result.intervention_result}")
                if result.root_cause_result is not None:
                    rcr = result.root_cause_result
                    concurrent_roots: List[str] = []
                    if rcr.concurrent_root_cause is not None:
                        concurrent_roots = list(rcr.concurrent_root_cause.node_names)
                    print("      root_cause_result:")
                    print(f"        proximate_cause    : {rcr.proximate_cause}")
                    print(f"        root_cause         : {rcr.root_cause}")
                    print(f"        recursion_depth    : {rcr.recursion_depth}")
                    print(f"        is_concurrent      : {rcr.is_concurrent}")
                    print(f"        concurrent_roots   : {concurrent_roots}")
                    print(
                        f"        unresolvable_preds : "
                        f"{list(rcr.unresolvable_predecessors)}"
                    )

        def _print_chain() -> None:
            print("")
            print("  chain ordering:")
            print(f"    topological_order : {chain.topological_order}")
            print(f"    propagation_depth : {chain.propagation_depth}")
            print(f"    downstream_chain  : {chain.downstream_chain}")

        _safe_print_block(_print_candidates)
        _safe_print_block(_print_chain)

        first_actual = next((r for r in hp_results if r.is_actual_cause), None)
        if first_actual is not None:
            proximate_cause = first_actual.node_name
            if first_actual.root_cause_result is None:
                root_cause = proximate_cause
            else:
                rr = first_actual.root_cause_result
                is_concurrent = bool(rr.is_concurrent)
                recursion_depth = rr.recursion_depth
                unresolvable_predecessors = list(rr.unresolvable_predecessors)
                if is_concurrent:
                    root_cause = ""
                    if rr.concurrent_root_cause is not None:
                        concurrent_root_causes = list(rr.concurrent_root_cause.node_names)
                else:
                    root_cause = rr.root_cause or proximate_cause
        try:
            hp_json_list = []
            for r in hp_results:
                entry = {
                    "node_name": r.node_name,
                    "tick": r.tick,
                    "is_actual_cause": r.is_actual_cause,
                    "responsibility": r.responsibility,
                    "contingency_set": r.contingency_set,
                    "ac1_passed": r.ac1_passed,
                    "ac2_passed": r.ac2_passed,
                    "ac3_passed": r.ac3_passed,
                    "intervention_result": r.intervention_result,
                    "root_cause_result": None,
                }
                if r.root_cause_result is not None:
                    rcr = r.root_cause_result
                    entry["root_cause_result"] = {
                        "root_cause": rcr.root_cause,
                        "proximate_cause": rcr.proximate_cause,
                        "is_concurrent": rcr.is_concurrent,
                        "recursion_depth": rcr.recursion_depth,
                        "unresolvable_predecessors": rcr.unresolvable_predecessors,
                        "concurrent_root_cause": (
                            {
                                "node_names": rcr.concurrent_root_cause.node_names,
                                "proximate_cause": rcr.concurrent_root_cause.proximate_cause,
                            }
                            if rcr.concurrent_root_cause is not None
                            else None
                        ),
                    }
                hp_json_list.append(entry)

            _print_json(
                "STEP 4: CAUSALITY TESTING",
                {
                    "candidates_tested": len(hp_results),
                    "confirmed_causes": [r.node_name for r in hp_results if r.is_actual_cause],
                    "hp_results": hp_json_list,
                    "chain_ordering": {
                        "topological_order": chain.topological_order,
                        "propagation_depth": chain.propagation_depth,
                        "downstream_chain": chain.downstream_chain,
                    },
                    "pipeline_extracted": {
                        "proximate_cause": proximate_cause,
                        "root_cause": root_cause,
                        "is_concurrent": is_concurrent,
                        "concurrent_root_causes": concurrent_root_causes,
                        "recursion_depth": recursion_depth,
                        "unresolvable_predecessors": unresolvable_predecessors,
                    },
                },
            )
        except Exception as e:
            print(f"  [JSON print error in this step: {e}]")
    except Exception as exc:
        step_errors["step4"] = str(exc)
        print(traceback.format_exc())

    try:
        from btrace.step5_explanation.explainer import Explainer, PipelineContextBuilder

        if causal_graph is None or chain is None:
            raise RuntimeError("step 3/4 outputs unavailable")
        explainer = Explainer(
            tick_records=tree_def.tick_records,
            structure_map=structure_map,
            causality_results=hp_results,
            causal_graph=causal_graph,
            chain_ordering=chain,
            patterns=patterns,
            changepoints=changepoints,
            root_node_name=tree_def.known_structure_root,
            outcome_evaluator=outcome_evaluator,
        )
        explanation = explainer.explain_mission()
        pipeline_context = PipelineContextBuilder().build_context(
            mission_explanation=explanation,
            tick_records=tree_def.tick_records,
            patterns=patterns,
            changepoints=changepoints,
            dataflow_result=None,
            causal_graph_result=causal_graph,
            causality_results=hp_results,
            chain_ordering=chain,
        )
        _print_separator("STEP 5a — DETERMINISTIC EXPLANATION")

        def _print_mission_and_root() -> None:
            print(f"  mission_outcome: {explanation.mission_outcome}")
            print("")
            print("  root_cause:")
            root = explanation.root_cause or {}
            if root:
                print(f"    node_name     : {root.get('node_name')}")
                print(f"    tick          : {root.get('tick')}")
                print(f"    responsibility: {root.get('responsibility')}")
                print(f"    mechanism     : {root.get('mechanism')}")
                print(f"    counterfactual: {root.get('counterfactual')}")
            else:
                print("    (none)")

        def _print_chain() -> None:
            print("")
            print(f"  causal_chain ({len(explanation.causal_chain)} links):")
            if not explanation.causal_chain:
                print("    (none)")
            for idx, link in enumerate(explanation.causal_chain, start=1):
                print(
                    f"    [{idx}] {link.get('from_node')} \u2192 {link.get('to_node')}"
                )
                print(f"        link_type   : {link.get('link_type')}")
                print(f"        temporal_gap: {link.get('temporal_gap')}")

        def _print_node_summaries() -> None:
            print("")
            print(f"  node_summaries ({len(explanation.node_summaries)} nodes):")
            print(
                "    node            type       success fail  running  first_fail  "
                "end_status  root? chain?"
            )
            root_name = (explanation.root_cause or {}).get("node_name")
            chain_nodes = {
                link.get("from_node")
                for link in explanation.causal_chain
                if isinstance(link, dict)
            }
            chain_nodes.update(
                {
                    link.get("to_node")
                    for link in explanation.causal_chain
                    if isinstance(link, dict)
                }
            )
            for row in explanation.node_summaries:
                print(
                    _fmt_node_row(
                        name=str(row.get("node_name")),
                        node_type=str(row.get("node_type")),
                        success=int(row.get("success_count", 0)),
                        fail=int(row.get("failure_count", 0)),
                        running=int(row.get("running_count", 0)),
                        first_fail=row.get("first_failure_tick"),
                        end_status=row.get("end_status"),
                        is_root=(row.get("node_name") == root_name),
                        in_chain=(row.get("node_name") in chain_nodes),
                    )
                )

        def _print_timeline_and_context() -> None:
            print("")
            print(f"  timeline ({len(explanation.timeline)} entries):")
            if not explanation.timeline:
                print("    (none)")
            for item in explanation.timeline:
                print(
                    f"    tick={item.get('tick')}   {item.get('mission_status')}  "
                    f"{item.get('failed_nodes')}  significance={item.get('significance')}"
                )

            temporal = explanation.temporal_context or {}
            print("")
            print("  temporal_context:")
            print(f"    failure_classification: {temporal.get('failure_classification')}")
            recurring = temporal.get("recurring_patterns", [])
            phase = temporal.get("phase_transition", [])
            print(f"    recurring_patterns    : {len(recurring)} found")
            print(f"    phase_transitions     : {len(phase)} found")
            if recurring:
                print(f"    recurring_patterns_raw: {recurring}")
            if phase:
                print(f"    phase_transition_raw  : {phase}")

        def _print_blackboard_narrative() -> None:
            print("")
            print("  blackboard_narrative:")
            if not explanation.blackboard_narrative:
                print("    (empty — no shared data keys in causal chain)")
                return
            for entry in explanation.blackboard_narrative:
                print(f"    {entry}")

        _safe_print_block(_print_mission_and_root)
        _safe_print_block(_print_chain)
        _safe_print_block(_print_node_summaries)
        _safe_print_block(_print_timeline_and_context)
        _safe_print_block(_print_blackboard_narrative)
        try:
            _print_json(
                "STEP 5a: DETERMINISTIC EXPLANATION",
                {
                    "mission_outcome": explanation.mission_outcome,
                    "root_cause": explanation.root_cause,
                    "causal_chain": explanation.causal_chain,
                    "node_summaries": explanation.node_summaries,
                    "timeline": explanation.timeline,
                    "temporal_context": _convert_tuple_keys(explanation.temporal_context),
                    "blackboard_narrative": explanation.blackboard_narrative,
                },
            )
        except Exception as e:
            print(f"  [JSON print error in this step: {e}]")
    except Exception as exc:
        step_errors["step5a"] = str(exc)
        print(traceback.format_exc())

    try:
        from btrace.step5_explanation.llm_report_writer import LLMReportWriter

        _print_separator("STEP 5b — LLM REPORT")
        openai_key = os.environ.get("OPENAI_API_KEY")
        if not openai_key:
            llm_report = None
            print("  status: skipped (no OPENAI_API_KEY set)")
        elif explanation is None:
            llm_report = None
            print("  status: skipped (deterministic explanation unavailable)")
        else:
            llm_report = LLMReportWriter(openai_key).generate_report(
                explanation, pipeline_context
            )
            report_len = len(llm_report) if llm_report is not None else 0
            print(f"  status: generated ({report_len} chars)")
            preview = (llm_report or "")[:800]
            print("  --- report preview (first 800 chars) ---")
            print(preview)
            print("  ----------------------------------------")
        try:
            _print_json(
                "STEP 5b: LLM REPORT",
                {
                    "status": "generated" if llm_report else "skipped_or_failed",
                    "char_count": len(llm_report) if llm_report else 0,
                    "report": llm_report,
                },
            )
        except Exception as e:
            print(f"  [JSON print error in this step: {e}]")
    except Exception as exc:
        step_errors["step5b"] = str(exc)
        status_msg = str(exc)
        if "rate_limit_exceeded" in status_msg and "413" in status_msg:
            status_msg = "ERROR — rate_limit_exceeded (413)"
        else:
            status_msg = f"ERROR — {status_msg}"
        print(f"  status: {status_msg}")
        print("  (report unavailable — fallback explanation used from Step 5a)")
        print(traceback.format_exc())
        try:
            _print_json(
                "STEP 5b: LLM REPORT",
                {
                    "status": "generated" if llm_report else "skipped_or_failed",
                    "char_count": len(llm_report) if llm_report else 0,
                    "report": llm_report,
                },
            )
        except Exception as e:
            print(f"  [JSON print error in this step: {e}]")

    try:
        from btrace.step6_merit.scorer import MERITScorer

        if explanation is None or causal_graph is None or chain is None:
            raise RuntimeError("step 3/4/5 outputs unavailable")
        merit = MERITScorer(
            explanation=explanation,
            tick_records=tree_def.tick_records,
            structure_map=structure_map,
            causal_graph=causal_graph,
            causality_results=hp_results,
            chain_ordering=chain,
            patterns=patterns,
            changepoints=changepoints,
        ).score()
        _print_separator("STEP 6 — MERIT SCORING")
        ta_details = merit.details.get("temporal_accuracy", {})
        cc_details = merit.details.get("causal_consistency", {})
        print(f"  Temporal Accuracy (TA):  {merit.temporal_accuracy:.2f}")
        print(f"    root_tick_accuracy    : {ta_details.get('root_tick_accuracy', 0.0):.2f}")
        print(f"    node_count_accuracy   : {ta_details.get('node_count_accuracy', 0.0):.2f}")
        print(f"    changepoint_alignment : {ta_details.get('changepoint_alignment', 0.0):.2f}")
        print(f"    depth_accuracy        : {ta_details.get('depth_accuracy', 0.0):.2f}")
        print(f"    type_accuracy         : {ta_details.get('type_accuracy', 0.0):.2f}")
        print("")
        print(f"  Causal Consistency (CC): {merit.causal_consistency:.2f}")
        print(f"    edge_f1               : {cc_details.get('edge_f1', 0.0):.2f}")
        print(f"    precision             : {cc_details.get('precision', 0.0):.2f}")
        print(f"    recall                : {cc_details.get('recall', 0.0):.2f}")
        print(
            f"    responsibility_accuracy: "
            f"{cc_details.get('responsibility_accuracy', 0.0):.2f}"
        )
        print(f"    root_cause_validity   : {cc_details.get('root_cause_validity', 0.0):.2f}")
        print("")
        print(f"  MERIT composite: {merit.composite:.2f}")
        try:
            _print_json(
                "STEP 6: MERIT SCORING",
                {
                    "temporal_accuracy": merit.temporal_accuracy,
                    "causal_consistency": merit.causal_consistency,
                    "composite": merit.composite,
                    "details": _convert_tuple_keys(merit.details),
                },
            )
        except Exception as e:
            print(f"  [JSON print error in this step: {e}]")
    except Exception as exc:
        step_errors["step6"] = str(exc)
        print(traceback.format_exc())

    expected_root = tree_def.known_root_cause
    if is_concurrent:
        concurrent_display = str(concurrent_root_causes) if concurrent_root_causes else "[]"
        found_root_display = ""
    else:
        concurrent_display = "N/A"
        found_root_display = root_cause or "None"
    merit_score_display = f"{merit.composite:.2f}" if merit is not None else "N/A"
    errors_display = "none" if not step_errors else ", ".join(
        f"{k}: {v}" for k, v in step_errors.items()
    )
    pass_result = (
        (is_concurrent and sorted(concurrent_root_causes) == sorted(tree_def.expected_concurrent_causes))
        or ((not is_concurrent) and (found_root_display == expected_root))
    )
    print("┌──────────────────────────────────────────────────────────┐")
    print(f"│ Tree:              {tree_def.name:<36}│")
    print(f"│ Expected root:     {expected_root:<36}│")
    print(f"│ Proximate cause:   {(proximate_cause or 'None'):<36}│")
    print(f"│ Root cause found:  {found_root_display:<36}│")
    print(f"│ Concurrent roots:  {concurrent_display:<36}│")
    print(f"│ Recursion depth:   {recursion_depth:<36}│")
    print(f"│ Provenance edges:  {len(prov_edges):<36}│")
    print(f"│ MERIT score:       {merit_score_display:<36}│")
    print(f"│ Step errors:       {errors_display:<36}│")
    print(f"│ Result:            {('PASS ✓' if pass_result else 'FAIL ✗'):<36}│")
    print("└──────────────────────────────────────────────────────────┘")

    pipeline_result = PipelineResult(
        tree_name=tree_def.name,
        structure_map_keys=structure_map_keys,
        provenance_edge_count=len(prov_edges),
        provenance_edges=prov_edges,
        dag_nodes=dag_nodes,
        dag_edges=dag_edges,
        edge_provenance_flags=edge_provenance_flags,
        concurrent_causes=concurrent_causes,
        hp_results=hp_results,
        proximate_cause=proximate_cause,
        root_cause=root_cause,
        is_concurrent=is_concurrent,
        concurrent_root_causes=concurrent_root_causes,
        recursion_depth=recursion_depth,
        unresolvable_predecessors=unresolvable_predecessors,
        patterns=patterns,
        changepoints=changepoints,
        explanation=explanation,
        llm_report=llm_report,
        merit=merit,
        merit_ta=(merit.temporal_accuracy if merit is not None else None),
        merit_cc=(merit.causal_consistency if merit is not None else None),
        merit_score=(merit.composite if merit is not None else None),
        step_errors=step_errors,
    )
    try:
        _print_json(
            "FINAL SUMMARY",
            {
                "tree_name": pipeline_result.tree_name,
                "expected_root_cause": tree_def.known_root_cause,
                "proximate_cause": pipeline_result.proximate_cause,
                "root_cause": pipeline_result.root_cause,
                "is_concurrent": pipeline_result.is_concurrent,
                "concurrent_root_causes": pipeline_result.concurrent_root_causes,
                "recursion_depth": pipeline_result.recursion_depth,
                "provenance_edge_count": pipeline_result.provenance_edge_count,
                "dag_nodes": pipeline_result.dag_nodes,
                "dag_edges": [f"{a}→{b}" for a, b in pipeline_result.dag_edges],
                "edge_provenance_flags": {
                    f"{a}→{b}": v
                    for (a, b), v in pipeline_result.edge_provenance_flags.items()
                },
                "concurrent_causes_from_graph": pipeline_result.concurrent_causes,
                "unresolvable_predecessors": pipeline_result.unresolvable_predecessors,
                "merit_ta": pipeline_result.merit_ta,
                "merit_cc": pipeline_result.merit_cc,
                "merit_score": pipeline_result.merit_score,
                "step_errors": pipeline_result.step_errors,
                "pass": (
                    pipeline_result.root_cause == tree_def.known_root_cause
                    or (
                        pipeline_result.is_concurrent
                        and tree_def.known_root_cause in pipeline_result.concurrent_root_causes
                    )
                ),
            },
        )
    except Exception as e:
        print(f"  [JSON print error in this step: {e}]")

    return pipeline_result
