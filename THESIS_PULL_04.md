# THESIS_PULL_04 — verification of repair-coverage claims, read-only

Generated 2026-10-13. Read-only extraction. No model calls, no code changes, no reruns, no new flags. Files written: `THESIS_PULL_04.md` and `THESIS_PULL_04.json` at the repository root, and nothing else.

Repository root: `/home/myid/mrb19097/Downloads/RE-BT-Espresso-main_fin/RE-BT-Espresso-main`

Every figure carries the value as found, the artifact path, the artifact sha256, the unit, and the flag configuration. Each is labelled **transcribed** (copied from a sealed artifact) or **computed** (derived from per-scenario rows, with the rows and columns named).

---

## 0. Gate — closed_loop_120 corpus hash

**Status: PASS. Extraction proceeded.**

| check | result |
| --- | --- |
| manifest | `coral_pipeline/btrace_outputs/closed_loop_120/FREEZE_MANIFEST.json` |
| manifest sha256 | `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` |
| manifest `benchmark_id` | `closed_loop_120` |
| manifest `n_scenarios` | 138 |
| scenario directories present | 138 |
| recorded `per_scenario_content_hash` entries | 138 |
| per-scenario hash mismatches | **0** |
| recorded `combined_hash` | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| recomputed `combined_hash` | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| **match** | **True** |

Algorithm as the manifest names it: sha256 over the canonical JSON of each listed file, then sha256 over the per-file map. Canonical JSON is `json.dumps(obj, sort_keys=True)`. Hashed files: `clean_tree.json`, `faulted_tree.json`, `tree_diff.json`, `mutation.json`, `oracle.json`, `ground_truth_remedy.json`, `world_initial.json`, `scenario.json`.

---

# Part A — who got an edit, by diagnosis verdict (flags off)

Source for all of Part A: `coral_pipeline/btrace_outputs/deterministic_only_120/SCENARIOS.csv` · sha256 `6c4d989de600105c46ebec0df57033010bb7c01a392bd673a4fed740891f6b17` · unit: 120 rows = 120 positive scenarios (`role` is `causal_positive` on every row; the 18 controls are not in this file).

Flag configuration: arm **D1 (MAX=1), deterministic-only, no LLM, flags off**. `coral_pipeline/btrace_outputs/deterministic_only_120/RUN_PROVENANCE.json` sha256 `f990a720eccd578eae4ae4fa39d701cc0f3ce374e8c5cef1d720484f9ede52fd`, 55 env flags, **no Y or Z flags**. `repair_gate_arm` = `{R3_NO_FALLBACK: true, INVERTER_EDIT: true, V3_GATE: true, V3_CONFLICT_ESCALATE: true}`. Model path monkeypatched to raise `ModelCallAttempted`.

## A1. The 50 with an applicable edit, cross-tabbed by strict bucket

**Computed** from `SCENARIOS.csv`, rows where `applicable_edit_exists == True`, column `strict_bucket` (col 8).

| strict_bucket | n |
| --- | --- |
| CORRECT | **50** |
| WRONG | 0 |
| UNKNOWN | 0 |
| MULTIPLE | 0 |
| **total** | **50** |

The cross-tab is degenerate: under flags off, **every scenario that receives an applicable edit is diagnosed CORRECT**. No other bucket appears.

## A2. Those among the 50 whose bucket is not CORRECT

**None.** The list is empty. n = 0.

## A3. The 84 decomposition

**Computed** from the same file, column `strict_bucket` split by `applicable_edit_exists`.

| group | n | CORRECT in group |
| --- | --- | --- |
| applicable edit exists (the 50) | 50 | **50** |
| no applicable edit (the 70) | 70 | **34** |
| **all positives** | **120** | **84** |

**CORRECT among the 50 = 50.** 34 + 50 = 84. **Confirmed.**

The 34 split by blocking reason, confirming the claimed 22 + 12:

| blocking_reason | CORRECT | WRONG | UNKNOWN | MULTIPLE | total |
| --- | --- | --- | --- | --- | --- |
| `kind_has_no_applier` | **22** | 2 | 11 | 8 | 43 |
| `selection_declined_possible_role` | **12** | 0 | 0 | 5 | 17 |
| `value_underdetermined` | 0 | 0 | 5 | 0 | 5 |
| `payload_incomplete` | 0 | 0 | 0 | 4 | 4 |
| `no_candidate_carries_intervention` | 0 | 0 | 1 | 0 | 1 |
| **total** | **34** | 2 | 17 | 17 | **70** |

