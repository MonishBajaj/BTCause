# 09 — Limitations and reproducibility

## Environment that is recorded

| item | value | source |
| --- | --- | --- |
| Language pin | Python 3.11+ required | `coral_pipeline/requirements.txt` header |
| Headline diagnosis interpreter | 3.12.3 | `closed_loop_120_run/RUN_PROVENANCE.json` |
| Headline OS string | `Linux-7.0.0-31-generic-x86_64-with-glibc2.39` | same file |
| CPU model, RAM, GPU | `[GAP]` | not in that provenance excerpt |
| Diagnosis `PYTHONHASHSEED` | null | same file |
| Flags-off repair `PYTHONHASHSEED` | 0 | `deterministic_only_120/RUN_PROVENANCE.json` via pull 01 |
| Git commit on the freeze and on these runs | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | freeze manifest and pull 01 |
| Core pins | py-trees 2.2.3, prefixspan 0.5.2, ruptures 1.1.10, networkx 3.6.1, dataclasses-json 0.6.7, openai 2.30.0, pytest 9.0.2 | `coral_pipeline/requirements.txt` |
| Physics pin | pybullet 3.2.7 | `physics_gear/requirements.txt` |
| Model, where used | gpt-4o, temperature 0.0 | closed-loop report; TL-B report |

The closed-loop report states that gpt-4o at temperature 0 is not deterministic. Any LLM number must name the run key (`/arms/L1/` versus `/oneshot/`).

## Dataset

- Generator named on the freeze: `btrace_outputs/v13_benchmark_120/build_corpus.py`.
- 138 scenarios, 27 base trees, 6 fault families × 20, plus 18 controls. IDs and subtypes: `THESIS_PULL_01` Part C.
- Excluded pairs recorded on the manifest: 37. `prevalidation_ok` true. `btrace_not_run_during_construction` true.
- The deterministic repair report says the measurement is a re-run on a corpus the closed-loop experiment had already opened. It is not a held-out test.

## Scoring

- Strict and loose are both defined by `score_diagnosis`, called SCORE-003 in the baselines report.
- Strict BTCause: 84 correct, 2 wrong, 17 unknown, 17 multiple.
- A correct repair claim that also requires a correct diagnosis is a different numerator (46 flags-off, 70 z345, 68/75/76 on L1/LA/LB).
- `remedy_match == exact` is stricter than V3-addressed.
- Product-line tables in `FAMILY_x_LINE.md` use the prefix of `base_tree_id`. They are computed, and the file's reconciliation checks passed on its own terms.

## Domain-contract limits

Contracts cover the KIOS assembly predicates listed in `06`. Constraints such as `can_manipulate` are static. The world is a discrete blackboard. There is no sensor noise model in the 120-scenario symbolic scorer.

Runtime families the contracts do not yield a strict cause for, at the family rates in `03`: `drop_object_loss` 0/4, `effect_realization` 0/4, `midrun_belief_loss` 0/4, `timeout_duration` 0/5, `parameter_grounding_producer` 0/5, `running_stall` 1/4. These are coverage gaps, not rounding error.

## Fault assumptions

- Each positive scenario plants one fault family and one oracle subject.
- MULTIPLE (17 scenarios) means the diagnoser kept more than one root. That is not a multi-fault injection study.
- `[GAP: no frozen multi-fault corpus result.]`
- Negative controls are successful missions, including 14 that resemble fault patterns. They are not near-miss failures.

## Symbolic simulator assumptions

- Action effects follow the domain schemas.
- Semantic counterfactuals replay those schemas. They are not PyBullet rollouts.
- TL-B later shows that many symbolically deployed repairs are byte-or-structure identical to the clean tree, so a physics success on those trees does not test a novel patch.
- Two gear clean trees disagreed with PyBullet in the earlier harness (DP002, DP007).

## Threats to validity

1. The benchmark was built from the same domain the contracts encode. Success at finding a missing producer is partly success at reading those contracts.
2. Baselines M0 and M2 coincide on the strict task, so the model baseline does not add strict accuracy.
3. B1 and B2 were frozen before the comparison corpus, according to `BASELINE_SELECTION_RULES.md`. That claim is a statement in the artifact, not an independent audit of the authors' timeline.
4. LLM arms are not repeatable at the proposal level even at temperature 0.
5. Closed-loop LB creates 7 sidesteps that the one-shot did not. More attempts can manufacture goal-reaching edits that fail V3.
6. z345 raises repair coverage by adding appliers, including Z4, which repairs three MULTIPLE diagnoses. Coverage and strict diagnosis correctness move differently.
7. Stage 7 visual replay was off. Readers cannot inspect an HTML replay for the headline run.
8. Manuscripts on disk describe a different evaluation (Phase 8 and MERIT). Citing them as the 120-scenario paper would be a validity error.
9. Hardware of the original machine beyond the Linux kernel string is unknown.
10. TL-B excludes RUNTIME×LAMP and keeps most counterfactuals symbolic.

## Known ambiguous and failed cases

- 17 UNKNOWN and 17 MULTIPLE under strict scoring.
- 2 WRONG under the single-root path class. Names are in `THESIS_PULL_07.json`, not in this file.
- Flags-off sidesteps ST017–ST020 (`WRAP_INVERTER`).
- z345 sidestep DP009 plus those four.
- Producer parameter faults and several runtime subtypes: systematic misses, listed above.
- DP002 and DP007 clean: symbolic success, early PyBullet failure.

## Determinism checklist for a replicator

1. Check out `19e1815a53e27d7caddd7443eaab2d6a7dba3870` or prove the scored code matches that commit. `[GAP: this package did not run git rev-parse.]`
2. Recompute the corpus combined hash before reading any score.
3. Restore the env-flag dict from the provenance of the arm being quoted.
4. Keep Y/Z flags off when reproducing 50/46, and on when reproducing 79/73.
5. Do not expect bit-identical gpt-4o proposals.
