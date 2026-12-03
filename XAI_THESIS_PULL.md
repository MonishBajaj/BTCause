# XAI_THESIS_PULL — human-facing explanation and task continuation

Generated 2026-10-23. Read-only. No source edits, no experiment reruns, no model calls.

Scope: how the headline BTCause path tells a person what failed, what was selected as the cause, what repair was applied, and what happens next. This is a system-capability description. It is not an explainability user study, and it does not add a metric to the 84/120 diagnosis result.

Headline diagnosis artifacts are under `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/`. Flags-off deterministic repair artifacts are under `coral_pipeline/btrace_outputs/deterministic_only_120/scenarios/`. Diagnosis configuration: `skip_step7_replay: true`, `llm_enabled: false` (`DP009/step0_metadata.json`). Repair arm D1: `max_attempts: 1`, `option_b: false` (`run_det_only.py:30`).

---

## 1. Implemented explainability architecture

BTCause has three layers that can be shown to a person. They are not one report.

| layer | what a person can read | when it is produced | headline 120 |
| --- | --- | --- | --- |
| Step 5 deterministic explanation | Mission outcome, a timeline sentence naming failed nodes, per-node success/failure counts, optional legacy Halpern–Pearl root | During diagnosis, before semantic stages | Written. `root_cause` is null on the scenarios checked, because Step 4 marked no candidate an actual cause. |
| Step 16 final diagnosis | `display`, `actual_proposition`, `why_it_matters`, counterfactual, alternatives, co-roots, or the tokens `UNKNOWN` / `MULTIPLE` | End of diagnosis | Written. This is the operator-relevant cause. |
| Repair attempt record | Edit kind, repaired tree JSON, replay result, V3 addressed vs sidestep, verdict sentence | After diagnosis, separate process | Written for flags-off D1. Not fed back into Step 5. |

Optional layers that exist in code and were **not** the headline operator surface:

- `LLMReportWriter` (`llm_report_writer.py:141`) writes a two-part Markdown report only if an API key is set (`runner.py:228-234`). The headline files are the placeholder in `generic_runtime_pipeline.py:278-282`.
- `render_causal_guidance` (`guidance.py:140`) renders a deterministic paragraph for assisted repair prompts. Callers include `assisted_prompt.py:66` and older RQ4/P7 experiment drivers. Flags-off `run_det_only.py` does not call it.
- `render_domain_aware_llm_report_deterministic` (`domain_aware_llm_report.py:48`) is a parallel report. It does not replace `step5_llm_report.md` (lines 58–59). It is not in the headline artifact set.
- Step 7 HTML replay (`html_renderer.py:374`) and Graphviz tree rendering (`visualization.py:29`) exist. Step 7 was skipped. The 120 repair output does not call `synthetic_bt_to_dot`.

Step 5 does not decide the root, and its text is not an input to repair. `FinalCausalDiagnosis.note` says the synthesizer does not overwrite `MissionExplanation.root_cause` (`final_causal_diagnosis.py:1756-1758`). A search of `btrace/integrations/kios_repair/` found no read of `explanation.root_cause` or `llm_report`.

---

## 2. Exact stage placement

Order inside `BTRACERunner.run` (`runner.py`):

1. Steps 2–4: temporal patterns, causal graph, legacy Halpern–Pearl (`runner.py:164-185`).
2. **Step 5** `Explainer.explain_mission` (`runner.py:187-200`, `explainer.py:55`).
3. Optional LLM report from that explanation only (`runner.py:228-234`).
4. MERIT score of that same explanation (`runner.py:236-245`).
5. Steps 8–15: contracts, gaps, requirement graph, hypotheses, counterfactuals, semantic AC tests, ledger, replay.
6. **Step 16** `FinalCausalDiagnosisSynthesizer.synthesize` (`runner.py:420-429`).

Repair is outside this function. `run_det_only.py:92-156` simulates the faulted tree, calls diagnosis, selects an edit, writes `proposal_tree.json`, replays it, and writes `v3.json` / `summary.json`.

So the explanation stage runs **before** final root selection. It does not receive the Stage-16 cause, the repaired tree, or the post-repair trace.

---

## 3. Information available for explanation

### What Step 5 actually stores

`explain_mission` (`explainer.py:55-78`) returns `mission_outcome`, `root_cause`, `causal_chain`, `node_summaries`, `timeline`, `temporal_context`, and `blackboard_narrative`.

