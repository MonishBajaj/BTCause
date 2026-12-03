# X1 re-score stored outputs

Project scorer: `paper_match_001.score_diagnosis` (BTRACE-SCORE-003).
BTCause: `final/diag_score.score_one` (same SCORE-003 via cl120_lib).
Rules labelled **strict** (main family rule) and **loose** (text/semantic matcher).

## Per-method disagreements vs stored scores

- **M0**: 0 scenario disagreements
- **M1**: 0 scenario disagreements
- **M2**: 0 scenario disagreements
- **B1**: 0 scenario disagreements
- **B1P**: 0 scenario disagreements
- **B2**: 0 scenario disagreements
- **BTCause**: 0 scenario disagreements
- **M2_controls**: 0 scenario disagreements
- **BTCause_controls**: 0 scenario disagreements

No per-scenario disagreements.

## Rescore bucket counts on HO-120 (strict / loose)

- M0 strict {'WRONG': 106, 'CORRECT': 14} ; loose {'WRONG': 91, 'CORRECT': 29}
- M1 strict {'UNKNOWN': 117, 'WRONG': 3} ; loose {'UNKNOWN': 117, 'WRONG': 3}
- M2 strict {'WRONG': 106, 'CORRECT': 14} ; loose {'WRONG': 91, 'CORRECT': 29}
- B1 strict {'UNKNOWN': 31, 'WRONG': 79, 'CORRECT': 10} ; loose {'UNKNOWN': 31, 'WRONG': 74, 'CORRECT': 15}
- B1P strict {'UNKNOWN': 31, 'WRONG': 79, 'CORRECT': 10} ; loose {'UNKNOWN': 31, 'WRONG': 74, 'CORRECT': 15}
- B2 strict {'UNKNOWN': 120} ; loose {'UNKNOWN': 120}
- BTCause strict {'CORRECT': 91, 'UNKNOWN': 17, 'MULTIPLE': 11, 'WRONG': 1} ; loose {'CORRECT': 77, 'UNKNOWN': 17, 'WRONG': 15, 'MULTIPLE': 11}
