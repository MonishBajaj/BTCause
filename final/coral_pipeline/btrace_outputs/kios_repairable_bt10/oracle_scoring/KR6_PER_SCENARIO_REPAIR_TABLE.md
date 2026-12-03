# KR6 — Per-Scenario Repair Table

| Scenario | D5 | R1 | R2 | R3 | R4 | R3+R4 | R5 | R6 | Pattern |
|----------|----|----|----|----|----|-------|----|----|---------|
| BT03 | Y | 3/3 | 3/3 | 3/3 | 0/3 | 0/3 | 3/3 | 0/3 | MISSION_SUCCESS_WITHOUT_CAUSAL_ALIGNMENT |
| BT04 | Y | 3/3 | 3/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | WRONG_CAUSAL_EDIT |
| BT05 | Y | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 0/3 | ORACLE_ALIGNED_BUT_MISSION_FAILED |
| BT06 | Y | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 0/3 | ORACLE_ALIGNED_BUT_MISSION_FAILED |
| BT07 | N | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 1/3 | 0/3 | ORACLE_ALIGNED_BUT_MISSION_FAILED |
| BT08 | Y | 3/3 | 3/3 | 2/3 | 0/3 | 0/3 | 0/3 | 0/3 | CORRECT_CONCEPT_WRONG_LOCATION |
| BT09 | N | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 1/3 | 0/3 | ORACLE_ALIGNED_BUT_MISSION_FAILED |
| BT10 | N | — | — | — | — | — | — | — | NOT_RUN / BTRACE_DIAGNOSIS |
