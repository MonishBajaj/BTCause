# Diagnosis baselines on closed_loop_120

Corpus `closed_loop_120`, hash `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` (recomputed; matches the frozen manifest: True). Sealed v13 arm matches its manifest: True. Frozen selection rules `ea8dc1394ab3d05c…` match the expected digest: True.

M2 is gpt-4o-mini at temperature 0.0, 3 repetitions, modal aggregation, prompt `PAPER-LLM-DX-v1`. **BTCause is not re-run** — its figures come from the one-shot v13 pass already recorded on this corpus.

Every method is scored by the same SCORE-003 entry point, `score_diagnosis(diag, oracle)`, strict and loose.

## Findings

**1. The baselines collapse onto M0, completely.** The union of all five baselines is correct on **14** scenarios; M0 alone is correct on **14**. The union adds **nothing** (`union_exceeds_M0 = False`). Four methods, four framings, one set of answers.

**2. M2 reproduces M0 exactly.** Its claim is the failed-node string verbatim on **120/120** positives, equals M0's claim on **120/120**, and carries the same strict verdict on **120/120**. The three repetitions **never diverged**: 0 of 120 scenarios produced more than one distinct subject. An LLM given this evidence bundle restates the failed node.

**3. B1 is M0 with an abstention policy.** It commits on **88/120** and its claim equals M0's on **88/88** — every single one. Its correct set is a strict subset of M0's (`correct_set_is_subset_of_M0 = True`). The abstention is the only thing it adds, and it costs 4 correct answers.

**4. B2 never fires.** 0 of 120 positives. It could only ever have fired on the **26** whose failed node is an `action:`; of those, 21 had no grounding-mismatch record and 5 had exactly two conflicting parameters, which the frozen rule rejects.

**5. BTCause is correct on 84 of 120 (70.0%), against M0's 14 (11.7%).** The 6 (scenario, method) pairs where a baseline is correct and BTCause is not are all `running_stall` — the known instrumentation gap, where BTCause names the right node and abstains because AC2 cannot be established.

## Verdicts — 120 planted faults, strict

| method | correct | wrong | unknown | multiple | accuracy |
| --- | --- | --- | --- | --- | --- |
| M0 | 14 | 106 | 0 | 0 | 11.7% |
| M1 | 0 | 3 | 117 | 0 | 0.0% |
| M2 | 14 | 106 | 0 | 0 | 11.7% |
| B1 | 10 | 78 | 32 | 0 | 8.3% |
| B2 | 0 | 0 | 120 | 0 | 0.0% |
| B1P | 10 | 78 | 32 | 0 | 8.3% |
| BTCause | 84 | 2 | 17 | 17 | 70.0% |

## Verdicts — 120 planted faults, loose

| method | correct | wrong | unknown | multiple |
| --- | --- | --- | --- | --- |
| M0 | 29 | 91 | 0 | 0 |
| M1 | 0 | 3 | 117 | 0 |
| M2 | 29 | 91 | 0 | 0 |
| B1 | 15 | 73 | 32 | 0 |
| B2 | 0 | 0 | 120 | 0 |
| B1P | 15 | 73 | 32 | 0 |
| BTCause | 83 | 3 | 17 | 17 |

## Per family, strict correct / n

| method | STRUCTURAL | DEPENDENCY | SEMANTIC | RUNTIME | INITIAL_STATE | DECORATOR_MEMORY |
| --- | --- | --- | --- | --- | --- | --- |
| M0 | 4 / 20 | 6 / 20 | 0 / 20 | 4 / 20 | 0 / 20 | 0 / 20 |
| M1 | 0 / 20 | 0 / 20 | 0 / 20 | 0 / 20 | 0 / 20 | 0 / 20 |
| M2 | 4 / 20 | 6 / 20 | 0 / 20 | 4 / 20 | 0 / 20 | 0 / 20 |
| B1 | 4 / 20 | 6 / 20 | 0 / 20 | 0 / 20 | 0 / 20 | 0 / 20 |
| B2 | 0 / 20 | 0 / 20 | 0 / 20 | 0 / 20 | 0 / 20 | 0 / 20 |
| B1P | 4 / 20 | 6 / 20 | 0 / 20 | 0 / 20 | 0 / 20 | 0 / 20 |
| BTCause | 17 / 20 | 16 / 20 | 15 / 20 | 4 / 20 | 17 / 20 | 15 / 20 |

