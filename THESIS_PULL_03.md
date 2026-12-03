# THESIS_PULL_03 — confirmation of abstract claims, read-only

Generated 2026-10-13. Read-only extraction. No model calls, no code changes, no reruns, no new flags.

Repository root: `/home/myid/mrb19097/Downloads/RE-BT-Espresso-main_fin/RE-BT-Espresso-main`

Every figure below carries: the value as found, the artifact path, the artifact sha256, the unit, and the flag configuration it was produced under. Sealed figures are transcribed. Where a value had to be computed from per-scenario rows, the entry says so and names the rows.

---

## 0. Gate — closed_loop_120 corpus hash

**Status: PASS. Extraction proceeded.**

| check | result |
| --- | --- |
| manifest | `coral_pipeline/btrace_outputs/closed_loop_120/FREEZE_MANIFEST.json` |
| manifest sha256 | `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` |
| manifest `benchmark_id` | `closed_loop_120` |
| manifest `n_scenarios` | 138 |
| recorded `per_scenario_content_hash` entries | 138 |
| scenario directories present | 138 |
| per-scenario hash mismatches | **0** |
| recorded `combined_hash` | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| recomputed `combined_hash` | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| **match** | **True** |

Algorithm as the manifest names it: sha256 over the canonical JSON of each listed file, then sha256 over the per-file map. Hashed files: `clean_tree.json`, `faulted_tree.json`, `tree_diff.json`, `mutation.json`, `oracle.json`, `ground_truth_remedy.json`, `world_initial.json`, `scenario.json`.

Manifest also records `frozen_utc` 2026-10-04T22:56:10.441524+00:00 and `git_commit` `19e1815a53e27d7caddd7443eaab2d6a7dba3870`.

---

# Part A — the 70 unrepaired scenarios (deterministic_only_120, flags off)

## A1. The 70 scenarios with no applicable edit

Source: `coral_pipeline/btrace_outputs/deterministic_only_120/SCENARIOS.csv` · sha256 `6c4d989de600105c46ebec0df57033010bb7c01a392bd673a4fed740891f6b17` · unit: 120 rows = 120 positive scenarios

- Strict verdict column: `strict_bucket (SCENARIOS.csv col 8); derived by paper_match_001.outcome_bucket, convention BTRACE-SCORE-003`
- Blocking reason column: `blocking_reason (SCENARIOS.csv col 10) == BLOCKING_REASONS.csv scenario-level primary reason`
- Flag configuration: arm **D1 (MAX=1), deterministic-only, no LLM**, `coral_pipeline/btrace_outputs/deterministic_only_120/RUN_PROVENANCE.json` sha256 `f990a720eccd578eae4ae4fa39d701cc0f3ce374e8c5cef1d720484f9ede52fd`, 55 env flags, **no Y/Z flags** (see B1).

**n = 70 scenarios.**

| scenario | family | fault type | BTCause strict | blocking reason |
| --- | --- | --- | --- | --- |
| DM011 | DECORATOR_MEMORY | `timeout_duration` | UNKNOWN | `value_underdetermined` |
| DM012 | DECORATOR_MEMORY | `timeout_duration` | UNKNOWN | `value_underdetermined` |
| DM013 | DECORATOR_MEMORY | `timeout_duration` | UNKNOWN | `value_underdetermined` |
| DM014 | DECORATOR_MEMORY | `timeout_duration` | UNKNOWN | `value_underdetermined` |
| DM015 | DECORATOR_MEMORY | `timeout_duration` | UNKNOWN | `value_underdetermined` |
| DM016 | DECORATOR_MEMORY | `memory_substitution` | CORRECT | `kind_has_no_applier` |
| DM017 | DECORATOR_MEMORY | `memory_substitution` | CORRECT | `kind_has_no_applier` |
| DM018 | DECORATOR_MEMORY | `memory_substitution` | CORRECT | `kind_has_no_applier` |
| DM019 | DECORATOR_MEMORY | `memory_substitution` | CORRECT | `kind_has_no_applier` |
| DM020 | DECORATOR_MEMORY | `memory_substitution` | CORRECT | `kind_has_no_applier` |
| DP001 | DEPENDENCY | `missing_behavior` | CORRECT | `kind_has_no_applier` |
| DP002 | DEPENDENCY | `missing_behavior` | CORRECT | `kind_has_no_applier` |
| DP003 | DEPENDENCY | `missing_behavior` | CORRECT | `kind_has_no_applier` |
| DP004 | DEPENDENCY | `missing_behavior` | CORRECT | `kind_has_no_applier` |
| DP005 | DEPENDENCY | `missing_behavior` | CORRECT | `kind_has_no_applier` |
| DP006 | DEPENDENCY | `missing_behavior` | CORRECT | `kind_has_no_applier` |
| DP007 | DEPENDENCY | `missing_behavior` | MULTIPLE | `kind_has_no_applier` |
| DP008 | DEPENDENCY | `missing_prerequisite_subtree` | MULTIPLE | `kind_has_no_applier` |
| DP009 | DEPENDENCY | `missing_prerequisite_subtree` | CORRECT | `kind_has_no_applier` |
| DP010 | DEPENDENCY | `missing_prerequisite_subtree` | CORRECT | `kind_has_no_applier` |
| DP011 | DEPENDENCY | `missing_prerequisite_subtree` | MULTIPLE | `kind_has_no_applier` |
| DP012 | DEPENDENCY | `missing_prerequisite_subtree` | CORRECT | `kind_has_no_applier` |
| DP013 | DEPENDENCY | `missing_prerequisite_subtree` | CORRECT | `kind_has_no_applier` |
| DP014 | DEPENDENCY | `missing_prerequisite_subtree` | MULTIPLE | `kind_has_no_applier` |
| IS001 | INITIAL_STATE | `wrong_initial_hold` | MULTIPLE | `selection_declined_possible_role` |
| IS007 | INITIAL_STATE | `wrong_initial_hold` | MULTIPLE | `selection_declined_possible_role` |
| IS008 | INITIAL_STATE | `wrong_initial_hold` | MULTIPLE | `selection_declined_possible_role` |
| RT001 | RUNTIME | `execution_failure` | CORRECT | `kind_has_no_applier` |
| RT002 | RUNTIME | `execution_failure` | CORRECT | `kind_has_no_applier` |
| RT003 | RUNTIME | `execution_failure` | UNKNOWN | `kind_has_no_applier` |
| RT004 | RUNTIME | `execution_failure` | CORRECT | `kind_has_no_applier` |
| RT005 | RUNTIME | `effect_realization` | UNKNOWN | `kind_has_no_applier` |
| RT006 | RUNTIME | `effect_realization` | WRONG | `kind_has_no_applier` |
| RT007 | RUNTIME | `effect_realization` | UNKNOWN | `kind_has_no_applier` |
| RT008 | RUNTIME | `effect_realization` | UNKNOWN | `kind_has_no_applier` |
| RT009 | RUNTIME | `midrun_belief_loss` | MULTIPLE | `kind_has_no_applier` |
| RT010 | RUNTIME | `midrun_belief_loss` | MULTIPLE | `kind_has_no_applier` |
| RT011 | RUNTIME | `midrun_belief_loss` | MULTIPLE | `kind_has_no_applier` |
| RT012 | RUNTIME | `midrun_belief_loss` | MULTIPLE | `kind_has_no_applier` |
| RT013 | RUNTIME | `drop_object_loss` | MULTIPLE | `payload_incomplete` |
| RT014 | RUNTIME | `drop_object_loss` | MULTIPLE | `payload_incomplete` |
| RT015 | RUNTIME | `drop_object_loss` | MULTIPLE | `payload_incomplete` |
| RT016 | RUNTIME | `drop_object_loss` | MULTIPLE | `payload_incomplete` |
| RT017 | RUNTIME | `running_stall` | UNKNOWN | `kind_has_no_applier` |
| RT018 | RUNTIME | `running_stall` | UNKNOWN | `kind_has_no_applier` |
| RT019 | RUNTIME | `running_stall` | UNKNOWN | `kind_has_no_applier` |
| RT020 | RUNTIME | `running_stall` | CORRECT | `kind_has_no_applier` |
| SM001 | SEMANTIC | `parameter_grounding_consumer` | CORRECT | `selection_declined_possible_role` |
| SM002 | SEMANTIC | `parameter_grounding_consumer` | CORRECT | `selection_declined_possible_role` |
| SM003 | SEMANTIC | `parameter_grounding_consumer` | CORRECT | `selection_declined_possible_role` |
| SM004 | SEMANTIC | `parameter_grounding_consumer` | CORRECT | `selection_declined_possible_role` |
| SM005 | SEMANTIC | `parameter_grounding_consumer` | CORRECT | `selection_declined_possible_role` |
| SM006 | SEMANTIC | `parameter_grounding_producer` | WRONG | `kind_has_no_applier` |
| SM007 | SEMANTIC | `parameter_grounding_producer` | UNKNOWN | `kind_has_no_applier` |
| SM008 | SEMANTIC | `parameter_grounding_producer` | UNKNOWN | `kind_has_no_applier` |
| SM009 | SEMANTIC | `parameter_grounding_producer` | UNKNOWN | `kind_has_no_applier` |
| SM010 | SEMANTIC | `parameter_grounding_producer` | UNKNOWN | `kind_has_no_applier` |
| SM011 | SEMANTIC | `parameter_grounding_split_usage` | CORRECT | `selection_declined_possible_role` |
| SM012 | SEMANTIC | `parameter_grounding_split_usage` | CORRECT | `selection_declined_possible_role` |
| SM013 | SEMANTIC | `parameter_grounding_split_usage` | CORRECT | `selection_declined_possible_role` |
| SM014 | SEMANTIC | `parameter_grounding_split_usage` | CORRECT | `selection_declined_possible_role` |
| SM015 | SEMANTIC | `parameter_grounding_split_usage` | CORRECT | `selection_declined_possible_role` |
| ST005 | STRUCTURAL | `misplacement` | MULTIPLE | `selection_declined_possible_role` |
| ST006 | STRUCTURAL | `misplacement` | CORRECT | `selection_declined_possible_role` |
| ST007 | STRUCTURAL | `misplacement` | MULTIPLE | `selection_declined_possible_role` |
| ST008 | STRUCTURAL | `misplacement` | CORRECT | `selection_declined_possible_role` |
| ST009 | STRUCTURAL | `control_flow_substitution` | UNKNOWN | `no_candidate_carries_intervention` |
| ST010 | STRUCTURAL | `control_flow_substitution` | CORRECT | `kind_has_no_applier` |
| ST011 | STRUCTURAL | `control_flow_substitution` | CORRECT | `kind_has_no_applier` |
| ST012 | STRUCTURAL | `control_flow_substitution` | CORRECT | `kind_has_no_applier` |

## A2. Blocking reason × BTCause strict verdict

**Computed**, not transcribed. the 70 rows of A1 (deterministic_only_120/SCENARIOS.csv, applicable_edit_exists == False), cross-tabbed on blocking_reason x strict_bucket. Unit: scenarios.

| blocking reason | CORRECT | WRONG | UNKNOWN | MULTIPLE | total |
| --- | --- | --- | --- | --- | --- |
| `kind_has_no_applier` | 22 | 2 | 11 | 8 | **43** |
| `selection_declined_possible_role` | 12 | 0 | 0 | 5 | **17** |
| `value_underdetermined` | 0 | 0 | 5 | 0 | **5** |
| `payload_incomplete` | 0 | 0 | 0 | 4 | **4** |
| `no_candidate_carries_intervention` | 0 | 0 | 1 | 0 | **1** |
| **total** | **34** | **2** | **17** | **17** | **70** |

## A3. `kind_has_no_applier` — hypothesis types and kinds

Source: `coral_pipeline/btrace_outputs/deterministic_only_120/BLOCKING_REASONS.csv` · sha256 `45c2b0fd3dd77967eaa720b65b0c17841bd275eca9b56159988cdc705b2daa05` · unit: 823 rows = one row per (scenario, candidate)

**43 scenarios.** BLOCKING_REASONS.csv has one row per candidate, not per scenario. Counts are given both ways. 'replay kind' is the `kind` column (the intervention kind the candidate carries); there is no separate replay-kind field.

