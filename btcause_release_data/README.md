# BTCause data bundle

The paper numbers are recomputed from `btcause_release/` alone. This
bundle does not add a file the scorers read.

Left in the source checkout, and not packed here, because they are not
inputs to those scorers:

| source path | size (approx.) | needed for |
| --- | --- | --- |
| `coral_pipeline/physics_gear/evidence/` | 23 GB | earlier physics studies, not HO-120 Table III |
| `coral_pipeline/btrace_outputs/physics/` | 9.9 GB | TL-B videos and frames. Re-rendering those videos needs this tree. The HO-120 agreement number does not. |
| `coral_pipeline/btrace_outputs/h_flag_eval/` | 43 GB | flag-search runs outside the paper |
| `coral_pipeline/btrace_outputs/repair_ext/` | 19 GB | historical task copies |

HO-120 rollout logs (about 57 MB) and the scenario corpus are inside
`btcause_release/`.

`MANIFEST.json` records that this directory contains only this README
and the manifest.
