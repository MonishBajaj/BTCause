# Registry Phase R7 — Final Evaluation & Freeze

## Freeze

**FREEZE_REGISTRY_BTRACE_ARCHITECTURE**

## Defaults (unchanged)

- Discovery: `CATALOGUE_ONLY`
- Materializer: `EXISTING_MATERIALIZER`

Registry-assisted configs remain explicit for evaluation.

## Evaluation-only hook

`BTRACE_EVAL_CATALOGUE_EXCLUDE=schema1,schema2` — knowledge ablation only.

## Key scientific result

Removing `change_tool` from the local catalogue loses the MISSING diagnosis;
enabling Registry semantic discovery restores it — without changing causal rules.

Frozen 12-scenario score remains 8/12, wrong=0 (complementarity, not score chasing).
