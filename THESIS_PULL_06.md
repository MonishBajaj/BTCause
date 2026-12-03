# THESIS_PULL_06 — method-section follow-up (read-only)

Generated 2026-10-19. Read-only. No model calls, no code changes, no reruns, no new flags.

Long listings: `THESIS_PULL_06.json`. Configuration: `closed_loop_120_run/diagnosis/`.
- Overlay: `v13+H4+B2_REMEDY+J1+K1+L1+L3+I2+M2+L3S+CE+P2+P2S+Q1+R1+Q1R+A9C+S1+S2+S3+T1+T1H+H2T+U1+L4+U2+W1+X1A+X1C+X2+X2A (H5 off, I1 off, L2 off)`
- Provenance: `coral_pipeline/btrace_outputs/closed_loop_120_run/RUN_PROVENANCE.json` · sha256 `e52c7c4e95d4e59a72227f952185f3cf30b1e9f51fac7bb13576b7e053596210` · unit: 1 provenance · **transcribed**

---

## 0. Gate

**Status: PASS.**

| check | result |
| --- | --- |
| manifest | `coral_pipeline/btrace_outputs/closed_loop_120/FREEZE_MANIFEST.json` |
| manifest sha256 | `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` |
| recorded combined_hash | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| recomputed | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| match | **True** |

---

# 1. DP009 root selection (AC1∧AC2 hypotheses)

Artifacts: `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/DP009/step16_final_causal_diagnosis.json` · sha256 `b60bcd0043053ab15f51ad6c65c184a1d04301740bda8bc1e756548f82be8762` · unit: 1 diagnosis · **transcribed**; step13/14 in JSON.
Primary: `semantic:H1:MISSING_BEHAVIOR_CANDIDATE`.
**n AC1∧AC2 = 3** (H1, H7, H8).

### H1:MISSING_BEHAVIOR_CANDIDATE (MISSING_BEHAVIOR_CANDIDATE)
- AC1/AC2/AC3: True/True/True; causal_status=`ACTUAL_CAUSE`
- ledger ancestry: `[]`; position=`UPSTREAM`
- selection_trace **decision**=`root_candidate` · **reason**=`eligible actual cause; admissible; no eligible ancestor` · details=`{"replay": "CONFIRMS_SYMBOLIC_CAUSE", "execution_validation": "CONFIRMED", "position": "UPSTREAM"}`
  (recording fields: `decision`, `reason`, `details` in `selection_trace[]`)
- selection_trace **decision**=`primary` · **reason**=`unique root candidate` · details=`{"validation_class": "EXECUTABLE_REPLAY_CONFIRMED"}`
  (recording fields: `decision`, `reason`, `details` in `selection_trace[]`)

### H7:STATE_REQUIREMENT_FAILURE (STATE_REQUIREMENT_FAILURE)
- AC1/AC2/AC3: True/True/True; causal_status=`ACTUAL_CAUSE`
- ledger ancestry: `['semantic:H1:MISSING_BEHAVIOR_CANDIDATE']`; position=`INTERMEDIATE`
- selection_trace **decision**=`non_root` · **reason**=`eligible but has eligible ancestor(s)` · details=`{"ancestors": ["semantic:H1:MISSING_BEHAVIOR_CANDIDATE"], "position": "INTERMEDIATE"}`
  (recording fields: `decision`, `reason`, `details` in `selection_trace[]`)
- selection_trace **decision**=`intermediate` · **reason**=`eligible descendant of root candidate / intermediate position` · details=`{"ancestors": ["semantic:H1:MISSING_BEHAVIOR_CANDIDATE"]}`
  (recording fields: `decision`, `reason`, `details` in `selection_trace[]`)

### H8:WRONG_INITIAL_STATE (WRONG_INITIAL_STATE)
- AC1/AC2/AC3: True/True/True; causal_status=`ACTUAL_CAUSE`
- ledger ancestry: `[]`; position=`UPSTREAM`
- selection_trace **decision**=`root_candidate` · **reason**=`eligible actual cause; admissible; no eligible ancestor` · details=`{"replay": "CONFIRMS_SYMBOLIC_CAUSE", "execution_validation": "CONFIRMED", "position": "UPSTREAM"}`
  (recording fields: `decision`, `reason`, `details` in `selection_trace[]`)