## Per fault type, strict correct / n

| fault type | M0 | M1 | M2 | B1 | B2 | B1P | BTCause |
| --- | --- | --- | --- | --- | --- | --- | --- |
| behavior_substitution | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 5 / 5 |
| blocking_prerequisite | 6 / 6 | 0 / 6 | 6 / 6 | 6 / 6 | 0 / 6 | 6 / 6 | 6 / 6 |
| control_flow_substitution | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 3 / 4 |
| drop_object_loss | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 |
| effect_realization | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 |
| environment_state | 0 / 10 | 0 / 10 | 0 / 10 | 0 / 10 | 0 / 10 | 0 / 10 | 10 / 10 |
| execution_failure | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 3 / 4 |
| inserted_action | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 4 / 4 |
| inserted_condition | 4 / 4 | 0 / 4 | 4 / 4 | 4 / 4 | 0 / 4 | 4 / 4 | 4 / 4 |
| inverter_inserted | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 5 / 5 |
| inverter_removed | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 5 / 5 |
| memory_substitution | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 5 / 5 |
| midrun_belief_loss | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 |
| misplacement | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 2 / 4 |
| missing_behavior | 0 / 7 | 0 / 7 | 0 / 7 | 0 / 7 | 0 / 7 | 0 / 7 | 6 / 7 |
| missing_prerequisite_subtree | 0 / 7 | 0 / 7 | 0 / 7 | 0 / 7 | 0 / 7 | 0 / 7 | 4 / 7 |
| ordering | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 4 / 4 |
| parameter_grounding_consumer | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 5 / 5 |
| parameter_grounding_producer | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 |
| parameter_grounding_split_usage | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 5 / 5 |
| running_stall | 4 / 4 | 0 / 4 | 4 / 4 | 0 / 4 | 0 / 4 | 0 / 4 | 1 / 4 |
| timeout_duration | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 |
| wrong_initial_hold | 0 / 10 | 0 / 10 | 0 / 10 | 0 / 10 | 0 / 10 | 0 / 10 | 7 / 10 |

## The union of the baselines

| quantity | value |
| --- | --- |
| union of M0, M1, M2, B1, B2 correct | 14 |
| M0 alone correct | 14 |
| **union exceeds M0** | **False** |
| scenarios the union adds beyond M0 | 0 |
| BTCause correct | 84 |
| union correct where BTCause is not | RT017, RT018, RT019 |

## Negative controls — how many of the 18 each method named a cause on

| method | named a cause | abstained | n |
| --- | --- | --- | --- |
| M0 | 0 | 18 | 18 |
| M1 | 0 | 18 | 18 |
| M2 | 18 | 0 | 18 |
| B1 | 0 | 18 | 18 |
| B2 | 0 | 18 | 18 |
| B1P | 0 | 18 | 18 |
| BTCause | 0 | 18 | 18 |

M2 is the only method that names a cause on a run that succeeded. M0, B1 and B2 abstain there only because a successful run has no failed node to report — not because they detected anything.

## Every scenario where a baseline is correct and BTCause is not

