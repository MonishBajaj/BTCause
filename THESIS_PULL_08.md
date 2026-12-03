# THESIS_PULL_08 — PyBullet physics validation

Generated 2026-10-19. Read-only. No model calls, no code changes, no reruns, no new flags.

Long listings: `THESIS_PULL_08.json`.
- Harness: `coral_pipeline/physics_gear/` · geometry `coral_pipeline/physics_gear/config/geometry.yaml` · sha256 `aa9dbf77efba2e47a780d891589298bfdf1bfde609656e8d34d05706e687c605` · **transcribed**
- Selection: `coral_pipeline/btrace_outputs/physics_audit/SELECTION_PROPOSAL.json` · sha256 `58290fef0b1c12c3689a0eec5dd6d2d77182acfce7e8e5710c83db685a2cc0ef` · unit: 1 selection · **transcribed**

---

# 1. Where it lives and how it is invoked

Primary package: `coral_pipeline/physics_gear/` (dynamic 240 Hz Franka+table bench).

**Entry points**

- `run_gear.run(scenario, which, seeds)` — `coral_pipeline/physics_gear/run_gear.py` · sha256 `59966901ba18a2d63635fa91e0c6bdd29d4de98b24a73df7ef860c9d2b13580a`

```
def run(scenario: Path, which: str, seeds: tuple[int, ...]) -> dict[str, Any]:
    if which not in {"clean", "faulted"}:
        raise RuntimeError("only clean or faulted; repaired trees are not run")
    scenario = Path(scenario)
    spec = load_spec()
    source = scenario / f"{which}_tree.json"
    tree = json.loads(source.read_text(encoding="utf-8"))
    world_file = scenario / ("world_initial_clean.json" if which == "clean" else "world_initial.json")
    world = json.loads(world_file.read_text(encoding="utf-8"))
    payload = json.loads((scenario / "scenario.json").read_text(encoding="utf-8"))
    loop_max = int(payload.get("loop_max") or 40)
    blocked = set((payload.get("runtime_faults") or {}).get("block_actions") or [])
    label = f"{scenario.parent.name}-{scenario.name}-{which}"
    run_id = label + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    root = EVIDENCE_ROOT / run_id
    root.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PREDICATES, root / "predicates.py")
    rows = []
    renderer = None
    for seed in seeds:
        rows.append(
            _trial(
                spec,
                tree,
                world,
                source,
                scenario,
                which,
                root / f"seed_{seed}",
                seed,
                loop_max,
                blocked,
            )
        )
        renderer = rows[-1]["renderer"]
    write_manifest(root, _physics(spec), seeds=list(seeds), renderer=renderer or {})
    write_summary(root, [_summary_row(row) for row in rows])
    (root / "result.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    return {"run_id": run_id, "root": str(root), "trials": rows}
```

- `bt_exec.run_tree(bench, skeleton, trace, loop_max=40)` — `coral_pipeline/physics_gear/bt_exec.py` · sha256 `ac4c825325deabc6c888fba56dead28e7945626d1a805d1c4306857a2e8b4f4e`

```
def run_tree(bench, skeleton: dict[str, Any], trace, *, loop_max: int = 40) -> dict[str, Any]:
    root = build(skeleton, bench)
    behaviour_tree = py_trees.trees.BehaviourTree(root)
    behaviour_tree.setup()
    keys = _predicate_keys(skeleton)
    outcomes = []
    final_status = "INVALID"
    # D4: one BT tick is a fixed slice of simulated time.
    #
    # Without this a tick is between 1 and about 1600 steps depending on
    # whether a skill commits, so a `timeout` node's "duration" is not a
    # time budget at all and `loop_max` is not a horizon. With it, a tick is
    # TICK_SECONDS of sim and both become what the corpus means by them.
    # The slice is topped up AFTER the tick's skills have run, so a skill
    # that already consumed more than one tick's worth of time is charged
    # for what it used rather than padded.
    lc_ticks = _lc()
    tick_s = _tick_seconds()
    steps_per_tick = max(1, int(round(tick_s * bench.hz)))
    for tick_index in range(loop_max):
        tick_start_step = bench.step_index
        predicates = {key: evaluate(bench, key) for key in keys}
        visited = []
        for node in root.tick():
            visited.append(_node_row(node))
```

