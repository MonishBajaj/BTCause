# HeRoSwarm Stage-1 … Stage-6 demo (ROS2 / UGV)

This is an opt-in, hardware-facing behavior-tree demo for a differential-drive
UGV. Nothing outside this directory imports or starts it.

**Camera PC (recommended):** follow
[`CAMERA_PC_RUN_GUIDE.md`](CAMERA_PC_RUN_GUIDE.md) — clone/pull this private
repo on the machine already on the robot’s ROS2 graph, then run Stages 1–6.

## Robot interface (confirmed on your machine, not from the wiki)

Confirmed via `ros2 topic list` + `ros2 topic info /cmd_vel`:

- **Command:** `geometry_msgs/msg/Twist` on **`/cmd_vel`** (flat — no
  per-robot `/<HOSTNAME>/…` namespace)
- The heroswarmv2 wiki’s `/<HOSTNAME>/cmd_vel` convention does **not** apply
  here. There is no `HERO_HOSTNAME` / `HOSTNAME` guard in these stages.

Stage 1 leaves publish timed `cmd_vel` twists. On SUCCESS they also write
their declared contract effect keys into a shared dict (`leg1_done`, …) so
later tick capture / BTCause can see upstream progress as blackboard state —
motor logic is unchanged. Position feedback is reserved for richer sensing
later (would need a proper rclpy spin/executor if you subscribe).

## What you must fill in

1. **Speeds / durations** — `LINEAR_SPEED`, `ANGULAR_SPEED`,
   `STRAIGHT_DURATION`, `TURN_DURATION` in `stage1_hero_clean_sequence.py`
   are placeholders. Tune against your table and robot.
2. **ROS2 bring-up** — source your distro (e.g. Jazzy), robot driver
   publishing/subscribing on `/cmd_vel`, and `geometry_msgs` available.

## Layout

```
hero_swarm_demo/
├── CAMERA_PC_RUN_GUIDE.md          # full camera-PC clone / check / stage order
├── stage1_hero_clean_sequence.py   # clean L-shape: S → R → R → S (rclpy)
├── stage2_faulty_sequence.py       # REMOVE_NODE fault: heading_check
├── stage3_capture_faulty_run.py    # EnhancedExecutionLogger → JSON artifacts
├── stage4_diagnose_from_capture.py # Steps 9–16 on captured evidence
├── stage5_apply_repair.py          # REMOVE_NODE from derived_remove_hint
├── stage6_execute_repaired.py      # run repaired tree on hardware (rclpy)
├── unicycle_plant.py               # 2D unicycle integrator (no ROS)
├── kinematic_dry_run_node.py       # ROS2 /cmd_vel plant + pass/fail JSON
├── pygame_unicycle_view.py         # optional top-down trail view
├── run_stage1_against_dry_run.py   # pair Stage 1 + dry-run (no Stage-1 edits)
├── contracts.py                    # BTRACE Behavior Contracts for leaves
├── captures/                       # Stage-3/4/5/6 + dry-run output artifacts
├── README.md
└── tests/
```

## Kinematic dry-run (sim before hardware)

A separate ROS2 node subscribes to flat `/cmd_vel`, integrates the unicycle
model (`ẋ=v cos θ`, `ẏ=v sin θ`, `θ̇=ω`), scores the final pose against the
expected Stage-1 open-loop path, and writes
`captures/hero_stage1_dry_run_result.json`. Optional Pygame window draws the
trail (not required for the pass/fail check).

**Stage 1 is unchanged** — run the plant instead of (or beside) the real
robot driver:

```bash
# terminal A
python3 coral_pipeline/hero_swarm_demo/kinematic_dry_run_node.py --task stage1_clean
# terminal B (unmodified)
python3 coral_pipeline/hero_swarm_demo/stage1_hero_clean_sequence.py
```

Or one command (plant subprocess + Stage-1 public API):

```bash
pip install -r coral_pipeline/hero_swarm_demo/requirements.txt   # pygame
python3 coral_pipeline/hero_swarm_demo/run_stage1_against_dry_run.py
# optional: --gui
```

Known-good clean sequence should report tree `SUCCESS` and dry-run `passed: true`.

## Run Stage 1 (hardware)

From a ROS2 environment with `py_trees`, `rclpy`, and `geometry_msgs`:

```bash
python3 coral_pipeline/hero_swarm_demo/stage1_hero_clean_sequence.py
```

Stage 1's only job is to confirm the four actions succeed on hardware with
**no fault** and **no BTCause pipeline** involved yet.

## Run Stage 2 (hardware, after Stage 1 is clean)

```bash
python3 coral_pipeline/hero_swarm_demo/stage2_faulty_sequence.py
```

Expected: `move_straight_1`, `turn_right_1`, `turn_right_2` succeed (and write
their effect keys), then `heading_check` fails. `move_straight_2` never runs.
Nothing ever sets `heading_confirmed`.

## Run Stage 3 (capture tick records for BTCause)

```bash
python3 coral_pipeline/hero_swarm_demo/stage3_capture_faulty_run.py
```

Writes:

- `captures/hero_stage2_tick_records.json`
- `captures/hero_stage2_structure_map.json`

Uses `tick_records_to_dict` from `execution_logger` and a local
`structure_map_to_dict` via `dataclasses.asdict` (not `default=str`).

## Run Stage 4 (diagnose from capture)

```bash
python3 coral_pipeline/hero_swarm_demo/stage4_diagnose_from_capture.py
```

Requires Stage-3 JSON under `captures/`. Calls shared Steps 9–14 + 16 directly
(not `BTRACERunner`). Writes `captures/hero_stage4_diagnosis.json`.

Real `FinalCausalDiagnosis` fields: `validation_class`, `primary_root_cause`,
`co_root_causes`, `explanandum_excluded` — **not** `final_status` /
`confirmed_root_cause` / `structural_interventions` (those names belong to
the KIOS repair package adapter).

On-disk Stage-4 JSON also has top-level `derived_remove_hint`:
`{"intervention_kind": "REMOVE_NODE", "subject": "heading_check", "note": "..."}`
(or `null`). That key is written verbatim via `json.dumps(payload)` — not
nested under `final_causal_diagnosis`.

## Run Stage 5 (apply REMOVE_NODE repair)

```bash
python3 coral_pipeline/hero_swarm_demo/stage5_apply_repair.py
```

Reads `derived_remove_hint.subject` and rebuilds the sequence from
`stage2.faulty_child_specs` minus that name (shared source — do not
duplicate the five-child list). Writes
`captures/hero_stage5_repaired_tree.json`.

## Run Stage 6 (execute repaired tree on hardware)

```bash
python3 coral_pipeline/hero_swarm_demo/stage6_execute_repaired.py
```

Re-derives the repaired tree via Stage 5 APIs (`load_remove_hint` +
`apply_remove_node_repair` → shared `faulty_child_specs`); does **not**
deserialize `hero_stage5_repaired_tree.json`. Writes
`captures/hero_stage6_repaired_outcome.json`.

## Behavior contracts

`contracts.py` declares domain-neutral `BehaviorContract` entries for
`move_straight` / `turn_right` (schema), Stage-1 instance nodes, and Stage-2's
`heading_check` (requires `heading_confirmed`, provides nothing). Use
`make_stage2_provider()` when wiring BTCause diagnosis.

## Isolation

This package is additive-only. Offline tests assert it is not imported by the
rest of the tree (same pattern as `mock_mios/`).
