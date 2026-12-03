# 12 — Handoff for the manuscript writer

Read this file together with `10_CLAIMS_LEDGER.csv`. If they disagree, the ledger's artifact path wins.

## What BTCause is, in one paragraph that the artifacts support

BTCause diagnoses a failed behavior-tree execution in a symbolic KIOS assembly domain (gear, lamp, chair). It records the tick trace, builds both a statistical causal graph and a semantic stack of contracts, gaps, a requirement graph, and typed hypotheses, tests an adapted actual-cause condition by symbolic counterfactual repair, writes an evidence ledger, and selects a root with ancestry and a list of named rules. A separate repair stage applies a typed edit or asks gpt-4o, then classifies the new tree as fault-addressed or sidestepped. The headline diagnosis did not call a language model.

## Numbers that are safe, with the configuration attached

Strict diagnosis on 120 planted faults, sealed comparison report: BTCause 84 correct, 2 wrong, 17 unknown, 17 multiple (70.0%). M0 and M2 are 14. B1 and B1P are 10. M1 and B2 are 0. Loose BTCause is 83 correct, not 84.

Healthy trees: BTCause names a cause on 0 of 18. M2 names a cause on 18 of 18.

Flags-off deterministic repair, one attempt, no model: 50 scenarios receive an edit, 50 reach the goal, 46 are V3-addressed, all 46 of those are strict-correct diagnoses, 4 are sidesteps (ST017–ST020, edit kind `WRAP_INVERTER`).

z345 deterministic repair, same diagnoses, more appliers: 79 edits, 78 goals, 73 V3-addressed, 70 of those 73 also strict-correct, 5 sidesteps. The three V3-addressed scenarios that are not strict-correct are IS001, IS007, IS008.

Closed loop, gpt-4o, temperature 0, from the per-arm headline: L1 goal 88 and V3 79; LA 100 and 90; LB 107 and 91. Sidesteps created by the loop after attempt 1: 0, 1, and 7. A second one-shot record disagrees on the correct-and-addressed count (70 versus 68).

Family strict rates for BTCause, denominator 20: structural 17, dependency 16, semantic 15, runtime 4, initial state 17, decorator/memory 15.

## Numbers that are not this paper

Phase-8 12/12 and MERIT 0.975–1.00 in the TeX abstracts. Historical pools of 42, 21, or 18 scenarios. Any sum that adds flags-off 46 to z345 73 or to L1 79.

## Running example

Introduction picture: the TikZ hero figure is a schematic of removing `precondition: hold(left_hand, parallelgripper)`. The matching frozen repair is **DP018**, flags-off D1, `REMOVE_NODE`, exact remedy match, V3 addressed, base tree `CHAIR_R02`.

Method picture: **DP009**, base `GEAR_R05`. The mission fails at `precondition: hold(left_hand, outwardgripper)`. The planted cause is the missing selector `change_tool(left_hand, clampgripper, outwardgripper)`. Three hypotheses pass AC1 and AC2. The selected primary is missing-behavior H1. Wrong-initial-state H8 is deferred by rule `q1_deferred_to_missing_behavior_root`. Flags-off repair does not apply. z345 reaches the goal and V3 calls it a sidestep. Do not end the DP009 story with a successful repair.

Physics picture: TL-B, 17 scenarios, not the full 120. Faults manifest 0/10 against clean 10/10, same failing node as symbolic, 17/17. Deployed symbolic repairs succeed in physics 480/480, and 36 of 48 deployed trees are the clean tree. Diagnosis on physics evidence matches symbolic diagnosis 17/17. Counterfactuals inside BTCause stay symbolic. A copied still exists for DP001 hybrid policy A, repetition 1.

## Causality wording

Say: adapted necessity test plus singleton-trivial minimality, name `BTRACE_SEMANTIC_HP_2015_ADAPTED`, and say AC2(b) is not implemented. Do not say the full Halpern–Pearl definition was tested. Legacy Step-4 sets AC3 true without a subset test and is not the selector by itself.

## Architecture sentence

Stages 0–6 and 8–16 ran. Stage 7 replay HTML and stage 9b dependency tracing v2 did not. Y and Z flags are off for the 84 and for the 46, and on for the 79 and the 73. They do not change the 84.

## Citations

There is no `references.bib`. Use only keys that appear in `07`, and verify them before submission. The code's 2015 adaptation name is not a bibitem.

## Suggested section map

| section | source file in this package |
| --- | --- |
| Abstract | This handoff, sentences that name strict 84/120, 0/18, and one repair configuration |
| Introduction | `05` DP009 for the upstream failure; hero figure only if the caption says schematic and points to DP018 for the repair |
| Related work | `07` |
| Problem and method | `02` and `06` |
| Experiments | `03`, one subsection per configuration |
| Case study | `05` DP018, then ST017 as the sidestep |
| Physics | `08`, after the symbolic results, with the identical-to-clean split |
| Limitations | `09` and `11` |

## Status legend for the thesis

| status | examples |
| --- | --- |
| Implemented and validated on the frozen 120 | Semantic diagnosis, strict scoring, flags-off and z345 symbolic repair, V3 sidestep label |
| Implemented and validated on a slice | TL-B physics, 17 scenarios |
| Implemented, not the headline metric | MERIT, Stage-2 motifs, confidence layer, legacy Step-4 |
| Disabled in the headline run | Stage 7, stage 9b, diagnosis LLM, Y/Z flags during the 84 |
| Proposed or absent | Full HP sufficiency, multi-fault benchmark, physical-robot deployment, the titled paper file itself |