**Inputs / returns.** `which ∈ {clean, faulted}` only; repaired refused:

```
def run(scenario: Path, which: str, seeds: tuple[int, ...]) -> dict[str, Any]:
    if which not in {"clean", "faulted"}:
        raise RuntimeError("only clean or faulted; repaired trees are not run")
```

Physics harness is invoked standalone on clean/faulted corpus trees. It does not call diagnosis/repair. A repaired leg is design-only (REPAIRED_LEG.md); no repaired runs are loaded by run_gear.py.

Other PyBullet paths (audit table): mock_mios backends, lamp_auto_pipeline, tier_b_gear002, peg_slot_demo — listed in JSON `Q1.modules.other_pybullet_paths_from_audit`.

---

# 2. Pass/fail criteria

### Tree success

`coral_pipeline/physics_gear/bt_exec.py:84-99` · sha256 `ac4c825325deabc6c888fba56dead28e7945626d1a805d1c4306857a2e8b4f4e` · verified_byte_exact_slice=True

```
        if final_status in {"SUCCESS", "FAILURE"}:
            break
    tip = root.tip()
    success = final_status == "SUCCESS"
    return {
        "success": success,
        "ticks": tick_index + 1,
        "tick_seconds": tick_s if lc_ticks else None,
        "sim_seconds": bench.step_index / bench.hz,
        "root_status": final_status,
        "tip_name": None if tip is None else tip.name,
        "tip_status": None if tip is None else tip.status.name,
        "tip_path": [] if tip is None else _path(tip),
        "failing_tick": None if success else tick_index,
        "actions": outcomes,
    }
```

### Gear goal `is_inserted_to` / `inserted` / `on`

`coral_pipeline/physics_gear/predicates.py:116-154` · sha256 `30bebb8bd452c4196776ba8a758f537b3cdeb90ae1bf0a3b7650963163d1551d`

```
def inserted_on(bench, part: str, target: str) -> dict[str, Any]:
    """The seat check: on its support, still, within 2 mm and 5° of the shaft axis."""
    spec = bench.spec["insert"]
    if part not in bench.bodies or (target not in bench.bodies and target not in bench.markers):
        return _result(
            False,
            {"part": part, "target": target, "present": False},
        )
    gear_pos, gear_orn = bench.pose_of(part)
    shaft_pos, shaft_orn = bench.pose_of(target)
    radial, tilt = _seat_error(gear_pos, gear_orn, shaft_pos, shaft_orn)
    linear, _ = p.getBaseVelocity(bench.bodies[part], physicsClientId=bench.client)
    speed = math.dist(linear, (0.0, 0.0, 0.0))
    supported = _on_support(bench, part)
    limit_speed = float(spec["settle_speed_m_s"])
    limit_radial = float(spec["seat_radial_m"])
    limit_tilt = float(spec["seat_tilt_deg"])
    value = (
        supported
        and speed < limit_speed
        and radial <= limit_radial
        and tilt <= limit_tilt
    )
    return _result(
        value,
        {
            "part": part,
            "target": target,
            "radial_m": radial,
            "tilt_deg": tilt,
            "speed_m_s": speed,
            "on_support": supported,
            "limits": {
                "radial_m": limit_radial,
                "tilt_deg": limit_tilt,
                "speed_m_s": limit_speed,
            },
        },
    )
```

Limits in geometry.yaml:

