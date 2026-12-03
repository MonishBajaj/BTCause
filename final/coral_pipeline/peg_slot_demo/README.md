# Peg / slot symbolic demo (KIOS ActionNodeSim)

Opt-in demo under `coral_pipeline/peg_slot_demo/`. Nothing outside this
directory imports it.

## What it is

A **clean 3-peg / 3-slot** KIOS symbolic tree (`peg_red→slot_red`, …) plus
planted fault variants matching the paper taxonomy families:

| ID | Family | Mechanism |
|---|---|---|
| Base | — | Equip peggripper via `change_tool`, then SUCCESS |
| Fault #1 | STRUCTURAL | Orphan `seating_confirmed(peg_green)` before green insert |
| Fault #2 | DEPENDENCY | Delete unique `change_tool` equip producer |
| Fault #3 | PARAMETER_GROUNDING | Red insert grounded to `slot_blue` (timeout) |
| Fault #4 | RUNTIME_BEHAVIOR / EXECUTION_FAILURE | `BlockActionFault` on blue insert |
| Fault #5 | INITIAL_STATE | Wrong tool (`parallelgripper`) on hand at t=0 |

## Deviations forced by existing conventions

1. **KIOS naming, not bare `insert_peg_blue` action nodes.** Leaves are
   `action: insert(left_hand, peggripper, peg_blue, slot_blue)`. Human
   alias `insert_peg_blue` lives on the color selector / contracts /
   ground-truth labels. `BlockActionFault` matches the **grounded
   signature** (same as `block_screw` matching `screw(...)`).
2. **Selector + lasting `target:` per color**, not a memory Sequence of
   raw actions. `build_symbolic_tree` builds Sequences with
   `memory=False`; without lasting targets, completed colors re-enter
   and fail on cleared preconditions.
3. **Structural fault is a KIOS `precondition:` leaf**, not a custom
   py_trees Behaviour like hero `HeadingConfirmedCondition`. Same orphan-
   require idea; ConditionNode checks the world for a never-written fact.
4. **Leading `change_tool(clamp→peg)`** on the clean tree (lamp pattern)
   so Fault #2 can delete a *unique* producer. Sibling `pick_up`s alone
   pollute schema-level producer tracing. Clean world starts holding
   `clampgripper`; Fault #5 uses `parallelgripper` so it stays
   INITIAL_STATE (not the same tip as #2).
5. **Fault #3 terminates as timeout**, not root FAILURE: `ActionNodeSim`
   commits effects then stays RUNNING while lasting
   `target: is_inserted_to(peg_red, slot_red)` never holds — same shape as
   lamp `wrong_action_place_for_screw`. Diagnosis for #3 keeps `target:`
   nodes in the trace (other faults still exclude them) so the unmet goal
   surfaces as `PARAMETER_GROUNDING_MISMATCH` /
   `Parameter(insert,part2)=slot_blue`, not `BEHAVIOR_SUBSTITUTION`
   (schema stays `insert`).

## Run

```bash
cd /path/to/RE-BT-Espresso-main
KIOS_DATA_DIR=kios-main/data \
PYTHONPATH=coral_pipeline:kios-main/kios_bt_planning \
  kios-main/.venv/bin/python -m peg_slot_demo.base_tree

KIOS_DATA_DIR=kios-main/data \
PYTHONPATH=coral_pipeline:kios-main/kios_bt_planning \
  kios-main/.venv/bin/python -m peg_slot_demo.faults

# Diagnosis (thin wrapper → run_btrace_on_kios_trace; artifacts under captures/)
KIOS_DATA_DIR=kios-main/data \
PYTHONPATH=coral_pipeline:kios-main/kios_bt_planning \
  kios-main/.venv/bin/python -m peg_slot_demo.diagnose

# Five-fault regression (diagnosis → repair → PyBullet; drift vs ground truth)
KIOS_DATA_DIR=kios-main/data \
PYTHONPATH=coral_pipeline:kios-main/kios_bt_planning:. \
  kios-main/.venv/bin/python -m peg_slot_demo.run_all_peg_slot_faults
# Re-score latest captures only: add --skip-existing
# Subset: --only 1,4,5
```

`diagnose.py` is the peg/slot equivalent of Hero Stage 4, but calls the
real KIOS path (`KiosBehaviorContractProvider` + `absent_state_means="FALSE"`)
via `run_btrace_on_kios_trace` — it does not re-wire Steps 9–16 by hand.

Tests:

```bash
KIOS_DATA_DIR=kios-main/data \
PYTHONPATH=coral_pipeline:kios-main/kios_bt_planning \
  kios-main/.venv/bin/python -m pytest coral_pipeline/peg_slot_demo/tests -q
```
