# TL-B: BTCause repairs on the frozen task-level simulator

Simulator `tl-frozen-v2` (`289c6be`), unchanged: `git diff tl-frozen-v2 -- sim_tl` is empty. Protocol: `docs/TL_B_PROTOCOL.md`, committed before any run. Run log: [`TLB_LOG.md`](../../btrace_outputs/physics/tlb/TLB_LOG.md). Everything in this report is read from [`MASTER_RESULTS.csv`](../../btrace_outputs/physics/tlb/analysis/MASTER_RESULTS.csv) ([`.xlsx`](../../btrace_outputs/physics/tlb/analysis/MASTER_RESULTS.xlsx)) and the validation records it cites.

## 1. Summary

* **Scenarios.** 17, one per fault family × product line: Gear 6, Lamp 5, Chair 6. RUNTIME × LAMP is `not_covered`: every LAMP runtime scenario in the corpus had all three arms' repairs rejected (§2).
* **Open-loop replay (S3).** 790 rollouts, seeds 0–9: clean 140/140, faulted 0/170, and repaired 480/480 (48 deployed arm-legs). All are valid. Every clean trace hash equals its a3_v5 gate twin.
* **Closed loop (S3L).** 238 loops (deterministic 34; LLM and hybrid 102 each, as 17 scenarios × 2 policies × 3 repeats). They used 528 rounds and 264 new physics rollouts; evaluation reused 1940 S3 rows, which are identical by determinism. 199 gpt-4o calls used 1,461,366 tokens.
* **Media.** Videos, event snapshots, execution overlays and contact sheets for every scenario leg (S4), and per-round videos, loop videos and loop strips for every loop (S3L.3).

**v1.1 analysis additions** (2026-10-23). These change no run:

1. Every replay table is split into deployed trees identical to the clean tree and new repairs. The new repairs are also reported on their own (§2.4).
2. The rounds-to-success distribution is given with the policy-divergence count that explains the A-vs-B null result (§2.6).
3. Loop outcomes are separated into failure categories in every loop table (§2.5).

**Headline results, all measured with no target set:**

1. **Every fault manifests in physics.** Each failed 0/10, against 10/10 clean, and at the same failing node as the symbolic run (17/17).
2. **Every repair BTCause deployed symbolically works in physics**, 480/480 runs, but most do so trivially:
   * **36 of the 48 deployed trees are identical to the clean tree** (360/360). For these the result measures the clean tree in the planted world.
   * **The 12 new repairs succeed 120/120** (Fisher p = 2.2e-71 against faulted, 1 against clean). Only 4 of them differ from the clean tree in structure; the other 8 differ in node names only (§2.4).
3. **With the simulator in the loop**, the modes end as follows:
   * hybrid 51/51 (policy A) and 51/51 (B), failures: none;
   * pure LLM 46/51 and 48/51, failures: 6 llm_parse_error, 2 physics_failure;
   * deterministic 15/17 under both policies, failures: 4 declined.
4. **BTCause diagnoses the physics evidence exactly as it diagnoses the symbolic evidence:** 17/17 scenarios (S3L.1).
5. **The simulator and BTCause's symbolic validation decide alike on 245/251 repaired rounds that ran.** The 6 exceptions are one case (IS003, LLM mode), explained in §4.
6. **Policy A vs B shows no difference because the policies almost never act differently.** Their input can differ only after a round that ran in physics and failed, and only 13 of 238 loops ever sent BTCause different input: det 0/34, LLM 9/102, hybrid 4/102 (§2.6).

## 2. Coverage and key tables

### 2.1 Coverage (line × family)