- Failed action or condition: yes, as a timeline sentence. Example shape: `Tick 0: failed nodes ['precondition: hold(left_hand, outwardgripper)'].` (`explainer.py:251-257`).
- Why it failed, in the semantic sense: no. `_identify_root_cause` (`explainer.py:134-158`) only ranks Step-4 rows with `is_actual_cause`. If that list is empty it returns `None` (lines 136–137). The counterfactual sentence it would write is the legacy one: setting that node to SUCCESS would make the mission succeed (lines 154–157). That is not the Stage-16 proposition.
- Upstream root, alternatives, repair, V3, sidestep: not fields of `MissionExplanation`.

On DP009, Step 4 has three causality rows and every `is_actual_cause` value is false. Step 5 `root_cause` is therefore null. The timeline still names the failed precondition.

### What Stage 16 stores, and a person can read without a new renderer

`DiagnosedCause.to_dict` (`final_causal_diagnosis.py:1695-1716`) includes `display`, `actual_proposition`, `why_it_matters`, `counterfactual_repair`, `validation_method`, `validation_class`, `confidence`, `causal_position`, and `responsibility`.

The diagnosis object (`final_causal_diagnosis.py:1762-1786`) also stores `alternative_actual_causes`, `co_root_causes`, `intermediate_causes`, `inconclusive_causes`, `replay_contradicted`, and `selection_trace`.

| operator question | field | status on the headline run |
| --- | --- | --- |
| What failed? | Step 5 `timeline`; repair package `failed_execution_node` | Implemented. |
| Why, as an upstream cause? | Step 16 `display`, `why_it_matters`, `causal_position` | Implemented as structured fields. `why_it_matters` is often a type-level sentence, not a scene narrative. |
| Supporting evidence | `validation_method`, `validation_class`, `confidence`, `selection_trace` | Implemented. These are codes (`EXECUTABLE_REPLAY_CONFIRMED`, `REPLAY_CONFIRMED`), not a paragraph. |
| Alternatives or uncertainty | `alternative_actual_causes`, `co_root_causes`, or primary `UNKNOWN` / `MULTIPLE` | Implemented. |
| Suggested or applied repair | Repair `edit_kind`, `edit_node_id`, `proposal_tree.json` | Implemented after diagnosis. Not inside Step 5 or Step 16. |
| Validation succeeded? | `verdict`, `verdict_reason`, `replay_result` | Implemented in the repair summary. |
| Fault addressed or sidestepped? | `v3_benchmark` `ADDRESSED` or `SIDESTEP`, `sidestep` | Implemented in the repair summary. |

`render_causal_guidance` (`guidance.py:140-171`) is the only deterministic prose generator aimed at a repair reader. It states whether the cause is confirmed, possible, or absent, and it tells the reader not to treat the failed node as the cause. Status: **implemented, not invoked by flags-off D1**. On LLM-assisted experiment arms it is prompt text for the model, not a checked operator transcript.

The LLM prompt (`llm_report_writer.py:9-69`) asks for an executive summary, a tick walkthrough, a root-cause section, a causal chain, and a plain-language narrative. It also forbids uncertainty words. Status: **implemented and unused on the headline run**. It cannot describe Stage 16 or the repair, because those do not exist yet when it is called.

---

## 4. Example output artifacts

Hashes are SHA-256 of the file bytes. Unit: one artifact file.

### DP009 — missing behavior, no repair

| file | sha256 |
| --- | --- |
| `.../DP009/step5_explanation.json` | `8ba486dfceb2d0bbb018527b38f637d2820641cfd2cbc533c8bc00fa21f163cb` |
| `.../DP009/step16_final_causal_diagnosis.json` | `b60bcd0043053ab15f51ad6c65c184a1d04301740bda8bc1e756548f82be8762` |
| `.../DP009/step5_llm_report.md` | `7c4609ea16c1ccbf931e7549c5f6da70826d3de973ad51e3b9d4757365971e7a` |
| `deterministic_only_120/scenarios/DP009/D1/summary.json` | `fa0054134fed74c1429fb1c13b23904b70c6f0a6429a5c7cb9eeb5b9bbe36391` |

Recorded fields:

- Step 5 mission `FAILURE`. Timeline: tick 0, failed node `precondition: hold(left_hand, outwardgripper)`. `root_cause`: null. Blackboard narrative: empty.
- Step 16 primary: `display` `Present(change_tool)=FALSE`, position `UPSTREAM`, `why_it_matters` "Upstream structural omission/presence change alters availability of required behavior.", validation `EXECUTABLE_REPLAY_CONFIRMED`, confidence `REPLAY_CONFIRMED`.
- One alternative: `State(hold(left_hand, defaultgripper))=TRUE` (`semantic:H8:WRONG_INITIAL_STATE`). Ten inconclusive entries.
- Repair: `blocking_reason` `kind_has_no_applier`, verdict `REJECTED`, reason `no proposal`, no `proposal_tree.json`.

**Operator text that is already in the artifacts.** The mission failed at `precondition: hold(left_hand, outwardgripper)`. The selected cause is `Present(change_tool)=FALSE`, upstream of that failure. A wrong-initial-hold alternative was retained and not selected. No edit was applied.

**Illustrative only, not a system output.** "The robot never equipped the outward gripper because the change-tool branch is missing, so the hold check failed. Nothing was changed in the tree."

### DP018 — addressed `REMOVE_NODE`

| file | sha256 |
| --- | --- |
| `.../DP018/step16_final_causal_diagnosis.json` | `c7a585f3de682c8a494d165bec8f0f612eb34b0f113a5a3eda2531a4c10be0fa` |
| `.../DP018/D1/summary.json` | `a80f561c3036ebfce8d62b591788b4264c62517f6b63d589381747a27e02df42` |
| `.../DP018/D1/attempt_1/proposal_tree.json` | `ed26371a8cfd6e50bd7ea3d825d1c6779e6d6f123552151bc14cdb3a2c9cb521` |

Recorded fields:

- Step 5: failure at tick 0 of `precondition: hold(left_hand, parallelgripper)`. `root_cause` null.
- Step 16 display: `NodePresence(precondition: hold(left_hand, parallelgripper))=TRUE`. Counterfactual value: that presence set to `FALSE`. `validation_class` is `UNRESOLVED` and `confidence` is `INCONCLUSIVE`, even though the later repair package's `final_status` is `CONFIRMED` and the strict diagnosis bucket is `CORRECT`. Those are different fields. Do not collapse them.
- Repair summary: `edit_kind` `REMOVE_NODE` at `bt:/1/0`, `verdict` `VALIDATED`, `verdict_reason` "gates A-E, faulted replay and V3 all passed", `replay_result` `success`, `v3_benchmark` `ADDRESSED`, `sidestep` false, `remedy_match` `exact`.
- Proposal tree top name: `selector: screw(left_hand, defaultgripper, chairleg1, chairseatthread1)`. Format: JSON. Replay record: `result` success, `goal_ok` true, `ticks` 9, `final_node` null.

**Operator text already in the artifacts.** The failed check was `hold(left_hand, parallelgripper)`. The diagnosis says that precondition node is present. The applied edit removed node `bt:/1/0`. The symbolic replay reached the goal, and V3 classified the fault as addressed.

**Illustrative only.** "A guard that can never pass was removed, and the chair-leg screw mission then succeeded."

### ST017 — goal reached, fault sidestepped

| file | sha256 |
| --- | --- |
| `.../ST017/step16_final_causal_diagnosis.json` | `1d168699a29f9547859fc3ea37494b57f648fa8fa6d334f84958a6dfb930657b` |
| `.../ST017/D1/summary.json` | `ed41d67e01f4fab23acc5cd2208a09d51fdc9dda6dbd7c154949b85732c81c68` |

Recorded fields:

- Step 5: ticks 0–3 normal; tick 4 failed `precondition: hold(inwardgripper, chairnut2)`.
- Step 16 display: `GuardPolarity(...)=BARE`. Counterfactual: `INSERT_INVERTER`. Confidence `REPLAY_CONFIRMED`. Two alternatives; the first display is `Order(action: pick_up(left_hand, inwardgripper, chairnut2))`.
- Repair: `WRAP_INVERTER` at `bt:/1/1/1/2`, replay `success`, `goal_reached` true, verdict `SIDESTEP`, reason "V3: inserted_node — the planted fault is still active", `outcome_label` `ESCALATE`.

**Operator text already in the artifacts.** The mission can succeed after wrapping that node in an inverter, and the validator still says the planted inserted node is active. The outcome label is escalate, not validated.

**Illustrative only.** "The run finished, but the extra condition is still in the tree. Do not treat this as a fix."

### DM011 — UNKNOWN, and DP007 — MULTIPLE

DM011 is the UNKNOWN example. DP007 is included because UNKNOWN does not show co-roots.

