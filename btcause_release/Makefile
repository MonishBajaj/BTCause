# Reproduce the HO-120 paper numbers from the corpus and the saved artefacts.
# Replay mode: no API key is forwarded. Add LIVE=1 to keep OPENAI_API_KEY.

PYTHON ?= python3
LIVE_FLAG := $(if $(LIVE),--live,)

.PHONY: reproduce reproduce_table2 reproduce_table3 reproduce_fig3 \
        reproduce_physics_agreement reproduce_controls reproduce_diagnosis_guided \
        reproduce_baselines test

reproduce:
	cd $(CURDIR) && $(PYTHON) -m experiments.reproduce_all $(LIVE_FLAG)

reproduce_table2:
	cd $(CURDIR) && $(PYTHON) -m experiments.reproduce_all table2 $(LIVE_FLAG)

reproduce_table3 reproduce_physics_agreement:
	cd $(CURDIR) && $(PYTHON) -m experiments.reproduce_all table3 $(LIVE_FLAG)

reproduce_baselines:
	cd $(CURDIR) && $(PYTHON) -m experiments.reproduce_all baselines $(LIVE_FLAG)

reproduce_controls:
	cd $(CURDIR) && $(PYTHON) -m experiments.reproduce_all controls $(LIVE_FLAG)

reproduce_diagnosis_guided:
	@echo "Step 9 numbers are the stored scores in coral_pipeline/heldout_paper/step9/."
	@echo "Re-scoring the saved responses is p9_score.py and does not call the model."
	@echo "A live re-run is p9_run_arms.sh and requires LIVE=1 / OPENAI_API_KEY."
	cd $(CURDIR)/coral_pipeline && $(PYTHON) -c "import json,pathlib; p=pathlib.Path('heldout_paper/step9/STEP9.json'); print(p, 'calls', json.loads(p.read_text()).get('calls') if False else 'see file')"

reproduce_fig3:
	@echo "Fig. 3 is stored at coral_pipeline/btrace_outputs/heldout120/analysis/figures/F3_closed_loop_success.pdf"
	@echo "ho120/s6_figures.py refuses to redraw it: holib.freeze_check requires a git checkout"
	@echo "equal to tag btcause-frozen-ho, and this release does not ship that history."

test:
	cd $(CURDIR)/coral_pipeline && PYTHONPATH=. $(PYTHON) -m pytest physics_gear/tests -q
