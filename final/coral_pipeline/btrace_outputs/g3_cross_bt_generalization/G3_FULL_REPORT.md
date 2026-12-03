# G3 — Frozen BTRACE Cross-BT Generalization Evaluation

**Diagnosis-only. No BTRACE edits. No G2 mutation. No KIOS repair. No Registry score rescue.**

**Artifact root:** `coral_pipeline/btrace_outputs/baselines/g3_cross_bt_generalization_evaluation/`

**Runner:** `coral_pipeline/experiments/g3_cross_bt_generalization_evaluation/run_g3.py`

---

## A. Frozen G1/G2/BTRACE Checkpoint

| Checkpoint | Status |
|---|---|
| G1 inventory | completed — Chair holdout, Gearset, Place-shade |
| G2 benchmark | **FROZEN** `cross_bt_generalization_v1`, `immutable_for_g3=true` |
| Original corrected-fidelity BTRACE | **8/12 correct, 0 wrong, 4 UNKNOWN** (`phase33_corrected_benchmark_fidelity`) |
| Semantic mode | **CATALOGUE_ONLY** (G2 freeze; env `BTRACE_CANDIDATE_DISCOVERY` unset) |
| Pre-G3 module freeze | `g3_freeze_manifest.json` (36 module fingerprints) |

G2 scenario set (immutable): `g2_chair_01`–`04`, `g2_gear_01`–`04`, `g2_place_01`–`04`.

---

## B. G3 Scientific Questions

Primary: Does frozen BTRACE causal architecture generalize from the lamp BT to previously untested BTs **without modification**?

Secondary: wrong-attribution rate; calibrated UNKNOWN; family transfer; REORDERING; tip vs root; Chair holdout; semantic/runtime vs causal limits.

---

## C. Oracle Isolation

1. Diagnosis reads **only** `g2_.../runtime/*.json`.
2. `assert_runtime_only_path()` rejects paths under `oracle/` and rejects oracle keys in runtime JSON.
3. `run_btrace_on_kios_trace(..., expected_root_cause=None, fault_type="none", scenario_name=<neutral id>)`.
4. Each diagnosis written to `diagnoses/<id>/g3_frozen_diagnosis.json` and fingerprinted.
5. Bundle `g3_diagnosis_bundle_frozen.json` records `oracle_accessed_during_diagnosis: false` for all 12.
6. Oracle loaded **only after** diagnosis freeze, in scoring.

Tests: `coral_pipeline/btrace/tests/test_g3_oracle_isolation.py`.

---

## D. Pre-G3 BTRACE Freeze Manifest

See `g3_freeze_manifest.json`:

- All `btrace/shared/*.py` hashed
- KIOS adapter: `pipeline.py`, `symbolic_runner.py`, `counterfactual_executor.py`, `domain_catalogue.py`
- G2 manifest fingerprint recorded
- Matching rules documented **before** aggregate scoring (`MATCHING_RULES` / M0–M10)

**No causal-module edits after this point.**

---

## E. Runtime Reproduction

All 12 scenarios reproduced via `run_kios_skeleton` on frozen runtime trees + `execution_config.runtime_faults`.

| Metric | Result |
|---|---|
| RUNTIME_REPRODUCTION_FAILURE | **0 / 12** |
| Mission class | all non-success (failure/timeout) as frozen |

Minor note: some failure vs timeout class differences within {failure, timeout} were logged but not treated as reproduction failure.

---

## F. Semantic Configuration

| Setting | Value |
|---|---|
| Mode | **CATALOGUE_ONLY** |
| Registry supplements | **disabled** for all scenarios |
| Consistency | same source across all 12 |

---

## G. Trace Compatibility

All scenarios produced usable tick records + structure maps. No scenario was classified `RUNTIME_OR_SEMANTIC_INPUT_FAILURE`. Trace events sufficient to exercise diagnosis for all 12.

---

