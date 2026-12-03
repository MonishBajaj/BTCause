# RELEASE_INVENTORY

Paper: BTCause draft v5.1 on the HO-120 corpus (120 planted faults). The manuscript
`.tex` is not in this tree. Every number the experiment records for that draft is
in `coral_pipeline/heldout_paper/RESULTS.md`, produced by
`heldout_paper/scripts/make_results.py` from the step JSON files below. Table and
figure numbers follow that file plus the figure scripts that exist.

Code tag: `btcause-frozen-ho` = `90ebb671fc2d39e602ca1ba0be922e51361df1c8`
(coral_pipeline). HEAD when this inventory was written:
`3ad92f3ba32561260897a9a960b7869dd438ff48` (held-out experiment scripts and reports
only; freeze check excludes `ho120/`, `heldout_paper/`, `docs/HO120_*`).

Simulator tag: `physics_gear` `tl-frozen-v2`. HEAD when inventoried:
`071bdbb85840fe3f0723f3aff487d139ab131ab9`.

Flag records:

| name | flags | file |
| --- | --- | --- |
| 18-flag frozen stack | 71 | `btrace_outputs/final/arms/frozen/scenarios/DM006/D1/attempt_1/flags.json` |
| closed_loop_120 LA (model-only) | 53 | recorded on the pure-LLM loop arms (LA record; `BTRACE_CORPUS_ROOT` excluded from comparisons) |
| z345 (Step 9 only) | z345 stack | development `action_naming_120` / HO-120 `open_loop_raw/det` flag files |

Paths below are relative to `coral_pipeline/` unless noted. `REPO` is
`RE-BT-Espresso-main`.

## How to read a row

- **Result files** — what the paper number is read from.
- **Entry** — command, run from `coral_pipeline/` with `kios-main/.venv/bin/python`
  unless noted. Replay: these scoring entries read saved artefacts; they do not
  call a model.
- **Imports** — filled by S1 (`TRACE/`). Static cone is listed so the row is usable
  before the trace.
- **Data** — corpus, controls, flags, prompts, caches, simulator assets.
- **Config** — tag and flag record.

## Abstract

Headline counts copied into the abstract from Steps 1, 2, 5 and 6.

| item | result file | entry | data | config |
| --- | --- | --- | --- | --- |
| Diagnosis 91 correct, 1 wrong, 17 UNKNOWN, 11 MULTIPLE; precision 91/92 = 98.9%; accuracy 91/120 = 75.8% | `heldout_paper/step1/DIAGNOSIS_18FLAG.json` | `s1_diagnosis.py btrace_outputs/heldout120/v1_2_18flag/diagnosis/ho18/raw_btrace DIAGNOSIS_18FLAG` | diagnosis step JSON; HO-120 oracles and trees | 18-flag, tag `btcause-frozen-ho` |
| Repair: typed 91 fault-removed / 82 behave-like-clean / completion 88.2%; loop 98.3 / 87.7 / 91.7% | `heldout_paper/step5/REPAIR.json` | `s5_tables.py` | column JSON under `heldout120/v1_2_18flag/` and `paper_tables/` | 18-flag typed; LA flags for model-only |
| Physics agreement 53/54 | `heldout_paper/step6/PHYSICS.json` | `p6_analyze.py` | `heldout_paper/raw/physics/` rollouts and captures | `tl-frozen-v2`, 18-flag rescore |

`make_results.py` only formats these JSON files into `RESULTS.md`.

## Fig. 1 — system / tree

No single “Fig. 1” script is named in the manuscript (the `.tex` is absent).
The tree-export path the paper figures use is:

