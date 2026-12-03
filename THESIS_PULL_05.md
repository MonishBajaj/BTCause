# THESIS_PULL_05 — ICRA Section IV method specification (read-only)

Generated 2026-10-19. Read-only extraction. No model calls, no code changes, no reruns, no new flags.

Machine-readable companion with long listings: `THESIS_PULL_05.json`.

Configuration (unless a part says otherwise): the flag set that produced `closed_loop_120_run/diagnosis/`.
- Overlay: `v13+H4+B2_REMEDY+J1+K1+L1+L3+I2+M2+L3S+CE+P2+P2S+Q1+R1+Q1R+A9C+S1+S2+S3+T1+T1H+H2T+U1+L4+U2+W1+X1A+X1C+X2+X2A (H5 off, I1 off, L2 off)`
- Provenance: `coral_pipeline/btrace_outputs/closed_loop_120_run/RUN_PROVENANCE.json` · sha256 `e52c7c4e95d4e59a72227f952185f3cf30b1e9f51fac7bb13576b7e053596210` · unit: 1 provenance · **transcribed**
- Run index: `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/RUN_INDEX.json` · sha256 `f610203274611730c6900e728c92ff9bcf667a6f16c91dd0e7b43c545b9cc4ee` · unit: 138 scenarios · **transcribed**
- Env flags: 54 keys (full dict in JSON `configuration.env_flags_from_provenance`)

---

## 0. Gate — closed_loop_120 combined_hash

**Status: PASS. Extraction proceeded.**

| check | result |
| --- | --- |
| manifest | `coral_pipeline/btrace_outputs/closed_loop_120/FREEZE_MANIFEST.json` |
| manifest sha256 | `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` |
| benchmark_id | `closed_loop_120` |
| n_scenarios | 138 |
| per-scenario mismatches | 0 |
| recorded combined_hash | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| recomputed combined_hash | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| **match** | **True** |

Recipe: sha256_obj = sha256(json.dumps(obj, sort_keys=True).encode()); per-scenario = sha256_obj({file: sha256_obj(json) for file in hashed_files}); combined = sha256_obj(per_scenario_map)

---

# Part A — Pipeline map

## A1. Diagnosis stages (execution order)

Orchestration: `run_v13.py` → `run_btrace_on_kios_trace` → `ProvenanceBTRACERunner.run` → `export_btrace_step_artifacts`.

| stage | module | entry | output | ran? |
| --- | --- | --- | --- | --- |
| 0 | `coral_pipeline/btrace/integrations/generic_runtime_pipeline.py` | `export_btrace_step_artifacts (metadata assembly)` | `step0_metadata.json` | yes |
| 1 | `coral_pipeline/btrace_outputs/v13_benchmark_120/corpus.py + export` | `KIOS capture → export_btrace_step_artifacts` | `step1_tick_capture.json` | yes |
| 2 | `coral_pipeline/btrace/step2_temporal_analysis/temporal_analyzer.py` | `TemporalAnalyzer.analyze_patterns / detect_changepoints` | `step2_temporal_analysis.json` | yes |
| 3 | `coral_pipeline/btrace/step3_causal_graph/graph_builder.py` | `CausalGraphBuilder.build` | `step3_causal_graph.json` | yes |
| 4 | `coral_pipeline/btrace/step4_causality_testing/halpern_pearl.py` | `HalpernPearlTester.test_all_candidates` | `step4_causality_testing.json` | yes |
| 5 | `coral_pipeline/btrace/step5_explanation/explainer.py` | `Explainer.explain_mission (+ optional LLMReportWriter)` | `step5_explanation.json, step5_llm_report.md` | yes |
| 6 | `coral_pipeline/btrace/step6_merit/scorer.py` | `MERITScorer.score` | `step6_merit.json` | yes |
| 7 | `coral_pipeline/btrace/step7_visualizer/replay_builder.py` | `build_replay_payload` | `step7_replay.json, step7_replay.html` | **no** |
| 8 | `coral_pipeline/btrace/shared/semantic_capabilities.py + behavior_contract.py` | `detect_semantic_capabilities / collect_contracts` | `step8_semantics.json` | yes |
| 9 | `coral_pipeline/btrace/shared/causal_gap_analyzer.py` | `CausalGapAnalyzer.analyze` | `step9_causal_gaps.json` | yes |
| 9b | `coral_pipeline/btrace/shared/failure_directed_dependency_trace.py` | `FailureDirectedDependencyTracer.trace` | `step9b_failure_directed_dependency_trace.json` | **no** |
| 10 | `coral_pipeline/btrace/shared/requirement_graph.py` | `RequirementGraphBuilder.build` | `step10_requirement_graph.json` | yes |
| 11 | `coral_pipeline/btrace/shared/semantic_fault.py` | `SemanticHypothesisAnalyzer.generate` | `step11_semantic_hypotheses.json` | yes |
| 12 | `coral_pipeline/btrace/shared/semantic_counterfactual.py` | `SemanticCounterfactualEngine.evaluate_all` | `step12_semantic_counterfactuals.json` | yes |
| 13 | `coral_pipeline/btrace/shared/semantic_causality.py` | `SemanticActualCauseAnalyzer.analyze` | `step13_semantic_actual_causes.json` | yes |
| 15b | `coral_pipeline/btrace/shared/counterfactual_escalation.py` | `CounterfactualEscalationAnalyzer.analyze` | `step15b_counterfactual_escalation.json` | yes |
| 14 | `coral_pipeline/btrace/shared/causal_evidence.py` | `CausalEvidenceReconciler.build` | `step14_causal_evidence_ledger.json` | yes |
| 15 | `coral_pipeline/btrace/shared/executable_replay.py` | `ExecutableReplayAnalyzer.analyze` | `step15_executable_replay.json` | yes |
| 16 | `coral_pipeline/btrace/shared/final_causal_diagnosis.py` | `FinalCausalDiagnosisSynthesizer.synthesize` | `step16_final_causal_diagnosis.json` | yes |

Skipped: stage 7 (`skip_step7_replay: true`); stage 9b (`BTRACE_DEPENDENCY_TRACING_V2` unset).
Full stage table + quotes → JSON `A1`.

## A2. Statistical vs semantic tracks; merge

- Statistical track: stages ['2', '3', '4', '5', '6']
- Semantic track: stages ['8', '9', '10', '11', '12', '13']
- Merge: **stage 14** (`CausalEvidenceReconciler.build`)

`coral_pipeline/btrace/shared/causal_evidence.py:305-341` · sha256 `59169c485fb5229175ad21ea0021b7172a311bfb83543c68b1a875aa36718156`

```
    def build(
        self,
        causality_results: Sequence[CausalityResult],
        semantic: SemanticActualCauseAnalysis,
    ) -> CausalEvidenceLedger:
        ledger = CausalEvidenceLedger()
        entries: List[CausalEvidenceEntry] = []
        for row in causality_results:
            entries.append(self._from_legacy(row))
        for row in semantic.results:
            if row.is_actual_cause and row.ac1_passed and row.ac2_passed and row.ac3_passed:
                entries.append(self._from_semantic(row))
            else:
                ledger.inconclusive.append(
                    {
                        "hypothesis_id": row.hypothesis_id,
                        "hypothesis_type": row.hypothesis_type,
                        "causal_status": row.causal_status,
                        "actual_cause": row.is_actual_cause,
                        "ac1": row.ac1_passed,
                        "ac2": row.ac2_passed,
                        "ac3": row.ac3_passed,
                        "eligibility": row.eligibility,
                        "evidence_method": normalize_evidence_method(row.evidence_method),
                    }
                )
        self._link_equivalence(entries)
        relations = self._relations(entries, semantic)
        self._apply_graph(entries, relations)
        self._positions(entries)
        ledger.entries = entries
        ledger.relations = relations
        ledger.reconciliation = self._reconciliation(entries, causality_results)
        ledger.minimal_sets = self._minimal_sets(entries, semantic)
        self._pools(ledger)
        ledger.metrics = self._metrics(ledger, causality_results, semantic)
        return ledger
```


## A3. Env flags

coral_pipeline/btrace_outputs/closed_loop_120_run/RUN_PROVENANCE.json · sha256 `e52c7c4e95d4e59a72227f952185f3cf30b1e9f51fac7bb13576b7e053596210`. Full `env_flags` dict in JSON `A3.env_flags` / `configuration.env_flags_from_provenance`.

