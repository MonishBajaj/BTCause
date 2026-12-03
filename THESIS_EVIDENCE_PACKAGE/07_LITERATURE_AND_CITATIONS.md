# 07 — Literature and citations

There is **no** `references.bib` anywhere outside virtualenvs. Bibliography data exist only as `thebibliography` environments in the two IEEEtran drafts. Entries below are transcribed from those files. None was checked against Crossref, the publisher, or an arXiv record in this package. Every entry therefore still needs verification before it is copied into a thesis. Where the manuscript gives no DOI or arXiv id, the status is `[CITATION NEEDED]` for that identifier.

## Keys in `ms_research_report.tex`

| key | as printed | identifier in file |
| --- | --- | --- |
| `wathieu2022re` | A. Wathieu, T. R. Groechel, H. J. Lee, C. Kuo, and M. J. Matarić. RE: BT-Espresso: Improving Interpretability and Expressivity of Behavior Trees Learned from Robot Demonstrations. ICRA 2022, pp. 11518–11524. | `[CITATION NEEDED]` |
| `solaiman2019bt` | A. Solaiman, T. S. Lembono, and C. C. Kemp. BT-Espresso: A Novel Framework for Behavior Synthesis from Demonstration. IROS 2019. No pages. | `[CITATION NEEDED]` |
| `breiman1984cart` | L. Breiman, J. Friedman, R. Olshen, and C. Stone. Classification and Regression Trees. CRC Press, 1984. | `[CITATION NEEDED]` |
| `pedregosa2011sklearn` | F. Pedregosa et al. Scikit-learn. JMLR 12, 2825–2830, 2011. | `[CITATION NEEDED]` |
| `pei2001prefixspan` | J. Pei et al. PrefixSpan. ICDE 2001, pp. 215–224. | `[CITATION NEEDED]` |
| `truong2020ruptures` | C. Truong, L. Oudre, and N. Vayatis. Signal Processing 167, 107299, 2020. | `[CITATION NEEDED]` |
| `killick2012pelt` | R. Killick, P. Fearnhead, and I. A. Eckley. JASA 107(500), 1590–1598, 2012. | `[CITATION NEEDED]` |
| `halpern2005causes` | J. Y. Halpern and J. Pearl. Brit. J. Philos. Sci. 56(4), 843–887, 2005. | `[CITATION NEEDED]` |
| `halpern2016actual` | J. Y. Halpern. Actual Causality. MIT Press, 2016. | `[CITATION NEEDED]` |
| `hagberg2008networkx` | A. A. Hagberg, D. A. Schult, and P. J. Swart. SciPy 2008, pp. 11–15. | `[CITATION NEEDED]` |
| `gunning2019xai` | D. Gunning and D. Aha. AI Magazine 40(2), 44–58, 2019. | `[CITATION NEEDED]` |
| `vattam2021robotxai` | S. Vattam, M. Talamadupula, and M. Bugajska. AAAI Workshop on Explainable Agency in Artificial Intelligence, 2021. | `[CITATION NEEDED]` |

## Keys only in `ms_research_report_10plus.tex`

The 10-plus file repeats `gunning2019xai`, `halpern2005causes`, `halpern2016actual`, `pei2001prefixspan`, `killick2012pelt`, `truong2020ruptures`, `hagberg2008networkx`, `vattam2021robotxai` with the same bibliographic text as far as this inventory compared them. It does not repeat Wathieu, Solaiman, Breiman, or scikit-learn.

| key | as printed | identifier in file |
| --- | --- | --- |
| `pearl2009causality` | J. Pearl. Causality, 2nd ed. Cambridge University Press, 2009. | `[CITATION NEEDED]` |
| `colledanchise2018bt` | M. Colledanchise and P. Ögren. Behavior Trees in Robotics and AI: An Introduction. CRC Press, 2018. | `[CITATION NEEDED]` |
| `spirtes2000causation` | P. Spirtes, C. Glymour, and R. Scheines. Causation, Prediction, and Search, 2nd ed. MIT Press, 2000. | `[CITATION NEEDED]` |
| `doshi2017towards` | F. Doshi-Velez and B. Kim. Towards a Rigorous Science of Interpretable Machine Learning. arXiv:1702.08608, 2017. | arXiv id is printed: `1702.08608`. Not re-fetched. |
| `ribeiro2016should` | M. T. Ribeiro, S. Singh, and C. Guestrin. "Why Should I Trust You?". KDD 2016, pp. 1135–1144. | `[CITATION NEEDED]` |