| piece | result | entry | imports (static) | data |
| --- | --- | --- | --- | --- |
| Behavior-tree rendering (DOT/PNG) | PNG next to the caller; graphviz `dot` | `ho120/render.py` (`tree_dot`, `render`) | `ho120/treeops.py` | scenario `clean_tree.json` / `faulted_tree.json` |
| Base-tree SVG set | `btrace_outputs/base_tree_figures/svg/*.svg` | generator not re-run for HO-120; SVGs are stored | — | 27 base trees |
| Schematic hero (TikZ, not a measured plot) | `mock_mios/demo_video/hero_figure.tex` | hand-written TeX | — | illustrates DP018-style repair; not an HO-120 measurement |

## Fig. 2 — running example

Step 7 exports the two examples the paper narrates (HO-DP10 correct with a
deferred cause; HO-ST17 sidestep).

| result | entry | data |
| --- | --- | --- |
| `heldout_paper/step7/EXAMPLES.json` | `s7_examples.py` | `v1_2_18flag/diagnosis/ho18/raw_btrace/{HO-DP10,HO-ST17}/step13*.json`, `step16*.json`; typed-repair arm files; loop run records |

## Fig. 3 — closed-loop success

`ho120/s6_figures.py` writes `F3_closed_loop_success.png/pdf` (and F1, F2, F4–F7)
from `btrace_outputs/heldout120/analysis/MASTER_RESULTS.csv`.

| result | entry | imports | data | config |
| --- | --- | --- | --- | --- |
| `btrace_outputs/heldout120/analysis/figures/F3_closed_loop_success.{png,pdf}` | `python ho120/s6_figures.py` | `ho120/holib.py`, `ho120/s6_data.py`, `ho120/stats.py`, `ho120/rules.py`, matplotlib | `MASTER_RESULTS.csv`, development reference tables | calls `holib.freeze_check` (git tag `btcause-frozen-ho`) |

F1–F7 are the measured plots. F3 is the closed-loop panel.

## Table I — diagnosis vs baselines (Steps 1–2)

| method | correct | wrong | UNKNOWN | MULTIPLE | precision | accuracy |
| --- | --- | --- | --- | --- | --- | --- |
| BTCause | 91 | 1 | 17 | 11 | 98.9% | 75.8% |
| failed node M0 | 14 | 106 | 0 | 0 | 11.7% | 11.7% |
| status but-for M1 | 0 | 3 | 117 | 0 | 0.0% | 0.0% |
| LLM diagnoser M2 | 14 | 106 | 0 | 0 | 11.7% | 11.7% |
| earliest gap B1 | 10 | 79 | 31 | 0 | 11.2% | 8.3% |
| earliest-gap predicate B1P | 10 | 79 | 31 | 0 | 11.2% | 8.3% |
| parameter mismatch B2 | 0 | 0 | 120 | 0 | — | 0.0% |

| result | entry | code | data | config |
| --- | --- | --- | --- | --- |
| `heldout_paper/step1/DIAGNOSIS_18FLAG.json` | `s1_diagnosis.py <ho18/raw_btrace> DIAGNOSIS_18FLAG` | `final/diag_score.py` (`score_one`), `ho120/redirect.py`, `ho120/rules.py`, `closed_loop_120_run/cl120_lib.py` (`score_diagnosis`), `experiments/paper_evaluation_redesign/paper_match_001.py` (SCORE-003), `btrace/shared/subject_identity.py` | HO-120 `oracle.json`, `mutation.json`, `clean_tree.json`; 18-flag step JSON (`step11`, `step16`, …) | tag `btcause-frozen-ho`; 71-flag record |
| `heldout_paper/step2/BASELINES.json` | `s2_s4_tables.py` | `heldout_paper/scripts/frozen_run_baselines.py` and `frozen_run_m2.py` produced the runs; this entry only aggregates. Scoring inside the frozen runners: `paper_match_001.score_diagnosis`. M2 prompt: `experiments/paper_evaluation_redesign/run_m2_llm_diagnosis.py` | `heldout_paper/baselines/runs/baselines/scenarios/*/methods.json`; `baselines/runs/m2_llm/` (360 raw responses); `baselines/M2_PROMPT_TEMPLATE.txt` | M2: gpt-4o-mini, temperature 0, majority of 3, prompt PAPER-LLM-DX-v1. Replay reads the saved responses. |

