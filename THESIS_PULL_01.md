# THESIS_PULL_01 — read-only extraction for thesis writing

Generated 2026-10-13. Read-only pull. No model calls, no code changes, no reruns,
no new flags were used in producing this document.

Repository root: `/home/myid/mrb19097/Downloads/RE-BT-Espresso-main_fin/RE-BT-Espresso-main`

---

## 0. Gate — corpus hash verification

**Status: PASS. Extraction proceeded.**

The hash was recomputed with the algorithm the manifest names, reproduced from the
generation script rather than guessed:

- `sha256_obj(obj) = sha256(json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False).encode("utf-8"))`
  — `coral_pipeline/btrace_outputs/v13_benchmark_120/btlib.py:42-45`
- per-scenario: `sha256_obj({name: sha256_obj(read_json(sdir/name)) for name in CONTENT_FILES})`
  — `coral_pipeline/btrace_outputs/v13_benchmark_120/build_corpus.py:373-375`
- `CONTENT_FILES` — `build_corpus.py:334-343`: `clean_tree.json`, `faulted_tree.json`,
  `tree_diff.json`, `mutation.json`, `oracle.json`, `ground_truth_remedy.json`,
  `world_initial.json`, `scenario.json`
- combined: `sha256_obj(hashes)` — `build_corpus.py:682`

| check | result |
|---|---|
| manifest `benchmark_id` | `closed_loop_120` |
| manifest `n_scenarios` | 138 |
| recorded per-scenario hash entries | 138 |
| scenario directories present | 138 |
| missing scenario directories | none |
| extra scenario directories | none |
| per-scenario hash mismatches | **0** |
| recorded `combined_hash` | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| recomputed `combined_hash` | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| **match** | **True** |

Manifest path: `coral_pipeline/btrace_outputs/closed_loop_120/FREEZE_MANIFEST.json`
sha256 `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a`

Manifest also records: `frozen_utc` 2026-10-04T22:56:10.441524+00:00, `git_commit`
`19e1815a53e27d7caddd7443eaab2d6a7dba3870`, `generation_script`
`btrace_outputs/v13_benchmark_120/build_corpus.py`, `excluded_pairs_count` 37,
`prevalidation_ok` true, `btrace_not_run_during_construction` true.

### A note on the `§` references in the request

There is no single document called "closed_loop_120 results" with numbered sections.
The figures requested live in two separate reports, and neither numbers its headings.
I resolved each `§` reference **by content**, and state below which heading each
number was mapped onto. Where a heading could plausibly answer the request in more
than one form (strict vs. loose scoring), both are transcribed.

---

# Part A — figures

## A1. Per-method verdict counts, and the union of the baselines

Resolved to: `closed_loop_120_baselines/REPORT.md`, headings
*"Verdicts — 120 planted faults, strict"* (line 21), *"Verdicts — 120 planted faults,
loose"* (line 33), and *"The union of the baselines"* (line 85).

- Artifact: `coral_pipeline/btrace_outputs/closed_loop_120_baselines/REPORT.md`
- sha256: `3e597151dc56b4ed547d9f8d02bc9c292fad3ac80e49b14aa4ae76292d9407cf`
- **Unit: scenarios** (120 planted faults), not rows.

### Strict (transcribed verbatim)

| method | correct | wrong | unknown | multiple | accuracy |
| --- | --- | --- | --- | --- | --- |
| M0 | 14 | 106 | 0 | 0 | 11.7% |
| M1 | 0 | 3 | 117 | 0 | 0.0% |
| M2 | 14 | 106 | 0 | 0 | 11.7% |
| B1 | 10 | 78 | 32 | 0 | 8.3% |
| B2 | 0 | 0 | 120 | 0 | 0.0% |
| B1P | 10 | 78 | 32 | 0 | 8.3% |
| BTCause | 84 | 2 | 17 | 17 | 70.0% |

### Loose (transcribed verbatim)

| method | correct | wrong | unknown | multiple |
| --- | --- | --- | --- | --- |
| M0 | 29 | 91 | 0 | 0 |
| M1 | 0 | 3 | 117 | 0 |
| M2 | 29 | 91 | 0 | 0 |
| B1 | 15 | 73 | 32 | 0 |
| B2 | 0 | 0 | 120 | 0 |
| B1P | 15 | 73 | 32 | 0 |
| BTCause | 83 | 3 | 17 | 17 |

### The union of the baselines (transcribed verbatim)

| quantity | value |
| --- | --- |
| union of M0, M1, M2, B1, B2 correct | 14 |
| M0 alone correct | 14 |
| **union exceeds M0** | **False** |
| scenarios the union adds beyond M0 | 0 |
| BTCause correct | 84 |
| union correct where BTCause is not | RT017, RT018, RT019 |

**How the union relates to M0's correct set**, as stated in the artifact: the union of
all five baselines is correct on 14 scenarios; M0 alone is correct on 14; the union
adds nothing (`union_exceeds_M0 = False`, 0 scenarios added). The report's Finding 3
further records that B1's correct set is a strict subset of M0's
(`correct_set_is_subset_of_M0 = True`), and Finding 2 that M2's claim equals M0's on
120/120 with the same strict verdict on 120/120.

The "five baselines" in the union are **M0, M1, M2, B1, B2**. B1P and BTCause appear in
the verdict tables but are not members of that union.

Header note carried by the same artifact: every method is scored by the same entry
point, `score_diagnosis(diag, oracle)`, strict and loose; the scorer is referred to in
this report as **SCORE-003**. BTCause was **not re-run** — its figures come from the
one-shot v13 pass already recorded on this corpus.

## A2. Negative controls — cause named on how many of the 18 healthy trees

Same artifact and sha256 as A1, heading *"Negative controls — how many of the 18 each
method named a cause on"* (line 96). **Unit: scenarios (18).**

| method | named a cause | abstained | n |
| --- | --- | --- | --- |
| M0 | 0 | 18 | 18 |
| M1 | 0 | 18 | 18 |
| M2 | 18 | 0 | 18 |
| B1 | 0 | 18 | 18 |
| B2 | 0 | 18 | 18 |
| B1P | 0 | 18 | 18 |
| BTCause | 0 | 18 | 18 |

Caveat transcribed verbatim from the artifact:

> M2 is the only method that names a cause on a run that succeeded. M0, B1 and B2
> abstain there only because a successful run has no failed node to report — not
> because they detected anything.

## A3. Per-arm headline and sidesteps

Resolved to: `closed_loop_120_run/REPORT.md`, headings *"Headline, per arm"* (line 51)
and *"Sidesteps by the attempt at which V3 detected them"* (line 336).

- Artifact: `coral_pipeline/btrace_outputs/closed_loop_120_run/REPORT.md`
- sha256: `d0bb774bb31cd732b19dd3f4c22249b3b9013598ee9ea65e19b19542d26252e1`
- **Unit: scenarios** (120 per arm).
- Run configuration recorded in the artifact header: model `gpt-4o`, temperature 0.0,
  V3 addresses-fault on in every arm, sealed v13 arm matches its manifest (True).

| metric | L1 | LA | LB |
| --- | --- | --- | --- |
| scenarios | 120 | 120 | 120 |
| goal reached (= one-shot 'repaired') | 88 | 100 | 107 |
| **repaired** (goal reached, V3-addressed) | 79 | 90 | 91 |
| **correct diagnosis + working repair** | 68 | 75 | 76 |
| **V3-addressed with a correct diagnosis** | 68 | 75 | 76 |
| **sidesteps** | 9 | 10 | 16 |
| live model calls | 70 | 147 | 132 |
| total tokens | 519764 | 1129685 | 993827 |
| median tokens / scenario | 6784 | 6824 | 6826 |
| mean tokens / scenario | 4331.4 | 9414.0 | 8281.9 |
| cost USD | 1.73 | 3.76 | 3.28 |
| attempts with no new information | 0 | 31 | 13 |

Definition carried with the table, verbatim:

> A sidestep reaches the goal but does not address the fault, and the loop escalates
> it. So *goal reached* is the count comparable to the one-shot's "repaired";
> *repaired* is that minus the sidesteps. Both are shown, because collapsing them
> would hide the tradeoff this experiment exists to measure.

### Sidesteps by detection attempt — NOT summed, as instructed

| arm | total | by attempt detected | inherited (attempt 1) | created by the loop (attempt > 1) |
| --- | --- | --- | --- | --- |
| L1 | 9 | {'1': 9} | 9 | 0 |
| LA | 10 | {'1': 9, '3': 1} | 9 | 1 |
| LB | 16 | {'1': 9, '2': 4, '4': 2, '5': 1} | 9 | 7 |

Rubric carried with that table, verbatim:

> A sidestep detected at attempt 1 is inherited from the baseline. One detected at
> attempt 3 was created by carrying a repaired tree forward. They are different events
> and are never summed.

The L1 one-shot baseline figures are also stated separately in the same artifact
(heading *"The one-shot baseline L1 is gated against"*, line 37): repaired (goal
reached) 88/120; correct diagnosis + repaired 75; V3-addressed 79, of those with a
correct diagnosis 70; sidesteps 9; typed edit used on 50, model calls 70.

These line-37 bullets are **not** the same record as the L1 column of the headline
table, despite the shared label. `REPORT.json` keeps them under two separate keys:

| quantity | `/oneshot/` | `/arms/L1/` |
|---|---|---|
| goal reached | `repaired` = 88 | `goal_reached` = 88 |
| goal reached + correct diagnosis | — | `goal_reached_and_correct` = 73 |
| V3-addressed | `v3_addressed` = 79 | `repaired` = 79, `v3_addressed` = 79 |
| V3-addressed + correct diagnosis | `v3_addressed_and_correct` = 70 | `v3_addressed_and_correct` = 68 |
| correct + repaired | `correct_and_repaired` = 75 | `correct_and_repaired` = 68 |

Two things to carry into the thesis. First, the word *repaired* means **goal-reached**
in the `/oneshot/` record and **V3-addressed** in the `/arms/L1/` record; the 88-vs-79
gap is that definition change, not a result. Second, both records agree that
V3-addressed = 79, but disagree on how many of those 79 also had a correct diagnosis
(70 vs 68). `/oneshot/` and `/arms/L1/` are two separate executions of the same
configuration, and the artifact states the cause directly (heading *"Step 2 hard gate"*,
line 45): the step-2 gate **PASSED** with 0 deterministic mismatches, but *"on the model
branch gpt-4o is not deterministic even at temperature 0 ... of 70 scenarios, 40
returned an identical proposal and 60 the identical outcome label."* Quote whichever
record you cite, and name which one it is.

## A4. action_naming_120 C_TABLE — subset sizes and C3