---

# Part B — Execution evidence

## B1. Tick record schema

Code schema: 
`coral_pipeline/btrace/shared/data_types.py:96-105` · sha256 `d5285833b861023de9d8bc52f07cebab9452f98441c84626650e4615dea7afff`

```
class TickRecord:
    tick: int
    node_events: List[NodeEvent]
    control_flow: List[ControlFlowEntry]
    blackboard_state: Dict[str, Any] = field(default_factory=dict)
    blackboard_updates: List[BlackboardDelta] = field(default_factory=list)
    blackboard_reads: List[BlackboardReadRef] = field(default_factory=list)
    effect_commits: List[BehaviorEffectCommit] = field(default_factory=list)


```

Real tick 0 from `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/DP001/step1_tick_capture.json` · sha256 `6ab26f0364f3bae60c914b5ae18f7bb6411cd7b1bcc0b4991a218d9995d6e7da` · unit: 1 tick capture · **transcribed**. Field types as stored: see JSON `B1.field_types_as_stored`. Full record in JSON `B1.real_record`.

## B2. Effect commit

`coral_pipeline/btrace/shared/effect_commit.py:29-48` · sha256 `560fda376eac0f1ce1f866d30a44a0a5d16f5236237aedd64927ad6545a863ba`

```
@dataclass
class BehaviorEffectCommit:
    """Observed commit, separate from NodeEvent.status."""

    behavior_id: str
    tick: int
    policy: str = COMMIT_UNKNOWN
    source: str = "UNKNOWN"
    commit_observed: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "behavior_id": self.behavior_id,
            "tick": self.tick,
            "policy": self.policy,
            "source": self.source,
            "commit_observed": bool(self.commit_observed),
            "metadata": dict(self.metadata),
        }
```


`coral_pipeline/btrace/integrations/kios/tick_adapter.py:438-449` · sha256 `409416001f8a6ec8eb47ec219a3d8e5c88b0660eca9a5443fc10f5f13509518c`

```
            taken = bool(getattr(node, "hasTakenEffect", False))
            prev = self._prev_taken_effect.get(name, False)
            if taken and not prev:
                effect_commits.append(
                    BehaviorEffectCommit(
                        behavior_id=name,
                        tick=tick_index,
                        policy=COMMIT_DURING_EXECUTION,
                        source="observed_runtime_commit_flag",
                        commit_observed=True,
                        metadata={"one_shot": True},
                    )
```

Real record: `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/RT001/step1_tick_capture.json` · sha256 `e6b1a1cd8bff599af570d63914548377e3dfdc1d5631c54aab83995481f6a7ac` · unit: 1 tick capture · **transcribed** — value in JSON `B2.real_record.value`.

## B3. HALTED

`coral_pipeline/btrace/integrations/kios/tick_adapter.py:289-299` · sha256 `409416001f8a6ec8eb47ec219a3d8e5c88b0660eca9a5443fc10f5f13509518c`

```
            node_events.append(
                NodeEvent(
                    node_name=name,
                    node_type=self._leaf_node_type(name, node_id=nid),
                    status="HALTED",
                    bt_path=bt_path,
                    node_id=nid,
                    halt_reason=context.get("halt_reason"),
                    halted_by=context.get("halted_by"),
                    prior_status=context.get("prior_status"),
                )
```

Fields: node_name, node_type, status=HALTED, bt_path, node_id, halt_reason, halted_by, prior_status.
Real record: `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/ST020/step1_tick_capture.json` · sha256 `fe84e1e31a076d7fcaccbf49f04f04e79fbce792cc0ad66d945e3095d4b223a3` · unit: 1 tick capture · **transcribed** — JSON `B3.real_record.value`.

## B4. Missing observation vs FALSE

`coral_pipeline/btrace/shared/causal_gap_analyzer.py:370-375` · sha256 `c7e5e97439b08e3e75150f31a6ad0557c1a837697b91877314a2d8a6977ef2fc`

```
    def _observe(self, key: str, tick: int) -> Tuple[bool, Any]:
        if self.view.exists(key, tick):
            return True, self.view.value(key, tick)
        if self.absent_state_means == ABSENT_MEANS_FALSE:
            return True, False
        return False, None
```

KIOS run uses `absent_state_means='FALSE'`. MISSING_OBSERVATION count over 120 positives: **0**.
FALSE example: `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/DP001/step9_causal_gaps.json` · sha256 `d22d3296238073f0da8b0308bcb946329635f98f39b350c47aedc5a19031627e` · unit: 1 gap analysis · **transcribed** → `{'gap_type': 'UNSATISFIED_REQUIREMENT', 'expected': True, 'observed': False, 'observed_available': True}`.

---

# Part C — Behavior contracts

## C1. Domain model + actions
Domain: `kios-main/data/world_definition.json` · sha256 `9e6144eae366b6148eccb4c1405cef0b0cc73fec12d836b3e76220ea1a143fa8` · unit: 1 world definition · **transcribed**. **11** actions transcribed in JSON `C1.actions`.

## C2. Generation rule

`coral_pipeline/btrace/integrations/kios/domain_catalogue.py:137-142` · sha256 `6c244a01a67eed16a8fd7758819c086e62666f2d68ca0d65fb1874698c764714`

```
            try:
                pre, effects = schema_ground(action_name, params, world)
            except Exception:
                continue
            requires = _props_to_predicates(pre)
            provides = _props_to_effects(effects)
```


`coral_pipeline/btrace/integrations/kios/domain_catalogue.py:76-89` · sha256 `6c244a01a67eed16a8fd7758819c086e62666f2d68ca0d65fb1874698c764714`

```
def _props_to_effects(props: Sequence[Any]) -> List[StateEffect]:
    out: List[StateEffect] = []
    for prop in props:
        if prop is None:
            continue
        key = object_property_key(prop)
        status = object_property_status(prop)
        out.append(
            StateEffect(
                key=key,
                value=True,
                polarity=EFFECT_ADD if status else EFFECT_DELETE,
            )
        )
```


## C3. One generated contract
`coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/DP007/step8_semantics.json` · sha256 `557e161f711f41b08b5c4f8ee3334a8a5c4e90bf72f2418e37f40728b1927814` · unit: 1 semantics artifact · **transcribed** — behavior_id `action: change_tool(left_hand, defaultgripper, clampgripper)`. Full object in JSON `C3.contract`.

## C4. Coverage (computed, 120 positives)

| set | with contract | without contract |
| --- | ---: | ---: |
| executed distinct nodes (sum) | 516 | 166 |
| structure_map via step0 | 910 | 786 |

Node kinds without contract (executed): **['Selector', 'Sequence']**.
Per-scenario rows → JSON `C4.per_scenario`.

---

# Part D — Causal gaps

## D1. Gap kinds

`coral_pipeline/btrace/shared/causal_gap.py:10-18` · sha256 `287e24f265c4fcb7ad6b6b85b0900336d6b92fc90306c6d8d938a90bd620efd2`

```
GAP_UNSATISFIED_REQUIREMENT = "UNSATISFIED_REQUIREMENT"
GAP_MISSING_OBSERVATION = "MISSING_OBSERVATION"
GAP_EXPECTED_EFFECT_MISSING = "EXPECTED_EFFECT_MISSING"
GAP_UNEXPLAINED_STATE_CHANGE = "UNEXPLAINED_STATE_CHANGE"
GAP_ESTABLISHED_STATE_LOST = "ESTABLISHED_STATE_LOST"
GAP_UNESTABLISHED_REQUIRED_STATE = "UNESTABLISHED_REQUIRED_STATE"
GAP_PRODUCER_NOT_EXECUTED = "PRODUCER_NOT_EXECUTED"
GAP_PRODUCER_EXECUTED_NO_EFFECT = "PRODUCER_EXECUTED_NO_EFFECT"
GAP_PRODUCER_GROUNDING_MISMATCH = "PRODUCER_GROUNDING_MISMATCH"
```

Creation sites listed in JSON `D1.kinds`.

## D2. Gap record + example

`coral_pipeline/btrace/shared/causal_gap.py:41-62` · sha256 `287e24f265c4fcb7ad6b6b85b0900336d6b92fc90306c6d8d938a90bd620efd2`

