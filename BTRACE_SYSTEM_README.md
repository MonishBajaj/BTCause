# BTRACE System README

**Audience:** Engineers and AI agents continuing work on this codebase.  
**Purpose:** Thorough description of what has been **built and coded** for Behavior Tree explanation (BTRACE), how it works end-to-end, where the code lives, and what the known limitations are.  
**Scope:** Methodology and behavior as implemented in this repository — not a research wishlist.

**Related docs (do not contradict this file without checking code):**

| Doc | Role |
|-----|------|
| `SETUP.md` | Environment setup, synthetic demos |
| `BTPG/test_examples/BTPG_VH_BTRACE_PROJECT_GUIDE.md` | VH fault suite results & gap analysis |
| `coral_pipeline/README.md` | Legacy CORAL scaffold notes (outdated relative to `btrace/`) |
| Root `README.md` | Original RE-BT-Espresso learning-from-demo paper code |

---

## 1. What Was Built (Executive Summary)

This repository extends the original RE-BT-Espresso tree-learning codebase with a **post-hoc Behavior Tree explainability stack** named **BTRACE** (Behavior Tree Reasoning And Causality Engine), living under `coral_pipeline/btrace/`.

**What BTRACE does:** given (1) a static BT structure map and (2) a sequence of execution tick records, it:

1. Mines temporal patterns and changepoints  
2. Builds a directed causal graph over failure events  
3. Runs **Halpern–Pearl (HP)** actual-cause tests via counterfactual intervention  
4. Selects a root cause and causal chain when HP confirms at least one cause  
5. Scores explanation quality (MERIT)  
6. Optionally writes an LLM narrative report  
7. Emits HTML tick replay visualizers  

**What was integrated on top of BTRACE:**

| Layer | What exists | Entry |
|-------|-------------|--------|
| Core 7-step pipeline | Fully implemented | `coral_pipeline/btrace/runner.py` |
| Provenance-aware runner | Same pipeline + last-write-wins provenance edges | `coral_pipeline/btrace/integrations/provenance_runner.py` |
| Synthetic BT stress suite | 5 hard scenarios (latent corruption, masking, contention, overwrite, oscillation) | `coral_pipeline/run_btrace_all_stress.py` |
| BTPG symbolic VH + BTRACE | Plan BT → `execute_bt` → tick capture → BTRACE → artifacts | `BTPG/test_examples/main_VH_btrace.py` |
| Phase 4B fault injection | `block_action`, `remove_predicate` (symbolic state hooks) | `coral_pipeline/btrace/integrations/btpg/fault_injection.py` |
| Phase 4A/4C-lite evaluation | Baseline/fault matrix rows + automated suite | `run_vh_fault_suite.py`, `integrations/evaluation/` |
| Unity / runtime path | Tick capture from live BT; **no Phase 4B faults** | `main_BT_runtime_btrace.py`, `main_VH_runtime_btrace.py` |

**Critical design rule (implemented):** fault configs and `expected_root_cause` are **evaluation ground truth only**. They are stamped into JSON metadata **after** BTRACE finishes. BTRACE and the LLM never see the injected fault definition during diagnosis.

---

## 2. Glossary (as Used in Code)

| Term | Meaning in this codebase |
|------|--------------------------|
| **Tick** | One recorded step of BT execution |
| **`TickRecord`** | Dataclass: `tick`, `node_events`, `control_flow`, `blackboard_state`, `blackboard_updates`, `blackboard_reads` (`shared/data_types.py`) |
| **Structure map** | `Dict[str, FailureNode]` of leaf Action/Condition nodes (and enriched fields) from the BT |
| **Blackboard** | Shared key→value store; in symbolic VH this is the **predicate set** (`IsOpen(microwave)=True`, …) |
| **Provenance edge** | Last-write-wins link: writer wrote key `K` at `write_tick`, reader read `K` at `read_tick` |
| **Halpern–Pearl (HP)** | Formal tests AC1/AC2/AC3 for “is this failure an actual cause of mission failure?” |
| **MERIT** | Self-check score of explanation vs the same tick/graph evidence |
| **Symbolic VH** | VirtualHome goals executed via BTPG `execute_bt` without Unity physics |
| **Fault injection** | Optional hook that mutates symbolic state or aborts an action during `execute_bt` |