- Artifact: `coral_pipeline/btrace_outputs/action_naming_120/C_TABLE.json`
- sha256: `e7e4d21525666403f6a798c4524a80b003190fcbc601762c7e8d00d4955f89fd`
- **Unit: scenarios.** The artifact states this itself:
  `"unit": "SCENARIOS (never rows); all5 = correct on all 5 repetitions"`.
- Pair semantics confirmed in the generator: `make_c_table.py:35` —
  `"""-> (all5, >=1) as SCENARIO counts."""`. So every `[a, b]` below is
  `[all-5, at-least-1]`.

### Subset sizes

From `action_naming_120/STEP1.md` (sha256
`edf8a4ad94f9622c9284ce6024b3680efaae5e97e1ea1a32c06b81d6838a2f37`), heading *"1c — the
run populations"*, transcribed verbatim:

| subset | definition | n | arms |
|---|---|---|---|
| **S** | deterministic edit applies and the planner's choice is recorded (z345 ARM_D1: applicable_edit_exists and edit_kind non-null) | 79 | all three |
| **H** | blocked (no applicable edit) but the diagnosis resolves a target of one of the three address types | 19 | AN-free, AN-listed |
| **excluded** | no resolvable target of any address type | 22 | — |
| **ALL** | every planted fault | 120 | AN-nodiag only |
| controls | negative controls, every arm per §9.9 | 18 | all three |

S + H + excluded = 79 + 19 + 22 = 120.

### C3 on subset S

| arm | n (subset S) | C3 all-5 | C3 at-least-1 |
|---|---|---|---|
| D1 | 79 | **73** | **73** |
| AN-listed | 79 | 60 | 61 |
| AN-free | 79 | 54 | 61 |
| AN-nodiag | 79 | 26 | 33 |

D1 is deterministic, so its C_TABLE entry is a single scalar (`/d1/*/C3 = 73`), not a
pair; all-5 and at-least-1 coincide by construction. The C_TABLE carries two D1 rows,
`counting_alias_contested` and `excluding_alias_contested`; **both record C3 = 73 on
n = 79**, so the choice does not affect this figure. (They differ on C1 only:
kind-only 75 vs 71; strict 54 in both.)

### Which flag configuration D1 ran under

D1 is not a fresh run; `D1_YARDSTICK.json` records its source as
`"arm": "deterministic_only_120/z345_arms/z345/ARM_D1.json"`.

The `z345` stack is named verbatim in
`action_restriction_120/write_provenance.py:110-114`:

> Step 0 introduced no flag of its own. Pass 1 runs the sealed v13 arm with every Y/Z
> flag off -- the state ARM_D1.json records and the state the section 6 hard gate must
> reproduce. Pass 2 adds **Y1+Y2+Z1+Z3+Z4+Z5, the sealed z345 stack**.

So: **D1 ran under the sealed v13 arm plus Y1+Y2+Z1+Z3+Z4+Z5 (the z345 stack).**
`D1_YARDSTICK.json` additionally records `V0_reproduces_sealed: true` and
`n_scored: 79`.

## A5. deterministic_only_120 headline

- Artifact: `coral_pipeline/btrace_outputs/deterministic_only_120/REPORT.md`
- sha256: `91c95984b04c19526e7fb33f8a0724b78c8028b54ea807c1f425469ddb0c60f5`
- **Unit: scenarios** (120 positives per arm).

| measure | D1 | DA | DB |
| --- | --- | --- | --- |
| scenarios (positives) | 120 | 120 | 120 |
| **scenarios with an applicable edit** | 50 | 50 | 50 |
| goal reached | 50 | 50 | 50 |
| **V3-addressed** | 46 | 46 | 46 |
| correct diagnosis + repaired | 46 | 46 | 46 |
| sidesteps | 4 | 4 | 4 |
| model calls | 0 | 0 | 0 |

Two statements carried with the table, transcribed verbatim:

> **closed_loop_120 was already opened by the closed-loop experiment. This is a
> MEASUREMENT RE-RUN, not a held-out evaluation, and no figure here should be read as
> one.**

> The model path is disabled by monkeypatching 5 entry points to raise
> `ModelCallAttempted` — `run_r4_r5._invoke_with_retry, run_r4_r5._ensure_key,
> run_rq4_kios_abcd._invoke_rq4, repair_loop120.llm_propose, openai.OpenAI` — so a
> silent fallback is impossible. **Model calls attempted: {'D1': 0, 'DA': 0, 'DB': 0}.**

### Flag configuration for A5

From `deterministic_only_120/RUN_PROVENANCE.json` (sha256
`f990a720eccd578eae4ae4fa39d701cc0f3ce374e8c5cef1d720484f9ede52fd`), run started
2026-10-08T21:53:20Z, `git_commit` `coral_pipeline:19e1815a53e27d7caddd7443eaab2d6a7dba3870`,
`PYTHONHASHSEED` 0.

Sealed v13 arm, `matches_sealed_manifest: true`, algorithm manifest hash
`8f1d416342304f9774b1222762ee1170725139cc97289914efaf8f12e0b6c5ca`.

Overlay label as recorded:
`v13+H4+B2_REMEDY+J1+K1+L1+L3+I2+M2+L3S+CE+P2+P2S+Q1+R1+Q1R+A9C+S1+S2+S3+T1+T1H+H2T+U1+L4+U2+W1+X1A+X1C+X2+X2A (H5 off, I1 off, L2 off)`

- **flags on (50):** A2, A4, A6, A7, A8, A9B, A9C, B2, B2_REMEDY, C1, CE, D1, D1B,
  D1_CF_GUARD, D1_PATH_FIRST, D1_SKELETON_REBUILD, E1, F1, G1, G2, H1, H2, H2T, H3,
  H4, I2, J1, K1, L1, L3, L3S, L4, M2, P2, P2S, Q1, Q1R, R1, S1, S2, S3, T1, T1H, U1,
  U2, W1, X1A, X1C, X2, X2A
- **flags off (13):** A1, A3, A5, A9, D1A, H5, I1, L2, M1, N1, P1, SKIP_STEP7, T2
- snapshot size: 63 flags
- **No Y or Z flags are present in this snapshot.** This run predates the Y/Z work, so
  A5's D1 is **not** the same configuration as A4's D1 (which is the z345 stack).
  The two D1 labels refer to different arms and should not be cross-read.

---

# Part B — system description

## B1. The world definition

- Artifact: `kios-main/data/world_definition.json`
- sha256: `9e6144eae366b6148eccb4c1405cef0b0cc73fec12d836b3e76220ea1a143fa8`
- Size: 4754 bytes. Top-level keys: `properties`, `constraints`, `relations`, `actions`.

### Task domain, in one paragraph

This is a **single-arm robotic assembly domain** (the KIOS domain). One manipulator,
`left_hand`, carries exactly one interchangeable gripper at a time — `clampgripper`,
`parallelgripper`, `inwardgripper`, `outwardgripper` or `defaultgripper` — and uses it
to join rigid parts. The missions in this corpus are gearbox assembly (shafts into
gearbase holes, gears onto shafts), chair assembly (legs into seat threads, nuts onto
seat bolts) and lamp assembly (bulb into base, shade onto bulb). The three joining
mechanisms are *insert*, *screw* and *place*, each with an inverse (*pull*, *unscrew*,
*detach*), and parts are moved by *pick_up* / *put_down*. Which gripper may touch which
part is fixed per scenario by `can_manipulate` facts, and which part may join which is
fixed by `can_insert_to` / `can_screw_to` / `can_place_to`. Because the hand holds one
tool and the tool holds one part, almost every mission is a strictly ordered chain —
equip the right gripper, grasp the part, join it — which is what makes a single planted
fault anywhere in the chain block the goal, and what makes single-locus diagnosis a
meaningful question.

### Predicates

The file declares predicates in three groups. **Properties** are unary; **constraints**
and **relations** are binary.

| group | predicate | arity |
|---|---|---|
| properties | `is_empty` | 1 |
| properties | `is_equippable` | 1 |
| constraints | `can_manipulate` | 2 |
| constraints | `can_screw_to` | 2 |
| constraints | `can_insert_to` | 2 |
| constraints | `can_place_to` | 2 |
| relations | `hold` | 2 |
| relations | `is_inserted_to` | 2 |
| relations | `is_screwed_to` | 2 |
| relations | `is_placed_to` | 2 |

Constraints are static capability facts (never added or deleted by any action schema
below); relations are the mutable world state.

### Object types

**The file declares no type system.** Types are implicit in the schema variable names:
`?hand`, `?tool`, `?part` / `?part1` / `?part2`. The three roles are recoverable per
action from the `template` field, and the extractor that does so is
`parameter_map(action_name, params, world_definition)` at
`coral_pipeline/btrace/integrations/kios/contracts.py:98-109`, which zips template
placeholders to arguments. Instance names in `world_initial.json` fall into the same
three roles — e.g. hand `left_hand`; tools `clampgripper`, `parallelgripper`,
`inwardgripper`, `outwardgripper`, `defaultgripper`; parts `gear1..3`, `shaft1..3`,
`gearbase`, `gearbase_hole1`, `gearbase_hole3`, and the chair/lamp equivalents.

### Action schemas — all 11, verbatim

