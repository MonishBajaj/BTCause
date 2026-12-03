# Physics

The simulator package is `coral_pipeline/physics_gear/`, tag `tl-frozen-v2`
in the source repository. This release copies `sim_tl/`, `tlb/`, `tlb_loop/`,
`config/`, `lc/`, `meshes/`, and `tests/`. It does not copy `evidence/`
(about 23 GB of earlier studies).

## What is physical and what is task-level

`sim_tl/` is the PyBullet task-level simulator: objects, grasps, and mating
are updated from the behavior-tree action, with geometry from
`config/geometry.yaml` and meshes under `meshes/`. It is not a full-contact
benchmark. `lc/` is the earlier lamp/chair scene code kept because the frozen
tag includes it. The HO-120 paper's 54 scenarios are chosen by
`heldout_paper/scripts/p0_select_physics.py` (metadata only): 15 scenarios
the simulator cannot run faithfully are excluded first.

## How the paper number is produced

`heldout_paper/scripts/p6_analyze.py` reads the stored rollout log
`heldout_paper/raw/physics/rollouts/rows.jsonl` and the per-scenario captures,
then scores each capture with the same diagnosis scorer as Step 1.
`make reproduce_physics_agreement` runs that. It does not start PyBullet.

## How to re-run the simulator

```bash
export PYTHONPATH=coral_pipeline
export BTCAUSE_PHYSICS_PYTHON=python
coral_pipeline/heldout_paper/scripts/p6_run.sh
```

That is the optional full re-roll (760 rollouts and 54 captures). Runtime is
hours, not the 25-second table rebuild. Assets are the meshes, URDFs, and
`config/geometry.yaml` in this package.