| file | sha256 |
| --- | --- |
| `.../DM011/step16_final_causal_diagnosis.json` | `e0d9e80dcb223271b42e977937690c3505b83c0f21fec4cbd4256b6986bd95c0` |
| `.../DP007/step16_final_causal_diagnosis.json` | `d16d473a61018e39aa98d0ca7a3b0f8b596ca842a2571e13b775a0b7ee6ee139` |

DM011: Step 5 mission `FAILURE`, but the timeline's only entry is "Ticks 0-5: normal execution." Node summaries show the root selector, the main sequence, and a decorator failing at tick 5, with `is_root_cause` false. Step 16 primary `display` is the string `UNKNOWN`. Selection trace reason: "no eligible validated root candidate." Evidence summary: 0 eligible causes.

DP007: primary `display` is `MULTIPLE`. Two co-roots are stored: `Parameter(change_tool,tool2)=clampgripper` and `State(hold(left_hand, outwardgripper))=FALSE`. The evidence summary policy string is `topology_first_with_causal_disambiguation`, and both co-roots have `root_authority` `NONE`.

**Operator text already in the artifacts.** DM011: the tree ended in failure and no validated root was selected. DP007: two upstream accounts remain, a parameter binding and a missing hold, and the record does not pick one.

The Step 5 LLM file is the same placeholder on every scenario checked. DP009's copy hashes to `7c4609ea16c1ccbf931e7549c5f6da70826d3de973ad51e3b9d4757365971e7a`. Its full text is: "No LLM report was generated. Set `OPENAI_API_KEY`..."

---

## 5. Final behavior tree and execution status

After repair, flags-off D1 writes:

| artifact | content | explicit? |
| --- | --- | --- |
| `attempt_1/proposal_tree.json` | Repaired tree as JSON (`name`, `summary`, `children`). Not XML. | Explicit when an edit exists. Absent for DP009. |
| `attempt_1/proposal_diff.json` | Structural diff against the input tree. | Explicit. |
| `attempt_1/replay.json` | `result`, `goal_ok`, `ticks`, `final_node`, `latency_ms`. | Explicit, and `final_node` is null on the DP018 and ST017 successes. |
| `summary.json` | `goal_reached`, `v3_addressed`, `sidestep`, `outcome_label`. | Explicit. |
| A drawing of the repaired tree | Not produced for these attempts. | Absent. |
| Last executed node of the **failed** run | `failed_execution_node.name` in `diagnosis_package.json`. | Explicit for the failure, not for the repaired run. |
| Currently running node | No field. The simulator is batch, not a live ticker. | Absent. |
| Next planned action or remaining subtree | Not stored. A reader could walk `proposal_tree.json`, but the file has no "next" pointer. | Inferable only. |
| Resume / retry / abort / ask a human | `outcome_label` is `VALIDATED_ON_DIAGNOSED_CAUSE`, `ESCALATE`, or `REJECTED`-style verdicts. There is no enum `{resume, retry, abort, human}`. | The escalate label is the closest explicit stop. It does not wait for a person. |

Corpus clean trees have SVG renderings under `coral_pipeline/btrace_outputs/base_tree_figures/svg/`. Those are the clean base trees, not the repaired DP018 tree.

`visualization.py:29-64` can emit Graphviz for a live py_trees node, including read/write labels. `html_renderer.py:10-40` can emit a dark tick-replay page, and `write_replay_html` also writes a structure HTML (`html_renderer.py:374-379`). Both are **implemented and not produced** for `closed_loop_120_run` or for the D1 proposal trees.

---

## 6. Task continuation

The headline repair does **not** continue from an interrupted blackboard.

`run_det_only.py:74-89`: each attempt starts from `faulted_tree` and `initial_world_state`. With `option_b` false (D1 and DA), the input is a deep copy of that original pair on every attempt. `L.simulate(sid, in_tree, in_world)` then runs the tree from that world (`run_det_only.py:92`).

With `option_b` true (arm DB only), a later attempt can receive the previous proposal tree and `pworld` (`run_det_only.py:209-210`). That is still a new call to `simulate` on a tree/world pair. It is not a resume at the failed tick. `pworld` is the world attached to the edit, which for a state edit can differ from the input world (`run_det_only.py:147-148`). It is not the mid-mission blackboard.

Validation calls `RL.validate(...)` on the proposal and a world (`run_det_only.py:143-144`). The stored replay has a tick count and a goal bit. It does not store a cursor into the old trace.

