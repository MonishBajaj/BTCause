# 01 — Manuscript inventory

Search date: 2026-10-23. Patterns: `*.tex`, `*.bib`, `*.docx`, `*.pdf` under the repository, excluding virtualenv site-packages. No Word manuscript was found. No `references.bib` was found.

The requested title **BTCause: Execution-Grounded Causal Diagnosis and Repair of Behavior Trees** does not occur in any `.tex`, `.md`, or `.json` file searched. `[GAP: current BTCause paper manuscript]`. The files below are earlier technical reports and a demo figure. They are not an authoritative write-up of the `closed_loop_120` results.

## Versions found

| path | class | title | status |
| --- | --- | --- | --- |
| `ms_research_report.tex` | `IEEEtran` conference, 11pt | From Decision-Tree Compression to Counterfactual Causal Attribution: A Codebase-Driven Study of RE:BT-Espresso and BTrace for Behavior-Tree Explainability | Earlier dual-lineage report. Author block is the placeholder "Your Name". |
| `ms_research_report_10plus.tex` | `IEEEtran` conference, 11pt | BTrace: A Six-Stage Counterfactual Explainable AI Framework for Autonomous Behavior Tree Failure Diagnosis | Longer BTrace-only report. Same placeholder author. This is the latest **existing** manuscript file, and it still describes six statistical stages, not the semantic stages 8–16 that produce the 84/120 result. |
| `coral_pipeline/mock_mios/demo_video/hero_figure.tex` | standalone TikZ | (no `\title`) | Illustrative four-panel schematic. Macro `\btrace` expands to BTCause. Depicts `REMOVE_NODE` on `hold(left_hand, parallelgripper)`. |
| `coral_pipeline/mock_mios/demo_video/hero_figure.pdf` and `hero_figure_600dpi.png` | compiled figure | same schematic | 3769×919 RGB PNG. Copy in `FIGURE_ASSETS/hero/`. |

Duplicate copies of the hero TeX and of several pipeline READMEs exist under `final/`. Treat `final/` as a snapshot package (`final/README.md` title: "BTCause / BTRACE — self-contained final package"), not as a second paper.

## Outline of `ms_research_report.tex`

- Abstract (lines 34–36)
- Introduction and Motivation (38)
- Literature Review (66)
- Problem Statement (79)
- Design and Implementation (102)
  - Legacy RE:BT-Espresso Pipeline (103)
  - BTrace Six-Step Explainability Pipeline (122)
  - Data Flow and Key Artifacts (150)
- Experimental Analysis and Results (153)
- Discussion and Conclusion (188)
- Representative Code Segments (236)
  - Core RE:BT-Espresso Entry Point (239)
  - HP Counterfactual Responsibility in BTrace (256)
  - MERIT Composite Scoring (271)
- Additional Supporting Table (285)
- `thebibliography` (197–231 in the file as read; keys listed in `07_LITERATURE_AND_CITATIONS.md`)

Figure: one boxed placeholder, `\label{fig:overview}`, captioned as architecture. It is not a rendered diagram.

## Outline of `ms_research_report_10plus.tex`

- Abstract (39–67)
- Introduction and Motivation (72)
  - The Problem: From Failure Logs to Failure Explanations (74)
  - BTrace as an XAI Solution (97)
  - Significance and Scope (115)
  - Research Questions (132)
  - Report Contributions (150)
- Related Work and Literature Review (200)
  - Explainable AI: Foundations and Taxonomy (202)
  - Causal Explanation in AI Systems (215)
  - Behavior Tree Execution and Transparency (233)
  - Temporal Pattern Mining (249)
  - Graph-Based Causal Reasoning (264)
  - Self-Evaluation and Explanation Quality Metrics (278)
  - Gap Summary (292)
- Problem Statement (304)
  - Execution Trace Formalization (306)
  - Structure Map Formalization (329)
  - The Core XAI Problem (340)
  - Scope and Assumptions (372)
- Design and Implementation (392)
  - Overall Architecture (394)
  - Step 1 Tick Capture (404)
  - Step 2 Temporal Analysis (426)
  - Step 3 Causal Graph (451)
  - Step 4 Halpern-Pearl (490)
  - Step 5 Mission Explanation (534)
  - Step 6 MERIT (556)
  - Pseudocode of Full Pipeline (597)