```
@dataclass
class CausalGap:
    gap_id: str
    gap_type: str
    consumer_behavior: Optional[str] = None
    producer_behavior: Optional[str] = None
    state_predicate: Optional[StatePredicate] = None
    expected: Any = None
    observed: Any = None
    observed_available: bool = True
    producer_candidates: List[str] = field(default_factory=list)
    evidence: Dict[str, Any] = field(default_factory=dict)
    tick: Optional[int] = None
    confidence: float = 1.0
    status: str = STATUS_CONFIRMED_OBSERVATION
    gap_detected: bool = True
    actual_cause: str = ACTUAL_CAUSE_UNTESTED
    is_actual_cause: bool = False
    state_role: Optional[str] = None
    semantic_role: Optional[str] = None
    linked_gap_ids: List[str] = field(default_factory=list)
    temporal_resolution: str = TEMPORAL_TICK_LEVEL
```

Example: `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/DP007/step9_causal_gaps.json` · sha256 `fb6db2ad90d0724c431593686f992414715662a296e9396a88f27303ebdaac00` · unit: 1 gap analysis · **transcribed** — JSON `D2.real_record.value`.

## D3. Root gaps

`coral_pipeline/btrace/shared/requirement_graph.py:79-85` · sha256 `1b66e11138248091ef8ddc66f6cb9372a4ca790b64ce573b022016ac51f7bfdf`

```
BACKWARD_ROOT_GAPS = frozenset(
    {
        GAP_UNSATISFIED_REQUIREMENT,
        GAP_UNESTABLISHED_REQUIRED_STATE,
        GAP_MISSING_OBSERVATION,
    }
)
```


---

# Part E — Requirement graph

`coral_pipeline/btrace/shared/requirement_graph.py:48-56` · sha256 `1b66e11138248091ef8ddc66f6cb9372a4ca790b64ce573b022016ac51f7bfdf`

```
NODE_REQUIREMENT = "REQUIREMENT"
NODE_BEHAVIOR = "BEHAVIOR"
NODE_OBSERVED_STATE = "OBSERVED_STATE"
NODE_UNRESOLVED_PARAMETER = "UNRESOLVED_PARAMETER"
NODE_DEAD_END = "DEAD_END"
NODE_CYCLE = "CYCLE"
NODE_TRUNCATED = "TRUNCATED_SEARCH"
NODE_ENVIRONMENTAL = "ENVIRONMENTAL_REQUIREMENT"
NODE_DERIVATION_UNKNOWN = "DERIVATION_UNKNOWN"
```


`coral_pipeline/btrace/shared/requirement_graph.py:62-65` · sha256 `1b66e11138248091ef8ddc66f6cb9372a4ca790b64ce573b022016ac51f7bfdf`

```
EDGE_OR = "OR_PRODUCER"
EDGE_AND = "AND_REQUIREMENT"
EDGE_OBSERVED = "OBSERVED"
EDGE_SUPPORT = "SUPPORT"
```

## E2. Producer rule

`coral_pipeline/btrace/shared/requirement_graph.py:713-731` · sha256 `1b66e11138248091ef8ddc66f6cb9372a4ca790b64ce573b022016ac51f7bfdf`

```
    def _producers_for(
        self,
        pred: StatePredicate,
        tick: Optional[int],
        gap_candidates: Optional[Sequence[Mapping[str, Any]]],
    ) -> List[Dict[str, Any]]:
        if gap_candidates:
            return [dict(row) for row in gap_candidates]
        if self.catalogue is None:
            return []
        observe = self._observe_at(tick)
        rows = self.qualifier.qualify_catalogue(
            self.catalogue.iter_behaviors(),
            pred,
            observe=observe,
            tree_schema_ids=sorted(self.tree_schema_ids),
            executed_schema_ids=sorted(self.executed_schema_ids),
        )
        return [r.to_dict() for r in rows]
```

## E3. Absent producer

`coral_pipeline/btrace/shared/requirement_graph.py:694-705` · sha256 `1b66e11138248091ef8ddc66f6cb9372a4ca790b64ce573b022016ac51f7bfdf`

```
            if not producers:
                dead = RequirementGraphNode(
                    node_id=self._new_id("x"),
                    node_type=NODE_DEAD_END,
                    label=NODE_DEAD_END,
                    predicate=pred,
                    tick=tick,
                    evidence={"note": "no_known_producer"},
                )
                did = self._add(dead)
                self._edge(nid, did, EDGE_OR, NODE_DEAD_END)
                return nid
```


---

# Part F — Typed hypotheses

## F1. Type table (summary)

| type | generation | family map | intervention kind |
| --- | --- | --- | --- |
| `BEHAVIOR_EXECUTION_FAILURE` | `coral_pipeline/btrace/shared/semantic_fault.py:486` | EFFECT (via gap; not all map) | `REMOVE_EXECUTION_FAULT` |
| `BEHAVIOR_EFFECT_FAILURE` | `coral_pipeline/btrace/shared/semantic_fault.py:622` | EFFECT (_FIT) | `REMOVE_EFFECT_FAULT` |
| `STATE_REQUIREMENT_FAILURE` | `coral_pipeline/btrace/shared/semantic_fault.py:682` | STATE (_FIT) | `STATE_INITIALIZATION_REPAIR` |
| `MID_RUN_STATE_LOSS` | `coral_pipeline/btrace/shared/semantic_fault.py:807` | MID_RUN (_FIT) | `ENSURE_STATE_BEFORE_BEHAVIOR` |
| `WRONG_INITIAL_STATE` | `coral_pipeline/btrace/shared/semantic_fault.py:747` | STATE (_FIT) | `STATE_INITIALIZATION_REPAIR` |
| `ENVIRONMENTAL_STATE_FAILURE` | `coral_pipeline/btrace/shared/semantic_fault.py:682` | STATE (_FIT) | `ENVIRONMENT_INITIALIZATION_REPAIR` |
| `MISSING_BEHAVIOR_CANDIDATE` | `coral_pipeline/btrace/shared/semantic_fault.py:1051` | MISSING (_FIT) | `INSERT_BEHAVIOR` |
| `REACHABILITY_CANDIDATE` | `coral_pipeline/btrace/shared/semantic_fault.py:1051` | MISSING (_FIT) | `REACHABILITY_REPAIR` |
| `BEHAVIOR_SUBSTITUTION_CANDIDATE` | `coral_pipeline/btrace/shared/semantic_fault.py:3135` | not stated in _FIT | `REPLACE_BEHAVIOR` |
| `PARAMETER_GROUNDING_MISMATCH` | `coral_pipeline/btrace/shared/semantic_fault.py:4273` | PARAM (_FIT) | `REBIND_PARAMETER` |
| `ORDERING_CANDIDATE` | `coral_pipeline/btrace/shared/semantic_fault.py:1265` | not stated in _FIT | `ORDER_REPAIR` |
| `STRUCTURAL_MISPLACEMENT_CANDIDATE` | `coral_pipeline/btrace/shared/semantic_fault.py:1398` | not stated in _FIT | `MOVE_NODE` |
| `CONTROL_FLOW_SUBSTITUTION_CANDIDATE` | `coral_pipeline/btrace/shared/semantic_fault.py:1460` | not stated in _FIT | `REPLACE_CONTROL_NODE` |
| `GUARD_POLARITY_CANDIDATE` | `coral_pipeline/btrace/shared/semantic_fault.py:1732` | not stated in _FIT | `WRAP_INVERTER` |
| `MEMORY_RECHECK_CANDIDATE` | `coral_pipeline/btrace/shared/semantic_fault.py:1999` | not stated in _FIT | `SET_SEQUENCE_MEMORY` |
| `DECORATOR_PARAMETER` | `coral_pipeline/btrace/shared/semantic_fault.py:2136` | not stated in _FIT | `SET_DECORATOR_PARAMETER` |
| `UNEXPECTED_STRUCTURE_CANDIDATE` | `coral_pipeline/btrace/shared/semantic_fault.py:909` | not stated in _FIT | `REMOVE_NODE` |
| `UNMODELED_CAUSE` | `coral_pipeline/btrace/shared/semantic_fault.py:4429` | catch-all; not in _FIT families as mapped cause | `UNSUPPORTED_INTERVENTION` |


`coral_pipeline/btrace/shared/hypothesis_intervention.py:84-103` · sha256 `ae38b9510a0738eb97450ba7fe16276faf94cee8d75fc11ea5e0f65c6aedd95b`

