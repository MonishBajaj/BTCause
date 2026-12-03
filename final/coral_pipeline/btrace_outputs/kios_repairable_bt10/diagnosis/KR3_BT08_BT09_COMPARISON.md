# KR3 — BT08 vs BT09 Comparison

Shared downstream symptom: `precondition: is_empty(defaultgripper)`

## BT08 — MISSING_PREREQUISITE_SUBTREE

- Oracle: put_down subtree removed; defaultgripper retains chairleg1, is_empty(defaultgripper) fails at change_tool, blocking enti...
- D1 (true cause in set): True
- BTRACE explanation: Present(put_down)=FALSE
- Classification: absent prerequisite

## BT09 — STRUCTURAL_MISPLACEMENT

- Oracle: put_down subtree moved from main sequence head to pick_up selector alternate branch; change_tool fails on is_empty(defau...
- D1 (true cause in set): False
- BTRACE explanation: MISSING_BEHAVIOR_CANDIDATE(place)
- Classification: not distinguished

## Distinction

BTRACE distinguished absent vs misplaced: **True**
