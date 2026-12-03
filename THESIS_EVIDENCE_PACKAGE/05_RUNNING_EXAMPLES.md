# 05 — Running examples

No single scenario supports the full narrative "upstream diagnosis, typed repair, fault removed, and physics." Use two symbolic scenarios, and point physics at a third.

## Recommendation

| role | scenario | why |
| --- | --- | --- |
| Diagnosis running example | **DP009** | Smallest strict-CORRECT case in pull 05 K2 where the failed node is not the oracle subject. Eight hypotheses. Selection trace fully extracted in pull 06. |
| Repair case study | **DP018** | Flags-off D1 applies `REMOVE_NODE`, remedy match `exact`, label `VALIDATED_ON_DIAGNOSED_CAUSE`. This is the subject drawn in `hero_figure.tex`. |
| Sidestep counterexample | **ST017–ST020** (flags-off) and **DP009 under z345** | Goal can be reached without V3 addressing the fault. |
| Physics illustration | **DP001** TL-B stills | A copied execution overlay exists. DP009 was not in the 17-scenario TL-B slice. |

DM016 is strict CORRECT but is a weaker introduction example: pull 05 lists validation `EXECUTABLE_REPLAY_RESOLVED_UNKNOWN`, and flags-off repair has no applicable edit. SM001 is strict CORRECT and becomes an exact z345 repair, but the failed precondition is the same node family as the fault, so it does not show an upstream root as clearly as DP009.

## The hero figure and REMOVE_NODE

`hero_figure.tex` draws:

1. Failure of `precondition: hold(left_hand, parallelgripper)`.
2. BTCause confirms the precondition node should not be present and suggests `REMOVE_NODE`.
3. KIOS repair removes it.
4. Re-execution succeeds. An alternative `State(hold(...))=FALSE` is marked ruled out.

That drawing is a **schematic**. The scenario that matches the predicate and the flags-off repair record is DP018, not DP009.

| check | DP018 flags-off D1 | source |
| --- | --- | --- |
| family / type | DEPENDENCY / `blocking_prerequisite` | `SCENARIOS.csv` |
| base tree | `CHAIR_R02` | same |
| oracle subject | `precondition: hold(left_hand, parallelgripper)` | `DP018_oracle.json` |
| strict bucket | CORRECT | `SCENARIOS.csv` |
| edit | `REMOVE_NODE` | `edit_kind` column |
| remedy match | `exact` | same |
| goal / V3 | true / true | `D1_goal`, `D1_v3` |
| label | `VALIDATED_ON_DIAGNOSED_CAUSE` | `D1_label` |

Oracle note, verbatim: "parallelgripper is never grasped by any behaviour, so the guard can never pass."

z345 also records DP018 as applicable, goal reached, V3 addressed, `remedy_match` `exact`. The edit kind column is not in `ARM_D1.json`. The kind `REMOVE_NODE` is attested on the flags-off sheet. Do not claim a second independent kind for z345 without opening the per-scenario attempt record. `[GAP: z345 per-attempt edit kind for DP018 was not opened in this package.]`

DP009 does **not** support the REMOVE_NODE success story. Flags-off: `edit_kind` empty, blocking reason `kind_has_no_applier`, label `ESCALATE`. z345: an edit exists, the goal is reached, V3 is false, `remedy_match` is `differs`. That z345 outcome is a sidestep.

## DP009 — diagnosis example

Copies: `DATA_EXPORTS/running_example/DP009_*`. Corpus files are inside combined hash `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21`. Step-16 file hash is recorded in `COPY_MANIFEST.csv`. Pull 06 transcribed that step-16 file as sha256 `b60bcd0043053ab15f51ad6c65c184a1d04301740bda8bc1e756548f82be8762`.

| field | value | source |
| --- | --- | --- |
| ID | DP009 | oracle |
| report family | DEPENDENCY | oracle |
| fault type / subtype | `missing_prerequisite_subtree` / `delete_prerequisite_subtree_change_tool` | oracle |
| base tree | `GEAR_R05` (gear insert of gear3 onto shaft3) | oracle |
| planted subject | `selector: change_tool(left_hand, clampgripper, outwardgripper)` | oracle |
| planted variable | `Present(selector: change_tool(left_hand, clampgripper, outwardgripper))=false` | oracle |
| note | "the whole change_tool prerequisite branch is missing from the mission sequence" | oracle, verbatim |
| strict verdict | CORRECT | baselines / `SCENARIOS.csv` |
| failed node | `precondition: hold(left_hand, outwardgripper)` | pull 05 K2 |
| primary | `semantic:H1:MISSING_BEHAVIOR_CANDIDATE` | pull 06 |
| hypotheses | 8 | pull 05 |
| AC1∧AC2 causes | 3: H1 missing behavior, H7 state requirement, H8 wrong initial state | pull 06 |
| gap type named in the pull | `UNSATISFIED_REQUIREMENT` | pull 05 K2 |
| validation method | `MULTI_STEP_CONTRACT_SIMULATION` | pull 05 |