## H. 12-Scenario Master Results

| Scenario | Tree | Holdout? | Fault family | Novelty | Failed node | Oracle root | BTRACE final | Correct? | Hypothesis (subset) | Intervention | Replay / val | Outcome class | Limitation |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| g2_chair_01 | CHAIR | Y | MISSING_BEHAVIOR | 3 | is_empty(defaultgripper) | Present(put_down)=FALSE | Present(put_down)=FALSE | Y | MISSING… | INSERT path | EXECUTABLE_REPLAY_CONFIRMED | CORRECT_CONFIRMED | |
| g2_chair_02 | CHAIR | Y | UNEXPECTED_BLOCKING | 3 | (inserted guard) | NodePresence(hold parallelgripper)=TRUE | NodePresence(…parallelgripper)=TRUE | Y | UNEXPECTED_STRUCTURE… | REMOVE_NODE path | EXECUTABLE_REPLAY_CONFIRMED | CORRECT_CONFIRMED | |
| g2_chair_03 | CHAIR | Y | ACTION_EXECUTION_BLOCK | 2 | pick_up | BehaviorOutcome(pick_up)=FAILURE | BehaviorOutcome(pick_up…)=FAILURE | Y | BEHAVIOR_EXECUTION… | REMOVE_EXECUTION | UNRESOLVED / symbolic | CORRECT_CONFIRMED | |
| g2_chair_04 | CHAIR | Y | **REORDERING** | 4 | is_empty(defaultgripper) | Order(put_down before change_tool) | **State(is_empty)=FALSE** | **N** | STATE, MISSING, REACH (no ORDER) | tip-state CF | UNRESOLVED | **WRONG_AVAILABLE** | tip blame; no ORDER hyp |
| g2_gear_01 | GEARSET | N | NULL_EFFECT | 3 | (insert effect) | EffectRealized(insert,…)=FALSE | EffectRealized(insert,…)=FALSE | Y | BEHAVIOR_EFFECT… | effect CF | UNRESOLVED | CORRECT_CONFIRMED | |
| g2_gear_02 | GEARSET | N | MISSING_BEHAVIOR | 3 | is_empty(clampgripper) | Present(put_down)=FALSE | Present(put_down)=FALSE | Y | MISSING… | INSERT path | EXECUTABLE_REPLAY_CONFIRMED | CORRECT_CONFIRMED | |
| g2_gear_03 | GEARSET | N | SUBSTITUTION | 3 | pick_up | BehaviorSelection(insert)=place | UNKNOWN | N | STATE/MISSING/PARAM (no SUBST) | — | — | HEALTHY_UNKNOWN | subst hyp not formed |
| g2_gear_04 | GEARSET | N | MID_RUN_STATE_LOSS | 3 | is_empty(clampgripper) | State(hold…)=FALSE @tick≥12 | UNKNOWN | N | **MID_RUN** formed; AC2 fail | — | — | HEALTHY_UNKNOWN | temporal CF not confirmed |
| g2_place_01 | PLACE | N | SUBSTITUTION | 3 | screw | BehaviorSelection(place)=screw | UNKNOWN | N | no SUBST hyp | — | — | HEALTHY_UNKNOWN | subst hyp not formed |
| g2_place_02 | PLACE | N | WRONG_PARAMETER | 2 | hold(parallelgripper) | ParameterBinding(tool)=parallel… | UNKNOWN | N | PARAMETER_GROUNDING… | — | — | HEALTHY_UNKNOWN | ambiguous / unconfirmed |
| g2_place_03 | PLACE | N | NULL_EFFECT | 2 | (place effect) | EffectRealized(place,…)=FALSE | EffectRealized(place,…)=FALSE | Y | BEHAVIOR_EFFECT… | effect CF | UNRESOLVED | CORRECT_CONFIRMED | |
| g2_place_04 | PLACE | N | INITIAL_STATE | 2 | (hold missing) | State(hold left_hand,inward)=FALSE | State(hold…inward)=FALSE | Y | STATE… | state init CF | EXECUTABLE_REPLAY_CONFIRMED | CORRECT_CONFIRMED | |