| family | line | scenario | valid | clean_success | fault_manifests | repaired_det | repaired_det_class | repaired_oneshot | repaired_oneshot_class | repaired_la | repaired_la_class |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| STRUCTURAL | GEAR | ST001 | 50/50 | 10/10 | y | 10/10 | identical_to_clean | 10/10 | identical_to_clean | 10/10 | identical_to_clean |
| STRUCTURAL | LAMP | ST003 | 50/50 | 10/10 | y | 10/10 | identical_to_clean | 10/10 | identical_to_clean | 10/10 | identical_to_clean |
| STRUCTURAL | CHAIR | ST002 | 50/50 | 10/10 | y | 10/10 | identical_to_clean | 10/10 | identical_to_clean | 10/10 | identical_to_clean |
| DEPENDENCY | GEAR | DP017 | 50/50 | 10/10 | y | 10/10 | identical_to_clean | 10/10 | identical_to_clean | 10/10 | identical_to_clean |
| DEPENDENCY | LAMP | DP001 | 50/50 | 10/10 | y | 10/10 | new_repair | 10/10 | identical_to_clean | 10/10 | identical_to_clean |
| DEPENDENCY | CHAIR | DP005 | 50/50 | 10/10 | y | 10/10 | new_repair | 10/10 | identical_to_clean | 10/10 | identical_to_clean |
| SEMANTIC | GEAR | SM002 | 40/40 | 10/10 | y | 10/10 | identical_to_clean | not_attempted | not_attempted | 10/10 | identical_to_clean |
| SEMANTIC | LAMP | SM001 | 50/50 | 10/10 | y | 10/10 | identical_to_clean | 10/10 | identical_to_clean | 10/10 | identical_to_clean |
| SEMANTIC | CHAIR | SM003 | 50/50 | 10/10 | y | 10/10 | identical_to_clean | 10/10 | identical_to_clean | 10/10 | identical_to_clean |
| RUNTIME | GEAR | RT017 | 40/40 | 10/10 | y | not_attempted | not_attempted | 10/10 | new_repair | 10/10 | new_repair |
| RUNTIME | LAMP | not_covered | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| RUNTIME | CHAIR | RT019 | 40/40 | 10/10 | y | not_attempted | not_attempted | 10/10 | identical_to_clean | 10/10 | identical_to_clean |
| INITIAL_STATE | GEAR | IS001 | 50/50 | 10/10 | y | 10/10 | identical_to_clean | 10/10 | new_repair | 10/10 | new_repair |
| INITIAL_STATE | LAMP | IS005 | 50/50 | 10/10 | y | 10/10 | identical_to_clean | 10/10 | identical_to_clean | 10/10 | identical_to_clean |
| INITIAL_STATE | CHAIR | IS003 | 50/50 | 10/10 | y | 10/10 | identical_to_clean | 10/10 | identical_to_clean | 10/10 | identical_to_clean |
| DECORATOR_MEMORY | GEAR | DM006 | 50/50 | 10/10 | y | 10/10 | new_repair | 10/10 | new_repair | 10/10 | new_repair |
| DECORATOR_MEMORY | LAMP | DM010 | 50/50 | 10/10 | y | 10/10 | new_repair | 10/10 | new_repair | 10/10 | new_repair |
| DECORATOR_MEMORY | CHAIR | DM002 | 50/50 | 10/10 | y | 10/10 | identical_to_clean | 10/10 | identical_to_clean | 10/10 | identical_to_clean |

Successes / valid runs, seeds 0–9.

* `identical_to_clean`: the deployed tree is the clean tree.
* `new_repair`: the deployed tree differs from the clean tree.
* `not_attempted`: the arm had no deployed repair (REPAIRED_LEG.md). This applies to SM002 oneshot, RT017 det and RT019 det, all REJECTED symbolically.

RUNTIME × LAMP is `not_covered`: RT003, RT007, RT011 and RT015 had every arm rejected.

### 2.2 Fault manifestation (faulted vs clean)

| scenario | line | family | fault_type | clean | faulted | fisher_p | physics_failure_class | physics_failing_node | same_failing_node_as_symbolic |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DM006 | GEAR | DECORATOR_MEMORY | inverter_removed | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(defaultgripper, shaft3) | y |
| DP017 | GEAR | DEPENDENCY | blocking_prerequisite | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, inwardgripper) | y |
| IS001 | GEAR | INITIAL_STATE | wrong_initial_hold | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, outwardgripper) | y |
| RT017 | GEAR | RUNTIME | running_stall | 10/10 | 0/10 | 1.083e-05 | running_to_horizon | action: pick_up(left_hand, clampgripper, shaft1) | y |
| SM002 | GEAR | SEMANTIC | parameter_grounding | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, parallelgripper) | y |
| ST001 | GEAR | STRUCTURAL | ordering | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, clampgripper) | y |
| DM010 | LAMP | DECORATOR_MEMORY | inverter_removed | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(outwardgripper, lampshade) | y |
| DP001 | LAMP | DEPENDENCY | missing_behavior | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, clampgripper) | y |
| IS005 | LAMP | INITIAL_STATE | wrong_initial_hold | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, defaultgripper) | y |
| SM001 | LAMP | SEMANTIC | parameter_grounding | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, clampgripper) | y |
| ST003 | LAMP | STRUCTURAL | ordering | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, clampgripper) | y |
| DM002 | CHAIR | DECORATOR_MEMORY | inverter_inserted | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, defaultgripper) | y |
| DP005 | CHAIR | DEPENDENCY | missing_behavior | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, inwardgripper) | y |
| IS003 | CHAIR | INITIAL_STATE | wrong_initial_hold | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, clampgripper) | y |
| RT019 | CHAIR | RUNTIME | running_stall | 10/10 | 0/10 | 1.083e-05 | running_to_horizon | action: change_tool(left_hand, defaultgripper, inwardgripper) | y |
| SM003 | CHAIR | SEMANTIC | parameter_grounding | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, inwardgripper) | y |
| ST002 | CHAIR | STRUCTURAL | ordering | 10/10 | 0/10 | 1.083e-05 | condition_failure | precondition: hold(left_hand, inwardgripper) | y |

