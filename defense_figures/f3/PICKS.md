# F3 scenario picks

- **DP018.** Removes the planted guard with REMOVE_NODE and no model call on the frozen deterministic arm.
  - diagnosis: `coral_pipeline/btrace_outputs/final/diagnosis/diag_frozen/raw_btrace/DP018`
  - repair: `coral_pipeline/btrace_outputs/final/arms/frozen/scenarios/DP018/D1`
- **ST017.** Sidestep: WRAP_INVERTER reaches the goal and the fault-removal check rejects it.
  - diagnosis: `coral_pipeline/btrace_outputs/final/diagnosis/diag_frozen/raw_btrace/ST017`
  - repair: `coral_pipeline/btrace_outputs/final/arms/frozen/scenarios/ST017/D1`
- **HO-RT06.** The one strict-WRONG held-out diagnosis (effect_realization / null_effect).
  - diagnosis: `coral_pipeline/btrace_outputs/heldout120/v1_2_18flag/diagnosis/ho18/raw_btrace/HO-RT06`
  - repair: `coral_pipeline/btrace_outputs/heldout120/v1_2_18flag/arms/frozen/scenarios/HO-RT06/D1`
- **HO-DM11.** First timeout_duration held-out scenario whose strict bucket is UNKNOWN.
  - diagnosis: `coral_pipeline/btrace_outputs/heldout120/v1_2_18flag/diagnosis/ho18/raw_btrace/HO-DM11`
  - repair: `coral_pipeline/btrace_outputs/heldout120/v1_2_18flag/arms/frozen/scenarios/HO-DM11/D1`
- **HO-RT13.** First drop_object_loss held-out scenario whose strict bucket is MULTIPLE.
  - diagnosis: `coral_pipeline/btrace_outputs/heldout120/v1_2_18flag/diagnosis/ho18/raw_btrace/HO-RT13`
  - repair: `coral_pipeline/btrace_outputs/heldout120/v1_2_18flag/arms/frozen/scenarios/HO-RT13/D1`
