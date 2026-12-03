# Registry Phase R4 — Candidate Discovery

## Goal

Allow trusted Registry semantics to expand the **producer candidate discovery
set** after a causal gap exists — without changing qualification, hypothesis
rules, AC, or final diagnosis.

## Integration surface

`bt_registry.semantic.candidate_discovery.RegistryDiscoveryCatalogue`

Wrapped at KIOS orchestration (`pipeline.py` via `maybe_wrap_registry_discovery`).
**No frozen `btrace/shared` causal module edits.**

## Modes

| Env | Meaning |
|---|---|
| `BTRACE_CANDIDATE_DISCOVERY=CATALOGUE_ONLY` (default) | Pre-R4 identity |
| `BTRACE_CANDIDATE_DISCOVERY=CATALOGUE_PLUS_REGISTRY_DISCOVERY` | Merge Registry producers |

Requires `BTRACE_REGISTRY_SEMANTIC_DIR` (+ optional domain / max bound).

## Gap-first

Registry `find_producers` runs only inside catalogue `find_producers`, which
BTRACE calls from `CausalGapAnalyzer._follow_unsatisfied` after an unsatisfied
requirement.

## Authority

- Existing catalogue schemas remain authoritative (no Registry overwrite).
- Registry may **supplement** schemas absent from the catalogue (COMPLETE_DECLARED only).
- Conflicts (catalogue knows B but does not provide q; Registry claims it does) → skip + record.

## Hard stop

No templates, no success history, no root-cause priors, no tree retrieval.