McNemar p = 1.1e-19 and the paired counts are in `step2/BASELINES.json`.

Generator entries (not used by `make reproduce`; they write new runs and M2 calls the API unless responses already exist):

```
python heldout_paper/scripts/frozen_run_baselines.py
python heldout_paper/scripts/frozen_run_m2.py
```

Both take `HP_ROOT`, `HP_SCEN`, `HP_BTC`. Roots are the only difference from
`btrace_outputs/closed_loop_120_baselines/runners/`.

## Table II — repair (Step 5)

Typed repair (18-flag, one run): edits 95, mission complete 95, fault removed 91,
sidesteps 4, behaves like clean 82, completion 88.2%, model calls 0.

| arm | fault removed mean | behaves like clean | completion | calls |
| --- | --- | --- | --- | --- |
| model-only round 1 policy A | 62.0 (63/62/61) | 59.0 | 71.2% | 360 |
| typed + one-shot | 94.7 (94/95/95) | 85.3 | 89.7% | 75 |
| typed + loop, 18-flag diagnosis | 98.3 (99/98/98) | 87.7 | 91.7% | 239 |
| typed + loop, canonical diagnosis | 98.0 (97/99/98) | 87.0 | 91.2% | 252 |

| result | entry | code | data | config |
| --- | --- | --- | --- | --- |
| `heldout_paper/step5/REPAIR.json` | `s5_tables.py` | reads columns already scored by `btrace_outputs/final/score_columns.py`, `behav_eq.py`, `probe_states.py`, `completion_120/c120_lib.py`, `completion_120/arms.py` | `v1_2_18flag/COLUMN_ho18_det.json`; `COLUMN_ho18s_la_run1-3.json`; `COLUMN_ho18_la_run1-3.json`; `paper_tables/COLUMN_ho_llm_A_rep1-3.json`; `heldout_paper/step5/columns/` one-shot scores; arm trees under `v1_2_18flag/arms/frozen` | 18-flag for typed and main loop; LA 53-flag record for model-only and canonical loop |
| tie-break check | `p5_typed_rerun.py` (re-runs `final/drive.py`) | `btrace_outputs/final/drive.py` and the appliers it imports | same arm | 18-flag. This entry re-executes repair; `s5_tables.py` does not. |

Per-family repair block in the same `REPAIR.json`.

## Table III — physics (Step 6)

54 scenarios, seeds 0–4, 760 rollouts + 54 captures. Clean all succeed 54/54,
faulted all fail 54/54, diagnosis same cause and bucket 53/54, typed-repaired
trees in the 54: 44, all succeed 44, fault actually removed in physics 43/44
(HO-ST17 sidestep).

| result | entry | code | data | config |
| --- | --- | --- | --- | --- |
| `heldout_paper/physics/SELECTION.json` | `p0_select_physics.py` | selection rule in that script | HO-120 scenario metadata | `tl-frozen-v2` exclusion list |
| `heldout_paper/step6/PHYSICS.json` | `p6_analyze.py` | `final/diag_score.score_one` on each capture’s BTCause directory | `heldout_paper/raw/physics/rollouts/rows.jsonl`; `raw/physics/capture/<sid>/` | 18-flag rescore; corpus root HO-120 |
| full re-roll (optional, not required for the number) | `p6_jobs.py`, `p6_rollout.py`, `p6_capture.py`, `p6_btcause_step.py` | `physics_gear/tlb/rollout.py`, `physics_gear/tlb_loop/physics_worker.py`, `physics_gear/tlb_loop/btcause_step.py`, `physics_gear/sim_tl/` | scenes, URDFs, `meshes/`, `config/geometry.yaml`, `lc/` | tag `tl-frozen-v2` |

`physics_gear/evidence/` (23 GB) and `btrace_outputs/physics/` are earlier
studies. The HO-120 paper reads `heldout_paper/raw/physics/`.