| operator question | answer in this code |
| --- | --- |
| What already completed? | Step 5 can mark a tick range "normal execution" before the first failure (ST017 ticks 0–3). That describes the failed run. It is not a resume checklist. |
| What is blocked? | The failed-node name, and Stage-16 `display`. |
| What executes next? | Not stored. |
| Safe to resume? | Not stored. V3 says whether a **fresh** symbolic run addressed the planted fault. |
| Human approval required? | No wait state. Belief-loss remedy text can say "Stopping for human intervention." (`remedy_pairing.py:305-310`) and can insert an escalation leaf whose `summary` is that sentence (`remedy_pairing.py:349-353`). That path is a generated subtree for a specific runtime fault, not the D1 outcome for DP009, DP018, or ST017. |

---

## 7. Implemented, partial, and proposed

| capability | status |
| --- | --- |
| Name the node that returned FAILURE | Implemented. Step 5 timeline and `failed_execution_node`. |
| Select and store an upstream cause separately from that node | Implemented. Step 16. DP009 is the example. |
| Store alternatives, MULTIPLE, and UNKNOWN | Implemented. |
| Short cause sentence (`why_it_matters`) | Implemented, generic per cause type. |
| Deterministic guidance paragraph for a repair prompt | Implemented in `guidance.py`. Not on the D1 path. |
| LLM narrative | Implemented. Off in the headline run. Sees only Step 5. |
| Repair JSON, verdict sentence, addressed vs sidestep | Implemented in the repair directory. |
| Tick-replay HTML and Graphviz BT | Implemented. Not emitted for the headline diagnosis or the D1 repaired trees. |
| Domain-aware mission report | Implemented as a side path. Not in the 120 artifact set. |
| One operator document that joins cause, repair, and V3 | **Not implemented.** A person must open Step 16 and `summary.json`. |
| Live "current node / next action / remaining steps" | **Not implemented.** |
| Continue the same execution after the failed tick | **Not implemented.** Fresh simulation from the initial or edited world. |
| Human approval gate | **Not implemented.** Escalation is a label. One remedy builder has prose that says to stop for a human. |
| Evaluated claim that operators understand these fields | **Not done.** Do not report an XAI user-study result. |

---

## 8. Recommended architecture diagram

Draw this as a pipeline, with the human documents on the side. Do not draw an arrow from repair back into Step 5.

```text
failed trace + faulted tree + initial world
        |
        v
  Steps 2-4  legacy graph and Halpern-Pearl
        |
        v
  Step 5 Explainer ---------------------> step5_explanation.json
        |                                  (timeline, usually root_cause=null)
        |-- optional LLM (off) ---------> step5_llm_report.md placeholder
        v
  Steps 8-15 contracts, gaps, hypotheses, counterfactuals, ledger
        |
        v
  Step 16 selector ---------------------> step16 JSON
        |                                  display, why_it_matters, alternatives
        v
  repair selector (separate process)
        |-- no edit ---------------------> REJECTED / ESCALATE (DP009)
        |-- proposal_tree.json
        v
  fresh symbolic replay from initial or edited world
        |
        v
  summary.json  goal_reached, V3 ADDRESSED or SIDESTEP
```

The human-readable path is the right-hand column. Nothing in that column is an input to the next box.

---

## 9. Thesis subsection

### Human-Interpretable Explanations and Task Continuation

BTCause separates the node that failed from the cause it is willing to select, and it stores both in artifacts a person can open. On the frozen diagnosis run the language-model narrative is off, and the deterministic Step 5 explanation does not see the cause that Step 16 later selects.

Step 5 runs immediately after the legacy causal graph and Halpern–Pearl test (`runner.py:187-200`). `Explainer.explain_mission` (`explainer.py:55-78`) records the mission outcome and a timeline. When a node returns FAILURE, the timeline sentence names that node and the tick. The same function sets `root_cause` only if Step 4 has marked some node an actual cause (`explainer.py:134-137`). On DP009, DP018, ST017, DM011, and DP007 that field is null. The module docstring calls this explanation deterministic and evidence-grounded (`explainer.py:21`). It is not the semantic diagnosis.

An optional writer, `LLMReportWriter` (`llm_report_writer.py:141-248`), can turn that Step 5 object into a technical section and a plain-language narrative. The headline provenance sets `llm_enabled` false, so every checked scenario received the same placeholder (`generic_runtime_pipeline.py:278-282`). The writer is called before contracts, gaps, and Step 16 (`runner.py:228-234` versus `420-429`). It cannot mention the selected semantic cause or any repair. Its output is not read by the selector. The diagnosis object itself records that it does not overwrite `MissionExplanation.root_cause` (`final_causal_diagnosis.py:1756-1758`).

