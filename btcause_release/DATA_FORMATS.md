# File formats

## Scenario

A directory named by the scenario id (`HO-DP10`, `HO-NC01`, `NC001`).
`scenario.json` holds `behavior_tree`, `initial_world_state`, `loop_max`,
and optional `runtime_faults` (`block_actions`, `null_effect_actions`,
`remove_predicates`, `persistent_removals`). `oracle.json` holds
`fault_type`, `fault_subtype`, `report_family`, `topology`, `base_tree_id`,
`oracle_causal_subject`, and `oracle_causal_variable`.

## Trace

One diagnosis writes `step0_metadata.json` through
`step16_final_causal_diagnosis.json` under `raw_btrace/<id>/`. Step 16's
`final_causal_diagnosis` carries `primary_root_cause_v2`,
`primary_root_cause_v2_display`, `validation_class`, and `selection_trace`
(a list of `{cause_id, decision}`). Step 11 holds `hypotheses`. Step 13
holds AC1, AC2, and AC3 per hypothesis.

## Diagnosis output

`diag_score.score_one` returns `strict_bucket` and `loose_bucket` in
`CORRECT`, `WRONG`, `UNKNOWN`, `MULTIPLE`, plus `promoted_cause` and
`diagnosed_address`. `heldout_paper/step1/DIAGNOSIS_18FLAG.json` is one
row per scenario plus `summary`.

## Repair record

An arm directory stores the deployed tree, `edit_selection.json`, and
`t1_tiebreak.json` when the execution tie-break ran. A column file
(`COLUMN_*.json`) has `rows[<id>]` with `strict_success`,
`own_world_success`, `behav_eq`, `vacuous`, and `own_world_completion`.
`heldout_paper/step5/REPAIR.json` aggregates those columns.

## Result tables

`heldout_paper/RESULTS.md` is generated from the step JSON files by
`heldout_paper/scripts/make_results.py`. `step2/BASELINES.json`,
`step3/CONTROLS.json`, `step4/PER_FAMILY_TYPE.json`, `step6/PHYSICS.json`,
`step7/EXAMPLES.json`, `step8/ROBUSTNESS.json`, and `step9/STEP9.json`
are the machine-readable tables. Paper-format development-versus-held-out
tables are `coral_pipeline/docs/HO120_PAPER_FORMAT_TABLES_18FLAG.md`.

## Model cache

M2 responses are JSON files under
`heldout_paper/baselines/runs/m2_llm/raw_responses/` (360 files).
One-shot and Step 9 responses are under `heldout_paper/raw/`. Replay reads
those files. Nothing in `make reproduce` sends them to an API.
