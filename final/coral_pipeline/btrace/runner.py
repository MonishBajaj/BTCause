from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from btrace.shared.data_types import (
    CausalGraphResult,
    CausalityResult,
    ChainOrderingResult,
    ChangePoint,
    FailureNode,
    FrequentPattern,
    MERITResult,
    MissionExplanation,
    TickRecord,
)
from btrace.shared.mission_outcome import (
    MissionOutcomeEvaluator,
    MissionOutcomeInputs,
    default_outcome_evaluator,
    outcomes_aligned,
)
from btrace.shared.behavior_contract import (
    BehaviorContractProvider,
    collect_contracts,
    overlay_declared_vs_observed,
    summarize_contract_coverage,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_fault import SemanticHypothesisAnalyzer
from btrace.shared.semantic_counterfactual import SemanticCounterfactualEngine
from btrace.shared.semantic_causality import SemanticActualCauseAnalyzer
from btrace.shared.causal_evidence import CausalEvidenceReconciler
from btrace.shared.executable_replay import (
    CounterfactualExecutor,
    ExecutableReplayAnalyzer,
    ReplayContext,
)
from btrace.shared.counterfactual_escalation import (
    CounterfactualEscalationAnalyzer,
    apply_escalation_to_actual_causes,
    attach_escalation_replay_to_ledger,
)
from btrace.shared.final_causal_diagnosis import FinalCausalDiagnosisSynthesizer
from btrace.shared.dependency_tracing_mode import is_dependency_tracing_v2_active
from btrace.shared.failure_directed_dependency_trace import FailureDirectedDependencyTracer
from btrace.shared.domain_catalogue import DomainBehaviorCatalogue
from btrace.shared.semantic_ontology import SemanticOntologyProvider
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.semantic_capabilities import detect_semantic_capabilities
from btrace.shared.status_lookup import ROOT_SOURCE_EXPLICIT, ROOT_SOURCE_INFERRED
from btrace.step2_temporal_analysis import TemporalAnalyzer
from btrace.step3_causal_graph import CausalGraphBuilder
from btrace.step4_causality_testing.chain_ordering import build_chain_ordering
from btrace.step4_causality_testing.halpern_pearl import HalpernPearlTester, _infer_root_name
from btrace.step5_explanation.explainer import Explainer, PipelineContextBuilder
from btrace.step5_explanation.llm_report_writer import LLMReportWriter
from btrace.step6_merit.scorer import MERITScorer


@dataclass
class BTRACEResult:
    tick_records: List[TickRecord]
    patterns: List[FrequentPattern]
    changepoints: List[ChangePoint]
    causal_graph: CausalGraphResult
    causality_results: List[CausalityResult]
    chain_ordering: ChainOrderingResult
    explanation: MissionExplanation
    llm_report: Optional[str]
    merit: MERITResult
    root_node_name: Optional[str] = None
    root_source: Optional[str] = None
    hp_dag_passed: bool = False
    find_root_cause_reachable: bool = False
    runtime_outcome: Optional[str] = None
    btrace_outcome: Optional[str] = None
    outcome_alignment: Optional[bool] = None
    outcome_policy: Optional[str] = None
    outcome_source: Optional[str] = None
    semantic_capabilities: Optional[Dict[str, Any]] = None
    behavior_contracts: Optional[List[Dict[str, Any]]] = field(default=None)
    contract_coverage: Optional[Dict[str, Any]] = None
    declared_vs_observed: Optional[List[Dict[str, Any]]] = field(default=None)
    causal_gap_analysis: Optional[Dict[str, Any]] = field(default=None)
    requirement_graph: Optional[Dict[str, Any]] = field(default=None)
    semantic_hypotheses: Optional[Dict[str, Any]] = field(default=None)
    semantic_counterfactuals: Optional[Dict[str, Any]] = field(default=None)
    semantic_actual_causes: Optional[Dict[str, Any]] = field(default=None)
    causal_evidence_ledger: Optional[Dict[str, Any]] = field(default=None)
    executable_replay: Optional[Dict[str, Any]] = field(default=None)
    counterfactual_escalation: Optional[Dict[str, Any]] = field(default=None)
    final_causal_diagnosis: Optional[Dict[str, Any]] = field(default=None)
    failure_directed_dependency_trace: Optional[Dict[str, Any]] = field(default=None)
    domain_catalogue_available: bool = False


class BTRACERunner:
    def __init__(
        self,
        openai_api_key: str | None = None,
        groq_api_key: str | None = None,
        *,
        behavior_contract_provider: Optional[BehaviorContractProvider] = None,
        state_provider: Optional[ExecutionStateView] = None,
        domain_catalogue: Optional[DomainBehaviorCatalogue] = None,
        ontology_provider: Optional[SemanticOntologyProvider] = None,
    ) -> None:
        self.openai_api_key = openai_api_key or groq_api_key
        self.behavior_contract_provider = behavior_contract_provider
        self.state_provider = state_provider
        self.domain_catalogue = domain_catalogue
        self.ontology_provider = ontology_provider

    def _build_causal_graph(
        self,
        tick_records: List[TickRecord],
        structure_map: Dict[str, FailureNode],
    ) -> CausalGraphResult:
        return CausalGraphBuilder().build(tick_records, structure_map)

    def run(
        self,
        tick_records: List[TickRecord],
        structure_map: Dict[str, FailureNode],
        root_node_name: Optional[str] = None,
        *,
        outcome_evaluator: Optional[MissionOutcomeEvaluator] = None,
        goal_predicates: Optional[Sequence[str]] = None,
        termination_status: Optional[str] = None,
        runtime_outcome: Optional[str] = None,
        behavior_contract_provider: Optional[BehaviorContractProvider] = None,
        state_provider: Optional[ExecutionStateView] = None,
        absent_state_means: str = "UNAVAILABLE",
        domain_catalogue: Optional[DomainBehaviorCatalogue] = None,
        ontology_provider: Optional[SemanticOntologyProvider] = None,
        counterfactual_executor: Optional[CounterfactualExecutor] = None,
        replay_context: Optional[ReplayContext] = None,
        behavior_tree: Optional[Any] = None,
    ) -> BTRACEResult:
        ta = TemporalAnalyzer()
        for rec in tick_records:
            ta.add_tick_data(rec)
        patterns = ta.analyze_patterns()
        changepoints = ta.detect_changepoints()

        causal_graph = self._build_causal_graph(tick_records, structure_map)

        explicit_root = bool(root_node_name)
        if explicit_root:
            resolved_root = root_node_name
            root_source = ROOT_SOURCE_EXPLICIT
            hp_root: Optional[str] = root_node_name
        else:
            resolved_root = _infer_root_name(tick_records, structure_map)
            root_source = ROOT_SOURCE_INFERRED
            hp_root = None

        evaluator = outcome_evaluator or default_outcome_evaluator()
        goals = list(goal_predicates) if goal_predicates else None

        dag = getattr(causal_graph, "graph", None)
        tester = HalpernPearlTester(
            tick_records,
            structure_map,
            root_node_name=hp_root,
            dag=dag,
            outcome_evaluator=evaluator,
            goal_predicates=goals,
            termination_status=termination_status,
        )
        causality_results = tester.test_all_candidates(list(causal_graph.failure_nodes))
        find_root_cause_reachable = any(
            getattr(result, "root_cause_result", None) is not None
            for result in causality_results
        )
        confirmed = [
            fn
            for fn in causal_graph.failure_nodes
            if any(
                r.is_actual_cause and r.node_name == fn.node_name for r in causality_results
            )
        ]
        chain_ordering = build_chain_ordering(causal_graph.graph, confirmed)

        explainer = Explainer(
            tick_records=tick_records,
            structure_map=structure_map,
            causality_results=causality_results,
            causal_graph=causal_graph,
            chain_ordering=chain_ordering,
            patterns=patterns,
            changepoints=changepoints,
            root_node_name=resolved_root,
            outcome_evaluator=evaluator,
            goal_predicates=goals,
            termination_status=termination_status,
        )
        explanation = explainer.explain_mission()
        structured = evaluator.evaluate(
            MissionOutcomeInputs(
                tick_records=tick_records,
                structure_map=structure_map,
                root_node_name=resolved_root,
                goal_predicates=goals,
                termination_status=termination_status,
            )
        )
        btrace_outcome = structured.outcome
        alignment = (
            outcomes_aligned(runtime_outcome, btrace_outcome)
            if runtime_outcome is not None
            else None
        )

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

        if self.openai_api_key:
            llm_report = LLMReportWriter(self.openai_api_key).generate_report(
                explanation,
                pipeline_context,
            )
        else:
            llm_report = None

        merit = MERITScorer(
            explanation=explanation,
            tick_records=tick_records,
            structure_map=structure_map,
            causal_graph=causal_graph,
            causality_results=causality_results,
            chain_ordering=chain_ordering,
            patterns=patterns,
            changepoints=changepoints,
        ).score()

        provider = behavior_contract_provider or self.behavior_contract_provider
        view = state_provider or self.state_provider
        catalogue = domain_catalogue or self.domain_catalogue
        ontology = ontology_provider or self.ontology_provider
        contracts = collect_contracts(provider, structure_map.values())
        overlay = overlay_declared_vs_observed(structure_map, contracts) if contracts else None
        coverage = summarize_contract_coverage(structure_map, contracts) if contracts else None
        capabilities = detect_semantic_capabilities(
            tick_records=tick_records,
            structure_map=structure_map,
            behavior_contract_provider=provider,
            state_view=view,
            domain_catalogue=catalogue,
        )
        gap_analysis = CausalGapAnalyzer(
            structure_map,
            tick_records,
            contract_provider=provider,
            state_view=view or ExecutionStateView.from_tick_records(tick_records),
            absent_state_means=absent_state_means,
            causality_results=causality_results,
            domain_catalogue=catalogue,
            ontology_provider=ontology,
        ).analyze()
        state_view = view or ExecutionStateView.from_tick_records(tick_records)
        failure_directed_dependency_trace = None
        if is_dependency_tracing_v2_active():
            failure_directed_dependency_trace = FailureDirectedDependencyTracer().trace(
                tick_records=tick_records,
                structure_map=structure_map,
                contracts=contracts or [],
                gap_analysis=gap_analysis,
                state_view=state_view,
                failure_anchor=resolved_root,
            ).to_dict()
        pops = gap_analysis.populations or {}
        requirement_graph = RequirementGraphBuilder(
            state_view=state_view,
            domain_catalogue=catalogue,
            ontology_provider=ontology,
            absent_state_means=absent_state_means,
            causality_results=causality_results,
            tree_schema_ids=pops.get("tree_schema_ids"),
            executed_schema_ids=pops.get("executed_schema_ids"),
        ).build(gap_analysis)
        semantic_hypotheses = SemanticHypothesisAnalyzer(
            tick_records=tick_records,
            structure_map=structure_map,
            contracts=contracts,
            state_view=state_view,
            absent_state_means=absent_state_means,
            domain_catalogue=catalogue,
            behavior_tree=behavior_tree,
        ).generate(
            gap_analysis,
            requirement_graph,
            dependency_trace=failure_directed_dependency_trace,
        )
        semantic_counterfactuals = SemanticCounterfactualEngine(
            tick_records=tick_records,
            structure_map=structure_map,
            contracts=contracts,
            state_view=state_view,
            domain_catalogue=catalogue,
            requirement_graph=requirement_graph,
            outcome_evaluator=evaluator,
            root_node_name=resolved_root,
            absent_state_means=absent_state_means,
        )
        cf_analysis = semantic_counterfactuals.evaluate_all(semantic_hypotheses)
        cause_analyzer = SemanticActualCauseAnalyzer(
            tick_records=tick_records,
            structure_map=structure_map,
            engine=semantic_counterfactuals,
            requirement_graph=requirement_graph,
            gap_analysis=gap_analysis,
            mission_outcome=btrace_outcome,
            root_node_name=resolved_root,
            absent_state_means=absent_state_means,
        )
        semantic_actual_causes = cause_analyzer.analyze(semantic_hypotheses, cf_analysis)

        escalation_analyzer = CounterfactualEscalationAnalyzer(
            executor=counterfactual_executor,
            replay_context=replay_context,
            original_mission_outcome=btrace_outcome,
            tick_records=tick_records,
        )
        escalation_analysis = escalation_analyzer.analyze(
            semantic_hypotheses, cf_analysis, semantic_actual_causes
        )
        semantic_actual_causes = apply_escalation_to_actual_causes(
            semantic_actual_causes,
            escalation_analysis,
            cause_analyzer,
            semantic_hypotheses,
            escalation_analyzer=escalation_analyzer,
        )

        causal_evidence_ledger = CausalEvidenceReconciler(
            structure_map=structure_map,
            contracts=contracts,
            requirement_graph=requirement_graph,
            gap_analysis=gap_analysis,
            hypotheses=semantic_hypotheses,
        ).build(causality_results, semantic_actual_causes)
        attach_escalation_replay_to_ledger(causal_evidence_ledger, escalation_analysis)

        hyp_map = {h.hypothesis_id: h for h in semantic_hypotheses.hypotheses}
        cf_map = {r.hypothesis_id: r for r in cf_analysis.results}
        replay_analysis = ExecutableReplayAnalyzer(
            executor=counterfactual_executor,
            original_mission_outcome=btrace_outcome,
            hypotheses=hyp_map,
            counterfactuals_by_id=cf_map,
            replay_context=replay_context,
        ).analyze(causal_evidence_ledger)

        if is_dependency_tracing_v2_active():
            from btrace.shared.replay_validation_semantics import (
                apply_v2_replay_validation_integrity,
            )
            from btrace.shared.causal_state_consistency import (
                apply_v2_causal_state_provenance,
            )

            replay_integrity_metrics = apply_v2_replay_validation_integrity(
                causal_evidence_ledger,
                semantic_actual_causes,
                replay_analysis,
                escalation_analysis,
                semantic_hypotheses,
            )
            causal_state_metrics = apply_v2_causal_state_provenance(
                causal_evidence_ledger,
                semantic_actual_causes,
                semantic_hypotheses,
            )
            ledger_metrics = dict(causal_evidence_ledger.metrics or {})
            ledger_metrics.update(replay_integrity_metrics)
            ledger_metrics.update(causal_state_metrics)
            causal_evidence_ledger.metrics = ledger_metrics

        final_diagnosis = FinalCausalDiagnosisSynthesizer().synthesize(
            causal_evidence_ledger,
            hypotheses=semantic_hypotheses,
            mission_failure=(btrace_outcome != "SUCCESS"),
            v2_active=is_dependency_tracing_v2_active(),
        )

        return BTRACEResult(
            tick_records=tick_records,
            patterns=patterns,
            changepoints=changepoints,
            causal_graph=causal_graph,
            causality_results=causality_results,
            chain_ordering=chain_ordering,
            explanation=explanation,
            llm_report=llm_report,
            merit=merit,
            root_node_name=resolved_root,
            root_source=root_source,
            hp_dag_passed=dag is not None,
            find_root_cause_reachable=find_root_cause_reachable,
            runtime_outcome=runtime_outcome,
            btrace_outcome=btrace_outcome,
            outcome_alignment=alignment,
            outcome_policy=structured.policy,
            outcome_source=structured.source,
            semantic_capabilities=capabilities,
            behavior_contracts=[c.to_dict() for c in contracts] if contracts else None,
            contract_coverage=coverage if contracts else None,
            declared_vs_observed=overlay if contracts else None,
            causal_gap_analysis=gap_analysis.to_dict(),
            requirement_graph=requirement_graph.to_dict(),
            semantic_hypotheses=semantic_hypotheses.to_dict(),
            semantic_counterfactuals=cf_analysis.to_dict(),
            semantic_actual_causes=semantic_actual_causes.to_dict(),
            causal_evidence_ledger=causal_evidence_ledger.to_dict(),
            executable_replay=replay_analysis.to_dict(),
            counterfactual_escalation=escalation_analysis.to_dict(),
            final_causal_diagnosis=final_diagnosis.to_dict(),
            failure_directed_dependency_trace=failure_directed_dependency_trace,
            domain_catalogue_available=catalogue is not None,
        )