---

## 3. Repository Map (What Matters for BTRACE)

```
RE-BT-Espresso-main/
├── coral_pipeline/
│   ├── btrace/                          # ★ Core BTRACE package
│   │   ├── runner.py                    # BTRACERunner — 7-step orchestrator
│   │   ├── shared/data_types.py         # All pipeline dataclasses
│   │   ├── step1_tick_capture/          # Structure map, provenance edges, logger
│   │   ├── step2_temporal_analysis/     # PrefixSpan patterns + PELT changepoints
│   │   ├── step3_causal_graph/          # Failure collection + NetworkX graph
│   │   ├── step4_causality_testing/     # HalpernPearlTester + chain ordering
│   │   ├── step5_explanation/           # Explainer + LLMReportWriter
│   │   ├── step6_merit/                 # MERITScorer
│   │   ├── step7_visualizer/            # HTML replay builders
│   │   ├── integrations/
│   │   │   ├── provenance_runner.py     # ProvenanceBTRACERunner (used by BTPG)
│   │   │   ├── btpg/
│   │   │   │   ├── btpg_trace_adapter.py    # Symbolic tick adapter
│   │   │   │   ├── fault_injection.py       # Phase 4B hooks
│   │   │   │   ├── vh_runtime_adapter.py    # Runtime/Unity-oriented adapters
│   │   │   │   └── …                       # semantics, filters, reports
│   │   │   └── evaluation/              # Matrix rows, suite aggregate, observability
│   │   └── tests/                       # Unit + e2e BT trees (BT1–BT5)
│   ├── run_btrace_all_stress.py         # Stress scenarios 1–5
│   └── run_synthetic_bt_*.py            # Individual demos
│
├── BTPG/
│   ├── btpg/                            # Planner, envs (VH, RH, OG, …)
│   │   └── algos/bt_planning/
│   │       └── bt_planner_interface.py  # execute_bt + fault/abort hooks
│   └── test_examples/
│       ├── main_VH_btrace.py            # ★ Primary symbolic VH + BTRACE entry
│       ├── run_vh_fault_suite.py        # ★ Runs baseline + all fault_configs/
│       ├── fault_configs/*.json         # Fault ground-truth configs
│       ├── tree.btml                    # Generated BT for current goal
│       └── btrace_outputs/vh/           # Step JSON/HTML + fault_suite/
│
├── SETUP.md
├── BTRACE_SYSTEM_README.md              # ← this file
└── README.md                            # Original RE-BT-Espresso (unrelated to BTRACE)
```

---

## 4. End-to-End Data Flow

```
                    ┌─────────────────────────────┐
                    │  Goal string (VH / synthetic)│
                    └──────────────┬──────────────┘
                                   │
                    ┌──────────────▼──────────────┐
                    │ Plan / build Behavior Tree  │
                    │ (BTPG → tree.btml / py_trees)│
                    └──────────────┬──────────────┘
                                   │
         structure_map ◄───────────┤ build_structure_map(root)
                                   │
                    ┌──────────────▼──────────────┐
                    │ execute_bt() / synthetic tick│
                    │  + TickAdapter callbacks     │
                    │  + optional FaultHook        │
                    └──────────────┬──────────────┘
                                   │
                          List[TickRecord]
                                   │
                    ┌──────────────▼──────────────┐
                    │ ProvenanceBTRACERunner.run() │
                    │   (or BTRACERunner.run())    │
                    └──────────────┬──────────────┘
                                   │
                          BTRACEResult
                    (patterns, graph, HP, explanation,
                     llm_report, merit)
                                   │
                    ┌──────────────▼──────────────┐
                    │ Write step0–7 artifacts      │
                    │ Stamp fault metadata AFTER   │
                    │ (evaluation only)            │
                    └─────────────────────────────┘
```

BTRACE is **downstream and blind**: it only consumes observable ticks + structure. It does not see `fault_type`, `action`, or `expected_root_cause`.

---

## 5. Core Pipeline Methodology (Steps 1–7)

Implementation orchestrators:

- **`BTRACERunner`** — `coral_pipeline/btrace/runner.py`  
- **`ProvenanceBTRACERunner`** — same steps, but builds provenance edges and passes them into Step 3 (`integrations/provenance_runner.py`)

Both return a **`BTRACEResult`** dataclass bundling every intermediate product.

### Step 1 — Tick capture & structure

**Code:** `step1_tick_capture/structure_extractor.py`, `execution_logger.py`; BTPG path uses `integrations/btpg/btpg_trace_adapter.py`.

**Inputs:**

- Live or offline `List[TickRecord]`
- `structure_map: Dict[str, FailureNode]`

**`build_structure_map(root)`:** walks a py_trees-like tree; records leaf Action/Condition nodes with `depth`, `child_index`, `sibling_count`, `parent_name` / `parent_type`, declared blackboard reads/writes.

**`build_provenance_edges(tick_records)`:** for each blackboard read of key `K` at tick `T`, find the last writer of `K` at a tick strictly before `T` (last-write-wins). Produces `ProvenanceEdge` objects used by Step 3 when using `ProvenanceBTRACERunner`.

**`enrich_structure_map_from_runtime`:** merges runtime-observed write/read keys into the structure map so key-overlap works even when the BT did not declare accesses statically.

**VH symbolic adapter (`BTPGSymbolicTickAdapter`):**

| Hook | Effect |
|------|--------|
| `on_after_cost_tick` | Record node as RUNNING + snapshot blackboard |
| `on_after_state_transition` | Record predicate adds/deletes as `BlackboardDelta` with `writer_node` |
| `on_abort_failure` | Append synthetic FAILURE tick when `block_action` aborts |

Symbolic VH maps the planner’s predicate set to a boolean blackboard (`predicate → True`).

### Step 2 — Temporal analysis

**Code:** `step2_temporal_analysis/temporal_analyzer.py`

1. **Frequent patterns:** builds a decision history from `control_flow` entries `(composite_name, failed_child, final_status)` and mines closed sequences with **PrefixSpan** (`prefixspan`).  
2. **Changepoints:** builds a numeric signal from blackboard / decision-signature deltas and runs **PELT** (`ruptures`) with a BIC-style penalty.

Output: `List[FrequentPattern]`, `List[ChangePoint]`. Used later for narrative temporal context and MERIT — they do **not** replace HP for root-cause selection.

### Step 3 — Causal graph

**Code:** `step3_causal_graph/graph_builder.py`, `failure_collector.py`, `parallel_arbitrator.py`

**Failure collection:**

1. `collect_failure_events` — first FAILURE tick per Action/Condition **in** `structure_map`  
2. `collect_anonymous_failure_events` — first FAILURE for nodes **not** in the map (e.g. planner `?fails`)  
3. `inject_blocked_siblings` — if a Sequence sibling fails, inject later siblings as structurally blocked failures  
4. `build_failure_nodes` — materialize `FailureNode` candidates  

**Edge criteria (pairwise over failure nodes):**

- **Structural block:** earlier sibling failure in a Sequence prevents later siblings (encoded in evidence as `structural_block`)  
- **Data dependency / key overlap:** shared blackboard write→read sets  
- **Provenance path (when edges supplied):** tick-precise LWW edges instead of coarse key-set intersection  

Parallel siblings are handled by `arbitrate_parallel_failures` (ordered vs concurrent).

Output: NetworkX `DiGraph` inside `CausalGraphResult` plus `edge_evidence` and optional `concurrent_causes`.

### Step 4 — Halpern–Pearl causality testing

**Code:** `step4_causality_testing/halpern_pearl.py`, `chain_ordering.py`

For each failure candidate, `HalpernPearlTester` checks AC1 / AC2 / AC3-style conditions and a **counterfactual intervention**:

1. Deep-copy the tick trace  
2. Force the candidate node to SUCCESS from its failure tick onward  
3. **Propagate** intervention with a fixed-point loop:  
   - Sequence short-circuit unblocks later siblings  
   - Blackboard write→read multi-hop propagation flips dependent nodes to SUCCESS  
4. Recompute mission outcome via `recompute_mission_outcome()`  
5. If flipping the candidate flips mission FAILURE → SUCCESS, it can qualify as an actual cause  