```
HYP_TO_REPLAY_KIND: Dict[str, str] = {
    HYP_EXECUTION: INT_REMOVE_EXECUTION_FAULT,
    HYP_EFFECT: INT_REMOVE_EFFECT_FAULT,
    HYP_STATE: INT_STATE_INIT_REPAIR,
    HYP_WRONG_INITIAL: INT_STATE_INIT_REPAIR,
    HYP_ENV: INT_ENV_INIT_REPAIR,
    HYP_MISSING: INT_INSERT_BEHAVIOR,
    HYP_SUBSTITUTION: INT_REPLACE_BEHAVIOR,
    HYP_PARAM: INT_REBIND_PARAMETER,
    HYP_REACH: INT_REACHABILITY,
    HYP_ORDER: INT_ORDER,
    HYP_MISPLACEMENT: INT_MOVE_NODE,
    HYP_UNMODELED: INT_UNSUPPORTED,
    HYP_MID_RUN_STATE_LOSS: INT_ENSURE_STATE_BEFORE_BEHAVIOR,
    HYP_UNEXPECTED_STRUCTURE: INT_REMOVE_NODE,
    HYP_CONTROL_FLOW_SUBSTITUTION: INT_REPLACE_CONTROL_NODE,
    HYP_GUARD_POLARITY: INT_WRAP_INVERTER,
    HYP_DECORATOR_PARAMETER: INT_SET_DECORATOR_PARAMETER,
    HYP_MEMORY_RECHECK: INT_SET_SEQUENCE_MEMORY,
}
```


## F2. UNMODELED_CAUSE
Type `UNMODELED_CAUSE`. Prevention quotes in JSON `F2.prevention_sites`.

## F3. Causal identity

`coral_pipeline/btrace/shared/causal_hypothesis_identity.py:65-95` · sha256 `9f91074c2e1ffbe5880ef282ed3f8f1bf9ed6c72703cdb53084e29bcde44c94a`

```
def causal_identity(hyp: SemanticFaultHypothesis) -> Tuple[Any, ...]:
    """Identity key for semantic equivalence — distinct causal propositions stay separate."""
    ev = hyp.evidence or {}
    base: Tuple[Any, ...] = (
        hyp.hypothesis_type,
        infer_causal_variable(hyp),
        tuple(sorted((hyp.proposed_binding or {}).items())),
        hyp.evidence_class or "",
    )
    if hyp.hypothesis_type == "MID_RUN_STATE_LOSS":
        return base + (
            ev.get("last_true_tick"),
            ev.get("first_false_tick"),
            ev.get("consumer") or hyp.related_behavior or "",
        )
    if hyp.hypothesis_type == "UNEXPECTED_STRUCTURE_CANDIDATE":
        return base + (
            ev.get("blocker_node") or hyp.subject or "",
            ev.get("checked_predicate") or hyp.related_requirement or "",
            ev.get("blocked_path") or hyp.related_behavior or "",
            ev.get("child_index"),
        )
    if hyp.hypothesis_type == "PARAMETER_GROUNDING_MISMATCH":
        return base + (
            ev.get("parameter_name") or "",
            ev.get("localization") or "",
            ev.get("ambiguity_group_id") or "",
        )
    if hyp.hypothesis_type == HYP_UNMODELED:
        return base + (ev.get("reason") or "",)
    return base
```


## F4. Counts (computed)
- Distinct hypothesis types: **18** — set in JSON
- Distinct kinds in HYP_TO_REPLAY_KIND: **17** — ['ENSURE_STATE_BEFORE_BEHAVIOR', 'ENVIRONMENT_INITIALIZATION_REPAIR', 'INSERT_BEHAVIOR', 'MOVE_NODE', 'ORDER_REPAIR', 'REACHABILITY_REPAIR', 'REBIND_PARAMETER', 'REMOVE_EFFECT_FAULT', 'REMOVE_EXECUTION_FAULT', 'REMOVE_NODE', 'REPLACE_BEHAVIOR', 'REPLACE_CONTROL_NODE', 'SET_DECORATOR_PARAMETER', 'SET_SEQUENCE_MEMORY', 'STATE_INITIALIZATION_REPAIR', 'UNSUPPORTED_INTERVENTION', 'WRAP_INVERTER']
- Executor SUPPORTED_INTERVENTION_KINDS: **18** — set in JSON
- Appliers flags-off (APPLY_KINDS): **['INSERT_BEHAVIOR', 'REPLACE_BEHAVIOR', 'REMOVE_NODE', 'ORDER_REPAIR', 'WRAP_INVERTER', 'UNWRAP_INVERTER']**
- Appliers under z345 stack: **['INSERT_BEHAVIOR', 'ORDER_REPAIR', 'REBIND_PARAMETER', 'REMOVE_NODE', 'REPLACE_BEHAVIOR', 'SET_SEQUENCE_MEMORY', 'STATE_INITIALIZATION_REPAIR', 'UNWRAP_INVERTER', 'WRAP_INVERTER']**

## F5. Planted faults (120 positives)

| fault_type | report_family | n |
| --- | --- | ---: |
| `behavior_substitution` | `SEMANTIC` | 5 |
| `blocking_prerequisite` | `DEPENDENCY` | 6 |
| `control_flow_substitution` | `STRUCTURAL` | 4 |
| `drop_object_loss` | `RUNTIME` | 4 |
| `effect_realization` | `RUNTIME` | 4 |
| `environment_state` | `INITIAL_STATE` | 10 |
| `execution_failure` | `RUNTIME` | 4 |
| `inserted_action` | `STRUCTURAL` | 4 |
| `inserted_condition` | `STRUCTURAL` | 4 |
| `inverter_inserted` | `DECORATOR_MEMORY` | 5 |
| `inverter_removed` | `DECORATOR_MEMORY` | 5 |
| `memory_substitution` | `DECORATOR_MEMORY` | 5 |
| `midrun_belief_loss` | `RUNTIME` | 4 |
| `misplacement` | `STRUCTURAL` | 4 |
| `missing_behavior` | `DEPENDENCY` | 7 |
| `missing_prerequisite_subtree` | `DEPENDENCY` | 7 |
| `ordering` | `STRUCTURAL` | 4 |
| `parameter_grounding` | `SEMANTIC` | 15 |
| `running_stall` | `RUNTIME` | 4 |
| `timeout_duration` | `DECORATOR_MEMORY` | 5 |
| `wrong_initial_hold` | `INITIAL_STATE` | 10 |

---

# Part G — Actual-causality testing

## G1. AC1

`coral_pipeline/btrace/shared/semantic_causality.py:379-417` · sha256 `b978c5b827f644e9135c96b6545c1d10411913eceb23f860c572246a160ae566`

```
    def lift(self, hyp: SemanticFaultHypothesis) -> List[SemanticCausalVariable]:
        typ = hyp.hypothesis_type
        if typ == HYP_EXECUTION:
            return [self._execution(hyp)]
        if typ == HYP_EFFECT:
            return self._effects(hyp)
        if typ == HYP_STATE:
            return [self._state(hyp, VAR_STATE_VALUE, ROLE_INTERMEDIATE)]
        if typ == HYP_WRONG_INITIAL:
            return [self._wrong_initial(hyp)]
        if typ == HYP_MID_RUN_STATE_LOSS:
            return [self._mid_run_state(hyp)]
        if typ == HYP_ENV:
            var = self._state(hyp, VAR_ENVIRONMENT_STATE, ROLE_ENVIRONMENTAL)
            var.metadata["causal_role"] = "ENVIRONMENT"
            return [var]
        if typ == HYP_MISSING:
            return [self._presence(hyp)]
        if typ == HYP_UNEXPECTED_STRUCTURE:
            return [self._node_presence(hyp)]
        if typ == HYP_SUBSTITUTION:
            return [self._selection(hyp)]
        if typ == HYP_CONTROL_FLOW_SUBSTITUTION:
            return [self._control_flow_type(hyp)]
        if typ == HYP_GUARD_POLARITY:
            return [self._guard_polarity(hyp)]
        if typ == HYP_MEMORY_RECHECK:
            return [self._memory_recheck(hyp)]
        if typ == HYP_DECORATOR_PARAMETER:
            return [self._decorator_parameter(hyp)]
        if typ == HYP_PARAM:
            return self._parameters(hyp)
        if typ == HYP_REACH:
            return [self._reachability(hyp)]
        if typ == HYP_ORDER:
            return [self._order(hyp)]
        if typ == HYP_MISPLACEMENT:
            return [self._misplacement(hyp)]
        return []
```