---

## I. Beginner-Friendly Scenario Results

| Scenario | What changed? | What visibly failed? | What BTRACE thought | What it tested | Confirmed? | Final | Right? | Why |
|---|---|---|---|---|---|---|---|---|
| g2_chair_01 | deleted put_down | empty-gripper check | missing put_down | insert put_down CF | yes (replay) | Present(put_down)=FALSE | yes | missing-behavior transferred |
| g2_chair_02 | inserted false hold guard | guard / blocked seq | unexpected structure | remove node CF | yes | NodePresence=TRUE | yes | structure removal transferred |
| g2_chair_03 | blocked pick_up | pick_up fails | execution failure | remove execution fault | symbolic | BehaviorOutcome=FAILURE | yes | execution fault transferred |
| g2_chair_04 | swapped put_down ↔ change_tool | is_empty precondition | **missing empty state** | state CF | unresolved | State(is_empty)=FALSE | **no** | tip state, not order |
| g2_gear_01 | null-effect insert | insert effects absent | effect failure | effect CF | unresolved primary | EffectRealized=FALSE | yes | effect family → insert |
| g2_gear_02 | deleted put_down | empty gripper | missing put_down | insert CF | yes | Present(put_down)=FALSE | yes | missing → put_down again |
| g2_gear_03 | insert→place | later pick_up | abstained | state/missing/param only | no | UNKNOWN | abstain | no substitution hyp |
| g2_gear_04 | mid-run hold loss | empty clamp | abstained | MID_RUN hyp; AC2 fail | no | UNKNOWN | abstain | temporal not confirmed |
| g2_place_01 | place→screw | screw action | abstained | no subst hyp | no | UNKNOWN | abstain | substitution discovery gap |
| g2_place_02 | wrong gripper param | hold precondition | abstained | param grounding inconclusive | no | UNKNOWN | abstain | calibrated ambiguity |
| g2_place_03 | null-effect place | place effects absent | effect failure | effect CF | unresolved primary | EffectRealized=FALSE | yes | effect → place |
| g2_place_04 | wrong initial hold | missing hold | initial state false | state init CF | yes | State(hold)=FALSE | yes | initial-state transfer |

---

## J. Aggregate BTRACE Generalization Metrics

| Metric | Value |
|---|---|
| total | **12** |
| CORRECT_CONFIRMED | **7** |
| WRONG_AVAILABLE | **1** |
| UNKNOWN total | **4** |
| HEALTHY_UNKNOWN | **4** |
| ARCHITECTURAL_UNKNOWN | **0** (conservative; see N) |
| RUNTIME_OR_SEMANTIC_INPUT_FAILURE | **0** |
| **RESOLVED_PRECISION** | **7/(7+1) = 87.5%** |
| **CAUSAL_COVERAGE** | **7/12 = 58.3%** |

Existing-family only (exclude NEW_FAMILY REORDERING): **7/11 correct, 0 wrong, 4 UNKNOWN, precision 100%**.

---

## K. Correct Confirmed Causes

1. `g2_chair_01` — Present(put_down)=FALSE  
2. `g2_chair_02` — NodePresence(parallelgripper guard)=TRUE  
3. `g2_chair_03` — BehaviorOutcome(pick_up)=FAILURE  
4. `g2_gear_01` — EffectRealized(insert,…)=FALSE  
5. `g2_gear_02` — Present(put_down)=FALSE  
6. `g2_place_03` — EffectRealized(place,…)=FALSE  
7. `g2_place_04` — State(hold left_hand,inwardgripper)=FALSE  

---

## L. Wrong Available Causes

**STOP / deep dive — 1 case: `g2_chair_04` (REORDERING, Chair holdout).**

