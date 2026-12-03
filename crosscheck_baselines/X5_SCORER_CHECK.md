# X5 independent scorer check

Independent scorer: `crosscheck_baselines/independent_score.py` (does not import the project scorer).
Mapping: strip kind prefixes, case-fold; CORRECT if the planted subject equals or is contained in the reported display,
or if every `planted_causes` member appears in the reported text when two or more are listed.

## Disagreements (independent strict vs project strict)

### B1 / recomputed: 24

| scenario | planted | reported | project | independent |
| --- | --- | --- | --- | --- |
| HO-IS11 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS12 | is_empty(defaultgripper) | precondition: is_empty(defaultgripper) | WRONG | CORRECT |
| HO-IS13 | is_empty(parallelgripper) | precondition: is_empty(parallelgripper) | WRONG | CORRECT |
| HO-IS14 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS15 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS16 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS17 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS18 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS19 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS20 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-SM01 | precondition: hold(left_hand, parallelgripper) | precondition: hold(left_hand, parallelgripper) | WRONG | CORRECT |
| HO-SM02 | precondition: hold(left_hand, outwardgripper) | precondition: hold(left_hand, outwardgripper) | WRONG | CORRECT |
| HO-SM03 | precondition: hold(left_hand, inwardgripper) | precondition: hold(left_hand, inwardgripper) | WRONG | CORRECT |
| HO-SM04 | precondition: hold(left_hand, clampgripper) | precondition: hold(left_hand, clampgripper) | WRONG | CORRECT |
| HO-SM05 | precondition: hold(left_hand, parallelgripper) | precondition: hold(left_hand, parallelgripper) | WRONG | CORRECT |
| HO-SM16 | action: put_down(left_hand, defaultgripper, shaft3) | action: put_down(left_hand, defaultgripper, shaft3) | WRONG | CORRECT |
| HO-SM17 | action: put_down(left_hand, outwardgripper, compoundgear) | action: put_down(left_hand, outwardgripper, compoundgear) | WRONG | CORRECT |
| HO-SM18 | action: put_down(left_hand, outwardgripper, lampshade) | action: put_down(left_hand, outwardgripper, lampshade) | WRONG | CORRECT |
| HO-SM19 | action: put_down(left_hand, inwardgripper, chairnut1) | action: put_down(left_hand, inwardgripper, chairnut1) | WRONG | CORRECT |
| HO-SM20 | action: put_down(left_hand, inwardgripper, chairnut2) | action: put_down(left_hand, inwardgripper, chairnut2) | WRONG | CORRECT |
| HO-ST13 | action: put_down(left_hand, outwardgripper, gear2) | action: put_down(left_hand, outwardgripper, gear2) | WRONG | CORRECT |
| HO-ST14 | action: put_down(left_hand, outwardgripper, gear3) | action: put_down(left_hand, outwardgripper, gear3) | WRONG | CORRECT |
| HO-ST15 | action: put_down(left_hand, clampgripper, lampbulb) | action: put_down(left_hand, clampgripper, lampbulb) | WRONG | CORRECT |
| HO-ST16 | action: put_down(left_hand, inwardgripper, chairnut1) | action: put_down(left_hand, inwardgripper, chairnut1) | WRONG | CORRECT |

### B1 / stored: 24

