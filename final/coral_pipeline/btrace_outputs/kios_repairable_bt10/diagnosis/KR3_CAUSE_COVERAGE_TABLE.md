# KR3 — Cause Coverage Table

| Scenario | Raw runtime | Mission | Failure symptom | Package | D1 | Status | Confirmed | D4 | D5 | Struct loc | D6 | Explanation |
|----------|-------------|---------|---------------|---------|----|--------|-----------|----|----|------------|----|----|
| BT03 | FAILURE | FAILURE | `precondition: hold(left_hand, inwardgripper)` | CONFIRMED | Y | CONFIRMED | Y | Y | Y | EXACT | N | Present(change_tool)=FALSE |
| BT04 | TIMEOUT | FAILURE | `action: pick_up(left_hand, defaultgripper, chairleg1)` | UNKNOWN | Y | POSSIBLE | N | Y | Y | PARTIAL | N | MISSING_BEHAVIOR_CANDIDATE(put_down) |
| BT05 | FAILURE | FAILURE | `precondition: hold(left_hand, inwardgripper)` | UNKNOWN | Y | POSSIBLE_UNCONFIRMED | N | Y | Y | AMBIGUOUS | N | REACHABILITY_CANDIDATE(pick_up) |
| BT06 | FAILURE | FAILURE | `precondition: hold(left_hand, parallelgripper)` | CONFIRMED | Y | CONFIRMED | Y | Y | Y | EXACT | N | NodePresence(precondition: hold(left_hand, parallelgripper)) |
| BT07 | FAILURE | FAILURE | `precondition: hold(left_hand, inwardgripper)` | UNKNOWN | N | ABSENT | N | Y | N | NONE | N | REACHABILITY_CANDIDATE(pick_up) |
| BT08 | FAILURE | FAILURE | `precondition: is_empty(defaultgripper)` | CONFIRMED | Y | CONFIRMED | Y | Y | Y | EXACT | N | Present(put_down)=FALSE |
| BT09 | FAILURE | FAILURE | `precondition: is_empty(defaultgripper)` | UNKNOWN | N | ABSENT | N | Y | N | NONE | N | MISSING_BEHAVIOR_CANDIDATE(place) |
| BT10 | FAILURE | FAILURE | `target: is_screwed_to(chairnut1, chairseatbolt1)` | UNKNOWN | N | ABSENT | N | N | N | NONE | N |  |
