# HeRoSwarm/UGV Demo — Run Guide (Camera PC, via Git)

Everything runs on the camera PC now — it's already on the robot's ROS2
graph, so this is the machine that actually works. No more file transfers:
pull from git whenever the code changes.

> **Repo layout note:** the GitHub repo root *is* `coral_pipeline`. After
> cloning, `hero_swarm_demo/` sits directly under the clone directory
> (there is no extra nested `coral_pipeline/` folder).

## Part 1 — Get the code onto the camera PC

One-time setup, on the camera PC:

```bash
git clone https://github.com/MonishBajaj/coral_pipeline.git ~/RE-BT-Espresso
cd ~/RE-BT-Espresso/hero_swarm_demo
```

Any time the code changes later (after you push updates from your main PC):

```bash
cd ~/RE-BT-Espresso
git pull
```

## Part 2 — Confirm the camera PC can actually run this

Run these checks once, in order, on the camera PC:

```bash
# 1. Which ROS2 distro is here
ls /opt/ros

# 2. Source it (use whatever Step 1 showed — jazzy, humble, iron, etc.)
source /opt/ros/jazzy/setup.bash

# 3. Confirm ros2 itself works
which ros2

# 4. Confirm the required Python packages import cleanly
python3 -c "import rclpy; print('rclpy OK')"
python3 -c "from geometry_msgs.msg import Twist; print('geometry_msgs OK')"
python3 -c "import py_trees; print('py_trees OK', py_trees.__version__)"
```

If `py_trees` fails (the one most likely to be missing — it's not part of a
standard ROS2 install):

```bash
pip3 install --user py_trees
```

## Part 3 — The real moment of truth: can this machine see the robot?

```bash
ros2 topic info /cmd_vel
```

What you want to see:

```text
Type: geometry_msgs/msg/Twist
Publisher count: 0
Subscription count: 1
```

- **Subscription count: 1** (or more) means the robot's driver is running and
  listening — you're good to proceed.
- **Publisher count: 0** is completely normal here — that becomes 1 only once
  Stage 1 is actually running and publishing commands.

If you instead see `Unknown topic '/cmd_vel'` — even on this machine — that's
a bigger finding worth stopping for: it would mean the robot's driver isn't
running anywhere reachable from here either, not just a wrong-machine problem
from before. Don't proceed to Part 4 until this shows a real subscriber.

## Part 4 — Running the six stages, in order

All commands below run from `~/RE-BT-Espresso/hero_swarm_demo/` on the camera
PC (after sourcing ROS2 as in Part 2).

| Stage | Needs hardware? | What it does |
|------:|:----------------|:-------------|
| 1 | Yes | Clean sequence, no fault — tune your timings here |
| 2 | Yes (optional sanity check) | Faulty sequence, standalone |
| 3 | Yes | Faulty sequence + real capture — your real evidence |
| 4 | No | Diagnosis — reads Stage 3's saved files |
| 5 | No | Repair — reads Stage 4's diagnosis |
| 6 | Yes | Runs the real repaired tree — the finish line |

### Stage 1 — Tune the clean sequence

```bash
python3 stage1_hero_clean_sequence.py
```

Expect: straight, right, right, straight — cleanly, no stops. If it doesn't
look right: open the file and adjust `LINEAR_SPEED`, `ANGULAR_SPEED`,
`STRAIGHT_DURATION`, `TURN_DURATION` near the top. Re-run until it does.
Don't move on until this looks right — everything else depends on it.

### Stage 2 — Confirm the fault (optional but worth doing)

```bash
python3 stage2_faulty_sequence.py
```

Expect: `move_straight_1`, `turn_right_1`, `turn_right_2` succeed, then it
stops. `move_straight_2` should never run.

### Stage 3 — Capture the real failure

```bash
python3 stage3_capture_faulty_run.py
```

Expect: same physical behavior as Stage 2. Afterward, confirm two files exist
in `captures/`: `hero_stage2_tick_records.json`,
`hero_stage2_structure_map.json`. This is your real evidence — you can step
away from the robot until Stage 6.

### Stage 4 — Get the real diagnosis (no hardware)

```bash
python3 stage4_diagnose_from_capture.py
```

Expect: the diagnosis prints, and `captures/hero_stage4_diagnosis.json` is
created. Check the top-level `derived_remove_hint` field — it should show:

```json
{"intervention_kind": "REMOVE_NODE", "subject": "heading_check", "note": "..."}
```

If this is `null` or missing, stop here and share the actual printed output
before continuing.

### Stage 5 — Build the repair (no hardware)

```bash
python3 stage5_apply_repair.py
```

Expect: prints the repaired tree's children —
`move_straight_1`, `turn_right_1`, `turn_right_2`, `move_straight_2` — with
`heading_check` genuinely gone.

### Stage 6 — Run the repair for real

```bash
python3 stage6_execute_repaired.py
```

Expect: all four moves complete this time. Look for:

```text
=== FULL LOOP CLOSED ===
```

Real robot, real failure, real diagnosis, real repair, real success — saved
to `captures/hero_stage6_repaired_outcome.json`.

## Troubleshooting

- **`git clone` asks for credentials and fails** — since the repo is private,
  you'll need to authenticate (a GitHub personal access token, or SSH keys
  set up on the camera PC). If this is the first time cloning a private repo
  on this machine, that's the thing to sort out first.
- **Robot doesn't move in Stage 1** — recheck `ros2 topic info /cmd_vel` on
  the camera PC directly; if the subscriber count is 0, the robot's driver
  isn't running.
- **Stage 3 or 6 errors on import** — paste the exact error back rather than
  guessing; real signature mismatches have come up more than once during this
  build and are usually a quick, precise fix once visible.
- **Stage 4 doesn't confirm what you expect** — don't push past it. The
  system correctly saying "I don't know" when the evidence doesn't support a
  confident answer is the point, not something to work around.
- **Code changed on your main PC after this guide** — just `git pull` on the
  camera PC before re-running anything; don't manually re-copy files.