**Mission outcome used by HP (`recompute_mission_outcome`):**

1. Prefer explicit status of inferred **root** in the last tick  
2. Else: any SUCCESS in last tick → SUCCESS  
3. Else: any Action/Condition FAILURE in last tick → FAILURE  
4. Else: FAILURE  

**Root inference (`_infer_root_name`)** when no unique structural root appears in ticks:

1. Unique `parent_name is None` in structure map  
2. Else **most frequently observed** node name in tick records  
3. Else first composite in last tick  

This frequency-based fallback is important for symbolic VH (composites often do not emit ticks) and is a known source of late-`block_action` misfires (see §9).

Confirmed causes feed `build_chain_ordering` → topological order / depth / downstream chains.

### Step 5 — Explanation

**Code:** `step5_explanation/explainer.py`, `llm_report_writer.py`

**Deterministic `Explainer.explain_mission()`:**

- **Mission outcome (Step 5’s own rule):** last tick has FAILURE on Sequence / Action / Condition → FAILURE; else SUCCESS.  
  **This is not identical to Step 4’s `recompute_mission_outcome`.** Consequence: Step 5 can report `mission_outcome=FAILURE` with `root_cause=null` when HP confirms nothing.

- On SUCCESS: empty chain, no root cause.  
- On FAILURE: pick among `causality_results` with `is_actual_cause=True`, highest `responsibility`, then earliest tick. Attach mechanism (`structural_block` / `data_dependency`) from edge evidence. Build causal chain from topology + evidence, plus node summaries, timeline, temporal context, blackboard narrative.

**Optional LLM report:** if `OPENAI_API_KEY` (or runner’s api key) is set, `LLMReportWriter` narrates from `MissionExplanation` + `PipelineContext` only. It does **not** receive Phase 4B fault metadata.

### Step 6 — MERIT

**Code:** `step6_merit/scorer.py`

Self-validation of the explanation against the same traces:

- Temporal accuracy (root tick, counts, changepoint alignment, …)  
- Causal consistency (chain vs graph evidence)  
- Composite = average of the two  

Range conceptually 0–1; used in evaluation matrices.

### Step 7 — Visualization

**Code:** `step7_visualizer/` (`replay_builder.py`, `html_renderer.py`, `bt_structure_renderer.py`)

Emits interactive HTML replays (e.g. `btpg_vh_step7_replay.html`, `*_structure.html`) openable via `file://` with embedded JSON.

---

## 6. BTPG VirtualHome Symbolic Integration

### Primary entry: `BTPG/test_examples/main_VH_btrace.py`

1. Configures VH env (`headless=True` by default — no Unity)  
2. Fixed goal (current code):

   ```
   IsSwitchedOn_tv & IsSwitchedOn_computer & IsIn_cutlets_microwave & IsClose_microwave
   ```

3. Plans BT with `BTPlannerInterface` → writes `tree.btml`  
4. Builds structure map from BTML-loaded tree  
5. Optionally loads fault config from `BTPG_BTRACE_FAULT_CONFIG`  
6. Runs `execute_bt` with adapter + optional fault hook  
7. Runs `ProvenanceBTRACERunner`  
8. Writes `btrace_outputs/vh/` step artifacts and baseline/fault matrix rows  

**Environment variables:**

| Variable | Role |
|----------|------|
| `BTPG_BTRACE_ADAPTER=1` | Enable tick adapter wiring |
| `BTPG_BTRACE_FAULT_CONFIG=path.json` | Single Phase 4B config for this run |
| `OPENAI_API_KEY` | Optional LLM report |
| `BTPG_ENABLE_BT_DRAW` | Graphviz draw (usually off) |

### Hook order inside `execute_bt` (per action step)

```
cost_tick()
  → on_after_cost_tick()            # adapter: RUNNING tick
state_transition()                  # apply action effects to state
  → symbolic_state_fault_hook()     # Phase 4B mutate / abort_failure
       if abort_failure:
         → on_abort_failure()       # adapter: synthetic FAILURE
         → break
  → on_after_state_transition()     # adapter: blackboard deltas
```

### Runtime / Unity path