## Sections V–VI — remaining numbers

| paper block | result file | entry | notes |
| --- | --- | --- | --- |
| Decision paths and precedence rules (Step 1) | `step1/DIAGNOSIS_18FLAG.json` | `s1_diagnosis.py` | rules via `ho120/rules.py` `rule_trace` on step16 `selection_trace` |
| Per family and per type (Step 4) | `step4/PER_FAMILY_TYPE.json` | `s2_s4_tables.py` | same run as Table I |
| Healthy controls (Step 3) | `step3/CONTROLS.json` | `s3_controls.py` | new 18: `heldout_paper/controls/`; BTCause new: `raw/controls_btcause/diagnosis/new18`; original BTCause: `v1_2_18flag/gate/diagnosis/dev18`; LLM: `controls/llm_*/runs/m2_llm` |
| Control generation | `controls/PLAN.json`, `GENERATION.json`, `FREEZE_MANIFEST.json` | `p0_plan_controls.py`, `p3_generate_controls.py` | seeds and acceptance log. Generation is a producer; the table is scored by `s3_controls.py` from stored diagnoses. |
| Running examples (Step 7) | `step7/EXAMPLES.json` | `s7_examples.py` | HO-DP10, HO-ST17 |
| Repeat diagnosis (Step 8) | `step1/DIAGNOSIS_18FLAG_SECOND.json`, `step8/ROBUSTNESS.json` | second pass: `p3_rediag.py` into `raw/diag_second`; compare: `s8_robustness.py` | 2040 step files identical. Uses `final/diag_gate.py`. |
| Text matcher | `step8/ROBUSTNESS.json` | `s8_robustness.py` | `paper_match_001.match_oracle_diagnosis`. BTCause 77 loose vs 91 strict. |
| Cluster bootstrap | `step8/ROBUSTNESS.json`, `step8/SCENARIO_TO_BASE_TREE.json` | `s8_robustness.py` | 27 trees, 10_000 resamples, seed 20261102, numpy `default_rng` |
| Wall time | diagnosis logs | recorded, not recomputed | first 345 s (`v1_2_18flag/logs/diag_ho.log`); second 1015 s (`raw/logs/diag_second.log`). Hardware string is in RESULTS. |
| Paper-format dev vs held-out tables | `docs/HO120_PAPER_FORMAT_TABLES_18FLAG.md` and `.tex`; copies under `btrace_outputs/heldout120/analysis/` | `ho120/s11_paper_score18.py` then `ho120/s11_paper_tables18.py`; check `ho120/verify_tables.py --paper18` | scores with `final/score_columns.py`. These are the v1.2 18-flag tables, not the Step 9 study. |
| v1.1 tables (earlier flag set) | `docs/HO120_PAPER_FORMAT_TABLES.md` | `ho120/s9_paper_score.py`, `s9_paper_tables.py`, `verify_tables.py --paper` | kept because the 18-flag doc compares against them. The v5.1 headline is the 18-flag / RESULTS.md set. |

## Diagnosis-guided experiment (Step 9)

z345 stack, not the 71-flag stack. Protocol commit `86e50ad` on
`heldout_paper/PROTOCOL_STEP9.md`.

| result | entry | code | data | config |
| --- | --- | --- | --- | --- |
| Populations, ceiling, D1 row | `heldout_paper/step9/STEP9.json`, `REPORT_ho138.json` | `p9_score.py` calls `p9_stage.py`, which runs the copied harness `make_tables_an.py` | `heldout_paper/raw/step9/`; development `btrace_outputs/action_naming_120/REPORT.json` and `STEP1_PRECOMPUTE.json` | z345. D1 row is recomputed in `STEP9.json` (`d1_row_ho138`) because `make_tables_an.py` hardcodes the development D1 counts. |
| Saved model calls | raw responses under `raw/step9/` | harness replay (`step_g_verify.py`, model disabled) | 2170 scored calls + discarded segfault run | gpt-4o, temperature 0, 5 repetitions. Live calls are not the default. |

