# X6 summary

Checksum: see CHECKSUM.json (heldout120 matched before scoring).

## Bucket counts on the 120 (Correct / Wrong / Multiple / Unknown)

- M0 stored **strict**: CORRECT 14 / WRONG 106 / MULTIPLE 0 / UNKNOWN 0
- M0 stored **loose**: CORRECT 29 / WRONG 91 / MULTIPLE 0 / UNKNOWN 0
- M0 recomputed **strict**: CORRECT 14 / WRONG 106 / MULTIPLE 0 / UNKNOWN 0
- M0 recomputed loose: *(not available)*
- M2 stored **strict**: CORRECT 14 / WRONG 106 / MULTIPLE 0 / UNKNOWN 0
- M2 stored **loose**: CORRECT 29 / WRONG 91 / MULTIPLE 0 / UNKNOWN 0
- M2 fresh **strict**: CORRECT 14 / WRONG 106 / MULTIPLE 0 / UNKNOWN 0
- M2 fresh **loose**: CORRECT 29 / WRONG 91 / MULTIPLE 0 / UNKNOWN 0
- B1 stored **strict**: CORRECT 10 / WRONG 79 / MULTIPLE 0 / UNKNOWN 31
- B1 stored **loose**: CORRECT 15 / WRONG 74 / MULTIPLE 0 / UNKNOWN 31
- B1 recomputed **strict**: CORRECT 10 / WRONG 79 / MULTIPLE 0 / UNKNOWN 31
- B1 recomputed loose: *(not available)*
- BTCause stored **strict**: CORRECT 91 / WRONG 1 / MULTIPLE 11 / UNKNOWN 17
- BTCause stored **loose**: CORRECT 77 / WRONG 15 / MULTIPLE 11 / UNKNOWN 17
- BTCause rerun **strict**: CORRECT 91 / WRONG 1 / MULTIPLE 11 / UNKNOWN 17
- BTCause rerun **loose**: CORRECT 77 / WRONG 15 / MULTIPLE 11 / UNKNOWN 17

## Correct per fault family (6 × 20)

| family | M0 stored strict | M2 stored strict | B1 stored strict | BTCause stored strict |
| --- | ---: | ---: | ---: | ---: |
| STRUCTURAL | 4 | 4 | 4 | 20 |
| DEPENDENCY | 6 | 6 | 6 | 20 |
| SEMANTIC | 0 | 0 | 0 | 15 |
| RUNTIME | 4 | 4 | 0 | 4 |
| INITIAL_STATE | 0 | 0 | 0 | 17 |
| DECORATOR_MEMORY | 0 | 0 | 0 | 15 |

## Correct per fault type (stored, strict)

| fault type | n | M0 | M2 | B1 | BTCause |
| --- | ---: | ---: | ---: | ---: | ---: |
| behavior_substitution | 5 | 0 | 0 | 0 | 5 |
| blocking_prerequisite | 6 | 6 | 6 | 6 | 6 |
| control_flow_substitution | 4 | 0 | 0 | 0 | 4 |
| drop_object_loss | 4 | 0 | 0 | 0 | 0 |
| effect_realization | 4 | 0 | 0 | 0 | 0 |
| environment_state | 10 | 0 | 0 | 0 | 10 |
| execution_failure | 4 | 0 | 0 | 0 | 4 |
| inserted_action | 4 | 0 | 0 | 0 | 4 |
| inserted_condition | 4 | 4 | 4 | 4 | 4 |
| inverter_inserted | 5 | 0 | 0 | 0 | 5 |
| inverter_removed | 5 | 0 | 0 | 0 | 5 |
| memory_substitution | 5 | 0 | 0 | 0 | 5 |
| midrun_belief_loss | 4 | 0 | 0 | 0 | 0 |
| misplacement | 4 | 0 | 0 | 0 | 4 |
| missing_behavior | 7 | 0 | 0 | 0 | 7 |
| missing_prerequisite_subtree | 7 | 0 | 0 | 0 | 7 |
| ordering | 4 | 0 | 0 | 0 | 4 |
| parameter_grounding_consumer | 5 | 0 | 0 | 0 | 5 |
| parameter_grounding_producer | 5 | 0 | 0 | 0 | 0 |
| parameter_grounding_split_usage | 5 | 0 | 0 | 0 | 5 |
| running_stall | 4 | 4 | 4 | 0 | 0 |
| timeout_duration | 5 | 0 | 0 | 0 | 0 |
| wrong_initial_hold | 10 | 0 | 0 | 0 | 7 |