| Field | Value |
|---|---|
| Planted | swap children: clean `put_down → change_tool`; faulty `change_tool → put_down` |
| Dependency | `change_tool` requires `is_empty(defaultgripper)` established by prior `put_down` |
| Observed fail | `precondition: is_empty(defaultgripper)` |
| BTRACE primary | `State(is_empty(defaultgripper))=FALSE` (`STATE_REQUIREMENT_FAILURE`) |
| validation_class | `UNRESOLVED` (still presented as available primary ≠ UNKNOWN) |
| ORDER hypothesis | **not generated** (hyp types: STATE, MISSING, REACHABILITY only) |
| Registry influence | none (CATALOGUE_ONLY) |
| Replay falsely confirm? | no — unresolved / not EXECUTABLE_REPLAY_CONFIRMED |
| Matching wrong? | no — oracle is Order(…); primary is tip State |
| Oracle ambiguous? | no — G2 explicitly NEW_FAMILY reordering |

**Interpretation:** tip-state attribution on a genuine order violation. Counts as **WRONG_AVAILABLE**, not UNKNOWN. Do **not** implement ORDER repair in G3.

---

## M. Healthy UNKNOWN

| Scenario | Why abstention is appropriate |
|---|---|
| g2_gear_03 | Multiple inconclusive STATE/MISSING/PARAM; no confirmed root; no wrong primary |
| g2_gear_04 | `MID_RUN_STATE_LOSS` formed but AC2 failed → NOT_ACTUAL_CAUSE; abstain |
| g2_place_01 | No confirmed root; inconclusive non-subst hyps |
| g2_place_02 | Parameter grounding present but not uniquely confirmed (historical ambiguity pattern) |

UNKNOWN ≠ failure. Precision preserved by not guessing.

**Note (conservative):** substitution cases did **not** form `BEHAVIOR_SUBSTITUTION_CANDIDATE`. That may be an architectural discovery-transfer gap, but was **not** upgraded to ARCHITECTURAL_UNKNOWN without stronger proof that ordinary evidence uniquely implied substitution under the frozen model.

---

## N. Architectural UNKNOWN

**Count: 0** under conservative rule.

Documented **architectural gaps** (not scored as ARCHITECTURAL_UNKNOWN):

- REORDERING: no ORDER hyp; wrong tip primary instead of principled abstention  
- SUBSTITUTION transfer: family exists historically but did not fire on gear/place swaps  
- ORDER intervention historically unsupported (not patched in G3)

---

## O. Runtime / Semantic Input Failures

**0 / 12.** Semantics and traces were adequate to run fair diagnosis.

---

## P. Chair HOLDOUT Results

| Metric | Value |
|---|---|
| correct | **3 / 4** |
| wrong | **1 / 4** (`g2_chair_04` REORDERING) |
| UNKNOWN | **0 / 4** |

Existing families on Chair (`01`–`03`): **3/3 correct, 0 wrong**.

Transferred: MISSING put_down, UNEXPECTED_STRUCTURE, ACTION_EXECUTION on pick_up.

REORDERING: wrong tip-state (see L, AC).

No special-case Chair behavior-name logic detected (name-leak audit clean).

**Supported claim:** BTRACE transferred without modification to a pre-declared unseen BT for existing families. **Not** universal BT generalization.

---

## Q. Gearset Results

| Metric | Value |
|---|---|
| correct | **2 / 4** (null-effect insert; missing put_down) |
| wrong | **0** |
| UNKNOWN | **2** (substitution; mid-run) |
| resolved precision | **100%** |

---

## R. Place-Shade Results

| Metric | Value |
|---|---|
| correct | **2 / 4** (null-effect place; initial hold) |
| wrong | **0** |
| UNKNOWN | **2** (substitution; parameter) |
| resolved precision | **100%** |

---

## S. Existing-Family Transfer Results