- selection_trace **decision**=`q1_deferred_to_missing_behavior_root` · **reason**=`MISSING_BEHAVIOR(change_tool) already a root; WRONG_INITIAL_STATE kept in package only` · details=`{"mb_root_ids": ["semantic:H1:MISSING_BEHAVIOR_CANDIDATE"]}`
  (recording fields: `decision`, `reason`, `details` in `selection_trace[]`)
- selection_trace **decision**=`alternative` · **reason**=`eligible actual cause not on selected primary causal chain` · details=`{}`
  (recording fields: `decision`, `reason`, `details` in `selection_trace[]`)

Full `selection_trace` → JSON `Q1.full_selection_trace`.

---

# 2. Which disqualifier path ran

**Ran: `legacy path in final_causal_diagnosis.py (lines 1824-1835)`.**
Did not run: `synthesis_eligibility.py v2_root_eligibility_for_synthesis (lines ~478-492)`.

Chooser:

`coral_pipeline/btrace/runner.py:420-424` · sha256 `fe4e697ab055caa24f1d96c85ad122c6220eb66cb1b6bdf2339855f014b1f5bc`

```
        final_diagnosis = FinalCausalDiagnosisSynthesizer().synthesize(
            causal_evidence_ledger,
            hypotheses=semantic_hypotheses,
            mission_failure=(btrace_outcome != "SUCCESS"),
            v2_active=is_dependency_tracing_v2_active(),
```

Branch:

`coral_pipeline/btrace/shared/final_causal_diagnosis.py:1813-1835` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871`

```
        v2_ctx = None
        if v2_active:
            from btrace.shared.synthesis_eligibility import (
                CAUSAL_CANDIDATE,
                v2_root_eligibility_for_synthesis,
            )

            eligibility, v2_ctx = v2_root_eligibility_for_synthesis(ledger, entries, hypotheses)
            preserved_labels = {CAUSAL_CANDIDATE, ELIG_SUBSUMED, ELIG_FACTUALLY_INCONSISTENT}
        else:
            preserved_labels = set()
            eligibility: Dict[str, str] = {}
            for entry in entries:
                if entry.admissibility == EXPLANANDUM_EXCLUDED:
                    eligibility[entry.cause_id] = ELIG_EXPLANANDUM
                elif not entry.actual_cause:
                    eligibility[entry.cause_id] = ELIG_NOT_ACTUAL
                elif entry.admissibility != ADMISSIBLE:
                    eligibility[entry.cause_id] = ELIG_INADMISSIBLE
                elif _is_replay_contradicted(entry):
                    eligibility[entry.cause_id] = ELIG_REPLAY_CONTRADICTED
                else:
                    eligibility[entry.cause_id] = ELIGIBLE
```

Flag function:

`coral_pipeline/btrace/shared/dependency_tracing_mode.py:29-47` · sha256 `73a491b526657b6bfbac1d530b8b5efe5dfcd313ebc4f157f006e8746d1785ae`

```
def get_dependency_tracing_v2_mode(
    default: DependencyTracingV2Mode = DependencyTracingV2Mode.OFF,
) -> DependencyTracingV2Mode:
    raw = (os.environ.get(_ENV_KEY) or "").strip().upper()
    if not raw:
        return default
    try:
        return DependencyTracingV2Mode(raw)
    except ValueError as exc:
        raise ValueError(
            f"invalid {_ENV_KEY}={raw!r}; allowed: OFF, ACTIVE"
        ) from exc


def is_dependency_tracing_v2_active(
    mode: Optional[DependencyTracingV2Mode] = None,
) -> bool:
    resolved = mode if mode is not None else get_dependency_tracing_v2_mode()
    return resolved == DependencyTracingV2Mode.ACTIVE