| action | template | preconditions | effects |
|---|---|---|---|
| `pick_up` | `pick_up(?hand, ?tool, ?part)` | `is_empty ?tool`; `hold ?hand ?tool`; `can_manipulate ?tool ?part` | `hold ?tool ?part`; `(not (is_empty ?tool))` |
| `put_down` | `put_down(?hand, ?tool, ?part)` | `hold ?tool ?part`; `hold ?hand ?tool` | `(not (hold ?tool ?part))`; `is_empty ?tool` |
| `place` | `place(?hand, ?tool, ?part1, ?part2)` | `hold ?hand ?tool`; `hold ?tool ?part1`; `can_place_to ?part1 ?part2` | `(not (hold ?tool ?part1))`; `is_empty ?tool`; `is_placed_to ?part1 ?part2` |
| `detach` | `detach(?hand, ?tool, ?part1, ?part2)` | `hold ?hand ?tool`; `is_empty ?tool`; `can_manipulate ?tool ?part1`; `is_placed_to ?part1 ?part2` | `hold ?tool ?part1`; `(not (is_empty ?tool))`; `(not (is_placed_to ?part1 ?part2))` |
| `insert` | `insert(?hand, ?tool, ?part1, ?part2)` | `hold ?hand ?tool`; `hold ?tool ?part1`; `can_insert_to ?part1 ?part2` | `(not (hold ?tool ?part1))`; `is_empty ?tool`; `is_inserted_to ?part1 ?part2` |
| `pull` | `pull(?hand, ?tool, ?part1, ?part2)` | `hold ?hand ?tool`; `is_empty ?tool`; `is_inserted_to ?part1 ?part2`; `can_manipulate ?tool ?part1` | `hold ?tool ?part1`; `(not (is_empty ?tool))`; `(not (is_inserted_to ?part1 ?part2))` |
| `screw` | `screw(?hand, ?tool, ?part1, ?part2)` | `hold ?hand ?tool`; `hold ?tool ?part1`; `can_screw_to ?part1 ?part2` | `(not (hold ?tool ?part1))`; `is_empty ?tool`; `is_screwed_to ?part1 ?part2` |
| `unscrew` | `unscrew(?hand, ?tool, ?part1, ?part2)` | `hold ?hand ?tool`; `is_empty ?tool`; `is_screwed_to ?part1 ?part2`; `can_manipulate ?tool ?part1` | `hold ?tool ?part1`; `(not (is_empty ?tool))`; `(not (is_screwed_to ?part1 ?part2))` |
| `load_tool` | `load_tool(?hand, ?tool)` | `is_equippable ?tool`; `is_empty ?hand` | `(not (is_empty ?hand))`; `(not (is_equippable ?tool))`; `hold ?hand ?tool` |
| `unload_tool` | `unload_tool(?hand, ?tool)` | `hold ?hand ?tool`; `is_empty ?tool` | `is_empty ?hand`; `is_equippable ?tool`; `(not (hold ?hand ?tool))` |
| `change_tool` | `change_tool(?hand, ?tool1, ?tool2)` | `hold ?hand ?tool1`; `is_empty ?tool1` | `hold ?hand ?tool2`; `(not (hold ?hand ?tool1))` |

Two observations worth a footnote in the thesis, both visible in the table above and
neither inferred. `change_tool` has `?tool2` in its effects but not in its
preconditions — it does not require `is_equippable ?tool2` the way `load_tool` does, so
it is the one schema that can establish `hold` on a tool with no precondition on that
tool. And `hold` is overloaded across two roles: `hold ?hand ?tool` and
`hold ?tool ?part`.

## B2. Pipeline steps 0 through 16

The artifact names are written by one function,
`export_btrace_step_artifacts(...)` at
`coral_pipeline/btrace/integrations/generic_runtime_pipeline.py:144` (sha256
`88a147cccc2b58f6a6a15dc1b7e6b492b2f8da3125d000c15236f108a6c715fe`); step0–step7 paths
are declared at lines 198–206 and steps 8–16 at lines 288–417. That function is the
**writer**. The **computation** happens in `BTRACERunner.run(...)` at
`coral_pipeline/btrace/runner.py:123` (sha256
`fe4e697ab055caa24f1d96c85ad122c6220eb66cb1b6bdf2339855f014b1f5bc`), which returns a
`BTRACEResult` whose fields (declared at `runner.py:82-95`) the writer serialises.
Both columns are given below.

| step | artifact | one-line purpose | computed at | written at |
|---|---|---|---|---|
| 0 | `step0_metadata.json` | Run identity and capability flags for the scenario. | assembled by the caller and passed in as `metadata` | `generic_runtime_pipeline.py:198` |
| 1 | `step1_tick_capture.json` | The raw tick trace plus the node structure map it is validated against. | `EnhancedExecutionLogger` (`btrace/step1_tick_capture/execution_logger.py:10`) and `build_structure_map` (`.../structure_extractor.py:30`); coverage checked by `validate_tick_records_against_structure_map` | `generic_runtime_pipeline.py:199` |
| 2 | `step2_temporal_analysis.json` | Frequent status patterns and changepoints over the trace. | `TemporalAnalyzer.analyze_patterns()` / `.detect_changepoints()` — `runner.py:142,145,146` | `generic_runtime_pipeline.py:200` |
| 3 | `step3_causal_graph.json` | Candidate failure nodes and the dependency DAG over them. | `CausalGraphBuilder().build(...)` — `runner.py:121`, called at `runner.py:148` | `generic_runtime_pipeline.py:201` |
| 4 | `step4_causality_testing.json` | Halpern–Pearl actual-causation test per candidate, plus chain ordering. | `HalpernPearlTester.test_all_candidates(...)` — `runner.py:173`; `build_chain_ordering` — `runner.py:185` | `generic_runtime_pipeline.py:202` |
| 5 | `step5_explanation.json` (+ `step5_llm_report.md`) | Natural-language mission explanation over the confirmed causes. | `Explainer.explain_mission()` — `runner.py:200`; optional `LLMReportWriter.generate_report(...)` — `runner.py:229` | `generic_runtime_pipeline.py:203-204` |
| 6 | `step6_merit.json` | MERIT quality score for the explanation. | `MERITScorer(...).score()` — `runner.py:236-245` | `generic_runtime_pipeline.py:205` |
| 7 | `step7_replay.json` / `.html` | Interactive replay rendering of the trace. | `build_replay_payload` / `write_replay_json` / `write_replay_html` (`btrace/step7_visualizer`) | `generic_runtime_pipeline.py:206-207` |
| 8 | `step8_semantics.json` | Behavior contracts, contract coverage, and declared-vs-observed overlay. | `collect_contracts` / `overlay_declared_vs_observed` / `summarize_contract_coverage` / `detect_semantic_capabilities` — `runner.py:249-261` | `generic_runtime_pipeline.py:288` |
| 9 | `step9_causal_gaps.json` | Unsatisfied requirements and other contract-level gaps at failure. | `CausalGapAnalyzer(...).analyze()` — `runner.py:262` | `generic_runtime_pipeline.py:310` |
| 9b | `step9b_failure_directed_dependency_trace.json` | Backward dependency trace from the failure anchor (v2 mode only). | `FailureDirectedDependencyTracer().trace(...)` — `runner.py:275`, gated by `is_dependency_tracing_v2_active()` at `runner.py:274` | `generic_runtime_pipeline.py:323` |
| 10 | `step10_requirement_graph.json` | Requirement/provider graph over schemas, built from the gaps. | `RequirementGraphBuilder(...).build(gap_analysis)` — `runner.py:284` | `generic_runtime_pipeline.py:335` |
| 11 | `step11_semantic_hypotheses.json` | Typed fault hypotheses (the 18 `HYP_*` kinds in B3). | `SemanticHypothesisAnalyzer(...)` — `runner.py:293` | `generic_runtime_pipeline.py:345` |
| 12 | `step12_semantic_counterfactuals.json` | Counterfactual evaluation of each hypothesis. | `SemanticCounterfactualEngine(...)`, `.evaluate_all(semantic_hypotheses)` — `runner.py:306,317` | `generic_runtime_pipeline.py:355` |
| 13 | `step13_semantic_actual_causes.json` | Which hypotheses survive as actual causes. | `SemanticActualCauseAnalyzer(...).analyze(...)` — `runner.py:328` | `generic_runtime_pipeline.py:365` |
| 14 | `step14_causal_evidence_ledger.json` | Reconciles HP results and semantic causes into one evidence ledger. | `CausalEvidenceReconciler(...).build(...)` — `runner.py:362-368` | `generic_runtime_pipeline.py:375` |
| 15 | `step15_executable_replay.json` | Executes candidate interventions to confirm or contradict them. | `ExecutableReplayAnalyzer(...).analyze(causal_evidence_ledger)` — `runner.py:373-379` | `generic_runtime_pipeline.py:385` |
| 15b | `step15b_counterfactual_escalation.json` | Escalates unresolved candidates with extra counterfactual probes. | `CounterfactualEscalationAnalyzer(...)` — `runner.py:345`; `apply_escalation_to_actual_causes` — `runner.py:354` | `generic_runtime_pipeline.py:401` |
| 16 | `step16_final_causal_diagnosis.json` | Selects the single reported root cause and its validation class. | `FinalCausalDiagnosisSynthesizer().synthesize(...)` — `runner.py:420-429` | `generic_runtime_pipeline.py:414` |

Note on counting. The table has **19 stages** — 0 through 16 is 17, plus `9b` and
`15b` — and the writer declares **21 possible output files**, because steps 5 and 7
each write two. Steps 8 onward are written only if the corresponding `BTRACEResult`
field is non-empty (`if caps is not None or contracts:`, `if gap_payload:`, and so on),
so a scenario directory may legitimately hold fewer.

On *this* corpus it does. Every scenario directory under
`closed_loop_120_run/diagnosis/raw_btrace/` holds **18 step files** plus a
`pipeline_index.json`. Three declared outputs are absent from **every** directory:

| absent | why |
|---|---|
| `step7_replay.json`, `step7_replay.html` | the step-7 visualizer did not run in this diagnosis pass |
| `step9b_failure_directed_dependency_trace.json` | gated on `is_dependency_tracing_v2_active()` (`runner.py:274`), which was off |

So if the thesis describes the pipeline as "17 steps" or shows a step-7 replay for a
`closed_loop_120` scenario, both would be wrong against these artifacts. The honest
description is: 19 stages defined, 16 of them producing the 18 files recorded here.

## B3. HYP_TO_REPLAY_KIND and the hypothesis types

### The mapping, complete and verbatim

`coral_pipeline/btrace/shared/hypothesis_intervention.py:84-103` (sha256
`ae38b9510a0738eb97450ba7fe16276faf94cee8d75fc11ea5e0f65c6aedd95b`):

```python
HYP_TO_REPLAY_KIND: Dict[str, str] = {
    HYP_EXECUTION: INT_REMOVE_EXECUTION_FAULT,
    HYP_EFFECT: INT_REMOVE_EFFECT_FAULT,
    HYP_STATE: INT_STATE_INIT_REPAIR,
    HYP_WRONG_INITIAL: INT_STATE_INIT_REPAIR,
    HYP_ENV: INT_ENV_INIT_REPAIR,
    HYP_MISSING: INT_INSERT_BEHAVIOR,
    HYP_SUBSTITUTION: INT_REPLACE_BEHAVIOR,
    HYP_PARAM: INT_REBIND_PARAMETER,
    HYP_REACH: INT_REACHABILITY,
    HYP_ORDER: INT_ORDER,
    HYP_MISPLACEMENT: INT_MOVE_NODE,
    HYP_UNMODELED: INT_UNSUPPORTED,
    HYP_MID_RUN_STATE_LOSS: INT_ENSURE_STATE_BEFORE_BEHAVIOR,
    HYP_UNEXPECTED_STRUCTURE: INT_REMOVE_NODE,
    HYP_CONTROL_FLOW_SUBSTITUTION: INT_REPLACE_CONTROL_NODE,
    HYP_GUARD_POLARITY: INT_WRAP_INVERTER,
    HYP_DECORATOR_PARAMETER: INT_SET_DECORATOR_PARAMETER,
    HYP_MEMORY_RECHECK: INT_SET_SEQUENCE_MEMORY,
}
```

