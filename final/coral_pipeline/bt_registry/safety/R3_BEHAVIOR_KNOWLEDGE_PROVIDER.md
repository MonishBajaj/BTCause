# Registry Phase R3 — Behavior Knowledge Provider

## Goal

One read-only semantic interface (`BehaviorKnowledgeProvider`) that can answer
behavior knowledge questions from either:

- `DomainBehaviorCatalogue` (authoritative production-equivalent path)
- Registry semantic store (PASSIVE / independent tests only in R3)

## Routing decision

**PROVIDER_BUILT_NOT_ROUTED**

Frozen BTRACE causal modules still take `DomainBehaviorCatalogue` directly.
R3 does not edit those modules. Providers prove interface equivalence so R4 can
add a controlled integration surface.

## Modes

| Mode | Meaning |
|---|---|
| DIRECT_CATALOGUE | Existing BTRACE path (production-equivalent) |
| CATALOGUE_PROVIDER | Same semantics via provider adapter |
| REGISTRY_PASSIVE_PROVIDER | Registry provider initialized/audited, not used causally |

No `REGISTRY_ACTIVE` in R3.

## Safety

Forbidden methods: best-tree / success-rate / root-cause / repair / writes.
Registry provider filters to eligible trust/provenance only and never reads
plans, experiences, or diagnostics.

## Hard stop

No Registry candidate discovery, no template replay, no frozen-core edits.