```


Flag values: `{'BTRACE_DEPENDENCY_TRACING_V2': 'absent from env_flags (default OFF)', 'is_dependency_tracing_v2_active()': False, 'v2_active_passed_to_synthesize': False, 'evidence': 'BTRACE_DEPENDENCY_TRACING_V2 not in closed_loop_120_run RUN_PROVENANCE.env_flags; step9b absent; step16 evidence_summary lacks v2_root_eligibility key', 'evidence_summary_keys': ['causal_disambiguation', 'co_roots', 'eligible_logical_causes', 'evidence_order_for_equivalence_only', 'explanandum_excluded', 'policy', 'replay_contradicted', 'root_candidates'], 'v2_root_eligibility_in_evidence_summary': False}`

---

# 3. DP018 full record

Oracle: `blocking_prerequisite` / `insert_blocking_precondition` · subject `precondition: hold(left_hand, parallelgripper)` · `coral_pipeline/btrace_outputs/closed_loop_120/scenarios/DP018/oracle.json` · sha256 `3df5da6ef420bc457018e7f2c660a32900333de2ffca819caf8e03be7ec4bebf` · unit: 1 oracle · **transcribed**
Failed node: `precondition: hold(left_hand, parallelgripper)`.

Failing tick, gaps, full hyp AC/replay table, step16 root → JSON `Q3` (long).

### Hypotheses mentioning hold(left_hand, parallelgripper)
- `H1:MISSING_BEHAVIOR_CANDIDATE` type=`MISSING_BEHAVIOR_CANDIDATE` subject=`change_tool`
  AC1/2/3=True/False/False; causal_status=`NOT_ACTUAL_CAUSE`; replay=`None`
  selection_trace=[]; in_primary=False
- `H2:MISSING_BEHAVIOR_CANDIDATE` type=`MISSING_BEHAVIOR_CANDIDATE` subject=`detach`
  AC1/2/3=True/False/False; causal_status=`INCONCLUSIVE`; replay=`None`
  selection_trace=[]; in_primary=False
- `H3:MISSING_BEHAVIOR_CANDIDATE` type=`MISSING_BEHAVIOR_CANDIDATE` subject=`load_tool`
  AC1/2/3=True/False/False; causal_status=`NOT_ACTUAL_CAUSE`; replay=`None`
  selection_trace=[]; in_primary=False
- `H4:MISSING_BEHAVIOR_CANDIDATE` type=`MISSING_BEHAVIOR_CANDIDATE` subject=`pull`
  AC1/2/3=True/False/False; causal_status=`INCONCLUSIVE`; replay=`None`
  selection_trace=[]; in_primary=False
- `H5:MISSING_BEHAVIOR_CANDIDATE` type=`MISSING_BEHAVIOR_CANDIDATE` subject=`unscrew`
  AC1/2/3=True/False/False; causal_status=`INCONCLUSIVE`; replay=`None`
  selection_trace=[]; in_primary=False
- `H6:REACHABILITY_CANDIDATE` type=`REACHABILITY_CANDIDATE` subject=`pick_up`
  AC1/2/3=True/False/False; causal_status=`INCONCLUSIVE`; replay=`None`
  selection_trace=[]; in_primary=False
- `H7:STATE_REQUIREMENT_FAILURE` type=`STATE_REQUIREMENT_FAILURE` subject=`hold(left_hand, parallelgripper)`
  AC1/2/3=True/False/False; causal_status=`NOT_ACTUAL_CAUSE`; replay=`None`
  selection_trace=[]; in_primary=False
- `H8:UNEXPECTED_STRUCTURE_CANDIDATE` type=`UNEXPECTED_STRUCTURE_CANDIDATE` subject=`precondition: hold(left_hand, parallelgripper)`
  AC1/2/3=True/True/True; causal_status=`ACTUAL_CAUSE`; replay=`None`
  selection_trace=[{'cause_id': 'semantic:H8:UNEXPECTED_STRUCTURE_CANDIDATE', 'decision': 'root_candidate', 'reason': 'eligible actual cause; admissible; no eligible ancestor', 'details': {'replay': 'REPLAY_RESOLVED_SYMBOLIC_UNKNOWN', 'execution_validation': 'NOT_ATTEMPTED', 'position': 'UPSTREAM'}}, {'cause_id': 'semantic:H8:UNEXPECTED_STRUCTURE_CANDIDATE', 'decision': 'primary', 'reason': 'unique root candidate', 'details': {'validation_class': 'UNRESOLVED'}}]; in_primary=True

### Repair — flags off (`deterministic_only_120/z345_arms/off`)
- YZ flags present: `{}`
- applied edit chosen: `{'kind': 'REMOVE_NODE', 'node_id': 'bt:/1/0', 'role': 'confirmed', 'hypothesis_id': 'H8:UNEXPECTED_STRUCTURE_CANDIDATE', 'rank': 1, 'world_direct': False}`
- proposal_diff removed/added: `[{'node_id': 'bt:/1/2/0', 'name': 'target: hold(defaultgripper, chairleg1)'}, {'node_id': 'bt:/1/2/1', 'name': 'sequence: pick_up(left_hand, defaultgripper, chairleg1)'}, {'node_id': 'bt:/1/2/1/0', 'name': 'precondition: is_empty(defaultgripper)'}, {'node_id': 'bt:/1/2/1/1', 'name': 'precondition: hold(left_hand, defaultgripper)'}, {'node_id': 'bt:/1/2/1/2', 'name': 'action: pick_up(left_hand, defaultgripper, chairleg1)'}, {'node_id': 'bt:/1/3', 'name': 'action: screw(left_hand, defaultgripper, chairleg1, chairseatthread1)'}]` / `[{'node_id': 'bt:/1/1/0', 'name': 'target: hold(defaultgripper, chairleg1)'}, {'node_id': 'bt:/1/1/1', 'name': 'sequence: pick_up(left_hand, defaultgripper, chairleg1)'}, {'node_id': 'bt:/1/1/1/0', 'name': 'precondition: is_empty(defaultgripper)'}, {'node_id': 'bt:/1/1/1/1', 'name': 'precondition: hold(left_hand, defaultgripper)'}, {'node_id': 'bt:/1/1/1/2', 'name': 'action: pick_up(left_hand, defaultgripper, chairleg1)'}]`
- goal_reached: **True**; outcome_label: `VALIDATED_ON_DIAGNOSED_CAUSE`
- V3 benchmark: **ADDRESSED**; deployment: **ADDRESSED**
- sources: `coral_pipeline/btrace_outputs/deterministic_only_120/z345_arms/off/scenarios/DP018/D1/attempt_1/v3.json` · sha256 `585b10c4721dbc243dda5fb123a04669f880074825280b6c3edab8f2925a1314` · unit: 1 v3 · **transcribed**; `coral_pipeline/btrace_outputs/deterministic_only_120/z345_arms/off/scenarios/DP018/D1/attempt_1/edit_selection.json` · sha256 `aee512ce89483ce322f8ec38721e69427640a3cafeb0f832eaa17d762ea4ffd4` · unit: 1 edit_selection · **transcribed**; `coral_pipeline/btrace_outputs/deterministic_only_120/z345_arms/off/scenarios/DP018/D1/summary.json` · sha256 `26c205ff20ee07c74cb95ce61869ffd3b723554639144f6ba10ad3b5315e8852` · unit: 1 summary · **transcribed**

### Repair — z345 (`deterministic_only_120/z345_arms/z345`)
- YZ flags present: `{'BTRACE_Y1_REBIND_APPLIER': '1', 'BTRACE_Y2_PRECONDITION_REBIND_TARGET': '1', 'BTRACE_Z1_INSERT_LOCATOR': '1', 'BTRACE_Z3_INITIAL_STATE_SWAP': '1', 'BTRACE_Z4_WORLD_STATE_ROLE_FALLBACK': '1', 'BTRACE_Z5_SET_MEMORY_APPLIER': '1'}`
- applied edit chosen: `{'kind': 'REMOVE_NODE', 'node_id': 'bt:/1/0', 'role': 'confirmed', 'hypothesis_id': 'H8:UNEXPECTED_STRUCTURE_CANDIDATE', 'rank': 1, 'world_direct': False}`
- proposal_diff removed/added: `[{'node_id': 'bt:/1/2/0', 'name': 'target: hold(defaultgripper, chairleg1)'}, {'node_id': 'bt:/1/2/1', 'name': 'sequence: pick_up(left_hand, defaultgripper, chairleg1)'}, {'node_id': 'bt:/1/2/1/0', 'name': 'precondition: is_empty(defaultgripper)'}, {'node_id': 'bt:/1/2/1/1', 'name': 'precondition: hold(left_hand, defaultgripper)'}, {'node_id': 'bt:/1/2/1/2', 'name': 'action: pick_up(left_hand, defaultgripper, chairleg1)'}, {'node_id': 'bt:/1/3', 'name': 'action: screw(left_hand, defaultgripper, chairleg1, chairseatthread1)'}]` / `[{'node_id': 'bt:/1/1/0', 'name': 'target: hold(defaultgripper, chairleg1)'}, {'node_id': 'bt:/1/1/1', 'name': 'sequence: pick_up(left_hand, defaultgripper, chairleg1)'}, {'node_id': 'bt:/1/1/1/0', 'name': 'precondition: is_empty(defaultgripper)'}, {'node_id': 'bt:/1/1/1/1', 'name': 'precondition: hold(left_hand, defaultgripper)'}, {'node_id': 'bt:/1/1/1/2', 'name': 'action: pick_up(left_hand, defaultgripper, chairleg1)'}]`
- goal_reached: **True**; outcome_label: `VALIDATED_ON_DIAGNOSED_CAUSE`
- V3 benchmark: **ADDRESSED**; deployment: **ADDRESSED**
- sources: `coral_pipeline/btrace_outputs/deterministic_only_120/z345_arms/z345/scenarios/DP018/D1/attempt_1/v3.json` · sha256 `585b10c4721dbc243dda5fb123a04669f880074825280b6c3edab8f2925a1314` · unit: 1 v3 · **transcribed**; `coral_pipeline/btrace_outputs/deterministic_only_120/z345_arms/z345/scenarios/DP018/D1/attempt_1/edit_selection.json` · sha256 `aee512ce89483ce322f8ec38721e69427640a3cafeb0f832eaa17d762ea4ffd4` · unit: 1 edit_selection · **transcribed**; `coral_pipeline/btrace_outputs/deterministic_only_120/z345_arms/z345/scenarios/DP018/D1/summary.json` · sha256 `a80f561c3036ebfce8d62b591788b4264c62517f6b63d589381747a27e02df42` · unit: 1 summary · **transcribed**

Full V3 objects and closed_loop L1 parallel → JSON `Q3.repair_*`.

---

# 4. Location for missing behaviors (DP009)

**step16:** not recorded in step16 primary_root_cause (`coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/DP009/step16_final_causal_diagnosis.json` · sha256 `b60bcd0043053ab15f51ad6c65c184a1d04301740bda8bc1e756548f82be8762` · unit: 1 diagnosis · **transcribed**).
**step15 field `insertion_context`:** recorded.

```
{
  "parent_name": "sequence: pick_up(left_hand, outwardgripper, gear3)",
  "index": 1,
  "insertion_before": "precondition: hold(left_hand, outwardgripper)",
  "inserted_name": "selector: change_tool(left_hand, defaultgripper, outwardgripper)",
  "operation": "INSERT",
  "resolve_reason": "exact_or_substring_name",
  "bt_path": [
    1,
    0,
    1,
    1
  ],
  "node_id": "bt:/1/0/1/1",
  "constructed_from": "INFERRED_HYPOTHESIS",
  "not_planted_reference_restore": true
}
```

**repair package:** not recorded (validated_intervention_payload empty object; implicated_node null).
Summary: step16 diagnosis does not record insertion location; step15 records insertion_context (parent_name, index, insertion_before, bt_path, node_id); repair diagnosis_package does not carry a filled location payload for DP009

---

# 5. Multi-variable candidates (120 positives)

**Total hypotheses with len(causal_variables)>1: 3**

| hypothesis_type | n |
| --- | ---: |
| `BEHAVIOR_EFFECT_FAILURE` | 3 |

Per-hypothesis rows → JSON `Q5.per_hypothesis`.

---

# 6. Fault subtypes

Field: **`fault_subtype`** in `oracle.json`. Distinct values: **23**.

| fault_subtype | n | oracle fault_type(s) |
| --- | ---: | --- |
| `remove_initial_predicate` | 10 | `environment_state`×10 |
| `wrong_initial_hold_relation` | 10 | `wrong_initial_hold`×10 |
| `delete_prerequisite_subtree_change_tool` | 7 | `missing_prerequisite_subtree`×7 |
| `delete_producer_action` | 7 | `missing_behavior`×7 |
| `insert_blocking_precondition` | 6 | `blocking_prerequisite`×6 |
| `consumer` | 5 | `parameter_grounding`×5 |
| `decorator_parameter` | 5 | `timeout_duration`×5 |
| `memory_true_to_false` | 5 | `memory_substitution`×5 |
| `producer` | 5 | `parameter_grounding`×5 |
| `replace_action` | 5 | `behavior_substitution`×5 |
| `split_usage` | 5 | `parameter_grounding`×5 |
| `unwrap_inverter` | 5 | `inverter_removed`×5 |
| `wrap_guard_in_inverter` | 5 | `inverter_inserted`×5 |
| `action_never_completes` | 4 | `running_stall`×4 |
| `block_action` | 4 | `execution_failure`×4 |
| `change_control_flow_type` | 4 | `control_flow_substitution`×4 |
| `drop_object_removal` | 4 | `drop_object_loss`×4 |
| `insert_action_node` | 4 | `inserted_action`×4 |
| `insert_condition_before_producer` | 4 | `inserted_condition`×4 |
| `null_effect` | 4 | `effect_realization`×4 |
| `reparent_subtree` | 4 | `misplacement`×4 |
| `scheduled_state_removal` | 4 | `midrun_belief_loss`×4 |
| `swap_children` | 4 | `ordering`×4 |

---

# 7. Replay on non-escalated CORRECT roots

n CORRECT=84; n with validation_method ≠ EXECUTABLE_REPLAY_RESOLVED_UNKNOWN: **27** ({'MULTI_STEP_CONTRACT_SIMULATION': 24, 'STRUCTURAL_COUNTERFACTUAL': 3}).
Of those, matching step15 result for the chosen root: **24**.

| replay_validation | n |
| --- | ---: |
| `CONFIRMS_SYMBOLIC_CAUSE` | 23 |
| `UNSUPPORTED` | 1 |

Without matching step15 for root: **3** → ['RT001', 'RT002', 'RT004'].

---

# 8. DP013 transcription

Oracle: `{'fault_type': 'missing_prerequisite_subtree', 'fault_subtype': 'delete_prerequisite_subtree_change_tool', 'report_family': 'DEPENDENCY', 'oracle_causal_subject': 'selector: change_tool(left_hand, inwardgripper, outwardgripper)', 'base_tree_id': 'LAMP_R02'}`. Failed node: `precondition: hold(left_hand, outwardgripper)`.

### Tree outline
```
selector: place(left_hand, outwardgripper, lampshade, lampbulb)
  target: is_placed_to(lampshade, lampbulb)
  sequence: place(left_hand, outwardgripper, lampshade, lampbulb)
    selector: pick_up(left_hand, outwardgripper, lampshade)
      target: hold(outwardgripper, lampshade)
      sequence: pick_up(left_hand, outwardgripper, lampshade)
        precondition: is_empty(outwardgripper)
        precondition: hold(left_hand, outwardgripper)
        action: pick_up(left_hand, outwardgripper, lampshade)
    action: place(left_hand, outwardgripper, lampshade, lampbulb)