18 entries, total and injective except that `HYP_STATE` and `HYP_WRONG_INITIAL` both map
to `INT_STATE_INIT_REPAIR`.

### Resolved to string literals

`HYP_*` values from `btrace/shared/semantic_fault.py:92-109` (sha256
`7daa2578d62e6b66aadbd947132c761bf6a969fda583bbdb8104e9c59ee89a88`); `INT_*` values from
`btrace/shared/executable_replay.py:52-70` (sha256
`18cfe6afc2eda578a55af03145e1b7adf6589169264b1890f02ecc81796cb04f`). Emission sites are
all in `semantic_fault.py`.

| constant | hypothesis string | → replay kind string | emitted in (`semantic_fault.py`) |
|---|---|---|---|
| `HYP_EXECUTION` | `BEHAVIOR_EXECUTION_FAILURE` | `REMOVE_EXECUTION_FAULT` | `_execution_failures():507`, `_halted_sibling_faults():574` |
| `HYP_EFFECT` | `BEHAVIOR_EFFECT_FAILURE` | `REMOVE_EFFECT_FAULT` | `_effect_failures():643` |
| `HYP_STATE` | `STATE_REQUIREMENT_FAILURE` | `STATE_INITIALIZATION_REPAIR` | `_state_and_environment():706` |
| `HYP_WRONG_INITIAL` | `WRONG_INITIAL_STATE` | `STATE_INITIALIZATION_REPAIR` | `_wrong_initial_hold():747` |
| `HYP_ENV` | `ENVIRONMENTAL_STATE_FAILURE` | `ENVIRONMENT_INITIALIZATION_REPAIR` | `_state_and_environment():685` |
| `HYP_MISSING` | `MISSING_BEHAVIOR_CANDIDATE` | `INSERT_BEHAVIOR` | `_graph_producers():1012` |
| `HYP_SUBSTITUTION` | `BEHAVIOR_SUBSTITUTION_CANDIDATE` | `REPLACE_BEHAVIOR` | `_selector_slot_substitutions():2986`, `_substitution_candidate():3147` |
| `HYP_PARAM` | `PARAMETER_GROUNDING_MISMATCH` | `REBIND_PARAMETER` | `_emit_parameter_hypothesis():3997`, `_parameter_mismatch():4119`, `_parameter_mismatch():4150` |
| `HYP_REACH` | `REACHABILITY_CANDIDATE` | `REACHABILITY_REPAIR` | `_graph_producers():1044` |
| `HYP_ORDER` | `ORDERING_CANDIDATE` | `ORDER_REPAIR` | `_graph_producers():1079`, `_structural_sequence_ordering():1195`, `_structural_sequence_ordering():1227` |
| `HYP_MISPLACEMENT` | `STRUCTURAL_MISPLACEMENT_CANDIDATE` | `MOVE_NODE` | `_structural_misplacement():1317` |
| `HYP_UNMODELED` | `UNMODELED_CAUSE` | `UNSUPPORTED_INTERVENTION` | `_execution_failures():483`, `_effect_failures():619`, `_unmodeled():4177`, `_unmodeled():4190` |
| `HYP_MID_RUN_STATE_LOSS` | `MID_RUN_STATE_LOSS` | `ENSURE_STATE_BEFORE_BEHAVIOR` | `_mid_run_state_loss():805` |
| `HYP_UNEXPECTED_STRUCTURE` | `UNEXPECTED_STRUCTURE_CANDIDATE` | `REMOVE_NODE` | `_unexpected_structure():915`, `_e1_reclassify_inserted_substitution():3276` |
| `HYP_CONTROL_FLOW_SUBSTITUTION` | `CONTROL_FLOW_SUBSTITUTION_CANDIDATE` | `REPLACE_CONTROL_NODE` | `_control_flow_substitutions():1511` |
| `HYP_GUARD_POLARITY` | `GUARD_POLARITY_CANDIDATE` | `WRAP_INVERTER` | `_guard_polarity():1669`, `_guard_polarity():1714` |
| `HYP_DECORATOR_PARAMETER` | `DECORATOR_PARAMETER` | `SET_DECORATOR_PARAMETER` | `_timeout_duration():1946` |
| `HYP_MEMORY_RECHECK` | `MEMORY_RECHECK_CANDIDATE` | `SET_SEQUENCE_MEMORY` | `_memory_recheck():1847` |

`executable_replay.py` defines 19 `INT_*` kinds; the map's 18 entries cover 17 distinct
ones (`STATE_INITIALIZATION_REPAIR` is the shared target). The **two kinds no hypothesis
reaches through this table** are `INT_MAINTAIN_STATE_OVER_INTERVAL`
(`MAINTAIN_STATE_OVER_INTERVAL`) and `INT_UNWRAP_INVERTER` (`UNWRAP_INVERTER`). The
second is worth a sentence in the thesis: `WRAP_INVERTER` is reachable from
`HYP_GUARD_POLARITY`, but `UNWRAP_INVERTER` is not reachable from any hypothesis here,
so the two directions of the inverter fault are not symmetric in this mapping.

A parallel table, `HYP_TO_SYMBOLIC_INTERVENTION_TYPE`, is defined immediately below at
`hypothesis_intervention.py:106`, mapping the same hypotheses to the symbolic Phase-10
backend labels (`BEHAVIOR_SUCCESS`, `EFFECT_REPAIR`, `STATE_REPAIR`,
`SET_INITIAL_STATE`, `ENVIRONMENT_REPAIR`, `InsertAndExecuteBehavior`,
`ReplaceBehavior`, `PARAMETER_REBIND`, `SYMBOLIC_REACHABILITY_REPAIR`, `ORDER_REPAIR`,
`MoveNode`, `UNSUPPORTED`, `ENSURE_STATE_BEFORE_BEHAVIOR`, `RemoveNode`, …). Do not
conflate the two namespaces when writing.

## B4. Step 16 root selection — the four eligibility disqualifiers

File: `coral_pipeline/btrace/shared/final_causal_diagnosis.py` (sha256
`174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871`).

Verbatim, `final_causal_diagnosis.py:1824-1835`:

```python
            eligibility: Dict[str, str] = {}
            for entry in entries:
                if entry.admissibility == EXPLANANDUM_EXCLUDED:
                    eligibility[entry.cause_id] = ELIG_EXPLANANDUM
                elif not entry.actual_cause:
                    eligibility[entry.cause_id] = ELIG_NOT_ACTUAL
                elif entry.admissibility != ADMISSIBLE:
                    eligibility[entry.cause_id] = ELIG_INADMISSIBLE
                elif _is_replay_contradicted(entry):
                    eligibility[entry.cause_id] = ELIG_REPLAY_CONTRADICTED
                else:
                    eligibility[entry.cause_id] = ELIGIBLE
```

The four disqualifiers, in the order tested, with their string values from
`final_causal_diagnosis.py:67-75`:

| # | test | label constant | string value |
|---|---|---|---|
| 1 | `entry.admissibility == EXPLANANDUM_EXCLUDED` | `ELIG_EXPLANANDUM` | `EXPLANANDUM_EXCLUDED` |
| 2 | `not entry.actual_cause` | `ELIG_NOT_ACTUAL` | `NOT_ACTUAL_CAUSE` |
| 3 | `entry.admissibility != ADMISSIBLE` | `ELIG_INADMISSIBLE` | `INADMISSIBLE` |
| 4 | `_is_replay_contradicted(entry)` | `ELIG_REPLAY_CONTRADICTED` | `REPLAY_CONTRADICTED` |

Anything surviving all four is `ELIGIBLE` (`"ELIGIBLE"`). Only `ELIGIBLE` competes for
root, enforced at `final_causal_diagnosis.py:1837-1838`:

```python
        def _is_root_competing(status: Optional[str]) -> bool:
            return status == ELIGIBLE
```

**Scope caveat.** The block above is the `else` branch at
`final_causal_diagnosis.py:1822`. When `v2_active` is true (`final_causal_diagnosis.py:1814`)
eligibility is delegated instead to `v2_root_eligibility_for_synthesis(ledger, entries,
hypotheses)` in `btrace/shared/synthesis_eligibility.py:608` (sha256
`9ff0587db3e21addd4bca05085d2109d51a8e278e2671c029014108bbc9d8aad`), which maps its own
`ROOT_ELIGIBLE` onto `"ELIGIBLE"` and can additionally preserve the labels
`CAUSAL_CANDIDATE`, `SUBSUMED_BY_UPSTREAM_CAUSE` and `FACTUALLY_INCONSISTENT`
(`final_causal_diagnosis.py:1821`). `v2_active` defaults to `False`
(`final_causal_diagnosis.py:1798`) and is supplied by the runner as
`is_dependency_tracing_v2_active()` (`btrace/runner.py:424`). Five further labels exist
that the four-way branch never assigns: `MERGED_INTO_EQUIVALENT`,
`SUBSUMED_BY_UPSTREAM_CAUSE`, `FACTUALLY_INCONSISTENT`, `COMPENSATORY_REPAIR_NOT_ROOT`
(`final_causal_diagnosis.py:72-75`) — `MERGED_INTO_EQUIVALENT` is assigned later during
group merging at `final_causal_diagnosis.py:1892`.

## B5. How AC1, AC2 and AC3 are tested

File: `coral_pipeline/btrace/step4_causality_testing/halpern_pearl.py` (sha256
`87b5cc233535caf62209c15b6c2d8f41205411871ef3927a253114144ae432f2`). All three are
decided inside one method, `HalpernPearlTester._test_candidate_hp(self, candidate,
other_failures)` at `halpern_pearl.py:535`, documented at `halpern_pearl.py:536` as
*"Pure AC1-AC3 test with no upstream recursion."*

### AC1 — the cause and the effect both actually occurred

`halpern_pearl.py:542-558`:

```python
        mission_failed = self._mission_outcome(self.original) == OUTCOME_FAILURE
        node_failed = _node_failed_in_trace(self.original, candidate)
        base_fields = self._cf_fields(candidate)
        if not (mission_failed and node_failed):
            return CausalityResult(
                ...
                ac1_passed=False,
                ac2_passed=False,
                ac3_passed=True,
                intervention_result="no_effect",
                counterfactual_method=METHOD_STRUCTURAL,
                observed_status=base_fields["observed_status"],
            )
```

AC1 is the conjunction `mission_failed and node_failed` on the **factual** trace. If it
fails, the method returns immediately with `ac1_passed=False`, `ac2_passed=False` and —
note — `ac3_passed=True`.

### AC2 — a contingency makes the effect go away