### 2.3 Open-loop repair effect: identical-to-clean vs new repairs (pooled over lines)

| arm | repair_class | legs | successes | valid | faulted_successes | faulted_valid | p_vs_faulted | clean_successes | clean_valid | p_vs_clean |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| det | all | 15 | 150 | 150 | 0 | 150 | 2.133e-89 | 150 | 150 | 1 |
| det | identical_to_clean | 11 | 110 | 110 | 0 | 110 | 2.209e-65 | 110 | 110 | 1 |
| det | new_repair | 4 | 40 | 40 | 0 | 40 | 1.86e-23 | 40 | 40 | 1 |
| oneshot | all | 16 | 160 | 160 | 0 | 160 | 2.101e-95 | 160 | 160 | 1 |
| oneshot | identical_to_clean | 12 | 120 | 120 | 0 | 120 | 2.2e-71 | 120 | 120 | 1 |
| oneshot | new_repair | 4 | 40 | 40 | 0 | 40 | 1.86e-23 | 40 | 40 | 1 |
| la | all | 17 | 170 | 170 | 0 | 170 | 2.065e-101 | 170 | 170 | 1 |
| la | identical_to_clean | 13 | 130 | 130 | 0 | 130 | 2.184e-77 | 130 | 130 | 1 |
| la | new_repair | 4 | 40 | 40 | 0 | 40 | 1.86e-23 | 40 | 40 | 1 |
| all | all | 48 | 480 | 480 | 0 | 480 | 7.972e-288 | 480 | 480 | 1 |
| all | identical_to_clean | 36 | 360 | 360 | 0 | 360 | 1.22e-215 | 360 | 360 | 1 |
| all | new_repair | 12 | 120 | 120 | 0 | 120 | 2.2e-71 | 120 | 120 | 1 |

Each reference (faulted, clean) is pooled over the same legs, so the comparison stays paired. By line: [`T4b_repair_effect_pooled`](../../btrace_outputs/physics/tlb/analysis/T4b_repair_effect_pooled.md). Per scenario and arm: [`T4_repair_effect`](../../btrace_outputs/physics/tlb/analysis/T4_repair_effect.md).

### 2.4 The 12 new repairs, reported separately

| scenario | line | family | arm | remedy | difference_from_clean | symbolic_outcome | repaired | p_vs_faulted | p_vs_clean | agrees_with_symbolic |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DP001 | LAMP | DEPENDENCY | det | INSERT_BEHAVIOR | structure (+6 -1 ~0 moved 0) | VALIDATED (symbolic faulted replay goal=True, V3 addressed=True) | 10/10 | 1.083e-05 | 1 | y |
| DP005 | CHAIR | DEPENDENCY | det | INSERT_BEHAVIOR | structure (+6 -1 ~0 moved 0) | VALIDATED (symbolic faulted replay goal=True, V3 addressed=True) | 10/10 | 1.083e-05 | 1 | y |
| RT017 | GEAR | RUNTIME | oneshot | model proposal | node names only (2 renamed) | VALIDATED (symbolic faulted replay goal=True, V3 addressed=True) | 10/10 | 1.083e-05 | 1 | y |
| RT017 | GEAR | RUNTIME | la | model proposal | node names only (2 renamed) | VALIDATED (symbolic faulted replay goal=True, V3 addressed=True) | 10/10 | 1.083e-05 | 1 | y |
| IS001 | GEAR | INITIAL_STATE | oneshot | model proposal | structure (+6 -1 ~0 moved 0) | SIDESTEP (symbolic faulted replay goal=True, V3 addressed=False) | 10/10 | 1.083e-05 | 1 | y |
| IS001 | GEAR | INITIAL_STATE | la | model proposal | structure (+6 -1 ~0 moved 0) | SIDESTEP (symbolic faulted replay goal=True, V3 addressed=False) | 10/10 | 1.083e-05 | 1 | y |
| DM006 | GEAR | DECORATOR_MEMORY | det | WRAP_INVERTER | node names only (1 renamed) | VALIDATED (symbolic faulted replay goal=True, V3 addressed=True) | 10/10 | 1.083e-05 | 1 | y |
| DM006 | GEAR | DECORATOR_MEMORY | oneshot | WRAP_INVERTER | node names only (1 renamed) | VALIDATED (symbolic faulted replay goal=True, V3 addressed=True) | 10/10 | 1.083e-05 | 1 | y |
| DM006 | GEAR | DECORATOR_MEMORY | la | WRAP_INVERTER | node names only (1 renamed) | VALIDATED (symbolic faulted replay goal=True, V3 addressed=True) | 10/10 | 1.083e-05 | 1 | y |
| DM010 | LAMP | DECORATOR_MEMORY | det | WRAP_INVERTER | node names only (1 renamed) | VALIDATED (symbolic faulted replay goal=True, V3 addressed=True) | 10/10 | 1.083e-05 | 1 | y |
| DM010 | LAMP | DECORATOR_MEMORY | oneshot | WRAP_INVERTER | node names only (1 renamed) | VALIDATED (symbolic faulted replay goal=True, V3 addressed=True) | 10/10 | 1.083e-05 | 1 | y |
| DM010 | LAMP | DECORATOR_MEMORY | la | WRAP_INVERTER | node names only (1 renamed) | VALIDATED (symbolic faulted replay goal=True, V3 addressed=True) | 10/10 | 1.083e-05 | 1 | y |

