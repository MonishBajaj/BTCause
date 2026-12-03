# Tier B Gear 002 bridge validation

This additive package executes the clean KIOS Gear 002 behavior tree:

```text
pick_up(left_hand, outwardgripper, gear2)
insert(left_hand, outwardgripper, gear2, shaft2)
```

Run from the repository root:

```bash
coral_pipeline/.venv/bin/python -m coral_pipeline.tier_b_gear002 \
  --out-dir coral_pipeline/tier_b_gear002/captures/gear002_<date>/run
```

Add `--gui --start-hold 2 --final-hold 3` for recording.

## Evidence boundary

The tree comes unchanged from:

`kios-main/experiments/gearset1/iterative_record/2/result.json`

The `gear2` and `shaft2` transforms are the exact `O_T_TCP` records from:

`kios-main/experiments/gearset1/mios_memory_backups/exp.json`

The outward-gripper TCP calibration comes from:

`kios-main/experiments/gearset1/scene.json`

MIOS records contain `geometry: null`. The configured cylinders are disclosed
placeholders with collisions disabled. Insertion is scripted kinematically by
placing the explicitly named held object at the explicitly named target frame.
This is bridge-plumbing evidence, not contact-rich insertion physics.

The run validates:

- object identity propagation through `grasp` and `insert`;
- general `drivein` identity propagation at the task-factory boundary;
- exact tool names instead of TCP-offset classification;
- a configurable named object/tool registry;
- real KIOS `ActionNode -> RobotCommand -> WebSocket RPC` execution.

It does **not** validate a frozen benchmark scenario. Frozen gear scenarios use
the four-action parent containing `put_down(gear2)`, whose placement record is
missing. BTCause diagnosis and KIOS repair are not applicable to this clean
validation.