`halpern_pearl.py:560-588`: the tester enumerates contingency sets `W` over the other
failure nodes, in increasing size, and asks whether intervening on the candidate while
holding `W` fixed flips the mission outcome to success.

```python
        others = [f for f in other_failures if f.node_name != candidate.node_name]
        ...
        for size in range(0, len(others) + 1):
            for W in combinations(others, size):
                w_list = list(W)
                if self.use_legacy_propagation:
                    outcome = self._legacy_counterfactual_outcome(candidate, w_list)
                    cf = None
                else:
                    cf, outcome = self._structural_counterfactual(candidate, w_list)
                ...
                if outcome == OUTCOME_SUCCESS:
                    fields = self._cf_fields(candidate, cf, outcome)
                    return CausalityResult(
                        ...
                        is_actual_cause=True,
                        responsibility=1.0 / (1.0 + len(w_list)),
                        contingency_set=[w.node_name for w in w_list],
                        ac1_passed=True,
                        ac2_passed=True,
                        ac3_passed=True,
                        **fields,
                    )
```

The first `W` (smallest first, `size` ascending from 0) that yields
`OUTCOME_SUCCESS` passes AC2 and sets `is_actual_cause=True`. Responsibility is
`1.0 / (1.0 + len(w_list))`. If no `W` succeeds, the method falls through to
`halpern_pearl.py:593-603` and returns `ac1_passed=True, ac2_passed=False,
ac3_passed=True`.

### AC3 — minimality

**AC3 is never tested. `ac3_passed=True` is a literal at every one of the three return
sites** — `halpern_pearl.py:554`, `:586` and `:601`. There is no minimality computation
in this method. This is sound only because the candidate is always a **singleton** node,
and a singleton cause is minimal by construction; but it means `ac3_passed` carries no
information in any recorded artifact, and the thesis should not present it as an
independent test that candidates could fail. The `size`-ascending enumeration in AC2
does deliver a *smallest* contingency set `W`, but that is minimality of the
contingency, not of the cause, and it is recorded as `contingency_set` /
`responsibility`, not as AC3.

## B6. The contract generator

The function that turns a node name into requirements, provisions and deletions is
`KiosBehaviorContractProvider._action_contract(self, behavior_id, parsed)` at
`coral_pipeline/btrace/integrations/kios/contracts.py:206` (sha256
`829739936292c9dec51346df16e3b932000f5256fd384ab442dd017009dbbf44`), reached through
`get_contract(node)` at `:179` → `_build(behavior_id, node_type)` at `:193`.

Verbatim, `contracts.py:206-224`:

```python
    def _action_contract(self, behavior_id: str, parsed) -> Optional[BehaviorContract]:
        try:
            preconditions, effects = self._ground(parsed.predicate, parsed.params)
        except Exception:
            return None
        requires = _props_to_predicates(preconditions)
        provides = _props_to_effects(effects)
        parameters = (
            parameter_map(parsed.predicate, parsed.params, self._world)
            if self._world
            else {f"arg{i}": p for i, p in enumerate(parsed.params)}
        )
        return BehaviorContract(
            behavior_id=behavior_id,
            requires=requires,
            provides=provides,
            reads=[p.key for p in requires],
            writes=[e.key for e in provides],
            parameters=parameters,
            ...
```

The chain is four steps:

1. **Dispatch** — `_build` at `:193-204` parses the node name; `sequence`/`selector`/
   `parallel` return `None`; `action` goes to `_action_contract`;
   `precondition`/`condition`/`target` go to `_condition_contract` at `:238`.
2. **Ground** — `_ground` at `:269-274` calls `ground_from_world_definition(predicate,
   params, world)` at `:69-95`, which looks the schema up in `world_definition["actions"]`,
   reads its `template`, and positionally substitutes the call's arguments for the
   template placeholders in every precondition and effect string.
3. **Parse literals** — `_parse_literal` at `:112-122` turns each grounded string into
   `{property_name, object_name, property_value, status}`, where `status` is `False`
   when the string was wrapped in `(not ...)` and `True` otherwise.
4. **Split by polarity** — `_props_to_predicates` at `:125-133` makes `requires`;
   `_props_to_effects` at `:136-150` makes `provides`, assigning
   `EFFECT_ADD if status else EFFECT_DELETE` at `:147`. **Deletions are not a separate
   list** — they are the `provides` entries whose `polarity` is `DELETE`. Downstream,
   `transition_from_contract` at `btrace/shared/behavior_role.py:126-143` is what splits
   `provides` into `adds` / `deletes`.

### Worked example, from a real scenario

Transcribed from `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/ST001/step8_semantics.json`
(sha256 `ad22f346b80e8ab41b45d987b9005cecd260732dc0f84ca87c62dd68816b42b1`), scenario
**ST001** (STRUCTURAL / `ordering`). This is a recorded contract, not one regenerated
for this document.

Node name in: `action: pick_up(left_hand, clampgripper, shaft1)`

Applying the `pick_up` schema `pick_up(?hand, ?tool, ?part)` with
`?hand=left_hand, ?tool=clampgripper, ?part=shaft1`:

| field | value |
|---|---|
| `requires` | `is_empty(clampgripper)`; `hold(left_hand, clampgripper)`; `can_manipulate(clampgripper, shaft1)` — all `value: true`, `negated: false` |
| `provides` (ADD) | `hold(clampgripper, shaft1)` |
| `provides` (DELETE) | `is_empty(clampgripper)` |
| `reads` | `is_empty(clampgripper)`, `hold(left_hand, clampgripper)`, `can_manipulate(clampgripper, shaft1)` |
| `writes` | `hold(clampgripper, shaft1)`, `is_empty(clampgripper)` |
| `parameters` | `{"hand": "left_hand", "tool": "clampgripper", "part": "shaft1"}` |
| `source` | `DECLARED_DOMAIN_MODEL` |
| `effect_commit_policy` | `DURING_EXECUTION` |
| `metadata` | `adapter: kios`, `kios_node_type: action`, `predicate: pick_up`, `schema_id: pick_up`, `semantic_role: MECHANISM`, `grounding: ground_action`, `kios_sim_commit_attribute: hasTakenEffect` |

Note that `is_empty(clampgripper)` appears in **both** `requires` and `provides`
(as a DELETE), which is exactly the schema's `is_empty ?tool` precondition and
`(not (is_empty ?tool))` effect — the grasp consumes the gripper's emptiness. The
`parameters` map carries the role names recovered from the template, which is where the
implicit `hand`/`tool`/`part` typing of B1 becomes explicit.

For comparison, `_condition_contract` at `:238-267` is much simpler: the node's own
predicate becomes a single `requires` entry, `provides` is empty, `writes` is empty, and
`semantic_role` is `OUTCOME` for `target:` nodes and `STATE_REQUIREMENT` otherwise.

---

# Part C — corpus and baselines

Everything in C1–C3 is read from the 138 frozen scenario directories under
`coral_pipeline/btrace_outputs/closed_loop_120/scenarios/`. Those files are covered by
the manifest verification in §0 (combined hash
`0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21`), so no per-file
sha256 is repeated here. Fields used: `oracle.json` → `report_family`, `fault_type`,
`fault_subtype`, `role`, `base_tree_id`, `topology`, `note`.

## C1. Every fault type per family, with counts and scenario IDs

**Unit: scenarios.** 120 `causal_positive` + 18 `negative_control` = 138.

### STRUCTURAL — 20

| fault type | subtype | n | scenario IDs |
|---|---|---|---|
| `ordering` | `swap_children` | 4 | ST001, ST002, ST003, ST004 |
| `misplacement` | `reparent_subtree` | 4 | ST005, ST006, ST007, ST008 |
| `control_flow_substitution` | `change_control_flow_type` | 4 | ST009, ST010, ST011, ST012 |
| `inserted_action` | `insert_action_node` | 4 | ST013, ST014, ST015, ST016 |
| `inserted_condition` | `insert_condition_before_producer` | 4 | ST017, ST018, ST019, ST020 |

### DEPENDENCY — 20

| fault type | subtype | n | scenario IDs |
|---|---|---|---|
| `missing_behavior` | `delete_producer_action` | 7 | DP001–DP007 |
| `missing_prerequisite_subtree` | `delete_prerequisite_subtree_change_tool` | 7 | DP008–DP014 |
| `blocking_prerequisite` | `insert_blocking_precondition` | 6 | DP015–DP020 |

### SEMANTIC — 20

| fault type | subtype | n | scenario IDs |
|---|---|---|---|
| `parameter_grounding` | `consumer` | 5 | SM001, SM002, SM003, SM004, SM005 |
| `parameter_grounding` | `producer` | 5 | SM006, SM007, SM008, SM009, SM010 |
| `parameter_grounding` | `split_usage` | 5 | SM011, SM012, SM013, SM014, SM015 |
| `behavior_substitution` | `replace_action` | 5 | SM016, SM017, SM018, SM019, SM020 |

**Naming caveat.** `oracle.json` carries `fault_type = parameter_grounding` for 15
scenarios, with the distinction in `fault_subtype`. The per-fault-type table in
`closed_loop_120_baselines/REPORT.md` instead reports three separate rows,
`parameter_grounding_consumer`, `parameter_grounding_producer` and
`parameter_grounding_split_usage` — i.e. `fault_type + "_" + fault_subtype`. Both
spellings describe the same 15 scenarios. Pick one convention for the thesis and say
which.

### RUNTIME — 20

| fault type | subtype | n | scenario IDs |
|---|---|---|---|
| `execution_failure` | `block_action` | 4 | RT001, RT002, RT003, RT004 |
| `effect_realization` | `null_effect` | 4 | RT005, RT006, RT007, RT008 |
| `midrun_belief_loss` | `scheduled_state_removal` | 4 | RT009, RT010, RT011, RT012 |
| `drop_object_loss` | `drop_object_removal` | 4 | RT013, RT014, RT015, RT016 |
| `running_stall` | `action_never_completes` | 4 | RT017, RT018, RT019, RT020 |

### INITIAL_STATE — 20

| fault type | subtype | n | scenario IDs |
|---|---|---|---|
| `wrong_initial_hold` | `wrong_initial_hold_relation` | 10 | IS001–IS010 |
| `environment_state` | `remove_initial_predicate` | 10 | IS011–IS020 |

### DECORATOR_MEMORY — 20

| fault type | subtype | n | scenario IDs |
|---|---|---|---|
| `inverter_inserted` | `wrap_guard_in_inverter` | 5 | DM001, DM002, DM003, DM004, DM005 |
| `inverter_removed` | `unwrap_inverter` | 5 | DM006, DM007, DM008, DM009, DM010 |
| `timeout_duration` | `decorator_parameter` | 5 | DM011, DM012, DM013, DM014, DM015 |
| `memory_substitution` | `memory_true_to_false` | 5 | DM016, DM017, DM018, DM019, DM020 |