What each new repair does differently from the clean tree, read from the structural diff against the clean tree (`trees/diff_*`):

* **DM006, DM010 (all three arms).** BTCause's `WRAP_INVERTER` restores the removed inverter under its own name, `inverter: guard_polarity`, instead of the clean tree's `not_yet_…`. The trees differ by one node name and are functionally the clean tree.
* **RT017 (oneshot, LA).** The model removes the stalled action's `stall` flag and also rewrites the two top composites' names into the canonical argument order. The GEAR_IR0 clean tree keeps the permuted order. They differ from clean in two names only.
* **DP001, DP005 (det).** `INSERT_BEHAVIOR` restores the missing tool change as a complete `selector` / `target` / `sequence` unit, where the clean tree has a bare action: +6 −1 nodes. This is a structurally different, more defensive tree that behaves identically in physics.
* **IS001 (oneshot, LA; both SIDESTEP).** The model adds a tool change from the tool the planted world actually mounts, working around the wrong initial hold instead of restoring the world (+6 −1). V3 flagged both as SIDESTEP; they reach the goal symbolically and in physics.

All 12 succeed 10/10 and agree with their symbolic outcome. None modifies the world.

### 2.5 Closed loop: outcomes by failure category

| mode | policy | loops | success | declined | llm_parse_error | physics_failure | budget_exhausted | final_eval_successes | final_eval_valid |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| det | A | 17 | 15 | 2 | 0 | 0 | 0 | 150 | 150 |
| det | B | 17 | 15 | 2 | 0 | 0 | 0 | 150 | 150 |
| llm | A | 51 | 46 | 0 | 3 | 2 | 0 | 460 | 480 |
| llm | B | 51 | 48 | 0 | 3 | 0 | 0 | 480 | 480 |
| hybrid | A | 51 | 51 | 0 | 0 | 0 | 0 | 510 | 510 |
| hybrid | B | 51 | 51 | 0 | 0 | 0 | 0 | 510 | 510 |

Loop categories are mutually exclusive:

* `declined`: BTCause produced no proposal, the deterministic mode with no applicable typed edit.
* `llm_parse_error`: the budget was exhausted and every round's proposal failed gate A, not a parseable KIOS tree.
* `physics_failure`: the budget was exhausted and every round's proposal ran in physics and failed.
* `budget_exhausted`: the budget was exhausted with mixed causes. None occurred.

By line and by family: [`T8a_loop_final_success`](../../btrace_outputs/physics/tlb/analysis/T8a_loop_final_success.md). Every round's outcome:

| mode | policy | rounds | success | physics_failure | llm_parse_error | not_simulable | declined |
| --- | --- | --- | --- | --- | --- | --- | --- |
| det | A | 17 | 15 | 0 | 0 | 0 | 2 |
| det | B | 17 | 15 | 0 | 0 | 0 | 2 |
| llm | A | 76 | 46 | 13 | 16 | 1 | 0 |
| llm | B | 74 | 48 | 8 | 16 | 2 | 0 |
| hybrid | A | 52 | 51 | 1 | 0 | 0 | 0 |
| hybrid | B | 54 | 51 | 3 | 0 | 0 | 0 |

### 2.6 Rounds to success, and why policy A vs B shows no difference

| mode | policy | loops | round_1 | round_2 | round_3 | round_4 | round_5 | not_succeeded | declined | llm_parse_error | physics_failure | budget_exhausted |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| det | A | 17 | 15 | 0 | 0 | 0 | 0 | 2 | 2 | 0 | 0 | 0 |
| det | B | 17 | 15 | 0 | 0 | 0 | 0 | 2 | 2 | 0 | 0 | 0 |
| llm | A | 51 | 42 | 3 | 1 | 0 | 0 | 5 | 0 | 3 | 2 | 0 |
| llm | B | 51 | 43 | 1 | 2 | 2 | 0 | 3 | 0 | 3 | 0 | 0 |
| hybrid | A | 51 | 50 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| hybrid | B | 51 | 48 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

