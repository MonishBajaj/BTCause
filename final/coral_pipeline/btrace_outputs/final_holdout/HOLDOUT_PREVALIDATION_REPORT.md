# Holdout Prevalidation Report

**Verdict:** `FINAL_UNTOUCHED_HOLDOUT_FROZEN`
**Generated:** 2026-08-30T21:29:40.806402+00:00
**Denominator:** 21 (accepted 21)

## Gates

All scenarios validated with KIOS symbolic execution only. BTRACE not run.

| ID | P1 | P2 | P3 | P4 | Status |
|---|---|---|---|---|---|
| HO01 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO02 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO03 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO04 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO05 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO06 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO07 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO08 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO09 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO10 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO11 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO12 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO13 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO14 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO15 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO16 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO17 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO18 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO19 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO20 | True | True | True | True | PREVALIDATED_AND_FROZEN |
| HO21 | True | True | True | True | PREVALIDATED_AND_FROZEN |

## Composition

```json
{
  "taxonomy_family": {
    "STRUCTURAL": 6,
    "DEPENDENCY": 4,
    "RUNTIME_BEHAVIOR": 4,
    "SEMANTIC": 5,
    "INITIAL_STATE": 2
  },
  "fault_type": {
    "ORDERING": 3,
    "STRUCTURAL_MISPLACEMENT": 1,
    "CONTROL_FLOW_STRUCTURE": 2,
    "MISSING_BEHAVIOR_OR_PRODUCER": 1,
    "MISSING_PREREQUISITE_SUBTREE": 1,
    "BLOCKING_PREREQUISITE": 2,
    "EXECUTION_FAILURE": 2,
    "EFFECT_REALIZATION_FAILURE": 1,
    "MID_RUN_STATE_FAILURE": 1,
    "PARAMETER_GROUNDING": 3,
    "BEHAVIOR_SUBSTITUTION": 2,
    "INITIAL_STATE_FAILURE": 2
  },
  "topology": {
    "gear_insert_shaft": 9,
    "chair_screw_nut": 4,
    "lamp_place_shade": 8
  },
  "ambiguity": {
    "IDENTIFIABLE": 19,
    "DELIBERATELY_AMBIGUOUS": 2
  },
  "replayability_class": {
    "EXECUTABLE_INTERVENTION_EXPECTED": 14,
    "NON_EXECUTABLE_OR_PARTIAL_INTERVENTION_EXPECTED": 7
  },
  "failed_node_equals_cause": {
    "False": 16,
    "True": 5
  },
  "structural_distance_category": {
    "3+": 3,
    "NOT_COMPUTABLE": 6,
    "0": 7,
    "1": 5
  },
  "denominator": 21
}
```

## Anti-leakage

Pass: **True** (hits: 0)
