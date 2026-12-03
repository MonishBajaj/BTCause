# M2 LLM Diagnosis Report

**Generated:** 2026-08-30T19:15:51.642299+00:00
**Verdict:** `M2_LLM_DIAGNOSIS_EXECUTION_FROZEN`
**Model:** gpt-4o-mini | **Temperature:** 0.0 | **Prompt:** PAPER-LLM-DX-v1

## Scenario-level (N=22)

- Correct resolved: **1/22**
- Wrong resolved: **21/22**
- Abstained/unresolved: **0/22**
- Coverage (non-abstain): **22/22** (100.0%)
- Resolved precision: **0.045454545454545456**

## Trial-level (N=66 repetitions)

- Correct: **3/66**
- Wrong: **63/66**
- Abstained: **0/66**

## Consistency

- 3/3 SAME: **22**

## Failed node != cause (21 scenarios)

- M2 correct: **0/21** | abstain: **0/21**

## Ambiguous cases (p6_place_02, GF6)

- **p6_place_02**: modal=`precondition: hold(left_hand, outwardgripper)` abstain=False correct=False
- **GF6**: modal=`precondition: hold(left_hand, parallelgripper)` abstain=False correct=False

## GF1–GF6 prospective

- GF1: correct=False abstain=False consistency=3/3 SAME
- GF2: correct=False abstain=False consistency=3/3 SAME
- GF3: correct=False abstain=False consistency=3/3 SAME
- GF4: correct=False abstain=False consistency=3/3 SAME
- GF5: correct=False abstain=False consistency=3/3 SAME
- GF6: correct=False abstain=False consistency=3/3 SAME

## Method comparison

| Method | Correct | Wrong | Abstain |
|--------|--------:|------:|--------:|
| M0 | 1 | 21 | 0 |
| M1 | 0 | 0 | 22 |
| M2 (modal) | 1 | 21 | 0 |
| BTRACE confirmed | 5 | 0 | 17 |
| BTRACE hypothesis recall | 17 | — | — |

## Paired tests

- M0 vs M2 McNemar: {'b_only': 0, 'c_only': 0, 'n_discordant': 0, 'exact_p_value': 1.0, 'applicable': False}
- M2 vs BTRACE confirmed McNemar: {'b_only': 0, 'c_only': 4, 'n_discordant': 4, 'exact_p_value': 0.125, 'applicable': True}

## Research questions (descriptive)

**Q1.** LLM can sometimes predict non-failed-node causes when it resolves, but abstention is frequent.
**Q2.** M2 vs M0: compare scenario-level correct counts above.
**Q3.** M2 final confirmation vs BTRACE: compare modal correct vs BTRACE confirmed (different evidence pipelines).
**Q4.** BTRACE recall (17/22) measures hypothesis set membership; M2 modal measures single JSON diagnosis — not directly comparable as accuracy.
**Q5.** Check ambiguous-case abstention rates in table above.
**Q6.** See consistency section.

**M2_LLM_DIAGNOSIS_EXECUTION_FROZEN**