| mode | policy | loops | success_at_round_1 | declined_at_round_1 | reached_round_2 | inputs_diverged | success_if_diverged | success_if_not_diverged |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| det | A | 17 | 15 | 2 | 0 | 0 | 0/0 | 15/17 |
| det | B | 17 | 15 | 2 | 0 | 0 | 0/0 | 15/17 |
| llm | A | 51 | 42 | 0 | 9 | 5 | 3/5 | 43/46 |
| llm | B | 51 | 43 | 0 | 8 | 4 | 4/4 | 44/47 |
| hybrid | A | 51 | 50 | 0 | 1 | 1 | 1/1 | 50/50 |
| hybrid | B | 51 | 48 | 0 | 3 | 3 | 3/3 | 48/48 |

**How round 1 compares across policies.** Both policies give BTCause the same input in round 1: the original faulted tree and the round-0 physics evidence. They can differ only from round 2, and only after a round that ran in physics. Policy B then sends that round's tree and failure; policy A still sends the original. A round that failed to parse or could not be simulated changes nothing, because B carries forward only runnable trees.

**How divergence is measured:**

* **Policy B is observed.** A round sent a tree other than the original faulted tree, or evidence other than round 0's.
* **Policy A is by that rule.** It counts a round ≥ 2 that follows a round which ran in physics.

**Result.** Round 1 already ends most loops, in success or a decline. So only 13 of 238 loops ever had diverging input:

* det 0/34: no deterministic loop reaches round 2;
* LLM 9/102: the 8 LLM loops that reach round 2 without diverging had only parse-error rounds before it (DM010 ×6, DM006 ×2);
* hybrid 4/102.

The policy-A-vs-B Fisher tests below compare 34–102 loops per mode, but almost all of them were decided before the policies could act differently. The null result reflects too few divergent loops, not evidence that the policies are equivalent.

### 2.7 Root-cause correctness and repair quality

| mode | policy | loops | round1_correct | round1_scored | final_correct | final_scored |
| --- | --- | --- | --- | --- | --- | --- |
| det | A | 17 | 14 | 17 | 14 | 17 |
| det | B | 17 | 14 | 17 | 14 | 17 |
| llm | A | 51 | 42 | 51 | 42 | 51 |
| llm | B | 51 | 42 | 51 | 38 | 51 |
| hybrid | A | 51 | 42 | 51 | 42 | 51 |
| hybrid | B | 51 | 42 | 51 | 39 | 51 |

| mode | policy | loops | final_identical_to_clean | final_equivalent_not_identical | world_modifying | regression | no_final_tree | rounds_physics_failure | rounds_parse_error | rounds_not_simulable | rounds_declined |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| det | A | 17 | 11 | 4 | 3 | 0 | 2 | 0 | 0 | 0 | 2 |
| det | B | 17 | 11 | 4 | 3 | 0 | 2 | 0 | 0 | 0 | 2 |
| llm | A | 51 | 33 | 13 | 0 | 2 | 3 | 13 | 16 | 1 | 0 |
| llm | B | 51 | 32 | 16 | 0 | 4 | 3 | 8 | 16 | 2 | 0 |
| hybrid | A | 51 | 39 | 12 | 6 | 1 | 0 | 1 | 0 | 0 | 0 |
| hybrid | B | 51 | 36 | 15 | 9 | 3 | 0 | 3 | 0 | 0 | 0 |

### 2.8 Policy A vs B, mode comparison, cost

| mode | A_success | A_loops | A_declined | A_llm_parse_error | A_physics_failure | B_success | B_loops | B_declined | B_llm_parse_error | B_physics_failure | fisher_p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| det | 15 | 17 | 2 | 0 | 0 | 15 | 17 | 2 | 0 | 0 | 1 |
| llm | 46 | 51 | 0 | 3 | 2 | 48 | 51 | 0 | 3 | 0 | 0.7152 |
| hybrid | 51 | 51 | 0 | 0 | 0 | 51 | 51 | 0 | 0 | 0 | 1 |

| mode_1 | success_1 | loops_1 | failures_1 | mode_2 | success_2 | loops_2 | failures_2 | fisher_p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| det | 30 | 34 | declined 4 | llm | 94 | 102 | llm_parse_error 6; physics_failure 2 | 0.4942 |
| det | 30 | 34 | declined 4 | hybrid | 102 | 102 | none | 0.003402 |
| llm | 94 | 102 | llm_parse_error 6; physics_failure 2 | hybrid | 102 | 102 | none | 0.006775 |

| mode | policy | loops | rounds_total | sim_seconds_total | wall_s_total | llm_api_calls | llm_tokens | llm_latency_s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| det | A | 17 | 17 | 1207 | 5631 | 0 | 0 | 0 |
| det | B | 17 | 17 | 1207 | 72 | 0 | 0 | 0 |
| llm | A | 51 | 76 | 4250 | 14504 | 76 | 554743 | 865 |
| llm | B | 51 | 74 | 4138 | 6527 | 74 | 544777 | 682 |
| hybrid | A | 51 | 52 | 4148 | 4883 | 25 | 184551 | 190 |
| hybrid | B | 51 | 54 | 4155 | 18641 | 24 | 177295 | 188 |