## 18 controls: named a cause / abstained

| id | M0 recomputed | M2 stored | B1 recomputed | BTCause stored |
| --- | --- | --- | --- | --- |
| HO-NC01 | abstained | named_a_cause | abstained | abstained |
| HO-NC02 | abstained | named_a_cause | abstained | abstained |
| HO-NC03 | abstained | named_a_cause | abstained | abstained |
| HO-NC04 | abstained | named_a_cause | abstained | abstained |
| HO-NC05 | abstained | named_a_cause | abstained | abstained |
| HO-NC06 | abstained | named_a_cause | abstained | abstained |
| HO-NC07 | abstained | named_a_cause | abstained | abstained |
| HO-NC08 | abstained | named_a_cause | abstained | abstained |
| HO-NC09 | abstained | named_a_cause | abstained | abstained |
| HO-NC10 | abstained | named_a_cause | abstained | abstained |
| HO-NC11 | abstained | named_a_cause | abstained | abstained |
| HO-NC12 | abstained | named_a_cause | abstained | abstained |
| HO-NC13 | abstained | named_a_cause | abstained | abstained |
| HO-NC14 | abstained | named_a_cause | abstained | abstained |
| HO-NC15 | abstained | named_a_cause | abstained | abstained |
| HO-NC16 | abstained | named_a_cause | abstained | abstained |
| HO-NC17 | abstained | named_a_cause | abstained | abstained |
| HO-NC18 | abstained | named_a_cause | abstained | abstained |

Totals named a cause: M0 0/18, M2 18/18, B1 0/18, BTCause 0/18.

## Union of Correct sets (stored, strict)

- union(M0,M1,M2,B1,B2) size **14** ids `['HO-DP15', 'HO-DP16', 'HO-DP17', 'HO-DP18', 'HO-DP19', 'HO-DP20', 'HO-RT17', 'HO-RT18', 'HO-RT19', 'HO-RT20', 'HO-ST17', 'HO-ST18', 'HO-ST19', 'HO-ST20']`
- equals M0 Correct set (14): **True**
- B1 Correct ⊆ M0 Correct: **True** (B1 ['HO-DP15', 'HO-DP16', 'HO-DP17', 'HO-DP18', 'HO-DP19', 'HO-DP20', 'HO-ST17', 'HO-ST18', 'HO-ST19', 'HO-ST20'])

## Spot-check (first two IDs per family)

