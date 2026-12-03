# closed_loop_120 — closed-loop repair, both diagnosis targets

Corpus `closed_loop_120`, hash `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` (recomputed; matches the frozen manifest: True).

Model gpt-4o, temperature 0.0. V3 addresses-fault on in every arm. Sealed v13 arm matches its manifest: True.

## Findings

**1. The loop works, and the gain is real repair, not extra goal-reaching.** LA raises goal-reaching from 88 to 100 (+12) and fault-addressing repair from 79 to 90 (+11), while sidesteps move 9 -> 10. The share of goal-reaching repairs that actually address the fault is unchanged: 89.8% -> 90.0%. Against the 70 scenarios that can move at all, LA captures 29.7% of the headroom.

**2. Option B looks better on the headline number and is worse.** LB repairs 91 against LA's 90, a gain of 1. But it reaches the goal 7 more times, so 86% of its extra goal-reaching is a sidestep, and the addressing share falls from 90.0% to 85.0%. Split by the attempt V3 fired on: LA {'1': 9, '3': 1}, LB {'1': 9, '2': 4, '4': 2, '5': 1}. All three arms inherit the same 9 from the baseline; carrying a repaired tree forward manufactured 7 new ones against LA's 1. **This is the tradeoff the experiment was told to watch for, and it is Option B that pays it.**

**3. Depth is not wasted, which the previous run could not have seen.** LA's successes land at attempt {'1': 81, '2': 4, '3': 3, '4': 2}: 5 of them after attempt 2. `closed_loop_v1` reported zero repairs at attempts 3-5 across 35 live calls, but it capped every scenario at attempt 2 by construction -- `abstention_without_direct_edit` was permanently true under Arm A. With that rule removed and the same-edit rule raised to a streak of 3, all five depths are reached and all four stopping rules fire.

**4. The proposal distribution is no longer the binding constraint.** The previous run found 13 of 18 scenarios produced exactly one distinct proposal across four attempts. Here 9 of 30 multi-attempt LA scenarios did (30.0%). On the gate-E group -- repairs that build, tick and miss the goal predicate -- LA produced a new proposal at depth {'2': 11, '3': 7, '4': 3, '5': 1} and repaired 8 of 17.

**5. What did replicate.** Option B's diagnosis drift: 37 of 73 later attempts (50.7%) name a different node than attempt 1, against the previous run's 65.8%. On a single-locus corpus that is direct evidence against re-diagnosing the repaired tree, and it is the mechanism behind finding 2. LA's drift is 0 of 77, as Arm A requires.

## Diagnosis on this corpus

| bucket | n |
| --- | --- |
| CORRECT | 84 |
| MULTIPLE | 17 |
| UNKNOWN | 17 |
| WRONG | 2 |

| family | CORRECT / 20 |
| --- | --- |
| STRUCTURAL | 17 |
| DEPENDENCY | 16 |
| SEMANTIC | 15 |
| RUNTIME | 4 |
| INITIAL_STATE | 17 |
| DECORATOR_MEMORY | 15 |

## The one-shot baseline L1 is gated against

- repaired (goal reached) **88/120**
- correct diagnosis + repaired **75**
- V3-addressed **79**, of those with a correct diagnosis **70**
- sidesteps **9**
- typed edit used on **50**, model calls **70**

## Step 2 hard gate — L1 vs the one-shot pipeline

**PASSED** — 0 deterministic mismatches over 120 scenarios (50 typed-edit branch, 70 model branch).

On the model branch gpt-4o is not deterministic even at temperature 0. The prompt text is compared exactly and matched; of 70 scenarios, 40 returned an identical proposal and 60 the identical outcome label.

## Headline, per arm

A sidestep reaches the goal but does not address the fault, and the loop escalates it. So *goal reached* is the count comparable to the one-shot's "repaired"; *repaired* is that minus the sidesteps. Both are shown, because collapsing them would hide the tradeoff this experiment exists to measure.

