# 03 — Experimental results (source of truth)

Do not mix configurations. Every count below is **scenarios** unless the row says repetitions.

Copied tables live in `DATA_EXPORTS/tables/`. Their sha256 values are in `DATA_EXPORTS/COPY_MANIFEST.csv` and match the hashes cited by the pulls for the files that pulls hashed.

## Configurations

| id | what it answers | diagnosis flags | repair |
| --- | --- | --- | --- |
| Diagnosis strict/loose | Who names the planted subject | sealed v13 overlay, Y/Z off | none |
| Flags-off D1 | Deterministic repair with 6 appliers | same diagnosis | one attempt, model path raises |
| z345 D1 | Same diagnosis, 9 appliers | same diagnosis | Y1+Y2+Z1+Z3+Z4+Z5 on, model calls 0 |
| L1 / LA / LB | LLM and closed loop | same diagnosis family | gpt-4o, temperature 0.0, V3 on |
| Action-naming | Whether the model preserves the diagnosed edit kind | z345 diagnosis context for subset S | 5 repetitions; not the headline repair rate |
| TL-B | Physics of a 17-scenario slice | BTCause unchanged | see `08` |

Flags-off provenance: `deterministic_only_120/RUN_PROVENANCE.json` sha256 `f990a720eccd578eae4ae4fa39d701cc0f3ce374e8c5cef1d720484f9ede52fd`. Started 2026-10-08T21:53:20Z. `PYTHONHASHSEED` 0. The report states this is a **measurement re-run**, not a held-out evaluation (`THESIS_PULL_01` A5).

## A. Diagnosis, 120 faulty scenarios

Source: `coral_pipeline/btrace_outputs/closed_loop_120_baselines/REPORT.md` sha256 `3e597151dc56b4ed547d9f8d02bc9c292fad3ac80e49b14aa4ae76292d9407cf`. **Transcribed.** Scorer name in that report: SCORE-003, `score_diagnosis(diag, oracle)`. BTCause was not re-run for the comparison; its column is the sealed v13 pass.

### Strict

| method | correct | wrong | unknown | multiple | accuracy |
| --- | ---: | ---: | ---: | ---: | ---: |
| M0 | 14 | 106 | 0 | 0 | 11.7% |
| M1 | 0 | 3 | 117 | 0 | 0.0% |
| M2 | 14 | 106 | 0 | 0 | 11.7% |
| B1 | 10 | 78 | 32 | 0 | 8.3% |
| B2 | 0 | 0 | 120 | 0 | 0.0% |
| B1P | 10 | 78 | 32 | 0 | 8.3% |
| BTCause | 84 | 2 | 17 | 17 | 70.0% |

### Loose (same artifact; no accuracy column in the source table)

| method | correct | wrong | unknown | multiple |
| --- | ---: | ---: | ---: | ---: |
| M0 | 29 | 91 | 0 | 0 |
| M1 | 0 | 3 | 117 | 0 |
| M2 | 29 | 91 | 0 | 0 |
| B1 | 15 | 73 | 32 | 0 |
| B2 | 0 | 0 | 120 | 0 |
| B1P | 15 | 73 | 32 | 0 |
| BTCause | 83 | 3 | 17 | 17 |

Loose BTCause is 83, not 84. One strict-correct scenario becomes wrong under loose. Do not cite 84 as the loose figure.

Union of M0, M1, M2, B1, B2 correct: 14. Union adds 0 scenarios beyond M0. Those three scenarios where the union is correct and BTCause is not: RT017, RT018, RT019 (`running_stall`).

## B. Negative controls, 18 healthy trees

Same report. **Transcribed.** Unit: 18 scenarios.

| method | named a cause | abstained |
| --- | ---: | ---: |
| M0, M1, B1, B2, B1P, BTCause | 0 | 18 |
| M2 | 18 | 0 |

The report's caveat: M0, B1, and B2 abstain on success because there is no failed node, not because they detected health. M2 names a cause on a successful run. BTCause abstains on all 18 (`strict_buckets` and `primaries` are `UNKNOWN`; `FAMILY_x_LINE.md`).

Control composition (`THESIS_PULL_01` C3, counted from oracles under the corpus hash): 5 correct inverters, 5 correct reactive sequences, 4 sane timeouts, 4 unmodified missions.

## C. What M0, M1, M2, B1, B2, B1P are

From `THESIS_PULL_01` and `BASELINE_SELECTION_RULES.md` sha256 `ea8dc1394ab3d05c0bd9fbc1d4e06976f42338db7c75b960cf15cf8407fb93d5`.