22 + 12 = 34, and no other reason contributes a CORRECT scenario. **Confirmed.**

---

# Part B — the same cross-tab for the z345 stack

Source for all of Part B: `coral_pipeline/btrace_outputs/deterministic_only_120/z345_arms/z345/ARM_D1.json` · sha256 `dfc3f86b5f3286b9be3962c9cf0577eead91170c20dc3d3d50a80faa83c6ee18`.

**A row-level sheet exists inside this file**: the `rows` key holds 138 per-scenario objects, 120 with `role == "causal_positive"` and 18 controls. There is no separate z345 CSV. All Part B figures are **computed** from `rows`, filtered to `role == "causal_positive"`, using columns `applicable_edit_exists`, `strict_bucket`, `blocking_reason`.

Flag configuration: **z345** = the sealed Y1+Y2+Z1 base plus Z3, Z4 and Z5, all six default-off and all six on:

| flag | seal | seal sha256 |
| --- | --- | --- |
| `BTRACE_Y1_REBIND_APPLIER` | `deterministic_only_120/Y1_SEAL.json` | `97b009d78e35e5eb041cb53b271aa9999d4b3c5c51be90cd42743d9246abaae4` |
| `BTRACE_Y2_PRECONDITION_REBIND_TARGET` | `deterministic_only_120/Y2_SEAL.json` | `772046b41524deacb3c69e7ffbaec374ffc8df8b18b06ec058d1769e58b51c37` |
| `BTRACE_Z1_INSERT_LOCATOR` | `deterministic_only_120/z1_seal/Z1_SEAL.json` | `3b4fa5e50fd04941fa763f6a26d0d4790e5d5ddc8980e784442378123e266830` |
| `BTRACE_Z3_INITIAL_STATE_SWAP` | `deterministic_only_120/z345_seal/Z3_SEAL.json` | `aacce5efe02c7274bcd4f0ebc84a8830128a575bcdcff1eb9900ad4c4672b963` |
| `BTRACE_Z4_WORLD_STATE_ROLE_FALLBACK` | `deterministic_only_120/z345_seal/Z4_SEAL.json` | `23aabad7a5a7934210342a0d8610d84e9d19f372c046b7c40862f190221634ae` |
| `BTRACE_Z5_SET_MEMORY_APPLIER` | `deterministic_only_120/z345_seal/Z5_SEAL.json` | `da9eddfc0d0832bee4a0d1082a30b472d1ffc1d570ac11a69613e01547acc1ad` |

Arm is still D1 (MAX=1), deterministic-only, no LLM (`model_calls_attempted: 0`).

## B1. Scenarios with an applicable edit under z345

**79 of 120.** Expectation met. The summary field `applicable_edit` is 79 (**transcribed**) and recomputing from the 120 positive rows gives 79 (**computed**). The sealed `z345_seal/Z345_COMPARE.json` · sha256 `3bc1371331d1a8a5ef5d9afbc59757ec202644f99b093c67ba9c49ed65f8b7f7` records `headline.z345.applicable_edit = 79`, agreeing.

Cross-tab by `strict_bucket` (**computed**):

| strict_bucket | n |
| --- | --- |
| CORRECT | **75** |
| WRONG | **1** |
| UNKNOWN | 0 |
| MULTIPLE | **3** |
| **total** | **79** |

**This differs in kind from flags off.** Under flags off all 50 edited scenarios were CORRECT; under z345, **4 of the 79 edited scenarios are not diagnosed CORRECT** (1 WRONG, 3 MULTIPLE). The 3 MULTIPLE are IS001, IS007 and IS008, which is exactly the fire set recorded in `Z4_SEAL.json` key `scope_evidence.fires_on` — Z4 is the flag that lets a single qualifying *possible* candidate be chosen when `R3_NO_FALLBACK` would decline.

## B2. Blocking reason × strict bucket for the scenarios without an applicable edit

**Computed.** n = 41.

