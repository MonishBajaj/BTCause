# Corpus

The scored set is HO-120: 120 planted faults, 20 in each family
(STRUCTURAL, DEPENDENCY, SEMANTIC, RUNTIME, INITIAL_STATE, DECORATOR_MEMORY)
and 40 on each product line (Lamp, Gear, Chair). The files are
`coral_pipeline/btrace_outputs/heldout120/scenarios/<id>/`.

## Fault families and types

Families are the six names above. Types inside them include
behavior_substitution, blocking_prerequisite, control_flow_substitution,
drop_object_loss, effect_realization, environment_state, execution_failure,
inserted_action, inserted_condition, inverter_inserted, inverter_removed,
memory_substitution, midrun_belief_loss, misplacement, missing_behavior,
missing_prerequisite_subtree, ordering, parameter_grounding_consumer,
parameter_grounding_producer, parameter_grounding_split_usage, running_stall,
timeout_duration, and wrong_initial_hold. Counts per type are in
`heldout_paper/RESULTS.md` Step 4.

## Scenario directory

| file | role |
| --- | --- |
| `scenario.json` | tree, initial world, loop bound, runtime-fault injector settings |
| `clean_tree.json` / `faulted_tree.json` | the base tree and the planted tree |
| `world_initial.json` | faulted initial world |
| `oracle.json` | planted fault type, family, oracle cause |
| `mutation.json` | the edit that planted the fault |
| `ground_truth_remedy.json` | the remedy the oracle records |
| `tree_diff.json` | structural diff |
| `acceptance.json` | why the scenario was kept |

## How scenarios were generated

`coral_pipeline/ho120/s1_generate.py`, `s1_select.py`, and `s1_write.py`
plant faults into the 27 base trees. Seeds and the accept/reject log are
under `coral_pipeline/btrace_outputs/heldout120/s0/` and `s1/`. The
combined checksum is `heldout120/FREEZE_MANIFEST.json` (`combined_hash`).

## Controls

Eighteen new healthy trees, HO-NC01–18, are under
`coral_pipeline/heldout_paper/controls/`. The plan is `PLAN.json`, every
attempt is `GENERATION.json`, and the combined hash is in
`FREEZE_MANIFEST.json`. All 18 were accepted on attempt 0. The mix is
inverter 5, reactive sequence 5, timeout 4, plain success 4; 4 lamp, 10
gear, 4 chair.

The original 18 controls (NC001–018) are the development corpus
`coral_pipeline/btrace_outputs/closed_loop_120/scenarios/`.