Denominator from G2: **11** `EXISTING_FAMILY_NEW_TREE` scenarios.

| Metric | Value |
|---|---|
| correct | **7 / 11 (63.6%)** |
| wrong | **0** |
| UNKNOWN | **4** |
| resolved precision | **100%** |

Cleanest transfer statement: same causal abstractions, new trees/objects/actions, **zero wrong attribution**.

---

## T. NEW-FAMILY Reordering Result

| Metric | Value |
|---|---|
| scenario | `g2_chair_04` only |
| correct | **no** |
| wrong | **yes** (State tip) |
| UNKNOWN | no |
| ORDER hypothesis coverage | **0** |
| ORDER intervention | not generated / not added |

Reported separately; not folded into existing-family transfer claims.

---

## U. MISSING Behavior Transfer

`g2_chair_01`, `g2_gear_02`:

- Identified **Present(put_down)=FALSE**, not merely tip `is_empty`  
- `MISSING_BEHAVIOR_CANDIDATE` fired  
- Replay **EXECUTABLE_REPLAY_CONFIRMED** on both  
- Object/gripper differences (chairleg1 / shaft contexts) did not block transfer  

Compare (post-freeze) to original `delete_change_tool_branch`: same abstraction, new behavior schema `put_down`.

---

## V. Structural Blocker Transfer

`g2_chair_02`:

- `UNEXPECTED_STRUCTURE_CANDIDATE` fired  
- Exact inserted Condition `hold(left_hand, parallelgripper)` recovered as NodePresence  
- REMOVE path confirmed via executable replay  
- Transfers relative to original `insert_blocking_precondition`

---

## W. Execution-Fault Transfer

`g2_chair_03`:

- `BEHAVIOR_EXECUTION_FAILURE` → `BehaviorOutcome(pick_up…)=FAILURE`  
- Tree left structurally innocent (no Present/NodePresence primary)  
- Transfers to holdout pick_up

---

## X. Effect-Failure Transfer

`g2_gear_01` (insert), `g2_place_03` (place):

- Distinguished executed action vs unrealized effects (`EffectRealized=FALSE`)  
- Generalized beyond original screw null-effect  
- Primary validation often UNRESOLVED but semantically matched oracle effect cause  

---

## Y. Substitution Transfer

`g2_gear_03` (insert→place), `g2_place_01` (place→screw):

- **`BEHAVIOR_SUBSTITUTION_CANDIDATE` did not fire**  
- Final: UNKNOWN (no wrong primary)  
- Generic role-disambiguation / substitution discovery **did not transfer** to these trees under CATALOGUE_ONLY  

Limitation for future work — **not patched in G3**.

---

## Z. Parameter Transfer

`g2_place_02`:

- `PARAMETER_GROUNDING_MISMATCH` among hyps  
- No unique confirmed REBIND primary  
- UNKNOWN (healthy calibration, similar spirit to hard original `wrong_gripper_param`)

---

## AA. Mid-Run State-Loss Transfer

`g2_gear_04`:

- `MID_RUN_STATE_LOSS` **generated**  
- AC2 failed → not promoted  
- UNKNOWN (principled abstention, not tip guess)

---

## AB. Initial-State Transfer

`g2_place_04`:

- `STATE_REQUIREMENT_FAILURE` / State(hold…)=FALSE  
- Distinct from mid-run case  
- EXECUTABLE_REPLAY_CONFIRMED  
- Transfers vs original wrong_initial_hold pattern

---

## AC. Reordering Deep Dive

**Clean order:** `put_down` then `change_tool` (empty gripper before tool change).  
**Faulty order:** `change_tool` then `put_down` (swap_children on screw sequence).

BTRACE:

- Requirement gaps around `is_empty(defaultgripper)`  
- **No ORDER / ORDER_REPAIR hypothesis**  
- Primary = tip State  
- validation UNRESOLVED  

