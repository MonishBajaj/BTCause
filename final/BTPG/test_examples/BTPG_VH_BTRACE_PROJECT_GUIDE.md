# BTPG + VirtualHome + BTRACE: Complete Project Guide

**Document purpose:** Standalone reference for anyone new to this codebase. It explains what the project does, how the integration works, what has been implemented, every fault-injection test case we created, the measured results, and where the analysis pipeline still has gaps.

**Last updated from repo state:** 2026-06-07  
**Fault suite run timestamp:** 2026-06-07T17:49:49 UTC  
**Primary test scenario:** VirtualHome symbolic behavior-tree mission (no Unity required for BTRACE analysis)

---

## Table of Contents

1. [What Is This Project?](#1-what-is-this-project)
2. [Key Concepts (Glossary)](#2-key-concepts-glossary)
3. [Repository Layout](#3-repository-layout)
4. [End-to-End Architecture](#4-end-to-end-architecture)
5. [The VirtualHome Test Mission](#5-the-virtualhome-test-mission)
6. [How BTRACE Works (Steps 0–7)](#6-how-btrace-works-steps-07)
7. [BTPG ↔ BTRACE Integration](#7-btpg--btrace-integration)
8. [Fault Injection System (Phase 4B)](#8-fault-injection-system-phase-4b)
9. [Evaluation & Fault Suite (Phases 4A and 4C-lite)](#9-evaluation--fault-suite-phases-4a-and-4c-lite)
10. [What Has Been Implemented](#10-what-has-been-implemented)
11. [Fault Test Cases We Created](#11-fault-test-cases-we-created)
12. [Fault Suite Results (Full Table)](#12-fault-suite-results-full-table)
13. [Where the Pipeline Is Lacking](#13-where-the-pipeline-is-lacking)
14. [How to Run Everything](#14-how-to-run-everything)
15. [Output Artifacts Reference](#15-output-artifacts-reference)
16. [Important Design Rules](#16-important-design-rules)

---

## 1. What Is This Project?

This repository combines three major pieces:

| Component | Location | Role |
|-----------|----------|------|
| **RE-BT-Espresso** | Repo root (`BehaviorTreeDev/`, `DataSim/`, etc.) | Original research pipeline for learning behavior trees from robot demonstrations |
| **BTPG** | `BTPG/` | Behavior Tree **Planning** and **Generation** for household robot tasks (VirtualHome, RoboWaiter, OmniGibson). Plans a BT from a goal, executes it symbolically or in simulation |
| **BTRACE (CORAL)** | `coral_pipeline/btrace/` | **Behavior Tree Reasoning And Causality Engine** — analyzes execution tick traces, builds causal graphs, runs Halpern–Pearl causality tests, and produces human-readable failure explanations |

**Our integration goal:** Run a VirtualHome behavior tree through BTPG, record what happened tick-by-tick, pass that trace to BTRACE, and verify that BTRACE can **autonomously** identify why a mission failed — without being told what fault was injected.

The fault-injection configs exist only as **ground truth for scoring** (`expected_root_cause`). BTRACE never receives them during analysis.

---

## 2. Key Concepts (Glossary)

| Term | Meaning |
|------|---------|
| **Behavior Tree (BT)** | A hierarchical control structure (Sequence, Selector, Action, Condition nodes) that drives robot task execution |
| **Symbolic execution** | Running the BT against a logical world state (a set of predicates like `IsOpen(microwave)`) without Unity physics |
| **Tick** | One step of BT execution — one node becomes active and reports a status |
| **Tick record** | BTRACE's unit of observability: which node ran, its status (RUNNING/SUCCESS/FAILURE), blackboard reads/writes |
| **Structure map** | Static map of all BT leaf nodes (from `tree.btml`) with parent/child relationships and blackboard dependencies |
| **Predicate / condition** | A world fact, e.g. `IsNear(self,microwave)` — conditions check whether a predicate is in the state set |
| **Action** | An executable step, e.g. `Open(microwave)` — mutates the state set when applied |
| **Fault injection (Phase 4B)** | Controlled perturbation of symbolic state or action execution during `execute_bt()` |
| **Ground truth** | The `expected_root_cause` field in a fault JSON — used **after** BTRACE runs to score accuracy |
| **Halpern–Pearl (HP)** | Formal causality test (Step 4) — asks: "If this node had succeeded, would the mission outcome change?" |
| **MERIT score** | Step 6 composite quality score for the explanation (0.0–1.0) |
| **Observability comparison** | Baseline vs fault-run delta (tick count, causal edges, etc.) — detects that *something* changed |

---

## 3. Repository Layout

```
RE-BT-Espresso-main/
├── BTPG/                          # Behavior tree planning & VirtualHome env
│   ├── btpg/                      # Core BTPG library (planner, envs, algos)
│   └── test_examples/             # ★ Main entry points for our work
│       ├── main_VH_btrace.py      # Symbolic VH + BTRACE (primary script)
│       ├── run_vh_fault_suite.py  # Automated fault test runner
│       ├── fault_configs/         # JSON fault definitions (14 files)
│       ├── tree.btml              # Generated behavior tree (from planner)
│       └── btrace_outputs/vh/     # All analysis artifacts
│
├── coral_pipeline/                # BTRACE / CORAL explainability pipeline
│   └── btrace/
│       ├── runner.py              # Core 7-step pipeline orchestrator
│       ├── step1_tick_capture/    # Tick ingestion
│       ├── step2_temporal_analysis/
│       ├── step3_causal_graph/
│       ├── step4_causality_testing/  # Halpern–Pearl
│       ├── step5_explanation/     # Deterministic explainer + LLM report
│       ├── step6_merit/
│       ├── step7_visualizer/      # HTML replay
│       └── integrations/btpg/     # BTPG-specific adapters & fault injection
│
└── README.md                      # Original RE-BT-Espresso paper repo
```

---

## 4. End-to-End Architecture

```mermaid
flowchart TB
    subgraph Planning["BTPG Planning"]
        G[Goal string] --> P[BTPlannerInterface.process]
        P --> BTML[tree.btml]
    end

    subgraph Execution["Symbolic Execution"]
        BTML --> EB[execute_bt]
        EB --> ST[state set / predicates]
        EB --> FH[fault hook Phase 4B optional]
        EB --> AD[BTPGSymbolicTickAdapter]
        AD --> TR[tick_records]
    end

    subgraph BTRACE["BTRACE Pipeline (blind to faults)"]
        TR --> S1[Step 1: Tick capture]
        SM[structure_map from BTML] --> S3
        S1 --> S2[Step 2: Temporal analysis]
        S2 --> S3[Step 3: Causal graph]
        S3 --> S4[Step 4: Halpern–Pearl]
        S4 --> S5[Step 5: Explanation + LLM]
        S5 --> S6[Step 6: MERIT score]
        S5 --> S7[Step 7: HTML replay]
    end

    subgraph Evaluation["Evaluation (after BTRACE)"]
        S5 --> MAT[baseline / fault matrix]
        FH --> MAT
        MAT --> COMP[observability comparison]
        MAT --> SUITE[fault_suite summary]
    end

    FH -.->|"never fed to BTRACE"| BTRACE
```

**Critical separation:** The fault hook and BTRACE adapter are two independent channels inside `execute_bt()`. BTRACE only sees the **observable consequences** in tick records.

---

## 5. The VirtualHome Test Mission

### Goal (fixed in `main_VH_btrace.py`)

```
IsSwitchedOn_tv & IsSwitchedOn_computer & IsIn_cutlets_microwave & IsClose_microwave
```

**Plain language:** Turn on the TV and computer, put cutlets in the microwave, and close the microwave door.

**Key objects:** `tv`, `computer`, `cutlets`, `microwave`

### Baseline execution path (no fault)

When the mission succeeds, the symbolic planner executes approximately this action sequence:

| Transition | Action | Effect on state |
|------------|--------|-----------------|
| 0 | `Walk(microwave)` | +`IsNear(self,microwave)` |
| 1 | `Open(microwave)` | +`IsOpen(microwave)`, −`IsClose(microwave)` |
| 2 | `Walk(cutlets)` | +`IsNear(self,cutlets)` |
| 3 | `LeftGrab(cutlets)` | +`IsLeftHolding(self,cutlets)` |
| 4 | `Walk(microwave)` | near microwave again |
| 5 | `LeftPutIn(cutlets,microwave)` | +`IsIn(cutlets,microwave)` |
| 6 | `Close(microwave)` | +`IsClose(microwave)`, −`IsOpen(microwave)` |
| 7 | `Walk(tv)` | +`IsNear(self,tv)` |
| 8 | `SwitchOn(tv)` | +`IsSwitchedOn(tv)` |
| 9 | `Walk(computer)` | +`IsNear(self,computer)` |
| 10 | `SwitchOn(computer)` | +`IsSwitchedOn(computer)` |
| 11 | Goal check | SUCCESS |

**Baseline metrics (fault suite run 2026-06-07):**

| Metric | Value |
|--------|-------|
| Mission outcome | SUCCESS |
| Tick count | 12 |
| Unique nodes observed | 11 |
| Structure map nodes | 33 |
| MERIT score | 1.0 |
| Causal edges | 0 |
| Provenance edges | 11 |

---

## 6. How BTRACE Works (Steps 0–7)

BTRACE is implemented in `coral_pipeline/btrace/runner.py` (base) and `coral_pipeline/btrace/integrations/provenance_runner.py` (BTPG integration with provenance edges).

| Step | Name | What it does |
|------|------|--------------|
| **0** | Metadata | Run context: goal, timestamp, paths |
| **1** | Tick capture | Ingests `TickRecord` list + structure map |
| **2** | Temporal analysis | Detects patterns and changepoints in execution |
| **3** | Causal graph | Collects FAILURE events, injects blocked siblings, builds directed graph with structural-block and data-dependency edges |
| **4** | Causality testing | Halpern–Pearl actual-cause tests on each failure candidate; counterfactual intervention |
| **5** | Explanation | Deterministic root-cause selection from HP results; optional LLM narrative report |
| **6** | MERIT | Composite scoring of explanation quality |
| **7** | Visualizer | Interactive HTML replay (`step7_replay_structure.html`) |

### Root cause assignment logic (Step 5)

BTRACE assigns a root cause **only** when Step 4 marks at least one node as `is_actual_cause=True`. The explainer picks the highest-responsibility confirmed cause. If no node passes Halpern–Pearl, `root_cause` is `null` even if the mission clearly failed.

### Mission outcome logic (Step 5 vs Step 4)

- **Step 5 explainer:** Checks the **last tick** for any Action/Condition with status `FAILURE` → declares mission FAILURE.
- **Step 4 Halpern–Pearl:** Uses `recompute_mission_outcome()` which looks for an **inferred root node** in the last tick. When no explicit BT root appears in tick records, it infers root as the **most frequently observed node** in the trace.

This difference causes some failures to be detected in Step 5 but not confirmed as causally attributable in Step 4.

---

## 7. BTPG ↔ BTRACE Integration

### Entry point: `main_VH_btrace.py`

Location: `BTPG/test_examples/main_VH_btrace.py`

**Flow:**
1. Set up VirtualHome environment (headless by default — no Unity)
2. Plan BT from goal → write `tree.btml`
3. Build `structure_map` from BTML
4. Run `execute_bt()` with:
   - `symbolic_execute_hook` = `BTPGSymbolicTickAdapter` (records ticks for BTRACE)
   - `symbolic_state_fault_hook` = optional Phase 4B fault hook
5. Run `ProvenanceBTRACERunner().run(tick_records, structure_map)`
6. Write step artifacts to `btrace_outputs/vh/`
7. Build evaluation matrix rows (`btpg_vh_baseline_matrix.json` or `btpg_vh_fault_matrix.json`)

### Tick adapter: `BTPGSymbolicTickAdapter`

Location: `coral_pipeline/btrace/integrations/btpg/btpg_trace_adapter.py`

**Callbacks wired into `execute_bt()`:**

| Callback | When | What BTRACE sees |
|----------|------|------------------|
| `on_after_cost_tick` | After each BT node tick | Node name + RUNNING status + blackboard state |
| `on_after_state_transition` | After action effects applied | Blackboard delta (predicate adds/removes) |
| `on_abort_failure` | When `block_action` aborts execution | Synthetic FAILURE tick for the blocked action |

### The `on_abort_failure` fix (implemented)

**Problem (before fix):** `block_action` faults called `break` inside `execute_bt()` after the adapter had already logged the action as RUNNING. BTRACE never saw a FAILURE event, so it reported SUCCESS.

**Fix (two files):**

1. `BTPG/btpg/algos/bt_planning/bt_planner_interface.py` — calls `_hook("on_abort_failure", ...)` before breaking on abort.
2. `coral_pipeline/btrace/integrations/btpg/btpg_trace_adapter.py` — `on_abort_failure()` appends a synthetic `TickRecord` with `status=FAILURE` for the blocked action.

BTRACE still receives **no fault metadata** — only the observable FAILURE tick.

---

## 8. Fault Injection System (Phase 4B)

Location: `coral_pipeline/btrace/integrations/btpg/fault_injection.py`

### Activation

```bash
export BTPG_BTRACE_ADAPTER=1
export BTPG_BTRACE_FAULT_CONFIG=fault_configs/vh_block_open_microwave.json
python main_VH_btrace.py
```

Fault config is loaded once per run. It does **not** modify `tree.btml`. The BT is replanned fresh each run. Unset `BTPG_BTRACE_FAULT_CONFIG` for a clean baseline.

### Supported fault types

| `fault_type` | JSON fields | Behavior |
|--------------|-------------|----------|
| `block_action` | `action` | When the named action executes: revert state to pre-action, return `abort_failure`, stop `execute_bt`. Adapter records synthetic FAILURE via `on_abort_failure`. |
| `remove_predicate` | `predicate`, `tick` | At the given transition index, remove a predicate from the live state set. Execution continues until the planner hits a precondition failure. |

### Fault application report

After `execute_bt()`, the hook report is classified:

| `fault_effect` | Meaning |
|----------------|---------|
| `blocked_action_abort` | `block_action` successfully blocked the target action |
| `remove_predicate_applied` | Predicate was present and removed |
| `no_op_missing_predicate` | Predicate was not in state at that tick — fault had no effect |
| `no_op_action_not_seen` | Named action never appeared in the execution path |
| `no_op_tick_not_reached` | Execution ended before the configured tick |

### What BTRACE does NOT receive

Fault config fields (`fault_type`, `action`, `predicate`, `expected_root_cause`) are stamped into output JSON **metadata** by `main_VH_btrace.py` **after** BTRACE finishes. They appear under `metadata.phase4b_fault` in step JSON files for human evaluation only.

---

## 9. Evaluation & Fault Suite (Phases 4A and 4C-lite)

### Phase 4A — Baseline / fault matrix rows

Location: `coral_pipeline/btrace/integrations/evaluation/baseline_matrix.py`

Each run produces one row with: mission outcome, tick count, causal edges, MERIT, root cause, `root_cause_match` (vs `expected_root_cause`), fault application fields.

### Phase 4C-lite — Automated fault suite

Location: `BTPG/test_examples/run_vh_fault_suite.py`

**Procedure:**
1. Run baseline (no `BTPG_BTRACE_FAULT_CONFIG`)
2. Run each JSON in `fault_configs/` sequentially
3. Compare each fault run against baseline (observability comparison)
4. Write aggregate results to `btrace_outputs/vh/fault_suite/`

**Scoring fields:**

| Field | Meaning |
|-------|---------|
| `fault_applied` | Did the fault hook actually mutate execution? |
| `mission_outcome` | What BTRACE determined (SUCCESS / FAILURE) |
| `root_cause_match` | Does BTRACE's `actual_root_cause` equal `expected_root_cause`? |
| `suite_detectable_causal_signal` | Did observability comparison detect meaningful change vs baseline? |

---

## 10. What Has Been Implemented

### Core integration
- [x] Symbolic VirtualHome BT planning and execution via `main_VH_btrace.py`
- [x] `BTPGSymbolicTickAdapter` — tick capture from `execute_bt()` hooks
- [x] `ProvenanceBTRACERunner` — full BTRACE pipeline with provenance edges
- [x] Structure map extraction from `tree.btml`
- [x] Step 0–7 artifact export under `btrace_outputs/vh/`
- [x] Optional LLM report (`OPENAI_API_KEY`)

### Fault injection (Phase 4B / 4B.1)
- [x] `block_action` fault type
- [x] `remove_predicate` fault type
- [x] Fault application report with no-op classification
- [x] Environment variable activation (`BTPG_BTRACE_FAULT_CONFIG`)
- [x] Fault metadata in output JSON (evaluation only, not fed to BTRACE)

### Abort bridge fix
- [x] `on_abort_failure` hook in `bt_planner_interface.py`
- [x] Synthetic FAILURE tick in `btpg_trace_adapter.py`

### Evaluation (Phase 4A / 4C-lite)
- [x] `build_baseline_row()` / `build_fault_experiment_row()`
- [x] Observability comparison (baseline vs fault delta)
- [x] `run_vh_fault_suite.py` orchestrator
- [x] `fault_suite_matrix.json` / `.csv` / `fault_suite_summary.json`

### Fault test configs
- [x] 14 JSON configs in `fault_configs/` (6 block_action positive, 5 remove_predicate positive, 3 negative controls)
- [x] Full fault suite executed successfully (2026-06-07)

### Not in scope of current symbolic + fault work
- [ ] Phase 4B faults in Unity runtime (`main_BT_runtime_btrace.py` uses natural failures only)
- [ ] Fault metadata injected into LLM writer input (LLM only sees BTRACE explanation evidence)
- [ ] Automated fix for late `block_action` root inference
- [ ] Mapping of planner `?fails` anonymous nodes to structure map

---

## 11. Fault Test Cases We Created

All configs live in `BTPG/test_examples/fault_configs/`.

### Category A — Positive `block_action` tests

These block a named action and expect BTRACE to identify that action as root cause.

| File | Action blocked | Expected root cause |
|------|----------------|---------------------|
| `vh_block_walk_microwave.json` | `Walk(microwave)` | `Walk(microwave)` |
| `vh_block_open_microwave.json` | `Open(microwave)` | `Open(microwave)` |
| `vh_block_leftgrab_cutlets.json` | `LeftGrab(cutlets)` | `LeftGrab(cutlets)` |
| `vh_block_leftputin_microwave.json` | `LeftPutIn(cutlets,microwave)` | `LeftPutIn(cutlets,microwave)` |
| `vh_block_close_microwave.json` | `Close(microwave)` | `Close(microwave)` |
| `vh_block_switchon_tv.json` | `SwitchOn(tv)` | `SwitchOn(tv)` |

### Category B — Positive `remove_predicate` tests

These remove a world predicate at a specific transition tick. Expected root cause is the **action that originally established** the predicate (upstream attribution).

| File | Predicate removed | Tick | Expected root cause |
|------|-------------------|------|---------------------|
| `vh_remove_isnear_microwave_t0.json` | `IsNear(self,microwave)` | 0 | `Walk(microwave)` |
| `vh_remove_isnear_cutlets_t2.json` | `IsNear(self,cutlets)` | 2 | `Walk(cutlets)` |
| `vh_remove_isopen_microwave_t3.json` | `IsOpen(microwave)` | 3 | `Open(microwave)` |
| `vh_remove_isleftholding_t4.json` | `IsLeftHolding(self,cutlets)` | 4 | `LeftGrab(cutlets)` |
| `vh_remove_isin_cutlets_after_putin.json` | `IsIn(cutlets,microwave)` | 6 | `LeftPutIn(cutlets,microwave)` |

### Category C — Negative controls (expect no effect)

| File | Fault | Purpose |
|------|-------|---------|
| `vh_block_open_fridge_noop.json` | Block `Open(fridge)` | Fridge not in mission plan → `no_op_action_not_seen` |
| `vh_remove_isopen_fridge_noop.json` | Remove `IsOpen(fridge)` at tick 3 | Fridge never in state → `no_op_missing_predicate` |
| `vh_remove_isopen_microwave_late_tick.json` | Remove `IsOpen(microwave)` at tick 99 | Tick never reached → `no_op_tick_not_reached` |

---

## 12. Fault Suite Results (Full Table)

**Suite summary (`fault_suite_summary.json`, 2026-06-07):**

| Aggregate metric | Value |
|------------------|-------|
| Total configs | 14 |
| Successful runs | 14 |
| Failed runs | 0 |
| Applied faults | 11 |
| No-op faults | 3 |
| Detectable causal signals | 9 |
| Undetectable (vs baseline) | 5 |
| Root cause matches | **3** |
| Root cause mismatches | **8** |
| Root cause match rate (applied faults only) | 27.3% |
| Fault application rate | 78.6% |
| Detectability rate | 64.3% |
| Average MERIT delta vs baseline | −0.01 |
| Average tick delta vs baseline | −3.0 |

### Per-scenario results

| Scenario | Fault type | Applied? | Mission outcome | Actual root cause | Expected root cause | Match? | Ticks | Causal edges | Detectable signal? |
|----------|------------|----------|-----------------|-------------------|---------------------|--------|-------|--------------|-------------------|
| `vh_symbolic_default` | none | — | SUCCESS | — | — | — | 12 | 0 | — |
| `vh_block_walk_microwave` | block_action | ✅ | FAILURE | **Walk(microwave)** | Walk(microwave) | ✅ | 2 | 31 | ✅ |
| `vh_block_open_microwave` | block_action | ✅ | FAILURE | **Open(microwave)** | Open(microwave) | ✅ | 3 | 53 | ✅ |
| `vh_block_leftgrab_cutlets` | block_action | ✅ | FAILURE | **LeftGrab(cutlets)** | LeftGrab(cutlets) | ✅ | 5 | 48 | ✅ |
| `vh_block_leftputin_microwave` | block_action | ✅ | FAILURE | — | LeftPutIn(cutlets,microwave) | ❌ | 7 | 79 | ✅ |
| `vh_block_close_microwave` | block_action | ✅ | FAILURE | — | Close(microwave) | ❌ | 8 | 47 | ✅ |
| `vh_block_switchon_tv` | block_action | ✅ | FAILURE | — | SwitchOn(tv) | ❌ | 10 | 83 | ✅ |
| `vh_block_open_fridge_noop` | block_action | ❌ no-op | SUCCESS | — | — | — | 12 | 0 | ❌ |
| `vh_remove_isnear_microwave_t0` | remove_predicate | ✅ | SUCCESS | — | Walk(microwave) | ❌ | 13 | 0 | ❌ |
| `vh_remove_isnear_cutlets_t2` | remove_predicate | ✅ | SUCCESS | — | Walk(cutlets) | ❌ | 13 | 0 | ❌ |
| `vh_remove_isopen_microwave_t3` | remove_predicate | ✅ | FAILURE | — | Open(microwave) | ❌ | 5 | 0 | ✅ |
| `vh_remove_isleftholding_t4` | remove_predicate | ✅ | FAILURE | — | LeftGrab(cutlets) | ❌ | 6 | 0 | ✅ |
| `vh_remove_isin_cutlets_after_putin` | remove_predicate | ✅ | SUCCESS | — | LeftPutIn(cutlets,microwave) | ❌ | 18 | 0 | ✅ |
| `vh_remove_isopen_fridge_noop` | remove_predicate | ❌ no-op | SUCCESS | — | — | — | 12 | 0 | ❌ |
| `vh_remove_isopen_microwave_late_tick` | remove_predicate | ❌ no-op | SUCCESS | — | — | — | 12 | 0 | ❌ |

### Results by category

**✅ Root cause correctly identified (3/14):**
- Early/mid `block_action` aborts where the blocked action is the most frequent node in a short trace: `Walk(microwave)`, `Open(microwave)`, `LeftGrab(cutlets)`.

**⚠️ Failure detected but root cause NOT identified (5/14):**
- Late `block_action` aborts: `Close(microwave)`, `LeftPutIn(cutlets,microwave)`, `SwitchOn(tv)` — mission FAILURE yes, HP root cause null.
- `remove_predicate` with mission FAILURE: `vh_remove_isopen_microwave_t3`, `vh_remove_isleftholding_t4` — planner emits anonymous `?fails` node not in structure map.

**⚠️ Fault applied but mission still SUCCESS (3/14):**
- `vh_remove_isnear_microwave_t0`, `vh_remove_isnear_cutlets_t2`, `vh_remove_isin_cutlets_after_putin` — symbolic planner recovered/replanned; fault mutated state but did not terminate the mission.

**✅ Negative controls behaved correctly (3/14):**
- All three no-op configs: fault not applied, mission SUCCESS, no false root cause.

---

## 13. Where the Pipeline Is Lacking

This section documents **observed gaps** from the fault suite. These are analysis limitations, not faults in the injection machinery itself.

### Gap 1 — Late `block_action`: failure detected, root cause not confirmed

**Affected tests:** `vh_block_close_microwave`, `vh_block_leftputin_microwave`, `vh_block_switchon_tv`

**Symptoms:**
- `mission_outcome = FAILURE` ✅
- `causal_edge_count` high (47–83) ✅
- `root_cause = null`, `root_cause_match = false` ❌
- `suite_detectable_causal_signal = true` (tick count changed vs baseline)

**Root cause mechanism:**
Halpern–Pearl's `recompute_mission_outcome()` infers the mission root as the **most frequently observed node** in the tick trace when no explicit BT root composite appears in tick records. In short abort traces (2–5 ticks), the blocked action is often the most frequent node → counterfactual intervention succeeds → root cause confirmed.

In longer traces (7–10 ticks), `Walk(microwave)` appears twice and wins the frequency tie over `Close(microwave)` / `LeftPutIn` / `SwitchOn(tv)`. The counterfactual "fix the blocked action → mission SUCCESS" test fails AC2 even though the blocked action genuinely caused the abort.

**Evidence pattern:**

| Config | Ticks | Provenance edges | Root match |
|--------|-------|------------------|------------|
| block_open_microwave | 3 | 0 | ✅ |
| block_walk_microwave | 2 | 0 | ✅ |
| block_leftgrab_cutlets | 5 | 0 | ✅ |
| block_close_microwave | 8 | 6 | ❌ |
| block_leftputin_microwave | 7 | 3 | ❌ |
| block_switchon_tv | 10 | 7 | ❌ |

---

### Gap 2 — `remove_predicate`: anonymous `?fails` node invisible to BTRACE

**Affected tests:** `vh_remove_isopen_microwave_t3`, `vh_remove_isleftholding_t4`

**Symptoms:**
- `fault_applied = true` ✅
- `mission_outcome = FAILURE` ✅
- `causal_edge_count = 0` ❌
- `causality_results = []` ❌
- `root_cause = null` ❌

**Root cause mechanism:**
When a removed predicate causes the symbolic planner to fail, the planner emits a generic failure node named `?fails` (Condition type). The failure collector in Step 3 only collects nodes that exist in `structure_map`:

```
if ev.node_name not in structure_map: continue
```

`?fails` is skipped → no failure candidates → Halpern–Pearl has nothing to test → no root cause.

**Example from tick records (`vh_remove_isopen_microwave_t3`):**
```json
{
  "tick": 4,
  "node_events": [{
    "node_name": "?fails",
    "node_type": "Condition",
    "status": "FAILURE"
  }]
}
```

---

### Gap 3 — `remove_predicate`: fault applied but planner recovers

**Affected tests:** `vh_remove_isnear_microwave_t0`, `vh_remove_isnear_cutlets_t2`, `vh_remove_isin_cutlets_after_putin`

**Symptoms:**
- `fault_applied = true` ✅
- `mission_outcome = SUCCESS` (same as baseline)
- Tick count **increased** (13–18 vs 12 baseline) — extra replanning steps
- No root cause (nothing failed)

**Root cause mechanism:**
Removing a navigation or state predicate does not always make the mission unreachable. The symbolic BT continues executing and may re-establish preconditions or find an alternate path. These are valid "non-fatal fault" scenarios — the fault injection worked, but the test expectation (mission FAILURE) was not met.

---

### Gap 4 — Explainer vs Halpern–Pearl inconsistency

Step 5 declares FAILURE when **any** Action/Condition in the last tick has status FAILURE.

Step 4 requires a confirmed `is_actual_cause` node via counterfactual intervention using a different mission-outcome function.

Result: The pipeline can report `mission_outcome=FAILURE` with `root_cause=null` and `chain_len=0`. The LLM report (when enabled) then states failure occurred but provides no root cause or causal chain.

---

### Gap 5 — LLM report does not receive fault context

The LLM writer (`llm_report_writer.py`) receives only `MissionExplanation` and `PipelineContext`. Phase 4B fault metadata is written to JSON file metadata **after** BTRACE completes but is **not** passed to the LLM. The LLM strictly reports only what BTRACE detected — it cannot mention injected faults even as supplementary context.

---

### Gap 6 — `expected_root_cause` label mismatch for `remove_predicate`

For `remove_predicate` tests, `expected_root_cause` points to the **upstream establishing action** (e.g. `Open(microwave)` for removing `IsOpen(microwave)`). Even if BTRACE worked perfectly, the observable failure node may be `?fails` or a downstream action — not the establishing action. Strict string match will fail unless upstream provenance attribution is implemented.

---

### Summary: pipeline capability matrix

| Capability | Status |
|------------|--------|
| Run symbolic VH BT + BTRACE | ✅ Working |
| Inject faults without modifying BT file | ✅ Working |
| Fault no-op detection | ✅ Working |
| Detect mission FAILURE (Step 5) for early block_action | ✅ Working |
| Detect mission FAILURE for remove_predicate (?fails) | ✅ Working |
| Identify root cause (HP) for early block_action (≤5 ticks) | ✅ Working (3/6 block tests) |
| Identify root cause (HP) for late block_action (≥7 ticks) | ❌ Not working |
| Identify root cause for remove_predicate failures | ❌ Not working |
| Distinguish fatal vs recoverable predicate removal | ⚠️ Partial (detectable signal yes, no dedicated category) |
| LLM report names root cause autonomously | ⚠️ Only when HP confirms a cause |
| Unity runtime fault injection | ❌ Not implemented (symbolic only) |

---

## 14. How to Run Everything

### Prerequisites

```bash
cd RE-BT-Espresso-main
python -m venv .venv
source .venv/bin/activate
pip install -e BTPG/
pip install -r coral_pipeline/requirements.txt   # if present
```

Ensure `coral_pipeline` is on `PYTHONPATH` (scripts add it automatically when `BTPG_BTRACE_ADAPTER=1`).

### Baseline run (no fault)

```bash
cd BTPG/test_examples
export BTPG_BTRACE_ADAPTER=1
python main_VH_btrace.py
```

Outputs: `btrace_outputs/vh/btpg_vh_baseline_matrix.json` and step artifacts.

### Single fault run

```bash
cd BTPG/test_examples
export BTPG_BTRACE_ADAPTER=1
BTPG_BTRACE_FAULT_CONFIG=fault_configs/vh_block_open_microwave.json python main_VH_btrace.py
```

Or scoped inline (recommended — no env carry-over):

```bash
BTPG_BTRACE_ADAPTER=1 BTPG_BTRACE_FAULT_CONFIG=fault_configs/vh_block_open_microwave.json python main_VH_btrace.py
```

### Full fault suite (all 14 configs + baseline)

```bash
cd BTPG/test_examples
source ../../.venv/bin/activate
python run_vh_fault_suite.py
```

Results: `btrace_outputs/vh/fault_suite/fault_suite_summary.json` and `fault_suite_matrix.csv`.

### Optional LLM report

```bash
export OPENAI_API_KEY=sk-...
export BTPG_BTRACE_ADAPTER=1
python main_VH_btrace.py
```

Generates `btrace_outputs/vh/btpg_vh_step5_llm_report.md`.

### View replay

Open in a browser:

```
btrace_outputs/vh/btpg_vh_step7_replay_structure.html
```

---

## 15. Output Artifacts Reference

### Per-run outputs (`btrace_outputs/vh/`)

| File | Contents |
|------|----------|
| `btpg_vh_step0_metadata.json` | Run metadata |
| `btpg_vh_step1_tick_capture.json` | Raw tick records |
| `tick_records.json` | Tick records (copy) |
| `structure_map.json` | BT node structure |
| `btpg_vh_step2_temporal_analysis.json` | Patterns, changepoints |
| `btpg_vh_step3_causal_graph.json` | Failure nodes, graph edges |
| `btpg_vh_step4_causality_testing.json` | Halpern–Pearl results |
| `btpg_vh_step5_explanation.json` | Mission explanation |
| `btpg_vh_step5_llm_report.md` | LLM narrative (if API key set) |
| `btpg_vh_step6_merit.json` | MERIT score breakdown |
| `btpg_vh_step7_replay_structure.html` | Interactive replay |
| `btpg_vh_baseline_matrix.json` | Evaluation row (no fault) |
| `btpg_vh_fault_matrix.json` | Evaluation row (fault run) |
| `btpg_vh_observability_comparison.json` | Baseline vs fault delta |

### Fault suite outputs (`btrace_outputs/vh/fault_suite/`)

| File | Contents |
|------|----------|
| `fault_suite_summary.json` | Aggregate counts and rates |
| `fault_suite_matrix.json` | Full per-scenario rows + nested fault run payloads |
| `fault_suite_matrix.csv` | Flat CSV for spreadsheet analysis |

---

## 16. Important Design Rules

1. **BTRACE is blind to faults.** Fault configs are ground truth for evaluation only. Never pass `phase4b_fault` into the BTRACE runner or LLM evidence payload if the goal is autonomous diagnosis.

2. **One fault per run.** Set `BTPG_BTRACE_FAULT_CONFIG` for a single invocation; unset for baseline. The BTML file is regenerated each run unaffected by fault configs.

3. **Symbolic vs Unity are separate paths.**
   - `main_VH_btrace.py` — symbolic ticks, supports Phase 4B faults.
   - `main_BT_runtime_btrace.py` — Unity runtime ticks, no Phase 4B faults.

4. **A fault can apply without causing mission failure.** Always check both `fault_applied` and `mission_outcome`.

5. **Mission FAILURE ≠ root cause found.** Step 5 and Step 4 use different outcome logic. Check `root_cause_match` separately.

6. **Negative controls are essential.** Include no-op configs to verify the suite does not false-positive on unchanged runs.

---

## Appendix A — Example Fault Config

```json
{
  "scenario_name": "vh_block_open_microwave",
  "fault_type": "block_action",
  "action": "Open(microwave)",
  "expected_root_cause": "Open(microwave)"
}
```

```json
{
  "scenario_name": "vh_remove_isopen_microwave_t3",
  "fault_type": "remove_predicate",
  "predicate": "IsOpen(microwave)",
  "tick": 3,
  "expected_root_cause": "Open(microwave)"
}
```

---

## Appendix B — Execution Hook Order (for debugging)

Inside `execute_bt()` for each action step:

```
1. cost_tick()                     → val, obj (planner selects next node)
2. on_after_cost_tick()            → BTRACE records RUNNING tick
3. state_transition()              → apply action effects to state
4. symbolic_state_fault_hook()     → Phase 4B: mutate state OR abort_failure
   └─ if abort_failure:
        on_abort_failure()        → BTRACE records synthetic FAILURE tick
        break (exit loop)
5. on_after_state_transition()     → BTRACE records blackboard delta
6. cost_tick() for next step ...
```

---

## Appendix C — Key Source Files

| File | Purpose |
|------|---------|
| `BTPG/test_examples/main_VH_btrace.py` | Main entry point |
| `BTPG/test_examples/run_vh_fault_suite.py` | Fault suite orchestrator |
| `BTPG/btpg/algos/bt_planning/bt_planner_interface.py` | `execute_bt()` + abort hook |
| `coral_pipeline/btrace/integrations/btpg/btpg_trace_adapter.py` | Tick adapter + `on_abort_failure` |
| `coral_pipeline/btrace/integrations/btpg/fault_injection.py` | Phase 4B fault hooks |
| `coral_pipeline/btrace/integrations/provenance_runner.py` | BTPG BTRACE runner |
| `coral_pipeline/btrace/step4_causality_testing/halpern_pearl.py` | HP causality tester |
| `coral_pipeline/btrace/step5_explanation/explainer.py` | Root cause selection |
| `coral_pipeline/btrace/step3_causal_graph/failure_collector.py` | FAILURE event collection |
| `coral_pipeline/btrace/integrations/evaluation/baseline_matrix.py` | Matrix row builder |
| `coral_pipeline/btrace/integrations/evaluation/fault_suite.py` | Suite aggregation |

---

*This document was generated from the implemented codebase and the fault suite run of 2026-06-07. It describes the system as built — not a planned future state.*
