# Benchmark experiment overview

This note explains the stored BTRACE / KIOS experiments in plain language: what an environment is, which behavior trees exist, how scenarios and repairs sit on disk, and which frozen pools you treat as benchmarks.

Root for almost all frozen artifacts: `coral_pipeline/btrace_outputs/`.

---

## 1. What you are looking at

A **scenario** is one planted failure: a clean behavior tree (BT), an initial world state, a mutation or runtime fault, a failed run, and (usually) a frozen BTRACE diagnosis.

**BTRACE** reads the failed execution and writes a **causal diagnosis package** (JSON). It does not rewrite the tree for deployment.

**KIOS** is the downstream repair system. In repair studies it receives the diagnosis package (or weaker guidance) and proposes a new BT JSON. Repair success and diagnosis correctness stay separate scores.

---

## 2. Environments (assembly domains)

“Environment” here means the **assembly domain**: objects, tools, and world predicates the BT must establish. All main benchmarks use the **KIOS symbolic assembly** stack (blackboard world state + action contracts). PyBullet demos (for example peg/slot) sit outside the paper freeze pools.

There are **four** assembly topologies that appear across benchmarks:

| Topology (human name) | Typical tree IDs | What the mission does |
|----------------------|------------------|------------------------|
| Lamp | `LAMP_ITERATIVE_RECORD_0` | Screw / place lamp parts with tool changes |
| Chair screw-nut | `G2_TREE_CHAIR`, `P6_TREE_CHAIR`, KR/E chair lineage | Equip gripper, pick, screw nut to bolt |
| Gear insert | `G2_TREE_GEARSET`, `P6_TREE_GEAR` | Change tool, pick shaft, insert into gear base |
| Place shade | `G2_TREE_PLACE`, `P6_TREE_PLACE`, holdout `lamp_place_shade` | Place shade / related place sequence |

Each scenario stores an **initial world** (predicates true at tick 0) plus optional **runtime faults** (block an action, null-effect, mid-run predicate removal). The world is not a second simulator: it is the symbolic blackboard the BT reads and writes.

---

## 3. Behavior trees you will see

A BT is a JSON tree of Sequence / Selector / Action / precondition nodes. Benchmarks reuse a small set of **clean reference trees**, then apply one frozen mutation (or leave the tree unchanged and inject a runtime fault).

**Clean families (conceptual):**

- 1 lamp tree (12 Lamp fault variants)
- 3 cross-BT trees: chair, gear, place (G2/G3 and P6 builds)
- 1 chair repairable lineage for KR / Evidence D (BT03–BT10 faults; BT01/BT02 are healthy controls, not diagnosis rows)

**Holdout HO01–HO21** rebuilds faults on three topologies: gear insert (9), chair screw-nut (4), place shade (8). Holdout trees do **not** reuse Lamp / G3 / P6 / KR / E instance IDs.

---

## 4. Fault taxonomy (how scenarios are labeled)

Every mapped historical scenario sits in exactly one of **five families**:

1. `RUNTIME_BEHAVIOR` (execution block, null effect, mid-run state loss)
2. `DEPENDENCY` (missing producer, missing prerequisite subtree, blocking precondition)
3. `SEMANTIC` (wrong action / substitution, wrong parameter binding)
4. `STRUCTURAL` (child order swap, reparent, control-flow type change)
5. `INITIAL_STATE` (wrong or missing world at t=0)

Operators such as `delete_subtree`, `swap_children`, `substitute_param`, `replace_action`, `insert_precondition`, `wrong_initial_hold`, `identity` (+ runtime fault), `reparent_subtree*`, `change_control_flow_*` plant those families.

---

## 5. The frozen pools (what “the benchmark” means)

Do not mix these denominators. Each pool answers a different question.

### A. Historical taxonomy inventory (42 unique)

Used to freeze the fault taxonomy (`FAULT_TAXONOMY_FREEZE.md`).

| Dataset ID | Count | Role |
|------------|------:|------|
| `LAMP_SAME_BENCHMARK_v1` | 12 | Development / historical |
| `G3_CROSS_BT_BENCHMARK` | 12 | Development / cross-BT |
| `P6_INDEPENDENT_VALIDATION` | 8 | Independent diagnosis |
| `KIOS_REPAIRABLE_BT10_V1` (KR) | 8 | Independent chair repairable set |
| `INDEPENDENT_E2E_BT10_V1` Evidence D (BT08, BT09 only) | 2 | Supplementary runtime (BT03–07, BT10 dropped as KR duplicates) |

Package rows before dedup: **48**. Unique after dropping 6 Evidence D duplicates: **42**.

Strict independent diagnosis core often cited as **P6 + KR = 16**.

### B. Final untouched holdout (21)

`final_holdout/` → HO01–HO21. Built without running BTRACE during construction. Disjoint from the 42 instance IDs. Primary frozen evaluation of strengthened BTRACE after taxonomy freeze.

Per scenario you typically find:

```
btrace_outputs/final_holdout/scenarios/HOxx/
  clean/HOxx_clean.json
  faulty/HOxx_faulty.json
  oracle/HOxx_oracle.json
```

After BTRACE exposure, results land under:

```
btrace_outputs/final_holdout/results/raw_btrace/HOxx/
  step1_… through step16_final_causal_diagnosis.json
  pipeline_index.json
```