Scripts such as `main_BT_runtime_btrace.py` / `main_VH_runtime_btrace.py` capture ticks from live or Unity-backed execution. **Phase 4B fault injection is not wired** there; failures are natural / environment-driven. Do not assume symbolic fault JSON applies to Unity runs.

For the second producer of BTRACE inputs — KIOS JSON behavior trees executed by KIOS's own py_trees nodes — see section 15. It is additive and leaves this BTML path untouched.

---

## 7. Fault Injection (Phase 4B) — As Coded

**File:** `coral_pipeline/btrace/integrations/btpg/fault_injection.py`

`load_fault_config` accepts **only**:

| `fault_type` | Required fields | Behavior |
|--------------|-----------------|----------|
| `block_action` | `action` | When that action executes: restore `state` to pre-transition, return `"abort_failure"` → abort run |
| `remove_predicate` | `predicate`, `tick` | At transition index `tick`, discard predicate from live state if present; execution continues |

`delay_ticks` appears in summarization keys but is **not implemented** as a fault type.

### Application report (`fault_effect`)

| Effect | Meaning |
|--------|---------|
| `blocked_action_abort` | Block succeeded |
| `remove_predicate_applied` | Predicate removed |
| `no_op_missing_predicate` | Predicate absent at tick |
| `no_op_action_not_seen` | Action never executed |
| `no_op_tick_not_reached` | Run ended before configured tick |

Configs live in `BTPG/test_examples/fault_configs/` (≈14 JSONs: positive blocks, positive removes, negative controls). Suite orchestrator: `run_vh_fault_suite.py`.

### Evaluation layers

| Phase | Code | Role |
|-------|------|------|
| 4A | `integrations/evaluation/baseline_matrix.py` | One matrix row per run (outcome, edges, MERIT, root cause match) |
| 4B | `fault_injection.py` | Injection + application report |
| 4C-lite | `run_vh_fault_suite.py` + `evaluation/fault_suite.py` + `observability.py` | Baseline then each config; deltas vs baseline; `fault_suite_matrix.json` / summary |

---

## 8. Synthetic Stress Scenarios (Non-VH)

`coral_pipeline/run_btrace_all_stress.py` (and per-scenario scripts) build **py_trees** hand-crafted trees and inject blackboard failures over ~90–100 ticks. They stress BTRACE without BTPG:

| ID | Pattern |
|----|---------|
| stress1 | Latent map corruption → delayed failure |
| stress2 | Selector masking then exhaustion |
| stress3 | Resource contention, multi-symptom cascade |
| stress4 | Blackboard key overwrite / provenance conflict |
| stress5 | Intermittent oscillation |

These are full pipeline exercises (steps 0–7 + HTML). Ground truth is in each scenario’s `hidden_ground_truth` dict for human/eval comparison — again not fed into the core diagnoser as oracles during the run itself (same philosophy: observe consequences).

---

## 9. Working Capabilities vs Limitations

### What works reliably (as coded)

| Capability | Notes |
|------------|-------|
| End-to-end symbolic VH plan → explain | `main_VH_btrace.py` |
| Provenance-aware causal graphs | `ProvenanceBTRACERunner` |
| Early `block_action` root ID | Short abort traces; blocked action often most frequent / HP confirms |
| Fault no-op classification | Wrong action / missing predicate / late tick |
| Observability deltas | Suite detects tick/edge changes vs baseline |
| Synthetic stress demos | Steps 1–7 + replay HTML |
| Unit/e2e BT trees in `btrace/tests/` | BT1–BT5 style structural/key-overlap cases |
| Abort bridge for block_action | Synthetic FAILURE via `on_abort_failure` |

### Known gaps / limitations (do not “fix” in agents without code changes)

1. **Late `block_action` root cause often null**  
   Longer traces: HP’s frequency-based root inference may attribute mission outcome to high-frequency nodes (e.g. `Walk(microwave)`) rather than the blocked late action (`Close`, `SwitchOn(tv)`, …). Mission FAILURE still reported by Step 5; `root_cause` may be null.

2. **`remove_predicate` → anonymous `?fails`**  
   Planner emits `?fails` Condition FAILURE. Failure collection may see anonymous nodes, but they often lack structure-map parents/reads → weak or empty HP graph; expected root (upstream establishing action) is **not** what appears in the tick. Strict `expected_root_cause` string match fails.