| scenario | planted | reported | project | independent |
| --- | --- | --- | --- | --- |
| HO-IS11 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS12 | is_empty(defaultgripper) | precondition: is_empty(defaultgripper) | WRONG | CORRECT |
| HO-IS13 | is_empty(parallelgripper) | precondition: is_empty(parallelgripper) | WRONG | CORRECT |
| HO-IS14 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS15 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS16 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS17 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS18 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS19 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS20 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-SM01 | precondition: hold(left_hand, parallelgripper) | precondition: hold(left_hand, parallelgripper) | WRONG | CORRECT |
| HO-SM02 | precondition: hold(left_hand, outwardgripper) | precondition: hold(left_hand, outwardgripper) | WRONG | CORRECT |
| HO-SM03 | precondition: hold(left_hand, inwardgripper) | precondition: hold(left_hand, inwardgripper) | WRONG | CORRECT |
| HO-SM04 | precondition: hold(left_hand, clampgripper) | precondition: hold(left_hand, clampgripper) | WRONG | CORRECT |
| HO-SM05 | precondition: hold(left_hand, parallelgripper) | precondition: hold(left_hand, parallelgripper) | WRONG | CORRECT |
| HO-SM16 | action: put_down(left_hand, defaultgripper, shaft3) | action: put_down(left_hand, defaultgripper, shaft3) | WRONG | CORRECT |
| HO-SM17 | action: put_down(left_hand, outwardgripper, compoundgear) | action: put_down(left_hand, outwardgripper, compoundgear) | WRONG | CORRECT |
| HO-SM18 | action: put_down(left_hand, outwardgripper, lampshade) | action: put_down(left_hand, outwardgripper, lampshade) | WRONG | CORRECT |
| HO-SM19 | action: put_down(left_hand, inwardgripper, chairnut1) | action: put_down(left_hand, inwardgripper, chairnut1) | WRONG | CORRECT |
| HO-SM20 | action: put_down(left_hand, inwardgripper, chairnut2) | action: put_down(left_hand, inwardgripper, chairnut2) | WRONG | CORRECT |
| HO-ST13 | action: put_down(left_hand, outwardgripper, gear2) | action: put_down(left_hand, outwardgripper, gear2) | WRONG | CORRECT |
| HO-ST14 | action: put_down(left_hand, outwardgripper, gear3) | action: put_down(left_hand, outwardgripper, gear3) | WRONG | CORRECT |
| HO-ST15 | action: put_down(left_hand, clampgripper, lampbulb) | action: put_down(left_hand, clampgripper, lampbulb) | WRONG | CORRECT |
| HO-ST16 | action: put_down(left_hand, inwardgripper, chairnut1) | action: put_down(left_hand, inwardgripper, chairnut1) | WRONG | CORRECT |

### BTCause / rerun: 34