### C. RQ4 / P7 repair pool (18)

Same 18 identities as `p7_selected_scenarios.json`. RQ4 runners reuse this set. Composition:

| Source | Count | IDs (sketch) |
|--------|------:|--------------|
| P6 | 7 | `p6_chair_*`, `p6_gear_*`, `p6_place_*` |
| G2/G3 | 5 | `g2_chair_02/04`, `g2_gear_01/02`, `g2_place_04` |
| Lamp | 3 | `insert_blocking_precondition`, `block_pick_up`, `null_effect_screw` |
| P0 (post-G3 validation) | 3 | `p0_chair_03`, `p0_gear_03`, `p0_place_03` |

This pool is **not** a strict subset of the 42 (P0 is outside the taxonomy inventory). It **is** disjoint from HO01–HO21.

Repair eval uses **3 LLM repetitions per arm** → 54 outputs per arm on P7.

### D. Other stored tracks (do not pool casually)

- **P8 / P8.5**: smaller structural-guidance repair study
- **KR / Evidence D / E repair trials**: chair family end-to-end repair
- **GF1–GF6**: prospective gap-fill (protocol); check freeze status before counting as primary
- **Peg/slot demos**: illustrative captures under `peg_slot_demo/captures/`; not the paper freeze denominator

---

## 6. How each scenario is stored (diagnosis side)

Think of four layers.

**1. Definition / oracle**

- Clean BT JSON  
- Faulty BT JSON (or same tree + runtime fault config)  
- Initial world JSON  
- Oracle: planted family, mutation operator, causal subject, failed node  

**2. Failed execution**

- Tick / trace capture used as BTRACE input  

**3. BTRACE pipeline artifacts** (holdout example)

Numbered `step*.json` files: gaps → hypotheses → counterfactuals → AC checks → ledger → replay → escalation → **final diagnosis**. The machine-facing handoff to repair is a **CausalDiagnosisPackage** (confirmed / possible / excluded candidates, intervention kinds, repairability such as `DIRECTLY_REPAIRABLE`, `REPAIR_HINT_ONLY`, `COUNTERFACTUAL_ONLY`).

**4. Scoring tables**

CSV/JSON summaries under `final_holdout/results/`, `paper_extraction/`, baselines parity files. Those scores never rewrite the oracle.

---

## 7. How repair is stored

Repair studies keep **diagnosis packages separate from repaired trees**.

- **Guidance in:** frozen diagnosis package (or arm-specific weaker guidance: failed node only, oracle, etc.).
- **Guidance out:** KIOS returns a proposed `behavior_tree` JSON (plus attempt logs).
- **Contract objects** (see `btrace/integrations/kios_repair/dto.py`):
  - `CausalDiagnosisPackage` — diagnosis handoff  
  - `RepairProposal` — proposed tree, operations, fingerprints  
  - `RepairValidationResult` — mission success / failure after re-execution  

**P7 / RQ4 on disk (typical):**

- Manifest: `baselines/p7_multifamily_btrace_kios_repair_evaluation/p7_selected_scenarios.json`
- Aggregate: `p7_results.json`
- Per-attempt stream: `p7_attempts.jsonl` (and related audit JSON)
- RQ4 runner output root: `btrace_outputs/final_rq4_kios/` when that track is executed

A repaired tree is a **new JSON BT**. The study stores whether that tree is valid, whether the mission succeeds under the same world/fault setting, and whether the edit matches the oracle causal intent. Mission success alone does not prove causal diagnosis was correct.

---

## 8. Minimal map of where to open files

| Need | Path |
|------|------|
| Taxonomy freeze + 42 composition | `btrace_outputs/paper_evaluation_redesign/FAULT_TAXONOMY_FREEZE.md` |
| Full 48-row table | `btrace_outputs/paper_evaluation_redesign/master_scenario_table.csv` |
| Protocol roles (dev / primary / repair) | `btrace_outputs/paper_evaluation_redesign/FINAL_EXPERIMENTAL_PROTOCOL.md` |
| Holdout design | `btrace_outputs/final_holdout/HOLDOUT_DESIGN.md` |
| Holdout scenarios + oracles | `btrace_outputs/final_holdout/scenarios/`, `HOLDOUT_SCENARIOS.json` |
| Holdout BTRACE runs | `btrace_outputs/final_holdout/results/raw_btrace/` |
| P7/RQ4 18-scenario list | `baselines/p7_multifamily_btrace_kios_repair_evaluation/p7_selected_scenarios.json` |
| Algorithm freeze note | `btrace_outputs/btrace_strengthening/final_algorithm_freeze/FINAL_STRENGTHENED_BTRACE.md` |

---

## 9. One-page mental model

```
Environment (lamp / chair / gear / place world)
    └── Clean BT
            └── Plant fault (tree edit or runtime fault)
                    └── Failed run + oracle
                            ├── BTRACE → diagnosis package (JSON)
                            └── KIOS (repair studies) → repaired BT JSON
                                    └── Re-run mission → validate
```

**Counts to remember:** 4 topologies · 5 fault families · 42 unique historical scenarios · 21 holdout · 18 repair-pool scenarios · diagnosis packages and repaired trees stored as separate JSON artifacts under `btrace_outputs/`.
