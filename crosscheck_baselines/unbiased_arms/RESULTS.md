# Unbiased-arms diagnosis run

Four labeled arms on HO-120 + 18 controls. Model is the frozen paper LLM
`gpt-4o-mini`, temperature 0.0, 3 reps, modal aggregate.
M2_failed_node is the current stacked protocol (failed node in the bundle).
M2_raw is the honest LLM diagnoser. M2_gaps tests ranking among unordered gaps.
M0 is failed-node reporting with no LLM. BTCause is timed separately with the frozen 18-flag stack.

- LLM calls used **1224** / cap **1242**
- tokens prompt 2265816 completion 72422
- fingerprints: {'fp_4590ff8d48': 201, 'model:gpt-4o-mini-2024-07-18': 1224, 'fp_31e909827a': 85, 'fp_e0d873e413': 48, 'fp_50981e0a30': 36, 'fp_32d32d2381': 20, 'fp_2ce04e492f': 46, 'fp_5632fb73e4': 20, 'fp_48eea167bf': 53, 'fp_b11ef98e16': 229, 'fp_3a3c79652c': 55, 'fp_65ae270b29': 46, 'fp_46509ebbc5': 60, 'fp_291119301d': 216, 'fp_f3e96e7d97': 65, 'fp_89ea449874': 33, 'fp_06e34e0f8b': 11}
- bundle+M0 wall_s 2.75
- LLM wall_s 310.37
- BTCause wall_s 599.93

## HO-120 SCORE-003 strict

| arm | CORRECT | WRONG | UNKNOWN | MULTIPLE |
| --- | ---: | ---: | ---: | ---: |
| M0 | 14 | 106 | 0 | 0 |
| M2_failed_node | 14 | 106 | 0 | 0 |
| M2_raw | 3 | 105 | 9 | 3 |
| M2_gaps | 12 | 85 | 23 | 0 |
| BTCause | 91 | 1 | 17 | 11 |

## HO-120 independent identity (planted subject)

| arm | CORRECT | WRONG | UNKNOWN | MULTIPLE |
| --- | ---: | ---: | ---: | ---: |
| M0 | 56 | 64 | 0 | 0 |
| M2_failed_node | 56 | 64 | 0 | 0 |
| M2_raw | 7 | 101 | 9 | 3 |
| M2_gaps | 41 | 56 | 23 | 0 |
| BTCause | 59 | 33 | 17 | 11 |

## SCORE-003 CORRECT per family (20 each)

| arm | STRUCTURAL | DEPENDENCY | SEMANTIC | RUNTIME | INITIAL_STATE | DECORATOR_MEMORY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| M0 | 4 | 6 | 0 | 4 | 0 | 0 |
| M2_failed_node | 4 | 6 | 0 | 4 | 0 | 0 |
| M2_raw | 0 | 0 | 0 | 3 | 0 | 0 |
| M2_gaps | 4 | 6 | 0 | 2 | 0 | 0 |
| BTCause | 20 | 20 | 15 | 4 | 17 | 15 |

## 18 controls (named a cause = false alarm)

| arm | named_a_cause | abstain |
| --- | ---: | ---: |
| M0 | 0 | 18 |
| M2_failed_node | 18 | 0 |
| M2_raw | 3 | 15 |
| M2_gaps | 5 | 13 |
| BTCause | 0 | 18 |

## Mean time per scenario (HO-120)

diagnose_s is the method cost after the trace exists. For M2 that is the sum of 3 API calls
(sequential equivalent of the frozen 3-rep protocol). total_s adds the symbolic execution.

| arm | mean exec_s | mean diagnose_s | mean total_s | median diagnose_s | p95 diagnose_s |
| --- | ---: | ---: | ---: | ---: | ---: |
| M0 | 0.0102 | 0.0 | 0.0102 | 0.0 | 0.0 |
| M2_failed_node | 0.0102 | 4.6763 | 4.6865 | 4.5217 | 6.3789 |
| M2_raw | 0.0102 | 4.2958 | 4.306 | 4.2933 | 5.0629 |
| M2_gaps | 0.0102 | 4.805 | 4.8152 | 4.6897 | 6.562 |
| BTCause | 0.0146 | 4.9585 | 4.9738 | 0.1567 | 7.3525 |

## LLM latency if 3 reps run in parallel (HO-120)

`diagnose_s` above is the sum of 3 API calls (cost of the frozen 3-rep protocol if sequential).
If the 3 reps of one scenario run together, latency is the max of the three:

| arm | mean parallel_s | median | p95 |
| --- | ---: | ---: | ---: |
| M2_failed_node | 1.756 | 1.663 | 2.387 |
| M2_raw | 1.602 | 1.577 | 2.044 |
| M2_gaps | 1.796 | 1.698 | 2.371 |

- new API calls **1224** / planned 1242 (18 trials reused from a 2-scenario smoke test of the same protocol)
- tokens prompt 2,265,816 completion 72,422 (~$0.38 at gpt-4o-mini $0.15/$0.60 per M)

## Bias check (not a target)

- M2_failed_node majority equals M0 claim on HO-120: **120** / 120
- M2_raw equals M0 claim: **4** / 120
- M2_gaps equals M0 claim: **96** / 120

## BTCause batch

- HO-120 n=120 wall_s=597.25 (mean 4.98s / scenario)
- controls n=18 wall_s=2.68
- prior X4 batch (same stack): HO-120 448.78s / 120, controls 3.17s / 18
- mean is a heavy tail: median diagnose_s **0.16s**; max **147.7s**

BTCause diagnose_s by family (20 each):

| family | mean | median | max |
| --- | ---: | ---: | ---: |
| STRUCTURAL | 0.94 | 0.09 | 10.47 |
| DEPENDENCY | 0.12 | 0.11 | 0.44 |
| SEMANTIC | 27.99 | 2.20 | 147.72 |
| RUNTIME | 0.30 | 0.25 | 0.96 |
| INITIAL_STATE | 0.22 | 0.18 | 0.59 |
| DECORATOR_MEMORY | 0.17 | 0.09 | 0.82 |