Per-type lift methods → JSON `G1.per_type`.

## G2. AC2

`coral_pipeline/btrace/shared/semantic_causality.py:17-63` · sha256 `b978c5b827f644e9135c96b6545c1d10411913eceb23f860c572246a160ae566`

```
- AC1: actual mission outcome is FAILURE and the candidate node failed in the
  observed trace.
- AC2 necessity: search contingencies W drawn from *other failure-node
  candidates*, increasing |W|. Empty W is tried first (but-for). Intervention
  is do(candidate=SUCCESS) via the structural counterfactual engine, freezing
  W nodes at their observed statuses. AC2 passes iff the mission outcome
  becomes SUCCESS. UNKNOWN / RUNNING / FAILURE do not pass.
- Contingency generation: all combinations of other HP failure candidates
  (global over Step-4 candidates, not a semantic slice).
- Sufficiency / AC2(b): not implemented (no check that φ remains true under
  all settings of V \\ (X ∪ W)).
- Actual-value freezes: W is frozen at observed node status.
- AC3: constant True (no subset minimality).
- Responsibility: 1 / (1 + |W|) when AC2 passes; else 0.

That is neither original HP (2005) nor full updated HP (2015). It is a
structural but-for + failure-node contingency approximation.

Semantic validation implements a *cleaner formal subset*, explicitly named:

    BTRACE_SEMANTIC_HP_2015_ADAPTED

It is an adaptation of updated-HP *necessity* (AC2(a) style) plus real AC3
minimality, not a claim of the full HP definition:

- AC1: actual mission FAILURE and the lifted proposition X=x is supported by
  the observed trace / tree / state / commit evidence. Weakly inferred
  propositions fail AC1 rather than being forced from the hypothesis label.
- AC2: empty contingency W=∅ first, using the associated Phase-10 repair.
  Necessity holds only if the counterfactual mission outcome is SUCCESS
  (Phase-10 PREVENTS_FAILURE). INCONCLUSIVE / UNKNOWN / RUNNING / FAILURE /
  UNSUPPORTED do not pass. PREVENTS_FAILURE is the input, not a complete HP
  AC2(b) sufficiency certificate.
- If W=∅ succeeds, but_for_cause=true and further W search is skipped.
- If W=∅ does not produce SUCCESS, search W restricted to the semantic causal
  slice (RequirementGraph / CausalGap / same objective / contract
  dependencies), freezing those variables at actual values. Bounded by
  max_contingency_size / max_contingency_tests. Truncation yields
  CAUSALITY_INCONCLUSIVE_SEARCH_LIMIT, not ``not a cause``.
- AC3: a conjunctive candidate is minimal iff no strict subset satisfies AC1
  and AC2. Subsets are tested by increasing size. Multiple minimal sets are
  retained.
- Responsibility: 1 / (1 + |W|) only after is_actual_cause. Same formula as
  Step-4; documented as the selected BTRACE implementation, not a unique HP
  theorem.
- Outcome variables (MissionGoal=FALSE) remain inadmissible for semantic
  causes. Legacy Step-4 target filtering is unchanged.
```

Dependency slice: variables from same gap chain / requirement-graph nodes, frozen at actual values (_slice_contingencies).
Bounds: {'max_contingency_size_default': 2, 'max_contingency_tests_default': 32}. Outcomes: ['TAXONOMY_MISSION_SUCCESS', 'TAXONOMY_MISSION_FAILURE', 'TAXONOMY_COUNTERFACTUAL_RUNNING', 'TAXONOMY_COUNTERFACTUAL_UNKNOWN', 'TAXONOMY_UNSUPPORTED_INTERVENTION'].

## G3. AC2(b)
**not implemented**.

`coral_pipeline/btrace/shared/semantic_causality.py:26-27` · sha256 `b978c5b827f644e9135c96b6545c1d10411913eceb23f860c572246a160ae566`

```
- Sufficiency / AC2(b): not implemented (no check that φ remains true under
  all settings of V \\ (X ∪ W)).
```


## G4. AC3 writers
halpern_pearl `ac3_passed` sites: [554, 586, 601]. Verdict: ac3_passed is set True on both early-fail and success returns; AC3 is not computed as a subset-minimality test in Step-4.
Semantic AC3 computed: **True**.

`coral_pipeline/btrace/shared/causal_state_consistency.py:136-138` · sha256 `6b18eb9cfa266071a4fdbf2f70e2f85d0b0bab90b832b5add677e12d65e30599`

```
        "ac1": ac_row.ac1_passed,
        "ac2": ac_row.ac2_passed,
        "ac3": ac_row.ac3_passed,
```


---

# Part H — Executable replay

## H1. Validation-replay trigger

`coral_pipeline/btrace/shared/causal_evidence.py:129-133` · sha256 `59169c485fb5229175ad21ea0021b7172a311bfb83543c68b1a875aa36718156`

```
def needs_replay(method: str) -> bool:
    # Phase-16 replay-resolved causes already used executable replay for AC2.
    if method in {"EXECUTABLE_REPLAY_RESOLVED_UNKNOWN", EVIDENCE_EXECUTABLE}:
        return False
    return method in {EVIDENCE_CONTRACT, EVIDENCE_MULTI_STEP_CONTRACT}
```


## H2. Escalation eligibility (all gates)
**13 gates** plus outer loop filters. Full list with file:line in JSON `H2.gates`.

| gate | file:lines |
| --- | --- |
| `semantic_hypothesis_exists` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:321` |
| `ac1_supported` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:322` |
| `not_explanandum_outcome` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:325-328` |
| `symbolic_not_already_success` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:332` |
| `symbolic_not_definitive_failure` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:335-338` |
| `symbolic_unknown_or_inconclusive` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:342-351` |
| `intervention_concrete` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:355-367` |
| `intervention_semantics_compatible` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:374-379` |
| `remove_node_admissible` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:382-395` |
| `replace_control_node_admissible` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:398-411` |
| `no_structural_replacement_required` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:413-418` |
| `executor_available` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:420-421` |
| `executor_supports_intervention` | `coral_pipeline/btrace/shared/counterfactual_escalation.py:423-424` |

## H3. Intervention classes + reachability
SUPPORTED kinds: ['INSERT_BEHAVIOR', 'REPLACE_BEHAVIOR', 'REBIND_PARAMETER', 'STATE_INITIALIZATION_REPAIR', 'ENVIRONMENT_INITIALIZATION_REPAIR', 'ENSURE_STATE_BEFORE_BEHAVIOR', 'MAINTAIN_STATE_OVER_INTERVAL', 'REMOVE_NODE', 'REPLACE_CONTROL_NODE', 'WRAP_INVERTER', 'UNWRAP_INVERTER', 'SET_SEQUENCE_MEMORY', 'REMOVE_EXECUTION_FAULT', 'REMOVE_EFFECT_FAULT', 'REACHABILITY_REPAIR', 'ORDER_REPAIR', 'MOVE_NODE', 'UNSUPPORTED_INTERVENTION'].
In SUPPORTED but not mapped from any hyp: ['MAINTAIN_STATE_OVER_INTERVAL', 'UNWRAP_INVERTER'].
Mapped from hyp but not in SUPPORTED: ['SET_DECORATOR_PARAMETER'].

## H4. Tick budget
Corpus/scenario `loop_max` example DP007: **80**. Analyzer default if omitted: **40**.

## H5. Nondeterminism
Findings:
- KIOS symbolic/counterfactual replay uses deterministic tick simulation (run_kios_skeleton); no random seed in kios counterfactual_executor path
- closed_loop_120_run provenance records model temperature=0.0 for repair LLM (diagnosis itself uses openai_api_key=None)
- PYTHONHASHSEED in provenance: None
- RESULTS_v13_seed0.csv records seed column for the diagnosis scoring pass

## H6. Intervention classification

`coral_pipeline/btrace/shared/causal_intervention_disambiguation.py:34-37` · sha256 `7aa0ccca1ea688b14deb0197055da116b2110c6d6ca485d9973fd73b17ef911a`