```
insert:
  approach_above_tip_m: 0.04
  speed_m_s: 0.015
  # A shaft is seated only when the pilot bottom is this far below the plate
  # and the shaft axis at the plate is within pilot_axis_m of the hole.
  # A rim touch with no depth is not a seat.
  pilot_depth_m: 0.008
  pilot_axis_m: 0.0005
  # On a rim touch with less depth than pilot_depth_m: lift, shift toward
  # the hole along the measured axis error, and try again. Then fail.
  search_lift_m: 0.001
  search_retries: 4
  seat_depth_m: 0.008
  seat_radial_m: 0.002
  seat_tilt_deg: 5.0
  hold_s: 3.0
  settle_speed_m_s: 0.001
  jam_force_n: 8.0
  jam_stall_s: 0.30
  status: ASSUMED
```

### Insert jam / seat (skill)

Jam: `coral_pipeline/physics_gear/skills.py:329-397` · sha256 `fc36e9d90938036636e7398f7e04cdd13a6b078d49fa57e688f9376e54238324`

```
def _descend(bench, gear, shaft, shaft_pos, seat_z, tip_z) -> dict[str, Any]:
    arm = bench.arm
    spec = bench.spec["insert"]
    limit = float(bench.spec["dynamics"]["insertion_force_limit_n"])
    speed = float(spec["speed_m_s"])
    stall_steps = int(float(spec["jam_stall_s"]) * bench.hz)
    orientation = grasp_orientation(0.0)
    z = tip_z + float(spec["approach_above_tip_m"])
    floor = seat_z - 0.004
    history: list[float] = []
    searches = 0
    # The gear sits off the grasp frame. Refresh the shift each step so a
    # pad that creeps still sends the gear, not the wrist, down the shaft.
    # Stay above the tip until the bore is over the shaft. The hole clearance
    # is 0.5 mm, so a 3 mm miss cocks the gear on the rim.
    waited = 0
    while z > floor:
        z -= speed / bench.hz
        hand = arm.ee_position()
        gear_at, _ = bench.pose_of(gear)
        if
```

Seat after release: `coral_pipeline/physics_gear/skills.py:400-428`

```
def _settle(bench, gear, shaft) -> dict[str, Any]:
    """Seat is scored after the fingers are open and the part has settled.

    The previous check scored the part mid-insertion, while still held.
    """
    spec = bench.spec["insert"]
    steps = int(float(spec["hold_s"]) * bench.hz)
    for _ in range(steps):
        bench.step(1)
    gear_pos, gear_orn = bench.pose_of(gear)
    shaft_pos, shaft_orn = bench.pose_of(shaft)
    radial, tilt = _seat_error(gear_pos, gear_orn, shaft_pos, shaft_orn)
    linear, _ = p.getBaseVelocity(bench.bodies[gear], physicsClientId=bench.client)
    speed = math.dist(linear, (0.0, 0.0, 0.0))
    supported = _on_support(bench, gear)
    seated = (
        supported
        and speed < float(spec["settle_speed_m_s"])
        and radial <= float(spec["seat_radial_m"])
        and tilt <= float(spec["seat_tilt_deg"])
    )
    if seated:
        done = _ok(bench, radial, tilt)
    else:
        done = _fail(bench, "not seated", radial, tilt, 0.0)
    done["speed_m_s"] = speed
    done["on_support"] = supported
    done["max_transport_tilt_deg"] = bench.max_transport_tilt_deg
    return done
```

### Lamp/Chair `is_screwed_to` (when `lc_enabled`)

`coral_pipeline/physics_gear/lc/predicates.py:169-232` · sha256 `ffd4af0d002868cae632a2a053374189a4a726dc5aa032829c47129adff4081a`

