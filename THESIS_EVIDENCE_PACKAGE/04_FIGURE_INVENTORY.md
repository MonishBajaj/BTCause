# 04 — Figure inventory

No bar chart, ablation plot, or results PDF was found for the 120-scenario tables. Those comparisons exist as Markdown tables. Copies below are the files actually present. Dimensions were read with Pillow while copying; see `FIGURE_ASSETS/PNG_DIMENSIONS.txt`.

Classification: **schematic** (drawn, not a measured plot), **experimental still** (image written by a run), **tree rendering** (layout of a corpus tree).

## Files copied into `FIGURE_ASSETS/`

| package path | source | pixels or type | what it shows | data | kind | suggested section | attribution |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `hero/hero_figure_600dpi.png` | `coral_pipeline/mock_mios/demo_video/hero_figure_600dpi.png` | 3769×919 RGB | Four panels: failed `hold(left_hand, parallelgripper)`, BTCause suggests `REMOVE_NODE`, KIOS repair, success | Matches DP018's subject. The PNG is a TikZ drawing, not a trace dump. | schematic | Introduction | Repository figure. No external copyright notice in the TeX. |
| `hero/hero_figure.pdf` | same directory | PDF | Vector of the same drawing | same | schematic | Introduction | same |
| `hero/hero_figure.tex` | same | TeX | Source. `\btrace` = BTCause | same | schematic | methods figure caption | same |
| `hero/hero_crop_1_failure.png` | `hero_crop_1_failure.png` | 686×340 | Crop of the failure panel | same | schematic | Introduction | same |
| `hero/hero_crop_2_diagnosis.png` | `hero_crop_2_diagnosis.png` | 860×590 | Crop of the diagnosis panel | same | schematic | Method | same |
| `hero/hero_crop_3_repair.png` | `hero_crop_3_repair.png` | 754×350 | Crop of the repair panel | same | schematic | Repair | same |
| `base_trees/GEAR_R05.svg` | `btrace_outputs/base_tree_figures/svg/GEAR_R05.svg` | SVG | Clean base tree used by DP009 | Corpus tree `GEAR_R05`, not the faulted tree | tree rendering | Running example | Generated from the corpus. 27 SVGs exist; only two were copied. |
| `base_trees/LAMP_R00.svg` | `.../LAMP_R00.svg` | SVG | Clean base tree used by DP001 | `LAMP_R00` | tree rendering | Optional second example | same |
| `physics_screenshots/lc_lamp_spawn.png` | `btrace_outputs/physics/p6/screenshots/lc_lamp_spawn.png` | PNG, see dimensions file | Lamp scene at spawn | Lamp/chair physics work, not the 120-scenario diagnosis | experimental still | Physics setup | `[GAP: camera, seed, and commit for these four PNGs were not re-derived.]` |
| `physics_screenshots/lc_lamp_goal.png` | `lc_lamp_goal.png` | PNG | Lamp at a goal pose | same | experimental still | Physics | same gap |
| `physics_screenshots/lc_chair_spawn.png` | `lc_chair_spawn.png` | PNG | Chair at spawn | same | experimental still | Physics | same gap |
| `physics_screenshots/lc_chair_goal.png` | `lc_chair_goal.png` | PNG | Chair at a goal pose | same | experimental still | Physics | same gap |
| `physics_tlb_examples/DP001_hybrid_A_rep1_r0_execution.png` | `btrace_outputs/physics/tlb/loop_media/DP001/hybrid/A/rep1/r0_execution.png` | PNG | TL-B execution overlay, DP001 hybrid policy A, repetition 1, round 0 | TL-B loop media. Round 0 is the faulted execution in that protocol. | experimental still | Physics case | Cite `PHYSICS_RESULTS_TL_B.md` and the media path. |
| `physics_tlb_examples/DP001_hybrid_A_rep1_r1_execution.png` | sibling `r1_execution.png` | PNG | Same loop, round 1 | TL-B | experimental still | Physics repair | same |
| `physics_screenshots/patrol_faulty_final.png` | `hero_swarm_demo/captures/patrol_dry_run_visuals/faulty/patrol_faulty_final.png` | 720×720 | Patrol dry-run final frame | Swarm demo, not KIOS assembly and not a BTCause diagnosis result | experimental still | Out of scope for the main claims, or a portability aside | Demo capture. Do not caption it as a paper result. |

