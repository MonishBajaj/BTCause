# BTCause / BTRACE — self-contained final package

This directory is a **trimmed, runnable slice** of the full repo: only the code, BT fixtures, VirtualHome examples, prior runs, and **summary experiment results** needed for the pipelines we actually use.

**Not moved out of the original repo** — this is a copy under `final/`. The parent tree is unchanged.

## What is included

| Area | Path | Purpose |
|------|------|---------|
| BTRACE core | `coral_pipeline/btrace/` | Steps 0–16, KIOS + **BTPG/VirtualHome** integrations |
| BT registry | `coral_pipeline/bt_registry/` | Optional plan store / candidate discovery |
| Registry loop | `coral_pipeline/integration/kios_registry_loop/` | KIOS provision → diagnose → repair → persist |
| Hero dry-run | `coral_pipeline/hero_swarm_demo/` | Kinematic unicycle plant + stages 1–6 |
| Peg/slot | `coral_pipeline/peg_slot_demo/` + `mock_mios/` | PyBullet assembly plant (code + config; large captures omitted) |
| KIOS symbolic | `kios-main/kios_bt_planning/` + `data/world_definition.json` | Symbolic BT runner |
| KIOS repair prompts | `kios-main/data/prompts/iterative_standalone/` | ICL few-shot repair prompt pack |
| Clean KIOS BTs | `kios-main/experiments/{chair,gearset1,lamp}/…` | 3 reference trees (+ lamp place jsonl) |
| **VirtualHome** | `BTPG/btpg/` + `BTPG/test_examples/` | Planner, VH env, fault configs, entry scripts |
| **Prior VH runs** | `BTPG/test_examples/btrace_outputs/` | `vh`, `vh_1`, `vh_2`, `vh_runtime_*`, `vh_generic_live*`, fault_suite matrices |
| **KIOS experiment summaries** | `coral_pipeline/btrace_outputs/` | Holdout HO01–21, RQ4 arms, BT10, E2E, paper freeze (summaries + scenario trees only) |

## KIOS / BTRACE experiment artifacts (`coral_pipeline/btrace_outputs/`)

Summaries + scenario trees only (~5 MB). Raw tick forests / LLM response dumps were **not** copied.

| Pack | Path | Contents |
|------|------|----------|
| Final holdout | `…/final_holdout/` | Design + `HOLDOUT_SCENARIOS.json/csv`; **HO01–HO21** `scenarios/*/clean|faulty|mutation|oracle` trees; BTRACE + M0–M2 results; degradation `FINAL_*` CSVs |
| RQ4 repair arms | `…/final_rq4_kios/` | Original vs assisted arm A–D CSVs, scenario-level results, `RQ4_SUMMARY.json` (uses holdout scenario trees above) |
| K2 live repair | `…/k2_controlled_live_repair/` | Original vs BTRACE-assisted live repair JSONs + reports |
| Repairable BT10 | `…/kios_repairable_bt10/` | `scenarios/bt01–bt10.json` trees + KR3/KR5/KR6 summary tables |
| Independent E2E | `…/independent_e2e_bt10/e5/` | Master scenario table + authoritative metrics |
| Paper primary | `…/paper_evaluation_primary/` | Phase2 PRIMARY_22 + Phase4 M0–M2 comparison summaries |
| G3 generalization | `…/g3_cross_bt_generalization/` | Compact holdout/generalization JSON + report |

Demo repair captures (already present):

- `coral_pipeline/lamp_auto_pipeline/captures/*/run/repaired_tree.json`
- `coral_pipeline/hero_swarm_demo/captures/`
- `coral_pipeline/experiments/kios_repair/catalogue/lamp_phase*.json`

## What was deliberately left out

- Parent-repo multi‑GB `btrace_outputs/` raw dumps (`raw_btrace/`, RQ4 `raw/`, baseline phase forests)
- VirtualHome Unity player binaries (symbolic VH needs headless only)
- OmniGibson / RoboWaiter simulators and non‑VH BTPG demos
- Duplicate KIOS iterative iterations beyond clean `*/0/result.json`
- Virtualenvs

## Environment

```bash
cd final
export PYTHONPATH="$(pwd)/coral_pipeline:$(pwd)/BTPG:$(pwd)/kios-main/kios_bt_planning:${PYTHONPATH}"
export KIOS_DATA_DIR="$(pwd)/kios-main/data"
# Use a venv that has deps from coral_pipeline/requirements.txt + BTPG/requirements.txt
```

## Run VirtualHome + BTRACE (symbolic, prior path)

```bash
cd BTPG/test_examples
export BTPG_BTRACE_ADAPTER=1
export BTPG_GOAL_STR='IsSwitchedOn_tv & IsClose_microwave'   # example
# optional fault:
# export BTPG_BTRACE_FAULT_CONFIG=fault_configs/vh_block_open_microwave.json
python main_VH_btrace.py
```

Prior artifacts to inspect (no re-run needed):

- `BTPG/test_examples/btrace_outputs/vh/` — baseline VH BTRACE steps
- `BTPG/test_examples/btrace_outputs/vh/fault_suite/` — fault suite matrices
- `BTPG/test_examples/btrace_outputs/vh_runtime_*/` — runtime-adapter runs

Guide: `BTPG/test_examples/BTPG_VH_BTRACE_PROJECT_GUIDE.md`

## Run KIOS symbolic + BTRACE

```bash
cd coral_pipeline
python run_kios_btrace.py   # see script for fixture flags
```

Clean reference trees:

- `kios-main/experiments/chair/iterative_record/0/result.json`
- `kios-main/experiments/gearset1/iterative_record/0/result.json`
- `kios-main/experiments/lamp/iterative_record/0/result.json`

Holdout faulty/clean trees (HO01–21):

- `coral_pipeline/btrace_outputs/final_holdout/scenarios/HO*/faulty/*.json`
- `coral_pipeline/btrace_outputs/final_holdout/scenarios/HO*/clean/*.json`

## File inventory

See `USED_MANIFEST.txt` (generated path list).