Classification: **wrong attribution** (outcome D in §12), revealing missing order-hypothesis promotion / unsupported ordering confirmation — **not** implemented here.

---

## AD. New Behavior-Schema Generalization

| Schema | Scenarios | Outcome |
|---|---|---|
| put_down | chair_01, gear_02 | CORRECT (Present=FALSE) |
| insert | gear_01 (effect), gear_03 (subst) | effect CORRECT; subst UNKNOWN |
| place | place_01 (subst), place_03 (effect) | effect CORRECT; subst UNKNOWN |

Not hard-coded solely to change_tool / pick_up / screw.

---

## AE. New Predicate Generalization

`is_inserted_to` / `is_placed_to` / chair relations appeared in requirement graphs without scenario-specific branches. Effect causality used these predicates successfully on insert/place null-effect cases. No special handling required.

---

## AF. Structural Novelty Analysis

Higher novelty Chair cases `01`–`03` succeeded. Highest novelty REORDERING failed with wrong tip. Topology-unseen trees still supported missing/structure/execution transfer. Object substitution alone insufficient to explain all successes — structure and execution also transferred.

---

## AG. Root Cause vs Failed-Node Analysis

| Class (oracle) | Notes |
|---|---|
| ROOT_IS_UPSTREAM_OF_FAILED_NODE | majority of planted faults (DOWNSTREAM_SYMPTOM) |
| ROOT_IS_EFFECT | null-effect cases |
| ROOT_IS_STATE | initial / mid-run |
| ROOT_IS_STRUCTURAL / order | reordering |

**NONLOCAL_ROOT_CAUSE_ACCURACY** (oracle `DOWNSTREAM_SYMPTOM`): **2 / 7 correct** among that label in aggregate JSON — driven by UNKNOWNs + reordering wrong. Among **resolved** nonlocal existing-family cases that BTRACE answered, tip-blame was avoided on missing put_down (chair_01, gear_02).

Evidence against pure tip blame: missing/structure/effect/initial successes name upstream/non-tip causes.

---

## AH. Semantic Coverage Audit

Wrong/UNKNOWN cases had catalogue contracts available; producer/consumer lookup ran. Failures not classified as missing catalogue entries. Substitution non-firing is discovery/path limitation, not absent `insert`/`place` schemas.

---

## AI. Trace Coverage Audit

Traces contained action executions, statuses, and state snapshots needed for effect/state/missing families. No UNKNOWN attributed to missing ticks.

---

## AJ. Intervention / Replay Coverage Audit

| Pattern | Observation |
|---|---|
| MISSING / STRUCTURE / INITIAL | often EXECUTABLE_REPLAY_CONFIRMED |
| EXECUTION / EFFECT | often symbolic / UNRESOLVED validation but correct match |
| MID_RUN | hyp present; AC2 fail |
| REORDERING | no ORDER intervention (by design / architecture) |
| SUBSTITUTION | no REPLACE_BEHAVIOR primary |

---

## AK. Hypothesis Inventory

See `g3_hypothesis_inventory.json`. Headline: ORDER never listed; SUBSTITUTION never listed on gear_03/place_01; MID_RUN listed on gear_04; UNEXPECTED_STRUCTURE on chair_02; MISSING on put_down cases.

---

## AL. AC1 / AC2 / AC3 Inventory

See `g3_ac_inventory.json`. Mid-run: AC1 true-ish paths with AC2 false → not actual. Wrong reorder primary remained UNRESOLVED (not full AC confirmation).

---

## AM. Per-Tree Metrics

| Tree | Correct | Wrong | UNKNOWN | Resolved precision |
|---|---|---|---|---|
| CHAIR (holdout) | 3/4 | 1 | 0 | 75% |
| GEARSET | 2/4 | 0 | 2 | 100% |
| PLACE | 2/4 | 0 | 2 | 100% |

---

## AN. Holdout Metrics