Harness copies (roots only changed): `heldout_paper/step9/harness/`.

## Diagnosis engine (one scenario)

| entry | code | data | config |
| --- | --- | --- | --- |
| `btrace_outputs/final/rediagnose.py <name>` | `deterministic_only_120/dlib.py` → `closed_loop_120_run/repair_loop120.py` → `btrace/` steps 0–16; symbolic execution `btrace/integrations/kios/symbolic_runner.py` `run_kios_skeleton`; planning domain `kios-main/kios_bt_planning/` | one scenario directory (`scenario.json`, trees, world, oracle); `kios-main/data` | 18-flag stack armed inside `rediagnose.py` (`SEALED_STACK.json` + z345 keys + `TASK2_FLAGS`) |
| typed repair | `btrace_outputs/final/drive.py` | diagnosis `raw_btrace/<sid>` | same flags |

`final/` in the paper’s prose is `btrace_outputs/final/`.

## Corpus

| item | path |
| --- | --- |
| 120 scenarios | `btrace_outputs/heldout120/scenarios/HO-*/` |
| generator, seeds, accept/reject | `ho120/s1_generate.py`, `s1_select.py`, `s1_write.py`; logs under `btrace_outputs/heldout120/s0/`, `s1/` |
| checksum | `btrace_outputs/heldout120/FREEZE_MANIFEST.json` (`combined_hash`) |
| 18 new controls HO-NC01–18 | `heldout_paper/controls/` |
| original controls NC001–018 | `btrace_outputs/closed_loop_120/scenarios/NC*` |
| KIOS externals hashed at freeze | `kios-main/data`, `kios-main/kios_bt_planning`; manifest `heldout120/s0/FREEZE_EXTERNAL.json` |

## Probe-state cache and model cache

| cache | path | who reads it |
| --- | --- | --- |
| probe states | written by `final/probe_states.py`; column JSON already stores `behav_eq` so `s5_tables.py` does not recompute probes | `score_columns.py` when re-scoring |
| M2 responses | `heldout_paper/baselines/runs/m2_llm/raw_responses/` (360) | `s2_s4_tables.py` (token counts); a replay mode of the runner |
| one-shot responses | `heldout_paper/raw/oneshot18/` | `s5_score_oneshot.py` |
| loop prompts/responses | `heldout120/v1_2_18flag/hybrid_diag18`, `hybrid` | stored; columns already scored |
| Step 9 responses | `heldout_paper/raw/step9/` | `p9_score.py` / harness |
| physics captures | `heldout_paper/raw/physics/` | `p6_analyze.py` |

## Tests that exist for this stack

| area | path |
| --- | --- |
| simulator | `physics_gear/tests/` |
| predicates / skills | `physics_gear/predicates.py` exercised by those tests |
| paper table verifier | `ho120/verify_tables.py --selftest` |
| diagnosis unit tests | under `coral_pipeline/btrace/**/test_*.py` (S1 lists the ones the entries import) |

## Not the v5.1 HO-120 paper

These are present in the tree and are excluded unless a trace shows an entry
imports them. Reasons are completed in `RELEASE_EXCLUDED.md` after S1.

- `hero_swarm_demo/`, `peg_slot_demo/`
- `physics_gear` full-contact benches `p4`/`p5`/`p6` run scripts and `lc/` only
  if the HO-120 selector does not load them (`lc/` is inside the frozen
  simulator tag, so it stays if the simulator package imports it)
- `btrace_outputs/h_flag_eval/`, `sealed60_*`, `repair_ext/` historical tasks
  (except where `final/` was copied from `repair_ext/task10b`)
- development corpora other than the 18 original controls and the z345 / LA
  reference columns the tables cite

## S1 status

Import and file-access traces are in `TRACE/` and are produced by running the
entry commands with writes redirected out of the original tree. Third-party
imports are listed separately and are not copied into the folder.
