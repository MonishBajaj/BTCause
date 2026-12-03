# Registry Phase R6 — Scaling / Indexing / Caching

## Goal

Make Registry semantic queries scale while remaining **semantically transparent**:

same query + same store + same config → same candidates / templates / diagnoses.

No new causal capabilities. Integration defaults unchanged.

## Pre-R6 bottleneck

`find_producers` / `find_consumers` scanned all eligible entries (O(n)).
`predicate_functor_key` existed but was unused for narrowing.

## Indexes (derived)

| Index | Key | Value |
|---|---|---|
| schema | `(domain, schema)` | versioned entries (latest = last) |
| id | `(domain, schema, version)` | entry |
| producer | `(domain, functor/arity)` | candidate entries |
| consumer | `(domain, functor/arity)` | candidate entries |
| template | `executable_template_ref` | entry |

Normalized key: `functor/arity` (e.g. `hold/2`) — no grounded object names.

Final match still uses `unify_terms` + `effect_satisfies_predicate`.

## Cache

Query-result cache keyed by:

`(kind, revision, trust_policy_version, domain, predicate, value, negated, max_results)`

Invalidated on `put` / `delete` / `refresh` via monotonic store revision.

**Never caches:** diagnoses, hypotheses, AC, replay outcomes, mutated trees.

## Config (ablation)

| Env | Default | Meaning |
|---|---|---|
| `BTRACE_REGISTRY_INDEX` | ON | predicate index vs full scan |
| `BTRACE_REGISTRY_CACHE` | ON | query result cache |

Both modes must yield identical semantic results.

## Observability

`BehaviorSemanticStore.metrics_snapshot()` — diagnostics only;
`metrics_drive_causal_logic=false`.

## Hard stops

No success_rate / root_cause / full-plan indexes; no default discovery/materializer switch.