| blocking_reason | CORRECT | WRONG | UNKNOWN | MULTIPLE | total |
| --- | --- | --- | --- | --- | --- |
| `kind_has_no_applier` | 7 | 1 | 7 | 3 | 18 |
| `multiple_applicable_none_selected` | 1 | 0 | 4 | 8 | 13 |
| `value_underdetermined` | 0 | 0 | 5 | 0 | 5 |
| `selection_declined_possible_role` | 1 | 0 | 0 | 2 | 3 |
| `payload_incomplete` | 0 | 0 | 0 | 1 | 1 |
| `no_candidate_carries_intervention` | 0 | 0 | 1 | 0 | 1 |
| **total** | **9** | **1** | **17** | **14** | **41** |

The reason vocabulary itself changed: `multiple_applicable_none_selected` (13) appears under z345 and does not appear at all in the flags-off table, where the corresponding 70 were absorbed by `kind_has_no_applier` (43 → 18) and `selection_declined_possible_role` (17 → 3).

## B3. Diagnosed CORRECT but receiving no edit

**Computed**, reported side by side and not merged:

| configuration | CORRECT with no applicable edit | denominator |
| --- | --- | --- |
| flags off (`SCENARIOS.csv`) | **34** | 120 positives |
| z345 (`z345_arms/z345/ARM_D1.json`) | **9** | 120 positives |

Total CORRECT is 84 under both configurations — the diagnosis is identical, since the Y/Z flags change only the repair appliers and not the diagnosis pass. The six flags convert 25 of the 34 unserved CORRECT diagnoses into applicable edits and leave 9 unserved.

---

# Part C — end-to-end coverage

## C3. Denominators (stated first, since C1 and C2 both use it)

**Both C1 and C2 use 120 positive scenarios as the denominator, with the 18 negative controls excluded.**

- Flags off: `SCENARIOS.csv` physically contains only the 120 positives; `role == causal_positive` on all 120 rows. No filtering was required.
- z345: `ARM_D1.json` `rows` holds 138; filtered to `role == "causal_positive"`, leaving 120. The file's own `n` is 138 and `n_positive` is 120, and every summary count in that file is already computed over the 120 positives only (`run_det_only.py:275-290`). `Z345_COMPARE.json` separately records `controls_edit: 0` and `controls_repaired: 0` for every arm, so no control received an edit under any configuration.

## C1. Flags off — CORRECT ∧ applicable edit ∧ goal reached ∧ V3-addressed

**Computed** from `SCENARIOS.csv`, columns `strict_bucket`, `applicable_edit_exists`, `D1_goal`, `D1_v3`.

| conjunct added | n |
| --- | --- |
| strict CORRECT | 84 |
| ∧ applicable edit exists | 50 |
| ∧ `D1_goal` | 50 |
| ∧ `D1_v3` | **46** |

**C1 = 46. Expectation met.**

The chain is tight: all 50 scenarios with an applicable edit also reach the goal, and `D1_goal` is True on exactly those 50 and no others. The step from 50 to 46 is four scenarios that reach the goal without addressing the fault:

| scenario | family | fault type | `D1_goal` | `D1_v3` | `D1_label` |
| --- | --- | --- | --- | --- | --- |
| ST017 | STRUCTURAL | `inserted_condition` | True | False | ESCALATE |
| ST018 | STRUCTURAL | `inserted_condition` | True | False | ESCALATE |
| ST019 | STRUCTURAL | `inserted_condition` | True | False | ESCALATE |
| ST020 | STRUCTURAL | `inserted_condition` | True | False | ESCALATE |

Cross-check: `Z345_COMPARE.json` `headline.off` (**transcribed**) records `applicable_edit: 50`, `goal_reached: 50`, `v3_addressed: 46`, `sidesteps: 4`. Agrees on every figure.

## C2. z345 — the same conjunction, and why 70 and 73 differ

**Computed** from `ARM_D1.json` `rows` (positives only), columns `strict_bucket`, `applicable_edit_exists`, `goal_reached`, `v3_addressed`.

| conjunct added | n |
| --- | --- |
| strict CORRECT | 84 |
| ∧ applicable edit exists | 75 |
| ∧ `goal_reached` | 75 |
| ∧ `v3_addressed` | **70** |

**C2 = 70. Expectation met.**