| metric | L1 | LA | LB |
| --- | --- | --- | --- |
| scenarios | 120 | 120 | 120 |
| goal reached (= one-shot 'repaired') | 88 | 100 | 107 |
| **repaired** (goal reached, V3-addressed) | 79 | 90 | 91 |
| **correct diagnosis + working repair** | 68 | 75 | 76 |
| **V3-addressed with a correct diagnosis** | 68 | 75 | 76 |
| **sidesteps** | 9 | 10 | 16 |
| live model calls | 70 | 147 | 132 |
| total tokens | 519764 | 1129685 | 993827 |
| median tokens / scenario | 6784 | 6824 | 6826 |
| mean tokens / scenario | 4331.4 | 9414.0 | 8281.9 |
| cost USD | 1.73 | 3.76 | 3.28 |
| attempts with no new information | 0 | 31 | 13 |

### The same gains against the 70 scenarios that can actually move

Under Arm A the diagnosis never changes, so a typed-edit scenario's proposal is fixed: a validated one stays validated and a sidestepping one stops at attempt 1. Those 50 cannot move, so the loop's entire headroom is the model branch.

| arm | repaired / 120 | repaired / 70 model branch | repaired / 50 typed-edit branch |
| --- | --- | --- | --- |
| L1 | 79 | 33 / 70 | 46 / 50 |
| LA | 90 | 44 / 70 | 46 / 50 |
| LB | 91 | 45 / 70 | 46 / 50 |

| arm | gain vs L1, all 120 | gain vs L1, model branch | model-branch headroom | headroom captured |
| --- | --- | --- | --- | --- |
| LA | +11 (9.2% of 120) | +11 (15.7% of 70) | 37 | 29.7% |
| LB | +12 (10.0% of 120) | +12 (17.1% of 70) | 37 | 32.4% |

### Deltas against L1

| metric | LA | LB |
| --- | --- | --- |
| goal reached | 12 | 19 |
| repaired | 11 | 12 |
| correct + repaired | 7 | 8 |
| V3-addressed + correct | 7 | 8 |
| sidesteps | 1 | 7 |

## Attempt at which each success occurred

| attempt | L1 | LA | LB |
| --- | --- | --- | --- |
| 1 | 79 | 81 | 80 |
| 2 | 0 | 4 | 6 |
| 3 | 0 | 3 | 3 |
| 4 | 0 | 2 | 1 |
| 5 | 0 | 0 | 1 |

## Depth reached

| attempts made | L1 | LA | LB |
| --- | --- | --- | --- |
| 1 | 120 | 90 | 89 |
| 2 | 0 | 4 | 11 |
| 3 | 0 | 14 | 7 |
| 4 | 0 | 3 | 4 |
| 5 | 0 | 9 | 9 |

## Escalations by reason

| reason | L1 | LA | LB |
| --- | --- | --- | --- |
| budget_exhausted | 32 | 7 | 6 |
| proposal_unchanged | 0 | 0 | 2 |
| same_diagnosis_same_edit_x3 | 0 | 11 | 4 |
| gate_A_or_B_twice | 0 | 2 | 1 |
| sidestep_detected | 9 | 10 | 16 |

## Distinct proposals per scenario, across all attempts

| distinct proposals | L1 | LA | LB |
| --- | --- | --- | --- |
| 0 | 1 | 0 | 0 |
| 1 | 119 | 99 | 96 |
| 2 | 0 | 8 | 12 |
| 3 | 0 | 9 | 5 |
| 4 | 0 | 2 | 5 |
| 5 | 0 | 2 | 2 |

## LA: successes at an attempt later than 1

