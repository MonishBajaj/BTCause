# Final Untouched Holdout Design

**Status:** `FINAL_UNTOUCHED_HOLDOUT_FROZEN`  
**Provenance:** `FINAL_UNTOUCHED_HOLDOUT`  
**Benchmark version:** `final_untouched_holdout_v1`  
**Algorithm reference:** `BTRACE_FINAL_ALGORITHM_FROZEN` (no BTRACE run on holdout)

## Scientific purpose

Prospective holdout for independent evaluation: does frozen strengthened BTRACE generalize to unseen BT failure instances across causal mechanisms?

Design is **not** tuned to BTRACE successes. Taxonomy and topology diversity drive selection.

## Final denominator

**21** scenarios (21 prevalidated and frozen).

21 chosen (vs target 20) to satisfy **two deliberate ambiguity cases** (HO18, HO21) without dropping required mechanism coverage.

## Taxonomy target vs actual

| Family | Target | Actual |
|--------|--------|--------|
| RUNTIME_BEHAVIOR | 4 | 4 |
| DEPENDENCY | 4 | 4 |
| SEMANTIC | 4 | 5 |
| STRUCTURAL | 6 | 6 |
| INITIAL_STATE | 2 | 2 |

## Required mechanism coverage

- **Runtime:** EXECUTION_FAILURE (HO11, HO14), EFFECT_REALIZATION_FAILURE (HO12), MID_RUN_STATE_FAILURE (HO13)
- **Dependency:** MISSING_BEHAVIOR_OR_PRODUCER (HO07), MISSING_PREREQUISITE_SUBTREE (HO08), BLOCKING_PREREQUISITE (HO09, HO10)
- **Semantic:** PARAMETER_GROUNDING (HO15, HO17, HO18), BEHAVIOR_SUBSTITUTION (HO16, HO19)
- **Structural:** ORDERING (HO01, HO02, HO05), STRUCTURAL_MISPLACEMENT (HO03), CONTROL_FLOW_STRUCTURE (HO04, HO06)
- **Initial state:** INITIAL_STATE_FAILURE (HO20, HO21)
- **Root vs compensatory:** HO17 (place topology, oracle-only compensatory structure)
- **Ambiguity:** HO18, HO21 (predeclared competing explanations)
- **Strengthened-capability tests (partial):** parameter rebind (HO15, HO17), order repair (HO01, HO02, HO05), behavior substitution (HO16, HO19), disambiguation (HO17)

## Replayability balance

Predeclared independently of BTRACE:

```json
{
  "EXECUTABLE_INTERVENTION_EXPECTED": 14,
  "NON_EXECUTABLE_OR_PARTIAL_INTERVENTION_EXPECTED": 7
}
```

## Topology diversity

- **gear_insert_shaft** (GEARSET): HO01, HO03–HO04, HO09, HO11–HO12, HO15, HO19–HO20
- **chair_screw_nut** (CHAIR): HO02, HO05–HO06, HO08
- **lamp_place_shade** (PLACE): HO07, HO10, HO13–HO14, HO16–HO18, HO21

No exact reuse of Lamp, G3, P6, KR/E, GF1–GF6, or Phase 1/2 development instance IDs.

## Holdout selection blindness

Candidates chosen by taxonomy coverage, topology diversity, fault-type balance, ambiguity, and replayability — **not** diagnostic performance. BTRACE never executed during construction.

## Predeclared final metrics (post-freeze only)

hypothesis_recall, confirmed_coverage, resolved_coverage, resolved_precision, abstention_rate, wrong_resolution_rate — stratified by taxonomy, fault type, ambiguity, replayability, failed_node_equals_cause.

## Baseline plan (not run at freeze)

M0 failure location | M1 trace/HP-only | M2 frozen LLM diagnostician | M3 frozen strengthened BTRACE