## Duplicates, gaps, and metadata cautions

- No key is defined twice inside one file.
- The two files define overlapping keys independently. They can drift if one is edited.
- No DOI is printed for any item except the arXiv id on `doshi2017towards`.
- `solaiman2019bt` has no page range. Its author list and venue were not verified. Do not cite it until the PDF is in hand. `[CITATION NEEDED]`
- `vattam2021robotxai` has no page range. `[CITATION NEEDED]`
- The code's own name for the semantic test is `BTRACE_SEMANTIC_HP_2015_ADAPTED` (`semantic_causality.py` module comment). The manuscripts cite the 2005 paper and the 2016 book. They do not cite a 2015 journal article. `[CITATION NEEDED]` if the thesis claims the 2015 updated definition by year. Do not invent that bibitem here.
- Unresolved keys: none. Every `\cite` found in the two TeX files has a matching `\bibitem` in that same file. This was checked by extracting cite keys and bibitem keys from each file during inventory (see the grep recorded in the investigation). A second mechanical diff was not saved as a script output. `[GAP: saved cite-versus-bibitem diff file.]`

## What the experiments actually compare

These are implemented baselines, not additional papers:

| method | contribution relative to BTCause, as measured |
| --- | --- |
| M0 | Reports the failed node. Strict 14/120. |
| M1 | Almost always abstains. Strict 0/120. |
| M2 | Model diagnosis whose strict claim matched M0 on 120/120 in the sealed comparison. |
| B1 | Earliest unsatisfied-requirement gap of the failed skill. Strict 10/120. |
| B2 | Single parameter mismatch, else abstain. Strict 0/120. |
| B1P | Same strict totals as B1. Not in the five-method union. |
| BTCause | Semantic actual-cause selection. Strict 84/120. Abstains on 18/18 healthy trees. |

Literature themes that the drafts name, and the limited claim that is safe:

| theme | keys present | safe comparison |
| --- | --- | --- |
| BT synthesis from demonstrations | `wathieu2022re`, `solaiman2019bt` | The repository contains an RE:BT-Espresso lineage. The 120-scenario study does not evaluate Espresso minimization. |
| BT as a representation | `colledanchise2018bt` | The object of diagnosis is a behavior tree. The book is not an experimental baseline. |
| Actual causality | `halpern2005causes`, `halpern2016actual` | BTCause implements a documented adaptation, not the full definition. See `06`. |
| do-calculus / causal discovery | `pearl2009causality`, `spirtes2000causation` | Cited in the 10-plus related work. No do-calculus estimator is the headline diagnoser. |
| Sequential patterns and changepoints | `pei2001prefixspan`, `killick2012pelt`, `truong2020ruptures` | Stage 2 uses these families of algorithms. Stage 16 does not score PrefixSpan motifs. |
| XAI and local explanations | `gunning2019xai`, `doshi2017towards`, `ribeiro2016should`, `vattam2021robotxai` | Motivating citations only. LIME is not a baseline in the 120. |
| Graphs | `hagberg2008networkx` | NetworkX is a library used by the causal-graph stage. |

## Missing literature the thesis will need

No file in the manuscript set cites a behavior-tree repair paper, a py_trees paper, a KIOS paper, or a PyBullet paper. `[CITATION NEEDED]` for each of those topics. Do not fill them from memory in the manuscript until the PDF or DOI is recorded.

`coral_pipeline/requirements.txt` names py_trees 2.2.3, prefixspan 0.5.2, ruptures 1.1.10, networkx 3.6.1. Those are dependency pins, not citations.