Arm-level marginals (**transcribed** from the same file, and each reproduced from the rows): `applicable_edit` 79, `goal_reached` 78, `v3_addressed` 73, `correct_and_repaired` 70, `sidesteps` 5.

**Why 70 and 73 differ — exactly.** The definition in `run_det_only.py:281-282` (sha256 `defcb65ef3da121dc35bf02307b4200f3790761bbce465d81b2cdb89bc8ccbfd`) and `rebuild_arm_json.py:41-42` (sha256 `9c9c40676d1a282ec77437ea37e423e951ec2f5564cf125a3b50dc44322f7e29`) is

```python
"correct_and_repaired": sum(1 for r in pos if r["v3_addressed"]
                            and r["strict_bucket"] == "CORRECT"),
```

`v3_addressed` carries no condition on the diagnosis bucket; `correct_and_repaired` adds `strict_bucket == "CORRECT"`. The 73 V3-addressed scenarios break down as:

| strict_bucket among the 73 V3-addressed | n |
| --- | --- |
| CORRECT | **70** |
| MULTIPLE | **3** |

The three are **IS001, IS007 and IS008**, all `INITIAL_STATE` / `wrong_initial_hold`, all with `goal_reached: true`, `applicable_edit_exists: true`, `remedy_match: differs`. They are repaired and the repair is judged to address the planted fault, but the diagnosis did not resolve to a single subject, so they score MULTIPLE and are excluded from `correct_and_repaired`.

**73 − 70 = 3, and the 3 are exactly the scenarios Z4 fires on.** `Z4_SEAL.json` `scope_evidence.fires_on` is `["IS001", "IS007", "IS008"]`. Z4 exists precisely to let a single qualifying *possible* (not confirmed) candidate be applied, so the flag that produces these three repairs is the same flag that guarantees they cannot be CORRECT. The gap is structural, not noise.

The separate step from `goal_reached` 78 to `v3_addressed` 73 is the 5 sidesteps: DP009, ST017, ST018, ST019, ST020.

---

# Part D — closed-loop arms (the LB-versus-LA claim)

Sources, all under `coral_pipeline/btrace_outputs/closed_loop_120_run/`:

| artifact | sha256 |
| --- | --- |
| `REPORT.md` | `d0bb774bb31cd732b19dd3f4c22249b3b9013598ee9ea65e19b19542d26252e1` |
| `REPORT.json` | `d740beeb39a8d81b7a67b7d20b2a3ad0da972b79a645e0170ffc749cbde494fa` |
| `RESULTS.csv` | `daa809842709b3d4740e9ff3915d578934520aa954d4596ec63207f87e2d1774` |
| `SCENARIOS.csv` | `fc37c5e4762ae3621de283f7b0b7109f90272188ac59000182aaaeb52cf1f604` |
| `ARM_L1.json` | `4a65db463f4f1c8100359a4969d8054a2383804760d99ec1ea50f4b26d08340b` |
| `ARM_LA.json` | `f978c49f5bb59512b79206ceb91b538452bf2cad2dcdac0939c3ebbad7e4ee61` |
| `ARM_LB.json` | `0a7ff05ea903e8f4746cfb86ba919bc42dcc9b545846f5fc5c9a779c573997df` |
| `ONESHOT.json` | `9db9a623f4fb1f78628b9582a565b562a5669c7b268301a13184c8bc9ea16732` |
| `RUN_PROVENANCE.json` | `e52c7c4e95d4e59a72227f952185f3cf30b1e9f51fac7bb13576b7e053596210` |

The REPORT's sha matches the `d0bb77…` given in the request.

**The row-level sheet is `RESULTS.csv`**: 510 rows, one per (scenario, arm, attempt) — L1 120, LA 197, LB 193. `SCENARIOS.csv` is scenario-level but carries only labels and token counts, not goal/V3 booleans, so every computed figure below comes from `RESULTS.csv`.

## D1. Per-arm headline — transcribed

**Transcribed** from `REPORT.md` section "Headline, per arm", cross-checked against `REPORT.json` key `arms` and the three `ARM_*.json` summaries. Unit: scenarios out of 120 positives.

