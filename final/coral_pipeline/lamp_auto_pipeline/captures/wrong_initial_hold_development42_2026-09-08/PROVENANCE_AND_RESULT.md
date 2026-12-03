# wrong_initial_hold automated pipeline run

## Source distinction

This scenario is sourced from the broader 42-case development/fault-taxonomy
inventory under the dataset key `LAMP_SAME_BENCHMARK_v1:wrong_initial_hold`.
It is **not** a member of the frozen 21-scenario holdout (`HO01`–`HO21`) and is
**not** a member of the frozen 18-scenario RQ4 KIOS repair pool.

The exact input was materialized by the repository's existing catalogue
materializer from:

- `coral_pipeline/experiments/kios_repair/catalogue/lamp_phase1.json`
  (`wrong_initial_hold`: replace the initial left-hand hold relation from
  `defaultgripper` to `parallelgripper`);
- `kios-main/experiments/lamp/iterative_record/0/result.json` (the frozen lamp
  behavior tree, initial world, and target).

No tree or world-state content was reconstructed by hand. The resulting exact
pipeline input is `faulty_input.json`.

The taxonomy inventory records:

- taxonomy family: `INITIAL_STATE`;
- expected fault type: `INITIAL_STATE_FAILURE`;
- raw family/subtype: `INITIAL_STATE_REMOVAL` / `world_mutation`;
- expected causal subject: `precondition: hold(left_hand, defaultgripper)`;
- expected diagnosis: `STATE_REQUIREMENT_FAILURE`;
- expected repair type: `STATE_INITIALIZATION_REPAIR`.

## Physical-path precheck

The unchanged tree contains only the confirmed physical action bindings:

1. `change_tool(left_hand, defaultgripper, clampgripper)`
2. `pick_up(left_hand, clampgripper, lampbulb)`
3. `screw(left_hand, clampgripper, lampbulb, lampbase)`

It contains no lampshade action, no `place`, and no action bound to another
gripper. The deliberately faulty initial state does hold `parallelgripper`, but
the expected state-initialization repair is to restore the initial
`hold(left_hand, defaultgripper)` relation; the clean execution path does not
operate the parallel gripper.

## Automated-run outcome

- Contract coverage: passed.
- Symbolic execution: failed at
  `precondition: hold(left_hand, defaultgripper)`, as expected.
- BTCause diagnosis: confirmed
  `H1:STATE_REQUIREMENT_FAILURE`, with
  `State(hold(left_hand, defaultgripper))=FALSE`.
- Guidance exported to KIOS: `STATE_INITIALIZATION_REPAIR`.
- KIOS repair: generated a BT that tries to unload `parallelgripper` and load
  `defaultgripper` before the original supported lamp sequence.
- Action-support gate: failed because `unload_tool` and `load_tool` are not in
  the confirmed PyBullet action set.
- Repair-preflight: not reached.
- PyBullet execution: not reached.
- Video: not produced.

See `run/report.json` for the complete machine-readable report and
`run/repaired_tree.json` for the exact generated KIOS tree.
