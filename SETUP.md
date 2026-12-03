# BTrace Pipeline — Setup Guide

This guide covers everything needed to get the BTrace pipeline running on a
new machine from scratch.

---

## Requirements

| Item | Minimum version |
|------|----------------|
| Python | **3.11** (3.12 also works) |
| pip | 24+ |
| OS | Windows 10/11, macOS 12+, Ubuntu 20.04+ |

An internet connection is required only for the initial `pip install` and
optionally for LLM report generation (OpenAI API key needed for that feature).

---

## 1 — Copy the Project

Transfer the entire `RE-BT-Espresso-main` folder to the new machine.
Suggested location: `~/projects/RE-BT-Espresso-main` or any path without
spaces (spaces in the path require quoting in every shell command).

---

## 2 — Create a Virtual Environment

Open a terminal **inside the project root** (`RE-BT-Espresso-main/`) and run:

```bash
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1

# macOS / Linux
python3.11 -m venv .venv
source .venv/bin/activate
```

You should see `(.venv)` prepended to your prompt after activation.

---

## 3 — Install Dependencies

```bash
# Navigate to the coral_pipeline folder and install
pip install -r coral_pipeline/requirements.txt
```

This installs the exact package versions tested with the pipeline:

| Package | Version | Purpose |
|---------|---------|---------|
| `py-trees` | 2.2.3 | Behavior Tree runtime |
| `prefixspan` | 0.5.2 | Sequential pattern mining (Step 2) |
| `ruptures` | 1.1.10 | PELT changepoint detection (Step 2) |
| `networkx` | 3.6.1 | Causal graph construction (Step 3) |
| `dataclasses-json` | 0.6.7 | JSON serialization of pipeline dataclasses |
| `openai` | 2.30.0 | Optional LLM report generation (Step 5) |
| `pytest` | 9.0.2 | Running the test suite |

---

## 4 — Verify Installation

Run the integration test to confirm the pipeline is functional:

```bash
# From inside coral_pipeline/
cd coral_pipeline
python -m pytest tests/test_integration.py -v
```

All tests should pass. A successful run ends with output similar to:

```
12 passed in X.XXs
```

---

## 5 — Run a Full Pipeline Demo

### Option A — Simple synthetic demo (quickest, ~5 seconds)

```bash
cd coral_pipeline
python -m run_synthetic_bt_pipeline_demo
```

### Option B — Stress Test 1 (latent map corruption, full 7-step pipeline)

```bash
cd coral_pipeline
python run_synthetic_bt_stress1_map_corruption.py
```

Output files are written to:
```
coral_pipeline/synthetic_BT_stress1_map_corruption/
  stress1_step0_metadata.json
  stress1_step1_tick_capture.json
  stress1_step2_temporal_analysis.json
  stress1_step3_causal_graph.json
  stress1_step4_causality_testing.json
  stress1_step5_explanation.json
  stress1_step6_merit.json
  stress1_step7_replay.html          ← tick-by-tick interactive replay
  stress1_step7_replay_structure.html ← static BT structure diagram
```

Open either `.html` file directly in any browser (no web server needed —
works on `file://` protocol).

### Option C — All five stress tests

```bash
cd coral_pipeline
python run_synthetic_bt_stress1_map_corruption.py
python run_synthetic_bt_stress2_selector_masking.py
python run_synthetic_bt_stress3_resource_contention.py
python run_synthetic_bt_stress4_key_overwrite.py
python run_synthetic_bt_stress5_intermittent_oscillation.py
```

---

## 6 — Optional: LLM Report Generation

Stress Tests 2–5 can generate a natural-language mission report via the
OpenAI API. Set your API key before running:

```bash
# Windows (PowerShell)
$env:OPENAI_API_KEY = "sk-..."

# macOS / Linux
export OPENAI_API_KEY="sk-..."
```

If no key is set, the pipeline runs normally but skips LLM report generation
(`llm_report.md` will not be created).

---

## 7 — Run on a Real BehaviorTree.CPP XML File

```bash
# From the project root
python run_real_bt_generic.py
```

Place your BehaviorTree.CPP `.xml` file in the project root and update the
`XML_PATH` variable at the top of `run_reapython -m btrace.runner
l_bt_generic.py` to point to it.

---

## 8 — Project Structure Reference

```
RE-BT-Espresso-main/
├── coral_pipeline/
│   ├── btrace/
│   │   ├── shared/                  ← TickRecord, NodeRecord dataclasses
│   │   ├── step1_tick_capture/      ← execution_logger.py, structure_extractor.py
│   │   ├── step2_temporal_analysis/ ← temporal_analyzer.py (PELT + PrefixSpan)
│   │   ├── step3_causal_graph/      ← graph_builder.py, failure_collector.py
│   │   ├── step4_causality_testing/ ← halpern_pearl.py, chain_ordering.py
│   │   ├── step5_explanation/       ← explainer.py, llm_report_writer.py
│   │   ├── step6_merit/             ← scorer.py
│   │   ├── step7_visualizer/        ← replay_builder.py, html_renderer.py,
│   │   │                              bt_structure_renderer.py
│   │   │   └── templates/
│   │   │       └── bt_structure_template.html
│   │   ├── runner.py                ← orchestrates the full pipeline
│   │   └── __init__.py
│   ├── requirements.txt             ← install this
│   ├── run_synthetic_bt_stress1_map_corruption.py
│   ├── run_synthetic_bt_stress2_selector_masking.py
│   ├── run_synthetic_bt_stress3_resource_contention.py
│   ├── run_synthetic_bt_stress4_key_overwrite.py
│   ├── run_synthetic_bt_stress5_intermittent_oscillation.py
│   └── tests/
│       ├── test_integration.py      ← 12-check integration suite
│       └── test_step*.py
├── run_real_bt_generic.py           ← adapter for real BehaviorTree.CPP XML
├── SETUP.md                         ← this file
└── README.md
```

---

## 9 — Troubleshooting

### `ModuleNotFoundError: No module named 'btrace'`

You must run scripts from inside `coral_pipeline/`, not from the project root:

```bash
cd coral_pipeline
python run_synthetic_bt_stress1_map_corruption.py
```

### `ModuleNotFoundError: No module named 'py_trees'`

Your virtual environment is not activated. Run the activation command from
Step 2 again.

### PowerShell execution policy error

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

Then re-run `.venv\Scripts\Activate.ps1`.

### HTML files open blank in browser

Right-click the `.html` file → Open with → your browser of choice.
All visualizations are self-contained (no server required).

---

## 10 — Quick Reference Card

```
# One-time setup
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows
source .venv/bin/activate            # macOS/Linux
pip install -r coral_pipeline/requirements.txt

# Every session
.venv\Scripts\Activate.ps1          # reactivate if needed
cd coral_pipeline

# Verify
python -m pytest tests/test_integration.py -v

# Run Stress Test 1
python run_synthetic_bt_stress1_map_corruption.py

# Open results (in browser)
start synthetic_BT_stress1_map_corruption\stress1_step7_replay_structure.html
```
