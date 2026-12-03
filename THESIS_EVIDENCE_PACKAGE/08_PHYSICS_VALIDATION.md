# 08 — Physics validation

Two different physics efforts exist. They must not be described as one completed study.

## A. Gear harness inspected in `THESIS_PULL_08` (2026-10-19)

Package: `coral_pipeline/physics_gear/`. Entry `run_gear.run` refuses any tree that is not `clean` or `faulted`:

```python
if which not in {"clean", "faulted"}:
    raise RuntimeError("only clean or faulted; repaired trees are not run")
```

That quote is from pull 08's transcription of `run_gear.py`. Pull 08's file hash for `run_gear.py`: `59966901ba18a2d63635fa91e0c6bdd29d4de98b24a73df7ef860c9d2b13580a`.

Recorded scenario BT runs in that pull (unit: canonical scenario×tree pairs): 8. Repaired runs: **0**.

| scenario | tree | physics aggregate | seeds ok | symbolic |
| --- | --- | --- | --- | --- |
| DM003 | clean | SUCCESS | 20/20 | SUCCESS |
| DM003 | faulted | FAILURE | 0/20 | FAILURE |
| DM014 | clean | SUCCESS | 1/1 | SUCCESS |
| DM019 | clean | SUCCESS | 20/20 | SUCCESS |
| DM019 | faulted | FAILURE | 0/20 | FAILURE |
| DP002 | clean | FAILURE | 0/1 | SUCCESS |
| DP003 | clean | SUCCESS | 1/1 | SUCCESS |
| DP007 | clean | FAILURE | 0/1 | SUCCESS |

Agreement computed in the pull: 4 symbolic-SUCCESS/physics-SUCCESS, 2 symbolic-FAILURE/physics-FAILURE, 2 disagreements (DP002 clean, DP007 clean). No BTCause diagnosis was run on those physics traces in that pull. No repaired tree was executed. Lamp/chair scenario loops had not been started in that document; 37 `LC_*.json` instrument files were counted separately.

Status of this harness: **working simulation code, partial gear execution, not a causal-repair validation.**

## B. Task-level simulator TL-B (later report)

Authoritative write-up: `coral_pipeline/physics_gear/docs/PHYSICS_RESULTS_TL_B.md`, copied to `DATA_EXPORTS/tables/PHYSICS_RESULTS_TL_B.md`. Protocol: `docs/TL_B_PROTOCOL.md`. Row sheet: `coral_pipeline/btrace_outputs/physics/tlb/analysis/MASTER_RESULTS.csv` (copied; hash in `COPY_MANIFEST.csv`). The report says it was read from that CSV and from validation records, and that analysis v1.1 (2026-10-23) did not rerun the simulator.

This package **transcribes the report's headline**. It does not recompute the 480 and 238 counts from the CSV.

| claim in the report | value | unit |
| --- | --- | --- |
| Scenarios in the slice | 17 | one per family × product line, except RUNTIME×LAMP `not_covered` |
| Open-loop rollouts | 790 | seeds 0–9 |
| Clean success | 140/140 | runs |
| Faulted success | 0/170 | runs |
| Repaired success | 480/480 | runs, 48 deployed arm-legs |
| Deployed trees identical to the clean tree | 36 of 48 | trees; 360/360 runs |
| New repairs (tree differs from clean) | 12 | trees; 120/120 runs |
| Of those 12, structural difference beyond node names | 4 | trees, as stated in the report |
| Closed loops | 238 | det 34; LLM 102; hybrid 102 |
| Rounds / new physics rollouts | 528 / 264 | |
| gpt-4o calls / tokens | 199 / 1,461,366 | |
| Diagnosis of physics evidence equals symbolic diagnosis | 17/17 | scenarios, S3L.1 |
| Symbolic validation agrees with the simulator on repaired rounds that ran | 245/251 | the 6 exceptions are IS003, LLM mode |
| Hybrid loop success | 51/51 policy A and 51/51 policy B | loops |
| Pure LLM | 46/51 and 48/51 | failures: 6 parse errors, 2 physics failures |
| Deterministic loops | 15/17 both policies | 4 declined |

The report's own caveat: internal counterfactual replays, the hybrid typed-edit fall-through, and gates A–C stay symbolic. Only the acceptance decision and the failure evidence are physical. "Not all of BTCause runs on physics."

Scenario list in the coverage table: ST001, ST003, ST002, DP017, DP001, DP005, SM002, SM001, SM003, RT017, RT019, IS001, IS005, IS003, DM006, DM010, DM002. RUNTIME×LAMP has no scenario because RT003, RT007, RT011, and RT015 had every arm rejected.

Media: the report says videos and contact sheets exist for every scenario leg. This package confirmed files under `coral_pipeline/btrace_outputs/physics/tlb/loop_media/` (thousands of png/mp4 files) and copied two DP001 overlays. It did not open every video.

Status: **a completed task-level physics study of a 17-scenario slice, with an important identical-to-clean majority.** It is not a 120-scenario physics replication, and it is not evidence that a novel repair was physically validated for every symbolic success.

## C. Other physics-related code

| path | status |
| --- | --- |
| `lamp_auto_pipeline` `execute_real_kios_in_pybullet` | Opens `RobotInterface("127.0.0.1", 12000)` against a local PyBullet server (pull 08). Not a physical robot. |
| `physics_gear` hardware deploy | Pull 08 found no `RobotInterface` hardware path. |
| `peg_slot_demo`, `hero_swarm_demo` | Demos. Swarm patrol frames are not KIOS assembly results. |
| Gear requirements | `coral_pipeline/physics_gear/requirements.txt`: `pybullet==3.2.7`, plus trimesh, numpy, PyYAML, Pillow, shapely, manifold3d. No version pins on the unpinned lines. |

## What is only designed

- Using physics as the only counterfactual engine inside BTCause. The TL-B report says counterfactuals remain symbolic.
- Gating a physical-robot deployment on these results. No such gate was found.
- A physics result for DP009 or DP018. They are not in the TL-B coverage table.
