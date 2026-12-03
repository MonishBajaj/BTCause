# Reproduce each paper element

Commands are from the release root. Outputs land in `out/` when you use
`make reproduce`, and in `coral_pipeline/heldout_paper/step*/` for a single
target. Expected values are the HO-120 18-flag numbers.

| paper element | command | output | expected |
| --- | --- | --- | --- |
| Diagnosis (abstract, Table I, BTCause row) | `python -m experiments.reproduce_all diagnosis` | `step1/DIAGNOSIS_18FLAG.json` | correct 91, wrong 1, UNKNOWN 17, MULTIPLE 11, precision 0.9891, accuracy 0.7583 |
| Baselines (Table I) | `python -m experiments.reproduce_all baselines` | `step2/BASELINES.json`, `step4/PER_FAMILY_TYPE.json` | failed node 14/120, status but-for 0/120, LLM diagnoser 14/120, earliest gap 10/120, predicate variant 10/120, parameter mismatch 0/120. McNemar p ≈ 1.1e-19. Chair 33/40, Gear 28/40, Lamp 30/40 |
| Controls | `make reproduce_controls` | `step3/CONTROLS.json` | new controls 0/18 BTCause causes, 18/18 LLM causes; original controls the same |
| Repair (Table II) | `make reproduce_table2` | `step5/REPAIR.json` | typed: edits 95, fault removed 91, sidesteps 4, behaves like clean 82, completion 0.8819, model calls 0. Model-only fault removed 62.0. One-shot 94.7. Loop (18-flag diagnosis) 98.3. Loop (canonical) 98.0 |
| Physics agreement (Table III) | `make reproduce_physics_agreement` | `step6/PHYSICS.json` | 54 scenarios, 760 rollouts, clean all succeed 54, faulted all fail 54, same cause and bucket 53, repaired all succeed 44 |
| Running examples (Fig. 2) | `python -m experiments.reproduce_all examples` | `step7/EXAMPLES.json` | HO-DP10 selected `Present(change_tool)=FALSE`; HO-ST17 `WRAP_INVERTER` sidestep |
| Robustness | `python -m experiments.reproduce_all robustness` | `step8/ROBUSTNESS.json` | 2040 step files identical; loose matcher BTCause 77 (strict 91); accuracy CI [0.6822, 0.8279] |
| Results write-up | `python -m experiments.reproduce_all results` | `heldout_paper/RESULTS.md` | same numbers as above. The protocol commit tokens are this release's commit, not the original hashes |
| Diagnosis-guided repair (Step 9) | stored scores | `heldout_paper/step9/STEP9.json`, `REPORT_ho138.json` | D1 on S: goal 82, V3 78 (n 82). AN-listed goal all-5 67, V3 66. AN-free 60 / 53. AN-nodiag 24 / 24. Scored calls 2170 |
| Fig. 3 | stored file | `btrace_outputs/heldout120/analysis/figures/F3_closed_loop_success.pdf` | redraw is blocked by `ho120/holib.py` freeze check (see README) |
| Fig. 1 trees | `coral_pipeline/ho120/render.py` | DOT/PNG next to the caller | needs Graphviz `dot` |
| One scenario | `python -m btcause.diagnose HO-DP10` | `out/diagnosis/scen/HO-DP10` | promotes `H1:MISSING_BEHAVIOR_CANDIDATE` |

`make reproduce` runs diagnosis, baselines, controls, repair, examples,
robustness, physics agreement, and the results writer, then checks the
headline counts.

A full physics re-roll is `coral_pipeline/heldout_paper/scripts/p6_run.sh`.
It is optional. The agreement numbers above are computed from the stored
rollout log `heldout_paper/raw/physics/rollouts/rows.jsonl` and the captures.
