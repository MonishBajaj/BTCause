# Automated lamp BT repair pipeline

This isolated orchestration layer accepts a faulty KIOS behavior tree in JSON,
captures its symbolic failure, runs the existing BTCause/BTRACE causal pipeline,
invokes the existing BTRACE-assisted KIOS repair chain, checks the repaired tree
against the confirmed physical action boundary, verifies that each repaired-tree
precondition is established initially or by an earlier action, and executes it
through the real KIOS command stack into the opt-in PyBullet MIOS backend.

From the repository root:

```bash
coral_pipeline/.venv/bin/python \
  coral_pipeline/lamp_auto_pipeline/runner.py faulty_lamp_tree.json \
  --out /tmp/lamp-repair-run
```

For a screen-recordable run using the backend's clean 60 Hz interpolated
viewport:

```bash
coral_pipeline/.venv/bin/python \
  coral_pipeline/lamp_auto_pipeline/runner.py faulty_lamp_tree.json \
  --out /tmp/lamp-repair-run \
  --pybullet-gui --pybullet-start-hold 3 --pybullet-final-hold 3
```

The input may be a bare tree (`{"name": ..., "children": ...}`), a KIOS result
fixture containing `behavior_tree`, or an envelope containing `behavior_tree`,
`initial_world_state`, and `target`. Bare trees use the frozen lamp fixture's
initial state and target.

The command exits with status 2 and writes `report.json` when a mandatory gate
stops the run. It never sends an uncovered tree to BTCause and never sends an
unconfirmed action, binding, or repaired tree with a missing precondition
producer to PyBullet.

An existing catalogue fault can be materialized for validation with:

```bash
coral_pipeline/.venv/bin/python \
  coral_pipeline/lamp_auto_pipeline/make_benchmark_input.py \
  insert_blocking_precondition /tmp/faulty-lamp.json
```

Current physical boundary:

- `change_tool(left_hand, defaultgripper, clampgripper)`
- `pick_up(left_hand, clampgripper, lampbulb)`
- `screw(left_hand, clampgripper, lampbulb, lampbase)`

`place`, `pull`, `detach`, `unscrew`, all other actions, and alternate bindings
are rejected before physical execution.
