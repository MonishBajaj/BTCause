"""Observational Causal Gap Analysis. Separate from Halpern–Pearl."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.shared.behavior_contract import (
    BehaviorContract,
    BehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.domain_catalogue import (
    CatalogueEntry,
    DomainBehaviorCatalogue,
    annotate_membership,
    schema_ids_from_contracts,
)
from btrace.shared.semantic_ontology import SemanticOntologyProvider
from btrace.shared.semantic_producer import (
    HARD_REJECT,
    SemanticProducerQualifier,
    executed_grounding_mismatch,
    qualification_metrics,
)
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.effect_commit import collect_commits, evaluate_commit
from btrace.shared.causal_gap import (
    ABSENT_MEANS_FALSE,
    GAP_ESTABLISHED_STATE_LOST,
    GAP_EXPECTED_EFFECT_MISSING,
    GAP_MISSING_OBSERVATION,
    GAP_PRODUCER_EXECUTED_NO_EFFECT,
    GAP_PRODUCER_GROUNDING_MISMATCH,
    GAP_PRODUCER_NOT_EXECUTED,
    GAP_UNESTABLISHED_REQUIRED_STATE,
    GAP_UNEXPLAINED_STATE_CHANGE,
    GAP_UNSATISFIED_REQUIREMENT,
    PRIOR_SOURCE_COMMITTED_EFFECT,
    PRIOR_SOURCE_OBSERVED,
    PRODUCER_KNOWLEDGE_CATALOGUE,
    PRODUCER_KNOWLEDGE_INCOMPLETE,
    REASON_NO_CONTRACT_PROVIDER,
    STATUS_AMBIGUOUS,
    STATUS_CONFIRMED_OBSERVATION,
    STATUS_INSUFFICIENT_EVIDENCE,
    STATUS_MODEL_SUPPORTED,
    TEMPORAL_TICK_LEVEL,
    CausalGap,
    CausalGapAnalysis,
    unavailable_analysis,
)
from btrace.shared.counterfactual_state import TAXONOMY_COUNTERFACTUAL_UNKNOWN
from btrace.shared.data_types import CausalityResult, FailureNode, TickRecord
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.semantic_index import (
    ConsumerIndex,
    ProducerIndex,
    effect_holds_after,
    expected_from_predicate,
    predicate_holds,
)
from btrace.shared.state_model import (
    EFFECT_ADD,
    EFFECT_DELETE,
    ROLE_OUTCOME,
    ROLE_UNKNOWN_SEMANTIC,
    VARIABLE_ENVIRONMENTAL,
    VARIABLE_UNKNOWN,
    StateEffect,
    StatePredicate,
)


class CausalGapAnalyzer:
    """Detect semantic discrepancies. Does not select or confirm actual causes."""

    def __init__(
        self,
        structure_map: Mapping[str, FailureNode],
        tick_records: Sequence[TickRecord],
        *,
        contract_provider: Optional[BehaviorContractProvider] = None,
        state_view: Optional[ExecutionStateView] = None,
        variable_types: Optional[Mapping[str, str]] = None,
        absent_state_means: str = "UNAVAILABLE",
        causality_results: Optional[Sequence[CausalityResult]] = None,
        catalogue_contracts: Optional[Sequence[BehaviorContract]] = None,
        domain_catalogue: Optional[DomainBehaviorCatalogue] = None,
        ontology_provider: Optional[SemanticOntologyProvider] = None,
    ) -> None:
        self.structure_map = dict(structure_map)
        self.tick_records = list(tick_records)
        self.provider = contract_provider
        self.view = state_view or ExecutionStateView.from_tick_records(self.tick_records)
        self.variable_types = dict(variable_types or {})
        self.absent_state_means = absent_state_means
        self.causality_results = list(causality_results or [])
        self.domain_catalogue = domain_catalogue
        self.ontology_provider = ontology_provider
        self._qualifier = SemanticProducerQualifier(ontology_provider)
        self._tree_contracts = collect_contracts(contract_provider, self.structure_map.values())
        extra = list(catalogue_contracts or [])
        if extra:
            by_id = {c.behavior_id: c for c in extra}
            by_id.update({c.behavior_id: c for c in self._tree_contracts})
            self._catalogue = list(by_id.values())
        elif self.provider is not None and hasattr(self.provider, "iter_catalogue"):
            merged = {c.behavior_id: c for c in self.provider.iter_catalogue()}
            merged.update({c.behavior_id: c for c in self._tree_contracts})
            self._catalogue = list(merged.values())
        else:
            self._catalogue = list(self._tree_contracts)
        self.producers = ProducerIndex(self._catalogue)
        self.consumers = ConsumerIndex(self._catalogue)
        self._commits = collect_commits(self.tick_records)

    def analyze(self) -> CausalGapAnalysis:
        if self.provider is None:
            return unavailable_analysis(REASON_NO_CONTRACT_PROVIDER)

        tree_ids = set(self.structure_map)
        analyzable = [c.behavior_id for c in self._tree_contracts]
        unanalyzable = [name for name in tree_ids if name not in set(analyzable)]
        coverage_pct = (100.0 * len(analyzable) / len(tree_ids)) if tree_ids else 0.0

        exec_map = self._execution_map()
        ticks = self.view.ticks() or [rec.tick for rec in self.tick_records]
        gaps: List[CausalGap] = []
        commit_rows: List[Dict[str, Any]] = []
        qualification_rows: List[Dict[str, Any]] = []
        req_checked = req_ok = req_bad = req_unk = 0
        eff_checked = eff_ok = eff_bad = eff_unk = 0

        for contract in self._tree_contracts:
            events = exec_map.get(contract.behavior_id) or []
            if not events:
                continue
            for tick, status in events:
                before_tick = self._before_tick(tick, ticks)
                for pred in contract.requires:
                    req_checked += 1
                    available, value = self._observe(pred.key, before_tick)
                    holds = predicate_holds(pred, available, value)
                    if holds is True:
                        req_ok += 1
                        continue
                    if holds is None:
                        req_unk += 1
                        gaps.append(
                            self._requirement_gap(
                                GAP_MISSING_OBSERVATION,
                                contract.behavior_id,
                                pred,
                                tick,
                                available,
                                value,
                                STATUS_INSUFFICIENT_EVIDENCE,
                                0.6,
                            )
                        )
                    else:
                        req_bad += 1
                        gaps.append(
                            self._requirement_gap(
                                GAP_UNSATISFIED_REQUIREMENT,
                                contract.behavior_id,
                                pred,
                                tick,
                                available,
                                value,
                                STATUS_CONFIRMED_OBSERVATION,
                                0.9,
                            )
                        )
                    self._follow_unsatisfied(
                        gaps,
                        contract.behavior_id,
                        pred,
                        tick,
                        exec_map,
                        tree_ids,
                        qualification_rows,
                    )

            last_tick, _last_status = events[-1]
            evidence = evaluate_commit(
                behavior_id=contract.behavior_id,
                policy=contract.effect_commit_policy,
                events=events,
                commits=self._commits,
            )
            commit_rows.append(evidence.to_dict())
            if evidence.checkable:
                effect_tick = evidence.commit_tick if evidence.commit_tick is not None else last_tick
                after_tick = self._after_tick(effect_tick, ticks)
                for effect in contract.provides:
                    eff_checked += 1
                    if after_tick is None:
                        eff_unk += 1
                        gaps.append(
                            self._effect_gap(
                                contract.behavior_id,
                                effect,
                                effect_tick,
                                False,
                                None,
                                STATUS_INSUFFICIENT_EVIDENCE,
                                0.4,
                                "no_later_tick",
                                evidence.to_dict(),
                            )
                        )
                        continue
                    # Precedence: was the expected effect ever established at/after commit?
                    # If yes then later absent → mid-run loss path (not EFFECT_MISSING).
                    est_tick = self._earliest_effect_hold_tick(
                        effect, effect_tick, after_tick, ticks
                    )
                    if est_tick is not None:
                        eff_ok += 1
                        continue
                    available, value = self._observe(effect.key, after_tick)
                    holds = effect_holds_after(effect, available, value)
                    if holds is True:
                        eff_ok += 1
                    elif holds is False:
                        eff_bad += 1
                        gaps.append(
                            self._effect_gap(
                                contract.behavior_id,
                                effect,
                                effect_tick,
                                available,
                                value,
                                STATUS_CONFIRMED_OBSERVATION,
                                0.85,
                                evidence.reason,
                                evidence.to_dict(),
                            )
                        )
                    else:
                        eff_unk += 1
            elif contract.provides:
                after_tick = self._after_tick(last_tick, ticks)
                for effect in contract.provides:
                    observe_tick = after_tick if after_tick is not None else last_tick
                    est_tick = self._earliest_effect_hold_tick(
                        effect, last_tick, observe_tick, ticks
                    )
                    if est_tick is not None:
                        continue
                    available, value = self._observe(effect.key, observe_tick)
                    holds = effect_holds_after(effect, available, value)
                    if holds is True:
                        continue
                    eff_unk += 1
                    gaps.append(
                        self._effect_gap(
                            contract.behavior_id,
                            effect,
                            last_tick,
                            available,
                            value,
                            STATUS_INSUFFICIENT_EVIDENCE,
                            0.3,
                            evidence.reason,
                            evidence.to_dict(),
                        )
                    )

        gaps.extend(self._unexplained_changes(exec_map, ticks))
        gaps.extend(self._established_required_state_losses(gaps, exec_map, ticks))
        self._annotate_semantic_roles(gaps)
        self._link_consumer_producer_effect_gaps(gaps)
        structural = self._structural_unknown(gaps)

        by_type: Dict[str, int] = defaultdict(int)
        for gap in gaps:
            by_type[gap.gap_type] += 1
        executed_ids = set(exec_map)
        tree_schema = schema_ids_from_contracts(self._tree_contracts)
        executed_schema = schema_ids_from_contracts(
            [c for c in self._tree_contracts if c.behavior_id in executed_ids]
        )
        candidate_rows: List[Dict[str, Any]] = []
        off_tree = 0
        grounded_n = 0
        ambiguous_n = 0
        for gap in gaps:
            for rec in gap.evidence.get("producer_candidate_records") or []:
                candidate_rows.append(rec)
                if rec.get("in_domain_catalogue") and not rec.get("in_current_tree"):
                    off_tree += 1
                if rec.get("parameter_grounding_status") == "GROUNDED":
                    grounded_n += 1
                if rec.get("parameter_grounding_status") == "AMBIGUOUS":
                    ambiguous_n += 1
        policies = [c.effect_commit_policy for c in self._tree_contracts]
        known_policy = sum(1 for p in policies if p and p != "UNKNOWN")
        confirmed_effect = sum(
            1
            for g in gaps
            if g.gap_type == GAP_EXPECTED_EFFECT_MISSING
            and g.status == STATUS_CONFIRMED_OBSERVATION
        )
        insufficient_effect = sum(
            1
            for g in gaps
            if g.gap_type == GAP_EXPECTED_EFFECT_MISSING
            and g.status == STATUS_INSUFFICIENT_EVIDENCE
        )
        domain_n = 0 if self.domain_catalogue is None else len(self.domain_catalogue.iter_behaviors())
        metrics = {
            "gap_count": len(gaps),
            "gap_count_by_type": dict(by_type),
            "requirements_checked": req_checked,
            "requirements_satisfied": req_ok,
            "requirements_unsatisfied": req_bad,
            "requirements_unknown": req_unk,
            "effects_checked": eff_checked,
            "effects_satisfied": eff_ok,
            "effects_missing": eff_bad,
            "effects_unknown": eff_unk,
            "producer_not_executed_count": by_type.get(GAP_PRODUCER_NOT_EXECUTED, 0),
            "unestablished_state_count": by_type.get(GAP_UNESTABLISHED_REQUIRED_STATE, 0),
            "domain_behaviors_known": domain_n,
            "tree_behaviors": len(tree_ids),
            "executed_behaviors": len(executed_ids),
            "off_tree_producer_candidates": off_tree,
            "grounded_producer_candidates": grounded_n,
            "ambiguous_producer_candidates": ambiguous_n,
            "effect_commit_known": known_policy,
            "effect_commit_unknown": sum(1 for p in policies if not p or p == "UNKNOWN"),
            "confirmed_effect_checks": confirmed_effect,
            "insufficient_effect_checks": insufficient_effect,
        }
        coverage = {
            "analyzable_behaviors": analyzable,
            "unanalyzable_behaviors": unanalyzable,
            "analyzable_count": len(analyzable),
            "unanalyzable_count": len(unanalyzable),
            "coverage_percent": coverage_pct,
            "contract_coverage": coverage_pct,
        }
        return CausalGapAnalysis(
            analysis_available=True,
            gaps=gaps,
            metrics=metrics,
            coverage=coverage,
            structural_unknown=structural,
            consumed_by_hp=False,
            domain_catalogue_available=self.domain_catalogue is not None,
            populations={
                "DOMAIN_BEHAVIORS": sorted(
                    [e.behavior_id for e in self.domain_catalogue.iter_behaviors()]
                    if self.domain_catalogue is not None
                    else []
                ),
                "TREE_BEHAVIORS": sorted(tree_ids),
                "EXECUTED_BEHAVIORS": sorted(executed_ids),
                "tree_schema_ids": sorted(tree_schema),
                "executed_schema_ids": sorted(executed_schema),
            },
            producer_candidates=candidate_rows,
            effect_commit_evidence=commit_rows,
            qualification_metrics=self._aggregate_qualification(qualification_rows),
        )

    def _observe(self, key: str, tick: int) -> Tuple[bool, Any]:
        if self.view.exists(key, tick):
            return True, self.view.value(key, tick)
        if self.absent_state_means == ABSENT_MEANS_FALSE:
            return True, False
        return False, None

    def _before_tick(self, tick: int, ticks: Sequence[int]) -> int:
        prior = [t for t in ticks if t < tick]
        return prior[-1] if prior else tick

    def _after_tick(self, tick: int, ticks: Sequence[int]) -> Optional[int]:
        later = [t for t in ticks if t > tick]
        if later:
            return later[0]
        return tick

    def _execution_map(self) -> Dict[str, List[Tuple[int, str]]]:
        events: Dict[str, List[Tuple[int, str]]] = defaultdict(list)
        for rec in self.tick_records:
            for ev in rec.node_events:
                events[ev.node_name].append((int(rec.tick), ev.status))
        return dict(events)

    def _role(self, key: str) -> str:
        return self.variable_types.get(key, VARIABLE_UNKNOWN)

    def _semantic_role(self, consumer: Optional[str], pred: Optional[StatePredicate]) -> str:
        if pred is not None:
            meta = pred.metadata or {}
            role = meta.get("semantic_role")
            if role:
                return str(role)
        if consumer:
            contract = next((c for c in self._tree_contracts if c.behavior_id == consumer), None)
            if contract is not None:
                role = (contract.metadata or {}).get("semantic_role")
                if role:
                    return str(role)
        return ROLE_UNKNOWN_SEMANTIC

    def _annotate_semantic_roles(self, gaps: List[CausalGap]) -> None:
        for gap in gaps:
            if gap.semantic_role:
                continue
            gap.semantic_role = self._semantic_role(gap.consumer_behavior, gap.state_predicate)

    def _requirement_gap(
        self,
        gap_type: str,
        consumer: str,
        pred: StatePredicate,
        tick: int,
        available: bool,
        value: Any,
        status: str,
        confidence: float,
    ) -> CausalGap:
        contract = next((c for c in self._tree_contracts if c.behavior_id == consumer), None)
        return CausalGap(
            gap_id=f"{gap_type}:{consumer}:{pred.key}:{tick}",
            gap_type=gap_type,
            consumer_behavior=consumer,
            state_predicate=pred,
            expected=expected_from_predicate(pred),
            observed=value if available else None,
            observed_available=available,
            tick=tick,
            confidence=confidence,
            status=status,
            state_role=self._role(pred.key),
            semantic_role=self._semantic_role(consumer, pred),
            evidence={
                "requirement_source": None if contract is None else contract.source,
                "observed_state_source": "TickRecord.blackboard_state",
                "producer_source": "BehaviorContractProvider",
                "temporal_resolution": TEMPORAL_TICK_LEVEL,
                "state_tick": self._before_tick(tick, self.view.ticks() or [tick]),
                "execution_tick": tick,
            },
        )

    def _effect_gap(
        self,
        producer: str,
        effect: StateEffect,
        tick: int,
        available: bool,
        value: Any,
        status: str,
        confidence: float,
        reason: str,
        commit_evidence: Optional[Dict[str, Any]] = None,
    ) -> CausalGap:
        contract = next((c for c in self._tree_contracts if c.behavior_id == producer), None)
        expected_value = False if effect.polarity == "DELETE" else effect.value
        evidence = {
            "requirement_source": None if contract is None else contract.source,
            "observed_state_source": "TickRecord.blackboard_state",
            "producer_source": "BehaviorContractProvider",
            "temporal_resolution": TEMPORAL_TICK_LEVEL,
            "effect_timing": reason,
            "effect_commit_policy": None if contract is None else contract.effect_commit_policy,
        }
        if commit_evidence:
            evidence["effect_commit_evidence"] = commit_evidence
        expected_pred = StatePredicate(key=effect.key, value=expected_value)
        entry = self._entry_for(producer)
        if entry is None and contract is not None:
            entry = CatalogueEntry(
                behavior_id=contract.behavior_id,
                contract=contract,
                metadata=dict(contract.metadata or {}),
            )
        if entry is not None:
            qualified = self._qualifier.qualify_entry(
                entry,
                expected_pred,
                observe=self._observe_at(tick),
                in_current_tree=True,
                executed_in_trace=True,
                in_domain_catalogue=self.domain_catalogue is not None,
            )
            evidence["qualified_producer"] = qualified.to_dict()
            evidence["note"] = evidence.get("note") or "effect_gap_producer_association"
        return CausalGap(
            gap_id=f"{GAP_EXPECTED_EFFECT_MISSING}:{producer}:{effect.key}:{tick}",
            gap_type=GAP_EXPECTED_EFFECT_MISSING,
            producer_behavior=producer,
            state_predicate=StatePredicate(key=effect.key, value=expected_value),
            expected={"polarity": effect.polarity, "value": effect.value},
            observed=value if available else None,
            observed_available=available,
            tick=tick,
            confidence=confidence,
            status=status,
            state_role=self._role(effect.key),
            evidence=evidence,
        )

    def _follow_unsatisfied(
        self,
        gaps: List[CausalGap],
        consumer: str,
        pred: StatePredicate,
        tick: int,
        exec_map: Mapping[str, Sequence[Tuple[int, str]]],
        tree_ids: set,
        qualification_rows: List[Dict[str, Any]],
    ) -> None:
        role = self._role(pred.key)
        if role == VARIABLE_ENVIRONMENTAL:
            return
        tree_schema = schema_ids_from_contracts(self._tree_contracts)
        executed_ids = {name for name, times in exec_map.items() if times}
        executed_schema = schema_ids_from_contracts(
            [c for c in self._tree_contracts if c.behavior_id in executed_ids]
        )
        structured: List[Dict[str, Any]] = []
        if self.domain_catalogue is not None:
            structured = [
                c.to_dict()
                for c in annotate_membership(
                    self.domain_catalogue.find_producers(pred),
                    tree_behavior_ids=tree_ids,
                    tree_schema_ids=tree_schema,
                    executed_behavior_ids=executed_ids,
                    executed_schema_ids=executed_schema,
                )
            ]
        tree_name_candidates = [c for c in self.producers.get_producers(pred) if c in tree_ids]
        if not structured:
            for name in self.producers.get_producers(pred):
                in_tree = name in tree_ids
                executed = bool(exec_map.get(name))
                structured.append(
                    {
                        "behavior": name,
                        "schema_id": name,
                        "contract_source": "BehaviorContractProvider",
                        "in_domain_catalogue": False,
                        "in_current_tree": in_tree,
                        "executed_in_trace": executed,
                        "parameter_grounding_status": "GROUNDED",
                        "parameter_binding": {},
                        "unbound_parameters": [],
                        "populations": ["TREE_BEHAVIORS"] if in_tree else [],
                    }
                )
        names = [row["behavior"] for row in structured]
        tree_candidates = [
            row["behavior"] for row in structured if row.get("in_current_tree")
        ] or tree_name_candidates
        executed_before = []
        not_executed = []
        for name in tree_candidates:
            times = exec_map.get(name) or []
            if not times:
                for contract in self._tree_contracts:
                    schema = (contract.metadata or {}).get("schema_id") or (
                        contract.metadata or {}
                    ).get("predicate")
                    if schema == name or contract.behavior_id == name:
                        times = exec_map.get(contract.behavior_id) or times
            if any(t < tick for t, _st in times):
                executed_before.append(name)
            else:
                not_executed.append(name)
        off_tree = [row["behavior"] for row in structured if not row.get("in_current_tree")]
        qualified = self._qualify_structured(pred, tick, structured, tree_ids, exec_map)
        qualification_rows.extend(qualified)
        retained = [q for q in qualified if q.get("qualification") not in HARD_REJECT]
        rejected = [q for q in qualified if q.get("qualification") in HARD_REJECT]
        if not names:
            gaps.append(
                CausalGap(
                    gap_id=f"{GAP_UNESTABLISHED_REQUIRED_STATE}:{consumer}:{pred.key}:{tick}",
                    gap_type=GAP_UNESTABLISHED_REQUIRED_STATE,
                    consumer_behavior=consumer,
                    state_predicate=pred,
                    expected=expected_from_predicate(pred),
                    producer_candidates=[],
                    tick=tick,
                    confidence=0.7,
                    status=STATUS_MODEL_SUPPORTED,
                    state_role=role,
                    evidence={
                        "producer_knowledge": PRODUCER_KNOWLEDGE_INCOMPLETE,
                        "observed_state_source": "TickRecord.blackboard_state",
                        "producer_source": "BehaviorContractProvider",
                        "temporal_resolution": TEMPORAL_TICK_LEVEL,
                        "note": "no_declared_producer_in_catalogue",
                        "producer_candidate_records": [],
                        "qualified_domain_producers": [],
                        "rejected_producers": [],
                    },
                )
            )
            return
        if not executed_before:
            gaps.append(
                CausalGap(
                    gap_id=f"{GAP_UNESTABLISHED_REQUIRED_STATE}:{consumer}:{pred.key}:{tick}",
                    gap_type=GAP_UNESTABLISHED_REQUIRED_STATE,
                    consumer_behavior=consumer,
                    state_predicate=pred,
                    expected=expected_from_predicate(pred),
                    producer_candidates=list(names),
                    tick=tick,
                    confidence=0.75,
                    status=STATUS_MODEL_SUPPORTED,
                    state_role=role,
                    evidence={
                        "producer_knowledge": PRODUCER_KNOWLEDGE_CATALOGUE,
                        "observed_state_source": "TickRecord.blackboard_state",
                        "producer_source": "DomainBehaviorCatalogue"
                        if self.domain_catalogue is not None
                        else "BehaviorContractProvider",
                        "temporal_resolution": TEMPORAL_TICK_LEVEL,
                        "in_tree_candidates": tree_candidates,
                        "off_tree_candidates": off_tree,
                        "off_tree_producer_candidate": off_tree[0] if off_tree else None,
                        "producer_candidate_records": structured,
                        "qualified_domain_producers": retained,
                        "rejected_producers": rejected,
                        "note": "not_MISSING_BEHAVIOR",
                    },
                )
            )
            for name in not_executed:
                gaps.append(
                    CausalGap(
                        gap_id=f"{GAP_PRODUCER_NOT_EXECUTED}:{consumer}:{name}:{pred.key}:{tick}",
                        gap_type=GAP_PRODUCER_NOT_EXECUTED,
                        consumer_behavior=consumer,
                        producer_behavior=name,
                        state_predicate=pred,
                        expected=expected_from_predicate(pred),
                        producer_candidates=[name],
                        tick=tick,
                        confidence=0.8,
                        status=STATUS_MODEL_SUPPORTED,
                        state_role=role,
                        evidence={
                            "producer_knowledge": PRODUCER_KNOWLEDGE_CATALOGUE,
                            "observed_state_source": "TickRecord.blackboard_state",
                            "producer_source": "BehaviorContractProvider",
                            "temporal_resolution": TEMPORAL_TICK_LEVEL,
                            "note": "producer_in_tree_never_executed_before_consumer",
                        },
                    )
                )
            return
        for name in executed_before:
            mismatch = self._grounding_mismatch(name, pred, qualified)
            if mismatch:
                gaps.append(
                    CausalGap(
                        gap_id=f"{GAP_PRODUCER_GROUNDING_MISMATCH}:{consumer}:{name}:{pred.key}:{tick}",
                        gap_type=GAP_PRODUCER_GROUNDING_MISMATCH,
                        consumer_behavior=consumer,
                        producer_behavior=name,
                        state_predicate=pred,
                        expected=expected_from_predicate(pred),
                        producer_candidates=[name],
                        tick=tick,
                        confidence=0.7,
                        status=STATUS_MODEL_SUPPORTED,
                        state_role=role,
                        evidence={
                            "note": "not_WRONG_PARAMETER_actual_cause",
                            "mismatch": mismatch,
                            "actual_cause": "UNTESTED",
                            "producer_candidate_records": structured,
                            "qualified_domain_producers": retained,
                            "rejected_producers": rejected,
                        },
                    )
                )
            gaps.append(
                CausalGap(
                    gap_id=f"{GAP_PRODUCER_EXECUTED_NO_EFFECT}:{consumer}:{name}:{pred.key}:{tick}",
                    gap_type=GAP_PRODUCER_EXECUTED_NO_EFFECT,
                    consumer_behavior=consumer,
                    producer_behavior=name,
                    state_predicate=pred,
                    expected=expected_from_predicate(pred),
                    producer_candidates=[name],
                    tick=tick,
                    confidence=0.8,
                    status=STATUS_MODEL_SUPPORTED,
                    state_role=role,
                    evidence={
                        "producer_knowledge": PRODUCER_KNOWLEDGE_CATALOGUE,
                        "observed_state_source": "TickRecord.blackboard_state",
                        "producer_source": "BehaviorContractProvider",
                        "temporal_resolution": TEMPORAL_TICK_LEVEL,
                        "note": "consumer_view_of_executed_producer",
                        "producer_candidate_records": structured,
                        "qualified_domain_producers": retained,
                        "rejected_producers": rejected,
                    },
                )
            )

    def _earliest_effect_hold_tick(
        self,
        effect: StateEffect,
        start_tick: int,
        end_tick: int,
        ticks: Sequence[int],
    ) -> Optional[int]:
        """Return earliest tick in [start_tick, end_tick] where ``effect`` holds."""
        lo = min(int(start_tick), int(end_tick))
        hi = max(int(start_tick), int(end_tick))
        for tick in ticks:
            if tick < lo or tick > hi:
                continue
            available, value = self._observe(effect.key, tick)
            if effect_holds_after(effect, available, value) is True:
                return int(tick)
        return None

    def _predicate_true_at(self, key: str, tick: int) -> bool:
        available, value = self._observe(key, tick)
        return available and value is True

    def _predicate_false_or_absent(self, key: str, tick: int) -> bool:
        available, value = self._observe(key, tick)
        if not available:
            return True
        return value is False or value is None

    def _commits_in_loss_window(
        self,
        behavior_id: str,
        last_true: int,
        first_false: int,
    ) -> List[Any]:
        """Commits for behavior whose tick lies in (last_true, first_false].

        Important: do not use the run-global last commit — multi-episode
        behaviors (retries) would otherwise attribute a late commit to an
        early loss window, or hide an in-window commit behind a later one.
        """
        return [
            c
            for c in self._commits
            if c.behavior_id == behavior_id
            and c.commit_observed
            and int(last_true) < int(c.tick) <= int(first_false)
        ]

    def _committed_delete_explanation(
        self,
        key: str,
        last_true: int,
        first_false: int,
        exec_map: Mapping[str, Sequence[Tuple[int, str]]],
    ) -> Optional[Dict[str, Any]]:
        """Return explaining DELETE commit in (last_true, first_false], else None."""
        for contract in self._tree_contracts:
            deletes = [
                e
                for e in contract.provides
                if e.polarity == EFFECT_DELETE and e.key == key
            ]
            if not deletes:
                continue
            events = exec_map.get(contract.behavior_id) or []
            if not events:
                continue
            # Prefer window-local explicit commits (preserves effect-commit policy
            # semantics without rewriting evaluate_commit globals).
            window_commits = self._commits_in_loss_window(
                contract.behavior_id, last_true, first_false
            )
            if window_commits:
                evidence = evaluate_commit(
                    behavior_id=contract.behavior_id,
                    policy=contract.effect_commit_policy,
                    events=[
                        (t, st)
                        for t, st in events
                        if int(t) <= int(first_false)
                    ],
                    commits=window_commits,
                )
                commit_tick = int(window_commits[-1].tick)
                return {
                    "behavior": contract.behavior_id,
                    "commit_tick": commit_tick,
                    "effect_commit_evidence": evidence.to_dict(),
                    "policy": contract.effect_commit_policy,
                }
            # Policy-derived commit (e.g. ON_SUCCESS) scoped to ticks ≤ first_false
            # so later episodes do not steal the evidence.
            scoped_events = [
                (t, st) for t, st in events if int(t) <= int(first_false)
            ]
            scoped_commits = [
                c
                for c in self._commits
                if c.behavior_id == contract.behavior_id
                and int(c.tick) <= int(first_false)
            ]
            evidence = evaluate_commit(
                behavior_id=contract.behavior_id,
                policy=contract.effect_commit_policy,
                events=scoped_events,
                commits=scoped_commits,
            )
            if not (evidence.checkable and evidence.commit_observed):
                continue
            commit_tick = (
                evidence.commit_tick
                if evidence.commit_tick is not None
                else scoped_events[-1][0]
            )
            if int(last_true) < int(commit_tick) <= int(first_false):
                return {
                    "behavior": contract.behavior_id,
                    "commit_tick": int(commit_tick),
                    "effect_commit_evidence": evidence.to_dict(),
                    "policy": contract.effect_commit_policy,
                }
        return None

    def _uncommitted_delete_candidates(
        self,
        key: str,
        last_true: int,
        first_false: int,
        exec_map: Mapping[str, Sequence[Tuple[int, str]]],
    ) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for contract in self._tree_contracts:
            deletes = [
                e
                for e in contract.provides
                if e.polarity == EFFECT_DELETE and e.key == key
            ]
            if not deletes:
                continue
            events = exec_map.get(contract.behavior_id) or []
            if not events:
                continue
            if self._commits_in_loss_window(
                contract.behavior_id, last_true, first_false
            ):
                continue
            scoped_events = [
                (t, st) for t, st in events if int(t) <= int(first_false)
            ]
            scoped_commits = [
                c
                for c in self._commits
                if c.behavior_id == contract.behavior_id
                and int(c.tick) <= int(first_false)
            ]
            evidence = evaluate_commit(
                behavior_id=contract.behavior_id,
                policy=contract.effect_commit_policy,
                events=scoped_events,
                commits=scoped_commits,
            )
            # Candidate if executed in the loss window but commit not confirmed.
            window_events = [
                (t, st)
                for t, st in events
                if int(last_true) < int(t) <= int(first_false)
            ]
            if not window_events and not (
                evidence.commit_tick is not None
                and int(last_true) < int(evidence.commit_tick) <= int(first_false)
            ):
                continue
            if evidence.checkable and evidence.commit_observed:
                continue
            rows.append(
                {
                    "behavior": contract.behavior_id,
                    "commit_checkable": evidence.checkable,
                    "commit_observed": evidence.commit_observed,
                    "reason": evidence.reason,
                    "limitation": "candidate_delete_source_not_confirmed_committed",
                }
            )
        return rows

    def _committed_add_establishment(
        self,
        key: str,
        true_tick: int,
        exec_map: Mapping[str, Sequence[Tuple[int, str]]],
    ) -> Optional[Dict[str, Any]]:
        for contract in self._tree_contracts:
            adds = [
                e for e in contract.provides if e.polarity == EFFECT_ADD and e.key == key
            ]
            if not adds:
                continue
            events = exec_map.get(contract.behavior_id) or []
            if not events:
                continue
            evidence = evaluate_commit(
                behavior_id=contract.behavior_id,
                policy=contract.effect_commit_policy,
                events=events,
                commits=self._commits,
            )
            if not (evidence.checkable and evidence.commit_observed):
                continue
            commit_tick = (
                evidence.commit_tick if evidence.commit_tick is not None else events[-1][0]
            )
            if int(commit_tick) <= int(true_tick):
                available, value = self._observe(key, true_tick)
                if effect_holds_after(adds[0], available, value) is True:
                    return {
                        "behavior": contract.behavior_id,
                        "commit_tick": int(commit_tick),
                        "effect_commit_evidence": evidence.to_dict(),
                    }
        return None

    def _relevant_loss_keys(self, gaps: Sequence[CausalGap]) -> Dict[str, List[str]]:
        """Map predicate key → consumer names from local fault-grade gap context."""
        relevant: Dict[str, List[str]] = defaultdict(list)
        # Local tree consumers: required keys only (not global BB scan).
        for contract in self._tree_contracts:
            for pred in contract.requires:
                if contract.behavior_id not in relevant[pred.key]:
                    relevant[pred.key].append(contract.behavior_id)
        for gap in gaps:
            if gap.gap_type not in {
                GAP_UNSATISFIED_REQUIREMENT,
                GAP_UNESTABLISHED_REQUIRED_STATE,
                GAP_EXPECTED_EFFECT_MISSING,
            }:
                continue
            pred = gap.state_predicate
            if pred is None or not pred.key:
                continue
            consumer = gap.consumer_behavior or gap.producer_behavior
            if consumer and consumer not in relevant[pred.key]:
                relevant[pred.key].append(consumer)
            elif pred.key not in relevant:
                relevant[pred.key] = []
        # ADD keys that were observed true (establishment candidates) when a
        # tree consumer requires them — already covered by requires seed above.
        # Also seed ADD provides that appear true then false even if only the
        # producer is in-tree (consumer may be same sequence sibling).
        for contract in self._tree_contracts:
            for effect in contract.provides:
                if effect.polarity != EFFECT_ADD:
                    continue
                if any(self._predicate_true_at(effect.key, t) for t in self.view.ticks()):
                    if contract.behavior_id not in relevant[effect.key]:
                        relevant[effect.key].append(contract.behavior_id)
        return dict(relevant)

    def _nearest_consumer_for_loss(
        self,
        key: str,
        first_false: int,
        seed_consumers: Sequence[str],
    ) -> Optional[str]:
        # Prefer seeded consumers that require key at/after loss.
        for name in seed_consumers:
            contract = next((c for c in self._tree_contracts if c.behavior_id == name), None)
            if contract is None:
                continue
            if any(r.key == key for r in contract.requires):
                return name
        for contract in self._tree_contracts:
            if not any(r.key == key for r in contract.requires):
                continue
            # Consumer observed at/after loss tick.
            for rec in self.tick_records:
                if int(rec.tick) < int(first_false):
                    continue
                for ev in rec.node_events:
                    if ev.node_name == contract.behavior_id:
                        return contract.behavior_id
        return seed_consumers[0] if seed_consumers else None

    def _established_required_state_losses(
        self,
        gaps: Sequence[CausalGap],
        exec_map: Mapping[str, Sequence[Tuple[int, str]]],
        ticks: Sequence[int],
    ) -> List[CausalGap]:
        """Fault-grade gaps: established/observed-true q later unexplained false."""
        if len(ticks) < 2:
            return []
        relevant = self._relevant_loss_keys(gaps)
        out: List[CausalGap] = []
        seen: set = set()
        for key, seed_consumers in relevant.items():
            # Walk adjacent ticks; emit one gap per loss interval (deduped).
            last_true: Optional[int] = None
            for t1, t2 in zip(ticks, ticks[1:]):
                if self._predicate_true_at(key, t1):
                    last_true = int(t1)
                if last_true is None:
                    continue
                if not self._predicate_false_or_absent(key, t2):
                    continue
                first_false = int(t2)
                consumer = self._nearest_consumer_for_loss(key, first_false, seed_consumers)
                has_req_gap = any(
                    g.state_predicate is not None
                    and g.state_predicate.key == key
                    and g.gap_type
                    in {GAP_UNSATISFIED_REQUIREMENT, GAP_UNESTABLISHED_REQUIRED_STATE}
                    for g in gaps
                )
                # Bound OBSERVED losses to the nearest interval before a local
                # requirement-gap tick (avoid every historical true→false).
                req_gap_ticks = sorted(
                    {
                        int(g.tick)
                        for g in gaps
                        if g.state_predicate is not None
                        and g.state_predicate.key == key
                        and g.gap_type
                        in {
                            GAP_UNSATISFIED_REQUIREMENT,
                            GAP_UNESTABLISHED_REQUIRED_STATE,
                        }
                        and g.tick is not None
                    }
                )
                establishment = self._committed_add_establishment(key, last_true, exec_map)
                if establishment is not None:
                    prior_source = PRIOR_SOURCE_COMMITTED_EFFECT
                    prior_behavior = establishment.get("behavior")
                else:
                    prior_source = PRIOR_SOURCE_OBSERVED
                    prior_behavior = None

                # Relevance (conservative):
                # - COMMITTED establishment + some tree consumer requires q, OR
                # - OBSERVED prior only when a fault-grade requirement gap exists.
                seeded_as_requirement = any(
                    any(r.key == key for r in c.requires) for c in self._tree_contracts
                )
                if prior_source == PRIOR_SOURCE_COMMITTED_EFFECT:
                    if not seeded_as_requirement and not has_req_gap:
                        last_true = None
                        continue
                else:
                    if not has_req_gap:
                        last_true = None
                        continue
                    # Nearest loss before the latest justifying requirement gap.
                    anchor = req_gap_ticks[-1] if req_gap_ticks else None
                    if anchor is None or first_false > anchor:
                        last_true = None
                        continue
                    # Skip older intervals if a later true observation still
                    # precedes the anchor (keep only the nearest loss).
                    later_true_before_anchor = any(
                        self._predicate_true_at(key, t)
                        and int(t) > last_true
                        and int(t) < int(anchor)
                        for t in ticks
                    )
                    if later_true_before_anchor:
                        last_true = None
                        continue

                if consumer is None and seeded_as_requirement:
                    for c in self._tree_contracts:
                        if any(r.key == key for r in c.requires):
                            consumer = c.behavior_id
                            break

                explained = self._committed_delete_explanation(
                    key, last_true, first_false, exec_map
                )
                if explained is not None:
                    last_true = None
                    continue

                dedupe_key = (key, last_true, first_false, consumer or "")
                if dedupe_key in seen:
                    last_true = None
                    continue
                seen.add(dedupe_key)

                candidates = self._uncommitted_delete_candidates(
                    key, last_true, first_false, exec_map
                )
                out.append(
                    CausalGap(
                        gap_id=(
                            f"{GAP_ESTABLISHED_STATE_LOST}:{key}:"
                            f"{last_true}->{first_false}"
                        ),
                        gap_type=GAP_ESTABLISHED_STATE_LOST,
                        consumer_behavior=consumer,
                        producer_behavior=prior_behavior,
                        state_predicate=StatePredicate(key=key, value=True),
                        expected=True,
                        observed=False,
                        observed_available=self.view.exists(key, first_false),
                        tick=first_false,
                        confidence=0.8,
                        status=STATUS_CONFIRMED_OBSERVATION,
                        state_role=self._role(key),
                        evidence={
                            "treat_as_fault": True,
                            "last_true_tick": last_true,
                            "first_false_tick": first_false,
                            "loss_interval": [last_true, first_false],
                            "prior_source": prior_source,
                            "establishment_behavior": prior_behavior,
                            "establishment_evidence": establishment,
                            "transition_explained": False,
                            "explaining_behavior": None,
                            "candidate_delete_sources": candidates,
                            "transition_source": "UNKNOWN",
                            "observed_state_source": "TickRecord.blackboard_state",
                            "temporal_resolution": TEMPORAL_TICK_LEVEL,
                            "note": "established_or_observed_true_then_unexplained_false",
                        },
                    )
                )
                last_true = None
        return out

    def _unexplained_changes(
        self,
        exec_map: Mapping[str, Sequence[Tuple[int, str]]],
        ticks: Sequence[int],
    ) -> List[CausalGap]:
        if len(ticks) < 2:
            return []
        explained_writers = {
            c.behavior_id: {e.key for e in c.provides} for c in self._tree_contracts
        }
        out: List[CausalGap] = []
        for t1, t2 in zip(ticks, ticks[1:]):
            snap1 = self.view.snapshot(t1)
            snap2 = self.view.snapshot(t2)
            keys = set(snap1) | set(snap2)
            success_at_t2 = {
                name
                for name, evs in exec_map.items()
                if any(t == t2 and st == "SUCCESS" for t, st in evs)
            }
            for key in keys:
                if not self.view.changed(key, t1, t2):
                    continue
                accounted = False
                for name in success_at_t2:
                    if key in explained_writers.get(name, set()):
                        accounted = True
                        break
                if self.view.writers_at(self.tick_records, key, t2):
                    accounted = True
                if accounted:
                    continue
                out.append(
                    CausalGap(
                        gap_id=f"{GAP_UNEXPLAINED_STATE_CHANGE}:{key}:{t2}",
                        gap_type=GAP_UNEXPLAINED_STATE_CHANGE,
                        state_predicate=StatePredicate(key=key, value=snap2.get(key)),
                        observed=snap2.get(key) if key in snap2 else None,
                        observed_available=key in snap2,
                        tick=t2,
                        confidence=0.25,
                        status=STATUS_AMBIGUOUS,
                        state_role=self._role(key),
                        evidence={
                            "note": "not_a_fault_incomplete_coverage_or_environment",
                            "treat_as_fault": False,
                            "observed_state_source": "TickRecord.blackboard_state",
                            "temporal_resolution": TEMPORAL_TICK_LEVEL,
                            "from_tick": t1,
                        },
                    )
                )
        return out

    def _link_consumer_producer_effect_gaps(self, gaps: List[CausalGap]) -> None:
        effect_by = {
            (g.producer_behavior, None if g.state_predicate is None else g.state_predicate.key): g
            for g in gaps
            if g.gap_type == GAP_EXPECTED_EFFECT_MISSING
        }
        for gap in gaps:
            if gap.gap_type != GAP_PRODUCER_EXECUTED_NO_EFFECT:
                continue
            key = None if gap.state_predicate is None else gap.state_predicate.key
            linked = effect_by.get((gap.producer_behavior, key))
            if linked is None:
                continue
            if linked.gap_id not in gap.linked_gap_ids:
                gap.linked_gap_ids.append(linked.gap_id)
            if gap.gap_id not in linked.linked_gap_ids:
                linked.linked_gap_ids.append(gap.gap_id)

    def _structural_unknown(self, gaps: List[CausalGap]) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for result in self.causality_results:
            tax = getattr(result, "intervention_taxonomy", None)
            if tax != TAXONOMY_COUNTERFACTUAL_UNKNOWN:
                continue
            name = result.node_name
            related = [
                g.gap_id
                for g in gaps
                if g.consumer_behavior == name or g.producer_behavior == name
            ]
            for gap in gaps:
                if gap.consumer_behavior == name or gap.producer_behavior == name:
                    gap.evidence["structural_unknown_candidate"] = name
            rows.append(
                {
                    "structural_unknown_candidate": name,
                    "related_gaps": related,
                    "counterfactual_outcome": getattr(result, "counterfactual_outcome", None),
                }
            )
        return rows

    def _observe_at(self, tick: int) -> Any:
        def _fn(key: str) -> Tuple[bool, Any]:
            return self._observe(key, tick)

        return _fn

    def _qualify_structured(
        self,
        pred: StatePredicate,
        tick: int,
        structured: Sequence[Mapping[str, Any]],
        tree_ids: set,
        exec_map: Mapping[str, Sequence[Tuple[int, str]]],
    ) -> List[Dict[str, Any]]:
        before = self._before_tick(tick, self.view.ticks() or [tick])
        observe = self._observe_at(before)
        out: List[Dict[str, Any]] = []
        for row in structured:
            entry = self._entry_for(str(row.get("schema_id") or row.get("behavior")))
            if entry is None:
                continue
            cand = self._qualifier.qualify_entry(
                entry,
                pred,
                observe=observe,
                in_current_tree=bool(row.get("in_current_tree")),
                executed_in_trace=bool(row.get("executed_in_trace")),
                in_domain_catalogue=bool(row.get("in_domain_catalogue", True)),
            )
            payload = cand.to_dict()
            payload["raw_grounding_status"] = row.get("parameter_grounding_status")
            out.append(payload)
        return out

    def _entry_for(self, schema_id: str) -> Optional[CatalogueEntry]:
        if self.domain_catalogue is not None:
            found = self.domain_catalogue.get_behavior(schema_id)
            if found is not None:
                return found
        for contract in self._catalogue:
            meta = contract.metadata or {}
            if contract.behavior_id == schema_id or meta.get("schema_id") == schema_id or meta.get("predicate") == schema_id:
                names = list(contract.parameters or [])
                return CatalogueEntry(
                    behavior_id=str(meta.get("schema_id") or meta.get("predicate") or contract.behavior_id),
                    contract=contract,
                    parameter_schema=names,
                    parameters=[BehaviorParameter(name=n) for n in names],
                    metadata=dict(meta),
                    source=contract.source,
                )
        return None

    def _grounding_mismatch(
        self,
        producer_name: str,
        pred: StatePredicate,
        qualified: Sequence[Mapping[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        executed_params: Dict[str, Any] = {}
        schema = producer_name
        for contract in self._tree_contracts:
            meta = contract.metadata or {}
            sid = str(meta.get("schema_id") or meta.get("predicate") or contract.behavior_id)
            if contract.behavior_id == producer_name or sid == producer_name:
                executed_params = dict(contract.parameters or {})
                schema = sid
                break
        binding: Dict[str, str] = {}
        for row in qualified:
            if row.get("behavior_schema") in {producer_name, schema} and row.get("qualification") not in HARD_REJECT:
                binding = dict(row.get("binding") or {})
                schema = str(row.get("behavior_schema") or schema)
                break
        if not binding:
            return None
        return executed_grounding_mismatch(
            schema_id=schema,
            required=pred,
            executed_parameters=executed_params,
            qualified_binding=binding,
        )

    def _aggregate_qualification(self, rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
        if not rows:
            return {
                "raw_domain_producer_count": 0,
                "qualified_producer_count": 0,
                "hard_rejected_count": 0,
                "reduction": None,
            }
        class _Row:
            def __init__(self, data: Mapping[str, Any]) -> None:
                self.qualification = data.get("qualification")
                self.grounding_status = data.get("grounding_status")
                self.type_status = data.get("type_status")
                self.role_status = data.get("role_status")
                self.feasibility_status = data.get("feasibility_status")

        return qualification_metrics([_Row(r) for r in rows])  # type: ignore[arg-type]

