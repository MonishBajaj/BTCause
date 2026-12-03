# 11 — Open gaps, by importance for writing

## Blocking: the manuscript can misstate the paper if these stay open

1. `[GAP: current BTCause paper manuscript]`. The requested title is not on disk. The two TeX files are earlier reports with different titles, placeholder authors, and different numerical claims.
2. `[GAP: references.bib and verified bibliographic records]`. Every printed reference still needs a DOI or a checked PDF. `solaiman2019bt` and `vattam2021robotxai` are the weakest entries.
3. The two WRONG scenario ids are only in `THESIS_PULL_07.json` key `Q3`. Name them from that file before the results section discusses errors.
4. `[GAP: z345 per-attempt edit kind for DP018 and DP009]`. Flags-off kinds are in `SCENARIOS.csv`. The z345 arm JSON used here has no `edit_kind` field.
5. `[GAP: literal initial-world predicate list and contract text for DP009]` until `world_initial.json` and `step8_semantics.json` are quoted in the prose.

## Important: figures and physics captions

6. `[GAP: no chart files for diagnosis, family, or repair]`. Draw only from `03`.
7. `[GAP: requirement-graph and ledger figures]`. Export them from DP009 step 10 and step 14 rather than redrawing from memory.
8. `[GAP: gear PyBullet screenshots tied to DM003]`.
9. Provenance of the four `lc_*` screenshots (seed, commit, pass/fail) was not re-derived.
10. TL-B 480/480 must be captioned with the 36/48 identical-to-clean split, or the figure overclaims repair.

## Important: claims that are easy to overstate

11. Full Halpern–Pearl AC2(b) and singleton AC3. The code comments forbid those claims. See `06`.
12. `[GAP: diagnosis wall-clock and CPU model.]`
13. `[GAP: multi-fault evaluation.]`
14. `[GAP: component ablation that disables contracts, AC2, or the requirement graph.]` z345 is an applier stack.
15. `[GAP: physical robot execution.]` Local PyBullet `RobotInterface` is not a robot.
16. Stage-7 replay HTML was not produced for `closed_loop_120_run`.

## Lower: completeness of the inventory

17. No `THESIS_PULL_02.md`.
18. `[GAP: line-level diff of TeX code listings against current source.]`
19. `[GAP: saved cite-key versus bibitem diff.]` The manual inventory found no unresolved key.
20. Historical 42-, 21-, and 18-scenario pools are documented in `BENCHMARK_EXPERIMENT_OVERVIEW.md` and are not re-tabulated here. Do not add their numerators to 120.
21. M1's one-sentence definition should be copied from the baselines report section rather than paraphrased.
22. `final/` duplicates were not hash-compared to the live tree.

## Do not fill from a model

If a number, author, DOI, screenshot, or scenario id is not in this package or in the cited artifact, leave the gap. The 10-plus report's MERIT figures are real artifacts of a different evaluation. They are not a substitute for a missing 120-scenario plot.
