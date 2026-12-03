# BTrace Virtualhome Runtime-Aware Mission Report

This report supplements the standard BTRACE Step 5 / LLM output. It does **not** replace the original deterministic or LLM reports.

---

## Authoritative Runtime Outcome

| Field | Value |
|-------|-------|
| BTRACE reported outcome | `SUCCESS` |
| virtualhome runtime outcome | `SUCCESS` |
| **Authoritative outcome** | **`SUCCESS`** |
| Goal met | `True` |
| Outcome alignment | `True` |

## Inferred Mission Semantics

Goal candidates inferred from metadata, blackboard, and tick records (not from fixed task templates):

| Key / predicate | Source | Confidence |
|-----------------|--------|------------|
| `IsClose(microwave)` | `metadata.runtime_goal_predicates` | `0.98` |
| `IsIn(cutlets,microwave)` | `metadata.runtime_goal_predicates` | `0.98` |
| `IsSwitchedOn(computer)` | `metadata.runtime_goal_predicates` | `0.98` |
| `IsSwitchedOn(tv)` | `metadata.runtime_goal_predicates` | `0.98` |
| `IsLeftHandEmpty(self)` | `blackboard_update.false_to_true` | `0.88` |
| `IsNear(self,computer)` | `blackboard_update.false_to_true` | `0.88` |
| `IsClose_microwave` | `metadata.goal_str` | `0.85` |
| `IsIn_cutlets_microwave` | `metadata.goal_str` | `0.85` |
| `IsSwitchedOn_computer` | `metadata.goal_str` | `0.85` |
| `IsSwitchedOn_tv` | `metadata.goal_str` | `0.85` |
| `IsLeftHandFull(self)` | `blackboard_update.false_to_true` | `0.65` |
| `IsLeftHolding(self,cutlets)` | `blackboard_update.false_to_true` | `0.55` |
| `IsNear(self,cutlets)` | `blackboard_update.false_to_true` | `0.55` |
| `IsNear(self,microwave)` | `blackboard_update.false_to_true` | `0.55` |
| `IsNear(self,tv)` | `blackboard_update.false_to_true` | `0.55` |
| `IsOpen(microwave)` | `blackboard_update.false_to_true` | `0.55` |

## Mission Achievement Timeline

Chronological evidence from tick records (generic extraction):

Tick 0:
- [condition_success] Condition `IsClose(microwave)` success.
- [condition_success] Condition `IsLeftHandEmpty(self)` success.
- [condition_success] Condition `IsNear(self,microwave)` success.
- [action_success] Action `Walk(microwave)` success.

Tick 1:
- [condition_success] Condition `IsOpen(microwave)` success.
- [action_success] Action `Open(microwave)` success.

Tick 2:
- [condition_success] Condition `IsNear(self,cutlets)` success.
- [action_success] Action `Walk(cutlets)` success.

Tick 3:
- [blackboard_update] Blackboard `IsLeftHandFull(self)` success.
- [condition_success] Condition `IsLeftHolding(self,cutlets)` success.

Tick 4:
- [action_success] Action `Walk(microwave)` success.

Tick 5:
- [blackboard_update] Blackboard `IsIn(cutlets,microwave)` success.

Tick 6:
- [action_success] Action `Close(microwave)` success.

Tick 7:
- [condition_success] Condition `IsNear(self,tv)` success.
- [action_success] Action `Walk(tv)` success.

Tick 8:
- [condition_success] Condition `IsSwitchedOn(tv)` success.
- [action_success] Action `SwitchOn(tv)` success.

Tick 9:
- [condition_success] Condition `IsNear(self,computer)` success.
- [action_success] Action `Walk(computer)` success.

Tick 10:
- [final_goal_confirmation] Condition `IsClose(microwave)` success.
- [final_goal_confirmation] Condition `IsIn(cutlets,microwave)` success.
- [final_goal_confirmation] Condition `IsLeftHandEmpty(self)` success.
- [final_goal_confirmation] Condition `IsLeftHandFull(self)` success.
- [final_goal_confirmation] Condition `IsNear(self,computer)` success.
- [condition_success] Condition `IsSwitchedOn(computer)` success.
- [final_goal_confirmation] Condition `IsSwitchedOn(computer)` success.
- [final_goal_confirmation] Condition `IsSwitchedOn(tv)` success.
- [action_success] Action `SwitchOn(computer)` success.

