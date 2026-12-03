# BTCause

BTCause diagnoses a failed behavior-tree execution. It builds a requirement
graph from the tree and the trace, proposes typed causes, tests each cause
with the acceptance checks AC1 and AC2, and keeps a single cause when the
precedence rules leave one. A typed repair then edits the tree. The same
stack is scored against one-shot and loop model repairs, against six
baselines, on healthy controls, and on a PyBullet replay of 54 scenarios.

This folder is the HO-120 release (120 planted faults, draft v5.1). Model
calls are replayed from saved responses. A live call is opt-in.

## Folder map

The code keeps the layout it was run in, so `Path(__file__)` roots still
resolve. The names in the release brief sit on top of that layout:

| brief | path |
| --- | --- |
| diagnosis | `coral_pipeline/btrace/`, `coral_pipeline/bt_registry/` |
| runner | `coral_pipeline/btrace/integrations/kios/symbolic_runner.py`, `kios-main/kios_bt_planning/` |
| repair | `coral_pipeline/btrace_outputs/final/drive.py` and the appliers it imports |
| baselines | `coral_pipeline/heldout_paper/scripts/frozen_run_baselines.py`, `frozen_run_m2.py` |
| scoring | `coral_pipeline/btrace_outputs/final/score_columns.py`, `diag_score.py`, `behav_eq.py`, `probe_states.py`, `coral_pipeline/experiments/paper_evaluation_redesign/paper_match_001.py` |
| experiments | `coral_pipeline/heldout_paper/scripts/`, `experiments/reproduce_all.py` |
| physics | `coral_pipeline/physics_gear/` (`sim_tl/`, `tlb/`, `meshes/`, `config/`) |
| corpus | `coral_pipeline/btrace_outputs/heldout120/scenarios/`, `coral_pipeline/heldout_paper/controls/` |
| configs | `coral_pipeline/btrace_outputs/final/arms/frozen/scenarios/DM006/D1/attempt_1/flags.json` (71 flags), `coral_pipeline/btrace_outputs/final/SEALED_STACK.json` |
| cache | saved responses under `heldout_paper/baselines/runs/m2_llm/`, `heldout_paper/raw/`, loop records under `btrace_outputs/heldout120/` |
| results | `coral_pipeline/heldout_paper/RESULTS.md` and `step1/` … `step9/` |
| figures | `coral_pipeline/btrace_outputs/heldout120/analysis/figures/` |
| tests | `coral_pipeline/physics_gear/tests/` |

## Install

Python 3.12.3. From this directory:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

PyBullet needs `libgl1` and `libglib2.0-0` (see `Dockerfile`).

## Quick start

```bash
export PYTHONPATH=coral_pipeline
python -m btcause.diagnose HO-DP10
```

That writes one 18-flag diagnosis under `out/diagnosis/` (or `--out`). It
does not call a model. On the machine that built this release, HO-DP10
finished in about 2 seconds and promoted `H1:MISSING_BEHAVIOR_CANDIDATE`.

## Reproduction

```bash
make reproduce
```

This recomputes the paper tables from the corpus and the saved artefacts
and writes them to `out/`. It does not call a model. Expected runtime on
the build machine (24 CPUs, the run itself is one process): about 25
seconds for the scoring commands together. Diagnosis of all 120 scenarios
from scratch is a separate command (`coral_pipeline/btrace_outputs/final/rediagnose.py`)
and took 345 seconds in the original log.

`OPENAI_API_KEY` is dropped unless you pass `LIVE=1` (`make reproduce LIVE=1`).
Live mode is for a new model run. The paper numbers do not need it.

Per-result commands: `make reproduce_table2` (repair), `make reproduce_table3`
(physics agreement), `make reproduce_controls`, `make reproduce_baselines`.
See `REPRODUCE.md`.

## Hardware used for the original runs

Intel Core Ultra 9 275HX, 24 CPUs, 30 GB RAM, Linux, Python 3.12.3. One
process walked the 120 scenarios. The second diagnosis pass shared the
machine with physics workers (1015 seconds versus 345 seconds for the first).

## Known limitations

The symbolic runner is not the PyBullet simulator. Physics agreement is
53/54 on the pre-registered 54, not a claim about the other 66 scenarios.
LLM numbers are replayed from saved responses; a later server fingerprint
can change a temperature-0 answer, which Step 9 records. Fig. 3 is the
stored PDF. `ho120/s6_figures.py` refuses to redraw it because its freeze
check wants the original git tag, and this release ships a one-commit
repository with a neutral author so the results writer can name a commit.

## Large data

Paper numbers are recomputed from this folder. `btcause_release_data/`
lists the archives that were left out (older physics evidence, videos).
Re-rendering those videos needs that bundle. The HO-120 rollout logs used
for Table III are already under `coral_pipeline/heldout_paper/raw/physics/`.