## Present in the repo and not copied

| asset | why it was left in place |
| --- | --- |
| Other 25 base-tree SVGs under `coral_pipeline/btrace_outputs/base_tree_figures/svg/` | Same generator. Copy more only if a figure needs that tree. Index: `svg/index.html`. |
| `coral_pipeline/btrace_outputs/physics/tlb/` media: 6083 png/mp4 files under the physics tree at inventory time | Too large to duplicate. Representative DP001 stills were copied. Contact sheets and videos remain at `loop_media/<scenario>/`. |
| `mock_mios/demo_video/segment_*.mp4` and `btcause_repair_loop_demo_anonymous.mp4` | Demo video, not a measured results figure. |
| `mock_mios/insert_blocking_precondition_pybullet_*.mp4` | Early PyBullet clips for one fault pattern. Not the TL-B 17-scenario protocol. |
| `hero_swarm_demo` frame directories | Hundreds of patrol frames. One final frame was copied as a pointer. |
| `step7_replay.html` under historical 42-scenario runs | Stage 7 was **skipped** on the headline `closed_loop_120_run`. Those HTML files are not the headline ledger. |
| Synthetic stress SVGs `synthetic_bt_used.svg` and `stress*_bt_used.svg` | Inputs to the older MERIT stress suite, not `closed_loop_120`. |

`[GAP: gear-assembly PyBullet screenshots for DM003 / DP002.]` Pull 08 records JSON results, not images, for those runs.

## Requested figures that do not exist as plots

For each, the writer can draw a schematic or a chart **only** from the cited table. Do not invent bar heights.

| requested figure | specification |
| --- | --- |
| 1. System architecture | Draw the stage table in `02_SYSTEM_ARCHITECTURE.md`. Mark stages 7 and 9b as not run. Two tracks merge at stage 14. |
| 2. Failure with an upstream root | Use DP009: failed node `precondition: hold(left_hand, outwardgripper)`; oracle `selector: change_tool(left_hand, clampgripper, outwardgripper)`. Tree outline in `05` and pull 05 K2. Base rendering: `GEAR_R05.svg` is the **clean** tree; the faulted tree deletes the change-tool branch (`DP009_oracle.json` note). |
| 3. Requirement / dependency graph | `[GAP: no exported graph image.]` Build from `closed_loop_120_run/diagnosis/raw_btrace/DP009/step10_requirement_graph.json` if that file is plotted later. Do not hand-draw edges that are not in the JSON. |
| 4. Evidence ledger | `[GAP: no ledger figure.]` Excerpt DP009 `step14_causal_evidence_ledger.json` and the selection trace in pull 06. |
| 5. Counterfactual and replay | `[GAP: no replay screenshot for DP009.]` Stage 7 HTML was not produced for this run. Describe the recorded validation method `MULTI_STEP_CONTRACT_SIMULATION` and the three AC1∧AC2 hypotheses in pull 06. |
| 6. Diagnosis comparison | Bar chart from section A of `03`. Heights: M0 14, M1 0, M2 14, B1 10, B2 0, B1P 10, BTCause 84, denominator 120, strict. |
| 7. By fault family | Grouped bars from the family table in `03` section D. BTCause series: 17, 16, 15, 4, 17, 15 over 20. |
| 8. Repair coverage and blocking reasons | Flags-off: 50 applicable, 46 V3, 70 blocked with the reason table in pull 04 A3 (22+12 correct among the 34). z345: 79 / 73 / 41 blocked. Separate panels. |
| 9. Addressed versus sidestepped | Two bars per configuration: goal reached and V3-addressed, from `03` section H. |
| 10. Ablation | Only the z345 applier stack and the action-naming C3 pairs are real comparisons. Label them as repair-applier and model-naming comparisons. |
| 11. Computational efficiency | `[GAP: no runtime plot.]` The only sealed resource table is closed-loop tokens and USD in `03` section G. |
| 12. PyBullet setup | Use the four `lc_*` screenshots for lamp/chair spawn and goal, and the DP001 TL-B overlays for an executed repair loop. Caption the 480/480 result only from `PHYSICS_RESULTS_TL_B.md`, and state that 36/48 deployed trees were identical to the clean tree. |

Demo MP4 files are illustrative. They are not a substitute for the TL-B stills when the claim is the 17-scenario physics protocol.