| scenario | planted | reported | project | independent |
| --- | --- | --- | --- | --- |
| HO-DM06 | inverter: not_yet_shaft1 | GuardPolarity(precondition: hold(clampgripper, shaft1); action: pick_up(left_han | CORRECT | WRONG |
| HO-DM07 | inverter: not_yet_lampbulb | GuardPolarity(precondition: hold(clampgripper, lampbulb); action: pick_up(left_h | CORRECT | WRONG |
| HO-DM08 | inverter: not_yet_lampbulb | GuardPolarity(precondition: hold(clampgripper, lampbulb); action: pick_up(left_h | CORRECT | WRONG |
| HO-DM09 | inverter: not_yet_chairnut1 | GuardPolarity(precondition: hold(inwardgripper, chairnut1); action: pick_up(left | CORRECT | WRONG |
| HO-DM10 | inverter: not_yet_chairnut2 | GuardPolarity(precondition: hold(inwardgripper, chairnut2); action: pick_up(left | CORRECT | WRONG |
| HO-DP01 | action: change_tool(left_hand, outwardgripper, parallelgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP02 | action: change_tool(left_hand, defaultgripper, outwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP03 | action: change_tool(left_hand, inwardgripper, outwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP04 | action: change_tool(left_hand, inwardgripper, clampgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP05 | action: change_tool(left_hand, parallelgripper, outwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP06 | action: change_tool(left_hand, defaultgripper, inwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP07 | action: change_tool(left_hand, clampgripper, defaultgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP08 | selector: put_down(left_hand, outwardgripper, gear2) | Present(put_down)=FALSE | CORRECT | WRONG |
| HO-DP09 | selector: change_tool(left_hand, outwardgripper, clampgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP10 | selector: change_tool(left_hand, defaultgripper, outwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP11 | selector: change_tool(left_hand, inwardgripper, defaultgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP12 | selector: change_tool(left_hand, defaultgripper, inwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP13 | selector: change_tool(left_hand, clampgripper, inwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP14 | selector: change_tool(left_hand, outwardgripper, inwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-RT06 | action: change_tool(left_hand, defaultgripper, clampgripper) | BehaviorOutcome(action: change_tool(left_hand, defaultgripper, clampgripper))=FA | WRONG | CORRECT |
| HO-SM01 | precondition: hold(left_hand, parallelgripper) | Parameter(hold,arg1)=parallelgripper | CORRECT | WRONG |
| HO-SM02 | precondition: hold(left_hand, outwardgripper) | Parameter(hold,arg1)=outwardgripper | CORRECT | WRONG |
| HO-SM03 | precondition: hold(left_hand, inwardgripper) | Parameter(hold,arg1)=inwardgripper | CORRECT | WRONG |
| HO-SM04 | precondition: hold(left_hand, clampgripper) | Parameter(hold,arg1)=clampgripper | CORRECT | WRONG |
| HO-SM05 | precondition: hold(left_hand, parallelgripper) | Parameter(hold,arg1)=parallelgripper | CORRECT | WRONG |
| … | 9 more | | | |

### BTCause / stored: 34

| scenario | planted | reported | project | independent |
| --- | --- | --- | --- | --- |
| HO-DM06 | inverter: not_yet_shaft1 | GuardPolarity(precondition: hold(clampgripper, shaft1); action: pick_up(left_han | CORRECT | WRONG |
| HO-DM07 | inverter: not_yet_lampbulb | GuardPolarity(precondition: hold(clampgripper, lampbulb); action: pick_up(left_h | CORRECT | WRONG |
| HO-DM08 | inverter: not_yet_lampbulb | GuardPolarity(precondition: hold(clampgripper, lampbulb); action: pick_up(left_h | CORRECT | WRONG |
| HO-DM09 | inverter: not_yet_chairnut1 | GuardPolarity(precondition: hold(inwardgripper, chairnut1); action: pick_up(left | CORRECT | WRONG |
| HO-DM10 | inverter: not_yet_chairnut2 | GuardPolarity(precondition: hold(inwardgripper, chairnut2); action: pick_up(left | CORRECT | WRONG |
| HO-DP01 | action: change_tool(left_hand, outwardgripper, parallelgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP02 | action: change_tool(left_hand, defaultgripper, outwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP03 | action: change_tool(left_hand, inwardgripper, outwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP04 | action: change_tool(left_hand, inwardgripper, clampgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP05 | action: change_tool(left_hand, parallelgripper, outwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP06 | action: change_tool(left_hand, defaultgripper, inwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP07 | action: change_tool(left_hand, clampgripper, defaultgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP08 | selector: put_down(left_hand, outwardgripper, gear2) | Present(put_down)=FALSE | CORRECT | WRONG |
| HO-DP09 | selector: change_tool(left_hand, outwardgripper, clampgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP10 | selector: change_tool(left_hand, defaultgripper, outwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP11 | selector: change_tool(left_hand, inwardgripper, defaultgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP12 | selector: change_tool(left_hand, defaultgripper, inwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP13 | selector: change_tool(left_hand, clampgripper, inwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-DP14 | selector: change_tool(left_hand, outwardgripper, inwardgripper) | Present(change_tool)=FALSE | CORRECT | WRONG |
| HO-RT06 | action: change_tool(left_hand, defaultgripper, clampgripper) | BehaviorOutcome(action: change_tool(left_hand, defaultgripper, clampgripper))=FA | WRONG | CORRECT |
| HO-SM01 | precondition: hold(left_hand, parallelgripper) | Parameter(hold,arg1)=parallelgripper | CORRECT | WRONG |
| HO-SM02 | precondition: hold(left_hand, outwardgripper) | Parameter(hold,arg1)=outwardgripper | CORRECT | WRONG |
| HO-SM03 | precondition: hold(left_hand, inwardgripper) | Parameter(hold,arg1)=inwardgripper | CORRECT | WRONG |
| HO-SM04 | precondition: hold(left_hand, clampgripper) | Parameter(hold,arg1)=clampgripper | CORRECT | WRONG |
| HO-SM05 | precondition: hold(left_hand, parallelgripper) | Parameter(hold,arg1)=parallelgripper | CORRECT | WRONG |
| … | 9 more | | | |

### BTCause / stored_control: 18

| scenario | planted | reported | project | independent |
| --- | --- | --- | --- | --- |
| HO-NC01 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC02 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC03 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC04 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC05 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC06 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC07 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC08 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC09 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC10 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC11 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC12 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC13 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC14 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC15 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC16 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC17 |  | UNKNOWN | ABSTAIN | UNKNOWN |
| HO-NC18 |  | UNKNOWN | ABSTAIN | UNKNOWN |

### M0 / recomputed: 42

| scenario | planted | reported | project | independent |
| --- | --- | --- | --- | --- |
| HO-DM11 | timeout: pick_bound_shaft1 | timeout: pick_bound_shaft1 | WRONG | CORRECT |
| HO-DM12 | timeout: pick_bound_gear3 | timeout: pick_bound_gear3 | WRONG | CORRECT |
| HO-DM13 | timeout: pick_bound_lampshade | timeout: pick_bound_lampshade | WRONG | CORRECT |
| HO-DM14 | timeout: pick_bound_lampbulb | timeout: pick_bound_lampbulb | WRONG | CORRECT |
| HO-DM15 | timeout: pick_bound_chairleg2 | timeout: pick_bound_chairleg2 | WRONG | CORRECT |
| HO-IS11 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS12 | is_empty(defaultgripper) | precondition: is_empty(defaultgripper) | WRONG | CORRECT |
| HO-IS13 | is_empty(parallelgripper) | precondition: is_empty(parallelgripper) | WRONG | CORRECT |
| HO-IS14 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS15 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS16 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS17 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS18 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS19 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS20 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-RT01 | action: insert(left_hand, outwardgripper, gear2, shaft2) | action: insert(left_hand, outwardgripper, gear2, shaft2) | WRONG | CORRECT |
| HO-RT02 | action: place(left_hand, outwardgripper, lampshade, lampbulb) | action: place(left_hand, outwardgripper, lampshade, lampbulb) | WRONG | CORRECT |
| HO-RT03 | action: screw(left_hand, inwardgripper, chairnut1, chairseatbolt1) | action: screw(left_hand, inwardgripper, chairnut1, chairseatbolt1) | WRONG | CORRECT |
| HO-RT04 | action: change_tool(left_hand, clampgripper, inwardgripper) | action: change_tool(left_hand, clampgripper, inwardgripper) | WRONG | CORRECT |
| HO-RT05 | action: change_tool(left_hand, clampgripper, outwardgripper) | action: change_tool(left_hand, clampgripper, outwardgripper) | WRONG | CORRECT |
| HO-RT06 | action: change_tool(left_hand, defaultgripper, clampgripper) | action: change_tool(left_hand, defaultgripper, clampgripper) | WRONG | CORRECT |
| HO-RT07 | action: place(left_hand, outwardgripper, lampshade, lampbulb) | action: place(left_hand, outwardgripper, lampshade, lampbulb) | WRONG | CORRECT |
| HO-RT08 | action: pick_up(left_hand, defaultgripper, chairleg1) | action: pick_up(left_hand, defaultgripper, chairleg1) | WRONG | CORRECT |
| HO-SM01 | precondition: hold(left_hand, parallelgripper) | precondition: hold(left_hand, parallelgripper) | WRONG | CORRECT |
| HO-SM02 | precondition: hold(left_hand, outwardgripper) | precondition: hold(left_hand, outwardgripper) | WRONG | CORRECT |
| … | 17 more | | | |

### M0 / stored: 42

| scenario | planted | reported | project | independent |
| --- | --- | --- | --- | --- |
| HO-DM11 | timeout: pick_bound_shaft1 | timeout: pick_bound_shaft1 | WRONG | CORRECT |
| HO-DM12 | timeout: pick_bound_gear3 | timeout: pick_bound_gear3 | WRONG | CORRECT |
| HO-DM13 | timeout: pick_bound_lampshade | timeout: pick_bound_lampshade | WRONG | CORRECT |
| HO-DM14 | timeout: pick_bound_lampbulb | timeout: pick_bound_lampbulb | WRONG | CORRECT |
| HO-DM15 | timeout: pick_bound_chairleg2 | timeout: pick_bound_chairleg2 | WRONG | CORRECT |
| HO-IS11 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS12 | is_empty(defaultgripper) | precondition: is_empty(defaultgripper) | WRONG | CORRECT |
| HO-IS13 | is_empty(parallelgripper) | precondition: is_empty(parallelgripper) | WRONG | CORRECT |
| HO-IS14 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS15 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS16 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS17 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS18 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS19 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS20 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-RT01 | action: insert(left_hand, outwardgripper, gear2, shaft2) | action: insert(left_hand, outwardgripper, gear2, shaft2) | WRONG | CORRECT |
| HO-RT02 | action: place(left_hand, outwardgripper, lampshade, lampbulb) | action: place(left_hand, outwardgripper, lampshade, lampbulb) | WRONG | CORRECT |
| HO-RT03 | action: screw(left_hand, inwardgripper, chairnut1, chairseatbolt1) | action: screw(left_hand, inwardgripper, chairnut1, chairseatbolt1) | WRONG | CORRECT |
| HO-RT04 | action: change_tool(left_hand, clampgripper, inwardgripper) | action: change_tool(left_hand, clampgripper, inwardgripper) | WRONG | CORRECT |
| HO-RT05 | action: change_tool(left_hand, clampgripper, outwardgripper) | action: change_tool(left_hand, clampgripper, outwardgripper) | WRONG | CORRECT |
| HO-RT06 | action: change_tool(left_hand, defaultgripper, clampgripper) | action: change_tool(left_hand, defaultgripper, clampgripper) | WRONG | CORRECT |
| HO-RT07 | action: place(left_hand, outwardgripper, lampshade, lampbulb) | action: place(left_hand, outwardgripper, lampshade, lampbulb) | WRONG | CORRECT |
| HO-RT08 | action: pick_up(left_hand, defaultgripper, chairleg1) | action: pick_up(left_hand, defaultgripper, chairleg1) | WRONG | CORRECT |
| HO-SM01 | precondition: hold(left_hand, parallelgripper) | precondition: hold(left_hand, parallelgripper) | WRONG | CORRECT |
| HO-SM02 | precondition: hold(left_hand, outwardgripper) | precondition: hold(left_hand, outwardgripper) | WRONG | CORRECT |
| … | 17 more | | | |

### M2 / fresh: 42

| scenario | planted | reported | project | independent |
| --- | --- | --- | --- | --- |
| HO-DM11 | timeout: pick_bound_shaft1 | timeout: pick_bound_shaft1 | WRONG | CORRECT |
| HO-DM12 | timeout: pick_bound_gear3 | timeout: pick_bound_gear3 | WRONG | CORRECT |
| HO-DM13 | timeout: pick_bound_lampshade | timeout: pick_bound_lampshade | WRONG | CORRECT |
| HO-DM14 | timeout: pick_bound_lampbulb | timeout: pick_bound_lampbulb | WRONG | CORRECT |
| HO-DM15 | timeout: pick_bound_chairleg2 | timeout: pick_bound_chairleg2 | WRONG | CORRECT |
| HO-IS11 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS12 | is_empty(defaultgripper) | precondition: is_empty(defaultgripper) | WRONG | CORRECT |
| HO-IS13 | is_empty(parallelgripper) | precondition: is_empty(parallelgripper) | WRONG | CORRECT |
| HO-IS14 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS15 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS16 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS17 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS18 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS19 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS20 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-RT01 | action: insert(left_hand, outwardgripper, gear2, shaft2) | action: insert(left_hand, outwardgripper, gear2, shaft2) | WRONG | CORRECT |
| HO-RT02 | action: place(left_hand, outwardgripper, lampshade, lampbulb) | action: place(left_hand, outwardgripper, lampshade, lampbulb) | WRONG | CORRECT |
| HO-RT03 | action: screw(left_hand, inwardgripper, chairnut1, chairseatbolt1) | action: screw(left_hand, inwardgripper, chairnut1, chairseatbolt1) | WRONG | CORRECT |
| HO-RT04 | action: change_tool(left_hand, clampgripper, inwardgripper) | action: change_tool(left_hand, clampgripper, inwardgripper) | WRONG | CORRECT |
| HO-RT05 | action: change_tool(left_hand, clampgripper, outwardgripper) | action: change_tool(left_hand, clampgripper, outwardgripper) | WRONG | CORRECT |
| HO-RT06 | action: change_tool(left_hand, defaultgripper, clampgripper) | action: change_tool(left_hand, defaultgripper, clampgripper) | WRONG | CORRECT |
| HO-RT07 | action: place(left_hand, outwardgripper, lampshade, lampbulb) | action: place(left_hand, outwardgripper, lampshade, lampbulb) | WRONG | CORRECT |
| HO-RT08 | action: pick_up(left_hand, defaultgripper, chairleg1) | action: pick_up(left_hand, defaultgripper, chairleg1) | WRONG | CORRECT |
| HO-SM01 | precondition: hold(left_hand, parallelgripper) | precondition: hold(left_hand, parallelgripper) | WRONG | CORRECT |
| HO-SM02 | precondition: hold(left_hand, outwardgripper) | precondition: hold(left_hand, outwardgripper) | WRONG | CORRECT |
| … | 17 more | | | |

### M2 / stored: 42

| scenario | planted | reported | project | independent |
| --- | --- | --- | --- | --- |
| HO-DM11 | timeout: pick_bound_shaft1 | timeout: pick_bound_shaft1 | WRONG | CORRECT |
| HO-DM12 | timeout: pick_bound_gear3 | timeout: pick_bound_gear3 | WRONG | CORRECT |
| HO-DM13 | timeout: pick_bound_lampshade | timeout: pick_bound_lampshade | WRONG | CORRECT |
| HO-DM14 | timeout: pick_bound_lampbulb | timeout: pick_bound_lampbulb | WRONG | CORRECT |
| HO-DM15 | timeout: pick_bound_chairleg2 | timeout: pick_bound_chairleg2 | WRONG | CORRECT |
| HO-IS11 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS12 | is_empty(defaultgripper) | precondition: is_empty(defaultgripper) | WRONG | CORRECT |
| HO-IS13 | is_empty(parallelgripper) | precondition: is_empty(parallelgripper) | WRONG | CORRECT |
| HO-IS14 | is_empty(clampgripper) | precondition: is_empty(clampgripper) | WRONG | CORRECT |
| HO-IS15 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS16 | is_empty(outwardgripper) | precondition: is_empty(outwardgripper) | WRONG | CORRECT |
| HO-IS17 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS18 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS19 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-IS20 | is_empty(inwardgripper) | precondition: is_empty(inwardgripper) | WRONG | CORRECT |
| HO-RT01 | action: insert(left_hand, outwardgripper, gear2, shaft2) | action: insert(left_hand, outwardgripper, gear2, shaft2) | WRONG | CORRECT |
| HO-RT02 | action: place(left_hand, outwardgripper, lampshade, lampbulb) | action: place(left_hand, outwardgripper, lampshade, lampbulb) | WRONG | CORRECT |
| HO-RT03 | action: screw(left_hand, inwardgripper, chairnut1, chairseatbolt1) | action: screw(left_hand, inwardgripper, chairnut1, chairseatbolt1) | WRONG | CORRECT |
| HO-RT04 | action: change_tool(left_hand, clampgripper, inwardgripper) | action: change_tool(left_hand, clampgripper, inwardgripper) | WRONG | CORRECT |
| HO-RT05 | action: change_tool(left_hand, clampgripper, outwardgripper) | action: change_tool(left_hand, clampgripper, outwardgripper) | WRONG | CORRECT |
| HO-RT06 | action: change_tool(left_hand, defaultgripper, clampgripper) | action: change_tool(left_hand, defaultgripper, clampgripper) | WRONG | CORRECT |
| HO-RT07 | action: place(left_hand, outwardgripper, lampshade, lampbulb) | action: place(left_hand, outwardgripper, lampshade, lampbulb) | WRONG | CORRECT |
| HO-RT08 | action: pick_up(left_hand, defaultgripper, chairleg1) | action: pick_up(left_hand, defaultgripper, chairleg1) | WRONG | CORRECT |
| HO-SM01 | precondition: hold(left_hand, parallelgripper) | precondition: hold(left_hand, parallelgripper) | WRONG | CORRECT |
| HO-SM02 | precondition: hold(left_hand, outwardgripper) | precondition: hold(left_hand, outwardgripper) | WRONG | CORRECT |
| … | 17 more | | | |