```
ROOT_CAUSAL_INTERVENTION = "ROOT_CAUSAL_INTERVENTION"
COMPENSATORY_INTERVENTION = "COMPENSATORY_INTERVENTION"
UNRELATED_INTERVENTION = "UNRELATED_INTERVENTION"
DISAMBIGUATION_NOT_APPLICABLE = "DISAMBIGUATION_NOT_APPLICABLE"
```

ROOT_CAUSAL example: DP009 (JSON `H6.real_ROOT_CAUSAL_INTERVENTION`).
COMPENSATORY: not present — ['grep COMPENSATORY_INTERVENTION over closed_loop_120_run/diagnosis/raw_btrace/*/step{14,15,15b,16}*.json — 0 files'].
UNRELATED: see JSON `H6.real_UNRELATED_INTERVENTION`.

---

# Part I — Synthesis and output

## I1–I5
Quotes in JSON `I1`–`I5` (reconciler, merge, disqualifiers, ancestry, decision rules).

## I6. Diagnosis package / MULTIPLE
step16 `final_status` field present: **False** (separate `final_status` lives in repair adapter).

`coral_pipeline/btrace/integrations/kios_repair/status_mapping.py:50-54` · sha256 `ca4c970884fbc4dbd76c9b71a1d583738f049aa961f5eb37f4c01bc77c7fc79a`

```
def map_final_status(primary_root_cause_v2: Optional[str]) -> str:
    """Package final_status: CONFIRMED iff BTRACE selected a concrete primary."""
    if primary_root_cause_v2 in PRIMARY_ABSTENTIONS:
        return FINAL_UNKNOWN
    return FINAL_CONFIRMED
```

MULTIPLE example DP007: primary_root_cause_v2=`MULTIPLE`, cause_type=`MULTIPLE`. Full co-roots in JSON.

---

# Part J — Isolation claims

## J1. Oracle isolation

`coral_pipeline/btrace_outputs/v13_benchmark_120/run_v13.py:1289-1297` · sha256 `ecb4bab384d3459a2576b6e934af77f0863a01738fcaca94dfc21ab9a31446d6`

```
    run_btrace_on_kios_trace(
        tick_records=result.tick_records, structure_map=result.structure_map, out_dir=raw,
        scenario_name=sid,
        expected_root_cause=None,       # the oracle is never shown to the algorithm
        openai_api_key=None, write_matrix=False, runtime_result=result.result,
        replay_context=ctx, fault_type="none",
        metadata={"algorithm": armv13.RUN_OVERLAY_LABEL, "skip_step7_replay": True, "scenario_id": sid},
        behavior_tree=tree,
    )
```

Verdict: Diagnosis algorithm path (ProvenanceBTRACERunner.run / export) does not open oracle.json, ground_truth_remedy.json, mutation.json, or tree_diff.json. expected_root_cause=None at the call site. Post-diagnosis scoring/repair in the same harness may read those files after BTRACE returns.
Hits under `coral_pipeline/btrace`: 1 (listed in JSON).

## J2. Language model

`coral_pipeline/btrace/runner.py:228-234` · sha256 `fe4e697ab055caa24f1d96c85ad122c6220eb66cb1b6bdf2339855f014b1f5bc`

```
        if self.openai_api_key:
            llm_report = LLMReportWriter(self.openai_api_key).generate_report(
                explanation,
                pipeline_context,
            )
        else:
            llm_report = None
```

closed_loop_120_run step0 llm_enabled=False. No model call on closed_loop_120_run diagnosis: openai_api_key=None → llm_report=None; step5_llm_report.md is a placeholder. Repair LLM backends exist under experiments/kios_repair/ but are outside this diagnosis pass.

---

# Part K — Running-example candidates

## K1. Strict CORRECT with oracle≠failed (**n=51**)