```
# ---- is_screwed_to ---------------------------------------------------------
def is_screwed_to(bench, lc: dict, part: str, mate: str, *,
                  datum: dict | None = None) -> dict[str, Any]:
    """True when the part is coaxial with the mate, seated at the calibrated
    axial datum, carried by the mate and nothing else, and has been turned
    through at least the mate's required turns.

    Terms and their derivation:

    * **engagement** - radial offset <= `thread_model.engagement_radial_m`
      (0.8 mm). Derived from the thread fit: the shank sits at the pitch
      radius in a bore `fit_clearance_m` larger, so a seated part cannot be
      further off than that clearance plus the solver's contact margin. The
      bound is set an order of magnitude above the fit so it tests engagement,
      not solver noise, and still rejects a part sitting beside the mate.
    * **angle** - axis tilt <= `thread_model.engagement_tilt_deg` (3 deg). A
      thread cannot run down cocked; the bound is what the bore geometry
      permits at full engagement.
    * **axial** - distance
```

Additional hold / is_empty / timeout quotes → JSON `Q2`.

---

# 3. Symbolic tree/world → PyBullet

**Scene from world** (`coral_pipeline/physics_gear/scene.py` · sha256 `48e3ed70cf880271af5050e40a9dce6510621db1366ae321ef3d211149eba47d`):

```
"""Place gear objects from the initial world and geometry.yaml.

The behavior tree is not an argument and is not read. Every shaft is
the same stack from geometry.yaml. A shaft is fixed only when the
world already has it inserted in a gearbase hole. Otherwise it is
dynamic, standing on the pilot tip. Every movable part consumes one draw
from Generator(seed), in the order in geometry.yaml.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pybullet as p

from physics_gear.sim import Bench, grasp_orientation
from physics_gear.spec import (
    TOOL_NAMES,
    finger_length,
    free_peg_center_rise,
    neck_below_peg,
    peg_center_rise,
)
from physics_gear.tools import attach_to_flange, close_until_pinch, spawn_tools

GEARS = ("gear1", "gear2", "gear3")
SHAFTS = ("shaft1", "shaft2", "shaft3")
HOLES = ("gearbase_hole1", "gearbase_hole2", "gearbase_hole3")
CARRY = [0.50, 0.0, 0.48]


def build_scene(bench: Bench, world: dict[str, Any], seed: int) -> dict[str, Any]:
    """`bench.spec` is geometry.yaml. `world` is the initial world.

    `seed` draws one xy/yaw offset per movable part. The draw is consumed
    in a fixed order even when the part is held or already inserted.
    """
    spec = bench.spec
    hand_tool, held_part = _holds(world)
    if hand_tool not in TOOL_NAMES:
        raise RuntimeError(f"world does not hold a known tool in left_hand ({hand_tool})")
    inserted = _inserted_shafts(world)
    draws = initial_draws(spec, seed)
    top = float(spec["table"]["top_z_m"])
    gear_z = top + float(spec["gear"]["thickness_m"]) / 2
    placed: dict[str, Any] = {}
    bench.spawn_part("gearbase", [0, 0, 0], fixed=True)
```

**Action dispatch** (`coral_pipeline/physics_gear/bt_exec.py`):

```
def _run_skill(bench, name: str, args: list[str]) -> dict[str, Any]:
    if name == "pick_up":
        return pick_up(bench, args[2])
    if name == "insert":
        return insert(bench, args[2], args[3])
    if name == "change_tool":
        return change_tool(bench, args[1], args[2])
    if name == "put_down":
        return put_down(bench, args[1], args[2])
    raise ValueError(f"no physics skill for {name}")
```

**Insert motion** (`coral_pipeline/physics_gear/skills.py`):

```
def insert(bench: Bench, gear: str, shaft: str) -> dict[str, Any]:
    arm = bench.arm
    assert arm is not None
    start = bench.step_index
    bench.screenshot(f"insert_{gear}_start")
    if bench.record:
        bench.record.command(
            {
                "action": "insert",
                "gear": gear,
                "shaft": shaft,
                "frame": start,
                "force_limit_n": bench.spec["dynamics"]["insertion_force_limit_n"],
            }
        )
    if shaft.startswith("gearbase_hole"):
        return _insert_in_hole(bench, gear, shaft, start)
    shaft_pos, _ = bench.pose_of(shaft)
    length = float(bench.spec["shaft"]["length_m"])
    tip_z = shaft_pos[2] + length / 2
    seat_z = tip_z - float(bench.spec["insert"]["seat_depth_m"])
    orientation = grasp_orientation(0.0)
    hover_z = tip_z + float(bench.spec["insert"]["approach_above_tip_m"])
```

