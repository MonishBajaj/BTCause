# 02 — System architecture

Status labels: **implemented** (code exists and the headline diagnosis run executed it), **disabled in the headline run** (code exists, provenance says it did not run), **partial**, **proposed** (documented design without a completed result).

Headline diagnosis configuration, transcribed from `THESIS_PULL_05` and `closed_loop_120_run/RUN_PROVENANCE.json` sha256 `e52c7c4e95d4e59a72227f952185f3cf30b1e9f51fac7bb13576b7e053596210`:

`v13+H4+B2_REMEDY+J1+K1+L1+L3+I2+M2+L3S+CE+P2+P2S+Q1+R1+Q1R+A9C+S1+S2+S3+T1+T1H+H2T+U1+L4+U2+W1+X1A+X1C+X2+X2A (H5 off, I1 off, L2 off)`

Python recorded on that provenance: 3.12.3. Platform: `Linux-7.0.0-31-generic-x86_64-with-glibc2.39`. `PYTHONHASHSEED` in that file: null. Git: `coral_pipeline:19e1815a53e27d7caddd7443eaab2d6a7dba3870`.

## Execution order

Orchestration recorded in `THESIS_PULL_05` Part A: `run_v13.py` → `run_btrace_on_kios_trace` → `ProvenanceBTRACERunner.run` → `export_btrace_step_artifacts`.

| stage | module | entry | artifact | headline run |
| --- | --- | --- | --- | --- |
| 0 | `coral_pipeline/btrace/integrations/generic_runtime_pipeline.py` | metadata assembly in `export_btrace_step_artifacts` | `step0_metadata.json` | ran |
| 1 | KIOS capture, then export | tick capture | `step1_tick_capture.json` | ran |
| 2 | `btrace/step2_temporal_analysis/temporal_analyzer.py` | `TemporalAnalyzer.analyze_patterns` / `detect_changepoints` | `step2_temporal_analysis.json` | ran |
| 3 | `btrace/step3_causal_graph/graph_builder.py` | `CausalGraphBuilder.build` | `step3_causal_graph.json` | ran |
| 4 | `btrace/step4_causality_testing/halpern_pearl.py` | `HalpernPearlTester.test_all_candidates` | `step4_causality_testing.json` | ran |
| 5 | `btrace/step5_explanation/explainer.py` | `Explainer.explain_mission` | `step5_explanation.json`, placeholder `step5_llm_report.md` | ran; LLM writer off |
| 6 | `btrace/step6_merit/scorer.py` | `MERITScorer.score` | `step6_merit.json` | ran |
| 7 | `btrace/step7_visualizer/replay_builder.py` | `build_replay_payload` | `step7_replay.json/html` | **disabled** (`skip_step7_replay: true`) |
| 8 | `btrace/shared/semantic_capabilities.py`, `behavior_contract.py` | `detect_semantic_capabilities` / `collect_contracts` | `step8_semantics.json` | ran |
| 9 | `btrace/shared/causal_gap_analyzer.py` | `CausalGapAnalyzer.analyze` | `step9_causal_gaps.json` | ran |
| 9b | `btrace/shared/failure_directed_dependency_trace.py` | `FailureDirectedDependencyTracer.trace` | `step9b_...json` | **disabled** (`BTRACE_DEPENDENCY_TRACING_V2` unset) |
| 10 | `btrace/shared/requirement_graph.py` | `RequirementGraphBuilder.build` | `step10_requirement_graph.json` | ran |
| 11 | `btrace/shared/semantic_fault.py` | `SemanticHypothesisAnalyzer.generate` | `step11_semantic_hypotheses.json` | ran |
| 12 | `btrace/shared/semantic_counterfactual.py` | `SemanticCounterfactualEngine.evaluate_all` | `step12_semantic_counterfactuals.json` | ran |
| 13 | `btrace/shared/semantic_causality.py` | `SemanticActualCauseAnalyzer.analyze` | `step13_semantic_actual_causes.json` | ran |
| 15b | `btrace/shared/counterfactual_escalation.py` | `CounterfactualEscalationAnalyzer.analyze` | `step15b_counterfactual_escalation.json` | ran |
| 14 | `btrace/shared/causal_evidence.py` | `CausalEvidenceReconciler.build` | `step14_causal_evidence_ledger.json` | ran |
| 15 | `btrace/shared/executable_replay.py` | `ExecutableReplayAnalyzer.analyze` | `step15_executable_replay.json` | ran |
| 16 | `btrace/shared/final_causal_diagnosis.py` | `FinalCausalDiagnosisSynthesizer.synthesize` | `step16_final_causal_diagnosis.json` | ran |

Stage numbers 15b then 14 then 15 are the implemented order, not a typo. Repair is a separate process after stage 16. It reads the diagnosis package and does not rerun stages 2–16 unless a closed loop feeds a new tree back in.

## Two tracks and the merge