Faulted outline transcribed in pull 05 (the change-tool selector is absent):

```
selector: insert(left_hand, outwardgripper, gear3, shaft3)
  target: is_inserted_to(gear3, shaft3)
  sequence: insert(...)
    selector: pick_up(left_hand, outwardgripper, gear3)
      target: hold(outwardgripper, gear3)
      sequence: pick_up(...)
        precondition: is_empty(outwardgripper)
        precondition: hold(left_hand, outwardgripper)    <- failed node
        action: pick_up(left_hand, outwardgripper, gear3)
    action: insert(left_hand, outwardgripper, gear3, shaft3)
```

Clean tree: the deleted subtree is the change-tool selector named by the oracle. The clean SVG `FIGURE_ASSETS/base_trees/GEAR_R05.svg` is the base tree, which is the clean structure for this scenario's `base_tree_id`. Confirm any node you redraw against `DP009_clean_tree.json` rather than against the SVG alone if the SVG generator drops labels.

Selection, from pull 06 (transcribed from step 16):

- H1 is a root candidate: eligible, no eligible ancestor, replay `CONFIRMS_SYMBOLIC_CAUSE`, position `UPSTREAM`. It becomes the unique primary. Validation class on the primary decision: `EXECUTABLE_REPLAY_CONFIRMED`.
- H7 passes AC1, AC2, and AC3 and is an actual cause, but it has ancestor H1, so it is `non_root` / `intermediate`.
- H8 also passes AC1–AC3 and has no eligible ancestor, so it is a root candidate, then `q1_deferred_to_missing_behavior_root` because a missing-behavior root for `change_tool` already exists. It remains an alternative, not the primary.

Initial world and contracts: use `DP009_world_initial.json` and `step8_semantics.json` under the diagnosis directory. `[GAP: this package does not inline the predicate list or the contract preconditions; copy them from those two JSON files when the prose needs a literal set.]`

Repair: do not say DP009 was repaired under flags-off. Under z345, say the mission succeeded and V3 classified the edit as not addressing the fault.

## DP018 — repair case study

Copies: `DATA_EXPORTS/running_example/DP018_*`.

| field | value |
| --- | --- |
| family | DEPENDENCY |
| type | `blocking_prerequisite` / `insert_blocking_precondition` |
| base | `CHAIR_R02` |
| task context from pull 01 | screw chairleg1 into chairseatthread1 with defaultgripper (the base-tree summary). The inserted guard is about parallelgripper. |
| oracle | the precondition node `hold(left_hand, parallelgripper)` |
| diagnosis | strict CORRECT |
| flags-off repair | `REMOVE_NODE`, exact match, goal and V3 true |

Pull 05 K3 also records, for a repair field it extracted: `repair_applied` true, `remedy_kind` `REMOVE_NODE`, mission outcome success, `remedy_matched_ground_truth` `exact_match`. That agrees with the flags-off CSV. The pull's configuration sentence for Part K is the diagnosis run; the remedy fields are repair outputs. Cite `SCENARIOS.csv` when the claim is flags-off D1.

Whether the removed node is exactly the inserted guard, and whether any other node changed, must be shown from `DP018_tree_diff` / the repaired tree artifact rather than from the hero drawing. `[GAP: the applied repaired-tree JSON path for flags-off DP018 was not copied. The CSV records the kind and the exact match to `ground_truth_remedy.json`.]`

Fault addressed: V3 true and remedy match exact, so this case is fault-addressed under the flags-off definition. It is not a sidestep.

Physics: DP018 is not in the TL-B 17-scenario table in `PHYSICS_RESULTS_TL_B.md`. Do not claim a physics replay of DP018.

## What not to collapse

- DP001 is a lamp missing-behavior case (`LAMP_R00`, oracle `action: change_tool(left_hand, defaultgripper, clampgripper)`, strict CORRECT). Flags-off: no applier. z345: goal and V3 true, remedy match `differs` (addressed, but not an exact structural match). TL-B uses DP001 as the lamp dependency scenario and classifies the deterministic deployed tree as `new_repair` with 10/10 physics success (`PHYSICS_RESULTS_TL_B.md` coverage table). That physics success is not the flags-off result.
- Action-naming ST017 can show `REMOVE_NODE` on some arms and `UNWRAP_INVERTER` failures on others (pull 03). Flags-off ST017 is `WRAP_INVERTER` and a sidestep. These are three statements about three configurations.