**Engine** (`coral_pipeline/physics_gear/sim.py` · sha256 `9c6ac9f436de82826ea03e98578e83d8f7ee3ca6fd0036cc78aed5654e5214c8`): 240 Hz, POSITION_CONTROL, `p.connect(DIRECT)`.

```
"""240 Hz PyBullet bench. Joint motion uses POSITION_CONTROL only."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pybullet as p
import pybullet_data

from physics_gear.evidence import TreeRecord, probe_renderer
from physics_gear.meshes import ensure_meshes
from physics_gear.spec import neck_below_peg

HOME = (0.0, -0.4, 0.0, -2.0, 0.0, 1.7, 0.8)
HZ = 240
```

---

# 4. Product lines and scenario subset

Definition (`coral_pipeline/physics_gear/docs/LAMP_CHAIR_SPEC.md` · sha256 `2c9b2114915c46e946617d2483e976fa073677fb521a1ce0db6351495a033450`):

```
## 0. Sources

| input | path | what is read |
| --- | --- | --- |
| corpus | `btrace_outputs/closed_loop_120/scenarios/<id>/` | `clean_tree`, `faulted_tree`, `world_initial_clean`, `world_initial`, `scenario`, `mutation`, `oracle`, `provenance` |
| selection | `btrace_outputs/physics_audit/SELECTION_PROPOSAL.json` | `selected_54` |
| prior audit | `btrace_outputs/physics_audit/PHYSICS_AUDIT.md` | what exists today; two of its claims are corrected in §1.8 |
| poses | `kios-main/experiments/dualarm/mios_memory_backups/bu1.json`, `bu3.json` | `O_T_TCP`, the field `spec.py:94` already reads |
| bench | `physics_gear/config/geometry.yaml` | table, dynamics, jaw windows, finger geometry |
| robot | `pybullet_data/franka_panda/panda.urdf` | joint limits |

Product line is the prefix of `base_tree_id` before the first underscore,
the same definition `FAMILY_x_LINE.md` uses.

---

```

**selected_54** = 54 scenarios ({'LAMP': 18, 'GEAR': 18, 'CHAIR': 18}) from `closed_loop_120` via `coral_pipeline/btrace_outputs/physics_audit/SELECTION_PROPOSAL.json` · sha256 `58290fef0b1c12c3689a0eec5dd6d2d77182acfce7e8e5710c83db685a2cc0ef` · **transcribed**.

Ranking rule (transcribed): Deterministic, two stages. Ranks 1-3 (the picks) are the 3-subset of the cell that maximises, in order: distinct fault types, distinct base trees, base trees not yet used anywhere in the proposal, fault types not yet used anywhere in the proposal; ties broken by the tuple of scenario_ids. Inside the head, order is new-fault-type first, then new-base-tree, then scenario_id. Ranks 4..n (the replacements, in order) are then taken greedily, minimising (fault_type count already taken in the cell, base_tree count already taken in the cell, base_tree count already taken across the proposal, fault_type count already taken across the proposal, scenario_id). Cells are processed in the order LAMP, GEAR, CHAIR x the family list, and the proposal-wide counters carry across cells in that order.

Physically-reproducible test (recorded, applied later):

```
### The "physically reproducible" test to be applied later

A selected scenario counts as physically reproducible only if, on **every**
seed in the declared seed set:

1. the clean base tree run on the physics bench reaches root SUCCESS and the
   goal predicate is true under the physics grounding; **and**
2. the faulted tree reaches root FAILURE at the same node as the symbolic
   runner — same D1B node id (`bt:/...`), same node name, and the same index of
   the first failing tick — with no seed disagreeing.

The symbolic reference is `scenarios/<id>/prevalidation.json`, checks P0
(`clean_tree_succeeds`) and P1 (`mission_fails_on_faulted_tree`). This test is
recorded now and applied later; this document contains no physics result.
```

