# X2 recompute M0 and B1

M0/B1 recomputed with `heldout_paper/scripts/frozen_run_baselines.py` unchanged
(symbolic runner on stored `scenario.json`; B1 reads stored step9 gaps).
Independent M0: last `FAILURE` node on the last tick of stored `step1_tick_capture.json`.

## HO-120 vs stored

- M0 code vs stored: **0** disagreements []
- B1 code vs stored: **0** disagreements []
- M0 raw-trace vs runner final_node: **19** disagreements
- M0 raw-trace vs stored failed_node: **14** disagreements

Raw vs code (first 15):
- HO-DM01: raw=`None` code=`precondition: hold(left_hand, clampgripper)` tick=8
- HO-DM02: raw=`None` code=`precondition: hold(left_hand, outwardgripper)` tick=8
- HO-DM03: raw=`None` code=`precondition: hold(left_hand, clampgripper)` tick=4
- HO-DM04: raw=`None` code=`precondition: hold(left_hand, inwardgripper)` tick=8
- HO-DM05: raw=`None` code=`precondition: hold(left_hand, defaultgripper)` tick=0
- HO-DM11: raw=`None` code=`timeout: pick_bound_shaft1` tick=5
- HO-DM12: raw=`None` code=`timeout: pick_bound_gear3` tick=9
- HO-DM13: raw=`None` code=`timeout: pick_bound_lampshade` tick=5
- HO-DM14: raw=`None` code=`timeout: pick_bound_lampbulb` tick=9
- HO-DM15: raw=`None` code=`timeout: pick_bound_chairleg2` tick=9
- HO-ST09: raw=`None` code=`target: hold(left_hand, clampgripper)` tick=0
- HO-ST10: raw=`None` code=`target: hold(clampgripper, lampbulb)` tick=4
- HO-ST11: raw=`None` code=`target: is_screwed_to(chairnut1, chairseatbolt1)` tick=0
- HO-ST12: raw=`None` code=`target: hold(defaultgripper, chairleg1)` tick=0
- HO-NC01: raw=`precondition: hold(outwardgripper, lampshade)` code=`None` tick=7

## 18 controls (successful missions)

Each method's output on a successful run:

| id | mission | M0 | B1 | raw-trace M0 |
| --- | --- | --- | --- | --- |
| HO-NC01 | success | UNKNOWN/abstain | UNKNOWN/abstain | precondition: hold(outwardgripper, lampshade) |
| HO-NC02 | success | UNKNOWN/abstain | UNKNOWN/abstain | precondition: hold(clampgripper, shaft1) |
| HO-NC03 | success | UNKNOWN/abstain | UNKNOWN/abstain | precondition: hold(outwardgripper, compoundgear) |
| HO-NC04 | success | UNKNOWN/abstain | UNKNOWN/abstain | precondition: hold(defaultgripper, shaft3) |
| HO-NC05 | success | UNKNOWN/abstain | UNKNOWN/abstain | precondition: hold(defaultgripper, chairleg2) |
| HO-NC06 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC07 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC08 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC09 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC10 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC11 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC12 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC13 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC14 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC15 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC16 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC17 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
| HO-NC18 | success | UNKNOWN/abstain | UNKNOWN/abstain | None |
