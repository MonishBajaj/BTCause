# KR3 — Fault Family Analysis

Date: 2026-08-29T15:19:02.374169+00:00

## A. CONTENT FAULTS (BT03, BT04)

- **BT03** (MISSING_BEHAVIOR): package=CONFIRMED, D1=Y, D2=Y, symptom=`precondition: hold(left_hand, inwardgripper)`
- **BT04** (BEHAVIOR_SUBSTITUTION): package=UNKNOWN, D1=Y, D2=N, symptom=`action: pick_up(left_hand, defaultgripper, chairleg1)`

## B. GROUNDING / CONDITION (BT05, BT06)

- **BT05** (PARAMETER_GROUNDING): package=UNKNOWN, D1=Y, D2=N, symptom=`precondition: hold(left_hand, inwardgripper)`
- **BT06** (BLOCKING_PRECONDITION): package=CONFIRMED, D1=Y, D2=Y, symptom=`precondition: hold(left_hand, parallelgripper)`

## C. DEPENDENCY FAULTS (BT07, BT08)

- **BT07** (WRONG_ORDERING): package=UNKNOWN, D1=N, D2=N, symptom=`precondition: hold(left_hand, inwardgripper)`
- **BT08** (MISSING_PREREQUISITE_SUBTREE): package=CONFIRMED, D1=Y, D2=Y, symptom=`precondition: is_empty(defaultgripper)`

## D. STRUCTURAL FAULTS (BT09, BT10)

- **BT09** (STRUCTURAL_MISPLACEMENT): package=UNKNOWN, D1=N, D2=N, symptom=`precondition: is_empty(defaultgripper)`
- **BT10** (WRONG_CONTROL_FLOW_STRUCTURE): package=UNKNOWN, D1=N, D2=N, symptom=`target: is_screwed_to(chairnut1, chairseatbolt1)`