IDs → JSON `Q4.selected_54.ids`. Gear BT harness supports gear-line trees; Lamp/Chair L4 scenario loop not started (see `PHYSICS_LAMP_CHAIR_RESULTS.md`).

---

# 5. Recorded PyBullet runs

**Scenario BT evidence:** 69 run directories under `coral_pipeline/physics_gear/evidence/`; 8 canonical scenario×tree pairs (max seeds, then latest stamp). **Repaired runs: 0** (refused by `run_gear`). **computed**.

| scenario | tree | corpus matched | pb aggregate | n_ok/n | symbolic | symbolic artifact | physics result |
| --- | --- | --- | --- | ---: | --- | --- | --- |
| DM003 | clean | comparison_120 | SUCCESS | 20/20 | SUCCESS | `coral_pipeline/btrace_outputs/comparison_120/scenarios/DM003/prevalidation.json` · `e6d0d568cec5…` | `coral_pipeline/physics_gear/evidence/scenarios-DM003-clean-20261002T044125Z/result.json` · `85a842df6c1b…` |
| DM003 | faulted | comparison_120 | FAILURE | 0/20 | FAILURE | `coral_pipeline/btrace_outputs/comparison_120/scenarios/DM003/prevalidation.json` · `e6d0d568cec5…` | `coral_pipeline/physics_gear/evidence/scenarios-DM003-faulted-20261002T050644Z/result.json` · `2571535ae326…` |
| DM014 | clean | comparison_120 | SUCCESS | 1/1 | SUCCESS | `coral_pipeline/btrace_outputs/comparison_120/scenarios/DM014/prevalidation.json` · `dbebb12cdca6…` | `coral_pipeline/physics_gear/evidence/scenarios-DM014-clean-20261002T014131Z/result.json` · `8e631138e3c3…` |
| DM019 | clean | comparison_120 | SUCCESS | 20/20 | SUCCESS | `coral_pipeline/btrace_outputs/comparison_120/scenarios/DM019/prevalidation.json` · `3f43bbee374e…` | `coral_pipeline/physics_gear/evidence/scenarios-DM019-clean-20261002T044124Z/result.json` · `9ead4e4e891f…` |
| DM019 | faulted | comparison_120 | FAILURE | 0/20 | FAILURE | `coral_pipeline/btrace_outputs/comparison_120/scenarios/DM019/prevalidation.json` · `3f43bbee374e…` | `coral_pipeline/physics_gear/evidence/scenarios-DM019-faulted-20261002T050736Z/result.json` · `965a702a1939…` |
| DP002 | clean | closed_loop_120 | FAILURE | 0/1 | SUCCESS | `coral_pipeline/btrace_outputs/closed_loop_120/scenarios/DP002/prevalidation.json` · `a8c2470775f9…` | `coral_pipeline/physics_gear/evidence/scenarios-DP002-clean-20261002T053625Z/result.json` · `78e90d140e88…` |
| DP003 | clean | comparison_120 | SUCCESS | 1/1 | SUCCESS | `coral_pipeline/btrace_outputs/comparison_120/scenarios/DP003/prevalidation.json` · `cff3d6593ff2…` | `coral_pipeline/physics_gear/evidence/scenarios-DP003-clean-20261002T020605Z/result.json` · `4eec8cda4df6…` |
| DP007 | clean | None | FAILURE | 0/1 | SUCCESS | `coral_pipeline/btrace_outputs/comparison_120/scenarios/DP007/prevalidation.json` · `132c36402308…` | `coral_pipeline/physics_gear/evidence/scenarios-DP007-clean-20261002T051734Z/result.json` · `dd2358b378ab…` |