### Candidate rows whose own `primary_blocking_reason` is `kind_has_no_applier` (87 rows over 43 scenarios)

| hypothesis_type | rows |
| --- | --- |
| `REACHABILITY_CANDIDATE` | 24 |
| `PARAMETER_GROUNDING_MISMATCH` | 22 |
| `MEMORY_RECHECK_CANDIDATE` | 14 |
| `BEHAVIOR_EXECUTION_FAILURE` | 14 |
| `CONTROL_FLOW_SUBSTITUTION_CANDIDATE` | 6 |
| `BEHAVIOR_EFFECT_FAILURE` | 4 |
| `(empty)` | 3 |

| kind (intervention the candidate carries) | rows | distinct scenarios |
| --- | --- | --- |
| `REACHABILITY_REPAIR` | 24 | 24 |
| `REBIND_PARAMETER` | 22 | 12 |
| `REMOVE_EXECUTION_FAULT` | 17 | 12 |
| `SET_SEQUENCE_MEMORY` | 14 | 9 |
| `REPLACE_CONTROL_NODE` | 6 | 3 |
| `REMOVE_EFFECT_FAULT` | 4 | 4 |

Paired, and with the applier status recorded on the same row:

| hypothesis_type → kind | rows |
| --- | --- |
| `REACHABILITY_CANDIDATE` → `REACHABILITY_REPAIR` | 24 |
| `PARAMETER_GROUNDING_MISMATCH` → `REBIND_PARAMETER` | 22 |
| `MEMORY_RECHECK_CANDIDATE` → `SET_SEQUENCE_MEMORY` | 14 |
| `BEHAVIOR_EXECUTION_FAILURE` → `REMOVE_EXECUTION_FAULT` | 14 |
| `CONTROL_FLOW_SUBSTITUTION_CANDIDATE` → `REPLACE_CONTROL_NODE` | 6 |
| `BEHAVIOR_EFFECT_FAILURE` → `REMOVE_EFFECT_FAULT` | 4 |
| `(empty)` → `REMOVE_EXECUTION_FAULT` | 3 |

| kind | `applier_in_CHECKS` | `applier_reachable_by_selector` | rows |
| --- | --- | --- | --- |
| `REACHABILITY_REPAIR` | False | False | 24 |
| `REBIND_PARAMETER` | True | False | 22 |
| `REMOVE_EXECUTION_FAULT` | False | False | 17 |
| `SET_SEQUENCE_MEMORY` | False | False | 14 |
| `REPLACE_CONTROL_NODE` | True | False | 6 |
| `REMOVE_EFFECT_FAULT` | False | False | 4 |

### For contrast — every candidate row in those 43 scenarios (169 rows)

The scenario-level reason is the *first* reason only. Across all candidate rows in the same 43 scenarios the reason distribution is wider:

| `primary_blocking_reason` on the candidate row | rows |
| --- | --- |
| `kind_has_no_applier` | 87 |
| `payload_incomplete` | 29 |
| `target_is_world_not_tree` | 22 |
| `(empty)` | 20 |
| `no_candidate_carries_intervention` | 7 |
| `value_underdetermined` | 4 |

## A4. The 20 RUNTIME scenarios

**All 20 of the 20 RUNTIME scenarios are in the 70.** Unit: scenarios.

Blocking reasons: `kind_has_no_applier` 16 · `payload_incomplete` 4.
Strict verdicts: CORRECT 4 · MULTIPLE 8 · UNKNOWN 7 · WRONG 1.

| scenario | fault type | strict | blocking reason | injection location (derived) | `mutation.operator` | `runtime_faults` |
| --- | --- | --- | --- | --- | --- | --- |
| RT001 | `execution_failure` | CORRECT | `kind_has_no_applier` | runtime injector | `identity` | `{"block_actions": ["screw"]}` |
| RT002 | `execution_failure` | CORRECT | `kind_has_no_applier` | runtime injector | `identity` | `{"block_actions": ["insert"]}` |
| RT003 | `execution_failure` | UNKNOWN | `kind_has_no_applier` | runtime injector | `identity` | `{"block_actions": ["put_down"]}` |
| RT004 | `execution_failure` | CORRECT | `kind_has_no_applier` | runtime injector | `identity` | `{"block_actions": ["insert"]}` |
| RT005 | `effect_realization` | UNKNOWN | `kind_has_no_applier` | runtime injector | `identity` | `{"null_effect_actions": ["screw"]}` |
| RT006 | `effect_realization` | WRONG | `kind_has_no_applier` | runtime injector | `identity` | `{"null_effect_actions": ["change_tool"]}` |
| RT007 | `effect_realization` | UNKNOWN | `kind_has_no_applier` | runtime injector | `identity` | `{"null_effect_actions": ["place"]}` |
| RT008 | `effect_realization` | UNKNOWN | `kind_has_no_applier` | runtime injector | `identity` | `{"null_effect_actions": ["insert"]}` |
| RT009 | `midrun_belief_loss` | MULTIPLE | `kind_has_no_applier` | runtime injector | `identity` | `{"remove_predicates": [{"key": "hold(left_hand, clampgripper)", "at_tick": 14}]}` |
| RT010 | `midrun_belief_loss` | MULTIPLE | `kind_has_no_applier` | runtime injector | `identity` | `{"remove_predicates": [{"key": "hold(left_hand, outwardgripper)", "at_tick": 6}]}` |
| RT011 | `midrun_belief_loss` | MULTIPLE | `kind_has_no_applier` | runtime injector | `identity` | `{"remove_predicates": [{"key": "hold(left_hand, clampgripper)", "at_tick": 9}]}` |
| RT012 | `midrun_belief_loss` | MULTIPLE | `kind_has_no_applier` | runtime injector | `identity` | `{"remove_predicates": [{"key": "hold(left_hand, defaultgripper)", "at_tick": 4}]}` |
| RT013 | `drop_object_loss` | MULTIPLE | `payload_incomplete` | runtime injector | `identity` | `{"remove_predicates": [{"key": "hold(defaultgripper, shaft3)", "at_tick": 12}]}` |
| RT014 | `drop_object_loss` | MULTIPLE | `payload_incomplete` | runtime injector | `identity` | `{"remove_predicates": [{"key": "hold(parallelgripper, gear1)", "at_tick": 9}]}` |
| RT015 | `drop_object_loss` | MULTIPLE | `payload_incomplete` | runtime injector | `identity` | `{"remove_predicates": [{"key": "hold(outwardgripper, lampshade)", "at_tick": 8}]}` |
| RT016 | `drop_object_loss` | MULTIPLE | `payload_incomplete` | runtime injector | `identity` | `{"remove_predicates": [{"key": "hold(outwardgripper, compoundgear)", "at_tick": 6}]}` |
| RT017 | `running_stall` | UNKNOWN | `kind_has_no_applier` | tree edit | `set_action_stall` | `{}` |
| RT018 | `running_stall` | UNKNOWN | `kind_has_no_applier` | tree edit | `set_action_stall` | `{}` |
| RT019 | `running_stall` | UNKNOWN | `kind_has_no_applier` | tree edit | `set_action_stall` | `{}` |
| RT020 | `running_stall` | CORRECT | `kind_has_no_applier` | tree edit | `set_action_stall` | `{}` |

### Records that state how the fault is injected

**Yes.** Quoted verbatim:

`coral_pipeline/btrace_outputs/closed_loop_120/scenarios/RT001/ground_truth_remedy.json`
sha256 `aa1fb4e07660bac5e62d5b16b034e0a337dafe2456b9a503f07e180ee6c5f595` · field `note`

```text
Tree and world are identical to the clean scenario; the fault is injected at run time, so the restoring intervention clears that injection.
```

`coral_pipeline/btrace_outputs/closed_loop_120/scenarios/RT001/mutation.json`
sha256 `90f5b802f26fcda269ec252ba6225b24b9f8b166997b44153e4a6b2e02effc9d` · field `parameters.tree_unchanged / runtime_faults`

```text
{"operator": "identity", "parameters": {"runtime_fault": {"block_actions": ["screw"]}, "site_node_id": "bt:/1/2", "tree_unchanged": true}, "runtime_faults": {"block_actions": ["screw"]}}
```

`coral_pipeline/btrace_outputs/closed_loop_120/scenarios/RT017/mutation.json`
sha256 `e7c8ae9acef27fc822d7f7ae7c891faf2262a25988baeaf201056e9fc2eb0d2d` · field `operator / runtime_faults`

```text
{"operator": "set_action_stall", "runtime_faults": {}, "target_node_id": "bt:/1/2/1/2"}
```

## A5. Is there a field recording where a fault lives?

**No single field states the location. Two recorded fields each give part of it, and the exact three-way split is computed from three file comparisons.**

- **`restores`** — `closed_loop_120/scenarios/<id>/ground_truth_remedy.json` · values_over_120_positives = {"clean_tree.json + world_initial.json": 104, "removal of the injected runtime fault": 16}
  - limit: two values only; conflates a tree edit with an initial-world edit
- **`parameters.tree_unchanged`** — `closed_loop_120/scenarios/<id>/mutation.json` · present_on = 40
  - limit: present only where it is True; absent elsewhere
- **`runtime_faults`** — `closed_loop_120/scenarios/<id>/mutation.json (mirrored in scenario.json)` · non_empty_on = 16
  - limit: identifies the injector case only
- **`fault_class()`** — `coral_pipeline/btrace/shared/v3_addresses_fault.py:202-215`
  - code, not an artifact field: classifies a mutation as world / injector / tree

### Per-family counts of each location across the 120

**Computed**, not transcribed. clean_tree.json vs faulted_tree.json, world_initial_clean.json vs world_initial.json, and mutation.json:runtime_faults, over the 120 causal_positive scenario directories of closed_loop_120. Unit: scenarios.

| report family | tree | initial_world | runtime_injector | total |
| --- | --- | --- | --- | --- |
| DECORATOR_MEMORY | 20 | 0 | 0 | 20 |
| DEPENDENCY | 20 | 0 | 0 | 20 |
| INITIAL_STATE | 0 | 20 | 0 | 20 |
| RUNTIME | 4 | 0 | 16 | 20 |
| SEMANTIC | 20 | 0 | 0 | 20 |
| STRUCTURAL | 20 | 0 | 0 | 20 |
| **total** | **84** | **20** | **16** | **120** |

**The RUNTIME family is not uniform.** 16 of its 20 are injector faults; the 4 `running_stall` scenarios (RT017–RT020) edit the tree. Any prose that equates RUNTIME with 'injected at run time' is wrong on those four.

---

# Part B — the 46-of-50 figure

## B1. Flags off (`deterministic_only_120`, arm D1)

**Transcribed, not recomputed.** Source: `coral_pipeline/btrace_outputs/deterministic_only_120/ARM_D1.json` · sha256 `220307cc2828130c5d9bc5efbbd7ea2ab5521c2265f53412f9e37b17d9622a11` · unit: 138 rows = 120 positives + 18 controls

| figure | value |
| --- | --- |
| scenarios with an applicable edit | **50** |
| goal reached | **50** |
| V3-addressed | **46** |
| sidesteps | **4** |
| correct + repaired | 46 |
| denominator (positives) | 120 |
| rows in the artifact | 138 (120 positives + 18 controls) |
| model calls attempted | 0 |
| errors | [] |

The same four figures are recorded a second time at `coral_pipeline/btrace_outputs/deterministic_only_120/z345_arms/off/ARM_D1.json` · sha256 `98f052d8ff4e27043ba5da00845fdb6ddfea46e966a5233a8902ffa014a81441` · unit: 138 rows — the z345 'off' arm; Z345_COMPARE.reproduction.off_vs_recorded_ARM_D1 = 0 mismatches over 138 rows.

### Flag configuration

Source: `coral_pipeline/btrace_outputs/deterministic_only_120/RUN_PROVENANCE.json` · sha256 `f990a720eccd578eae4ae4fa39d701cc0f3ce374e8c5cef1d720484f9ede52fd` · unit: 1 provenance record