Chair: **3/4 correct, 1 wrong (NEW_FAMILY), 0 UNKNOWN**. Existing-family holdout subset **3/3**.

---

## AO. Existing-Family Metrics

**7/11 correct, 0 wrong, 4 UNKNOWN, precision 100%, coverage 63.6%.**

---

## AP. New-Family Metrics

REORDERING: **0 correct, 1 wrong, 0 UNKNOWN**; hypothesis coverage for ORDER = 0.

---

## AQ. Direct-Static Fault Metrics

G2 DIRECT_STATIC_BT_EDIT (6): **3 correct, 1 wrong (reorder), 2 UNKNOWN** → precision 75%, coverage 50%.

Direct static defects on unseen trees: identifiable when family is already supported (missing/structure); reorder edit not correctly diagnosed.

---

## AR. Runtime / Effect Fault Metrics

CF-only runtime/effect (3): **3/3 correct, 0 wrong** (chair_03 execution + two null-effects). Execution/effect reasoning transferred.

---

## AS. State / Ambiguity Metrics

| Case | Outcome |
|---|---|
| mid-run environment (`g2_gear_04`) | HEALTHY_UNKNOWN |
| initial state (`g2_place_04`) | CORRECT |
| parameter ambiguity (`g2_place_02`) | HEALTHY_UNKNOWN |

Not collapsed into a single “hard” bin without labels.

---

## AT. Nonlocal Root-Cause Accuracy

Among oracle DOWNSTREAM_SYMPTOM scenarios: see aggregate `nonlocal_root_cause_accuracy` (**2/7** raw). Meaningful successes: missing put_down diagnoses upstream of tip empty-gripper. Failure mode: reorder tip-state wrong.

---

## AU. Original 12 vs New 12 Comparison

| | Original lamp | New cross-BT |
|---|---|---|
| Correct | **8/12 (66.7%)** | **7/12 (58.3%)** |
| Wrong | **0** | **1** |
| UNKNOWN | **4** | **4** |
| Resolved precision | **100%** | **87.5%** |
| Existing-family only | — | **7/11, 0 wrong, 100% precision** |

No statistical equivalence claimed (n=12).

---

## AV. Calibration / Precision Analysis

- Existing-family transfer kept **zero wrong**.  
- Aggregate precision drop entirely from **one NEW_FAMILY wrong**.  
- Four UNKNOWNs abstained rather than guess.  
- Raw accuracy alone would understate: 7/12 with near-perfect existing-family precision is calibrated transfer with a known reorder gap.

---

## AW. Generalization Successes

- Missing behavior → `put_down` on Chair + Gearset  
- Unexpected structure removal on Chair holdout  
- Execution fault on holdout pick_up  
- Effect failure → insert and place  
- Initial-state diagnosis on Place  
- Zero wrong on 11 existing-family scenarios  

---

## AX. Generalization Limitations

- REORDERING: no ORDER hyp; tip-state wrong available  
- SUBSTITUTION discovery did not fire on insert/place swaps  
- Mid-run AC2 confirmation failed on Gearset  
- Parameter binding remained unresolved on Place  
- Do not claim cross-domain or universal BT generalization  

---

## AY. Production Name-Leak Audit

Search of production causal modules for behavior/object-specific branches (`screw`/`lampbulb`/`clampgripper` equality gates): **0 hits** in `btrace/shared` causal reasoning. Domain catalogue naturally contains names (knowledge, not hard-coded causal ifs). **No fixes applied.**

---

## AZ. Registry / Knowledge Dependency

CATALOGUE_ONLY throughout. Registry **not** enabled post-hoc. Failures not rescued by Registry.

---

## BA. Original Benchmark Regression

Frozen `phase33_corrected_benchmark_fidelity` / R4 catalogue_only summaries remain **`v2: 8/12`** with **0 wrong available / 4 unknownish** in frozen artifacts. G3 harness did not re-mutate those artifacts. K1/R0 tests asserting `8/12` **passed**.

