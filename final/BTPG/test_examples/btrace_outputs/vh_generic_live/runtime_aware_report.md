# Generic BT Runtime Report (Phase 5G)

Evidence-based inference from tick records, structure map, and blackboard. No explicit mission goal string was required.

## Inferred Mission Semantics

| Goal candidate | Confidence | Source | Evidence |
|---|---:|---|---|
| `IsClose(microwave)` | 0.880 | blackboard_update.false_to_true | Blackboard key `IsClose(microwave)` became true at tick 6. |
| `IsIn(cutlets,microwave)` | 0.880 | blackboard_update.false_to_true | Blackboard key `IsIn(cutlets,microwave)` became true at tick 5. |
| `IsSwitchedOn(computer)` | 0.880 | blackboard_update.false_to_true | Blackboard key `IsSwitchedOn(computer)` became true at tick 10. |
| `IsSwitchedOn(tv)` | 0.880 | blackboard_update.false_to_true | Blackboard key `IsSwitchedOn(tv)` became true at tick 8. |
| `IsLeftHandEmpty(self)` | 0.650 | blackboard_update.false_to_true | Blackboard key `IsLeftHandEmpty(self)` became true at tick 5. |
| `IsLeftHandFull(self)` | 0.650 | blackboard_update.false_to_true | Blackboard key `IsLeftHandFull(self)` became true at tick 3. |
| `IsNear(self,computer)` | 0.650 | blackboard_update.false_to_true | Blackboard key `IsNear(self,computer)` became true at tick 9. |
| `IsLeftHolding(self,cutlets)` | 0.550 | blackboard_update.false_to_true | Blackboard key `IsLeftHolding(self,cutlets)` became true at tick 3. |
| `IsNear(self,cutlets)` | 0.550 | blackboard_update.false_to_true | Blackboard key `IsNear(self,cutlets)` became true at tick 2. |
| `IsNear(self,microwave)` | 0.550 | blackboard_update.false_to_true | Blackboard key `IsNear(self,microwave)` became true at tick 0. |
| `IsNear(self,tv)` | 0.550 | blackboard_update.false_to_true | Blackboard key `IsNear(self,tv)` became true at tick 7. |
| `IsOpen(microwave)` | 0.550 | blackboard_update.false_to_true | Blackboard key `IsOpen(microwave)` became true at tick 1. |

## Inferred Outcome

- **Outcome:** `SUCCESS`
- **Confidence:** 0.900
- **BTRACE reported:** `SUCCESS`

**Evidence:**
- 13 key(s) became true; 10 reverted later.
- Achievement timeline has 32 entries (9 actions, 21 conditions).
- Inferred 7 high-confidence goal candidate(s) from records.
- No mission-relevant terminal failures; achievement evidence present.

## Achievement Timeline