Every table is in `analysis/` as CSV and Markdown, and LaTeX versions are in `analysis/paper_*.tex`. `verify_tables.py` shares no code with the analysis. It recomputed 14185 cells from the raw JSONL with 0 mismatches.

## 3. Per-family findings

* **STRUCTURAL** (ST001, ST002, ST003).
  * **Manifests:** 3/3 faulted legs fail on every seed. Failure classes: {'condition_failure': 3}.
  * **Open-loop repairs:** 90/90 runs succeed, over 9 deployed arm-legs.
  * **Closed loop:** det 6/6, LLM 18/18, hybrid 18/18 loops succeed. Failures: none.
* **DEPENDENCY** (DP001, DP005, DP017).
  * **Manifests:** 3/3 faulted legs fail on every seed. Failure classes: {'condition_failure': 3}.
  * **Open-loop repairs:** 90/90 runs succeed, over 9 deployed arm-legs.
  * **Closed loop:** det 6/6, LLM 18/18, hybrid 18/18 loops succeed. Failures: none.
* **SEMANTIC** (SM001, SM002, SM003).
  * **Manifests:** 3/3 faulted legs fail on every seed. Failure classes: {'condition_failure': 3}.
  * **Open-loop repairs:** 80/80 runs succeed, over 8 deployed arm-legs.
  * **Closed loop:** det 6/6, LLM 18/18, hybrid 18/18 loops succeed. Failures: none.
* **RUNTIME** (RT017, RT019).
  * **Manifests:** 2/2 faulted legs fail on every seed. Failure classes: {'running_to_horizon': 2}.
  * **Open-loop repairs:** 40/40 runs succeed, over 4 deployed arm-legs.
  * **Closed loop:** det 0/4, LLM 12/12, hybrid 12/12 loops succeed. Failures: 4 declined.
* **INITIAL_STATE** (IS001, IS003, IS005).
  * **Manifests:** 3/3 faulted legs fail on every seed. Failure classes: {'condition_failure': 3}.
  * **Open-loop repairs:** 90/90 runs succeed, over 9 deployed arm-legs.
  * **Closed loop:** det 6/6, LLM 16/18, hybrid 18/18 loops succeed. Failures: 2 physics_failure.
* **DECORATOR_MEMORY** (DM002, DM006, DM010).
  * **Manifests:** 3/3 faulted legs fail on every seed. Failure classes: {'condition_failure': 3}.
  * **Open-loop repairs:** 90/90 runs succeed, over 9 deployed arm-legs.
  * **Closed loop:** det 6/6, LLM 12/18, hybrid 18/18 loops succeed. Failures: 6 llm_parse_error.

**Notable cases.** Each is read from `raw/loop/rounds.jsonl` and the round folders.

* **DM010** (inverter removed, Lamp).
  * The pure-LLM mode fails all 6 loops: all 30 proposals fail gate A. The model writes the guard's negation into its name, which the KIOS grammar does not parse: `precondition: !hold(outwardgripper, lampshade)` ×23, `precondition: not hold(…)` ×3, or an `inverter:` node with no child ×4.
  * The deterministic and hybrid modes repair it at round 1 with BTCause's typed `WRAP_INVERTER`.
* **IS005** (wrong initial hold, Lamp), pure-LLM mode.
  * Several proposals use `action: unload_tool(...)`. It is a KIOS action, but the physical cell has no skill for it (TL_SPEC §5), so they were not run.
  * Others run, and fail on a `hold(left_hand, …)` guard.
  * Policy A rep 2 and rep 3 exhaust the budget. The other 4 loops succeed at rounds 3–4. Under policy B the re-diagnosis drifts from CORRECT to UNKNOWN and then MULTIPLE before the success.
  * Hybrid repairs IS005 at round 1 with BTCause's world-direct typed edit.
* **RT017 and RT019** (running stall).
  * The deterministic mode declines both: the diagnosis is UNKNOWN and no typed edit applies, matching symbolic D1.
  * LLM and hybrid repair both in every loop, with RT017 succeeding at round 2 in one LLM repeat. In both, the model's repair removes the stalled action's `stall` flag. For RT017 (GEAR_IR0) it also rewrites the two top composites' names into the canonical argument order.
* **SM002** (parameter grounding, Gear).
  * In 6 of its 12 LLM and hybrid loops, the model's round-1 repair fails in physics on a `hold(left_hand, …)` guard; each of those 6 then succeeds at round 2 or 3.
  * Under hybrid policy B, the round-2 re-diagnosis on the repaired tree is scored WRONG. Its typed edit nonetheless succeeds.
  * The symbolic one-shot arm had been rejected for SM002, so this is the one case where the closed loop in physics fixes a scenario its counterpart symbolic arm declined (`T8i_loop_vs_replay`).