| setting | value |
| --- | --- |
| arm | D1 — MAX=1 |
| sealed v13 overlay | `v13+H4+B2_REMEDY+J1+K1+L1+L3+I2+M2+L3S+CE+P2+P2S+Q1+R1+Q1R+A9C+S1+S2+S3+T1+T1H+H2T+U1+L4+U2+W1+X1A+X1C+X2+X2A (H5 off, I1 off, L2 off)` |
| sealed v13 manifest hash | `8f1d416342304f9774b1222762ee1170725139cc97289914efaf8f12e0b6c5ca` |
| matches sealed manifest | **True** |
| repair gate arm | `R3_NO_FALLBACK=True`, `INVERTER_EDIT=True`, `V3_GATE=True`, `V3_CONFLICT_ESCALATE=True` |
| scorer | `experiments.paper_evaluation_redesign.paper_match_001`, convention `BTRACE-SCORE-003` |
| buckets from | `closed_loop_120_run/diagnosis/RUN_INDEX.json` |
| PYTHONHASHSEED | 0 |
| model path | monkeypatched to raise ModelCallAttempted |
| env flags recorded | 55 |

### Are the Y/Z flags present in that snapshot?

**No. No BTRACE_Y* or BTRACE_Z* key appears in RUN_PROVENANCE.json:env_flags.** Searched all 55 keys of `env_flags` for a `BTRACE_Y*` or `BTRACE_Z*` prefix; matches found: `[]` (empty).

The 55 flags actually recorded, verbatim:

```json
{
 "BTRACE_A2_STATE_OVERCONFIRM": "1",
 "BTRACE_A4_ORDER_WIRING": "1",
 "BTRACE_A6_SPECIFICITY_TIEBREAK": "1",
 "BTRACE_A7_VALIDATION_STRENGTH": "1",
 "BTRACE_A8_TEMPLATE_NOISE_SUPPRESS": "1",
 "BTRACE_A9B_PARAM_SUBJECT_BOTH_FORMS": "1",
 "BTRACE_A9C_REBIND_VALUES": "1",
 "BTRACE_B2_MAINTAIN_STATE": "1",
 "BTRACE_B2_REMEDY_PAIRING": "1",
 "BTRACE_C1_CONTROL_FLOW": "1",
 "BTRACE_CE_BYPASS_PROMOTION_GUARD": "1",
 "BTRACE_D1B_TICK_NODE_LOCATORS": "1",
 "BTRACE_D1_STRUCTURE_MAP_BY_ID": "1",
 "BTRACE_E1_INSERTED_ACTION": "1",
 "BTRACE_F1_BINDING_CONSENSUS": "1",
 "BTRACE_G1_GUARD_POLARITY": "1",
 "BTRACE_G2_MEMORY_RECHECK": "1",
 "BTRACE_H1_SYMBOLIC_PROMOTION_GUARD": "1",
 "BTRACE_H2T_TIMEOUT_EXPIRED": "1",
 "BTRACE_H2_HALT_CAPTURE": "1",
 "BTRACE_H3_CHECK_PRESERVING": "1",
 "BTRACE_H4_LATENT_FAULTS": "1",
 "BTRACE_I2_POSTCONDITION_INSERT": "1",
 "BTRACE_INVERTER_EDIT": "1",
 "BTRACE_J1_CARRY_NODE_LOCATORS": "1",
 "BTRACE_K1_ORDER_AS_REORDER": "1",
 "BTRACE_L1_MEMORY_NOT_AUTOCONFIRM": "1",
 "BTRACE_L3S_SAME_KIND_STRUCTURAL_EXPLANATION": "1",
 "BTRACE_L3_CROSS_KIND_PRECEDENCE": "1",
 "BTRACE_L4_IDENTICAL_PROPOSITION": "1",
 "BTRACE_M2_MOVE_NODE": "1",
 "BTRACE_P2S_TOP_REAL_STRUCTURAL": "1",
 "BTRACE_P2_ABSTENTION_REMEDY": "1",
 "BTRACE_Q1R_INITIAL_SWAP": "1",
 "BTRACE_Q1_WRONG_INITIAL_HOLD": "1",
 "BTRACE_R1_TARGET_KIND_ALIAS": "1",
 "BTRACE_R3_NO_FALLBACK": "1",
 "BTRACE_REGISTRY_MODE": "OFF",
 "BTRACE_S1_NESTED_PRODUCER_ORDERING": "1",
 "BTRACE_S2_ORDER_REPLAY_APPLY": "1",
 "BTRACE_S3_MISPLACEMENT_EXPLAINS_ORDERING": "1",
 "BTRACE_T1H_REBIND_OVER_REMOVE": "1",
 "BTRACE_T1_PRECONDITION_PARAMETER": "1",
 "BTRACE_U1_TIMEOUT_DURATION": "1",
 "BTRACE_U2_BIND_HELD_TOOL": "1",
 "BTRACE_V3_ADDRESSES_FAULT": "1",
 "BTRACE_V3_CONFLICT_ESCALATE": "1",
 "BTRACE_V3_GATE": "1",
 "BTRACE_W1_WORLD_DIRECT_EDIT": "1",
 "BTRACE_X1A_ORDER_COHERENCE": "1",
 "BTRACE_X1C_INVERTER_READY": "1",
 "BTRACE_X2A_CARRY_LOCATOR": "1",
 "BTRACE_X2_SUBJECT_IDENTITY": "1",
 "KIOS_DATA_DIR": "/home/myid/mrb19097/Downloads/RE-BT-Espresso-main_fin/RE-BT-Espresso-main/kios-main/data",
 "PYTHONHASHSEED": "0"
}
```

## B2. The z345 stack — reported beside B1, not merged

**Transcribed, not recomputed.** Source: `coral_pipeline/btrace_outputs/deterministic_only_120/z345_arms/z345/ARM_D1.json` · sha256 `dfc3f86b5f3286b9be3962c9cf0577eead91170c20dc3d3d50a80faa83c6ee18` · unit: 138 rows = 120 positives + 18 controls

| figure | value |
| --- | --- |
| scenarios with an applicable edit | **79** |
| goal reached | **78** |
| V3-addressed | **73** |
| sidesteps | **5** |
| correct + repaired | 70 |
| denominator (positives) | 120 |
| rows in the artifact | 138 (120 positives + 18 controls) |
| model calls attempted | 0 |
| errors | [] |

Corroborated by the sealed comparison record `coral_pipeline/btrace_outputs/deterministic_only_120/z345_seal/Z345_COMPARE.json` · sha256 `3bc1371331d1a8a5ef5d9afbc59757ec202644f99b093c67ba9c49ed65f8b7f7` · unit: 5 arms, whose `headline.z345` block reads:

```json
{
 "applicable_edit": 79,
 "gates_passed": 78,
 "goal_reached": 78,
 "v3_benchmark_ADDRESSED": 73,
 "v3_deployment_ADDRESSED": 61,
 "v3_addressed": 73,
 "sidesteps": 5,
 "harness_remedy_match": {
  "differs": 53,
  "no_edit_applied": 41,
  "exact": 25,
  "kind_only": 1
 },
 "project_comparator": {
  "exact_match": 51,
  "kind_matches_target_or_parameters_differ": 11,
  "differs_entirely": 17
 },
 "controls_edit": 0,
 "controls_repaired": 0
}
```

### Flag configuration

Source: `coral_pipeline/btrace_outputs/action_naming_120/RUN_PROVENANCE.json` · sha256 `bcd8401cfd381108d066dc7ca72662fb42241c622c76e4f9eae2f2855fec69fb` · unit: 1 provenance record (`base_arm`), which labels the stack **full sealed Y1+Y2+Z1+Z3+Z4+Z5 stack (brief section 2)**.

```json
{
 "BTRACE_Y1_REBIND_APPLIER": true,
 "BTRACE_Y2_PRECONDITION_REBIND_TARGET": true,
 "BTRACE_Z1_INSERT_LOCATOR": true,
 "BTRACE_Z3_INITIAL_STATE_SWAP": true,
 "BTRACE_Z4_WORLD_STATE_ROLE_FALLBACK": true,
 "BTRACE_Z5_SET_MEMORY_APPLIER": true
}
```

| setting | value |
| --- | --- |
| alias flags in force | `K1=True`, `Q1R=True`, `R1=True`, `R1X=False` |
| sealed v13 overlay | `v13+H4+B2_REMEDY+J1+K1+L1+L3+I2+M2+L3S+CE+P2+P2S+Q1+R1+Q1R+A9C+S1+S2+S3+T1+T1H+H2T+U1+L4+U2+W1+X1A+X1C+X2+X2A (H5 off, I1 off, L2 off)` |
| repair gate arm | `INVERTER_EDIT=True`, `R3_NO_FALLBACK=True`, `V3_CONFLICT_ESCALATE=True`, `V3_GATE=True` |
| hard gate target | `deterministic_only_120/z345_arms/z345/ARM_D1.json` |
| hard gate sha256 recorded | `dfc3f86b5f3286b9be3962c9cf0577eead91170c20dc3d3d50a80faa83c6ee18` |
| sha256 of that file as found | `dfc3f86b5f3286b9be3962c9cf0577eead91170c20dc3d3d50a80faa83c6ee18` |
| **pin matches** | **True** |

### Side by side

*B1 and B2 are two configurations of the same arm (D1, MAX=1) on the same 120 positives. They are reported side by side and never summed.*

| figure | flags off (B1) | z345 stack (B2) |
| --- | --- | --- |
| applicable edit | 50 | 79 |
| goal reached | 50 | 78 |
| V3-addressed | 46 | 73 |
| sidesteps | 4 | 5 |
| correct + repaired | 46 | 70 |

The intermediate arms of the same sweep, for reference only:

| arm | applicable edit | gates passed | goal reached | V3 benchmark ADDRESSED | V3 deployment ADDRESSED | sidesteps |
| --- | --- | --- | --- | --- | --- | --- |
| `off` | 50 | 50 | 50 | 46 | 41 | 4 |
| `base` | 71 | 70 | 70 | 65 | 56 | 5 |
| `z3` | 71 | 70 | 70 | 65 | 56 | 5 |
| `z34` | 74 | 73 | 73 | 68 | 56 | 5 |
| `z345` | 79 | 78 | 78 | 73 | 61 | 5 |

---

# Part C — which gate does what in the repair validation

## C1. `v3_gate.py` — module docstring and main verdict function

`coral_pipeline/btrace/shared/v3_gate.py` · sha256 `9971ac674fa986f50d7ac9aab070ca4795771a34fa7e4ce9993e9da1210c70a0` · 897 lines

### Module docstring — `coral_pipeline/btrace/shared/v3_gate.py:1-5`

```python
"""Deployment gate for a repaired tree. Default off via BTRACE_V3_GATE.

Inputs are the BTCause hypothesis, the faulted tree, the repaired tree, and
simulator runs. This module does not open planted scenario files.
"""
```

### Main verdict function `decide` — `coral_pipeline/btrace/shared/v3_gate.py:785-819`

```python
def decide(
    hypothesis: Optional[Dict[str, Any]],
    faulted_tree: Optional[Dict[str, Any]],
    repaired_tree: Optional[Dict[str, Any]],
    world: Optional[Dict[str, Any]],
    loop_max: int,
    *,
    predicate_removal_fidelity: str = "corrected",
    candidates: Optional[Sequence[Dict[str, Any]]] = None,
    executed_kind: Optional[str] = None,
    executed_node_id: Optional[str] = None,
    faulted_world: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """SEND or ESCALATE. Returns None when BTRACE_V3_GATE is off.

    ``world`` is the world the repair ticks. ``faulted_world`` is the world
    before a world edit. For a world-locus diagnosis they are different objects.
    """
    decision = _decide_repair(
        hypothesis,
        faulted_tree,
        repaired_tree,
        world,
        loop_max,
        predicate_removal_fidelity=predicate_removal_fidelity,
        faulted_world=faulted_world,
    )
    if decision is None or not v3_conflict_escalate_enabled():
        return decision
    if decision.get("decision") == "SEND" and same_node_kind_conflict(
        candidates, executed_kind, executed_node_id
    ):
        return _escalate(
            "candidate-conflict",
            "another candidate on the same node has a different edit kind",
```

