# Deterministic-only repair, simulator in the loop — no LLM anywhere

Corpus `closed_loop_120`, hash `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` (recomputed; matches the frozen manifest: True). Sealed v13 arm matches its manifest: True.

> **closed_loop_120 was already opened by the closed-loop experiment. This is a MEASUREMENT RE-RUN, not a held-out evaluation, and no figure here should be read as one.**

The model path is disabled by monkeypatching 5 entry points to raise `ModelCallAttempted` — `run_r4_r5._invoke_with_retry, run_r4_r5._ensure_key, run_rq4_kios_abcd._invoke_rq4, repair_loop120.llm_propose, openai.OpenAI` — so a silent fallback is impossible. **Model calls attempted: {'D1': 0, 'DA': 0, 'DB': 0}.**

## Headline

| measure | D1 | DA | DB |
| --- | --- | --- | --- |
| scenarios (positives) | 120 | 120 | 120 |
| **scenarios with an applicable edit** | 50 | 50 | 50 |
| goal reached | 50 | 50 | 50 |
| **V3-addressed** | 46 | 46 | 46 |
| correct diagnosis + repaired | 46 | 46 | 46 |
| sidesteps | 4 | 4 | 4 |
| model calls | 0 | 0 | 0 |

**All three arms are identical on every outcome measure.** Where a typed edit applies it reaches the goal every time — 50 of 50, no gate or replay failure. The only failures among applied edits are 4 sidesteps.

| arm | depth reached | escalations |
| --- | --- | --- |
| D1 | {"1": 120} | {"budget_exhausted": 70, "sidestep_detected": 4} |
| DA | {"1": 50, "5": 70} | {"budget_exhausted": 70, "sidestep_detected": 4} |
| DB | {"1": 50, "5": 70} | {"budget_exhausted": 70, "sidestep_detected": 4} |

## Scenarios without an applicable edit, by blocking reason

| reason | STRUCTURAL | DEPENDENCY | SEMANTIC | RUNTIME | INITIAL_STATE | DECORATOR_MEMORY | total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| kind_has_no_applier | 3 | 14 | 5 | 16 | 0 | 5 | **43** |
| selection_declined_possible_role | 4 | 0 | 10 | 0 | 3 | 0 | **17** |
| value_underdetermined | 0 | 0 | 0 | 0 | 0 | 5 | **5** |
| payload_incomplete | 0 | 0 | 0 | 4 | 0 | 0 | **4** |
| no_candidate_carries_intervention | 1 | 0 | 0 | 0 | 0 | 0 | **1** |

By fault type:

| fault type | blocked | reasons |
| --- | --- | --- |
| missing_behavior | 7 | {"kind_has_no_applier": 7} |
| missing_prerequisite_subtree | 7 | {"kind_has_no_applier": 7} |
| memory_substitution | 5 | {"kind_has_no_applier": 5} |
| parameter_grounding_consumer | 5 | {"selection_declined_possible_role": 5} |
| parameter_grounding_producer | 5 | {"kind_has_no_applier": 5} |
| parameter_grounding_split_usage | 5 | {"selection_declined_possible_role": 5} |
| timeout_duration | 5 | {"value_underdetermined": 5} |
| control_flow_substitution | 4 | {"no_candidate_carries_intervention": 1, "kind_has_no_applier": 3} |
| drop_object_loss | 4 | {"payload_incomplete": 4} |
| effect_realization | 4 | {"kind_has_no_applier": 4} |
| execution_failure | 4 | {"kind_has_no_applier": 4} |
| midrun_belief_loss | 4 | {"kind_has_no_applier": 4} |
| misplacement | 4 | {"selection_declined_possible_role": 4} |
| running_stall | 4 | {"kind_has_no_applier": 4} |
| wrong_initial_hold | 3 | {"selection_declined_possible_role": 3} |

## The actionable list — which appliers would unlock what

| missing kind | scenarios it alone blocks |
| --- | --- |
| REACHABILITY_REPAIR | 24 |
| REBIND_PARAMETER | 12 |
| REMOVE_EXECUTION_FAULT | 12 |
| SET_SEQUENCE_MEMORY | 9 |
| REMOVE_EFFECT_FAULT | 4 |

Candidate instances carrying a kind with no reachable applier:

| kind | candidate instances |
| --- | --- |
| REACHABILITY_REPAIR | 24 |
| REBIND_PARAMETER | 22 |
| STATE_INITIALIZATION_REPAIR | 22 |
| REMOVE_EXECUTION_FAULT | 17 |
| SET_SEQUENCE_MEMORY | 14 |
| REPLACE_CONTROL_NODE | 6 |
| REMOVE_EFFECT_FAULT | 4 |
| MAINTAIN_STATE_OVER_INTERVAL | 4 |

## Which 'wrong' edit kinds nonetheless repair

Of the 50 applied edits, 15 match the ground-truth remedy exactly and 35 differ in kind. Those 35 fall into only **5 distinct pairs**:

| applied kind | planted kind | n | % of differing | all reached goal | V3-addressed | sidestep |
| --- | --- | --- | --- | --- | --- | --- |
| STATE_INITIALIZATION_REPAIR | SET_INITIAL_STATE | 17 | 48.6% | True | 17 | 0 |
| UNWRAP_INVERTER | REMOVE_DECORATOR | 5 | 14.3% | True | 5 | 0 |
| WRAP_INVERTER | INSERT_DECORATOR | 5 | 14.3% | True | 5 | 0 |
| ORDER_REPAIR | REORDER_CHILDREN | 4 | 11.4% | True | 4 | 0 |
| WRAP_INVERTER | REMOVE_NODE | 4 | 11.4% | True | 0 | 4 |

**Four of the five pairs are the same operation under two names** — the planter's remedy vocabulary and the repair arm's intervention vocabulary disagree on spelling, not behaviour. `STATE_INITIALIZATION_REPAIR`/`SET_INITIAL_STATE`, `UNWRAP_INVERTER`/`REMOVE_DECORATOR`, `WRAP_INVERTER`/`INSERT_DECORATOR` and `ORDER_REPAIR`/`REORDER_CHILDREN` account for 31 of the 35, and **all 31 are V3-addressed**. The sealed manifest already records one of these explicitly: K1 leaves the produced kind as `ORDER_REPAIR` where the comparison expects `REORDER_CHILDREN`.

**Only one pair is a genuine substitution**: `WRAP_INVERTER` applied where the planter made a `REMOVE_NODE`, on ST017–ST020 — and all 4 are the sidesteps. So the honest reading of the remedy-match figure is **46 of 50 apply the right operation** (15 exact + 31 under an alias), not 15 of 50. The raw `remedy_match` column understates agreement badly and should not be quoted without this decomposition.

## On the scenarios where a typed edit applies

50 applied, **50 reached the goal**, 46 V3-addressed. Every failure:

| scenario | family | fault type | edit kind | reason |
| --- | --- | --- | --- | --- |
| ST017 | STRUCTURAL | inserted_condition | WRAP_INVERTER | sidestep: inserted_node |
| ST018 | STRUCTURAL | inserted_condition | WRAP_INVERTER | sidestep: inserted_node |
| ST019 | STRUCTURAL | inserted_condition | WRAP_INVERTER | sidestep: inserted_node |
| ST020 | STRUCTURAL | inserted_condition | WRAP_INVERTER | sidestep: inserted_node |

## Did the loop add anything without a model?

**No.** DA and DB are identical to D1 on every outcome. DB gained 0 scenarios and lost 0.

**DB's carried-forward tree never produced a different diagnosis**: 0 of 280 later attempts named a different node. The reason is structural — a scenario only reaches attempt 2 when it produced *no* proposal, so there is no repaired tree to carry forward and DB's input is identical to DA's at every attempt.

### DA reached attempt 5 on 70 scenarios — why

The brief expected `proposal_unchanged` to fire at attempt 2 and asked, if attempt 3 were ever reached, whether the diagnosis changed or a different candidate was selected. **Neither.** Across all 70, the diagnosis is identical on all 5 attempts (70/70) and edit-applicability is identical (70/70). They run to `budget_exhausted` because **all four stopping rules are defined over proposals**, and these scenarios never produce one: `proposal_unchanged` compares proposal digests, `same_diagnosis_same_edit_x3` requires a non-null edit digest, `gate_A_or_B_twice` requires gates to have run on something, and `sidestep_detected` requires a repair to judge. With no proposal, none can fire. **That is a gap in the stopping rules, not a property of the loop**: a scenario whose diagnosis is unchanged and which yields no edit is a terminal state no rule recognises, so the loop performs 4 provably redundant attempts. It costs nothing here because there is no model; with one it would cost 4 calls per scenario.

## Against the model

| measure | deterministic (D1) | model (llm_determinism_120) |
| --- | --- | --- |
| V3-addressed | 46 | [64, 60, 60, 61, 57] per run |
| goal reached | 50 | [70, 65, 68, 66, 62] per run |
| scenarios repaired on every run | 46 | 51 |
| scenarios repaired on at least one run | 46 | 68 |
| model calls | 0 | 600 |

The model's single-run figures carry sampling noise — across five runs V3-addressed ranges 57–64 (sd 2.51) — so a comparison against any one run is approximate. Both figures are reported; no target or gap is computed.

On the 50 scenarios the typed edit handles, the model repairs 26 on at least one repetition and 25 on all five; the typed edit addresses 46.

## Negative controls

All 18: **0 edits proposed, 0 repairs**. They short-circuit before diagnosis — the loop's first act is to simulate, and a control reaches the goal on the unmodified tree, so no attempt row is produced at all (`attempts_made = 0`). The check passes, but for the trivial reason that there is nothing to repair.

## Verification

no model anywhere, so every field must reproduce exactly; any mismatch is a hard failure, not sampling noise

| check | value |
| --- | --- |
| round-trip scenarios | 8 / 8 clean |
| families covered | DEPENDENCY, INITIAL_STATE, RUNTIME, SEMANTIC, STRUCTURAL |
| round-trip | **PASS** |
| files total | 13607 |
| JSON parsed | 13607 |
| unparseable | 0 |
| dirs missing an expected file | 0 |
| gate-passing attempts replayed | 150 / 150 |
| model calls per arm | {"D1": 0, "DA": 0, "DB": 0} |
| **overall** | **PASSED** |

## Errored scenarios

None. Every scenario in every arm ran to completion.

