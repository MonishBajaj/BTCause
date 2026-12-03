# Reproduction check

Run from `btcause_release/` with the diagnosis interpreter, `PYTHONPATH`
unset, and `BTRACE_*` / `OPENAI_API_KEY` unset. The scripts wrote into this
tree. Headline cells:

| paper number | expected | reproduced | match |
| --- | --- | --- | --- |
| diagnosis correct | 91 | 91 | yes |
| diagnosis wrong | 1 | 1 | yes |
| diagnosis UNKNOWN | 17 | 17 | yes |
| diagnosis MULTIPLE | 11 | 11 | yes |
| precision | 0.9891 (91/92) | 0.9891 | yes |
| accuracy | 0.7583 (91/120) | 0.7583 | yes |
| wrong scenario | HO-RT06, sole_root_candidate | HO-RT06, sole_root_candidate | yes |
| failed node correct | 14 | 14 | yes |
| status but-for correct | 0 | 0 | yes |
| LLM diagnoser correct | 14 | 14 | yes |
| earliest gap correct | 10 | 10 | yes |
| earliest-gap predicate correct | 10 | 10 | yes |
| parameter mismatch correct | 0 | 0 | yes |
| McNemar p | 1.1e-19 | 1.0997e-19 | yes |
| Chair / Gear / Lamp correct | 33 / 28 / 30 | 33 / 28 / 30 | yes |
| new controls, BTCause names a cause | 0/18 | 0/18 | yes |
| new controls, LLM names a cause | 18/18 | 18/18 | yes |
| original controls, same pair | 0/18 and 18/18 | 0/18 and 18/18 | yes |
| typed edits / fault removed / sidesteps / behaves like clean | 95 / 91 / 4 / 82 | 95 / 91 / 4 / 82 | yes |
| typed completion | 88.2% (0.8819) | 0.8819 | yes |
| model-only fault removed mean | 62.0 | 62.0 | yes |
| one-shot fault removed mean | 94.7 | 94.6667 | yes |
| loop 18-flag fault removed mean | 98.3 | 98.3333 | yes |
| loop canonical fault removed mean | 98.0 | 98.0 | yes |
| repeat step files identical | 2040 | 2040 exact, 0 differ | yes |
| loose matcher BTCause / LLM / failed node | 77 / 29 / 29 | 77 / 29 / 29 | yes |
| bootstrap accuracy CI | 75.8% [68.2, 82.8] | 0.7583 [0.6822, 0.8279] | yes |
| physics same cause and bucket | 53/54 | 53 | yes |
| physics repaired all succeed | 44 | 44 | yes |
| clean / faulted legs | 54 succeed / 54 fail | 54 / 54 | yes |
| HO-DP10 selected cause | Present(change_tool)=FALSE | Present(change_tool)=FALSE | yes |
| HO-ST17 repair | WRAP_INVERTER sidestep | WRAP_INVERTER SIDESTEP | yes |
| one-scenario diagnose HO-DP10 | H1 missing behavior | H1:MISSING_BEHAVIOR_CANDIDATE | yes |
| RESULTS.md body | original text | equal after the two commit tokens are ignored | yes |

The two commit tokens in `RESULTS.md` are this release's commit. They are
not a paper count.

## What was not re-run

- Fig. 3 was not redrawn. `ho120/s6_figures.py` stops in `holib.freeze_check`
  because `heldout_paper/` differs from tag `btcause-frozen-ho`. The PDF in
  `analysis/figures/` is the stored figure. The same check fails on the
  source tree today, for the same reason.
- Step 9 was not re-scored from the raw responses in this check. The stored
  `step9/STEP9.json` and `REPORT_ho138.json` are in the tree. Re-scoring is
  `p9_score.py` and does not need a live model. A fresh virtualenv install
  from `requirements.txt` was not completed in this build; the commands
  above ran with the existing Python 3.12.3 interpreter, with the original
  checkout removed from `PYTHONPATH` and from the code's roots.
- A second file-access trace of the release run was not taken. After the
  path edits, a search of `*.py` finds no `/home/` root. The diagnosis
  re-score after anonymisation still returned 91/1/17/11.
- `pytest coral_pipeline/physics_gear/tests` passes (2 tests) when run with
  the interpreter that has PyBullet. The diagnosis interpreter does not
  install PyBullet, so the same command fails there at import.

## Clean-copy note

The scoring run used this folder as its only project root. It was not
repeated inside a freshly created virtualenv after `pip install -r
requirements.txt`. Install that file before treating the dependency pin
as verified on a machine that does not already have the packages.