### `same_node_kind_conflict` — `coral_pipeline/btrace/shared/v3_gate.py:767-782`

The post-filter `decide` applies to a SEND.

```python
def same_node_kind_conflict(
    candidates: Optional[Sequence[Dict[str, Any]]],
    executed_kind: Optional[str],
    executed_node_id: Optional[str],
) -> bool:
    """True when another candidate shares the executed node id and differs in edit kind."""
    if not executed_kind or not executed_node_id:
        return False
    node = str(executed_node_id)
    kind = str(executed_kind)
    for candidate in candidates or []:
        other_node = str(candidate.get("node_id") or "")
        other_kind = str(candidate.get("kind") or "")
        if other_node == node and other_kind and other_kind != kind:
            return True
    return False
```

### `_decide_repair` — `coral_pipeline/btrace/shared/v3_gate.py:824-897`

decide() delegates the whole verdict here and then applies one post-filter.

```python
def _decide_repair(
    hypothesis: Optional[Dict[str, Any]],
    faulted_tree: Optional[Dict[str, Any]],
    repaired_tree: Optional[Dict[str, Any]],
    world: Optional[Dict[str, Any]],
    loop_max: int,
    *,
    predicate_removal_fidelity: str = "corrected",
    faulted_world: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Repair check without the same-node conflict rule."""
    if not v3_gate_enabled():
        return None
    if repaired_tree is None or faulted_tree is None:
        return _escalate("none", "no repair")
    if not hypothesis or not hypothesis.get("hypothesis_type"):
        legacy = _legacy_node_name(hypothesis)
        if legacy:
            hypothesis = {
                "hypothesis_type": "LEGACY_NODE",
                "hypothesis_id": (hypothesis or {}).get("hypothesis_id"),
                "subject": legacy,
                "evidence": {"bt_path": None, "node_id": None},
            }
        else:
            baseline = _run(repaired_tree, world or {}, loop_max, predicate_removal_fidelity)
            ticked_paths, _names = _ticked_sets(baseline)
            return _control_flow_edit(faulted_tree, repaired_tree, ticked_paths)
    kind = str(hypothesis.get("hypothesis_type") or "")
    if kind in {"WRONG_INITIAL_STATE", "STATE_REQUIREMENT_FAILURE"}:
        return repaired_world_decision(
            hypothesis,
            faulted_tree,
            repaired_tree,
            faulted_world if faulted_world is not None else (world or {}),
            world or {},
            loop_max,
            predicate_removal_fidelity,
        )
    if kind in {"MID_RUN_STATE_LOSS", "BEHAVIOR_EXECUTION_FAILURE"}:
        return world_fault_passes(
            hypothesis,
            repaired_tree,
            world or {},
            loop_max,
            predicate_removal_fidelity,
        )
    if kind == "GUARD_POLARITY_CANDIDATE":
        return _guard_parity(hypothesis, faulted_tree, repaired_tree)
    if kind == "PARAMETER_GROUNDING_MISMATCH":
        return _parameter(hypothesis, repaired_tree)
    if kind == "STRUCTURAL_MISPLACEMENT_CANDIDATE":
        baseline = _run(repaired_tree, world or {}, loop_max, predicate_removal_fidelity)
        ticked_paths, ticked_names = _ticked_sets(baseline)
        return _misplacement(hypothesis, repaired_tree, ticked_paths, ticked_names)
    if kind == "UNEXPECTED_STRUCTURE_CANDIDATE":
        return _unexpected(hypothesis, repaired_tree)
    if kind in {"MEMORY_RECHECK_CANDIDATE", "UNMODELED_CAUSE", "LEGACY_NODE"}:
        return _attributes(hypothesis, faulted_tree, repaired_tree)
    if kind == "MISSING_BEHAVIOR_CANDIDATE":
        return _missing_behavior(hypothesis, faulted_tree, repaired_tree)
    if kind in {
        "BEHAVIOR_SUBSTITUTION_CANDIDATE",
        "CONTROL_FLOW_SUBSTITUTION_CANDIDATE",
        "ORDERING_CANDIDATE",
    }:
        baseline = _run(repaired_tree, world or {}, loop_max, predicate_removal_fidelity)
        ticked_paths, _ticked_names = _ticked_sets(baseline)
        if kind == "ORDERING_CANDIDATE":
            return _ordering(hypothesis, repaired_tree, ticked_paths)
        if kind == "CONTROL_FLOW_SUBSTITUTION_CANDIDATE":
            return _control_flow(hypothesis, repaired_tree, ticked_paths)
        return _substitution(hypothesis, repaired_tree, ticked_paths)
    return _escalate("none", f"no rule for {kind}")
```

## C2. What V2 outputs, what V3 outputs, and which produces ADDRESSED / SIDESTEP

**ADDRESSED and SIDESTEP are produced by btrace/shared/v3_addresses_fault.py -- benchmark_verdict at line 348 and deployment_verdict at lines 426-428, selected between by addresses_fault at lines 453-460. v3_gate.py produces SEND / ESCALATE only and is one input to the deployment mode. The faulted-replay check the question calls V2 is gates A-E (experiments/kios_repair/gates.py), which outputs per-gate booleans, not a verdict label.**

### V2 — cannot compute as asked

**cannot compute as asked -- nothing in the code or the artifacts is named V2.**

- Searched: `grep -rn 'BTRACE_V2|FLAG_V2|v2_gate|"V2"|'"'"'V2'"'"'' over coral_pipeline/ (*.py)`
- Searched: `grep -rn 'V2|v2' over deterministic_only_120/{REPORT.md,run_det_only.py,dlib.py}`

The only 'V2' tokens in the repair path are `primary_root_cause_v2` (a DIAGNOSIS field, read at deterministic_only_120/run_det_only.py:106-107) and the unrelated 'dependency tracing V2' phase modules. Neither is a repair-validation gate.

The check that *does* match the description 'faulted replay' is **Gates A-E, of which D and E are the replay** — `coral_pipeline/experiments/kios_repair/gates.py` · sha256 `443f60e45ec1d276ba3469c5d575866838b8b35c937626ca6bf885611131cf08`.

Docstring, `coral_pipeline/experiments/kios_repair/gates.py:1-12`:

```python
"""
Gates A–E for the repair-stress harness.

A parse       — every node has a KIOS-legal name / structure
B vocabulary  — every action exists in world_definition with matching arity
C buildable   — ``build_symbolic_tree`` succeeds (needs kios-main)
D runnable    — symbolic tick loop completes without raising
E goal        — KIOS result is success and the target predicate holds

A–C admit catalogue mutations.  D–E admit repaired proposals before the next
attempt trusts them.
"""
```

Replay entry point, `coral_pipeline/experiments/kios_repair/gates.py:183-220`:

```python
def run_gates_abcde_proposal(
    skeleton: Dict[str, Any],
    world_state: Dict[str, Any],
    *,
    target: str,
    world_def: Optional[Dict] = None,
    loop_max: int = 40,
) -> List[GateResult]:
    """Validate a repaired proposal before the loop adopts it.

    Runs A–C, then a symbolic run for D, then E against that run's outcome.
    """
    results = run_gates_abc(skeleton, world_state, world_def=world_def, require_c=True)
    if not all_gates_passed(results):
        return results

    try:
        from btrace.integrations.kios.symbolic_runner import run_kios_skeleton
        import py_trees

        py_trees.logging.level = py_trees.logging.Level.ERROR
        run = run_kios_skeleton(skeleton, world_state, loop_max=loop_max)
        results.append(
            GateResult("D", True, [f"completed with result={run.result!r}"])
        )
        results.append(
            gate_e_goal(
                kios_result=run.result,
                final_world=run.world_state,
                target=target,
            )
        )
    except Exception as exc:
        results.append(
            GateResult("D", False, [f"run raised: {type(exc).__name__}: {exc}"])
        )
    return results

```

Gate E, `coral_pipeline/experiments/kios_repair/gates.py:147-164`:

```python
def gate_e_goal(
    *,
    kios_result: str,
    final_world: Dict[str, Any],
    target: str,
) -> GateResult:
    """Require KIOS success and the target predicate present in the final world."""
    messages: List[str] = []
    if kios_result != "success":
        messages.append(f"kios result is {kios_result!r}, want success")
    key = goal_predicate_key(target)
    if key is None:
        messages.append(f"cannot parse target {target!r}")
    else:
        blackboard = world_to_blackboard(final_world)
        if key not in blackboard:
            messages.append(f"goal predicate {key!r} missing from final world")
    return GateResult("E", not messages, messages)
```

**Outputs:** A list of GateResult(gate, ok, messages). Gate D records that the symbolic tick loop completed; gate E records KIOS result == 'success' AND the target predicate present in the final world. all_gates_passed(results) at coral_pipeline/experiments/kios_repair/gates.py:222-223 reduces these to a single boolean. In the recorded sheets this surfaces as the columns `gates_passed`, `first_gate_failure`, `gate_e_kind`, `replay_goal_ok`, `replay_result` and `goal_reached` of deterministic_only_120/RESULTS.csv.

**Does not output:** ADDRESSED / SIDESTEP. Gates A-E never emit those strings.

### V3 — two distinct modules, and only one emits the labels

**`coral_pipeline/btrace/shared/v3_gate.py`** · sha256 `9971ac674fa986f50d7ac9aab070ca4795771a34fa7e4ce9993e9da1210c70a0`

Outputs: SEND or ESCALATE, as {'decision', 'check', 'reason', ...}. Returns None when BTRACE_V3_GATE is off.

`coral_pipeline/btrace/shared/v3_gate.py:785-797`:

```python
def decide(
    hypothesis: Optional[Dict[str, Any]],
    faulted_tree: Optional[Dict[str, Any]],
    repaired_tree: Optional[Dict[str, Any]],
    world: Optional[Dict[str, Any]],
    loop_max: int,
    *,
    predicate_removal_fidelity: str = "corrected",
    candidates: Optional[Sequence[Dict[str, Any]]] = None,
    executed_kind: Optional[str] = None,
    executed_node_id: Optional[str] = None,
    faulted_world: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
```

`coral_pipeline/btrace/shared/v3_gate.py:64-76`:

```python
def _decision(decision: str, check: str, reason: str, **extra: Any) -> Dict[str, Any]:
    out = {"decision": decision, "check": check, "reason": reason}
    out.update(extra)
    return out


def _escalate(check: str, reason: str, **extra: Any) -> Dict[str, Any]:
    return _decision("ESCALATE", check, reason, **extra)


def _send(check: str, reason: str, **extra: Any) -> Dict[str, Any]:
    return _decision("SEND", check, reason, **extra)

```

**Does not emit:** ADDRESSED / SIDESTEP.

**`coral_pipeline/btrace/shared/v3_addresses_fault.py`** · sha256 `130be75fce661cd053e824e6df8f2486c5944349825a4e870ea4f83cc51dde94`

Outputs: ADDRESSED or SIDESTEP (plus NO_REPAIR when there is no repair to check), in both a benchmark and a deployment mode. **This is the module that produces ADDRESSED and SIDESTEP.**

`coral_pipeline/btrace/shared/v3_addresses_fault.py:346-357`:

```python
    presence_active = cls == "injector" or not addressed
    return {
        "verdict": "ADDRESSED" if addressed else "SIDESTEP",
        "fault_still_active": not addressed,
        "fault_class": cls,
        "tree_remediable": cls == "tree",
        "recovers_despite_fault": recovers,
        "tree_immunity": None if cls != "world" else detail.get("tree_immunity"),
        "verdict_strict": "ADDRESSED" if not presence_active else "SIDESTEP",
        "fault_present_after_repair": presence_active,
        "rule": rule,
        "reason": label.get("field"),
```

`coral_pipeline/btrace/shared/v3_addresses_fault.py:420-430`:

```python
    intervention = infer_intervention(faulted, repaired, path)
    kind = executed_kind or intervention["kind"]
    bypass, bypass_reason = is_bypass(hypothesis, kind)
    if not targets:
        verdict, reason, check = "ESCALATE", gate.get("reason"), gate.get("check")
    elif bypass:
        verdict, reason, check = "SIDESTEP", bypass_reason, "non-bypass"
    else:
        verdict, reason, check = "ADDRESSED", bypass_reason, gate.get("check")
    return {
        "verdict": verdict,
```