3. **Recoverable `remove_predicate`**  
   Removing `IsNear(...)` etc. can leave mission SUCCESS after replan; fault applied but no FAILURE to explain.

4. **Step 5 vs Step 4 outcome inconsistency**  
   Explainer FAILURE ≠ HP-confirmed actual cause. Artifacts can show `mission_outcome=FAILURE`, `root_cause=null`, `chain_len=0`.

5. **LLM never sees fault ground truth**  
   By design for autonomous diagnosis; LLM will not name “we injected X.”

6. **No Phase 4B on Unity runtime path**  
   Natural failures only.

7. **Only two injectable fault types**  
   No `add_predicate`, `delay_fault`, intermittent, or force-success in the loader.

8. **Structure map is leaf-centric**  
   Composites may be under-represented in symbolic tick streams; anonymous goal-check compounds complicate root lifting.

9. **MERIT on SUCCESS / empty graphs**  
   Can score high even when causal reasoning was never stress-tested (baseline SUCCESS has 0 causal edges).

10. **Do not confuse CORAL / RE-BT-Espresso root README**  
    Learning-from-demo (`BehaviorTreeDev/`) is a separate system from BTRACE explainability.

---

## 10. How to Run (Practical)

```bash
# Setup (from repo root)
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r coral_pipeline/requirements.txt

# Core package tests
cd coral_pipeline && python -m pytest btrace/tests -q

# Synthetic stress (full pipeline)
python run_btrace_all_stress.py          # or run_synthetic_bt_stress1_*.py

# Symbolic VH + BTRACE (headless)
cd ../BTPG/test_examples
export BTPG_BTRACE_ADAPTER=1
unset BTPG_BTRACE_FAULT_CONFIG
python main_VH_btrace.py

# Single fault
export BTPG_BTRACE_FAULT_CONFIG=fault_configs/vh_block_open_microwave.json
python main_VH_btrace.py

# Full fault suite
python run_vh_fault_suite.py
# → btrace_outputs/vh/fault_suite/fault_suite_matrix.json
# → fault_suite_summary.json
```

Artifacts for VH typically under:

```
BTPG/test_examples/btrace_outputs/vh/
  tick_records.json
  structure_map.json
  btpg_vh_step1_tick_capture.json … step6_merit.json
  btpg_vh_step5_explanation.json
  btpg_vh_step5_llm_report.md          # if API key set
  btpg_vh_step7_replay*.html
  btpg_vh_baseline_matrix.json / btpg_vh_fault_matrix.json
  fault_suite/
```

---

## 11. Key Datatypes (Contract Between Stages)

Defined in `coral_pipeline/btrace/shared/data_types.py`:

| Type | Role |
|------|------|
| `NodeEvent` | name, type ∈ {Action, Condition, Sequence, Selector, Parallel, Decorator}, status ∈ {SUCCESS, FAILURE, RUNNING} |
| `TickRecord` | Per-tick snapshot |
| `FailureNode` | Static + failure-tick metadata used as HP candidates |
| `ProvenanceEdge` | Writer→reader blackboard link |
| `CausalGraphResult` | Graph + failure_nodes + edge_evidence |
| `CausalityResult` | Per-candidate HP AC flags, responsibility, contingency |
| `MissionExplanation` | Outcome, root_cause dict, chain, summaries, timeline |
| `MERITResult` | temporal_accuracy, causal_consistency, composite |
| `BTRACEResult` | Full pipeline bundle (`runner.py`) |

Agents modifying the pipeline should preserve these contracts or update both producers and consumers atomically.

---

## 12. Design Rules for Future Work

1. **Never feed fault configs into BTRACE or LLM evidence** if the goal remains autonomous diagnosis.  
2. **One fault config per `execute_bt` invocation**; unset env for baseline.  
3. **BTML is replanned / regenerated clean** — faults do not edit the tree file.  
4. Treat `fault_applied` and `mission_outcome` as independent; a fault can apply without FAILING the mission.  
5. Treat Step 5 FAILURE and HP `root_cause` as independent.  
6. Prefer extending `fault_injection.py` + configs + suite over hardcoding scenarios inside the runner.  
7. Prefer `ProvenanceBTRACERunner` for BTPG integration; leave bare `BTRACERunner` for legacy/simple synthetic where provenance is unused.  
8. When debugging root-cause misses, inspect in order: tick FAILURE presence → structure_map membership → causal edges → HP AC2 intervention result → Step 5 selection.

