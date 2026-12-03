# Registry Phase R2 — Behavior Knowledge Layer

## Goal

Add independently retrievable **behavior-level semantic knowledge** to the
Registry without connecting it to BTRACE causal reasoning.

## Single source of truth (Option B)

Registry stores a DTO (`BehaviorKnowledgeEntry.contract_payload`) that is exactly
`BehaviorContract.to_dict()` / `from_dict()`. Round-trip via `catalogue_entry()`
preserves `CatalogueEntry` fields (parameter_schema, BehaviorParameter roles).

No parallel `RegistryBehaviorContract` dialect.

## Layout

```text
semantic/<domain_id>/<schema_id>__v<N>.json
```

Separate from plan documents under `cards/`. Plans may later *reference*
`behavior_schema_id`; they do not embed mutable contract copies.

## Query API (Registry-internal)

- `get_behavior_knowledge(schema_id, domain_id, version=None)` → latest trusted by default
- `find_producers(predicate, domain_id, max_results=None)`
- `find_consumers(predicate, domain_id, max_results=None)`
- `get_parameter_roles` / `get_executable_template_ref`

No `get_best_*`. No success_rate / root_cause / node_signature ranking.

## Completeness

| Value | Meaning |
|---|---|
| COMPLETE_DECLARED | Absence of a requirement can be meaningful |
| PARTIAL_DECLARED | Absence does **not** prove unnecessary |
| INFERRED | Non-authoritative |
| UNKNOWN | Explicit unknown |

## Hard stop

No `BehaviorKnowledgeProvider`. No BTRACE catalogue routing. No candidate
generation into diagnosis. PASSIVE may load semantics with
`fed_to_diagnosis=false`.