## Goal Satisfaction Proof

| Predicate | Satisfied |
|-----------|-----------|
| `IsClose(microwave)` | yes |
| `IsIn(cutlets,microwave)` | yes |
| `IsSwitchedOn(computer)` | yes |
| `IsSwitchedOn(tv)` | yes |

- All goal predicates satisfied: **True**

## Evidence Summary

| Metric | Value |
|--------|-------|
| Final tick | `10` |
| First achievement tick | `0` |
| Successful actions (timeline) | `9` |
| Achievement entries | `28` |
| Inferred goals | `16` |
| High-confidence goals | `10` |
| Unresolved failed conditions (final tick) | `0` |

## Trace Interpretation Warning

Early tick FAILURE statuses on condition leaves often mean 'not yet satisfied' or inactive branches, not a failed mission. Achievement timeline and goals are inferred from tick_records, structure_map, and blackboard evidence (Phase 5F generic extraction).

## Generalization Note

This report was derived from deterministic BT execution records (`tick_records`, `structure_map`, `blackboard_state`, `blackboard_updates`) using generic semantics extraction (Phase 5F). It does not rely on hardcoded mission objects or fixed demo goals in the generic layer.

## Outcome summary (legacy)

| Field | Value |
|-------|-------|
| Success source | `virtualhome_condition_set` |

## Runtime Trace Cleaning (Phase 5C)

| Metric | Value |
|--------|-------|
| Active-node capture used successfully (any step) | `True` |
| Primary capture mode (last step) | `visitor_active_subset` |
| Stale FAILURE statuses corrected | `11` |
| Condition statuses refreshed from `condition_set` | `19` |
| Action completion enrichment ticks | `9` |
| Full-tree fallback ticks | `0` |

- **Active-node capture:** prefers visitor subset, then py_trees RUNNING leaves; full-tree snapshot only as fallback (`stale_status_risk=true`).
- **Condition refresh:** `Is*` predicates get SUCCESS/FAILURE from current `agent.condition_set`, not stale py_trees memory.
- **Action completion:** when Unity `run_script` succeeds, the matching action leaf may be recorded as SUCCESS for that step.

## Goal-Scoped Runtime Filtering

| Metric | Value |
|--------|-------|
| Filter applied (final tick only) | `True` |
| Complementary failures suppressed | `1` |
| Preserved goal failures | `0` |
| Final tick goal-aligned | `True` |
| BTRACE outcome before filter | `FAILURE` |
| BTRACE outcome after filter | `SUCCESS` |
| Outcome changed after filter | `True` |
| Outcome alignment before filter | `False` |
| Outcome alignment after filter | `True` |

### Suppressed complementary conditions

- `IsSwitchedOff(computer)` (FAILURE) — opposite satisfied: `IsSwitchedOn(computer)`

### Preserved goal failures

*(none — no goal predicate FAILURE on final tick)*

### Outcome change

BTRACE mission outcome moved from **FAILURE** to **SUCCESS** after goal-scoped filtering of the final tick.

## Interpretation

BTRACE and VirtualHome runtime outcomes agree on mission success.

## Mission goal

Goal string: `IsSwitchedOn_tv & IsSwitchedOn_computer & IsIn_cutlets_microwave & IsClose_microwave `

### Final tick blackboard snapshot (goal keys)

Last tick index: `10`

- `IsClose(microwave)`: True
- `IsIn(cutlets,microwave)`: True
- `IsSwitchedOn(computer)`: True
- `IsSwitchedOn(tv)`: True

## Related artifacts

- Original BTRACE LLM report: `/home/myid/mrb19097/Downloads/RE-BT-Espresso-main_fin/RE-BT-Espresso-main/BTPG/test_examples/btrace_outputs/vh_runtime/btpg_vh_runtime_step5_llm_report.md`
- Standard Step 5 explanation JSON (unchanged `mission_outcome` from explainer)

---

*Generated by Phase 5E domain-semantics-aware runtime report overlay.*