- Experimental Analysis and Results (647)
  - Data Sources (649)
  - Integration Verification: Phase 8 (664)
  - Synthetic and Stress MERIT Results (710)
  - Interpretation (762)
- Discussion (789): Strengths, Limitations, Future Work
- Conclusion (872)
- Appendices: Key Source Code Excerpts (979); Extended Result Notes (1171)

There is no experiments section on the 120-scenario corpus, no repair section, and no physics section.

## Macros and class

Both reports:

```latex
\documentclass[conference,11pt]{IEEEtran}
\usepackage{graphicx,amsmath,amssymb,listings,xcolor,booktabs,multirow}
```

Listing style name: `py`. No custom theorem environments. No `\newcommand` math macros for AC1/AC2.

Hero figure only: `\newcommand{\btrace}{BTCause}`, color `MYBLUE` RGB 226,243,250, TikZ styles `nd`, `failnd`, `conf`, `kiosnd`, `succnd`.

Cross-references: `ms_research_report.tex` labels `fig:overview`. `[GAP: a systematic label inventory of ms_research_report_10plus.tex]`. The 10-plus file's equations are inline in the problem-statement section and were not checked equation-by-equation against `semantic_causality.py`. Do not treat those equations as the implemented semantic AC definitions. Use `06_FORMAL_METHOD.md`.

## Which text is authoritative for which section

| intended paper section | authoritative source | do not use |
| --- | --- | --- |
| Title and abstract for the 120-scenario BTCause claim | Not written. Draft from `12_CHATGPT_HANDOFF.md` and `03_EXPERIMENTAL_RESULTS.md`. | Either TeX abstract. Those abstracts report 12/12 integration checks and MERIT 0.975–1.00 on synthetic stress. |
| Introduction running picture | Hero TikZ plus DP018 (`05_RUNNING_EXAMPLES.md`) | The placeholder boxed figure in `ms_research_report.tex` |
| Related work | Keys actually in the two `thebibliography` environments, each marked unverified (`07`) | Invented BT-repair citations |
| Problem formulation and method | `THESIS_PULL_05.md` and the cited source lines | The six-step-only pseudocode in the 10-plus report, if it is presented as the full BTCause method |
| Experiments and results | Frozen reports named in `03` | Phase-8 / MERIT numbers from the TeX files |
| Discussion and limitations | `09_LIMITATIONS_AND_REPRODUCIBILITY.md` | The TeX claim that the remaining gap is only real-robot noise, which understates symbolic-contract and sidestep limits |
| Physics | `08` and `PHYSICS_RESULTS_TL_B.md` | `[GAP]` in both TeX files |

## Contradictions between manuscript versions

1. Titles differ. Neither is the requested BTCause title.
2. The short report still centers RE:BT-Espresso Boolean minimization. The 10-plus report drops that lineage. The 84/120 diagnosis system is a third lineage: semantic stages 8–16 on KIOS assembly trees.
3. Bibliography keys are not the same set. The short report cites `wathieu2022re`, `solaiman2019bt`, `breiman1984cart`, `pedregosa2011sklearn`. The 10-plus report cites `pearl2009causality`, `colledanchise2018bt`, `spirtes2000causation`, `doshi2017towards`, `ribeiro2016should` and does not cite Wathieu.
4. Both reports describe Step-4 Halpern–Pearl testing as the causality method. The headline experiment's selected causes come from the semantic analyzer (`semantic_causality.py`), which the code itself says does not replace legacy Step-4. See `06`.
5. Both reports use placeholder authors and contain an AI-use disclosure. No student name, university, or year of submission is in the TeX.

## Algorithms and tables inside the manuscripts

- 10-plus: a pseudocode listing of the six-stage runner, plus appendix listings said to come from `runner.py`, `graph_builder.py`, `halpern_pearl.py`, and `step6_merit/scorer.py`. These were not re-diffed against current source in this package. `[GAP: line-level diff of pasted listings versus current files]`.
- Short report: three short code listings and one supporting table. The table's numbers were not re-audited here. Do not import them into the BTCause results section without a fresh artifact check.

Status of these manuscripts: **historical drafts**. They are not experimentally validated descriptions of `closed_loop_120`.