```

Gap type: `UNSATISFIED_REQUIREMENT` · contract behavior_id: `precondition: hold(left_hand, outwardgripper)`
step16 root: `semantic:H1:MISSING_BEHAVIOR_CANDIDATE` (BT_STRUCTURE)

| hypothesis | type | AC1 | AC2 | AC3 | causal_status | replay_validation |
| --- | --- | --- | --- | --- | --- | --- |
| `H1:MISSING_BEHAVIOR_CANDIDATE` | `MISSING_BEHAVIOR_CANDIDATE` | True | True | True | `ACTUAL_CAUSE` | `CONFIRMS_SYMBOLIC_CAUSE` |
| `H2:MISSING_BEHAVIOR_CANDIDATE` | `MISSING_BEHAVIOR_CANDIDATE` | True | False | False | `INCONCLUSIVE` | `None` |
| `H3:MISSING_BEHAVIOR_CANDIDATE` | `MISSING_BEHAVIOR_CANDIDATE` | True | False | False | `NOT_ACTUAL_CAUSE` | `None` |
| `H4:MISSING_BEHAVIOR_CANDIDATE` | `MISSING_BEHAVIOR_CANDIDATE` | True | False | False | `INCONCLUSIVE` | `None` |
| `H5:MISSING_BEHAVIOR_CANDIDATE` | `MISSING_BEHAVIOR_CANDIDATE` | True | False | False | `INCONCLUSIVE` | `None` |
| `H6:REACHABILITY_CANDIDATE` | `REACHABILITY_CANDIDATE` | True | False | False | `INCONCLUSIVE` | `None` |
| `H7:STATE_REQUIREMENT_FAILURE` | `STATE_REQUIREMENT_FAILURE` | True | True | True | `ACTUAL_CAUSE` | `CONFIRMS_SYMBOLIC_CAUSE` |
| `H8:WRONG_INITIAL_STATE` | `WRONG_INITIAL_STATE` | True | True | True | `ACTUAL_CAUSE` | `CONFIRMS_SYMBOLIC_CAUSE` |

Failing tick, full gap, full contract → JSON `Q8`.

---

*End of THESIS_PULL_06.md.*