**Markings** (`T6_markings`):

* 36 of the 48 deployed open-loop repairs are identical to the clean tree; the 12 new repairs are in §2.4.
* World-modifying repairs: IS001 det, IS005 det, IS005 oneshot, IS005 la, IS003 det, IS003 oneshot, IS003 la.
* `not_attempted`: SM002 oneshot, RT017 det, RT019 det.

All world-modifying repairs are INITIAL_STATE world-direct edits. The IS faults leave the tree unchanged, so these repairs restore the planted world instead of editing the tree.

## 4. Agreement with the symbolic results

* **Open-loop replay.** All 82 runnable replay conditions agree with the symbolic outcome (`T5_symbolic_agreement`):
  * clean: symbolic goal reached, physics 10/10;
  * faulted: symbolic failure, physics 0/10;
  * every deployed repair: symbolic VALIDATED or SIDESTEP and goal reached, physics 10/10.

  The two IS001 SIDESTEP repairs (oneshot, LA) also reach the goal in physics.
* **Diagnosis** (S3L.1). BTCause's diagnosis of the physics evidence equals its canonical symbolic diagnosis in 17/17 scenarios, by id, node and display. In every scenario the physics and symbolic faulted runs end the same way after the same number of ticks.
* **Closed-loop rounds.** Physics and the symbolic `validate()` verdict agree on 245/251 repaired rounds that ran. **The 6 disagreements are all IS003, LLM mode, round 1, in all 6 loops.** Symbolic validation rejects the repair (gate E) and physics accepts it, for these reasons:
  * The repair rebinds the first tool change to start from `outwardgripper`, the tool the planted world actually mounts.
  * The planted symbolic world (`wrong_initial_hold`) also gives `outwardgripper` no `is_empty` property. It therefore asserts a mounted tool that is neither empty nor holding a part, and the repaired precondition `is_empty(outwardgripper)` reads false symbolically.
  * TL derives `is_empty` from attachments. The tool holds nothing, so the precondition is true (round-0 evidence, tick 0) and the tree succeeds.

  It is a real modelling difference of the same class TL_SPEC §5 records for LAMP_R05, and not an adapter error.

## 5. Method (for the paper)

**Simulator (D11).** Each behaviour tree is executed on a task-level simulator built on PyBullet. The arm and the contacts are physical; holding and mating are task-level. TL_SPEC and TL_SIMULATOR_REPORT give the details.

*Physical:*

* A Franka Panda moves along collision-checked joint-space paths (1 mm / 0.01 rad samples, solver criterion: reported distance < 0) under position control with URDF effort limits.
* An 8 N drive-side contact limit stops a motion as `blocked`.
* Free parts obey gravity and rigid-body dynamics on the shared collision geometry, with every body resting on real supports (racks, riser, table legs, pedestal, floor).
* A validity monitor flags penetration, falls and attachment drift. Invalid runs are never counted as successes.

*Task-level:*

* A grasp is a fixed attachment created only when both jaws physically touch the part.
* A mate (insert, screw, place) is decided from preconditions evaluated on the live world: the right part held; the mate free; the host present, unheld, static and upright; a collision-free approach; and the part inside a capture window measured on the built hulls. The part is then seated kinematically and fixed.
* Thread friction, jamming, grip slip, compliant self-alignment beyond the lead-in, and cross-threading are not modelled.
* The tree is ticked with BTCause's own executor semantics (`bt_exec`): an action commits on its fourth visit and runs its whole skill in that tick. Simulated seconds are logged separately.

**Open-loop replay.** Each scenario runs on seeds 0–9 in three forms:

* the clean tree in the clean world;
* the faulted tree in the planted world with the scenario's runtime faults;
* each repair BTCause deployed symbolically (deterministic, hybrid one-shot, hybrid closed loop), in the planted world with the runtime faults.

**Closed loop.** The simulator replaces BTCause's symbolic replay as the environment.

* A failed physics run is converted into BTCause's own failure-evidence schema by BTCause's own tick capture (`KiosTickAdapter`) applied to the simulator's behaviour tree. World facts are re-read from the simulator's predicates.
* BTCause, unchanged, diagnoses the evidence and proposes a repair. Three engines are used:
  * deterministic: typed edit only;
  * LLM: gpt-4o at temperature 0, typed edit bypassed;
  * hybrid: typed edit if its own validation accepts it, else the model.
* The repaired tree is run in physics on seed 0, which decides the round.
* Two policies:
  * A: always repair the original tree, with the rejected rounds' physics outcomes as history;
  * B: repair the latest runnable tree, re-diagnosed on its newest failure.
* A loop has at most 5 rounds. Its final tree is evaluated on seeds 0–9.
* Root-cause correctness uses the symbolic study's strict scorer against the injected fault.