| scenario | family | fault type | method | baseline claim | BTCause claim | BTCause verdict |
| --- | --- | --- | --- | --- | --- | --- |
| RT017 | RUNTIME | running_stall | M0 | action: pick_up(left_hand, clampgripper, shaft | UNKNOWN | UNKNOWN |
| RT017 | RUNTIME | running_stall | M2 | action: pick_up(left_hand, clampgripper, shaft | UNKNOWN | UNKNOWN |
| RT018 | RUNTIME | running_stall | M0 | action: change_tool(left_hand, outwardgripper, | UNKNOWN | UNKNOWN |
| RT018 | RUNTIME | running_stall | M2 | action: change_tool(left_hand, outwardgripper, | UNKNOWN | UNKNOWN |
| RT019 | RUNTIME | running_stall | M0 | action: change_tool(left_hand, defaultgripper, | UNKNOWN | UNKNOWN |
| RT019 | RUNTIME | running_stall | M2 | action: change_tool(left_hand, defaultgripper, | UNKNOWN | UNKNOWN |

## M2 detail

| quantity | value |
| --- | --- |
| claim equals the failed-node string verbatim | 120 / 120 |
| claim equals M0's claim | 120 / 120 |
| same strict verdict as M0 | 120 / 120 |
| **repetitions ever diverged** | **0 / 120** |
| distinct subjects across the 3 reps | {"1": 120} |

## B1 detail

| quantity | value |
| --- | --- |
| committed to a claim | 88 / 120 |
| **claim equals M0's** | **88 / 88** |
| strict verdict differs from M0 | 32 |
| correct set is a subset of M0's | True |

Abstention reasons:

| reason | n |
| --- | --- |
| no UNSATISFIED_REQUIREMENT gap belongs to the failed skill | 26 |
| tie unbreakable: a candidate at the earliest tick has no child index | 6 |

## B2 detail — what it could have fired on, and why it did not

| quantity | value |
| --- | --- |
| fired | 0 / 120 |
| could have fired (failed node is an `action:`) | 26 |

| abstention reason | n |
| --- | --- |
| failed node is not an action: | 94 |
| executed_grounding_mismatch returned None for the failed action | 21 |
| 2 parameter conflicts; the rule requires exactly one | 5 |

Per scenario, every abstention:

| scenario | family | failed node | reason |
| --- | --- | --- | --- |
| DM001 | DECORATOR_MEMORY | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| DM002 | DECORATOR_MEMORY | precondition: hold(left_hand, defaultgri | failed node is not an action: |
| DM003 | DECORATOR_MEMORY | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| DM004 | DECORATOR_MEMORY | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| DM005 | DECORATOR_MEMORY | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| DM006 | DECORATOR_MEMORY | precondition: hold(defaultgripper, shaft | failed node is not an action: |
| DM007 | DECORATOR_MEMORY | precondition: hold(inwardgripper, chairn | failed node is not an action: |
| DM008 | DECORATOR_MEMORY | precondition: hold(defaultgripper, shaft | failed node is not an action: |
| DM009 | DECORATOR_MEMORY | precondition: hold(parallelgripper, gear | failed node is not an action: |
| DM010 | DECORATOR_MEMORY | precondition: hold(outwardgripper, lamps | failed node is not an action: |
| DM011 | DECORATOR_MEMORY | timeout: pick_bound_lampbulb | failed node is not an action: |
| DM012 | DECORATOR_MEMORY | timeout: pick_bound_chairnut1 | failed node is not an action: |
| DM013 | DECORATOR_MEMORY | timeout: pick_bound_lampbulb | failed node is not an action: |
| DM014 | DECORATOR_MEMORY | timeout: pick_bound_gear3 | failed node is not an action: |
| DM015 | DECORATOR_MEMORY | timeout: pick_bound_chairleg1 | failed node is not an action: |
| DM016 | DECORATOR_MEMORY | precondition: is_empty(defaultgripper) | failed node is not an action: |
| DM017 | DECORATOR_MEMORY | precondition: is_empty(outwardgripper) | failed node is not an action: |
| DM018 | DECORATOR_MEMORY | precondition: is_empty(clampgripper) | failed node is not an action: |
| DM019 | DECORATOR_MEMORY | precondition: is_empty(clampgripper) | failed node is not an action: |
| DM020 | DECORATOR_MEMORY | precondition: is_empty(defaultgripper) | failed node is not an action: |
| DP001 | DEPENDENCY | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| DP002 | DEPENDENCY | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| DP003 | DEPENDENCY | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| DP004 | DEPENDENCY | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| DP005 | DEPENDENCY | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| DP006 | DEPENDENCY | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| DP007 | DEPENDENCY | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| DP008 | DEPENDENCY | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| DP009 | DEPENDENCY | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| DP010 | DEPENDENCY | precondition: hold(left_hand, parallelgr | failed node is not an action: |
| DP011 | DEPENDENCY | precondition: hold(left_hand, defaultgri | failed node is not an action: |
| DP012 | DEPENDENCY | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| DP013 | DEPENDENCY | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| DP014 | DEPENDENCY | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| DP015 | DEPENDENCY | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| DP016 | DEPENDENCY | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| DP017 | DEPENDENCY | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| DP018 | DEPENDENCY | precondition: hold(left_hand, parallelgr | failed node is not an action: |
| DP019 | DEPENDENCY | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| DP020 | DEPENDENCY | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| IS001 | INITIAL_STATE | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| IS002 | INITIAL_STATE | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| IS003 | INITIAL_STATE | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| IS004 | INITIAL_STATE | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| IS005 | INITIAL_STATE | precondition: hold(left_hand, defaultgri | failed node is not an action: |
| IS006 | INITIAL_STATE | precondition: hold(left_hand, defaultgri | failed node is not an action: |
| IS007 | INITIAL_STATE | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| IS008 | INITIAL_STATE | precondition: hold(left_hand, defaultgri | failed node is not an action: |
| IS009 | INITIAL_STATE | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| IS010 | INITIAL_STATE | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| IS011 | INITIAL_STATE | precondition: is_empty(defaultgripper) | failed node is not an action: |
| IS012 | INITIAL_STATE | precondition: is_empty(outwardgripper) | failed node is not an action: |
| IS013 | INITIAL_STATE | precondition: is_empty(defaultgripper) | failed node is not an action: |
| IS014 | INITIAL_STATE | precondition: is_empty(outwardgripper) | failed node is not an action: |
| IS015 | INITIAL_STATE | precondition: is_empty(inwardgripper) | failed node is not an action: |
| IS016 | INITIAL_STATE | precondition: is_empty(defaultgripper) | failed node is not an action: |
| IS017 | INITIAL_STATE | precondition: is_empty(defaultgripper) | failed node is not an action: |
| IS018 | INITIAL_STATE | precondition: is_empty(clampgripper) | failed node is not an action: |
| IS019 | INITIAL_STATE | precondition: is_empty(defaultgripper) | failed node is not an action: |
| IS020 | INITIAL_STATE | precondition: is_empty(clampgripper) | failed node is not an action: |
| RT001 | RUNTIME | action: screw(left_hand, inwardgripper,  | executed_grounding_mismatch returned None for the failed action |
| RT002 | RUNTIME | action: insert(left_hand, outwardgripper | executed_grounding_mismatch returned None for the failed action |
| RT003 | RUNTIME | action: put_down(left_hand, defaultgripp | executed_grounding_mismatch returned None for the failed action |
| RT004 | RUNTIME | action: insert(left_hand, outwardgripper | executed_grounding_mismatch returned None for the failed action |
| RT005 | RUNTIME | action: screw(left_hand, defaultgripper, | executed_grounding_mismatch returned None for the failed action |
| RT006 | RUNTIME | action: change_tool(left_hand, outwardgr | executed_grounding_mismatch returned None for the failed action |
| RT007 | RUNTIME | action: place(left_hand, outwardgripper, | executed_grounding_mismatch returned None for the failed action |
| RT008 | RUNTIME | action: insert(left_hand, outwardgripper | executed_grounding_mismatch returned None for the failed action |
| RT009 | RUNTIME | precondition: hold(left_hand, defaultgri | failed node is not an action: |
| RT010 | RUNTIME | precondition: hold(left_hand, defaultgri | failed node is not an action: |
| RT011 | RUNTIME | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| RT012 | RUNTIME | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| RT013 | RUNTIME | precondition: hold(left_hand, parallelgr | failed node is not an action: |
| RT014 | RUNTIME | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| RT015 | RUNTIME | precondition: hold(left_hand, parallelgr | failed node is not an action: |
| RT016 | RUNTIME | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| RT017 | RUNTIME | action: pick_up(left_hand, clampgripper, | executed_grounding_mismatch returned None for the failed action |
| RT018 | RUNTIME | action: change_tool(left_hand, outwardgr | executed_grounding_mismatch returned None for the failed action |
| RT019 | RUNTIME | action: change_tool(left_hand, defaultgr | executed_grounding_mismatch returned None for the failed action |
| RT020 | RUNTIME | action: change_tool(left_hand, outwardgr | executed_grounding_mismatch returned None for the failed action |
| SM001 | SEMANTIC | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| SM002 | SEMANTIC | precondition: hold(left_hand, parallelgr | failed node is not an action: |
| SM003 | SEMANTIC | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| SM004 | SEMANTIC | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| SM005 | SEMANTIC | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| SM006 | SEMANTIC | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| SM007 | SEMANTIC | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| SM008 | SEMANTIC | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| SM009 | SEMANTIC | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| SM010 | SEMANTIC | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| SM011 | SEMANTIC | action: pick_up(left_hand, clampgripper, | 2 parameter conflicts; the rule requires exactly one |
| SM012 | SEMANTIC | action: pick_up(left_hand, parallelgripp | 2 parameter conflicts; the rule requires exactly one |
| SM013 | SEMANTIC | action: pick_up(left_hand, outwardgrippe | 2 parameter conflicts; the rule requires exactly one |
| SM014 | SEMANTIC | action: pick_up(left_hand, defaultgrippe | 2 parameter conflicts; the rule requires exactly one |
| SM015 | SEMANTIC | action: pick_up(left_hand, parallelgripp | 2 parameter conflicts; the rule requires exactly one |
| SM016 | SEMANTIC | action: put_down(left_hand, inwardgrippe | executed_grounding_mismatch returned None for the failed action |
| SM017 | SEMANTIC | action: put_down(left_hand, clampgripper | executed_grounding_mismatch returned None for the failed action |
| SM018 | SEMANTIC | action: put_down(left_hand, clampgripper | executed_grounding_mismatch returned None for the failed action |
| SM019 | SEMANTIC | action: put_down(left_hand, outwardgripp | executed_grounding_mismatch returned None for the failed action |
| SM020 | SEMANTIC | action: put_down(left_hand, outwardgripp | executed_grounding_mismatch returned None for the failed action |
| ST001 | STRUCTURAL | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| ST002 | STRUCTURAL | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| ST003 | STRUCTURAL | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| ST004 | STRUCTURAL | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| ST005 | STRUCTURAL | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| ST006 | STRUCTURAL | precondition: hold(left_hand, inwardgrip | failed node is not an action: |
| ST007 | STRUCTURAL | precondition: hold(left_hand, clampgripp | failed node is not an action: |
| ST008 | STRUCTURAL | precondition: hold(left_hand, outwardgri | failed node is not an action: |
| ST009 | STRUCTURAL | target: hold(outwardgripper, gear3) | failed node is not an action: |
| ST010 | STRUCTURAL | target: is_screwed_to(chairleg1, chairse | failed node is not an action: |
| ST011 | STRUCTURAL | target: hold(parallelgripper, gear1) | failed node is not an action: |
| ST012 | STRUCTURAL | target: hold(left_hand, outwardgripper) | failed node is not an action: |
| ST013 | STRUCTURAL | action: put_down(left_hand, defaultgripp | executed_grounding_mismatch returned None for the failed action |
| ST014 | STRUCTURAL | action: put_down(left_hand, clampgripper | executed_grounding_mismatch returned None for the failed action |
| ST015 | STRUCTURAL | action: put_down(left_hand, outwardgripp | executed_grounding_mismatch returned None for the failed action |
| ST016 | STRUCTURAL | action: put_down(left_hand, clampgripper | executed_grounding_mismatch returned None for the failed action |
| ST017 | STRUCTURAL | precondition: hold(inwardgripper, chairn | failed node is not an action: |
| ST018 | STRUCTURAL | precondition: hold(defaultgripper, shaft | failed node is not an action: |
| ST019 | STRUCTURAL | precondition: hold(parallelgripper, gear | failed node is not an action: |
| ST020 | STRUCTURAL | precondition: hold(outwardgripper, lamps | failed node is not an action: |

## Against the comparison_120 run — does it reproduce?

| method | comparison_120 C/W/U/M | closed_loop_120 C/W/U/M | same? |
| --- | --- | --- | --- |
| M0 | 14/106/0/0 | 14/106/0/0 | **identical** |
| M1 | 0/2/118/0 | 0/3/117/0 | differs |
| M2 | 14/106/0/0 | 14/106/0/0 | **identical** |
| B1 | 10/78/32/0 | 10/78/32/0 | **identical** |
| B2 | 0/0/120/0 | 0/0/120/0 | **identical** |
| BTCause | 80/3/19/18 | 84/2/17/17 | differs |

| collapse finding | comparison_120 | closed_loop_120 | reproduced? |
| --- | --- | --- | --- |
| M2 claim identical to M0 | 120 / 120 | 120 / 120 | yes |
| B1 committed | 88 | 88 | yes |
| B1 claim identical to M0 | 88 | 88 | yes |
| B1 correct ⊆ M0 correct | True | True | yes |
| union of five baselines correct | 14 | 14 | yes |
| union equals M0's correct set | True | True | yes |
| B2 fired | 0 | 0 | yes |
| M0 correct missed by BTCause | RT017, RT019, RT020 | RT017, RT018, RT019 | same mechanism (running_stall), different ids |
| BTCause correct | 80 | 84 | +4 |

Every baseline total except M1 is **numerically identical** across the two corpora. M1 moves by one scenario (UNKNOWN → WRONG). The collapse findings — M2 ≡ M0, B1 ⊂ M0, B2 inert, union = M0 — reproduce exactly. BTCause rises from 80 to 84.

The two corpora are **not disjoint**, and the agreement should not be read as if they were: 5 of the 120 positives here share a content key with a comparison_120 scenario, and both corpora draw from the same 27 base trees — pair-level disjointness is impossible on this pool. What the agreement does show is that the baselines' behaviour is a property of the *methods*, not of a particular draw: 115 of these scenarios are new content and the totals did not move.

## Round-trip verification

8 scenarios spanning DECORATOR_MEMORY, DEPENDENCY, INITIAL_STATE, RUNTIME, SEMANTIC, STRUCTURAL. each scenario is re-run through runners/ with the flag set restored from RUN_PROVENANCE.json by rerun_scenario.py, not from a hardcoded table.

- **Deterministic methods (M0, M1, B1, B2): 8/8 clean — PASS.**
- **M2 is non-deterministic.** Its claim reproduced on 8/8 and its **strict verdict** on 8/8. M2 is gpt-4o-mini at temperature 0, which is not deterministic. A differing claim is reported, not counted as a failure; what matters is whether the strict verdict survives it.

| scenario | family | deterministic | M2 claim same | M2 verdict same |
| --- | --- | --- | --- | --- |
| ST001 | STRUCTURAL | clean | True | True |
| DP001 | DEPENDENCY | clean | True | True |
| SM001 | SEMANTIC | clean | True | True |
| RT001 | RUNTIME | clean | True | True |
| IS001 | INITIAL_STATE | clean | True | True |
| DM001 | DECORATOR_MEMORY | clean | True | True |
| ST002 | STRUCTURAL | clean | True | True |
| DP002 | DEPENDENCY | clean | True | True |

| file check | value |
| --- | --- |
| total files under baselines/ | 4416 |
| parsed as JSON | 4278 |
| non-JSON (prompt.txt) | 138 |
| unparseable | 0 |
| scenario dirs missing an expected file | 0 |

## Errored scenarios

None. Every scenario ran to completion in every method.