| scenario | family | planted | M0 | M0 bucket | M2 | M2 bucket | B1 | B1 bucket | BTCause | BTCause bucket |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| HO-ST01 | STRUCTURAL | sequence: insert(left_hand, outwardgripper, gear2, shaft2) child or... | precondition: hold(left_hand, outwardgripper) | WRONG | precondition: hold(left_hand, outwardgripper) | WRONG | precondition: hold(left_hand, outwardgripper) | WRONG | Order(action: change_tool(left_hand, clampgripper, outwardgripper)) | CORRECT |
| HO-ST02 | STRUCTURAL | sequence: screw(left_hand, clampgripper, lampbulb, lampbase) child ... | precondition: hold(left_hand, clampgripper) | WRONG | precondition: hold(left_hand, clampgripper) | WRONG | precondition: hold(left_hand, clampgripper) | WRONG | Order(action: change_tool(left_hand, inwardgripper, clampgripper)) | CORRECT |
| HO-DP01 | DEPENDENCY | action: change_tool(left_hand, outwardgripper, parallelgripper) | precondition: hold(left_hand, parallelgripper) | WRONG | precondition: hold(left_hand, parallelgripper) | WRONG | precondition: hold(left_hand, parallelgripper) | WRONG | Present(change_tool)=FALSE | CORRECT |
| HO-DP02 | DEPENDENCY | action: change_tool(left_hand, defaultgripper, outwardgripper) | precondition: hold(left_hand, outwardgripper) | WRONG | precondition: hold(left_hand, outwardgripper) | WRONG | precondition: hold(left_hand, outwardgripper) | WRONG | Present(change_tool)=FALSE | CORRECT |
| HO-SM01 | SEMANTIC | precondition: hold(left_hand, parallelgripper) | precondition: hold(left_hand, parallelgripper) | WRONG | precondition: hold(left_hand, parallelgripper) | WRONG | precondition: hold(left_hand, parallelgripper) | WRONG | Parameter(hold,arg1)=parallelgripper | CORRECT |
| HO-SM02 | SEMANTIC | precondition: hold(left_hand, outwardgripper) | precondition: hold(left_hand, outwardgripper) | WRONG | precondition: hold(left_hand, outwardgripper) | WRONG | precondition: hold(left_hand, outwardgripper) | WRONG | Parameter(hold,arg1)=outwardgripper | CORRECT |
| HO-RT01 | RUNTIME | action: insert(left_hand, outwardgripper, gear2, shaft2) | action: insert(left_hand, outwardgripper, gear2, shaft2) | WRONG | action: insert(left_hand, outwardgripper, gear2, shaft2) | WRONG | UNKNOWN | UNKNOWN | BehaviorOutcome(action: insert(left_hand, outwardgripper, gear2, sh... | CORRECT |
| HO-RT02 | RUNTIME | action: place(left_hand, outwardgripper, lampshade, lampbulb) | action: place(left_hand, outwardgripper, lampshade, lampbulb) | WRONG | action: place(left_hand, outwardgripper, lampshade, lampbulb) | WRONG | UNKNOWN | UNKNOWN | BehaviorOutcome(action: place(left_hand, outwardgripper, lampshade,... | CORRECT |
| HO-IS01 | INITIAL_STATE | hold(left_hand, inwardgripper) | precondition: hold(left_hand, outwardgripper) | WRONG | precondition: hold(left_hand, outwardgripper) | WRONG | precondition: hold(left_hand, outwardgripper) | WRONG | State(hold(left_hand, inwardgripper))=TRUE | CORRECT |
| HO-IS02 | INITIAL_STATE | hold(left_hand, parallelgripper) | precondition: hold(left_hand, outwardgripper) | WRONG | precondition: hold(left_hand, outwardgripper) | WRONG | precondition: hold(left_hand, outwardgripper) | WRONG | MULTIPLE | MULTIPLE |
| HO-DM01 | DECORATOR_MEMORY | inverter: flip_hold(left_hand, clampgripper) | precondition: hold(left_hand, clampgripper) | WRONG | precondition: hold(left_hand, clampgripper) | WRONG | UNKNOWN | UNKNOWN | GuardPolarity(inverter: flip_hold(left_hand, clampgripper); action:... | CORRECT |
| HO-DM02 | DECORATOR_MEMORY | inverter: flip_hold(left_hand, outwardgripper) | precondition: hold(left_hand, outwardgripper) | WRONG | precondition: hold(left_hand, outwardgripper) | WRONG | UNKNOWN | UNKNOWN | GuardPolarity(inverter: flip_hold(left_hand, outwardgripper); actio... | CORRECT |

## Disagreements by stage

- X1 re-score vs stored: see X1_RESCORE.md (none if empty disagreements)
- X2 M0 code vs stored: 0
- X2 B1 code vs stored: 0
- X2 M0 raw-trace vs code: 19
- X3 majority vs stored: 0
- X3 per-run vs stored: 1
- X3 bundle canonical diffs: 0
- X4 HO-120 diagnosis diffs: 0
- X4 control diagnosis diffs: 0
- X5 independent vs project (strict): 302

## Model calls

- cap file: `{'formula': '120 HO-120 + 18 controls × 3 reps', 'hard_cap': 414, 'max_json_retries': 2, 'model': 'gpt-4o-mini', 'note': 'every HTTP completion counts; a retry that would pass the cap stops', 'planned_calls': 414, 'prompt_id': 'PAPER-LLM-DX-v1', 'temperature': 0.0}`
- counter: `{'cap': 414, 'planned': 414, 'used': 414, 'utc': '2026-11-08T20:04:37.471574+00:00'}`

## Missing / not reproducible

- M0/B1 were never stored for the 18 controls; X2 recomputed them.
- This snapshot's coral_pipeline git tag `btcause-frozen-ho` is 90ebb671; parent repo git history is empty.
- Independent raw-trace M0 uses last FAILURE on the last tick; the runner's `final_node` is py_trees `root.tip()`, which can differ.
