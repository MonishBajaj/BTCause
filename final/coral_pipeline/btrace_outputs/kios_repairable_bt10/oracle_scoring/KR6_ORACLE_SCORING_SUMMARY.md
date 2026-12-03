# KR6 — Oracle Scoring Summary

**Benchmark:** KIOS_REPAIRABLE_BT10_V1
**Date:** 2026-08-29T15:39:52.733081+00:00

## Overall (21 trials — not BTRACE translation accuracy)

| Metric | Count |
|--------|------:|
| R1 candidate generated | 21/21 |
| R2 structurally valid | 21/21 |
| R3 oracle causal edit | 17/21 |
| R4 correct locus | 12/21 |
| R3+R4 | 12/21 |
| R5 mission success | 5/21 |
| R6 strict BTRACE-guided E2E | 0/15 max |

## True-compatible translation subset (15 trials)

- F1_guidance_delivered: 15
- F2_oracle_causal_edit: 11
- F3_correct_locus: 6
- F4_valid_oracle_aligned: 6
- F5_mission_among_oracle_aligned_valid: 0
- F6_strict_success: 0

## Independent recovery subset (6 trials, D5=NO)

- trials: 6
- oracle_causal_edit: 6
- correct_locus: 6
- valid_oracle_aligned: 6
- mission_success: 2
- independent_recovery_labeled: 6
