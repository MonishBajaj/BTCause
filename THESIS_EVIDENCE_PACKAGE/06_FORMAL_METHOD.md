# 06 — Formal method as implemented

The manuscript equations in `ms_research_report_10plus.tex` describe the six-stage statistical pipeline. The selector that produces the 84/120 result is the semantic pipeline. Where they differ, the code and `THESIS_PULL_05` Part G are the source for BTCause claims.

File hashes below are the ones pull 05 recorded for the modules it quoted:

| file | sha256 in pull 05 |
| --- | --- |
| `coral_pipeline/btrace/shared/semantic_causality.py` | `b978c5b827f644e9135c96b6545c1d10411913eceb23f860c572246a160ae566` |
| `coral_pipeline/btrace/shared/causal_evidence.py` | `59169c485fb5229175ad21ea0021b7172a311bfb83543c68b1a875aa36718156` |

This package re-read `_ac3` at `semantic_causality.py:1476-1498` and the module comment at lines 1–40. It did not re-hash the file. If the file changed after pull 05, re-hash before citing the digest.

## Definitions that are implemented

**Behavior tree and addresses.** Trees are JSON control nodes (sequence, selector, decorator) and leaf actions, preconditions, and targets. Node addresses in repair records use paths such as `bt:/1/0` (pull 06 DP018 edit payload). The scorer compares a rendered subject string, not a raw path: examples are `precondition: hold(left_hand, outwardgripper)` and `selector: change_tool(...)`.

**Execution trace.** Stage 1 stores tick records: node visits, statuses, and blackboard deltas. The symbolic world is the KIOS predicate store, not a numeric robot state. Predicate inventory is in `THESIS_PULL_01` Part B: unary `is_empty`, `is_equippable`; binary constraints `can_manipulate`, `can_screw_to`, `can_insert_to`, `can_place_to`; binary fluents `hold`, `is_inserted_to`, `is_screwed_to`, `is_placed_to`.

**Behavior contract.** Stage 8 collects preconditions and effects for behaviors from the domain definition and the tree. A gap is opened when a consumer's requirement is unsatisfied at a tick (`CausalGapAnalyzer`).

**Causal gap.** An object with a gap type, consumer behavior, predicate key, and tick. B1 reads only `UNSATISFIED_REQUIREMENT` gaps of the failed skill.

**Requirement graph.** Stage 10. Nodes are requirements and the behaviors that produce or consume them. Ancestry used at stage 16 is computed on the evidence ledger after this graph exists, not on the legacy Step-3 graph alone.

**Hypothesis types.** Generated at stage 11. Pull 05 lists the replay-kind map. Seventeen distinct kinds include `INSERT_BEHAVIOR`, `REMOVE_NODE`, `REPLACE_BEHAVIOR`, `STATE_INITIALIZATION_REPAIR`, `WRAP_INVERTER`, `ORDER_REPAIR`, and `UNSUPPORTED_INTERVENTION`. A hypothesis type is not automatically an applicable edit. Applicability is a later, flag-gated applier check.

**Counterfactual intervention.** Semantic AC2 applies the hypothesis's Phase-10 repair in the symbolic executor. Empty contingency first. Necessity holds only if the counterfactual mission outcome is SUCCESS. `INCONCLUSIVE`, `UNKNOWN`, `RUNNING`, `FAILURE`, and `UNSUPPORTED` do not pass. If the empty contingency fails, W is searched inside the semantic slice (requirement graph, gaps, same objective, contract dependencies), frozen at actual values, bounded by `max_contingency_size` default 2 and `max_contingency_tests` default 32.

**AC1 (semantic).** The mission actually failed, and the lifted proposition is supported by the trace, tree, state, or commit evidence. A proposition that is only inferred from the hypothesis label fails AC1 (module comment, lines 34–40 of the audit block).

**AC2 (semantic).** Necessity in the sense above. **AC2(b) sufficiency is not implemented** (module lines 26–27). `PREVENTS_FAILURE` is not a certificate that the effect stays true under every setting of the other variables.

**AC3 (semantic).** Implemented in `_ac3`:

```python
ids = [v.variable_id for v in variables]
if len(variables) <= 1:
    return True, [ids]
# else test strict subsets via _subset_prevents
# if any smaller subset prevents failure, return False and those minimal sets
# else return True, [ids]
```

So a singleton lifted candidate does not receive an independent minimality experiment. AC3 is true because there is no strict subset. For a conjunctive candidate (the code paths that actually subset are effect-keys and parameter-names; other multi-variable types return the clone only when `len(subset)==1`, and `_subset_prevents` is then testing that one-variable clone), a smaller subset that also prevents failure makes AC3 false.

