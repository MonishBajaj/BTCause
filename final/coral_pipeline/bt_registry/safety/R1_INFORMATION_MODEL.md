# Registry Phase R1 — Information Model

## Goal

Separate Registry knowledge into Plan / Experience / Diagnostic records with
provenance, domain enforcement, validation, and schema versioning — **without**
feeding BTRACE causal diagnosis.

## Compatibility strategy

- Keep `BTCard` / `ExecutionRecord` as façades for existing callers.
- Authoritative on-disk format: `RegistryDocument` (`schema_version=1`).
- Legacy BTCard JSON migrates explicitly via `migrate_legacy_card_dict`.
- `ExecutionRecord.root_cause` is a **non-authoritative** projection from
  `DiagnosticAnnotation`.

## Single source of truth

One versioned document per plan:

```text
cards/<plan_id>.json
  schema_version
  plan
  experiences[]
  diagnostics[]
```

`success_rate` is **derived** from experience outcomes only.

## Domain enforcement

`find_best_match(..., request_domain_id=...)` hard-filters unless
`allow_cross_domain=True`. `UNKNOWN` queries match only `UNKNOWN` cards.

## Hard stop

No BTRACE causal core edits. No BehaviorKnowledgeProvider. No candidate
generation into diagnosis.