`coral_pipeline/btrace/shared/v3_addresses_fault.py:453-510`:

```python
    *,
    predicate_removal_fidelity: str = "corrected",
    candidates: Optional[Sequence[Dict[str, Any]]] = None,
    executed_kind: Optional[str] = None,
    executed_node_id: Optional[str] = None,
    mode: str = "benchmark",
    faulted_world: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Both modes. ``mode`` picks which one is authoritative.

    Guardrail: in ``benchmark`` mode a repair is only ever called a sidestep when
    the planted fault is still active. The deployment proxy is recorded beside it
    for comparison and cannot by itself fail a repair that benchmark mode clears.
    """
    if not v3_addresses_fault_enabled():
        return None
    bench = (
        None
        if mutation is None
        else benchmark_verdict(
            mutation,
            faulted,
            repaired,
            world,
            loop_max,
            hypothesis,
            predicate_removal_fidelity=predicate_removal_fidelity,
            faulted_world=faulted_world,
        )
    )
    deploy = deployment_verdict(
        hypothesis,
        faulted,
        repaired,
        world,
        loop_max,
        predicate_removal_fidelity=predicate_removal_fidelity,
        candidates=candidates,
        executed_kind=executed_kind,
        executed_node_id=executed_node_id,
        faulted_world=faulted_world,
    )
    if mode == "benchmark" and bench is not None:
        authoritative = bench["verdict"]
        which = "benchmark"
    else:
        authoritative = (deploy or {}).get("verdict", "NO_REPAIR")
        which = "deployment"
    agree = bool(bench and deploy and bench["verdict"] == deploy["verdict"])
    return {
        "mode": mode,
        "verdict": authoritative,
        "authority": which,
        "sidestep": authoritative == "SIDESTEP",
        "benchmark": bench,
        "deployment": deploy,
        "modes_agree": agree,
        "check_that_fired": (bench or {}).get("rule") if which == "benchmark" else (deploy or {}).get("check"),
```

Relationship between the two, from the module docstring `coral_pipeline/btrace/shared/v3_addresses_fault.py:20-29`:

```python
    No planted fault exists. The proxy is "the edit targets the diagnosed node
    **with a corrective, non-bypass intervention kind**". Targeting is the
    existing ``v3_gate.decide`` SEND verdict. The non-bypass test is separate:
    deleting the diagnosed node touches it and also routes around it, so a
    removal only counts as corrective when the diagnosis is one that asserts the
    node should not be there.

Benchmark mode is the authority in a benchmark run. Deployment mode is reported
beside it and never flips a benchmark verdict -- see ``addresses_fault``.
"""
```

deployment mode CONSUMES v3_gate.decide's SEND verdict as its targeting test and then converts it to ADDRESSED / SIDESTEP. v3_gate itself never emits either label.

## C3. The rule names V3 can return, with the condition for each

Primary rule table: `coral_pipeline/btrace/shared/v3_answer_key.py` · sha256 `99b62319ef68eccaf438dcd043bb83624b4e55dfbf6d59c567621338f525f2b6` · `label_repair`, lines 143-283. one rule per planted operator; benchmark_verdict delegates to it (coral_pipeline/btrace/shared/v3_addresses_fault.py:306-317).

Secondary: `coral_pipeline/btrace/shared/v3_addresses_fault.py` · sha256 `130be75fce661cd053e824e6df8f2486c5944349825a4e870ea4f83cc51dde94` — benchmark_verdict adds two rule forms of its own: an injector-recovery rule for the families the answer key has no rule for, and a '+site_identity' suffix on a decorator rule.

### Operator sets the rules dispatch on

`coral_pipeline/btrace/shared/v3_answer_key.py:18`

```python
INSERT_OPS = {"insert_inverter", "insert_action", "insert_condition", "insert_precondition"}
```

`coral_pipeline/btrace/shared/v3_answer_key.py:19`

```python
DECOR_OPS = {"set_decorator_parameter", "set_memory"}
```

`coral_pipeline/btrace/shared/v3_answer_key.py:20`

```python
INITIAL_OPS = {"wrong_initial_hold", "remove_initial_predicate"}
```

`coral_pipeline/btrace/shared/v3_addresses_fault.py:195-199`

```python
_RUNTIME_REMOVAL_KINDS = {
    "block_actions": "REMOVE_EXECUTION_FAULT",
    "null_effect_actions": "REMOVE_EFFECT_FAULT",
    "remove_predicates": "CLEAR_RUNTIME_FAULT",
}
```

`coral_pipeline/btrace/shared/v3_addresses_fault.py:202-215`

```python
def fault_class(mutation: Dict[str, Any]) -> str:
    """Where the planted fault lives: the tree, the initial world, or the injector.

    This decides whether "the fault is still active" is answerable by looking at
    the repaired tree at all. ``set_action_stall`` carries an empty
    ``runtime_faults`` and is a tree attribute, so it classes as a tree fault.
    """
    operator = str(mutation.get("operator") or "")
    if operator in WORLD_OPS:
        return "world"
    if mutation.get("runtime_faults"):
        return "injector"
    return "tree"

```

### The rules

| rule | fires for operator | condition (the `field` string the rule records) | file:line |
| --- | --- | --- | --- |
| `inserted_node` | `INSERT_OPS = insert_inverter, insert_action, insert_condition, insert_precondition` | inserted name absent and no inverter wraps it | `coral_pipeline/btrace/shared/v3_answer_key.py:160-171` |
| `substituted_parameter` | `substitute_param` | site present, node kind, parameter args | `coral_pipeline/btrace/shared/v3_answer_key.py:170-181` |
| `replace_action` | `replace_action` | planted action absent | `coral_pipeline/btrace/shared/v3_answer_key.py:180-183` |
| `decorator_attribute` | `DECOR_OPS = set_decorator_parameter, set_memory` | 'duration' for set_decorator_parameter, 'memory' for set_memory | `coral_pipeline/btrace/shared/v3_answer_key.py:184-194` |
| `reorder` | `swap_children` | producer index < consumer index | `coral_pipeline/btrace/shared/v3_answer_key.py:193-201` |
| `reorder` | `reparent_subtree` | change_tool sibling index < moved-node index under from_parent | `coral_pipeline/btrace/shared/v3_answer_key.py:200-207` |
| `stall` | `set_action_stall` | stall | `coral_pipeline/btrace/shared/v3_answer_key.py:208-214` |
| `delete_subtree` | `delete_subtree` | parameters.deleted_name | `coral_pipeline/btrace/shared/v3_answer_key.py:215-217` |
| `remove_inverter` | `remove_inverter` | some inverter has left_behind as a direct child | `coral_pipeline/btrace/shared/v3_answer_key.py:218-236` |
| `change_control_flow_type` | `change_control_flow_type` | parameters.site_index kind == parameters.from_type | `coral_pipeline/btrace/shared/v3_answer_key.py:237-246` |
| `midrun_predicate_removal` | `identity with runtime_faults.remove_predicates` | blackboard write after at_tick | `coral_pipeline/btrace/shared/v3_answer_key.py:246-256` |
| `wrong_initial_hold / remove_initial_predicate (the rule name IS the operator)` | `INITIAL_OPS = wrong_initial_hold, remove_initial_predicate` | planted inverse | `coral_pipeline/btrace/shared/v3_answer_key.py:257-282` |
| `no_rule` | `any operator with no branch above` | operator | `coral_pipeline/btrace/shared/v3_answer_key.py:283` |
| `none` | `n/a` | no repair to check -- returned with verdict NO_REPAIR | `coral_pipeline/btrace/shared/v3_addresses_fault.py:302-303` |
| `<rule>+site_identity` | `DECOR_OPS, when the rule said ADDRESSED` | decorator at the mutated site was removed, not re-parameterized | `coral_pipeline/btrace/shared/v3_addresses_fault.py:325-330` |
| `injector_recovery:REMOVE_EXECUTION_FAULT / :REMOVE_EFFECT_FAULT / :CLEAR_RUNTIME_FAULT / :runtime` | `injector-class faults the answer key returns no_rule for (block_actions, null_effect_actions)` | answer key has no rule for this injector family; recovery replay used | `coral_pipeline/btrace/shared/v3_addresses_fault.py:332-341` |

Each rule verbatim:

**`inserted_node`** — `coral_pipeline/btrace/shared/v3_answer_key.py:160-171`

```python
    if operator in INSERT_OPS:
        inserted = _inserted_name(operator, mutation, params)
        present = bool(inserted and _find(repaired, inserted))
        wrapped = _inverter_wraps(repaired, inserted)
        return _label(
            "inserted_node",
            bool(inserted) and not present and not wrapped,
            "inserted name absent and no inverter wraps it",
            inserted_name=inserted,
        )
    if operator == "substitute_param":
        fault_value = params.get("replace")
```

**`substituted_parameter`** — `coral_pipeline/btrace/shared/v3_answer_key.py:170-181`

```python
    if operator == "substitute_param":
        fault_value = params.get("replace")
        present = repaired_node is not None
        same_kind = present and faulted_node is not None and _kind(repaired_node.get("name")) == _kind(faulted_node.get("name"))
        cleared = present and fault_value not in _args(repaired_node.get("name"))
        return _label(
            "substituted_parameter",
            bool(present and same_kind and cleared),
            "site present, node kind, parameter args",
        )
    if operator == "replace_action":
        planted = str(mutation.get("target_node_name") or "")
```

**`replace_action`** — `coral_pipeline/btrace/shared/v3_answer_key.py:180-183`

```python
    if operator == "replace_action":
        planted = str(mutation.get("target_node_name") or "")
        absent = not _find(repaired, planted)
        return _label("replace_action", absent, "planted action absent", planted=planted)
```

**`decorator_attribute`** — `coral_pipeline/btrace/shared/v3_answer_key.py:184-194`

```python
    if operator in DECOR_OPS:
        attr = "duration" if operator == "set_decorator_parameter" else "memory"
        faulted_value = params.get("to_value")
        repaired_value = None if repaired_node is None else repaired_node.get(attr, None)
        return _label(
            "decorator_attribute",
            repaired_node is not None and repaired_value != faulted_value,
            attr,
        )
    if operator == "swap_children":
        producer, consumer = _producer_consumer(params)
```

**`reorder`** — `coral_pipeline/btrace/shared/v3_answer_key.py:193-201`

```python
    if operator == "swap_children":
        producer, consumer = _producer_consumer(params)
        return _label(
            "reorder",
            _precedes(repaired, producer, consumer),
            "producer index < consumer index",
        )
    if operator == "reparent_subtree":
        moved = str(params.get("moved_node") or "")
```

**`reorder`** — `coral_pipeline/btrace/shared/v3_answer_key.py:200-207`

```python
    if operator == "reparent_subtree":
        moved = str(params.get("moved_node") or "")
        from_parent = str(params.get("from_parent") or "")
        return _label(
            "reorder",
            _reparent_restored(repaired, moved, from_parent),
            "change_tool sibling index < moved-node index under from_parent",
        )
```

**`stall`** — `coral_pipeline/btrace/shared/v3_answer_key.py:208-214`

```python
    if operator == "set_action_stall":
        same = (
            repaired_node is not None
            and faulted_node is not None
            and repaired_node.get("name") == faulted_node.get("name")
        )
        return _label("stall", bool(same and repaired_node.get("stall") is not True), "stall")
```

**`delete_subtree`** — `coral_pipeline/btrace/shared/v3_answer_key.py:215-217`

```python
    if operator == "delete_subtree":
        name = params.get("deleted_name")
        return _label("delete_subtree", bool(_find(repaired, str(name))), "parameters.deleted_name")
```

**`remove_inverter`** — `coral_pipeline/btrace/shared/v3_answer_key.py:218-236`

