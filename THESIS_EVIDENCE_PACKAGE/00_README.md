# BTCause thesis evidence package

Prepared 2026-10-23 by read-only inspection of the repository. No source code, experiment, dataset, or existing manuscript was modified. No experiment was rerun and no model API was called.

**Intended paper title (requested, not present as a manuscript file):**
BTCause: Execution-Grounded Causal Diagnosis and Repair of Behavior Trees

**What this package is.** A traceable evidence set for a writer. Numerical claims below are transcribed from sealed reports or computed in earlier pulls (`THESIS_PULL_01` through `THESIS_PULL_09`) and labeled as such. This package does not replace those pulls. Where a pull already verified a corpus hash, that verification is cited rather than repeated.

**Corpus gate used by pulls 01, 03, 04, 05, and 06.**

| item | value |
| --- | --- |
| manifest | `coral_pipeline/btrace_outputs/closed_loop_120/FREEZE_MANIFEST.json` |
| manifest sha256 | `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` |
| scenarios | 138 (120 causal positives + 18 negative controls) |
| combined content hash | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| pull recomputation | match, 0 per-scenario mismatches |
| frozen_utc | 2026-10-04T22:56:10.441524+00:00 |
| git_commit recorded on the freeze | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` |

Hash recipe, as named by the manifest and reproduced in `THESIS_PULL_01`: canonical JSON is `json.dumps(obj, sort_keys=True)`; each listed scenario file is hashed; the map of those hashes is hashed again. Hashed files: `clean_tree.json`, `faulted_tree.json`, `tree_diff.json`, `mutation.json`, `oracle.json`, `ground_truth_remedy.json`, `world_initial.json`, `scenario.json`.

## File index

| file | contents |
| --- | --- |
| `01_MANUSCRIPT_INVENTORY.md` | Existing LaTeX reports, outlines, macros, contradictions |
| `02_SYSTEM_ARCHITECTURE.md` | Implemented pipeline, flags, stage order |
| `03_EXPERIMENTAL_RESULTS.md` | Headline tables A–K with sources and hashes |
| `04_FIGURE_INVENTORY.md` | Existing visuals and specifications for missing plots |
| `05_RUNNING_EXAMPLES.md` | DP009 diagnosis example and DP018 repair example |
| `06_FORMAL_METHOD.md` | Implemented definitions, AC1–AC3, HP scope |
| `07_LITERATURE_AND_CITATIONS.md` | In-manuscript bibliography; no `references.bib` |
| `08_PHYSICS_VALIDATION.md` | Gear harness versus TL-B task-level physics |
| `09_LIMITATIONS_AND_REPRODUCIBILITY.md` | Environment, scoring, threats |
| `10_CLAIMS_LEDGER.csv` | Claim, path, hash, unit, configuration, status |
| `11_OPEN_GAPS.md` | Missing information ordered by writing impact |
| `12_CHATGPT_HANDOFF.md` | Standalone synthesis |
| `FIGURE_ASSETS/` | Copies of selected figures |
| `DATA_EXPORTS/` | Copies of result tables and the two running-example scenarios |
| `DATA_EXPORTS/COPY_MANIFEST.csv` | sha256 of every copied file |

## How to read a number

1. Name the configuration. Flags-off D1, z345 D1, closed-loop L1/LA/LB, action-naming, and TL-B physics are different experiments.
2. Name strict versus loose scoring. Headline accuracy 84/120 is **strict**.
3. Name the unit. Almost every headline count is **scenarios**, not rows, ticks, or repetitions. Action-naming C3 is the exception: it reports all-5 and at-least-1 over five repetitions, still counted as scenarios.
4. Do not use the two older IEEEtran reports' Phase-8 and MERIT numbers as BTCause benchmark results.

## Prior pulls

| pull | role |
| --- | --- |
| `THESIS_PULL_01.md` | Corpus gate, baseline tables, domain, negative controls, 27 base trees |
| `THESIS_PULL_03.md` | Repair blocking reasons, 46-of-50, validation gates, ST017–ST019 |
| `THESIS_PULL_04.md` | Flags-off versus z345 coverage, closed-loop sidesteps |
| `THESIS_PULL_05.md` | Section IV method map, AC definitions, running-example candidates |
| `THESIS_PULL_06.md` | DP009 selection, replay, fault subtypes |
| `THESIS_PULL_07.md` | Root-selection rule fire counts |
| `THESIS_PULL_08.md` | Early PyBullet gear harness (repaired trees refused) |
| `THESIS_PULL_09.md` | Confidence layer and repair edit selector (not a benchmark result) |

There is no `THESIS_PULL_02.md` in the repository.