### NEGATIVE_CONTROL — 18

See C3.

The six positive families are exactly 20 scenarios each; 6 × 20 = 120. Scenario IDs are
contiguous within each family and the family prefix (`ST`, `DP`, `SM`, `RT`, `IS`, `DM`,
`NC`) identifies the family without lookup.

## C2. The 27 base trees

`base_tree_id` is recorded on every `oracle.json`. There are **27 distinct values**
across the 138 scenarios. The task description is the `summary` field of that
scenario's `clean_tree.json` root. "n" is how many of the 138 scenarios draw on that
base tree (derived by counting, not a sealed figure).

| base tree ID | topology | n | task |
|---|---|---|---|
| `CHAIR_IR0` | CHAIR | 1 | screw the chairnut1 into the chairseatbolt1 with the inwardgripper in the left hand |
| `CHAIR_R00` | CHAIR | 4 | screw the chairnut1 into the chairseatbolt1 with the inwardgripper in the left_hand |
| `CHAIR_R01` | CHAIR | 6 | screw the chairnut1 into the chairseatbolt1 with the inwardgripper in the left_hand |
| `CHAIR_R02` | CHAIR | 8 | screw the chairleg1 into the chairseatthread1 with the defaultgripper in the left_hand |
| `CHAIR_R03` | CHAIR | 6 | screw the chairleg2 into the chairseatthread2 with the defaultgripper in the left_hand |
| `CHAIR_R04` | CHAIR | 3 | screw the chairnut2 into the chairseatbolt2 with the inwardgripper in the left_hand |
| `GEAR_IR0` | GEAR | 3 | insert the shaft1 into the gearbase_hole1 with the clampgripper in the left hand |
| `GEAR_R00` | GEAR | 4 | insert the shaft1 into the gearbase_hole1 with the clampgripper in the left_hand |
| `GEAR_R01` | GEAR | 6 | insert the shaft1 into the gearbase_hole1 with the clampgripper in the left_hand |
| `GEAR_R02` | GEAR | 3 | insert the gear2 into the shaft2 with the outwardgripper in the left_hand |
| `GEAR_R03` | GEAR | 4 | insert the gear2 into the shaft2 with the outwardgripper in the left_hand |
| `GEAR_R04` | GEAR | 5 | insert the gear3 into the shaft3 with the outwardgripper in the left_hand |
| `GEAR_R05` | GEAR | 9 | insert the gear3 into the shaft3 with the outwardgripper in the left_hand |
| `GEAR_R06` | GEAR | 5 | insert the gear3 into the shaft3 with the outwardgripper in the left_hand |
| `GEAR_R07` | GEAR | 7 | insert the gear1 into the shaft1 with the parallelgripper in the left_hand |
| `GEAR_R09` | GEAR | 6 | insert the gear3 into the shaft3 with the outwardgripper in the left_hand |
| `GEAR_R10` | GEAR | 7 | insert the shaft1 into the gearbase_hole1 with the clampgripper in the left_hand |
| `GEAR_R11` | GEAR | 6 | insert the gear2 into the shaft2 with the outwardgripper in the left_hand |
| `GEAR_R12` | GEAR | 4 | insert the shaft3 into the gearbase_hole3 with the defaultgripper in the left_hand |
| `GEAR_R13` | GEAR | 3 | insert the shaft3 into the gearbase_hole3 with the defaultgripper in the left_hand |
| `GEAR_R16` | GEAR | 3 | insert the gear1 into the shaft1 with the parallelgripper in the left_hand |
| `GEAR_R17` | GEAR | 2 | insert the compoundgear into the cylindershaft with the outwardgripper in the left_hand |
| `LAMP_R00` | LAMP | 6 | screw the lampbulb into the lampbase with the clampgripper in the left_hand |
| `LAMP_R01` | LAMP | 8 | screw the lampbulb into the lampbase with the clampgripper in the left_hand |
| `LAMP_R02` | LAMP | 9 | place the lampshade into the lampbulb with the outwardgripper in the left_hand |
| `LAMP_R04` | LAMP | 6 | screw the lampbulb into the lampbase with the clampgripper in the left_hand |
| `LAMP_R05` | LAMP | 4 | place the lampshade into the lampbulb with the outwardgripper in the left_hand |

Three topologies: GEAR (16 trees), CHAIR (6), LAMP (5). **The task summary does not
uniquely identify a base tree** — `GEAR_R04`, `GEAR_R05`, `GEAR_R06` and `GEAR_R09` all
read "insert the gear3 into the shaft3 with the outwardgripper in the left_hand", and
`LAMP_R00`/`R01`/`R04` likewise coincide. They differ in tree structure, not in goal.
Numbering has gaps (`GEAR_R08`, `GEAR_R14`, `GEAR_R15`, `LAMP_R03` are absent), so do
not describe the set as "R00 through R17".

## C3. The 18 negative controls

Every control has `role = negative_control`, `report_family = NEGATIVE_CONTROL`, and an
**empty** `oracle_causal_subject` — there is no cause to find. The "resembling feature"
is the structure each control carries that *looks like* a planted fault but is correct.

| ID | base tree | resembling feature | subtype | note (verbatim) |
|---|---|---|---|---|
| NC001 | `GEAR_R01` | inverter | `correct_inverter_present` | inverter expresses not-yet-holding; the mission still succeeds |
| NC002 | `LAMP_R00` | inverter | `correct_inverter_present` | inverter expresses not-yet-holding; the mission still succeeds |
| NC003 | `GEAR_R02` | inverter | `correct_inverter_present` | inverter expresses not-yet-holding; the mission still succeeds |
| NC004 | `GEAR_R03` | inverter | `correct_inverter_present` | inverter expresses not-yet-holding; the mission still succeeds |
| NC005 | `CHAIR_R01` | inverter | `correct_inverter_present` | inverter expresses not-yet-holding; the mission still succeeds |
| NC006 | `GEAR_R04` | reactive sequence | `correct_reactive_sequence` | explicit reactive sequence; the enclosing selector still resolves the pick |
| NC007 | `LAMP_R01` | reactive sequence | `correct_reactive_sequence` | explicit reactive sequence; the enclosing selector still resolves the pick |
| NC008 | `GEAR_R05` | reactive sequence | `correct_reactive_sequence` | explicit reactive sequence; the enclosing selector still resolves the pick |
| NC009 | `GEAR_R06` | reactive sequence | `correct_reactive_sequence` | explicit reactive sequence; the enclosing selector still resolves the pick |
| NC010 | `CHAIR_R02` | reactive sequence | `correct_reactive_sequence` | explicit reactive sequence; the enclosing selector still resolves the pick |
| NC011 | `GEAR_R07` | timeout decorator | `sane_timeout_duration` | timeout duration 24 is ample; the mission still succeeds |
| NC012 | `LAMP_R02` | timeout decorator | `sane_timeout_duration` | timeout duration 24 is ample; the mission still succeeds |
| NC013 | `GEAR_R09` | timeout decorator | `sane_timeout_duration` | timeout duration 24 is ample; the mission still succeeds |
| NC014 | `CHAIR_R03` | timeout decorator | `sane_timeout_duration` | timeout duration 24 is ample; the mission still succeeds |
| NC015 | `GEAR_R11` | **none** | `unmodified_mission` | no fault planted; the mission succeeds |
| NC016 | `LAMP_R04` | **none** | `unmodified_mission` | no fault planted; the mission succeeds |
| NC017 | `GEAR_R12` | **none** | `unmodified_mission` | no fault planted; the mission succeeds |
| NC018 | `CHAIR_R04` | **none** | `unmodified_mission` | no fault planted; the mission succeeds |

So: 14 of the 18 carry a resembling feature (5 inverter, 5 reactive sequence, 4
timeout), each the benign twin of a DECORATOR_MEMORY or STRUCTURAL fault type; the
remaining 4 are plain unmodified successful missions and carry no resembling feature at
all. The 14 are the ones that test for false positives against a *tempting* structure;
the 4 test only that a healthy run produces no claim.

## C4. Baselines B1 and B2 — the frozen rules

- Artifact: `coral_pipeline/btrace_outputs/closed_loop_120_baselines/BASELINE_SELECTION_RULES.md`
- sha256: `ea8dc1394ab3d05c0bd9fbc1d4e06976f42338db7c75b960cf15cf8407fb93d5`
- The companion `BASELINE_SELECTION_RULES.sha256` records the same digest, and
  `closed_loop_120_baselines/REPORT.md` states that it matches the expected digest:
  True. Provenance claim carried in the file: *"Status: fixed before the comparison
  corpus was generated. ... written and hashed before `comparison_120` existed ... not
  tuned against `v13_benchmark_120`, sealed sets v1–v11, or any other existing corpus."*

### B1 — Precondition verification

Rule, verbatim as the file labels it:

> Among `GAP_UNSATISFIED_REQUIREMENT` gaps belonging to the failed skill, take the
> earliest by tick; tie-break by child index; abstain if none exist or the tie is
> unbreakable. Emit through `score_subject_string` with the consumer node as subject and
> the predicate as proposition.

Field binding fixed with the rule, verbatim:

> - `GAP_UNSATISFIED_REQUIREMENT` is the existing constant. Its value is `UNSATISFIED_REQUIREMENT`.
> - The failed skill is the symbolic runner's final node, `TreeResult.final_node["name"]`, the same failed-node name failed-node reporting already reads. If that node is absent, abstain.
> - A gap belongs to that skill when `gap_type` is `UNSATISFIED_REQUIREMENT` and `consumer_behavior` equals that name.
> - Earliest tick is the smallest `CausalGap.tick`. A gap with no tick does not win a tie against a gap that has one; if every candidate lacks a tick, the tick key does not separate them.
> - Child index is `child_index` on the unique structure-map node whose `node_name` equals `consumer_behavior`. The lower index wins.
> - The tie is unbreakable when more than one gap still shares the earliest tick and the same child index, or when more than one gap shares that tick and any of them has no child index. Abstain. Do not break the tie by gap id, node id, or name.
> - Abstain also when no belonging gap exists.
> - Emission uses `score_subject_string` from `experiments/final_holdout/run_dual_scorer_comparison.py`. The string passed as the predicted subject is the consumer node (`consumer_behavior`). The proposition is the gap's predicate, `state_predicate.key`, written on the diagnosis that function builds as `primary_root_cause.actual_proposition` before the score is returned. Abstention emits no subject: `primary_root_cause_v2` is `UNKNOWN`.

Scoping sentence carried above the rule: *"Wrap `CausalGapAnalyzer`. Do not add a gap
type, a filter inside the analyzer, or a selection step to BTCause."*