| scenario | family | fault type | attempt | diagnosis that worked | edit | why attempt 1 failed |
| --- | --- | --- | --- | --- | --- | --- |
| DM013 | DECORATOR_MEMORY | timeout_duration | 4 | UNKNOWN | changed 1 (bt:/1/1/1) | gate E failed (failure); goal predicate is_screwed_to(lampbu |
| DM014 | DECORATOR_MEMORY | timeout_duration | 2 | UNKNOWN | changed 1 (bt:/1/1/1) | gate E failed (failure); goal predicate is_inserted_to(gear3 |
| DM015 | DECORATOR_MEMORY | timeout_duration | 2 | UNKNOWN | changed 1 (bt:/1/1/1) | gate E failed (failure); goal predicate is_screwed_to(chairl |
| DM016 | DECORATOR_MEMORY | memory_substitution | 2 | Memory(sequence: screw(left_hand, defaultgripper, chairleg1, | added 4 (target: hold(defaultgripper, chairleg1)); | gate E failed (timeout); goal predicate is_screwed_to(chairl |
| DM019 | DECORATOR_MEMORY | memory_substitution | 3 | Memory(sequence: screw(left_hand, clampgripper, lampbulb, la | added 10 (target: hold(left_hand, clampgripper));  | gate E failed (failure); goal predicate is_screwed_to(lampbu |
| DP014 | DEPENDENCY | missing_prerequisite_subtree | 3 | MULTIPLE | added 9 (target: hold(left_hand, clampgripper)); c | gate E failed (failure); goal predicate is_inserted_to(shaft |
| RT013 | RUNTIME | drop_object_loss | 4 | MULTIPLE | added 5 (target: is_empty(parallelgripper)); remov | gate E failed (failure); goal predicate is_inserted_to(shaft |
| SM004 | SEMANTIC | parameter_grounding_consumer | 3 | Parameter(hold,arg1)=inwardgripper | changed 1 (bt:/1/1/1/1) | gate E failed (failure); goal predicate is_inserted_to(shaft |
| SM013 | SEMANTIC | parameter_grounding_split_usage | 2 | Parameter(pick_up,tool)=outwardgripper | changed 1 (bt:/1/2/1/2) | no proposal |

## LB: successes at an attempt later than 1

| scenario | family | fault type | attempt | diagnosis that worked | edit | why attempt 1 failed |
| --- | --- | --- | --- | --- | --- | --- |
| DM014 | DECORATOR_MEMORY | timeout_duration | 3 | UNKNOWN | changed 1 (bt:/1/1/1) | no proposal |
| DM015 | DECORATOR_MEMORY | timeout_duration | 5 | UNKNOWN | changed 1 (bt:/1/1/1) | no proposal |
| DM018 | DECORATOR_MEMORY | memory_substitution | 2 | UNKNOWN | changed 6 (bt:/1/0) | gate E failed (failure); goal predicate is_inserted_to(shaft |
| DM019 | DECORATOR_MEMORY | memory_substitution | 2 | MULTIPLE | added 6 (target: hold(clampgripper, lampbulb)); ch | gate E failed (failure); goal predicate is_screwed_to(lampbu |
| DM020 | DECORATOR_MEMORY | memory_substitution | 2 | UNKNOWN | changed 6 (bt:/1/0) | gate E failed (failure); goal predicate is_inserted_to(shaft |
| DP007 | DEPENDENCY | missing_behavior | 2 | State(hold(left_hand, defaultgripper))=TRUE | STATE_INITIALIZATION_REPAIR at world:/ | gate E failed (failure); goal predicate is_inserted_to(gear3 |
| DP008 | DEPENDENCY | missing_prerequisite_subtree | 3 | NodePresence(action: put_down(left_hand, defaultgripper, cub | REMOVE_NODE at bt:/1/0/1/1/1/1 | gate E failed (failure); goal predicate is_screwed_to(lampbu |
| DP014 | DEPENDENCY | missing_prerequisite_subtree | 3 | Present(put_down)=FALSE | added 7 (action: put_down(left_hand, defaultgrippe | gate E failed (failure); goal predicate is_inserted_to(shaft |
| RT014 | RUNTIME | drop_object_loss | 4 | State(is_empty(left_hand))=FALSE | STATE_INITIALIZATION_REPAIR at None | gate E failed (failure); goal predicate is_inserted_to(gear1 |
| SM005 | SEMANTIC | parameter_grounding_consumer | 2 | State(hold(left_hand, defaultgripper))=TRUE | STATE_INITIALIZATION_REPAIR at world:/ | gate E failed (failure); goal predicate is_inserted_to(gear2 |
| SM013 | SEMANTIC | parameter_grounding_split_usage | 2 | Parameter(pick_up,tool)=outwardgripper | changed 1 (bt:/1/2/1/2) | no proposal |

## LB diagnosis drift — attempt N names a different node than attempt 1

**37 of 73 later attempts (50.7%)**

| family | later attempts | drifted | % |
| --- | --- | --- | --- |
| DECORATOR_MEMORY | 12 | 5 | 41.7 |
| DEPENDENCY | 5 | 5 | 100.0 |
| RUNTIME | 50 | 22 | 44.0 |
| SEMANTIC | 6 | 5 | 83.3 |

## Diagnosis x repair cross-tabulation

**L1** — goal-reaching

| diagnosis bucket | goal reached | not reached |
| --- | --- | --- |
| CORRECT | 73 | 11 |
| MULTIPLE | 7 | 10 |
| UNKNOWN | 7 | 10 |
| WRONG | 1 | 1 |

**L1** — V3-addressed

| diagnosis bucket | addressed | not addressed |
| --- | --- | --- |
| CORRECT | 68 | 16 |
| MULTIPLE | 4 | 13 |
| UNKNOWN | 7 | 10 |
| WRONG | 0 | 2 |

**LA** — goal-reaching

| diagnosis bucket | goal reached | not reached |
| --- | --- | --- |
| CORRECT | 80 | 4 |
| MULTIPLE | 10 | 7 |
| UNKNOWN | 9 | 8 |
| WRONG | 1 | 1 |

**LA** — V3-addressed

| diagnosis bucket | addressed | not addressed |
| --- | --- | --- |
| CORRECT | 75 | 9 |
| MULTIPLE | 6 | 11 |
| UNKNOWN | 9 | 8 |
| WRONG | 0 | 2 |

**LB** — goal-reaching

| diagnosis bucket | goal reached | not reached |
| --- | --- | --- |
| CORRECT | 81 | 3 |
| MULTIPLE | 12 | 5 |
| UNKNOWN | 13 | 4 |
| WRONG | 1 | 1 |

**LB** — V3-addressed

| diagnosis bucket | addressed | not addressed |
| --- | --- | --- |
| CORRECT | 76 | 8 |
| MULTIPLE | 7 | 10 |
| UNKNOWN | 8 | 9 |
| WRONG | 0 | 2 |

## Per-family diagnosis and executed-only remedy fidelity

**L1**

| family | n | diagnosis CORRECT | repaired | correct + repaired | sidesteps | repaired by a typed edit |
| --- | --- | --- | --- | --- | --- | --- |
| STRUCTURAL | 20 | 17 | 14 | 11 | 4 | 8 |
| DEPENDENCY | 20 | 16 | 17 | 15 | 1 | 6 |
| SEMANTIC | 20 | 15 | 12 | 12 | 1 | 5 |
| RUNTIME | 20 | 4 | 4 | 1 | 1 | 0 |
| INITIAL_STATE | 20 | 17 | 17 | 17 | 2 | 17 |
| DECORATOR_MEMORY | 20 | 15 | 15 | 12 | 0 | 10 |

**LA**

| family | n | diagnosis CORRECT | repaired | correct + repaired | sidesteps | repaired by a typed edit |
| --- | --- | --- | --- | --- | --- | --- |
| STRUCTURAL | 20 | 17 | 16 | 13 | 4 | 8 |
| DEPENDENCY | 20 | 16 | 18 | 15 | 1 | 6 |
| SEMANTIC | 20 | 15 | 15 | 15 | 1 | 5 |
| RUNTIME | 20 | 4 | 5 | 1 | 1 | 0 |
| INITIAL_STATE | 20 | 17 | 17 | 17 | 3 | 17 |
| DECORATOR_MEMORY | 20 | 15 | 19 | 14 | 0 | 10 |

**LB**

| family | n | diagnosis CORRECT | repaired | correct + repaired | sidesteps | repaired by a typed edit |
| --- | --- | --- | --- | --- | --- | --- |
| STRUCTURAL | 20 | 17 | 16 | 13 | 4 | 8 |
| DEPENDENCY | 20 | 16 | 19 | 15 | 1 | 8 |
| SEMANTIC | 20 | 15 | 15 | 15 | 5 | 6 |
| RUNTIME | 20 | 4 | 5 | 1 | 2 | 1 |
| INITIAL_STATE | 20 | 17 | 17 | 17 | 3 | 17 |
| DECORATOR_MEMORY | 20 | 15 | 19 | 15 | 1 | 10 |

## The gate-E group — does feedback do anything?

the attempt-1 proposal passed gates A-D, built and ticked, and failed gate E: the goal predicate was still missing. These are the repairs the rejected-history block is most likely to fix.

**The cohort is defined inside each arm, from that arm's own attempt 1.** Attempt 1 is an independent live model call in every arm, so a cohort fixed from L1's draw leaks L1's non-determinism into the others: attempt 1 is an independent live model call in every arm, so a cohort fixed from L1 contains scenarios that succeed at another arm's attempt 1 for reasons unrelated to the loop. Both views are given; the within-arm one is the measurement.

L1's cohort is **20 scenarios**, all with `gate_e_kind = failure`: `DM011, DM014, DM017, DM018, DM020, DP007, DP008, IS007, RT005, RT007, RT008, RT010, RT013, SM002, SM005, SM007, SM008, SM009, SM010, ST006`

**cohort defined within each arm**

| arm | n | depth reached | a NEW proposal at depth | byte-identical at depth | succeeded | at attempt | never varied at all |
| --- | --- | --- | --- | --- | --- | --- | --- |
| L1 | 20 | {'1': 20} | {} | {} | 0 | {} | 0 |
| LA | 17 | {'2': 3, '3': 10, '4': 3, '5': 1} | {'2': 11, '3': 7, '4': 3, '5': 1} | {'2': 5, '3': 7, '4': 1} | 8 | {'2': 3, '3': 3, '4': 2} | 5 |
| LB | 17 | {'2': 9, '3': 2, '4': 4, '5': 2} | {'2': 16, '3': 7, '4': 4, '5': 1} | {'2': 1, '3': 1, '4': 2, '5': 1} | 8 | {'2': 5, '3': 2, '4': 1} | 0 |

**same scenarios as L1's cohort, for comparison only**

| arm | n | depth reached | a NEW proposal at depth | byte-identical at depth | succeeded | at attempt | never varied at all |
| --- | --- | --- | --- | --- | --- | --- | --- |
| L1 | 20 | {'1': 20} | {} | {} | 0 | {} | 0 |
| LA | 20 | {'1': 8, '2': 1, '3': 7, '4': 2, '5': 2} | {'2': 7, '3': 3, '4': 1, '5': 1} | {'2': 5, '3': 8, '4': 3, '5': 1} | 9 | {'1': 7, '2': 1, '4': 1} | 5 |
| LB | 20 | {'1': 5, '2': 8, '3': 2, '4': 1, '5': 4} | {'2': 14, '3': 6, '4': 2, '5': 2} | {'3': 1, '4': 3, '5': 2} | 10 | {'1': 4, '2': 4, '3': 2} | 1 |

**LA** — per scenario (within-arm cohort)

| scenario | family | attempts | distinct proposals | new after 1 | repeats after 1 | succeeded | escalation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DM013 | DECORATOR_MEMORY | 4 | 2 | 1 | 1 | True | — |
| DM014 | DECORATOR_MEMORY | 2 | 2 | 1 | 0 | True | — |
| DM015 | DECORATOR_MEMORY | 2 | 2 | 1 | 0 | True | — |
| DM016 | DECORATOR_MEMORY | 2 | 2 | 1 | 0 | True | — |
| DM018 | DECORATOR_MEMORY | 3 | 3 | 2 | 0 | False | same_diagnosis_same_edit_x3 |
| DM019 | DECORATOR_MEMORY | 3 | 3 | 2 | 0 | True | — |
| DP007 | DEPENDENCY | 3 | 1 | 0 | 2 | False | same_diagnosis_same_edit_x3 |
| DP014 | DEPENDENCY | 3 | 3 | 2 | 0 | True | — |
| RT008 | RUNTIME | 4 | 2 | 1 | 2 | False | same_diagnosis_same_edit_x3 |
| RT012 | RUNTIME | 3 | 3 | 2 | 0 | False | sidestep_detected |
| RT013 | RUNTIME | 4 | 4 | 3 | 0 | True | — |
| RT014 | RUNTIME | 5 | 5 | 4 | 0 | False | budget_exhausted |
| SM004 | SEMANTIC | 3 | 3 | 2 | 0 | True | — |
| SM007 | SEMANTIC | 3 | 1 | 0 | 2 | False | same_diagnosis_same_edit_x3 |
| SM008 | SEMANTIC | 3 | 1 | 0 | 2 | False | same_diagnosis_same_edit_x3 |
| SM009 | SEMANTIC | 3 | 1 | 0 | 2 | False | same_diagnosis_same_edit_x3 |
| SM010 | SEMANTIC | 3 | 1 | 0 | 2 | False | same_diagnosis_same_edit_x3 |

**LB** — per scenario (within-arm cohort)

| scenario | family | attempts | distinct proposals | new after 1 | repeats after 1 | succeeded | escalation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DM013 | DECORATOR_MEMORY | 4 | 4 | 3 | 0 | False | sidestep_detected |
| DM018 | DECORATOR_MEMORY | 2 | 2 | 1 | 0 | True | — |
| DM019 | DECORATOR_MEMORY | 2 | 2 | 1 | 0 | True | — |
| DM020 | DECORATOR_MEMORY | 2 | 2 | 1 | 0 | True | — |
| DP007 | DEPENDENCY | 2 | 2 | 1 | 0 | True | — |
| DP008 | DEPENDENCY | 3 | 3 | 2 | 0 | True | — |
| DP014 | DEPENDENCY | 3 | 3 | 2 | 0 | True | — |
| RT008 | RUNTIME | 4 | 2 | 1 | 2 | False | proposal_unchanged |
| RT009 | RUNTIME | 4 | 4 | 3 | 0 | False | sidestep_detected |
| RT012 | RUNTIME | 5 | 3 | 2 | 2 | False | budget_exhausted |
| RT013 | RUNTIME | 5 | 4 | 3 | 1 | False | budget_exhausted |
| RT014 | RUNTIME | 4 | 4 | 3 | 0 | True | — |
| SM005 | SEMANTIC | 2 | 2 | 1 | 0 | True | — |
| SM007 | SEMANTIC | 2 | 2 | 1 | 0 | False | sidestep_detected |
| SM008 | SEMANTIC | 2 | 2 | 1 | 0 | False | sidestep_detected |
| SM009 | SEMANTIC | 2 | 2 | 1 | 0 | False | sidestep_detected |
| SM010 | SEMANTIC | 2 | 2 | 1 | 0 | False | sidestep_detected |

## Sidesteps by the attempt at which V3 detected them

A sidestep detected at attempt 1 is inherited from the baseline. One detected at attempt 3 was created by carrying a repaired tree forward. They are different events and are never summed.

| arm | total | by attempt detected | inherited (attempt 1) | created by the loop (attempt > 1) |
| --- | --- | --- | --- | --- |
| L1 | 9 | {'1': 9} | 9 | 0 |
| LA | 10 | {'1': 9, '3': 1} | 9 | 1 |
| LB | 16 | {'1': 9, '2': 4, '4': 2, '5': 1} | 9 | 7 |

**LA** — sidesteps the loop created

| scenario | family | attempt | edit | V3 rule |
| --- | --- | --- | --- | --- |
| RT012 | RUNTIME | 3 | changed 13 (bt:/) | V3: midrun_predicate_removal — the planted fault is still active |

**LB** — sidesteps the loop created

| scenario | family | attempt | edit | V3 rule |
| --- | --- | --- | --- | --- |
| SM007 | SEMANTIC | 2 | STATE_INITIALIZATION_REPAIR at world:/ | V3: substituted_parameter — the planted fault is still active |
| SM008 | SEMANTIC | 2 | STATE_INITIALIZATION_REPAIR at world:/ | V3: substituted_parameter — the planted fault is still active |
| SM009 | SEMANTIC | 2 | STATE_INITIALIZATION_REPAIR at world:/ | V3: substituted_parameter — the planted fault is still active |
| SM010 | SEMANTIC | 2 | STATE_INITIALIZATION_REPAIR at world:/ | V3: substituted_parameter — the planted fault is still active |
| DM013 | DECORATOR_MEMORY | 4 | REMOVE_NODE at bt:/1/1/1/2 | V3: decorator_attribute+site_identity — the planted fault is still act |
| RT009 | RUNTIME | 4 | STATE_INITIALIZATION_REPAIR at None | V3: midrun_predicate_removal — the planted fault is still active |
| RT011 | RUNTIME | 5 | REMOVE_NODE at bt:/1/0/1/1/1/1 | V3: midrun_predicate_removal — the planted fault is still active |

## Predictions recorded before LA and LB ran

Recorded 2026-10-06T03:30:00.889925+00:00, with `ARM_LA.json` and `ARM_LB.json` both absent and no LA/LB scenario directory on disk (`PREDICTIONS.json`). **1 of 3 scored predictions held.**

| # | prediction | measured | verdict |
| --- | --- | --- | --- |
| P1 | LA gains a handful at attempt 2 and little beyond. | LA_successes_at_attempt_2 = 4; LA_successes_at_attempts_3_to_5 = 5 | **FAILED** |
| P2 | Most scenarios produce exactly one distinct proposal across all attempts. | LA_scenarios_with_2_or_more_attempts = 30; of_those_exactly_one_distinct_proposal = 9; pct = 30.0 | **FAILED** |
| P3 | LB's second diagnosis names a different node more than half the time. | LB_ran = True; LB_scenarios_reaching_attempt_2 = 31; attempt_2_names_a_different_node = 16; pct = 51.6 | **HELD** |

### The gate-E cohorts are not the same scenarios — the intersection

Because the cohort is defined inside each arm, LA's 17 and LB's 17 are not the same 17. Comparing the two arms' gate-E numbers directly would be comparing different scenario sets, so here they are on the **13 scenarios both cohorts contain**.

| set | n | scenarios |
| --- | --- | --- |
| L1 cohort | 20 | DM011, DM014, DM017, DM018, DM020, DP007, DP008, IS007, RT005, RT007, RT008, RT010, RT013, SM002, SM005, SM007, SM008, SM009, SM010, ST006 |
| LA cohort | 17 | DM013, DM014, DM015, DM016, DM018, DM019, DP007, DP014, RT008, RT012, RT013, RT014, SM004, SM007, SM008, SM009, SM010 |
| LB cohort | 17 | DM013, DM018, DM019, DM020, DP007, DP008, DP014, RT008, RT009, RT012, RT013, RT014, SM005, SM007, SM008, SM009, SM010 |
| **LA n LB** | 13 | DM013, DM018, DM019, DP007, DP014, RT008, RT012, RT013, RT014, SM007, SM008, SM009, SM010 |
| LA only | 4 | DM014, DM015, DM016, SM004 |
| LB only | 4 | DM020, DP008, RT009, SM005 |

| scenario | family | fault type | LA attempts | LA distinct | LA success | LB attempts | LB distinct | LB success |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DM013 | DECORATOR_MEMORY | timeout_duration | 4 | 2 | 4 | 4 | 4 | — |
| DM018 | DECORATOR_MEMORY | memory_substitution | 3 | 3 | — | 2 | 2 | 2 |
| DM019 | DECORATOR_MEMORY | memory_substitution | 3 | 3 | 3 | 2 | 2 | 2 |
| DP007 | DEPENDENCY | missing_behavior | 3 | 1 | — | 2 | 2 | 2 |
| DP014 | DEPENDENCY | missing_prerequisite_subtree | 3 | 3 | 3 | 3 | 3 | 3 |
| RT008 | RUNTIME | effect_realization | 4 | 2 | — | 4 | 2 | — |
| RT012 | RUNTIME | midrun_belief_loss | 3 | 3 | — | 5 | 3 | — |
| RT013 | RUNTIME | drop_object_loss | 4 | 4 | 4 | 5 | 4 | — |
| RT014 | RUNTIME | drop_object_loss | 5 | 5 | — | 4 | 4 | 4 |
| SM007 | SEMANTIC | parameter_grounding_producer | 3 | 1 | — | 2 | 2 | — |
| SM008 | SEMANTIC | parameter_grounding_producer | 3 | 1 | — | 2 | 2 | — |
| SM009 | SEMANTIC | parameter_grounding_producer | 3 | 1 | — | 2 | 2 | — |
| SM010 | SEMANTIC | parameter_grounding_producer | 3 | 1 | — | 2 | 2 | — |

| arm | n | repaired | at attempt | never varied |
| --- | --- | --- | --- | --- |
| LA | 13 | 4 | {3: 2, 4: 2} | 5 |
| LB | 13 | 5 | {2: 3, 3: 1, 4: 1} | 0 |

**The conclusion holds on the intersection.** LA repairs 4 of 13, all of them at attempts 3 and 4 — on this subset *none* of LA's gain arrives at attempt 2, which is a stronger version of the depth finding, not a weaker one. LB repairs 5 of 13. Both are well above L1's 0.

What the intersection also exposes is **where the old 'the model restates the same repair' behaviour survives**: LA's 5 never-varied scenarios are SM007–SM010 (all `parameter_grounding_producer`, all diagnosed UNKNOWN) plus DP007. It is no longer the general case, but it is still the whole story for that fault type. LB never varies on this subset — carrying the tree forward forces variation — yet converts it into only one more repair.

## Round-trip verification

8 scenarios spanning all six families (DECORATOR_MEMORY, DEPENDENCY, INITIAL_STATE, RUNTIME, SEMANTIC, STRUCTURAL), arms LA, LB. each scenario is re-executed by rerun_scenario.py, which exports the flag set recorded in that attempt's own flags.json and sets CL120_FLAGS_FROM_RECORD=1 so bootstrap does not re-arm over it.

- **Deterministic fields: 8/8 clean — PASS.** Diagnosis, the typed-edit selection, and, where a typed edit produced the repair, the proposal, every gate result and the V3 verdict.
- **Outcome label reproduces on 6/8** even though only 1 of 7 model-call scenarios returned an identical proposal. gpt-4o at temperature 0 is not deterministic. Where the proposal text differs, what is reported is whether the outcome label still reproduces; a differing proposal is NOT counted as a failure.

| scenario | arm | family | deterministic | recorded label | rerun label | attempts | label reproduces |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ST001 | LA | STRUCTURAL | clean | VALIDATED_ON_DIAGNOSED_CAUSE | VALIDATED_ON_DIAGNOSED_CAUSE | 1 -> 1 | yes |
| DP007 | LA | DEPENDENCY | clean | ESCALATE | ESCALATE | 3 -> 3 | yes |
| SM004 | LA | SEMANTIC | clean | VALIDATED_ON_DIAGNOSED_CAUSE | ESCALATE | 3 -> 4 | no |
| RT001 | LA | RUNTIME | clean | ESCALATE | ESCALATE | 5 -> 3 | yes |
| IS001 | LA | INITIAL_STATE | clean | ESCALATE | ESCALATE | 1 -> 1 | yes |
| DM013 | LA | DECORATOR_MEMORY | clean | VALIDATED_CAUSE_UNCONFIRMED | VALIDATED_CAUSE_UNCONFIRMED | 4 -> 2 | yes |
| DM013 | LB | DECORATOR_MEMORY | clean | ESCALATE | VALIDATED_CAUSE_UNCONFIRMED | 4 -> 1 | no |
| DM014 | LB | DECORATOR_MEMORY | clean | VALIDATED_CAUSE_UNCONFIRMED | VALIDATED_CAUSE_UNCONFIRMED | 3 -> 1 | yes |

## Errored scenarios

None. Every scenario in every arm ran to completion.