---

## 13. Quick “Mental Model” for Another AI

```
BTRACE = offline causal explainer over BT traces.

Input  = structure_map + tick_records
Output = failure candidates → causal graph → HP tests → explanation + MERIT (+ optional LLM HTML)

BTPG VH = produce those inputs by planning + symbolically executing a household goal.
Faults  = controlled mutations during execute_bt, then SCORE BTRACE against expected_root_cause.

If diagnosis is wrong, the bug is usually in:
  (a) what the adapter recorded,
  (b) failure collection / anonymity,
  (c) HP root inference / intervention propagation,
not in “forgetting to tell BTRACE the fault name.”
```

---

## 14. Suggested Reading Order in Code

1. `coral_pipeline/btrace/shared/data_types.py`  
2. `coral_pipeline/btrace/runner.py` then `integrations/provenance_runner.py`  
3. `step3_causal_graph/failure_collector.py` + `graph_builder.py`  
4. `step4_causality_testing/halpern_pearl.py` (`recompute_mission_outcome`, `_propagate_intervention`)  
5. `step5_explanation/explainer.py`  
6. `integrations/btpg/btpg_trace_adapter.py` + `fault_injection.py`  
7. `BTPG/test_examples/main_VH_btrace.py`  
8. `BTPG/test_examples/run_vh_fault_suite.py`  
9. `BTPG/test_examples/BTPG_VH_BTRACE_PROJECT_GUIDE.md` for measured suite results  
10. `coral_pipeline/btrace/integrations/kios/` for the KIOS JSON integration (section 15)  

---

## 15. KIOS Assembly (JSON) Integration

BTPG speaks BTML; KIOS speaks JSON skeletons. Section 6 covers the BTML path. This section covers the second producer of BTRACE inputs: KIOS behavior trees, executed by KIOS's own py_trees nodes.

**Nothing in the BTML/BTPG path changed.** The integration is additive: a new package plus two scripts. Both producers feed the same `ProvenanceBTRACERunner` and the same step0–step7 exporter, so KIOS runs and VirtualHome runs are directly comparable in the evaluation matrix.

### Package: `coral_pipeline/btrace/integrations/kios/`