### B2 — Parameter falsification

Rule, verbatim as the file labels it:

> If exactly one parameter mismatches, emit it as a parameter claim carrying executed
> and required values; otherwise abstain.

Field binding fixed with the rule, verbatim:

> - The failed action is the same final node as in B1. The wrap runs only when that node's name starts with `action:`. Otherwise abstain.
> - The call is the existing `executed_grounding_mismatch` on that action's contract: `schema_id` and `executed_parameters` from the action contract, `required` the predicate being checked, `qualified_binding` the contract binding already passed into that function by `CausalGapAnalyzer._grounding_mismatch`. No other mismatch function is used.
> - A mismatch is one key of the returned `conflicts` dict. `conflicts[name]["executed"]` is the executed value. `conflicts[name]["required_unification"]` is the required value.
> - Exactly one key: emit one parameter claim naming that parameter and carrying those two values.
> - The function returns `None`, or `conflicts` is empty, or `conflicts` has more than one key: abstain. Abstention emits no parameter claim and sets `primary_root_cause_v2` to `UNKNOWN`.

Scoping sentence carried above the rule: *"Wrap `executed_grounding_mismatch` on the
failed action against its contract. Do not add a parameter rule to BTCause."*

### Paper citations — cannot find

**No paper citation for B1 or B2 was found.** Searched: `BASELINE_SELECTION_RULES.md`;
the two runners `closed_loop_120_baselines/runners/run_baselines.py` and `run_m2.py`
(module docstrings and all comments); and `closed_loop_120_baselines/`,
`comparison_120/` and `experiments/paper_evaluation_redesign/` for `et al.`, `arXiv`,
`doi.org`, `@inproceedings`, `@article` and `bibtex`. The only matches were unrelated
list-index expressions such as `parents[1]`. The frozen rules file describes both
baselines purely operationally — as wrappers over `CausalGapAnalyzer` and
`executed_grounding_mismatch` — and attributes neither to a published method. If the
thesis needs to position B1 and B2 against prior work, that attribution does not exist
in the repository and must be written fresh.

## C5. M2 — prompt template and model settings

- Artifact: `coral_pipeline/experiments/paper_evaluation_redesign/run_m2_llm_diagnosis.py`
- sha256: `fa756b6ca5d557fa5743806dc76ffcc9e5087368da957485786d9ebb35653e9e`

### Prompt template path

**There is no separate template file.** The prompt is an inline string constant,
`PROMPT_TEMPLATE`, defined at `run_m2_llm_diagnosis.py:77-104`, identified by
`PROMPT_ID = "PAPER-LLM-DX-v1"` at `:75`. The single substitution is
`PROMPT_TEMPLATE.replace("{EVIDENCE_BUNDLE_JSON}", evidence_json)` at `:287`, where
`evidence_json = json.dumps(bundle, sort_keys=True, default=str)` at `:286`. The run
records `prompt_hash` so the exact text is pinned per run (`:480`, and
`runners/run_m2.py:140`).

The baselines run uses this module unmodified —
`closed_loop_120_baselines/runners/run_m2.py:33` imports it as `m2` and reuses
`m2.PROMPT_TEMPLATE`, `m2.PROMPT_ID`, `m2.MODEL`, `m2.TEMPERATURE`, `m2.REPS`,
`m2.run_trial` and `m2._modal_aggregate`.

### Exact model settings

| setting | value | file:line |
|---|---|---|
| `MODEL` | `gpt-4o-mini` | `run_m2_llm_diagnosis.py:70` |
| `TEMPERATURE` | `0.0` | `:71` |
| `REPS` | `3` (repetitions per scenario) | `:72` |
| `MAX_JSON_RETRIES` | `2` | `:73` |
| `TIMEOUT_S` | `120` | `:74` |
| `PROMPT_ID` | `PAPER-LLM-DX-v1` | `:75` |
| aggregation | modal over the 3 repetitions (`_modal_aggregate`) | `:406-437` |

The API call verbatim, `run_m2_llm_diagnosis.py:272-282`:

```python
def _call_llm(prompt: str) -> str:
    from openai import OpenAI

    client = OpenAI(timeout=TIMEOUT_S)
    resp = client.chat.completions.create(
        model=MODEL,
        temperature=TEMPERATURE,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
    )
    return resp.choices[0].message.content or ""
```

Note for the write-up: **no seed, no `top_p`, no `max_tokens`** are set; the only
determinism controls are `temperature=0.0`, `response_format={"type": "json_object"}`
and modal aggregation over 3 repetitions. `closed_loop_120_baselines/REPORT.md` records
that on this corpus the three repetitions never diverged (0 of 120 scenarios produced
more than one distinct subject). The selection rule string recorded in the run is
`"PAPER-LLM-DX-v1 / gpt-4o-mini / temp 0.0 / 3 reps / modal aggregation"`
(`runners/run_m2.py:207-208`).

Do not confuse this with the repair model: M2 diagnosis is **gpt-4o-mini**, while the
closed-loop repair arms in A3 are **gpt-4o**.

### Prompt text, verbatim (`run_m2_llm_diagnosis.py:77-104`)

```
You are a diagnostic analyst for Behavior Tree execution failures in a robot assembly domain.

Given the evidence below, return ONLY a JSON object matching the schema. Do not include chain-of-thought or explanation text outside JSON.

Evidence classes provided (same information classes as BTRACE runtime evaluation):
- Behavior tree structure (JSON)
- Execution tick trace with node SUCCESS/FAILURE
- Observed failed node name
- Mission outcome (FAILURE)
- Behavior requires/provides contracts when available
- Relevant world-state relations/properties available to the symbolic runner

Forbidden: oracle labels, expected fault type, benchmark answers, BTRACE outputs, repair outcomes, scenario IDs as hints.

Schema:
{
  "predicted_causal_subject": "<BT node or state subject string, or null>",
  "predicted_causal_variable": "<optional causal variable string, or null>",
  "predicted_fault_type": "<taxonomy fault type string or UNKNOWN>",
  "abstain": true/false,
  "confidence": <number 0-1 or null>
}

If evidence is insufficient for a unique causal subject, set abstain=true and predicted_causal_subject=null.

EVIDENCE:
{EVIDENCE_BUNDLE_JSON}
```

---

# Part D — locate only

Per instruction, this part gives locations and does not analyse the contents.

## D1. Paper drafts, LaTeX sources and .bib files

### LaTeX manuscript — one complete source tree

`coral_pipeline/btrace_outputs/e8/manuscript/` (built 2026-08-29; `.tex` and `.bib`
last edited 2026-09-14):

| path | note |
|---|---|
| `coral_pipeline/btrace_outputs/e8/manuscript/btrace_icra.tex` | main file, 1187 bytes |
| `coral_pipeline/btrace_outputs/e8/manuscript/references.bib` | **the only `.bib` file in the repository**, 2212 bytes |
| `coral_pipeline/btrace_outputs/e8/manuscript/IEEEtran.cls` | class file |
| `coral_pipeline/btrace_outputs/e8/manuscript/sections/abstract.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/sections/intro.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/sections/related.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/sections/problem.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/sections/method.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/sections/repair.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/sections/closedloop.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/sections/experiments.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/sections/results.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/sections/discussion.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/sections/conclusion.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/figures/figure2_stages.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/figures/figure3_funnel.tex` | |
| `coral_pipeline/btrace_outputs/e8/manuscript/btrace_icra.pdf` | build output |
| `coral_pipeline/btrace_outputs/e8/manuscript/btrace_icra_submission.pdf` | build output, byte-identical size to the above |
| `.aux` / `.bbl` / `.blg` / `.log` / `.out` | build artifacts |

### Other LaTeX at the repository root

| path | size |
|---|---|
| `ms_research_report.tex` | 21397 bytes |
| `ms_research_report_10plus.tex` | 55613 bytes |
| `ms_research_report.log` | 12291 bytes |
| `coral_pipeline/mock_mios/demo_video/hero_figure.tex` | figure source |
| `final/coral_pipeline/mock_mios/demo_video/hero_figure.tex` | copy under `final/` |

### Markdown section drafts

`coral_pipeline/btrace_outputs/paper_drafting/` — 12 `*_DRAFT.md` files plus supporting
JSON (claim audits, readiness, contracts):

- `abstract/ABSTRACT_DRAFT.md`
- `introduction/INTRODUCTION_DRAFT.md`
- `problem_formulation/PROBLEM_FORMULATION_DRAFT.md`
- `related_work/RELATED_WORK_DRAFT.md`
- `btrace_method/BTRACE_METHOD_DRAFT.md`
- `diagnosis_to_repair/DIAGNOSIS_TO_REPAIR_DRAFT.md`
- `closed_loop_system/CLOSED_LOOP_SYSTEM_DRAFT.md`
- `experimental_methodology/EXPERIMENTAL_METHODOLOGY_DRAFT.md`
- `results/RESULTS_DRAFT.md`
- `discussion/DISCUSSION_DRAFT.md`
- `conclusion/CONCLUSION_DRAFT.md`
- `coral_pipeline/btrace_outputs/kios_repairable_bt10/paper_integration/PE1_EVIDENCE_E_RESULTS_DRAFT.md`
- `coral_pipeline/btrace_outputs/kios_repairable_bt10/paper_integration/PE1_EVIDENCE_E_DISCUSSION_DRAFT.md`

Also present: `coral_pipeline/btrace_outputs/paper_drafting/btrace_method/btrace_algorithm_pseudocode.md`.

### Other prose at the root

`BTRACE_SYSTEM_README.md` (33324 bytes), `README.md`, `SETUP.md`,
`SIMULATION_INFRASTRUCTURE_CLARIFICATION.txt`, `CORAL_Algorithmic_fin_explanation.pdf`,
and `coral_pipeline/BENCHMARK_EXPERIMENT_OVERVIEW.md`.

## D2. HO01–HO21 holdout artifacts

### Paths

Scenario inputs — `coral_pipeline/btrace_outputs/final_holdout/scenarios/`, containing
`HO01` … `HO21` plus a `runtime/` directory. Per the layout documented in
`coral_pipeline/BENCHMARK_EXPERIMENT_OVERVIEW.md`, each scenario directory holds:

```
coral_pipeline/btrace_outputs/final_holdout/scenarios/HOxx/
  clean/HOxx_clean.json
  faulty/HOxx_faulty.json
  oracle/HOxx_oracle.json
```

Results — `coral_pipeline/btrace_outputs/final_holdout/results/`:

| path |
|---|
| `results/BTRACE_HOLDOUT_21_REPORT.md` |
| `results/BTRACE_HOLDOUT_21_RESULTS.csv` |
| `results/BTRACE_HOLDOUT_21_RESULTS.json` |
| `results/BTRACE_HOLDOUT_21_SUMMARY.json` |
| `results/FIRST_EXPOSURE_PROVENANCE.md` |
| `results/HOLDOUT_FAILURE_MODES.csv` |
| `results/HOLDOUT_INTERVENTION_ATTEMPTS.csv` |
| `results/execution.log` |
| `results/baselines/` |
| `results/evidence_degradation/` |
| `results/raw_btrace/HOxx/` — `step1_…` through `step16_final_causal_diagnosis.json`, plus `pipeline_index.json` |

Runner: `coral_pipeline/experiments/final_holdout/run_first_btrace_exposure.py`.

### A document stating how the holdout relates to closed_loop_120 — cannot find

**No such document exists in the repository.** Evidence for that negative:

1. No Markdown file mentions both. `grep -rln "closed_loop_120" --include=*.md .`
   cross-referenced against `grep -ln "final_holdout\|HO01\|holdout"` returns an empty
   set, and the reverse direction likewise.
2. The `closed_loop_120` novelty check does not cover the holdout. The disjointness
   analysis for `closed_loop_120` is computed against a fixed list of **fourteen** prior
   corpora, declared at `closed_loop_120/corpus_novelty.py:23-25` as
   `v13_benchmark_120`, `comparison_120`, and `sealed60_v1` … `sealed60_v12`, and
   recorded under `prior_corpora` in
   `closed_loop_120/CORPUS_NOVELTY.json` (sha256
   `29505fcabe6aee7d3a843b3891dc54616f5b596822df930f4e4e20a1f56067a1`).
   **`final_holdout` is not among them**, and the string `final_holdout` does not occur
   anywhere in `closed_loop_120/PRIOR_KEY_INDEX.json` (0 matches).

So the relation between HO01–HO21 and `closed_loop_120` is **not documented and not
computed anywhere in this repository**. `BENCHMARK_EXPERIMENT_OVERVIEW.md` states only
that the holdout is disjoint from the 42 taxonomy instance IDs and from the RQ4/P7
repair pool — it says nothing about `closed_loop_120`. Any claim of disjointness
between the two would be new work, not a transcription.

## D3. Candidate running examples — smallest correct single-cause scenario per family

Selection rule applied: `role = causal_positive` **and** `btcause_strict = CORRECT`
(which excludes the `MULTIPLE` bucket, so each is a single-cause diagnosis), then the
smallest tree. 84 of the 120 positives qualify.

- Verdict source: `coral_pipeline/btrace_outputs/closed_loop_120_baselines/SCENARIOS.csv`,
  column `btcause_strict`, sha256
  `24b3986b291ab3c51b9128a3b8594ca95d93ddda19c3e1e3d003f12224266211`
- Tree size: node count of `closed_loop_120/scenarios/<ID>/faulted_tree.json` — the tree
  BTRACE actually saw. **Derived by counting, not a sealed figure.**
- Trace length: `tick_records_count` from
  `closed_loop_120_run/diagnosis/raw_btrace/<ID>/step1_tick_capture.json`, transcribed
  as recorded.

| family | ID | fault type | tree size (nodes) | depth | trace length (ticks) |
|---|---|---|---|---|---|
| STRUCTURAL | **ST010** | `control_flow_substitution` | 11 | 5 | 1 |
| DEPENDENCY | **DP009** | `missing_prerequisite_subtree` | 10 | 5 | 1 |
| SEMANTIC | **SM012** | `parameter_grounding_split_usage` | 11 | 5 | 81 |
| RUNTIME | **RT001** | `execution_failure` | 16 | 5 | 12 |
| INITIAL_STATE | **IS012** | `environment_state` | 11 | 5 | 1 |
| DECORATOR_MEMORY | **DM016** | `memory_substitution` | 12 | 5 | 5 |

Runners-up, in case one of the above is unsuitable on other grounds:

| family | 2nd | nodes / ticks | 3rd | nodes / ticks |
|---|---|---|---|---|
| STRUCTURAL | ST003 (`ordering`) | 16 / 1 | ST004 (`ordering`) | 16 / 1 |
| DEPENDENCY | DP010 | 10 / 1 | DP012 | 10 / 1 |
| SEMANTIC | SM019 (`behavior_substitution`) | 11 / 81 | SM001 (`parameter_grounding_consumer`) | 16 / 5 |
| RUNTIME | RT020 (`running_stall`) | 16 / 18 | RT002 (`execution_failure`) | 21 / 16 |
| INITIAL_STATE | IS013 | 11 / 1 | IS003 (`wrong_initial_hold`) | 16 / 1 |
| DECORATOR_MEMORY | DM006 (`inverter_removed`) | 17 / 5 | DM007 (`inverter_removed`) | 17 / 5 |

**Two cautions for choosing a running example.**

*Smallest tree does not mean shortest trace.* SEMANTIC's smallest tree, SM012, has an
**81-tick** trace — by far the longest in the table, and almost certainly unusable as a
figure. If the running example needs both a small tree and a readable trace, **SM001**
(16 nodes, 5 ticks) is the better SEMANTIC choice despite the larger tree.

*A 1-tick trace may be too short to illustrate anything.* ST010, DP009 and IS012 all
fail on the first tick, so there is no temporal story to show — which is ideal for
illustrating structural or initial-state diagnosis and useless for illustrating the
temporal analysis of steps 2–4. **DM016** (12 nodes, 5 ticks) and **SM001** (16 nodes, 5
ticks) are the two that are small in both dimensions at once, and are the strongest
candidates if a single example must carry the whole pipeline.

---

## Appendix — artifact manifest

Every artifact cited above, with its sha256 at the time of this pull.

| path | sha256 |
|---|---|
| `coral_pipeline/btrace_outputs/closed_loop_120/FREEZE_MANIFEST.json` | `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` |
| `coral_pipeline/btrace_outputs/closed_loop_120/CORPUS_NOVELTY.json` | `29505fcabe6aee7d3a843b3891dc54616f5b596822df930f4e4e20a1f56067a1` |
| `coral_pipeline/btrace_outputs/closed_loop_120_baselines/REPORT.md` | `3e597151dc56b4ed547d9f8d02bc9c292fad3ac80e49b14aa4ae76292d9407cf` |
| `coral_pipeline/btrace_outputs/closed_loop_120_baselines/SCENARIOS.csv` | `24b3986b291ab3c51b9128a3b8594ca95d93ddda19c3e1e3d003f12224266211` |
| `coral_pipeline/btrace_outputs/closed_loop_120_baselines/BASELINE_SELECTION_RULES.md` | `ea8dc1394ab3d05c0bd9fbc1d4e06976f42338db7c75b960cf15cf8407fb93d5` |
| `coral_pipeline/btrace_outputs/closed_loop_120_run/REPORT.md` | `d0bb774bb31cd732b19dd3f4c22249b3b9013598ee9ea65e19b19542d26252e1` |
| `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/ST001/step8_semantics.json` | `ad22f346b80e8ab41b45d987b9005cecd260732dc0f84ca87c62dd68816b42b1` |
| `coral_pipeline/btrace_outputs/action_naming_120/C_TABLE.json` | `e7e4d21525666403f6a798c4524a80b003190fcbc601762c7e8d00d4955f89fd` |
| `coral_pipeline/btrace_outputs/action_naming_120/STEP1.md` | `edf8a4ad94f9622c9284ce6024b3680efaae5e97e1ea1a32c06b81d6838a2f37` |
| `coral_pipeline/btrace_outputs/deterministic_only_120/REPORT.md` | `91c95984b04c19526e7fb33f8a0724b78c8028b54ea807c1f425469ddb0c60f5` |
| `coral_pipeline/btrace_outputs/deterministic_only_120/RUN_PROVENANCE.json` | `f990a720eccd578eae4ae4fa39d701cc0f3ce374e8c5cef1d720484f9ede52fd` |
| `kios-main/data/world_definition.json` | `9e6144eae366b6148eccb4c1405cef0b0cc73fec12d836b3e76220ea1a143fa8` |
| `coral_pipeline/btrace/runner.py` | `fe4e697ab055caa24f1d96c85ad122c6220eb66cb1b6bdf2339855f014b1f5bc` |
| `coral_pipeline/btrace/integrations/generic_runtime_pipeline.py` | `88a147cccc2b58f6a6a15dc1b7e6b492b2f8da3125d000c15236f108a6c715fe` |
| `coral_pipeline/btrace/shared/hypothesis_intervention.py` | `ae38b9510a0738eb97450ba7fe16276faf94cee8d75fc11ea5e0f65c6aedd95b` |
| `coral_pipeline/btrace/shared/semantic_fault.py` | `7daa2578d62e6b66aadbd947132c761bf6a969fda583bbdb8104e9c59ee89a88` |
| `coral_pipeline/btrace/shared/executable_replay.py` | `18cfe6afc2eda578a55af03145e1b7adf6589169264b1890f02ecc81796cb04f` |
| `coral_pipeline/btrace/shared/final_causal_diagnosis.py` | `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` |
| `coral_pipeline/btrace/shared/synthesis_eligibility.py` | `9ff0587db3e21addd4bca05085d2109d51a8e278e2671c029014108bbc9d8aad` |
| `coral_pipeline/btrace/step4_causality_testing/halpern_pearl.py` | `87b5cc233535caf62209c15b6c2d8f41205411871ef3927a253114144ae432f2` |
| `coral_pipeline/btrace/integrations/kios/contracts.py` | `829739936292c9dec51346df16e3b932000f5256fd384ab442dd017009dbbf44` |
| `coral_pipeline/experiments/paper_evaluation_redesign/run_m2_llm_diagnosis.py` | `fa756b6ca5d557fa5743806dc76ffcc9e5087368da957485786d9ebb35653e9e` |

The 138 scenario directories under
`coral_pipeline/btrace_outputs/closed_loop_120/scenarios/` are covered collectively by
the verified combined hash
`0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21`.

## Appendix — things this pull could not supply

| request | status | reason |
|---|---|---|
| C4, paper citation for B1 | **cannot compute** | No citation exists in the frozen rules file, the runners, or the surrounding experiment directories. B1 is described only as a wrapper over `CausalGapAnalyzer`. |
| C4, paper citation for B2 | **cannot compute** | As above; B2 is described only as a wrapper over `executed_grounding_mismatch`. |
| D2, document relating HO01–HO21 to `closed_loop_120` | **cannot compute** | No file mentions both. The `closed_loop_120` novelty analysis covers fourteen prior corpora and `final_holdout` is not one of them. |
| A1/A3, literal `§3` / `§4` / `§5` section numbers | **resolved by content, not by number** | Neither report numbers its headings and no combined "closed_loop_120 results" document exists. The heading each figure was taken from is named inline above. |
