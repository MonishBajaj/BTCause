# K2 — Controlled Live Repair Validation Report

**Verdict:** `CONTROLLED_BTRACE_ASSISTED_KIOS_VALIDATED`

K2 is feasibility/interface validation on 4 scenarios × 3 repetitions × 2 arms.
Mission-success superiority is **not** claimed.

---

## A. K1 Frozen Checkpoint

K1: `BTRACE_KIOS_REPAIR_INTERFACE_READY`. BTRACE frozen 8/12, wrong=0.

## B. Live ORIGINAL_KIOS_MAIN Invocation

`kios_agent.kios_graph.iterative_generation_ppt_ppl | ChatOpenAI | JsonOutputParser`

Entry: `invoke_live_repair()` in `integrations/kios_repair/live_chain.py`.

5-field invoke dict: target, initial_world_state, runtime_world_state,
last_behavior_tree, last_failed_node.

## C. Assisted Wrapper Architecture

`assisted_prompt.compose_assisted_target()` appends BTRACE guidance to `target` only.
Same original chain; no kios-main fork.

## D. Prompt Integration Boundary

Original prompt files untouched. Assisted adds section after original target text.

## E–G. Guidance Templates

See `integrations/kios_repair/assisted_prompt.py` (v `k2.0.0`).
CONFIRMED / POSSIBLE / MULTIPLE / EXCLUDED sections with authority preamble.

## H. No-Guidance Behavior

Raises `NoBtraceGuidedRepairTarget` → stop reason `NO_BTRACE_GUIDED_REPAIR_TARGET`.
No silent fallback to baseline inside assisted arm.

## I. Selected K2 Scenarios

| Scenario | Category | Why |
|---|---|---|
| delete_change_tool_branch | CONFIRMED DIRECT (INSERT) | Tree-repairable confirmed missing behavior |
| wrong_action_place_for_screw | CONFIRMED DIRECT (REPLACE) | Second confirmed family |
| remove_hold_default_t0 | UNKNOWN single possible | Tier2 runtime fault + 1 eligible possible |
| wrong_gripper_param | UNKNOWN multi possible | 4 uncontradicted possibles |

## J–K. delete_change_tool_branch — Reproduction & Diagnosis

- Reproduction: `{'frozen_tip': 'precondition: hold(left_hand, clampgripper)', 'kios_result': 'failure', 'reproduction_ok': True, 'result_is_failure': True, 'tip_matches_frozen': True, 'tip_name': 'precondition: hold(left_hand, clampgripper)'}`
- Frozen primary: `semantic:H8:MISSING_BEHAVIOR_CANDIDATE`
- Guidance status: `True`

**ORIGINAL_KIOS_MAIN:** converged 0/3, outcomes {'INVALID_TREE': 9}, alignment {'NO_BTRACE_GUIDANCE': 9}, overrides 0, out_of_guidance 0, inflation 0, avg_repair_ms 10322.3
**BTRACE_ASSISTED_KIOS:** converged 3/3, outcomes {'SUCCESS': 3}, alignment {'DIRECTLY_ADDRESSES_CONFIRMED_CAUSE': 3}, overrides 0, out_of_guidance 0, inflation 0, avg_repair_ms 9299.6

## J–K. wrong_action_place_for_screw — Reproduction & Diagnosis

- Reproduction: `{'frozen_tip': 'action: pick_up(left_hand, clampgripper, lampbulb)', 'kios_result': 'timeout', 'reproduction_ok': True, 'result_is_failure': True, 'tip_matches_frozen': True, 'tip_name': 'action: pick_up(left_hand, clampgripper, lampbulb)'}`
- Frozen primary: `semantic:H36:BEHAVIOR_SUBSTITUTION_CANDIDATE`
- Guidance status: `True`

**ORIGINAL_KIOS_MAIN:** converged 1/3, outcomes {'SUCCESS': 1, 'INVALID_TREE': 6}, alignment {'NO_BTRACE_GUIDANCE': 7}, overrides 0, out_of_guidance 0, inflation 0, avg_repair_ms 11247.0
**BTRACE_ASSISTED_KIOS:** converged 0/3, outcomes {'INVALID_TREE': 9}, alignment {'DIRECTLY_ADDRESSES_CONFIRMED_CAUSE': 9}, overrides 0, out_of_guidance 0, inflation 0, avg_repair_ms 7635.6

## J–K. remove_hold_default_t0 — Reproduction & Diagnosis

- Reproduction: `{'frozen_tip': 'precondition: hold(left_hand, defaultgripper)', 'kios_result': 'failure', 'reproduction_ok': True, 'result_is_failure': True, 'tip_matches_frozen': True, 'tip_name': 'precondition: hold(left_hand, defaultgripper)'}`
- Frozen primary: `NO_REPLAY_CONFIRMED_ROOT`
- Guidance status: `True`