---

## BB. G2 Integrity Regression

- `immutable_for_g3=true`  
- Embedded `oracle_hash` matches manifest for all 12  
- Runtime file fingerprints match G3 pre-run snapshot  
- Clean tree fingerprints unchanged in manifest  
- G2 pytest suite **passed**  

---

## BC. Tests

| Suite | Result |
|---|---|
| `test_g2_cross_bt_benchmark.py` + K1 + R0 + prompt10 | **55 passed** |
| `test_g3_oracle_isolation.py` | added; isolation + integrity |

---

## BD. Production-Diff Audit

**Expected / present G3 additions only:**

- `coral_pipeline/experiments/g3_cross_bt_generalization_evaluation/run_g3.py`  
- `coral_pipeline/btrace/tests/test_g3_oracle_isolation.py`  
- `coral_pipeline/btrace_outputs/baselines/g3_cross_bt_generalization_evaluation/**`  

**Forbidden changes (none applied):** BTRACE causal modules, G2 fault definitions/runtime/oracle, kios-main algorithm, Registry causal semantics.

Workspace has no git root here; audit is path-based (no edits under `btrace/shared/` for G3).

---

## BE. Threats to Validity

- n=12, three trees, one domain (KIOS manipulation)  
- Matching is semantic (M0–M10), not string identity — rules frozen pre-aggregate  
- Some CORRECT primaries have `validation_class=UNRESOLVED` (counted available if ≠ UNKNOWN keys, consistent with prior eval)  
- Conservative HEALTHY vs ARCHITECTURAL may under-count architectural UNKNOWNs on substitution  
- Chair success on 3 existing families ≠ universal holdout proof  

---

## BF. Supported Scientific Claims

1. Frozen BTRACE **transfers** several causal families to unseen BTs without modification.  
2. On existing-family scenarios, **resolved precision remained 100% (0 wrong)**.  
3. Chair holdout shows transfer for missing/structure/execution.  
4. Effect and initial-state reasoning generalize to insert/place/new objects.  
5. System often **abstains** rather than invent wrong roots (except NEW_FAMILY reorder).  

Wording: **cross-BT / unseen-tree / within-domain** generalization — **not** cross-domain.

---

## BG. Unsupported Claims

- Universal BT generalization  
- Cross-domain generalization  
- Substitution fully generalizes to insert/place  
- Ordering causality is solved  
- Statistical equivalence to original 8/12  

---

## BH. G3 Credibility Invariants

- Oracle isolation asserted and tested  
- G2 immutable  
- CATALOGUE_ONLY fixed  
- No BTRACE causal edits  
- No REORDERING implementation  
- No KIOS repair  
- No post-hoc matching relaxation  
- No Registry score rescue  

---

## BI. G3 Scientific Verdict

**GENERALIZATION_VALID_WITH_KNOWN_ARCHITECTURAL_GAPS**

Rationale: existing-family transfer is strong (7/11, **0 wrong**, precision 100%); Chair holdout succeeds on supported families; limitations concentrate on **REORDERING** (wrong tip), **substitution discovery non-transfer**, and **temporal/parameter confirmation** — calibrated gaps, not wholesale causal collapse. One wrong attribution on a pre-declared new family prevents `GENERALIZATION_VALIDATED_FREEZE` and is not “substantial wrong on existing families” (`CAUSAL_GENERALIZATION_FAILURE`).

---

## BJ. Recommended Next Step

**FREEZE_AND_WRITE_GENERALIZATION_RESULTS**

G3 artifacts and this report are the freeze record. Future architecture work (ORDER confirmation, substitution discovery transfer) may be scheduled later as **INVESTIGATE_ARCHITECTURAL_GAP_LATER** — **not implemented now**.

---

### Final stop

G3 complete. No BTRACE changes. No new causal operators. No reordering implementation. No KIOS repair. No Registry rescue. No benchmark mutation.
