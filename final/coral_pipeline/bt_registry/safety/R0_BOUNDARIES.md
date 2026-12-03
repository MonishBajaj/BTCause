# Registry Phase R0 — Boundaries

## Purpose

Protect the frozen Prompt-10 BTRACE causal architecture while Registry work
proceeds independently.

Authoritative corrected-fidelity result: **8/12 correct, 0 wrong, 4 healthy UNKNOWN**.

## Modes

| Mode | Meaning |
|---|---|
| `BTRACE_REGISTRY_MODE=OFF` | Registry not consulted by causal evaluation |
| `BTRACE_REGISTRY_MODE=PASSIVE` | Registry may load/initialize; **must not** influence diagnosis |

No ACTIVE / semantic-integration mode in R0.

## Forbidden → causal APIs

`success_rate`, `node_signature`, `root_cause` / `stored_root_cause`, full/reference
trees, `benchmark_expected_repair`, `benchmark_labels`, `previously_successful_repair`,
`ground_truth`, `expected_root_cause`, …

These may remain for planning / reporting / offline eval only.

## Coupling today

- BTRACE causal core: **no** `bt_registry` imports
- Registry → BTRACE util only: `structure_map_from_btml` at VH registration
- Writeback: BTRACE explanation outcome → Registry `ExecutionRecord` (includes optional `root_cause`); **not** used by retrieval ranking contents

## R0 deliverables

- `bt_registry/safety/*` — modes, forbidden flows, passive session, identity harvest
- `btrace/integrations/scripts/evaluate_registry_r0_baseline.py` — OFF vs PASSIVE runs
- `btrace/tests/test_registry_r0_safety_baseline.py` — regression/characterization

## Hard stop

If PASSIVE changes a diagnosis, or forbidden fields reach hypothesis generation /
AC / final diagnosis, stop and revert.