| id | family | fault | failed | oracle | nodes | hyps | validation_method |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| DP009 | DEPENDENCY | `missing_prerequisite_subtree` | `precondition: hold(left_hand, outwardgripper)` | `selector: change_tool(left_hand, clampgripper, outwardgripper)` | 10 | 8 | `MULTI_STEP_CONTRACT_SIMULATION` |
| DP010 | DEPENDENCY | `missing_prerequisite_subtree` | `precondition: hold(left_hand, parallelgripper)` | `selector: change_tool(left_hand, outwardgripper, parallelgripper)` | 10 | 8 | `MULTI_STEP_CONTRACT_SIMULATION` |
| DP012 | DEPENDENCY | `missing_prerequisite_subtree` | `precondition: hold(left_hand, outwardgripper)` | `selector: change_tool(left_hand, defaultgripper, outwardgripper)` | 10 | 8 | `MULTI_STEP_CONTRACT_SIMULATION` |
| DP013 | DEPENDENCY | `missing_prerequisite_subtree` | `precondition: hold(left_hand, outwardgripper)` | `selector: change_tool(left_hand, inwardgripper, outwardgripper)` | 10 | 8 | `MULTI_STEP_CONTRACT_SIMULATION` |
| IS012 | INITIAL_STATE | `environment_state` | `precondition: is_empty(outwardgripper)` | `is_empty(outwardgripper)` | 11 | 4 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| IS013 | INITIAL_STATE | `environment_state` | `precondition: is_empty(defaultgripper)` | `is_empty(defaultgripper)` | 11 | 4 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| ST010 | STRUCTURAL | `control_flow_substitution` | `None` | `selector: screw(left_hand, defaultgripper, chairleg1, chairseatthread1)` | 11 | 1 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM016 | DECORATOR_MEMORY | `memory_substitution` | `precondition: is_empty(defaultgripper)` | `sequence: screw(left_hand, defaultgripper, chairleg1, chairseatthread1)` | 12 | 9 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DP001 | DEPENDENCY | `missing_behavior` | `precondition: hold(left_hand, clampgripper)` | `action: change_tool(left_hand, defaultgripper, clampgripper)` | 15 | 7 | `MULTI_STEP_CONTRACT_SIMULATION` |
| DP002 | DEPENDENCY | `missing_behavior` | `precondition: hold(left_hand, clampgripper)` | `action: change_tool(left_hand, outwardgripper, clampgripper)` | 15 | 7 | `MULTI_STEP_CONTRACT_SIMULATION` |
| DP005 | DEPENDENCY | `missing_behavior` | `precondition: hold(left_hand, inwardgripper)` | `action: change_tool(left_hand, clampgripper, inwardgripper)` | 15 | 7 | `MULTI_STEP_CONTRACT_SIMULATION` |
| IS003 | INITIAL_STATE | `wrong_initial_hold` | `precondition: hold(left_hand, clampgripper)` | `hold(left_hand, outwardgripper)` | 16 | 8 | `MULTI_STEP_CONTRACT_SIMULATION` |
| IS009 | INITIAL_STATE | `wrong_initial_hold` | `precondition: hold(left_hand, outwardgripper)` | `hold(left_hand, clampgripper)` | 16 | 8 | `MULTI_STEP_CONTRACT_SIMULATION` |
| IS010 | INITIAL_STATE | `wrong_initial_hold` | `precondition: hold(left_hand, inwardgripper)` | `hold(left_hand, clampgripper)` | 16 | 8 | `MULTI_STEP_CONTRACT_SIMULATION` |
| IS014 | INITIAL_STATE | `environment_state` | `precondition: is_empty(outwardgripper)` | `is_empty(outwardgripper)` | 16 | 4 | `MULTI_STEP_CONTRACT_SIMULATION` |
| IS015 | INITIAL_STATE | `environment_state` | `precondition: is_empty(inwardgripper)` | `is_empty(inwardgripper)` | 16 | 3 | `MULTI_STEP_CONTRACT_SIMULATION` |
| IS016 | INITIAL_STATE | `environment_state` | `precondition: is_empty(defaultgripper)` | `is_empty(defaultgripper)` | 16 | 4 | `MULTI_STEP_CONTRACT_SIMULATION` |
| IS019 | INITIAL_STATE | `environment_state` | `precondition: is_empty(defaultgripper)` | `is_empty(defaultgripper)` | 16 | 4 | `MULTI_STEP_CONTRACT_SIMULATION` |
| ST003 | STRUCTURAL | `ordering` | `precondition: hold(left_hand, clampgripper)` | `sequence: screw(left_hand, clampgripper, lampbulb, lampbase) child order [pick_up, change_tool]` | 16 | 8 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| ST004 | STRUCTURAL | `ordering` | `precondition: hold(left_hand, clampgripper)` | `sequence: insert(left_hand, clampgripper, shaft1, gearbase_hole1) child order [pick_up, change_tool]` | 16 | 8 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| ST006 | STRUCTURAL | `misplacement` | `precondition: hold(left_hand, inwardgripper)` | `selector: pick_up(left_hand, inwardgripper, chairnut1)` | 16 | 9 | `MULTI_STEP_CONTRACT_SIMULATION` |
| ST011 | STRUCTURAL | `control_flow_substitution` | `None` | `selector: pick_up(left_hand, parallelgripper, gear1)` | 16 | 1 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| ST012 | STRUCTURAL | `control_flow_substitution` | `None` | `selector: change_tool(left_hand, inwardgripper, outwardgripper)` | 16 | 1 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM001 | DECORATOR_MEMORY | `inverter_inserted` | `None` | `inverter: flip_hold(left_hand, outwardgripper)` | 17 | 1 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM004 | DECORATOR_MEMORY | `inverter_inserted` | `None` | `inverter: flip_hold(left_hand, outwardgripper)` | 17 | 1 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM006 | DECORATOR_MEMORY | `inverter_removed` | `precondition: hold(defaultgripper, shaft3)` | `inverter: not_yet_shaft3` | 17 | 10 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM007 | DECORATOR_MEMORY | `inverter_removed` | `precondition: hold(inwardgripper, chairnut2)` | `inverter: not_yet_chairnut2` | 17 | 10 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM009 | DECORATOR_MEMORY | `inverter_removed` | `precondition: hold(parallelgripper, gear1)` | `inverter: not_yet_gear1` | 17 | 10 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM010 | DECORATOR_MEMORY | `inverter_removed` | `precondition: hold(outwardgripper, lampshade)` | `inverter: not_yet_lampshade` | 17 | 10 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM017 | DECORATOR_MEMORY | `memory_substitution` | `precondition: is_empty(outwardgripper)` | `sequence: place(left_hand, outwardgripper, lampshade, lampbulb)` | 17 | 9 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM020 | DECORATOR_MEMORY | `memory_substitution` | `precondition: is_empty(defaultgripper)` | `sequence: insert(left_hand, defaultgripper, shaft3, gearbase_hole3)` | 17 | 9 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DP003 | DEPENDENCY | `missing_behavior` | `precondition: hold(left_hand, outwardgripper)` | `action: change_tool(left_hand, clampgripper, outwardgripper)` | 20 | 7 | `MULTI_STEP_CONTRACT_SIMULATION` |
| DP004 | DEPENDENCY | `missing_behavior` | `precondition: hold(left_hand, outwardgripper)` | `action: change_tool(left_hand, clampgripper, outwardgripper)` | 20 | 7 | `MULTI_STEP_CONTRACT_SIMULATION` |
| DP006 | DEPENDENCY | `missing_behavior` | `precondition: hold(left_hand, clampgripper)` | `action: change_tool(left_hand, defaultgripper, clampgripper)` | 20 | 7 | `MULTI_STEP_CONTRACT_SIMULATION` |
| IS002 | INITIAL_STATE | `wrong_initial_hold` | `precondition: hold(left_hand, clampgripper)` | `hold(left_hand, parallelgripper)` | 21 | 8 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| IS004 | INITIAL_STATE | `wrong_initial_hold` | `precondition: hold(left_hand, clampgripper)` | `hold(left_hand, defaultgripper)` | 21 | 8 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| IS005 | INITIAL_STATE | `wrong_initial_hold` | `precondition: hold(left_hand, defaultgripper)` | `hold(left_hand, outwardgripper)` | 21 | 8 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| IS006 | INITIAL_STATE | `wrong_initial_hold` | `precondition: hold(left_hand, defaultgripper)` | `hold(left_hand, inwardgripper)` | 21 | 8 | `MULTI_STEP_CONTRACT_SIMULATION` |
| IS011 | INITIAL_STATE | `environment_state` | `precondition: is_empty(defaultgripper)` | `is_empty(defaultgripper)` | 21 | 4 | `MULTI_STEP_CONTRACT_SIMULATION` |
| IS017 | INITIAL_STATE | `environment_state` | `precondition: is_empty(defaultgripper)` | `is_empty(defaultgripper)` | 21 | 4 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| IS018 | INITIAL_STATE | `environment_state` | `precondition: is_empty(clampgripper)` | `is_empty(clampgripper)` | 21 | 4 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| IS020 | INITIAL_STATE | `environment_state` | `precondition: is_empty(clampgripper)` | `is_empty(clampgripper)` | 21 | 3 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| ST001 | STRUCTURAL | `ordering` | `precondition: hold(left_hand, clampgripper)` | `sequence: insert(left_hand, clampgripper, shaft1, gearbase_hole1) child order [pick_up, change_tool]` | 21 | 8 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| ST002 | STRUCTURAL | `ordering` | `precondition: hold(left_hand, inwardgripper)` | `sequence: screw(left_hand, inwardgripper, chairnut1, chairseatbolt1) child order [pick_up, change_tool]` | 21 | 8 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| ST008 | STRUCTURAL | `misplacement` | `precondition: hold(left_hand, outwardgripper)` | `selector: pick_up(left_hand, outwardgripper, gear3)` | 21 | 10 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM002 | DECORATOR_MEMORY | `inverter_inserted` | `None` | `inverter: flip_hold(left_hand, defaultgripper)` | 22 | 1 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM003 | DECORATOR_MEMORY | `inverter_inserted` | `None` | `inverter: flip_hold(left_hand, clampgripper)` | 22 | 1 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM005 | DECORATOR_MEMORY | `inverter_inserted` | `None` | `inverter: flip_hold(left_hand, clampgripper)` | 22 | 1 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM008 | DECORATOR_MEMORY | `inverter_removed` | `precondition: hold(defaultgripper, shaft3)` | `inverter: not_yet_shaft3` | 22 | 10 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM018 | DECORATOR_MEMORY | `memory_substitution` | `precondition: is_empty(clampgripper)` | `sequence: insert(left_hand, clampgripper, shaft1, gearbase_hole1)` | 22 | 9 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |
| DM019 | DECORATOR_MEMORY | `memory_substitution` | `precondition: is_empty(clampgripper)` | `sequence: screw(left_hand, clampgripper, lampbulb, lampbase)` | 22 | 9 | `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` |

## K2. Three smallest: ['DP009', 'DP010', 'DP012']
Full tree outlines, failing ticks, gaps, contracts, hyp AC/replay tables, step16 roots → JSON `K2.scenarios` (long).

### DP009
```
selector: insert(left_hand, outwardgripper, gear3, shaft3)
  target: is_inserted_to(gear3, shaft3)
  sequence: insert(left_hand, outwardgripper, gear3, shaft3)
    selector: pick_up(left_hand, outwardgripper, gear3)
      target: hold(outwardgripper, gear3)
      sequence: pick_up(left_hand, outwardgripper, gear3)
        precondition: is_empty(outwardgripper)
        precondition: hold(left_hand, outwardgripper)
        action: pick_up(left_hand, outwardgripper, gear3)
    action: insert(left_hand, outwardgripper, gear3, shaft3)
```
- failed node / oracle: `precondition: hold(left_hand, outwardgripper)` / `selector: change_tool(left_hand, clampgripper, outwardgripper)`
- gap_type: `UNSATISFIED_REQUIREMENT`
- step16 root: `semantic:H1:MISSING_BEHAVIOR_CANDIDATE` (BT_STRUCTURE)
- hypotheses: 8 (AC/replay detail in JSON)

### DP010
```
selector: insert(left_hand, parallelgripper, gear1, shaft1)
  target: is_inserted_to(gear1, shaft1)
  sequence: insert(left_hand, parallelgripper, gear1, shaft1)
    selector: pick_up(left_hand, parallelgripper, gear1)
      target: hold(parallelgripper, gear1)
      sequence: pick_up(left_hand, parallelgripper, gear1)
        precondition: is_empty(parallelgripper)
        precondition: hold(left_hand, parallelgripper)
        action: pick_up(left_hand, parallelgripper, gear1)
    action: insert(left_hand, parallelgripper, gear1, shaft1)
```
- failed node / oracle: `precondition: hold(left_hand, parallelgripper)` / `selector: change_tool(left_hand, outwardgripper, parallelgripper)`
- gap_type: `UNSATISFIED_REQUIREMENT`
- step16 root: `semantic:H1:MISSING_BEHAVIOR_CANDIDATE` (BT_STRUCTURE)
- hypotheses: 8 (AC/replay detail in JSON)