| id | rule, as frozen |
| --- | --- |
| M0 | Failed-node report. The comparison report treats M0 as the failed node itself. |
| M1 | A weaker / abstaining variant. Strict correct is 0. Three wrong, 117 unknown. Exact prompt text: see the baselines report section "M1". `[GAP: one-sentence definition was not re-copied into this file; use the REPORT section rather than paraphrasing further.]` |
| M2 | Model diagnosis. Strict claim equals M0 on 120/120 (report Finding 2). |
| B1 | Earliest `UNSATISFIED_REQUIREMENT` gap of the failed skill; tie-break by child index; abstain if the tie is unbreakable. |
| B2 | If exactly one parameter mismatches, emit it; otherwise abstain. It abstained on all 120. |
| B1P | Same strict totals as B1 (10/120). It is reported beside B1 and is **not** in the five-baseline union. |

## D. Per family and per fault type (strict correct / n)

Transcribed from the same baselines `REPORT.md`.

| method | STRUCTURAL | DEPENDENCY | SEMANTIC | RUNTIME | INITIAL_STATE | DECORATOR_MEMORY |
| --- | --- | --- | --- | --- | --- | --- |
| M0 | 4/20 | 6/20 | 0/20 | 4/20 | 0/20 | 0/20 |
| M1 | 0/20 | 0/20 | 0/20 | 0/20 | 0/20 | 0/20 |
| M2 | 4/20 | 6/20 | 0/20 | 4/20 | 0/20 | 0/20 |
| B1 | 4/20 | 6/20 | 0/20 | 0/20 | 0/20 | 0/20 |
| B2 | 0/20 | 0/20 | 0/20 | 0/20 | 0/20 | 0/20 |
| B1P | 4/20 | 6/20 | 0/20 | 0/20 | 0/20 | 0/20 |
| BTCause | 17/20 | 16/20 | 15/20 | 4/20 | 17/20 | 15/20 |

BTCause by fault type (strict correct / n), same table:

| fault type | n | BTCause |
| --- | ---: | --- |
| behavior_substitution | 5 | 5/5 |
| blocking_prerequisite | 6 | 6/6 |
| control_flow_substitution | 4 | 3/4 |
| drop_object_loss | 4 | 0/4 |
| effect_realization | 4 | 0/4 |
| environment_state | 10 | 10/10 |
| execution_failure | 4 | 3/4 |
| inserted_action | 4 | 4/4 |
| inserted_condition | 4 | 4/4 |
| inverter_inserted | 5 | 5/5 |
| inverter_removed | 5 | 5/5 |
| memory_substitution | 5 | 5/5 |
| midrun_belief_loss | 4 | 0/4 |
| misplacement | 4 | 2/4 |
| missing_behavior | 7 | 6/7 |
| missing_prerequisite_subtree | 7 | 4/7 |
| ordering | 4 | 4/4 |
| parameter_grounding_consumer | 5 | 5/5 |
| parameter_grounding_producer | 5 | 0/5 |
| parameter_grounding_split_usage | 5 | 5/5 |
| running_stall | 4 | 1/4 |
| timeout_duration | 5 | 0/5 |
| wrong_initial_hold | 10 | 7/10 |

Abstention is the UNKNOWN column (17), not a separate family rate. The 17 UNKNOWN scenario ids are listed as class (d) in `THESIS_PULL_07`: DM011–DM015, RT003, RT005, RT007, RT008, RT017–RT019, SM007–SM010, ST009. The 17 MULTIPLE ids are class (c): DP007, RT009–RT016, ST005, ST007. Class (a) has the 2 wrong diagnoses: 48 correct and 2 wrong of 50. The pull does not name the two wrong ids in the summary table; they are in `THESIS_PULL_07.json` key `Q3`. `[GAP: the two WRONG scenario ids are not copied into this markdown; read that JSON before naming them.]`

Product-line split of the same 84, **computed** in `FAMILY_x_LINE.md` from `RUN_INDEX.json` sha256 `f610203274611730c6900e728c92ff9bcf667a6f16c91dd0e7b43c545b9cc4ee` and oracles under the corpus hash: Lamp 20/29, Gear 47/67, Chair 17/24.

## E. Repair, flags-off D1

Source: `deterministic_only_120/REPORT.md` sha256 `91c95984b04c19526e7fb33f8a0724b78c8028b54ea807c1f425469ddb0c60f5` and `SCENARIOS.csv` sha256 `6c4d989de600105c46ebec0df57033010bb7c01a392bd673a4fed740891f6b17`. Model calls: 0.