| Tick | Node | Type | Evidence | Confidence | Meaning |
|---:|---|---|---|---:|---|
| 0 | `IsClose(microwave)` | Condition | condition_success | 0.900 | Condition `IsClose(microwave)` success. |
| 0 | `IsLeftHandEmpty(self)` | Condition | condition_success | 0.900 | Condition `IsLeftHandEmpty(self)` success. |
| 0 | `IsNear(self,microwave)` | Condition | condition_success | 0.900 | Condition `IsNear(self,microwave)` success. |
| 0 | `IsRightHandEmpty(self)` | Condition | condition_success | 0.650 | Condition `IsRightHandEmpty(self)` success. |
| 0 | `IsStanding(self)` | Condition | condition_success | 0.650 | Condition `IsStanding(self)` success. |
| 0 | `IsSwitchedOff(computer)` | Condition | condition_success | 0.650 | Condition `IsSwitchedOff(computer)` success. |
| 0 | `IsSwitchedOff(tv)` | Condition | condition_success | 0.650 | Condition `IsSwitchedOff(tv)` success. |
| 0 | `Walk(microwave)` | Action | action_success | 0.700 | Action `Walk(microwave)` success. |
| 1 | `IsOpen(microwave)` | Condition | condition_success | 0.900 | Condition `IsOpen(microwave)` success. |
| 1 | `Open(microwave)` | Action | action_success | 0.700 | Action `Open(microwave)` success. |
| 2 | `IsNear(self,cutlets)` | Condition | condition_success | 0.900 | Condition `IsNear(self,cutlets)` success. |
| 2 | `Walk(cutlets)` | Action | action_success | 0.700 | Action `Walk(cutlets)` success. |
| 3 | `IsLeftHandFull(self)` | Blackboard | blackboard_update | 0.880 | Blackboard `IsLeftHandFull(self)` success. |
| 3 | `IsLeftHolding(self,cutlets)` | Condition | condition_success | 0.900 | Condition `IsLeftHolding(self,cutlets)` success. |
| 4 | `Walk(microwave)` | Action | action_success | 0.700 | Action `Walk(microwave)` success. |
| 5 | `IsIn(cutlets,microwave)` | Blackboard | blackboard_update | 0.880 | Blackboard `IsIn(cutlets,microwave)` success. |
| 6 | `Close(microwave)` | Action | action_success | 0.700 | Action `Close(microwave)` success. |
| 7 | `IsNear(self,tv)` | Condition | condition_success | 0.900 | Condition `IsNear(self,tv)` success. |
| 7 | `Walk(tv)` | Action | action_success | 0.700 | Action `Walk(tv)` success. |
| 8 | `IsSwitchedOn(tv)` | Condition | condition_success | 0.900 | Condition `IsSwitchedOn(tv)` success. |
| 8 | `SwitchOn(tv)` | Action | action_success | 0.700 | Action `SwitchOn(tv)` success. |
| 9 | `IsNear(self,computer)` | Condition | condition_success | 0.900 | Condition `IsNear(self,computer)` success. |
| 9 | `Walk(computer)` | Action | action_success | 0.700 | Action `Walk(computer)` success. |
| 10 | `IsSwitchedOn(computer)` | Condition | condition_success | 0.900 | Condition `IsSwitchedOn(computer)` success. |
| 10 | `SwitchOn(computer)` | Action | action_success | 0.700 | Action `SwitchOn(computer)` success. |
| 499 | `IsClose(microwave)` | Condition | final_goal_confirmation | 0.920 | Condition `IsClose(microwave)` success. |
| 499 | `IsIn(cutlets,microwave)` | Condition | final_goal_confirmation | 0.920 | Condition `IsIn(cutlets,microwave)` success. |
| 499 | `IsLeftHandEmpty(self)` | Condition | final_goal_confirmation | 0.920 | Condition `IsLeftHandEmpty(self)` success. |
| 499 | `IsLeftHandFull(self)` | Condition | final_goal_confirmation | 0.920 | Condition `IsLeftHandFull(self)` success. |
| 499 | `IsNear(self,computer)` | Condition | final_goal_confirmation | 0.920 | Condition `IsNear(self,computer)` success. |
| 499 | `IsSwitchedOn(computer)` | Condition | final_goal_confirmation | 0.920 | Condition `IsSwitchedOn(computer)` success. |
| 499 | `IsSwitchedOn(tv)` | Condition | final_goal_confirmation | 0.920 | Condition `IsSwitchedOn(tv)` success. |

## Unresolved Failures

_No mission-relevant unresolved failures on final tick._

## Evidence Sources Used

- `tick_records` — per-tick node_events, control_flow
- `structure_map` — BT node types and depth
- `blackboard_state` — final tick snapshot
- `blackboard_updates` — false→true transitions
- `blackboard_reads` — when present in records
- `runtime metadata` — optional context only (not required goals)
  - `scenario`: `vh_generic_live`
  - `btml_path`: `/home/myid/mrb19097/Downloads/RE-BT-Espresso-main_fin/RE-BT-Espresso-main/BTPG/test_examples/tree.btml`
  - `runtime_steps_executed`: `500`
  - `generated_at_utc`: `2026-05-20T19:24:25.156842+00:00`

_Semantics source: `generic_bt_records`; mode: `goal_free`._