The cause a later stage treats as primary is the Step 16 record. Each cause carries a `display` string, a proposition, a counterfactual, a position such as `UPSTREAM`, and a `why_it_matters` sentence (`final_causal_diagnosis.py:1695-1716`). Alternatives, co-roots, and an explicit `UNKNOWN` or `MULTIPLE` primary are stored on the same object (`final_causal_diagnosis.py:1741-1746`). For DP009 the failed node is `precondition: hold(left_hand, outwardgripper)` and the selected display is `Present(change_tool)=FALSE`, with a wrong-initial-state alternative kept beside it. For DM011 the primary display is `UNKNOWN` and the selection reason is "no eligible validated root candidate." For DP007 the primary display is `MULTIPLE` and two co-roots are listed, a parameter binding and a missing hold.

Repair packaging is a second document, produced only after that diagnosis. Flags-off arm D1 writes a JSON tree when an edit exists (`proposal_tree.json`), a one-sentence verdict, and a V3 label. DP018 records `REMOVE_NODE`, a successful replay, and `v3_benchmark` `ADDRESSED`. ST017 records `WRAP_INVERTER`, a successful replay, and `SIDESTEP`, with the reason that the planted inserted node is still active. DP009 records no proposal. These verdicts are not copied back into Step 5. A deterministic guidance paragraph exists for assisted prompts (`guidance.py:140`) and is not called by this D1 runner.

The same runner does not continue the interrupted execution. Each D1 attempt copies the original faulted tree and the original initial world and simulates from there (`run_det_only.py:74-92`). The repaired tree is validated by another simulation from that world, or from the world attached to the edit. The replay file stores whether the goal was reached and how many ticks ran. On the DP018 and ST017 successes, `final_node` is null, and no field names the next action or asks a person to approve a resume. Escalation is a stored label. A separate belief-loss builder can put the sentence "Stopping for human intervention." on a generated leaf (`remedy_pairing.py:305-310`); that builder is not what produced the D1 records above.

Taken together, the system can show a failed node, a selected or withheld cause, a repaired JSON tree, and a fresh-run judgment of whether the planted fault was addressed. It does not present those facts as one operator display, it does not draw the repaired tree in the headline experiment, and it does not resume a mission from the tick at which it stopped.

---

## 10. Missing capabilities and limitations

1. Step 5 and Step 16 can disagree in silence. Step 5's `root_cause` is null while Step 16 holds a confirmed upstream cause. A reader who opens only the "explanation" file will not see the diagnosis the repair uses.
2. `why_it_matters` is a template. DP009 (a missing subtree) and DP018 (an extra precondition) share the sentence about an "upstream structural omission/presence change."
3. DP018's Step 16 `confidence` is `INCONCLUSIVE` and `validation_class` is `UNRESOLVED`, while the repair package says `CONFIRMED` and the summary says `VALIDATED` / `ADDRESSED`. Quote the field name with the value.
4. No headline artifact joins cause, edit, and sidestep into one narrative. Building that page would be new presentation code.
5. There is no repaired-tree figure for DP018. Clean-tree SVGs and the TikZ hero schematic are not that figure.
6. Replay `final_node` is null, so the repaired run does not report its last node.
7. Task continuation from a mid-mission state is not implemented. Option B carries a proposed tree into a new simulation. It does not resume a tick.
8. There is no operator console, no approval wait, and no evaluated measure of whether a person understands the displays.
9. The LLM prompt forbids uncertainty language (`llm_report_writer.py:17`) even though Step 16 sometimes returns `UNKNOWN` or `MULTIPLE`. That prompt was not used on this run. If it is turned on later, it still will not see Step 16 unless the call site moves.
10. Step 7 HTML would show the failed trace, not the repaired mission, and it was skipped (`skip_step7_replay: true`).

Source hashes for the two explanation modules, as of this reading:

| file | sha256 |
| --- | --- |
| `coral_pipeline/btrace/step5_explanation/explainer.py` | `75dadf3171daa44f6adbd0e77b6b79a37d113ed3ad36b74130b789595d547637` |
| `coral_pipeline/btrace/step5_explanation/llm_report_writer.py` | `f9b275dee44b1f0ee7cb98f2174c0cefb572ef27667948b08afc27f2e36c8d0e` |