| measure | D1, DA, DB |
| --- | ---: |
| positives | 120 |
| applicable edit | 50 |
| goal reached | 50 |
| V3-addressed | 46 |
| correct diagnosis and V3-addressed | 46 |
| sidesteps | 4 |

DA and DB match D1 on these counts in the report table (pull 01 A5). All 50 edited scenarios are strict CORRECT (pull 04, computed). Of the 84 correct diagnoses, 34 receive no edit: 22 `kind_has_no_applier`, 12 `selection_declined_possible_role`.

The four sidesteps are ST017, ST018, ST019, ST020. In `SCENARIOS.csv` their `edit_kind` is `WRAP_INVERTER`, `remedy_match` is `differs`, `D1_goal` is true, `D1_v3` is false, label `ESCALATE`. This is **not** the action-naming result, where some arms emit `REMOVE_NODE` on ST017.

End-to-end conjunction CORRECT ∧ edit ∧ goal ∧ V3 = **46/120** (pull 04 C1, computed).

## F. Repair, z345 D1

Source: `deterministic_only_120/z345_arms/z345/ARM_D1.json` sha256 `dfc3f86b5f3286b9be3962c9cf0577eead91170c20dc3d3d50a80faa83c6ee18`. Compared in `z345_seal/Z345_COMPARE.json` sha256 `3bc1371331d1a8a5ef5d9afbc59757ec202644f99b093c67ba9c49ed65f8b7f7`. **Transcribed** arm totals; cross-tabs **computed** in pull 04.

| measure | z345 D1 |
| --- | ---: |
| applicable edit | 79 |
| goal reached | 78 |
| V3-addressed | 73 |
| correct and V3-addressed | 70 |
| sidesteps | 5 |
| model calls | 0 |

The 73 V3-addressed scenarios are 70 CORRECT and 3 MULTIPLE (IS001, IS007, IS008). Those three are the Z4 fire set. Z4 applies a possible candidate, so they cannot be strict CORRECT.

The 5 sidesteps are DP009, ST017, ST018, ST019, ST020 (pull 04).

Edited scenarios are not all CORRECT: 75 CORRECT, 1 WRONG, 3 MULTIPLE (pull 04 B1). Nine CORRECT diagnoses still have no edit.

`FAMILY_x_LINE.md` splits z345 applicability 79 and V3 73 by family and product line. Runtime applicability is 0/20.

Action-naming D1 yardstick (`C_TABLE.json` sha256 `e7e4d21525666403f6a798c4524a80b003190fcbc601762c7e8d00d4955f89fd`) uses this z345 arm, not flags-off. On subset S (n=79 scenarios): C3 = 73 all-5 and 73 at-least-1, because D1 is deterministic. AN-listed C3 is 60 and 61; AN-free is 54 and 61; AN-nodiag is 26 and 33 (pull 01 A4, transcribed).

## G. LLM-assisted versus deterministic selection

Closed-loop report `closed_loop_120_run/REPORT.md` sha256 `d0bb774bb31cd732b19dd3f4c22249b3b9013598ee9ea65e19b19542d26252e1`. Model gpt-4o, temperature 0.0. **Transcribed** from the per-arm headline. Unit: 120 scenarios.

| metric | L1 | LA | LB |
| --- | ---: | ---: | ---: |
| goal reached | 88 | 100 | 107 |
| V3-addressed (called "repaired" in this table) | 79 | 90 | 91 |
| correct diagnosis and V3-addressed | 68 | 75 | 76 |
| sidesteps | 9 | 10 | 16 |
| live model calls | 70 | 147 | 132 |
| total tokens | 519764 | 1129685 | 993827 |
| cost USD | 1.73 | 3.76 | 3.28 |

Sidesteps created after attempt 1: L1 = 0, LA = 1, LB = 7. Attempt-1 sidesteps (9 in every arm) are inherited.

**Do not merge these with flags-off 46 or z345 73.** L1 is an LLM one-shot arm, not deterministic D1.

A second L1 record under `REPORT.json` key `/oneshot/` agrees on goal 88 and V3-addressed 79, and disagrees on V3-addressed with correct diagnosis (70 versus 68). Cause stated in the report: gpt-4o is not deterministic at temperature 0. Of 70 model scenarios, 40 returned an identical proposal and 60 the identical outcome label (pull 01 A3). Quote the key you use.

## H. Mission success versus fault removal