| metric | L1 | LA | LB |
| --- | --- | --- | --- |
| goal reached (= one-shot 'repaired') | 88 | 100 | 107 |
| **repaired** (goal reached, V3-addressed) | 79 | 90 | 91 |
| **correct diagnosis + working repair** | 68 | 75 | 76 |
| V3-addressed with a correct diagnosis | 68 | 75 | 76 |
| **sidesteps** | 9 | 10 | 16 |
| live model calls | 70 | 147 | 132 |
| cost USD | 1.73 | 3.76 | 3.28 |

Manufactured sidesteps, **transcribed** from `REPORT.md` section "Sidesteps by the attempt at which V3 detected them":

| arm | total | by attempt detected | inherited (attempt 1) | **created by the loop (attempt > 1)** |
| --- | --- | --- | --- | --- |
| L1 | 9 | `{'1': 9}` | 9 | **0** |
| LA | 10 | `{'1': 9, '3': 1}` | 9 | **1** |
| LB | 16 | `{'1': 9, '2': 4, '4': 2, '5': 1}` | 9 | **7** |

The REPORT states the rule governing these two columns: "A sidestep detected at attempt 1 is inherited from the baseline. One detected at attempt 3 was created by carrying a repaired tree forward. They are different events and are never summed."

Note that `goal_reached` is not stored in `ARM_LA.json` or `ARM_LB.json`; it appears in `REPORT.json` key `arms` and satisfies `goal_reached = repaired + sidesteps` (88 = 79+9, 100 = 90+10, 107 = 91+16). Recomputing it independently from `RESULTS.csv` as "any attempt with `replay_goal_ok == True`" gives 88 / 100 / 107, matching exactly.

**A naming trap worth recording.** In `RESULTS.csv` the column `attempt_repaired` means *goal reached at that attempt*; recomputed per scenario it gives 88 / 100 / 107, not the REPORT's "repaired" 79 / 90 / 91. The REPORT's "repaired" is goal reached **minus** sidesteps. The column and the report word do not mean the same thing.

## D2. The LB − LA goal-reaching difference, computed per scenario

**Computed** from `RESULTS.csv`, rows grouped by `scenario_id` within `arm`, using `replay_goal_ok`, `attempt_sidestep` and `attempt_v3_addressed`, each OR-ed across that scenario's attempts.

**The "7 extra goal-reaching scenarios" is a net, not a set.** There is no set of 7 scenarios. The directed sets are:

| direction | n |
| --- | --- |
| LB reaches the goal, LA does not | **9** |
| LA reaches the goal, LB does not | **2** |
| net | **+7** (= 107 − 100) |

The 9 that LB newly reaches, split by V3 verdict under LB:

| scenario | family | V3 verdict under LB |
| --- | --- | --- |
| DM018 | DECORATOR_MEMORY | V3-ADDRESSED |
| DP007 | DEPENDENCY | V3-ADDRESSED |
| RT014 | RUNTIME | V3-ADDRESSED |
| RT009 | RUNTIME | **SIDESTEP** |
| RT011 | RUNTIME | **SIDESTEP** |
| SM007 | SEMANTIC | **SIDESTEP** |
| SM008 | SEMANTIC | **SIDESTEP** |
| SM009 | SEMANTIC | **SIDESTEP** |
| SM010 | SEMANTIC | **SIDESTEP** |

**6 of the 9 are sidesteps, 3 are genuine fault-addressing repairs. That is 66.7%, not 86%.**