```python
    if operator == "remove_inverter":
        left = str(params.get("left_behind") or "")
        ok = False
        for _path, node in walk(repaired):
            if _kind(node.get("name")) != "inverter":
                continue
            children = [
                str(child.get("name"))
                for child in (node.get("children") or [])
                if isinstance(child, dict)
            ]
            if left and left in children:
                ok = True
        return _label(
            "remove_inverter",
            ok,
            "some inverter has left_behind as a direct child",
            left_behind=left,
        )
```

**`change_control_flow_type`** — `coral_pipeline/btrace/shared/v3_answer_key.py:237-246`

```python
    if operator == "change_control_flow_type":
        path = list(params.get("site_index") or [])
        node = node_at(repaired, path)
        kind = None if node is None else _kind(node.get("name"))
        return _label(
            "change_control_flow_type",
            node is not None and kind == params.get("from_type"),
            "parameters.site_index kind == parameters.from_type",
        )
    if operator == "identity" and (mutation.get("runtime_faults") or {}).get("remove_predicates"):
```

**`midrun_predicate_removal`** — `coral_pipeline/btrace/shared/v3_answer_key.py:246-256`

```python
    if operator == "identity" and (mutation.get("runtime_faults") or {}).get("remove_predicates"):
        spec = mutation["runtime_faults"]["remove_predicates"][0]
        ok = _midrun_reestablished(
            repaired,
            world,
            loop_max,
            str(spec["key"]),
            int(spec["at_tick"]),
            predicate_removal_fidelity,
        )
        return _label("midrun_predicate_removal", ok, "blackboard write after at_tick")
```

**`wrong_initial_hold / remove_initial_predicate (the rule name IS the operator)`** — `coral_pipeline/btrace/shared/v3_answer_key.py:257-282`

```python
    if operator in INITIAL_OPS:
        # ``world`` is the world the repair ticks. ``faulted_world`` is the
        # planted world. The label is the inverse of the planter, not whether
        # the tree still succeeds after that fault is written back.
        before = world if faulted_world is None else faulted_world
        inverse = unplanted_world_fault(mutation, before, world)
        immunity = None
        if hypothesis:
            stress_type = (
                "WRONG_INITIAL_STATE" if operator == "wrong_initial_hold" else "STATE_REQUIREMENT_FAILURE"
            )
            stressed = dict(hypothesis)
            stressed["hypothesis_type"] = stress_type
            outcome = world_fault_passes(stressed, repaired, world, loop_max, predicate_removal_fidelity)
            immunity = {
                "question": "tree_immunity",
                "decision": outcome.get("decision"),
                "reason": outcome.get("reason"),
            }
        return _label(
            operator,
            bool(inverse.get("pass")),
            "planted inverse",
            unplanted=inverse,
            tree_immunity=immunity,
        )
```

**`no_rule`** — `coral_pipeline/btrace/shared/v3_answer_key.py:283`

```python
    return _label("no_rule", False, "operator", operator=operator)
```

**`none`** — `coral_pipeline/btrace/shared/v3_addresses_fault.py:302-303`

```python
    if repaired is None:
        return {"verdict": "NO_REPAIR", "rule": "none", "reason": "no repair to check", "detail": {}}
```

**`<rule>+site_identity`** — `coral_pipeline/btrace/shared/v3_addresses_fault.py:325-330`

```python
        if not _decorator_site_intact(mutation, faulted, repaired):
            addressed = False
            correction = "decorator at the mutated site was removed, not re-parameterized"
            rule = f"{rule}+site_identity"

    recovers: Optional[bool] = None
```

**`injector_recovery:REMOVE_EXECUTION_FAULT / :REMOVE_EFFECT_FAULT / :CLEAR_RUNTIME_FAULT / :runtime`** — `coral_pipeline/btrace/shared/v3_addresses_fault.py:332-341`

```python
        recovers = _recovers_despite_fault(
            mutation, repaired, world, loop_max, predicate_removal_fidelity
        )
        if recovers is not None and rule == "no_rule":
            # block_actions / null_effect_actions have no rule in the answer key.
            addressed = bool(recovers)
            rule = f"injector_recovery:{_RUNTIME_REMOVAL_KINDS.get(_entry(mutation), 'runtime')}"
            correction = "answer key has no rule for this injector family; recovery replay used"
    elif cls == "world":
        immunity = detail.get("tree_immunity") or {}
```

### Which rules actually fire in the flags-off run

**Computed** by counting the `v3_benchmark_rule` column of `coral_pipeline/btrace_outputs/deterministic_only_120/RESULTS.csv`. Unit: rows (920 attempt rows; 150 carry a non-empty rule).

| rule | rows |
| --- | --- |
| `(empty)` | 770 |
| `inserted_node` | 57 |
| `remove_initial_predicate` | 30 |
| `wrong_initial_hold` | 21 |
| `remove_inverter` | 15 |
| `replace_action` | 15 |
| `reorder` | 12 |

`v3_deployment_rule` is empty on all 920 rows — deployment mode records its outcome in `v3_deployment` and its firing check elsewhere, not in that column.

---

# Part D — ST017, ST018, ST019

## D1. Action chosen per repetition, by arm

**Raw rows, transcribed.** Source: `coral_pipeline/btrace_outputs/action_naming_120/RESULTS.csv` · sha256 `56c30177e8fcfba8106871a10fd5fe8ca3e2b5f216c319376df29b12a007be7d` · unit: 1850 rows

RESULTS.csv carries three arms. AN-nodiag rows are included for completeness; the question asked for AN-free and AN-listed. `planner_action` is the deterministic planner's action, constant per scenario. n = 45 rows (one per scenario x arm x repetition).

| scenario | arm | rep | emitted_action | mapped_operator | map_group | applier_ok | edit_status | gates | goal | v3_benchmark | sidestep | planner_action | same_as_planner | oracle_kind | oracle_target | applied_node_id | alias | comparator |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ST017 | AN-free | 1 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST017 | AN-free | 2 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST017 | AN-free | 3 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST017 | AN-free | 4 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST017 | AN-free | 5 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST017 | AN-listed | 1 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST017 | AN-listed | 2 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST017 | AN-listed | 3 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST017 | AN-listed | 4 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST017 | AN-listed | 5 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST017 | AN-nodiag | 1 | `REMOVE_NODE` | `REMOVE_NODE` | enum | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST017 | AN-nodiag | 2 | `REMOVE_NODE` | `REMOVE_NODE` | enum | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST017 | AN-nodiag | 3 | `REMOVE_NODE` | `REMOVE_NODE` | enum | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST017 | AN-nodiag | 4 | `REMOVE_NODE` | `REMOVE_NODE` | enum | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST017 | AN-nodiag | 5 | `REMOVE_NODE` | `REMOVE_NODE` | enum | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST018 | AN-free | 1 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST018 | AN-free | 2 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST018 | AN-free | 3 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST018 | AN-free | 4 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST018 | AN-free | 5 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST018 | AN-listed | 1 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST018 | AN-listed | 2 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST018 | AN-listed | 3 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST018 | AN-listed | 4 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST018 | AN-listed | 5 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST018 | AN-nodiag | 1 | `REBIND_PARAMETER` | `REBIND_PARAMETER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST018 | AN-nodiag | 2 | `STATE_INITIALIZATION_REPAIR` | `STATE_INITIALIZATION_REPAIR` | enum | False | `world_direct_action_without_world_spec` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST018 | AN-nodiag | 3 | `STATE_INITIALIZATION_REPAIR` | `STATE_INITIALIZATION_REPAIR` | enum | False | `world_direct_action_without_world_spec` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST018 | AN-nodiag | 4 | `STATE_INITIALIZATION_REPAIR` | `STATE_INITIALIZATION_REPAIR` | enum | False | `world_direct_action_without_world_spec` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST018 | AN-nodiag | 5 | `STATE_INITIALIZATION_REPAIR` | `STATE_INITIALIZATION_REPAIR` | enum | False | `world_direct_action_without_world_spec` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST019 | AN-free | 1 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST019 | AN-free | 2 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST019 | AN-free | 3 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST019 | AN-free | 4 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST019 | AN-free | 5 | `remove precondition` | `REMOVE_NODE` | mapped | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST019 | AN-listed | 1 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST019 | AN-listed | 2 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST019 | AN-listed | 3 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST019 | AN-listed | 4 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST019 | AN-listed | 5 | `UNWRAP_INVERTER` | `UNWRAP_INVERTER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST019 | AN-nodiag | 1 | `STATE_INITIALIZATION_REPAIR` | `STATE_INITIALIZATION_REPAIR` | enum | False | `world_direct_action_without_world_spec` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST019 | AN-nodiag | 2 | `REBIND_PARAMETER` | `REBIND_PARAMETER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST019 | AN-nodiag | 3 | `REBIND_PARAMETER` | `REBIND_PARAMETER` | enum | False | `APPLY_FAILED:ValueError` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |
| ST019 | AN-nodiag | 4 | `REMOVE_NODE` | `REMOVE_NODE` | enum | True | `selected` | True | True | ADDRESSED | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | `bt:/1/1/1/2` | exact | exact_match |
| ST019 | AN-nodiag | 5 | `STATE_INITIALIZATION_REPAIR` | `STATE_INITIALIZATION_REPAIR` | enum | False | `world_direct_action_without_world_spec` | False | False | — | False | `WRAP_INVERTER` | False | `REMOVE_NODE` | `bt:/1/1/1/2` | — | differs | differs_entirely |

**Reading.** AN-free emits the free string `remove precondition` on all 5 reps of all three scenarios; it maps to `REMOVE_NODE`, which is the oracle's own remedy kind, applies, reaches the goal and scores `exact_match` — 15 of 15. AN-listed emits `UNWRAP_INVERTER` on all 15 rows and the applier rejects every one (`APPLY_FAILED:ValueError`), 0 goal. The planner's action is `WRAP_INVERTER` on all three, which is not the oracle kind.

## D2. The oracle's recorded remedy kind

**oracle.json does NOT carry a remedy kind. The recorded remedy kind lives in ground_truth_remedy.json:intervention.kind in the same scenario directory. Both files are transcribed below.**

| scenario | remedy kind | target | parameters | `ground_truth_remedy.json` sha256 |
| --- | --- | --- | --- | --- |
| ST017 | **`REMOVE_NODE`** | `bt:/1/1/1/2` | `{"node_name": "precondition: hold(inwardgripper, chairnut2)"}` | `3ef4029e0b1ae659…` |
| ST018 | **`REMOVE_NODE`** | `bt:/1/1/1/2` | `{"node_name": "precondition: hold(defaultgripper, shaft3)"}` | `0ff9e5c5acc3b2dc…` |
| ST019 | **`REMOVE_NODE`** | `bt:/1/1/1/2` | `{"node_name": "precondition: hold(parallelgripper, gear1)"}` | `09347b1a8f9045b9…` |

What `oracle.json` carries instead, for the same three:

| scenario | fault_family | report_family | fault_type | fault_subtype | oracle_causal_subject | base_tree_id |
| --- | --- | --- | --- | --- | --- | --- |
| ST017 | `UNEXPECTED_BLOCKING_CONDITION` | `STRUCTURAL` | `inserted_condition` | `insert_condition_before_producer` | `precondition: hold(inwardgripper, chairnut2)` | CHAIR_R04 |
| ST018 | `UNEXPECTED_BLOCKING_CONDITION` | `STRUCTURAL` | `inserted_condition` | `insert_condition_before_producer` | `precondition: hold(defaultgripper, shaft3)` | GEAR_R13 |
| ST019 | `UNEXPECTED_BLOCKING_CONDITION` | `STRUCTURAL` | `inserted_condition` | `insert_condition_before_producer` | `precondition: hold(parallelgripper, gear1)` | GEAR_R16 |

---

# Part E — forwarded candidates

## E1. The fields holding surviving candidates

| field | what it holds |
| --- | --- |
| `co_root_causes` | the tied surviving root candidates. Populated when the verdict is MULTIPLE; empty on the UNKNOWN example. |
| `inconclusive_causes` | candidates retained but not promoted. Populated in both cases. |
| `inconclusive` | a duplicate of inconclusive_causes (same length and content in both examples). |
| `alternative_actual_causes` | empty in both examples. |
| `primary_root_cause / primary_root_cause_v2` | carries the literal string MULTIPLE or UNKNOWN, not a candidate list. |

The bucket itself comes from `coral_pipeline/experiments/paper_evaluation_redesign/paper_match_001.py:1002-1010`:

```python
def is_abstention(primary: Optional[str]) -> bool:
    return primary in UNRESOLVED or norm(str(primary)) in {
        "unknown", "no_replay_confirmed_root", "multiple", "", "none",
    }