## 6. Limitations

*Carried over from TL_SIMULATOR_REPORT.md:*

* **Lost by design (D11):** thread friction, jamming, grip slip, compliant self-alignment beyond a designed lead-in, and cross-threading. TL is more permissive than reality in exactly these directions.
* **Internal put-downs release about 0.8–0.9 mm above the surface** (1.0 mm default margin on URDF compound jaw links).
* **Built geometry of the frozen bench:**
  * the gearbase hole chamfer opens about 0.35 mm, not 1 mm;
  * gear bores carry the 1.0 mm default margin;
  * the lampshade rests on its skirt hulls about 10 mm above the taper seat;
  * the scene builders spawn parts into the table by their margin, and TL lifts them out.
* **X-3 (Panda finger links absent while a tool is mounted)** is still a modelling decision awaiting confirmation.
* **Docks are TL's own.** Four docks are moved by the placement rule, and docked tools are posed at the arm's docking orientation. The bu1 spec is unchanged.
* **Not simulable:**
  * `environment_state` faults;
  * actions with no TL skill (`fallback`, `align`, `is_aligned`, `unload_tool`).
* **Timing is `bt_exec`'s,** not a fixed tick.

*New in TL-B:*

* **RUNTIME × LAMP is not covered.** No LAMP runtime scenario in the corpus had a deployed repair.
* **36 of 48 deployed open-loop repairs are identical to the clean tree.** Their physics success measures the clean tree in the planted world, not the repair's ingenuity (REPAIRED_LEG.md).
* **The LLM mode differs from the brief's mapping.** The brief mapped the LLM mode to the one-shot arm, but that arm is itself hybrid. The pure-LLM engine of `llm_determinism_120` was used, as fixed in the protocol before any run (§9.1).
* **Model version.**
  * The symbolic study recorded only the alias `gpt-4o`. The same alias was used, so snapshot equality cannot be verified.
  * 3 backend fingerprints occurred (fp_e4f05ff06a ×191, fp_d44a43dee5 ×7, fp_55e838642c ×1).
* **Not all of BTCause runs on physics.** Its internal counterfactual replays, the typed-edit fall-through check in hybrid, and gates A–C remain symbolic, because BTCause is unchanged. Only the acceptance decision and the failure evidence are physical.
* **Policy A's diagnosis is computed once,** from the round-0 physics evidence, as symbolic LA reuses its canonical diagnosis.
* **The symbolic loop's early-stop rules were not applied.** The brief fixes the terminal statuses; every round's record lets the symbolic stopping point be read off.
* **Physics cache.** Physics runs are cached on (tree, world, runtime faults, seed), since TL is deterministic (A3.8; re-verified here by the deterministic reproduction run and by captured-vs-uncaptured hash equality). Reused runs are marked.
* **Rounds that did not run in physics:** 32 proposals failed gates A–C and 3 used an action the cell lacks. Neither counts as a physics run.
* **Run incidents,** all three fixed in TL-B's own scripts and logged in TLB_LOG.md:
  * The `not_simulable` handling: three IS005 LLM loops were discarded (kept in `loop/_discarded/`) and re-run from scratch.
  * One physics worker died before running and was re-run, with the same result as a manual re-run.
  * ffmpeg 6.1.1 segfaulted intermittently while assembling loop videos. It was not reproducible on the same inputs, and the calls are now retried; no recording was affected.
* **Repeats.** The 3 LLM and hybrid repeats are independent draws at temperature 0, which is not deterministic (`llm_determinism_120`).

## 7. Bundle

* Bundle: [`btrace_outputs/physics/tlb/`](../../btrace_outputs/physics/tlb/), with an index at [`INDEX.md`](../../btrace_outputs/physics/tlb/INDEX.md) and file formats in [`README_DATA.md`](../../btrace_outputs/physics/tlb/README_DATA.md).
* Offline gallery: [`index.html`](../../btrace_outputs/physics/tlb/index.html).
* Manifest: [`MANIFEST.json`](../../btrace_outputs/physics/tlb/MANIFEST.json), with every file's size, SHA-256 and stage.
* Archive: `tlb_<YYYYMMDD>_<commit>.zip` in the bundle folder, built from the `tlb-results-v1` commit. Its exact name and verification are in `s6_VALIDATION.json`.
* Validation records:
  * S3: `raw/<leg>/VALIDATION.json`;
  * S3L.1: `s3l/S3L1_VALIDATION.md`;
  * S3L: `loop/VALIDATION_<mode>.json`;
  * S3L.3: `loop_media/VALIDATION.json` (50 recorded runs, 0 errors);
  * S4: `s4/VALIDATION.json` (82 recorded runs, 0 errors);
  * S5: `analysis/VERIFY_TABLES.json`;
  * S6: `s6_VALIDATION.json`.