### DP012
```
selector: insert(left_hand, outwardgripper, gear3, shaft3)
  target: is_inserted_to(gear3, shaft3)
  sequence: insert(left_hand, outwardgripper, gear3, shaft3)
    selector: pick_up(left_hand, outwardgripper, gear3)
      target: hold(outwardgripper, gear3)
      sequence: pick_up(left_hand, outwardgripper, gear3)
        precondition: is_empty(outwardgripper)
        precondition: hold(left_hand, outwardgripper)
        action: pick_up(left_hand, outwardgripper, gear3)
    action: insert(left_hand, outwardgripper, gear3, shaft3)
```
- failed node / oracle: `precondition: hold(left_hand, outwardgripper)` / `selector: change_tool(left_hand, defaultgripper, outwardgripper)`
- gap_type: `UNSATISFIED_REQUIREMENT`
- step16 root: `semantic:H1:MISSING_BEHAVIOR_CANDIDATE` (BT_STRUCTURE)
- hypotheses: 8 (AC/replay detail in JSON)

## K3. hold(left_hand, parallelgripper)
- **DP018**: subject `precondition: hold(left_hand, parallelgripper)`, strict `CORRECT`, primary `semantic:H8:UNEXPECTED_STRUCTURE_CANDIDATE`, repair `{'repair_applied': 'True', 'remedy_kind': 'REMOVE_NODE', 'repair_mission_outcome': 'success', 'remedy_matched_ground_truth': 'exact_match'}`
- **IS002**: subject `hold(left_hand, parallelgripper)`, strict `CORRECT`, primary `semantic:H8:WRONG_INITIAL_STATE`, repair `{'repair_applied': 'True', 'remedy_kind': 'STATE_INITIALIZATION_REPAIR', 'repair_mission_outcome': 'success', 'remedy_matched_ground_truth': 'exact_match'}`
- **IS008**: subject `hold(left_hand, parallelgripper)`, strict `MULTIPLE`, primary `MULTIPLE`, repair `{'repair_applied': 'True', 'remedy_kind': 'REACHABILITY_REPAIR', 'repair_mission_outcome': 'success', 'remedy_matched_ground_truth': 'exact_match'}`
- **SM002**: subject `precondition: hold(left_hand, parallelgripper)`, strict `CORRECT`, primary `semantic:H8:PARAMETER_GROUNDING_MISMATCH`, repair `{'repair_applied': 'True', 'remedy_kind': 'REBIND_PARAMETER', 'repair_mission_outcome': 'success', 'remedy_matched_ground_truth': 'exact_match'}`

## K4. Draft DP1 (lamp + deleted change_tool + hold outwardgripper)
Matches: [
  {
    "corpus": "closed_loop_120",
    "scenario_id": "DP002",
    "base_tree_id": "GEAR_R01",
    "fault_type": "missing_behavior",
    "oracle_causal_subject": "action: change_tool(left_hand, outwardgripper, clampgripper)",
    "strict_bucket": "CORRECT",
    "mutation_operator": "delete_subtree",
    "match_notes": "LAMP base + change_tool deletion/missing + hold(left_hand, outwardgripper) in oracle/mutation/scenario blob"
  },
  {
    "corpus": "closed_loop_120",
    "scenario_id": "DP003",
    "base_tree_id": "GEAR_R03",
    "fault_type": "missing_behavior",
    "oracle_causal_subject": "action: change_tool(left_hand, clampgripper, outwardgripper)",
    "strict_bucket": "CORRECT",
    "mutation_operator": "delete_subtree",
    "match_notes": "LAMP base + change_tool deletion/missing + hold(left_hand, outwardgripper) in oracle/mutation/scenario blob"
  },
  {
    "corpus": "closed_loop_120",
    "scenario_id": "DP004",
    "base_tree_id": "GEAR_R04",
    "fault_type": "missing_behavior",
    "oracle_causal_subject": "action: change_tool(left_hand, clampgripper, outwardgripper)",
    "strict_bucket": "CORRECT",
    "mutation_operator": "delete_subtree",
    "match_notes": "LAMP base + change_tool deletion/missing + hold(left_hand, outwardgripper) in oracle/mutation/scenario blob"
  },
  {
    "corpus": "closed_loop_120",
    "scenario_id": "DP007",
    "base_tree_id": "GEAR_R05",
    "fault_type": "missing_behavior",
    "oracle_causal_subject": "action: change_tool(left_hand, clampgripper, outwardgripper)",
    "strict_bucket": "MULTIPLE",
    "mutation_operator": "delete_subtree",
    "match_notes": "LAMP base + change_tool deletion/missing + hold(left_hand, outwardgripper) in oracle/mutation/scenario blob"
  },
  {
    "corpus": "closed_loop_120",
    "scenario_id": "DP009",
    "base_tree_id": "GEAR_R05",
    "fault_type": "missing_prerequisite_subtree",
    "oracle_causal_subject": "selector: change_tool(left_hand, clampgripper, outwardgripper)",
    "strict_bucket": "CORRECT",
    "mutation_operator": "delete_subtree",
    "match_notes": "LAMP base + change_tool deletion/missing + hold(left_hand, outwardgripper) in oracle/mutation/scenario blob"
  },
  {
    "corpus": "closed_loop_120",
    "scenario_id": "DP012",
    "base_tree_id": "GEAR_R09",
    "fault_type": "missing_prerequisite_subtree",
    "oracle_causal_subject": "selector: change_tool(left_hand, defaultgripper, outwardgripper)",
    "strict_bucket": "CORRECT",
    "mutation_operator": "delete_subtree",
    "match_notes": "LAMP base + change_tool deletion/missing + hold(left_hand, outwardgripper) in oracle/mutation/scenario blob"
  },
  {
    "corpus": "closed_loop_120",
    "scenario_id": "DP013",
    "base_tree_id": "LAMP_R02",
    "fault_type": "missing_prerequisite_subtree",
    "oracle_causal_subject": "selector: change_tool(left_hand, inwardgripper, outwardgripper)",
    "strict_bucket": "CORRECT",
    "mutation_operator": "delete_subtree",
    "match_notes": "LAMP base + change_tool deletion/missing + hold(left_hand, outwardgripper) in oracle/mutation/scenario blob"
  }
]
Best match: `{'corpus': 'closed_loop_120', 'scenario_id': 'DP013', 'base_tree_id': 'LAMP_R02', 'fault_type': 'missing_prerequisite_subtree', 'oracle_causal_subject': 'selector: change_tool(left_hand, inwardgripper, outwardgripper)', 'strict_bucket': 'CORRECT', 'mutation_operator': 'delete_subtree', 'match_notes': 'LAMP base + change_tool deletion/missing + hold(left_hand, outwardgripper) in oracle/mutation/scenario blob'}`

---

# Part L — Per-scenario quantities (120 positives)

## L1

| quantity | min | median | max |
| --- | ---: | ---: | ---: |
| gaps | 0 | 3.0 | 757 |
| hypotheses | 0 | 8.0 | 163 |
| replays | 0 | 0.0 | 3 |
Max gaps scenario: `SM011`; max hyps: `SM011`.

## L2. validation_method on strict CORRECT

| validation_method | n |
| --- | ---: |
| `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` | 57 |
| `MULTI_STEP_CONTRACT_SIMULATION` | 24 |
| `STRUCTURAL_COUNTERFACTUAL` | 3 |
n_correct=84

## L3. Wall time
Recorded in `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/RESULTS_v13_seed0.csv` · sha256 `786144e83964366a880cbe86146e91777d3fce0ec55183c4a59a58572162479a` · unit: 138 rows · **transcribed**, field `wall_clock_seconds`.
Over 120 positives: min=0.023, median=0.1155, max=111.155 seconds.
Run-level elapsed_seconds=405.55.

---

*End of THESIS_PULL_05.md. Long listings live in THESIS_PULL_05.json.*