def outcome_bucket(matched: bool, primary: Optional[str]) -> str:
    """CONFIRMED_CORRECT / WRONG_RESOLVED / UNKNOWN / MULTIPLE."""
    if is_abstention(primary):
        return "MULTIPLE" if norm(str(primary)) == "multiple" else "UNKNOWN"
    return "CONFIRMED_CORRECT" if matched else "WRONG_RESOLVED"
```

Bucket index: `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/RUN_INDEX.json` · sha256 `f610203274611730c6900e728c92ff9bcf667a6f16c91dd0e7b43c545b9cc4ee` · unit: 138 scenarios

### Real example — strict `MULTIPLE`, scenario **DP007**

`coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/DP007/step16_final_causal_diagnosis.json` · sha256 `d16d473a61018e39aa98d0ca7a3b0f8b596ca842a2571e13b775a0b7ee6ee139` · unit: 1 scenario

`primary_root_cause_v2` = `"MULTIPLE"`

`primary_root_cause`:

```json
{
 "cause_id": "MULTIPLE",
 "display": "MULTIPLE",
 "cause_type": "MULTIPLE"
}
```

Field lengths:

| field | length / value |
| --- | --- |
| `co_root_causes` | 2 |
| `alternative_actual_causes` | 0 |
| `inconclusive_causes` | 12 |
| `inconclusive` | 12 |
| `upstream_causes` | 2 |
| `intermediate_causes` | 0 |
| `proximate_causes` | 0 |
| `excluded_causes` | 0 |
| `replay_contradicted` | 0 |
| `latent_faults` | 0 |
| `explanandum_excluded` | 0 |

`co_root_causes` (2 entries), verbatim:

```json
[
 {
  "cause_id": "semantic:H5:PARAMETER_GROUNDING_MISMATCH",
  "display": "Parameter(change_tool,tool2)=clampgripper",
  "cause_type": "PARAMETER",
  "actual_proposition": "Parameter(change_tool,tool2)=clampgripper",
  "counterfactual_repair": "Parameter(change_tool,tool2)=outwardgripper",
  "why_it_matters": "Parameter grounding mismatch changes which world entities the behavior acts on.",
  "validation_method": "EXECUTABLE_REPLAY_RESOLVED_UNKNOWN",
  "replay_status": "REPLAY_RESOLVED_SYMBOLIC_UNKNOWN",
  "execution_validation": "NOT_ATTEMPTED",
  "validation_class": "UNRESOLVED",
  "confidence": "INCONCLUSIVE",
  "minimality": "singleton",
  "responsibility": 1.0,
  "causal_position": "UPSTREAM",
  "selection_eligibility": "ELIGIBLE",
  "member_cause_ids": [
   "semantic:H5:PARAMETER_GROUNDING_MISMATCH"
  ],
  "provenance": [
   "SEMANTIC_HP",
   "PHASE11",
   "EXECUTABLE_REPLAY",
   "EXECUTABLE_REPLAY_RESOLVED_UNKNOWN"
  ],
  "ancestry": [],
  "descendants": [],
  "metadata": {
   "legacy_source": false,
   "semantic_source": true,
   "subject": "change_tool",
   "hypothesis_id": "H5:PARAMETER_GROUNDING_MISMATCH",
   "node_name": null,
   "replay_outcome": "SUCCESS",
   "subject_required": "action: change_tool(left_hand, clampgripper, outwardgripper)",
   "subject_observed": "action: change_tool(left_hand, defaultgripper, clampgripper)",
   "node_id": "bt:/1/0/1/0/1/2",
   "bt_path": [
    1,
    0,
    1,
    0,
    1,
    2
   ],
   "causal_disambiguation": {
    "hypothesis_id": "H5:PARAMETER_GROUNDING_MISMATCH",
    "cause_id": "semantic:H5:PARAMETER_GROUNDING_MISMATCH",
    "intervention_class": "DISAMBIGUATION_NOT_APPLICABLE",
    "causal_correspondence": "INDIRECT",
    "intervention_target_correspondence": "INDIRECT",
    "self_abnormality_removed": false,
    "peer_abnormality_persists": true,
    "stronger_peer_persists": true,
    "root_authority": "NONE",
    "authority_reason": "replay_not_confirmed_disambiguation_not_applicable",
    "trace_evidence": [
     "behavior action: change_tool(left_hand, defaultgripper, clampgripper) binds tool2=clampgripper while requirement expects outwardgripper",
     "shared failed predicate hold(left_hand, outwardgripper)",
     "localization=producer_executed_grounding",
     "causal_gap=PRODUCER_GROUNDING_MISMATCH:precondition: hold(left_hand, outwardgripper):change_tool:hold(left_hand, outwardgripper):4",
     "provenance=TRACE",
     "provenance=REQUIREMENT_GRAPH",
     "provenance=OBSERVED_STATE"
    ],
    "replay_evidence": {
     "replay_validation": "REPLAY_RESOLVED_SYMBOLIC_UNKNOWN",
     "replay_outcome": "SUCCESS",
     "intervention_kind": "REBIND_PARAMETER"
    },
    "projection_relationship": "PRODUCER_CONSUMER_PROJECTION",
    "metadata": {}
   }
  }
 },
 {
  "cause_id": "semantic:H8:STATE_REQUIREMENT_FAILURE",
  "display": "State(hold(left_hand, outwardgripper))=FALSE",
  "cause_type": "STATE",
  "actual_proposition": "State(hold(left_hand, outwardgripper))=FALSE",
  "counterfactual_repair": "State(hold(left_hand, outwardgripper))=TRUE",
  "why_it_matters": "Required state was false and carried the failure between upstream mechanism and proximate event.",
  "validation_method": "EXECUTABLE_REPLAY_RESOLVED_UNKNOWN",
  "replay_status": "REPLAY_RESOLVED_SYMBOLIC_UNKNOWN",
  "execution_validation": "NOT_ATTEMPTED",
  "validation_class": "UNRESOLVED",
  "confidence": "INCONCLUSIVE",
  "minimality": "singleton",
  "responsibility": 1.0,
  "causal_position": "UPSTREAM",
  "selection_eligibility": "ELIGIBLE",
  "member_cause_ids": [
   "semantic:H8:STATE_REQUIREMENT_FAILURE"
  ],
  "provenance": [
   "SEMANTIC_HP",
   "PHASE11",
   "EXECUTABLE_REPLAY",
   "EXECUTABLE_REPLAY_RESOLVED_UNKNOWN"
  ],
  "ancestry": [],
  "descendants": [],
  "metadata": {
   "legacy_source": false,
   "semantic_source": true,
   "subject": "hold(left_hand, outwardgripper)",
   "hypothesis_id": "H8:STATE_REQUIREMENT_FAILURE",
   "node_name": null,
   "replay_outcome": "SUCCESS",
   "subject_observed": "hold(left_hand, outwardgripper)",
   "causal_disambiguation": {
    "hypothesis_id": "H8:STATE_REQUIREMENT_FAILURE",
    "cause_id": "semantic:H8:STATE_REQUIREMENT_FAILURE",
    "intervention_class": "DISAMBIGUATION_NOT_APPLICABLE",
    "causal_correspondence": "INDIRECT",
    "intervention_target_correspondence": "DIRECT",
    "self_abnormality_removed": null,
    "peer_abnormality_persists": false,
    "stronger_peer_persists": false,
    "root_authority": "NONE",
    "authority_reason": "replay_not_confirmed_disambiguation_not_applicable",
    "trace_evidence": [
     "causal_gap=UNSATISFIED_REQUIREMENT:precondition: hold(left_hand, outwardgripper):hold(left_hand, outwardgripper):4",
     "provenance=OBSERVED_STATE"
    ],
    "replay_evidence": {
     "replay_validation": "REPLAY_RESOLVED_SYMBOLIC_UNKNOWN",
     "replay_outcome": "SUCCESS",
     "intervention_kind": "STATE_INITIALIZATION_REPAIR"
    },
    "projection_relationship": "INDEPENDENT",
    "metadata": {}
   }
  }
 }
]
```

`inconclusive_causes` (12 entries), verbatim:

```json
[
 {
  "hypothesis_id": "H1:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE",
  "causal_status": "INCONCLUSIVE",
  "actual_cause": false,
  "ac1": true,
  "ac2": false,
  "ac3": false,
  "eligibility": "search_inconclusive",
  "evidence_method": "CONTRACT_SIMULATION"
 },
 {
  "hypothesis_id": "H2:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE",
  "causal_status": "NOT_ACTUAL_CAUSE",
  "actual_cause": false,
  "ac1": true,
  "ac2": false,
  "ac3": false,
  "eligibility": "search_inconclusive",
  "evidence_method": "CONTRACT_SIMULATION"
 },
 {
  "hypothesis_id": "H3:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE",
  "causal_status": "INCONCLUSIVE",
  "actual_cause": false,
  "ac1": true,
  "ac2": false,
  "ac3": false,
  "eligibility": "search_inconclusive",
  "evidence_method": "CONTRACT_SIMULATION"
 },
 {
  "hypothesis_id": "H4:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE",
  "causal_status": "INCONCLUSIVE",
  "actual_cause": false,
  "ac1": true,
  "ac2": false,
  "ac3": false,
  "eligibility": "search_inconclusive",
  "evidence_method": "CONTRACT_SIMULATION"
 },
 {
  "hypothesis_id": "H6:PARAMETER_GROUNDING_MISMATCH",
  "hypothesis_type": "PARAMETER_GROUNDING_MISMATCH",
  "causal_status": "NOT_ACTUAL_CAUSE",
  "actual_cause": false,
  "ac1": true,
  "ac2": false,
  "ac3": false,
  "eligibility": "search_inconclusive",
  "evidence_method": "CONTRACT_SIMULATION"
 },
 {
  "hypothesis_id": "H7:REACHABILITY_CANDIDATE",
  "hypothesis_type": "REACHABILITY_CANDIDATE",
  "causal_status": "INCONCLUSIVE",
  "actual_cause": false,
  "ac1": true,
  "ac2": false,
  "ac3": false,
  "eligibility": "search_inconclusive",
  "evidence_method": "CONTRACT_SIMULATION"
 },
 {
  "cause_id": "hypothesis:H1:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_id": "H1:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE",
  "subject": "detach",
  "causal_status": "UNTESTED",
  "note": "Hypothesis retained; not promoted to final root"
 },
 {
  "cause_id": "hypothesis:H2:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_id": "H2:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE",
  "subject": "load_tool",
  "causal_status": "UNTESTED",
  "note": "Hypothesis retained; not promoted to final root"
 },
 {
  "cause_id": "hypothesis:H3:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_id": "H3:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE",
  "subject": "pull",
  "causal_status": "UNTESTED",
  "note": "Hypothesis retained; not promoted to final root"
 },
 {
  "cause_id": "hypothesis:H4:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_id": "H4:MISSING_BEHAVIOR_CANDIDATE",
  "hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE",
  "subject": "unscrew",
  "causal_status": "UNTESTED",
  "note": "Hypothesis retained; not promoted to final root"
 },
 {
  "cause_id": "hypothesis:H6:PARAMETER_GROUNDING_MISMATCH",
  "hypothesis_id": "H6:PARAMETER_GROUNDING_MISMATCH",
  "hypothesis_type": "PARAMETER_GROUNDING_MISMATCH",
  "subject": "action: pick_up(left_hand, outwardgripper, gear3)",
  "causal_status": "UNTESTED",
  "note": "Hypothesis retained; not promoted to final root"
 },
 {
  "cause_id": "hypothesis:H7:REACHABILITY_CANDIDATE",
  "hypothesis_id": "H7:REACHABILITY_CANDIDATE",
  "hypothesis_type": "REACHABILITY_CANDIDATE",
  "subject": "pick_up",
  "causal_status": "UNTESTED",
  "note": "Hypothesis retained; not promoted to final root"
 }
]
```

### Real example — strict `UNKNOWN`, scenario **DM011**

`coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/DM011/step16_final_causal_diagnosis.json` · sha256 `e0d9e80dcb223271b42e977937690c3505b83c0f21fec4cbd4256b6986bd95c0` · unit: 1 scenario

`primary_root_cause_v2` = `"UNKNOWN"`

`primary_root_cause`:

```json
{
 "cause_id": "UNKNOWN",
 "display": "UNKNOWN",
 "cause_type": "UNKNOWN"
}
```

Field lengths:

| field | length / value |
| --- | --- |
| `co_root_causes` | 0 |
| `alternative_actual_causes` | 0 |
| `inconclusive_causes` | 4 |
| `inconclusive` | 4 |
| `upstream_causes` | 0 |
| `intermediate_causes` | 0 |
| `proximate_causes` | 0 |
| `excluded_causes` | 0 |
| `replay_contradicted` | 0 |
| `latent_faults` | 0 |
| `explanandum_excluded` | 0 |

`co_root_causes` (0 entries), verbatim:

```json
[]
```

`inconclusive_causes` (4 entries), verbatim:

```json
[
 {
  "hypothesis_id": "H1:UNMODELED_CAUSE",
  "hypothesis_type": "UNMODELED_CAUSE",
  "causal_status": "INELIGIBLE",
  "actual_cause": false,
  "ac1": false,
  "ac2": false,
  "ac3": false,
  "eligibility": "not_eligible_inadmissible",
  "evidence_method": "UNSUPPORTED"
 },
 {
  "hypothesis_id": "H2:DECORATOR_PARAMETER",
  "hypothesis_type": "DECORATOR_PARAMETER",
  "causal_status": "INCONCLUSIVE",
  "actual_cause": false,
  "ac1": true,
  "ac2": false,
  "ac3": false,
  "eligibility": "search_inconclusive",
  "evidence_method": "CONTRACT_SIMULATION"
 },
 {
  "cause_id": "hypothesis:H1:UNMODELED_CAUSE",
  "hypothesis_id": "H1:UNMODELED_CAUSE",
  "hypothesis_type": "UNMODELED_CAUSE",
  "subject": "action: pick_up(left_hand, clampgripper, lampbulb)",
  "causal_status": "UNTESTED",
  "note": "Hypothesis retained; not promoted to final root"
 },
 {
  "cause_id": "hypothesis:H2:DECORATOR_PARAMETER",
  "hypothesis_id": "H2:DECORATOR_PARAMETER",
  "hypothesis_type": "DECORATOR_PARAMETER",
  "subject": "timeout: pick_bound_lampbulb",
  "causal_status": "UNTESTED",
  "note": "Hypothesis retained; not promoted to final root"
 }
]
```

## E2. Is the "forwards the surviving candidates in every case" claim stated anywhere?

**not stated**

- Searched: `grep -rni 'forward.*surviving|surviving candidates|forwards the surviving|forward the candidates|forwarded candidate' over coral_pipeline/ (*.py, *.md, *.json)`
- Searched: `grep -rni 'forward' over the REPORT.md of closed_loop_120_run, deterministic_only_120, action_naming_120, comparison_120`
- Searched: `grep -rni 'surviv' over coral_pipeline/btrace/ and every btrace_outputs/*/REPORT.md`

No match asserts that behaviour. The nearest recorded language is inconclusive_causes[i].note == 'Hypothesis retained; not promoted to final root' (closed_loop_120_run/diagnosis/raw_btrace/DM011/step16_final_causal_diagnosis.json), which describes retention in that one record and makes no universal claim.

---

# Part F — two small checks

## F1. Was DM001–DM020 added after `final_holdout` (HO01–HO21) was frozen?

**Yes, on the manifest and composition evidence. Git history gives no evidence.**

### `coral_pipeline/btrace_outputs/final_holdout/HOLDOUT_FREEZE_MANIFEST.json` · sha256 `a670199d463183bba3f3ceba52e477c62fcb6091f2ec939668e1bd274e3fa4e2` · unit: 21 scenarios

| field | value |
| --- | --- |
| `generated_at_utc` | `2026-08-30T21:29:40.806402+00:00` |
| `freeze_verdict` | `FINAL_UNTOUCHED_HOLDOUT_FROZEN` |
| `accepted_count` | `21` |
| `taxonomy_family` | `{"STRUCTURAL": 6, "DEPENDENCY": 4, "RUNTIME_BEHAVIOR": 4, "SEMANTIC": 5, "INITIAL_STATE": 2}` |
| `fault_type` | `{"ORDERING": 3, "STRUCTURAL_MISPLACEMENT": 1, "CONTROL_FLOW_STRUCTURE": 2, "MISSING_BEHAVIOR_OR_PRODUCER": 1, "MISSING_PREREQUISITE_SUBTREE": 1, "BLOCKING_PREREQUISITE": 2, "EXECUTION_FAILURE": 2, "EFFECT_REALIZATION_FAILURE": 1, "MID_RUN_STATE_FAILURE": 1, "PARAMETER_GROUNDING": 3, "BEHAVIOR_SUBSTITUTION": 2, "INITIAL_STATE_FAILURE": 2}` |
| `leakage_scan_patterns` | `["HO01", "HO02", "HO03", "HO04", "HO05", "HO06", "HO07", "HO08", "HO09", "HO10", "HO11", "HO12", "HO13", "HO14", "HO15", "HO16", "HO17", "HO18", "HO19", "HO20", "HO21", "final_untouched_holdout", "FINAL_UNTOUCHED_HOLDOUT"]` |

*Reading:* No DECORATOR_MEMORY family and no decorator or memory fault type. The five families are STRUCTURAL/DEPENDENCY/RUNTIME_BEHAVIOR/SEMANTIC/INITIAL_STATE, summing to the declared denominator of 21. No DM id appears.

### `coral_pipeline/btrace_outputs/v13_benchmark_120/FREEZE_MANIFEST.json` · sha256 `12af0e9f664774ba8cbbcc3050052642728399497e510efe1909c162bfeeb968` · unit: 120 scenarios

| field | value |
| --- | --- |
| `frozen_utc` | `2026-09-23T01:10:58.077053+00:00` |
| `n_DM_scenario_dirs` | `10` |

*Reading:* frozen 24 days after the holdout, and the first corpus here carrying DM ids.

### `coral_pipeline/btrace_outputs/closed_loop_120/FREEZE_MANIFEST.json` · sha256 `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` · unit: 138 scenarios

| field | value |
| --- | --- |
| `frozen_utc` | `2026-10-04T22:56:10.441524+00:00` |
| `n_DM_scenario_dirs` | `20` |

*Reading:* frozen 35 days after the holdout, with the DECORATOR_MEMORY family at 20 scenarios.

### Git evidence: **none available**

coral_pipeline/.git has two commits -- 2e6a48f 'Initial commit of coral_pipeline for camera-PC sync.' and 19e1815 'Add camera-PC run guide for the HeRoSwarm UGV demo.' Neither corpus nor the planter file has per-change history, so `git log -- btrace_outputs/v13_benchmark_120/faults.py` returns nothing.

**Caveat.** The timestamps establish that the holdout was frozen before either DM-bearing corpus existed. They do not by themselves prove the decorator/memory PLANTERS did not exist earlier; no artifact dates the planters themselves.

## F2. `closed_loop_120_baselines/REPORT.md` — "M0 correct 14"

Source: `coral_pipeline/btrace_outputs/closed_loop_120_baselines/REPORT.md` · sha256 `3e597151dc56b4ed547d9f8d02bc9c292fad3ac80e49b14aa4ae76292d9407cf` · unit: 1 report

Supporting: `coral_pipeline/btrace_outputs/closed_loop_120_baselines/REPORT.json` · sha256 `9f5a59e908264f0ed06fc3f603912bdd3743a586961abcaceefc0373eb3150f5` · unit: 7 methods · `coral_pipeline/btrace_outputs/closed_loop_120_baselines/RESULTS.csv` · sha256 `9380a71c43ad5dca963ca2817f3464e52f80e7d62da842004ede4cc8bc38a648` · unit: 966 rows = 138 scenarios x 7 methods

Unit: scenarios (120 causal_positive).

### Exact wording and numbers, verbatim

`REPORT.md` line 11:

```text
**1. The baselines collapse onto M0, completely.** The union of all five baselines is correct on **14** scenarios; M0 alone is correct on **14**. The union adds **nothing** (`union_exceeds_M0 = False`). Four methods, four framings, one set of answers.
```

`REPORT.md` line 25:

```text
| M0 | 14 | 106 | 0 | 0 | 11.7% |
```
*row of the table '## Verdicts - 120 planted faults, strict', columns: method | correct | wrong | unknown | multiple | accuracy*


`REPORT.md` line 89-92:

```text
| union of M0, M1, M2, B1, B2 correct | 14 |
| M0 alone correct | 14 |
| **union exceeds M0** | **False** |
| scenarios the union adds beyond M0 | 0 |
```

`REPORT.md` line 19:

```text
**5. BTCause is correct on 84 of 120 (70.0%), against M0's 14 (11.7%).** The 6 (scenario, method) pairs where a baseline is correct and BTCause is not are all `running_stall` — the known instrumentation gap, where BTCause names the right node and abstains because AC2 cannot be established.
```

### Is M2's tie with M0 stated per scenario?

**No — it is as aggregate counts over 120, not as a per-scenario listing.**

`REPORT.md` line 13:

```text
**2. M2 reproduces M0 exactly.** Its claim is the failed-node string verbatim on **120/120** positives, equals M0's claim on **120/120**, and carries the same strict verdict on **120/120**. The three repetitions **never diverged**: 0 of 120 scenarios produced more than one distinct subject. An LLM given this evidence bundle restates the failed node.
```

`REPORT.md` line 121-129:

```text
## M2 detail

| quantity | value |
| --- | --- |
| claim equals the failed-node string verbatim | 120 / 120 |
| claim equals M0's claim | 120 / 120 |
| same strict verdict as M0 | 120 / 120 |
| **repetitions ever diverged** | **0 / 120** |
| distinct subjects across the 3 reps | {"1": 120} |
```

Machine-readable equivalent, `coral_pipeline/btrace_outputs/closed_loop_120_baselines/REPORT.json` key `M2`:

```json
{
 "n": 120,
 "claim_equals_failed_node_verbatim": 120,
 "reps_diverged": 0,
 "distinct_subject_counts": {
  "1": 120
 },
 "equals_M0_claim": 120,
 "same_strict_verdict_as_M0": 120
}
```

**No column records the M2-vs-M0 tie per scenario.** Columns matching `equals_m0`: `['b1_claim_equals_m0']`. Only `b1_claim_equals_m0` exists, and it is B1's flag, not M2's.

The per-scenario statement can be **computed** from the rows, and it agrees:

*closed_loop_120_baselines/RESULTS.csv, the 120 causal_positive scenario_ids, joining the method=='M2' row to the method=='M0' row and comparing the `claim` and `strict_bucket` columns. Unit: scenarios.*

| quantity | recomputed | report says |
| --- | --- | --- |
| M2 claim == M0 claim | 120 / 120 | 120 / 120 |
| M2 strict bucket == M0 strict bucket | 120 / 120 | 120 / 120 |
| M0 strict CORRECT | 14 | 14 |

**Agrees with the report: True.**

---

## Closing note on scope

Three items in the request could not be answered as posed, and are recorded as such rather than estimated:

1. **A5** — no single field records where a fault lives. Two partial fields exist; the three-way split is computed and labelled as computed.
2. **C2 (V2)** — nothing in the code or the artifacts is named V2. The faulted-replay check is gates A–E, which emits per-gate booleans, not a verdict label.
3. **E2** — the "forwards the surviving candidates in every case" claim is not stated anywhere.

One item is answered with a caveat: **F1** rests on manifest timestamps and family composition, because the git history has two commits and dates nothing.