| Module | Role |
|--------|------|
| `naming.py` | Undo `fix_node_name`. KIOS names py_trees nodes `'"action:\n pick_up(a, b)"'` for graphviz; BTRACE matches `node_name` to `structure_map` keys by exact string, so both sides use the skeleton spelling `action: pick_up(a, b)` |
| `world_blackboard.py` | KIOS world JSON (`objects` / `constraints` / `relations`) → flat blackboard. Keys use the predicate spelling found inside node names, so `precondition: is_empty(clampgripper)` reads exactly `is_empty(clampgripper)` |
| `structure_map.py` | `structure_map` from a skeleton JSON or from a live tree. Action reads/writes come from KIOS's own `ground_action`, which is what makes provenance edges possible |
| `tick_adapter.py` | `KiosTickAdapter` — one `TickRecord` per py_trees tick. Populates `control_flow` (BTPG's symbolic path cannot), attributes each blackboard write to the acting node, and can inject a synthetic FAILURE tick for timeouts |
| `symbolic_runner.py` | Executes a skeleton with KIOS's real `ConditionNode` / `ActionNodeSim` against the real `WorldInterface`, with no MIOS or MongoDB backend. Also hosts the two fault types |
| `stewardship_hook.py` | `traced_sk_sim_run` — same capture against a real `BehaviorTreeStewardship`, via a py_trees post-tick handler, so KIOS keeps its own tick loop. Use when the robot/scene backend is available |
| `pipeline.py` | Runs BTRACE and writes step0–step7 plus a matrix row |

Only `symbolic_runner` and `stewardship_hook` need kios-main importable. Everything else works from KIOS JSON alone.

### Why the runner instantiates `ActionNodeSim` directly

`sk_sim_run` builds real `ActionNode` objects first, and their constructor asks `RobotInterface` for a MIOS command, which reads a MongoDB-backed scene. `build_symbolic_tree` mirrors `from_skeleton_to_tree_root` and swaps in `ActionNodeSim`, the class KIOS itself uses for simulation. Condition checks, action effects, and composite semantics stay KIOS's. This is the same relationship the BTPG symbolic path has to Unity.

### Fault injection

| Fault | Effect | BTML counterpart |
|-------|--------|------------------|
| `BlockActionFault(action)` | Builds that action with `willFail=True` | `block_action` |
| `RemovePredicateFault(key, at_tick)` | Deletes a world fact after that tick | `remove_predicate` |

Faults configure the run only. BTRACE never receives them; ground truth is stamped into `step0_metadata.json` after the pipeline finishes.

### Running it

```bash
# Single run (KIOS result.json supplies both tree and initial world state)
python coral_pipeline/run_kios_btrace.py \
    --fixture kios-main/experiments/lamp/iterative_record/0/result.json

# Injected fault, scored against ground truth
python coral_pipeline/run_kios_btrace.py \
    --fixture kios-main/experiments/lamp/iterative_record/0/result.json \
    --block-action screw --exclude-targets \
    --expected-root-cause "action: screw(left_hand, clampgripper, lampbulb, lampbase)"

# Whole suite: baseline + one run per action + derived remove_predicate runs
python coral_pipeline/run_kios_fault_suite.py
# → coral_pipeline/btrace_outputs/kios/fault_suite/fault_suite_matrix.json
# → fault_suite_summary.json

# Tests (28 KIOS cases; the 6 runtime ones skip when kios-main is not importable)
python -m pytest coral_pipeline/btrace/tests/test_kios_integration.py -q
```

Both scripts add `kios-main/kios_bt_planning` to `sys.path` and default `KIOS_DATA_DIR` to `kios-main/data`. They exit `2` when a BTRACE mission outcome disagrees with the KIOS execution result.

Importing KIOS calls `load_dotenv()`, which can pull `OPENAI_API_KEY` out of `kios-main/.env` and silently enable the LLM report. Pass `--no-llm` to keep runs offline and fast.

### The `--exclude-targets` knob, with measurements

A KIOS root selector starts with a `target:` node restating the mission goal. It fails on tick 0 and stays the highest-responsibility failing node, so it tends to win root-cause selection over the step that actually broke. `--exclude-targets` drops `target:` nodes from both the structure map and the event stream. Lamp problem 0, seven runs each:

| Configuration | Outcome mismatches | Root-cause matches | Typical root cause on `block_*` |
|---------------|--------------------|--------------------|---------------------------------|
| Default | 0 / 7 | 0 / 3 | `target: is_screwed_to(lampbulb, lampbase)` (the symptom) |
| `--exclude-targets` | 0 / 7 | 1 / 3 | `action: screw(...)` when the fault is the last action, otherwise `None` |

Neither setting is strictly better, so the default keeps every leaf as a candidate, matching how the BTML path treats goal conditions. `--include-composites` adds selector/sequence nodes to the structure map to enable sequence-parent inference; on this problem it lost the root cause, so it is also off by default.

### Measured behavior

Lamp problem 0, `run_kios_fault_suite.py`, 7 runs:

* Outcome alignment: 7 / 7. Every BTRACE mission outcome matched the KIOS execution result.
* Structure-map coverage: 1.0 in every run — no unmatched node names.
* `remove_predicate` runs produced 3–5 causal edges, provenance-backed, including a `key_overlap` edge carrying the shared key `hold(left_hand, clampgripper)` from the writing action to the reading condition.
* `block_action` runs produced 0 causal edges: the goal condition fails at tick 0 and the blocked action fails last, so temporal precedence rules out an edge between them. This is the BTML behavior too, not a KIOS-specific regression.
* The symbolic runner reproduces the `tree_result.result` recorded in the KIOS fixture.

---

*Document reflects the codebase as implemented for BTRACE / BTPG-VH integration (fault suite evidence dated 2026-06-07 in project guide artifacts) and the KIOS JSON integration in section 15. Prefer the Python sources over older markdown if they disagree.*