The 2 that LA reaches and LB does not: **RT012** (a sidestep under LA — LA's single manufactured one) and **RT013** (V3-addressed under LA, a real repair LB loses).

The full sidestep set difference, which is what produces the aggregate delta of 6:

| | scenarios | n |
| --- | --- | --- |
| sidestep under LB, not under LA | DM013, RT009, RT011, SM007, SM008, SM009, SM010 | **7** |
| sidestep under LA, not under LB | RT012 | **1** |
| net | | **+6** (= 16 − 10) |

**DM013 is the case the goal-reaching delta cannot show.** Both arms reach the goal on DM013. Under LA it is V3-addressed (a real repair); under LB it is a sidestep. It is a pure quality regression on a scenario that appears in neither directed goal-reaching set, and it is the seventh of LB's seven manufactured sidesteps.

V3-addressed set difference, for completeness: LB gains DM018, DP007, RT014 (3) and loses DM013, RT013 (2), net +1, which is the 91 − 90 in the headline.

## D3. Where the 86% comes from

**The sentence**, `REPORT.md` line 11 (sha `d0bb774b…`), finding 2:

> **2. Option B looks better on the headline number and is worse.** LB repairs 91 against LA's 90, a gain of 1. But it reaches the goal 7 more times, so 86% of its extra goal-reaching is a sidestep, and the addressing share falls from 90.0% to 85.0%.

**The computation**, `coral_pipeline/btrace_outputs/closed_loop_120_run/make_report.py` lines 75-77 · sha256 `d1247c4836aa52ad2934923e532798d5db62a4eb25224045c68c4cd0922d4633`:

```python
f"But it reaches the goal "
f"{lb['goal_reached'] - la['goal_reached']} more times, so "
f"{100.0 * (lb['sidesteps'] - la['sidesteps']) / (lb['goal_reached'] - la['goal_reached']):.0f}% "
f"of its extra goal-reaching is a sidestep, ..."
```

So 86% = `(16 − 10) / (107 − 100)` = `6 / 7` = 85.71%, rounded to 86%.

**It is computed from different counts than D2. Both the numerator and the denominator are arm-level net deltas, not per-scenario sets.**

- The denominator **7** is the net goal-reaching delta. It is not the number of scenarios LB newly reaches, which is **9**. The 7 is 9 gained minus 2 lost.
- The numerator **6** is the net sidestep delta. It is not the number of new sidesteps among newly-reached scenarios, which is **6** by coincidence of arithmetic, nor the number of sidesteps LB manufactured, which is **7**. The 6 is 7 created by LB minus 1 created by LA.

The two sixes are different quantities that happen to coincide: `(LB sidesteps − LA sidesteps) = 6` and `(sidesteps among the 9 LB newly reaches) = 6`, but the first counts DM013 (a sidestep on an already-reached scenario) and nets out RT012 (LA's sidestep on a scenario LB never reaches), while the second counts neither.

The per-scenario figure corresponding to the sentence's plain reading — "of the scenarios LB newly reaches, what fraction are sidesteps" — is **6/9 = 66.7%**.

The direction of the REPORT's finding is unaffected and is if anything understated by the per-scenario view: LB manufactures 7 sidesteps to LA's 1, and one of LB's manufactured sidesteps (DM013) destroys a repair LA achieved. The addressing-share figures quoted in the same sentence, 90.0% (= 90/100) and 85.0% (= 91/107), are exact.

## D4. The one-shot "correct + repaired" 70 and 68

Two records, both describing the one-shot configuration, both **transcribed**:

| | record 1 | record 2 |
| --- | --- | --- |
| path | `closed_loop_120_run/ONESHOT.json` | `closed_loop_120_run/ARM_L1.json` |
| sha256 | `9db9a623f4fb1f78628b9582a565b562a5669c7b268301a13184c8bc9ea16732` | `4a65db463f4f1c8100359a4969d8054a2383804760d99ec1ea50f4b26d08340b` |
| what it is | the sealed one-shot pipeline, run directly | arm L1, the loop harness at `max_attempts = 1`, run to reproduce it |
| field holding the figure | `v3_addressed_and_correct` | `correct_and_repaired` |
| value | **70** | **68** |

`REPORT.json` key `arms.L1` (sha `d740beee…`) carries the same 68 under **both** names, `correct_and_repaired: 68` and `v3_addressed_and_correct: 68`, so the 68 is the figure that propagates into the headline table; the 70 survives only in the "one-shot baseline L1 is gated against" bullet list in `REPORT.md`, which reads "V3-addressed **79**, of those with a correct diagnosis **70**".

**What each counts.** Both count the same thing: scenarios that are V3-addressed and strict-CORRECT. Recomputing each from its own rows:

| quantity | ONESHOT.json rows | RESULTS.csv arm L1 |
| --- | --- | --- |
| goal reached | 88 | 88 |
| V3-addressed | 79 | 79 |
| V3-addressed ∧ CORRECT | **70** | **68** |
| goal reached ∧ CORRECT | 75 | 73 |

**The definitions are identical; the difference is model non-determinism.** Both runs reach 88 goals and 79 V3-addressed repairs, but on different scenario sets. The symmetric difference of the V3-addressed-and-CORRECT sets is 4 scenarios:

| scenario | in ONESHOT's 70 | in L1's 68 | branch |
| --- | --- | --- | --- |
| DM017 | yes | no | model |
| DM020 | yes | no | model |
| ST006 | yes | no | model |
| SM004 | no | yes | model |

All four are `source == "model"` in `ONESHOT.json` (the file's source split is model 68, direct 50, none 2). None is on the typed-edit branch. Net 3 − 1 = 2, giving 70 versus 68.

`REPORT.md` records the mechanism in its own gate section: "On the model branch gpt-4o is not deterministic even at temperature 0. The prompt text is compared exactly and matched; of 70 scenarios, 40 returned an identical proposal and 60 the identical outcome label." The hard gate still passed with 0 deterministic mismatches, because the gate is defined over the deterministic branch.

**Caution for the thesis.** 70 and 68 are two samples of the same quantity under a non-deterministic model, not two different definitions. A third figure, **75**, also sits in `ONESHOT.json` under the name `correct_and_repaired`, and it counts something genuinely different — goal reached ∧ CORRECT, with no V3 condition. The same key name therefore means "goal reached ∧ CORRECT" in `ONESHOT.json` and "V3-addressed ∧ CORRECT" in `ARM_L1.json`. Any citation should name the file as well as the key.

## D5. The "ranked in the wrong order" claim — cannot confirm as posed

**No abstract in the repository contains this claim.** Searched: `coral_pipeline/btrace_outputs/paper_drafting/abstract/ABSTRACT_DRAFT.md` (sha `0053ab9e389f10eabcbbb968ac90ed0372c2091ff4d11789f5fdcb7dfdaec86f`, dated 2026-09-14), `coral_pipeline/btrace_outputs/e8/manuscript/sections/abstract.tex` (same prose), `coral_pipeline/btrace_outputs/paper_synthesis/abstract_skeleton.json` (dated 2026-08-28), and `ms_research_report.tex`. A repository-wide grep for "ranked", "wrong order", "mission completion", "inverts" and "inverted" across all `.md`, `.tex` and `.txt` files returns nothing matching.

All three abstract artifacts predate the closed-loop run (2026-10-06) by three to six weeks and describe a 12-scenario lamp benchmark and a Chair benchmark. **None mentions Option A, Option B, LA, LB, or any closed-loop configuration ranking.** So the claim cannot be located, and I cannot report which two configurations "the abstract" means.

**What the REPORT does state**, which is the nearest equivalent and may be what the claim was drawn from. The two configurations are **LA (Option A, re-diagnose the original broken tree)** and **LB (Option B, re-diagnose the repaired tree)**. The two rankings are:

| metric | LA | LB | ranking |
| --- | --- | --- | --- |
| goal reached (mission completion) | 100 | **107** | **LB first** |
| repaired (goal reached ∧ V3-addressed) | 90 | **91** | **LB first** |
| correct diagnosis + working repair | 75 | **76** | **LB first** |
| **addressing share** (repaired / goal reached) | **90.0%** | 85.0% | **LA first** |
| **sidesteps** (lower is better) | **10** | 16 | **LA first** |
| **sidesteps manufactured by the loop** (lower is better) | **1** | 7 | **LA first** |

So the inversion is real but is **not** between mission completion and the raw repair count — LB leads on all three raw counts. The inversion is between **every raw count (LB first)** and **every quality-normalised measure (LA first)**. `REPORT.md` finding 2 states this as "Option B looks better on the headline number and is worse" and concludes "This is the tradeoff the experiment was told to watch for, and it is Option B that pays it."

If the thesis sentence is meant to say that scoring by mission completion alone ranks LB above LA while the fault-addressing evidence ranks LA above LB, the REPORT supports it. If it is meant to say the REPORT itself uses the words "ranked in the wrong order", it does not.

---

# Part E — configuration labelling

| figure | part | configuration | provenance artifact + sha256 |
| --- | --- | --- | --- |
| combined_hash gate | 0 | corpus only, no run configuration | `closed_loop_120/FREEZE_MANIFEST.json` · `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` |
| A1 cross-tab (50 / all CORRECT) | A | **flags off**, arm D1 (MAX=1), deterministic-only, no LLM | `deterministic_only_120/RUN_PROVENANCE.json` · `f990a720eccd578eae4ae4fa39d701cc0f3ce374e8c5cef1d720484f9ede52fd` |
| A2 (empty list) | A | **flags off**, as above | same |
| A3 (34 + 50 = 84; 22 + 12) | A | **flags off**, as above | same |
| B1 (79; 75/1/0/3) | B | **z345** = Y1+Y2+Z1+Z3+Z4+Z5, arm D1, no LLM | six seal files listed in Part B |
| B2 (blocking × bucket, 41) | B | **z345**, as above | same |
| B3 (9) | B | **z345**, as above | same |
| B3 (34), shown beside it | B | **flags off** | `deterministic_only_120/RUN_PROVENANCE.json` · `f990a720…` |
| C1 (46) | C | **flags off** | `deterministic_only_120/RUN_PROVENANCE.json` · `f990a720…` |
| C2 (70, and the 73) | C | **z345** | six seal files listed in Part B |
| C3 denominators | C | both, 120 positives, 18 controls excluded | — |
| D1 headline (88/100/107 etc.) | D | **closed-loop run's own configuration** (see below) | `closed_loop_120_run/RUN_PROVENANCE.json` · `e52c7c4e95d4e59a72227f952185f3cf30b1e9f51fac7bb13576b7e053596210` |
| D2 (9 / 2 / 6 sidesteps) | D | **closed-loop run's own configuration** | same |
| D3 (86% provenance) | D | **closed-loop run's own configuration** | same |
| D4 (70 vs 68) | D | **closed-loop run's own configuration**, both records | same |
| D5 (rankings) | D | **closed-loop run's own configuration** | same |

## The closed-loop run's own configuration, named

From `closed_loop_120_run/RUN_PROVENANCE.json` · sha256 `e52c7c4e95d4e59a72227f952185f3cf30b1e9f51fac7bb13576b7e053596210`:

- **Model**: gpt-4o, temperature 0.0. The provenance notes "the alias gpt-4 is not enabled on this key, so this is not upstream KIOS's configuration". Pricing recorded at $2.50/Mtok input, $10.00/Mtok output.
- **`repair_gate_arm`**: `R3_NO_FALLBACK: true`, `INVERTER_EDIT: true`, `V3_GATE: true`, `V3_CONFLICT_ESCALATE: true`.
- **`new_flags`**: `BTRACE_V3_ADDRESSES_FAULT = "1"` (default off). Effect as recorded: "V3 scores whether a repair addresses the planted fault; the loop maps a sidestep to ESCALATE. Sits after step 16."
- **`v3`**: module `btrace.shared.v3_addresses_fault`, mode `benchmark`, enabled in ONESHOT, L1, LA and LB.
- **`experiment_parameters`**: `loop_max_attempts` L1 = 1, LA = 5, LB = 5. `rediagnose_repaired_tree` L1 = false, LA = false, **LB = true** — this is the only parameter separating LA from LB.
- **54 env flags**, `PYTHONHASHSEED` null, git commit `coral_pipeline:19e1815a53e27d7caddd7443eaab2d6a7dba3870`.
- **Scorer**: `experiments.paper_evaluation_redesign.paper_match_001`, conventions BTRACE-SCORE-001 / 002 / 003, buckets from `diagnosis/RUN_INDEX.json`.

**This is not the flags-off configuration and not the z345 configuration.** It carries none of Y1, Y2, Z1, Z3, Z4 or Z5 — those six flags were introduced in `deterministic_only_120` on 2026-10-08/09, two days after the closed-loop run. It does carry `BTRACE_V3_ADDRESSES_FAULT`, which the deterministic-only run also carries. Parts A–C and Part D are therefore **not on a common footing** and their figures should not be differenced.

One further caution, recorded by the artifact itself. `deterministic_only_120/RUN_PROVENANCE.json` states: "closed_loop_120 was already opened by the closed-loop experiment. This is a MEASUREMENT RE-RUN, not a held-out evaluation, and no figure here should be read as one." That applies to every figure in Parts A, B and C.

---

## Items that could not be answered as posed

1. **D5** — no abstract in the repository makes the "ranked in the wrong order" claim, so the two configurations and the two rankings cannot be read off it. What the REPORT states is given instead, labelled as such.

No figure in this document is estimated. Where a count is derived rather than copied, the rows and columns are named at the point of use.
