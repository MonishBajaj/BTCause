# E5 End-to-End Synthesis

**Benchmark:** INDEPENDENT_E2E_BT10_V1  
**Date:** 2026-08-28T22:07:03.993552+00:00  
**Verdict:** E5_E2E_SYNTHESIS_READY_FOR_PAPER_INTEGRATION

---

## Executive Summary

The independent end-to-end benchmark exposes distinct failure modes across the diagnosis-to-repair pipeline. BTRACE represented the injected cause in five of eight failing BTs without incorrectly resolving any of the remaining cases. Among the five scenarios with true-compatible BTRACE guidance, downstream KIOS generation produced oracle-aligned edits in five of fifteen trials. All five were structurally valid, but none completed the mission, leaving zero strict end-to-end causal successes. Separately, KIOS sometimes reconstructed oracle-correct static repairs even when BTRACE had missed the true cause, showing that downstream generative repair can contribute independent task reasoning and should not be treated as a deterministic executor of BTRACE diagnoses.

---

## Research Question Answers

### E2E-RQ1 — Healthy behavior (2/2 controls)

Both frozen healthy task-context variants (BT01/S0_A, BT02/S0_B) executed successfully with zero BTRACE and zero KIOS repair invocations.

### E2E-RQ2 — BTRACE causal diagnosis (8 faults)

| Metric | Result |
|--------|--------|
| True-cause hypothesis coverage | 5/8 (62.5%) |
| Confirmed correct | 2/8 (BT03, BT06) |
| Possible/unconfirmed | 3/8 (BT04, BT05, BT09) |
| Wrong resolved | 0/8 |
| Package UNKNOWN | 6/8 |
| Repair eligible | 8/8 |
| True-compatible guidance | 5/8 |

UNKNOWN packages with true cause present: BT04, BT05, BT09.  
UNKNOWN with true cause absent: BT07, BT08, BT10.

### E2E-RQ3 — Diagnosis → repair translation (15 trials, true-compatible guidance)

- Oracle-aligned: **5/15 (33.3%)**
- Oracle-aligned + valid: **5/15**
- Mission among oracle-aligned valid: **0/5**
- Strict E2E: **0/15**

Breakdown: BT03 wrong-location (0/3 oracle); BT04 substitution 2/3; BT05 parameter 3/3; BT06 no candidate 0/3; BT09 no compensation 0/3.

### Independent KIOS recovery (9 trials, BTRACE cause absent)

- BT07 ordering: 3/3 oracle-aligned
- BT08 NullEffect: 0/3
- BT10 structural: 3/3 oracle-aligned
- Combined: **6/9 (66.7%)** — does NOT count toward BTRACE-guided metrics

### E2E-RQ4–RQ7 — Validity, mission, strict chain

| Metric | Result |
|--------|--------|
| Candidates generated | 21/24 (87.5%) |
| Structurally valid | 21/24 |
| Heuristic tree-diff alignment (historical E4) | 18/24 — NOT causal |
| Oracle causal alignment (E4.2 authoritative) | 11/24 (45.8%) |
| Mission success | 1/24 (4.2%) |
| Strict BTRACE-guided E2E | 0/24 |

### E2E-RQ8 — Stage losses

Primary bottlenecks: upstream BTRACE miss (BT07, BT08, BT10); generation failure (BT06); wrong location (BT03); execution failure after valid alignment (BT04, BT05); runtime limit (BT08); wrong causal edit (BT09).

### E2E-RQ9 — Paper evidence contribution

Evidence D adds a frozen complete-pipeline validation block separate from Lamp/G3/P6 (diagnosis), P7/P8.5 (repair), and P9 (systems). It enables stage-level E2E measurement within one task family.

---

## BT03_R2 Case Study

Mission success with oracle_causal_alignment=false and correct_edit_wrong_location=true. Demonstrates mission success ≠ causal repair correctness.

---

## Protocol Disclosures

1. **Smoke test:** EXTRA_ENGINEERING_SMOKE_NO_RETUNING — 25 total live KIOS calls, 24 formal trials.
2. **Scoring correction:** E4.1 detected heuristic alignment mismatch; E4.2 read-only oracle rescoring. Not algorithm retuning.

---

## Authoritative Numbers (do not conflate)

| Question | Metric | Value |
|----------|--------|-------|
| Overall oracle KIOS alignment | oracle_causal_alignment | 11/24 |
| BTRACE→KIOS translation | true-compatible oracle-aligned | **5/15** |
| Independent KIOS recovery | cause-absent oracle-aligned | 6/9 |
| Mission repair success | mission_success | 1/24 |
| Strict causal E2E | strict_e2e_rescored | 0/24 |
