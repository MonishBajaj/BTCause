# B1 / B1P timing on HO-120

Frozen `heldout_paper/scripts/frozen_run_baselines.py` `run_b1` / `run_b1p`.
Same machine and protocol as `crosscheck_baselines/unbiased_arms/` M0 and BTCause:
symbolic run first (trace exists, not counted as diagnose), then time the method.
B1/B1P read the **stored** 18-flag `step9_causal_gaps.json` (not recomputed).
`diagnose_s` is one call of the frozen function, including SCORE-003 `finish()`.
B1P was timed after B1 in the same process, so its gap-file reads can hit the page cache
(B1 is the colder figure). No stored baseline outputs were modified.

- n = 120 HO-120 faulty scenarios
- PYTHONHASHSEED=0, 18-flag `HP_BTC` = ho18 raw_btrace
- trace obtain (excluded from diagnose): mean exec_s 0.0077

## Per-scenario diagnose_s (after the trace exists)

| method | median_s | mean_s | max_s | min_s | p95_s |
| --- | ---: | ---: | ---: | ---: | ---: |
| B1 | 0.000469 | 0.002346 | 0.037999 | 0.000177 | 0.009831 |
| B1P | 0.000309 | 0.001812 | 0.033074 | 0.000077 | 0.008625 |

Same numbers in milliseconds:

| method | median_ms | mean_ms | max_ms |
| --- | ---: | ---: | ---: |
| B1 | 0.469 | 2.346 | 37.999 |
| B1P | 0.309 | 1.812 | 33.074 |

## SCORE-003 buckets vs stored (must be unchanged)

Stored source: `heldout_paper/baselines/runs/baselines/scenarios/*/methods.json`.
Published HO-120 strict: B1 10/79/31/0, B1P 10/79/31/0 (CORRECT/WRONG/UNKNOWN/MULTIPLE).

| method | stored strict | timed strict | claim diffs | bucket diffs |
| --- | --- | --- | ---: | ---: |
| B1 | CORRECT 10 / WRONG 79 / UNKNOWN 31 / MULTIPLE 0 | CORRECT 10 / WRONG 79 / UNKNOWN 31 / MULTIPLE 0 | 0 | 0 |
| B1P | CORRECT 10 / WRONG 79 / UNKNOWN 31 / MULTIPLE 0 | CORRECT 10 / WRONG 79 / UNKNOWN 31 / MULTIPLE 0 | 0 | 0 |

| method | stored loose | timed loose |
| --- | --- | --- |
| B1 | CORRECT 15 / WRONG 74 / UNKNOWN 31 / MULTIPLE 0 | CORRECT 15 / WRONG 74 / UNKNOWN 31 / MULTIPLE 0 |
| B1P | CORRECT 15 / WRONG 74 / UNKNOWN 31 / MULTIPLE 0 | CORRECT 15 / WRONG 74 / UNKNOWN 31 / MULTIPLE 0 |

**Buckets unchanged:** timed B1 and B1P match the stored strict claims and buckets on all 120.

## diagnose_s by family (20 each)

| family | B1 median_ms | B1 mean_ms | B1 max_ms | B1P median_ms | B1P mean_ms | B1P max_ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| STRUCTURAL | 0.522 | 1.226 | 9.523 | 0.327 | 0.918 | 8.297 |
| DEPENDENCY | 0.420 | 0.450 | 0.872 | 0.269 | 0.292 | 0.393 |
| SEMANTIC | 3.286 | 10.875 | 37.999 | 2.620 | 8.868 | 33.074 |
| RUNTIME | 0.248 | 0.419 | 0.832 | 0.125 | 0.266 | 0.573 |
| INITIAL_STATE | 0.449 | 0.446 | 0.525 | 0.295 | 0.302 | 0.415 |
| DECORATOR_MEMORY | 0.444 | 0.663 | 3.421 | 0.222 | 0.225 | 0.436 |

M0 diagnose_s in the same unbiased_arms run was ~0 (extract `final_node`).
BTCause diagnose_s on the same machine: median 0.16s, mean 4.96s, max 147.7s.