- Statistical track: stages 2–6. Legacy Step-4 HP is a structural but-for test over failure nodes. Its AC3 is constant true (`semantic_causality.py` module comment, lines 14–29).
- Semantic track: stages 8–13. This is the track that lifts behavior-contract hypotheses and applies `BTRACE_SEMANTIC_HP_2015_ADAPTED`.
- Merge: stage 14, `CausalEvidenceReconciler.build` (`causal_evidence.py`, build method transcribed in `THESIS_PULL_05` around the pull's citation of lines 305–341). A semantic row enters the cause ledger only when `is_actual_cause and ac1_passed and ac2_passed and ac3_passed`. Others go to `inconclusive`.
- Selection: stage 16. Ancestry first (eligible cause with an eligible ancestor is not a root). Then the rule list in `THESIS_PULL_07`. The headline run used the legacy disqualifier in `final_causal_diagnosis.py` lines 1824–1835, not `synthesis_eligibility.py` v2 (`THESIS_PULL_06`).

Diagnosis LLM: `closed_loop_120_run` step0 has `llm_enabled=False`. `openai_api_key` is absent, so `LLMReportWriter` is not called (`THESIS_PULL_05` Part J). `step5_llm_report.md` is a placeholder.

## Component status

| component | status | where |
| --- | --- | --- |
| Main diagnosis entry | implemented | `ProvenanceBTRACERunner.run` in `coral_pipeline/btrace/runner.py`. Headline batch driver is `run_v13.py` (path as named in pull 05). |
| Execution trace collection | implemented | KIOS symbolic runner writes the failed trace; stage 1 exports ticks, node status, and blackboard deltas. |
| Temporal analysis | implemented, not the selector | Stage 2 PrefixSpan / changepoint products are artifacts. They do not choose the stage-16 root. |
| Causal graph | implemented, statistical track | `CausalGraphBuilder.build`. |
| Behavior contracts | implemented | Stage 8 `collect_contracts`. Domain actions come from `kios-main/data/world_definition.json` sha256 `9e6144eae366b6148eccb4c1405cef0b0cc73fec12d836b3e76220ea1a143fa8` (`THESIS_PULL_01` Part B). |
| Causal gaps | implemented | `CausalGapAnalyzer.analyze`. Gap type used by baseline B1 is `UNSATISFIED_REQUIREMENT`. |
| Requirement graph | implemented | `RequirementGraphBuilder.build`. |
| Hypothesis generation | implemented | `SemanticHypothesisAnalyzer.generate`. Seventeen replay kinds are mapped; see pull 05 Part F. |
| AC1 and AC2 | implemented, adapted | `SemanticActualCauseAnalyzer` in `semantic_causality.py`. AC2(b) sufficiency is **not implemented** (module lines 26–27 and 617–620 of the pull transcription). |
| AC3 | partial | Semantic `_ac3` (`semantic_causality.py:1476-1498`) tests subset minimality only when the lifted variable list has length greater than 1. Length ≤ 1 returns `True` immediately. Legacy Step-4 sets AC3 true without a test. |
| Counterfactual simulation | implemented, symbolic | `SemanticCounterfactualEngine.evaluate_all`. Success criterion used by semantic AC2 is mission outcome SUCCESS / Phase-10 `PREVENTS_FAILURE`. |
| Executable replay | implemented for some methods | `ExecutableReplayAnalyzer.analyze`. `needs_replay` (`causal_evidence.py`, pull 05 Part H) skips replay when the method is already `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN` or executable evidence. |
| Evidence ledger | implemented | `CausalEvidenceReconciler.build`. |
| Root selection | implemented | `FinalCausalDiagnosisSynthesizer.synthesize`. Fire counts: pull 07. |
| Repair generation | implemented, configuration-dependent | Typed appliers. Flags-off kinds that can be applied: `INSERT_BEHAVIOR`, `REPLACE_BEHAVIOR`, `REMOVE_NODE`, `ORDER_REPAIR`, `WRAP_INVERTER`, `UNWRAP_INVERTER` (pull 05). z345 adds `REBIND_PARAMETER`, `SET_SEQUENCE_MEMORY`, `STATE_INITIALIZATION_REPAIR`. |
| Repair application | implemented | Deterministic applier, or gpt-4o in closed-loop arms. |
| Validation and sidestep class | implemented | V3 addresses-fault gate. A sidestep reaches the goal and fails V3. |

## Active versus disabled flags in the headline diagnosis

On, as named by the overlay string: H4, B2_REMEDY, J1, K1, L1, L3, I2, M2, L3S, CE, P2, P2S, Q1, R1, Q1R, A9C, S1, S2, S3, T1, T1H, H2T, U1, L4, U2, W1, X1A, X1C, X2, X2A, plus the longer explicit on-list in `THESIS_PULL_01` Part A5 (A2, A4, A6, A7, A8, A9B, and the rest of that 50-flag list).

Explicitly off in that same snapshot (13): A1, A3, A5, A9, D1A, H5, I1, L2, M1, N1, P1, SKIP_STEP7, T2.

**No Y or Z flag is on during diagnosis or during flags-off repair.** Y1, Y2, Z1, Z3, Z4, Z5 are the z345 repair-applier stack only. They do not change the 84 strict-correct diagnoses (`THESIS_PULL_04` Part B3).

Stage 7 and stage 9b are off, as in the table above.

`THESIS_PULL_09` documents `confidence_layer.py` as a ranking over an existing package. It is not part of the sealed 120-scenario scoring path. Status: **implemented code, not a headline metric**.

## Data exchanged

```
faulted tree + initial world + tick trace
  -> stage 1 records
  -> stages 2-6 statistical artifacts (patterns, graph, legacy HP rows, MERIT)
  -> stages 8-11 contracts, gaps, requirement graph, typed hypotheses
  -> stage 12 counterfactual outcome per hypothesis
  -> stage 13 AC1/AC2/AC3 and responsibility
  -> stage 15b escalation notes
  -> stage 14 ledger (causes vs inconclusive) + ancestry
  -> stage 15 replay confirmation where needs_replay is true
  -> stage 16 primary / alternatives / UNKNOWN / MULTIPLE
  -> repair selector reads intervention kind and role
  -> applier or LLM writes a new tree
  -> symbolic mission replay
  -> V3: goal reached and fault addressed, or sidestep, or escalate
```

Closed loop LA/LB replaces the tree and can call the model again. Deterministic D1 stops at one attempt and cannot call a model (`ModelCallAttempted` monkeypatch; calls recorded as 0).
