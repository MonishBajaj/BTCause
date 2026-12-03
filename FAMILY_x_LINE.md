# FAMILY_x_LINE — fault family × product line, closed_loop_120

Read-only. No pipeline, planner, model call or replay was run. No code, flag or corpus file was modified.

## Corpus hash gate

| check | value |
| --- | --- |
| manifest | `coral_pipeline/btrace_outputs/closed_loop_120/FREEZE_MANIFEST.json` |
| manifest sha256 | `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` |
| expected corpus hash | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| recomputed corpus hash | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| per-scenario hash mismatches | 0 / 138 |
| **match** | **PASS** |

## Sources

| input | path | sha256 | fields used |
| --- | --- | --- | --- |
| per-scenario oracle | `coral_pipeline/btrace_outputs/closed_loop_120/scenarios/<scenario_id>/oracle.json` | per-file (138 files) | `report_family`, `fault_type`, `role`, `base_tree_id` |
| per-scenario provenance | `coral_pipeline/btrace_outputs/closed_loop_120/scenarios/<scenario_id>/provenance.json` | per-file (138 files) | `base_tree_id` (cross-checked against oracle) |
| sealed diagnosis | `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/RUN_INDEX.json` | `f610203274611730c6900e728c92ff9bcf667a6f16c91dd0e7b43c545b9cc4ee` | `strict_buckets`, `primaries` |
| deterministic repair | `coral_pipeline/btrace_outputs/deterministic_only_120/z345_arms/z345/ARM_D1.json` | `dfc3f86b5f3286b9be3962c9cf0577eead91170c20dc3d3d50a80faa83c6ee18` | `rows[].applicable_edit_exists`, `rows[].v3_addressed` |
| corpus freeze manifest | `coral_pipeline/btrace_outputs/closed_loop_120/FREEZE_MANIFEST.json` | `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` | `per_scenario_content_hash`, `combined_hash` |

**Unit = scenarios.** No source contains repetitions: `RUN_INDEX.json` keys `strict_buckets` and `primaries` are dicts keyed by scenario_id (138 entries each); `ARM_D1.json` `rows` holds 138 entries with 138 distinct `scenario_id` values (arm D1 is `max_attempts = 1`, `depth = {"1": 120}`), so no collapsing was required. Counts were verified a second time against the 120 per-scenario `z345_arms/z345/scenarios/<id>/D1/summary.json` files, with 0 disagreements.

**Definitions used.** Product line = the prefix of `base_tree_id` before the first underscore, so `GEAR_IR0` → Gear and `CHAIR_IR0` → Chair. Family = the oracle's `report_family`, never inferred from the diagnosis. Runtime and initial_state scenarios are assigned by their `base_tree_id` exactly as every other scenario is. `btcause_correct` = `strict_buckets[id] == "CORRECT"`. `d1_applicable` = `applicable_edit_exists is True`. `d1_v3_addressed` = `v3_addressed is True`.

---

## T1 — Scenario count

| family | Lamp | Gear | Chair | Total |
| --- | ---: | ---: | ---: | ---: |
| Structural | 5 | 10 | 5 | 20 |
| Dependency | 6 | 11 | 3 | 20 |
| Semantic | 4 | 12 | 4 | 20 |
| Runtime | 4 | 13 | 3 | 20 |
| Initial state | 4 | 12 | 4 | 20 |
| Decorator/memory | 6 | 9 | 5 | 20 |
| **Total** | **29** | **67** | **24** | **120** |

## T2 — BTCause diagnosis correct

Count:

| family | Lamp | Gear | Chair | Total |
| --- | ---: | ---: | ---: | ---: |
| Structural | 4 | 8 | 5 | 17 |
| Dependency | 5 | 9 | 2 | 16 |
| Semantic | 3 | 9 | 3 | 15 |
| Runtime | 0 | 3 | 1 | 4 |
| Initial state | 4 | 10 | 3 | 17 |
| Decorator/memory | 4 | 8 | 3 | 15 |
| **Total** | **20** | **47** | **17** | **84** |

As `x / n`, n from T1:

| family | Lamp | Gear | Chair | Total |
| --- | ---: | ---: | ---: | ---: |
| Structural | 4 / 5 | 8 / 10 | 5 / 5 | 17 / 20 |
| Dependency | 5 / 6 | 9 / 11 | 2 / 3 | 16 / 20 |
| Semantic | 3 / 4 | 9 / 12 | 3 / 4 | 15 / 20 |
| Runtime | 0 / 4 | 3 / 13 | 1 / 3 | 4 / 20 |
| Initial state | 4 / 4 | 10 / 12 | 3 / 4 | 17 / 20 |
| Decorator/memory | 4 / 6 | 8 / 9 | 3 / 5 | 15 / 20 |
| **Total** | **20 / 29** | **47 / 67** | **17 / 24** | **84 / 120** |

## T3 — Deterministic repair applicable (z345, 9 appliers)

Count:

| family | Lamp | Gear | Chair | Total |
| --- | ---: | ---: | ---: | ---: |
| Structural | 3 | 6 | 3 | 12 |
| Dependency | 5 | 9 | 2 | 16 |
| Semantic | 3 | 10 | 3 | 16 |
| Runtime | 0 | 0 | 0 | 0 |
| Initial state | 4 | 12 | 4 | 20 |
| Decorator/memory | 4 | 8 | 3 | 15 |
| **Total** | **19** | **45** | **15** | **79** |

As `x / n`, n from T1:

| family | Lamp | Gear | Chair | Total |
| --- | ---: | ---: | ---: | ---: |
| Structural | 3 / 5 | 6 / 10 | 3 / 5 | 12 / 20 |
| Dependency | 5 / 6 | 9 / 11 | 2 / 3 | 16 / 20 |
| Semantic | 3 / 4 | 10 / 12 | 3 / 4 | 16 / 20 |
| Runtime | 0 / 4 | 0 / 13 | 0 / 3 | 0 / 20 |
| Initial state | 4 / 4 | 12 / 12 | 4 / 4 | 20 / 20 |
| Decorator/memory | 4 / 6 | 8 / 9 | 3 / 5 | 15 / 20 |
| **Total** | **19 / 29** | **45 / 67** | **15 / 24** | **79 / 120** |

Runtime row is 0 by design: no applier fires on runtime faults.

## T4 — Deterministic repair V3-addressed (z345, 9 appliers)

Count:

| family | Lamp | Gear | Chair | Total |
| --- | ---: | ---: | ---: | ---: |
| Structural | 2 | 4 | 2 | 8 |
| Dependency | 5 | 8 | 2 | 15 |
| Semantic | 3 | 9 | 3 | 15 |
| Runtime | 0 | 0 | 0 | 0 |
| Initial state | 4 | 12 | 4 | 20 |
| Decorator/memory | 4 | 8 | 3 | 15 |
| **Total** | **18** | **41** | **14** | **73** |

As `x / n`, n from T1:

| family | Lamp | Gear | Chair | Total |
| --- | ---: | ---: | ---: | ---: |
| Structural | 2 / 5 | 4 / 10 | 2 / 5 | 8 / 20 |
| Dependency | 5 / 6 | 8 / 11 | 2 / 3 | 15 / 20 |
| Semantic | 3 / 4 | 9 / 12 | 3 / 4 | 15 / 20 |
| Runtime | 0 / 4 | 0 / 13 | 0 / 3 | 0 / 20 |
| Initial state | 4 / 4 | 12 / 12 | 4 / 4 | 20 / 20 |
| Decorator/memory | 4 / 6 | 8 / 9 | 3 / 5 | 15 / 20 |
| **Total** | **18 / 29** | **41 / 67** | **14 / 24** | **73 / 120** |

Runtime row is 0 by design: no applier fires on runtime faults.

## Negative controls

| | Lamp | Gear | Chair | Total |
| --- | ---: | ---: | ---: | ---: |
| Control count | 4 | 10 | 4 | 18 |
| BTCause false alarms | 0 | 0 | 0 | 0 |

False alarm = a control on which BTCause names a cause instead of abstaining. All 18 controls have `strict_buckets` = `UNKNOWN` and `primaries` = `UNKNOWN`.

## Empty cells (0 scenarios)

| table | family | line |
| --- | --- | --- |
| T2 | Runtime | Lamp |
| T3 | Runtime | Lamp |
| T3 | Runtime | Gear |
| T3 | Runtime | Chair |
| T4 | Runtime | Lamp |
| T4 | Runtime | Gear |
| T4 | Runtime | Chair |

T1 has no empty cell: every family × line combination holds at least one scenario. Every empty cell above lies in the Runtime row, and T3 and T4 are empty across all three lines there.

---

## Reconciliation

| check | result | as computed |
| --- | --- | --- |
| T1 row totals = 20 for every family | **PASS** | Structural=20; Dependency=20; Semantic=20; Runtime=20; Initial state=20; Decorator/memory=20 |
| T1 grand total = 120 | **PASS** | grand=120 |
| T1 column totals: Gear 67, Lamp 29, Chair 24 | **PASS** | Gear=67, Lamp=29, Chair=24 |
| T2 grand total = 84 | **PASS** | grand=84 |
| T2 column totals: Gear 47, Lamp 20, Chair 17 | **PASS** | Gear=47, Lamp=20, Chair=17 |
| T3 grand total = 79 | **PASS** | grand=79 |
| T4 grand total = 73 | **PASS** | grand=73 |
| Controls total = 18 | **PASS** | n=18 |
| Controls BTCause false alarms = 0 | **PASS** | false_alarms=0 |

All checks PASS.

A previously listed check on the T3 column split (Gear 43 / Chair 17) was withdrawn by the requester: it came from a different 79-scenario set. The T3 column totals are Lamp 19 / Gear 45 / Chair 15, independently confirmed against `action_naming_120/STEP1_PRECOMPUTE.json` key `step_1c_populations.S.scenario_ids`, which is the same 79 scenarios id-for-id.