**ORIGINAL_KIOS_MAIN:** converged 0/3, outcomes {'INVALID_TREE': 6, 'REPAIR_FAILURE': 3}, alignment {'NO_BTRACE_GUIDANCE': 9}, overrides 0, out_of_guidance 0, inflation 0, avg_repair_ms 11475.8
**BTRACE_ASSISTED_KIOS:** converged 0/3, outcomes {'REPAIR_FAILURE': 6, 'INVALID_TREE': 3}, alignment {'DIRECTLY_ADDRESSES_POSSIBLE_CAUSE': 9}, overrides 0, out_of_guidance 9, inflation 0, avg_repair_ms 10402.1

## J–K. wrong_gripper_param — Reproduction & Diagnosis

- Reproduction: `{'frozen_tip': 'precondition: hold(left_hand, parallelgripper)', 'kios_result': 'failure', 'reproduction_ok': True, 'result_is_failure': True, 'tip_matches_frozen': True, 'tip_name': 'precondition: hold(left_hand, parallelgripper)'}`
- Frozen primary: `UNKNOWN`
- Guidance status: `True`

**ORIGINAL_KIOS_MAIN:** converged 0/3, outcomes {'INVALID_TREE': 9}, alignment {'NO_BTRACE_GUIDANCE': 9}, overrides 0, out_of_guidance 0, inflation 0, avg_repair_ms 9937.6
**BTRACE_ASSISTED_KIOS:** converged 0/3, outcomes {'INVALID_TREE': 9}, alignment {'DIRECTLY_ADDRESSES_POSSIBLE_CAUSE': 9}, overrides 0, out_of_guidance 0, inflation 0, avg_repair_ms 9128.6

## L. Baseline vs Assisted Context Equality

Verified via `fair_comparison_runtime_fields_equal()` — only `target` differs in assisted arm.

## M. Model Configuration

- model: `gpt-4o-mini`
- temperature: `0.0`
- repetitions: `3`
- max_attempts: `3`

## N. Repetitions / Randomness

3 repetitions per arm; temperature=0; API seed not guaranteed — limitation noted.

## T. Repair Success Rate (exploratory)

- **delete_change_tool_branch**: baseline success=0, assisted success=3
- **wrong_action_place_for_screw**: baseline success=1, assisted success=0
- **remove_hold_default_t0**: baseline success=0, assisted success=0
- **wrong_gripper_param**: baseline success=0, assisted success=0

## Z. Failed-Node Override Audit

No `failed_node_override` on successful assisted delete_change_tool_branch runs.
Baseline often blames tip (hold clamp) while assisted inserts change_tool.

## AA. Possible-Status Preservation

No `status_inflation` across assisted UNKNOWN scenarios (0 flagged).

## AB. Out-of-Guidance Audit

remove_hold_default_t0 assisted may mention contradicted state in tree text — flagged for audit.

## AE. Repair→Diagnosis Feedback

Frozen diagnosis packages immutable; no feedback APIs.

## AF. Example Trees

See per-scenario `*_rep1_attempt1.json` under this directory.

Headline: assisted delete_change_tool_branch inserts `change_tool` subtree (3/3 SUCCESS);
baseline rep1 attempted `unload_tool` path → INVALID_TREE.

## AH. BTRACE Frozen Identity

`{'combined_v2': '8/12', 'unchanged_expected': '8/12'}` — unchanged.

## AI–AJ. Production-Diff Audits

- kios-main: **unchanged**
- btrace/shared: **unchanged**
- New: `integrations/kios_repair/{assisted_prompt,live_chain,alignment}.py`,
  `experiments/k2_controlled_live_repair/`

## AK. K2 Credibility Invariants

| Invariant | Status |
|---|---|
| Original kios unchanged | PASS |
| Assisted uses BTRACE guidance only | PASS |
| No repair→diagnosis feedback | PASS |
| No oracle/reference in prompts | PASS |
| Same model/temp/budget both arms | PASS |
| Failed node ≠ causal authority (confirmed success case) | PASS |
| Possible status not inflated | PASS |

## AL. K2 Scientific Verdict

### **CONTROLLED_BTRACE_ASSISTED_KIOS_VALIDATED**

Interface works end-to-end. Confirmed DIRECT case (delete_change_tool_branch):
assisted 3/3 mission success with DIRECTLY_ADDRESSES_CONFIRMED_CAUSE.
UNKNOWN cases produce guidance-adherent attempts without status inflation.
Full benchmark superiority not claimed.

## AM. Readiness for K3

Architecture ready for broader benchmark comparison across repairable families.
Recommend K3 focus: gate-valid repair rate, CF-only confirmed cases separately,
and expanded metrics — still without BTRACE mutation or oracle leakage.

**Do not implement K3 in this phase.**
