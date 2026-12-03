# Folders left out

A folder is listed when it is a top-level tree in the source checkout and
the paper traces did not need it. Physics code that the optional re-roll
imports is included even though the table command only reads logs.

| folder | reason |
| --- | --- |
| `coral_pipeline/hero_swarm_demo/` | Patrol demo. Not imported by any HO-120 entry. |
| `coral_pipeline/peg_slot_demo/` | Peg-in-slot demo. Not imported. |
| `coral_pipeline/lamp_auto_pipeline/` | Earlier lamp capture pipeline. Not imported. |
| `coral_pipeline/mock_mios/` | PyBullet backend demo and the TikZ hero drawing. The drawing is a schematic, not an HO-120 measurement. Not required to recompute a number. |
| `coral_pipeline/tier_b_gear002/` | Single-scenario gear study. Not imported. |
| `coral_pipeline/semantic_narration/` | Not imported. |
| `coral_pipeline/synthetic_BT_*` and `synthetic_bt_*` | Older stress suites. Not imported. |
| `coral_pipeline/physics_gear/evidence/` | About 23 GB of earlier physics evidence. HO-120 reads `heldout_paper/raw/physics/`. |
| `coral_pipeline/btrace_outputs/physics/` | About 9.9 GB of earlier TL-B media. Not read by `p6_analyze.py`. |
| `coral_pipeline/btrace_outputs/h_flag_eval/` | Flag-search runs, about 43 GB. Not read. |
| `coral_pipeline/btrace_outputs/repair_ext/` | Historical task copies. The paper uses `btrace_outputs/final/`, which is included. |
| `coral_pipeline/btrace_outputs/sealed60_*`, `v13_benchmark_120/` run trees, `comparison_120/`, `g1g2_regression_v1/`, `baselines/` (the old tree), `closed_loop_v1/` | Development or prototype artefacts the HO-120 scorers did not open. |
| `kios-main/.venv`, `kios-main/pic`, `kios-main/wandb`, and the rest of `kios-main/experiments` | The virtualenv is replaced by `requirements.txt`. Pictures, wandb logs, and extra experiments were not opened. Two pose files the simulator spec names are included: `experiments/dualarm/mios_memory_backups/bu1.json` and `bu3.json`. |
| `kios-main/kios_bt_planning` and `kios-main/data` | Included. Listed here only so the excluded siblings are not confused with them. |
| Repository root `BTPG/`, `BehaviorTreeDev/`, `DataSim/`, `final/`, `verification/`, `THESIS_EVIDENCE_PACKAGE/` | Other checkouts and thesis notes. The paper's `final/` code is `coral_pipeline/btrace_outputs/final/`. |
| `physics_gear` full-contact benches (`p4`/`p5`/`p6` run scripts at the package root that are not imported) | The HO-120 selector uses `sim_tl` and `tlb`. Those are included. The older bench drivers are not on the trace. |

`lc/` is included because it is inside the frozen simulator tag and the
physics package imports it.