| configuration | goal reached | V3-addressed | gap |
| --- | ---: | ---: | --- |
| flags-off D1 | 50 | 46 | 4 sidesteps |
| z345 D1 | 78 | 73 | 5 sidesteps; also 73 versus 70 once diagnosis must be CORRECT |
| L1 | 88 | 79 | 9 sidesteps |
| LA | 100 | 90 | 10 |
| LB | 107 | 91 | 16 |

Goal reached is the mission-success count. V3-addressed is the fault-addressed count. The report's wording: a sidestep reaches the goal, does not address the fault, and is escalated.

## I. Sidesteps and counterexamples

Flags-off counterexamples, from `SCENARIOS.csv` (this package re-read the four rows; the file hash is the one above):

| scenario | edit_kind | remedy_match | goal | V3 |
| --- | --- | --- | --- | --- |
| ST017 | WRAP_INVERTER | differs | true | false |
| ST018 | WRAP_INVERTER | differs | true | false |
| ST019 | WRAP_INVERTER | differs | true | false |
| ST020 | WRAP_INVERTER | differs | true | false |

z345 adds DP009 (goal true, V3 false, `remedy_match` `differs`). DP009's flags-off row has **no** edit (`kind_has_no_applier`).

Positive repair counterexample under flags-off: DP018, `REMOVE_NODE`, `remedy_match` `exact`, label `VALIDATED_ON_DIAGNOSED_CAUSE`, goal true, V3 true. See `05`.

## J. Runtime, counterfactual tests, replay

`[GAP: a sealed wall-clock table for the 120 diagnosis pass is not in the pulls used here.]` Provenance records a platform string, not a CPU model or a per-stage timing summary.

Semantic contingency bounds, from the module comment transcribed in pull 05: `max_contingency_size` default 2, `max_contingency_tests` default 32. Truncation yields `CAUSALITY_INCONCLUSIVE_SEARCH_LIMIT`, not "not a cause".

Per-scenario hypothesis counts for 51 strict-correct cases where the oracle subject differs from the failed node are in `THESIS_PULL_05` Part K and Part L. DP009 has 8 hypotheses and validation method `MULTI_STEP_CONTRACT_SIMULATION`.

Closed-loop token totals are in section G. They measure model usage, not diagnosis CPU time.

## K. Ablations and sensitivity

What exists, and what it is not:

| artifact | question it answers | not an ablation of |
| --- | --- | --- |
| Y1, Y2, Z1, Z3, Z4, Z5 seals and `Z345_COMPARE.json` | Adding named repair appliers, one stack at a time, on a fixed diagnosis | Diagnosis accuracy |
| Action-naming arms AN-listed, AN-free, AN-nodiag versus D1 | Effect of naming the diagnosed action on model edit choice, 5 repetitions, subset S | The 120-scenario deterministic repair rate |
| L1 versus LA versus LB | One-shot model versus two closed-loop policies | A component knockout inside the diagnoser |
| Strict versus loose | Scorer sensitivity | A method change |
| `FAMILY_x_LINE.md` | Slice of one frozen diagnosis by product line | A retraining or domain ablation |
| Round-trip note in the baselines report | 8 scenarios re-run; M2 claim/verdict match recorded per row | Full 138 rerun |

`[GAP: no experiment turns off AC2, the requirement graph, or contracts while holding everything else fixed.]` Do not describe z345 as a diagnosis ablation.

## Raw per-scenario paths

| sheet | path |
| --- | --- |
| Baseline narrative tables | `coral_pipeline/btrace_outputs/closed_loop_120_baselines/REPORT.md` |
| Diagnosis index | `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/RUN_INDEX.json` |
| Per-scenario stage JSON | `.../diagnosis/raw_btrace/<ID>/step16_final_causal_diagnosis.json` and sibling steps |
| Flags-off repair rows | `coral_pipeline/btrace_outputs/deterministic_only_120/SCENARIOS.csv` |
| z345 repair rows | `.../deterministic_only_120/z345_arms/z345/ARM_D1.json` key `rows` |
| Closed-loop attempts | `coral_pipeline/btrace_outputs/closed_loop_120_run/RESULTS.csv` (510 rows: L1 120, LA 197, LB 193) |
| Scenario definitions | `coral_pipeline/btrace_outputs/closed_loop_120/scenarios/<ID>/` |

Historical pools in `BENCHMARK_EXPERIMENT_OVERVIEW.md` (42-scenario taxonomy inventory, 21-scenario holdout, 18-scenario RQ4 pool) are **earlier denominators**. They are not the 120.