Do not write "every actual cause was shown to be subset-minimal by a separate test." Singleton causes, which pull 05's metric `singleton_causes` counts when `len(minimal_cause_set)==1`, pass AC3 by the length check.

**Legacy Step-4 AC3.** Constant true. The module comment says so. Step-4 also does not implement AC2(b). Its contingency set is other failure-node candidates, and the intervention is `do(candidate=SUCCESS)`, which is a different variable than the semantic proposition.

**Responsibility.** `1/(1+|W|)` after a cause is accepted, else 0. The comment says this is the chosen implementation, not a theorem that this is the unique Halpern–Pearl responsibility.

**Bounded contingencies.** The defaults above. Hitting the bound stores an inconclusive search status. It does not store "not a cause".

**Replay validation.** `needs_replay` is false for methods already resolved by executable replay. Otherwise contract and multi-step contract methods are replayed (`causal_evidence.py`, pull 05 Part H). DP009's primary decision records `EXECUTABLE_REPLAY_CONFIRMED` even though the hypothesis table's validation method string is `MULTI_STEP_CONTRACT_SIMULATION`. Both strings are in the artifacts. Use both, and do not collapse them into one name.

**Root selection.** Eligible actual causes with no eligible ancestor are root candidates. Later rules can defer, collapse, or abstain. On the 120 positives (pull 07, computed from step 16 `selection_trace`):

| rule | n scenarios |
| --- | ---: |
| `q1_supersedes_state_requirement` | 13 |
| `q1_deferred_to_missing_behavior_root` | 4 (DP009, DP010, DP012, DP013) |
| `a6_specificity_tiebreak` | 22 |
| `l3s_same_kind_structural_precedence` | 17 |
| `l3_cross_kind_precedence` | 15 |
| `a7_validation_strength` | 12 |
| `multiple_co_roots_retention` | 11 |
| `no_eligible_root_unknown` | 17 |
| `h3_check_preserving` | 5 |
| `identical_proposition_collapse` | 5 |

Rules with n=0 in that run include `compensatory_repair_demotion`, `latent_fault_filter`, `p1_necessity_preference`. P1 is in the off-flag list.

Path classes: (a) 50 single root with no extra narrowing, of which 48 CORRECT and 2 WRONG; (b) 36 narrowed to one, all CORRECT; (c) 17 MULTIPLE; (d) 17 UNKNOWN; (e) 0.

**Diagnostic statuses.** Strict buckets: `CORRECT`, `WRONG`, `UNKNOWN`, `MULTIPLE`. UNKNOWN includes abstention. MULTIPLE is not counted as correct under strict scoring.

**Repair applicability.** An edit exists only if some confirmed or, under Z4, specially allowed possible candidate has a kind the active applier set implements and a complete payload. Blocking reasons observed: `kind_has_no_applier`, `selection_declined_possible_role`, `value_underdetermined`, `payload_incomplete`, `no_candidate_carries_intervention`, and under z345 also `multiple_applicable_none_selected`.

**Fault-addressed versus sidestepped.** Goal reached means the repaired tree's symbolic mission succeeds. V3-addressed means that success is judged to address the planted fault. Sidestep means goal reached and not V3-addressed. Exact remedy match is a stronger structural comparison to `ground_truth_remedy.json` and is not the same bit as V3. z345 has three scenarios that are V3-addressed and MULTIPLE, with `remedy_match` `differs`.

## Halpern–Pearl: what may be claimed

Permitted wording:

- BTCause tests an adaptation named in code `BTRACE_SEMANTIC_HP_2015_ADAPTED`.
- It checks actual occurrence (AC1) and a bounded necessity test (AC2(a)-style) by symbolic intervention.
- It checks subset minimality (AC3) for candidates that lift more than one variable, on the subset kinds `_clone_for_subset` can construct.
- Legacy Step-4 is a separate structural approximation and is not the stage-16 selector by itself.

Not permitted by the code comments:

- "We implement the full Halpern–Pearl definition (2005 or 2015)."
- "AC2(b) sufficiency was tested."
- "AC3 was an independent empirical condition for every singleton cause."
- "Responsibility equals the Halpern–Pearl responsibility degree" as a theorem. The formula is the one the code computes.

## Manuscript versus code

| manuscript statement | code |
| --- | --- |
| Six stages constitute the method | Stages 8–16 run in the headline experiment and supply the selected cause. |
| Step-4 HP localizes the root | Step-4 runs. Stage 16 selects from the semantic ledger after ancestry and the rule list. |
| MERIT is the quality metric of the paper | MERIT runs (stage 6). The reported quality metric of the 120 is strict subject match, not MERIT. |
| A failed node is the cause | 51 strict-CORRECT scenarios have oracle subject different from the failed node (pull 05 K1). DP009 is one. |