All run dirs (including superseded) → JSON `Q5.scenario_bt_runs.all_run_dirs`.

Non-scenario evidence dirs: arm-20261001T215218Z, arm-20261001T215258Z, assembly_checks, drop-20261001T213732Z, drop-20261001T214035Z, drop-20261001T214152Z, drop-20261001T214510Z, drop-20261001T214800Z, drop-20261001T214909Z, drop-20261001T214952Z, drop-20261001T215136Z, drop-20261001T220252Z, drop-20261001T223321Z, skill_checks.

Lamp/Chair instrument/skill JSONs: **37** files matching `coral_pipeline/btrace_outputs/physics/p6/LC_*.json` (not scenario BT rollouts) · **computed**.

---

# 6. Agreement (symbolic × PyBullet)

For each canonical (scenario_id, tree_input) with a recorded physics result.json: PyBullet outcome = SUCCESS if all seeds success, FAILURE if none, else MIXED. Symbolic outcome = prevalidation.json runtime_summary.clean|faulty.result from the corpus whose {which}_tree.json sha256 matches the evidence tree.json (comparison_120 for 7/8 pairs; closed_loop_120 for DP002 clean).

| symbolic \ pybullet | SUCCESS | FAILURE | MIXED |
| --- | ---: | ---: | ---: |
| SUCCESS | 4 | 2 | 0 |
| FAILURE | 0 | 2 | 0 |

Counts: {('SUCCESS', 'SUCCESS'): 4, ('FAILURE', 'FAILURE'): 2, ('SUCCESS', 'FAILURE'): 2} · n_trees=8 · **computed** · unit: trees · rows: symbolic · columns: pybullet.

Disagreeing trees (symbolic SUCCESS, pybullet FAILURE): DP002:clean, DP007:clean.

---

# 7. Handoff to the real robot

**Verdict: not stated.**

Searches: grep -rn RobotInterface|real.?robot|real.?hardware|frankx|deploy.*robot in coral_pipeline/physics_gear; grep physics_gear|pybullet.?valid in coral_pipeline/lamp_auto_pipeline; lamp_auto_pipeline/runner.py execute_real_kios_in_pybullet; peg_slot_demo stage_fault*_repair_pybullet.py RobotInterface; hero_swarm_demo stage6 dry-run / not real hardware

- `physics_gear`: no RobotInterface / hardware deploy.
- `lamp_auto_pipeline.execute_real_kios_in_pybullet` (`coral_pipeline/lamp_auto_pipeline/runner.py:563-584` · sha256 `6e7009d52ab78edc52c2e53d8a5d5aed067d12f769c422d4276c194bb72ef4cd`) opens `RobotInterface("127.0.0.1", 12000)` against a **local PyBullet MIOS server** — not physical hardware:

```
def execute_real_kios_in_pybullet(
    repaired_tree: Mapping[str, Any],
    initial_world_state: Mapping[str, Any],
    *,
    gui: bool = False,
    start_hold_seconds: float = 0.0,
    final_hold_seconds: float = 0.0,
) -> dict[str, Any]:
    """Execute through KIOS ActionNode/RobotCommand/MiosTaskFactory over WebSocket."""
    import py_trees
    from kios_bt.bt_factory import BehaviorTreeFactory
    from kios_bt.bt_stewardship import BehaviorTreeStewardship
    from kios_robot.robot_interface import RobotInterface
    from kios_world.world_interface import WorldInterface

    py_trees.logging.level = py_trees.logging.Level.ERROR
    scene, documents = _build_recorded_scene()
    with _PyBulletServerThread(
        gui=gui, start_hold_seconds=start_hold_seconds
    ) as server:
        robot = RobotInterface("127.0.0.1", 12000)
        robot.setup_scene(scene)
```

No code found that gates sending a tree to physical hardware on physics_gear / PyBullet validation success.

---

Stop. Files written: `THESIS_PULL_08.json`, `THESIS_PULL_08.md`.
