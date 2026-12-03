# Registry Phase R5 — Executable Template Materialization

## Goal

After BTRACE has **already frozen** an INSERT/REPLACE intervention (schema B +
binding + structural location), Registry may supply a **faithful executable
template** for B.

Registry must **not** choose B, insertion/replacement location, or alternate
templates after replay failure.

## Separation from R4

| Phase | Question |
|---|---|
| R4 candidate discovery | Which schemas *might* produce gap predicate q? |
| R5 template materialization | How do I construct already-selected schema B? |

Separate APIs: `RegistryDiscoveryCatalogue` vs `RegistryTemplateMaterializer`.

## Modes (`BTRACE_TEMPLATE_MATERIALIZER`)

| Value | Behavior |
|---|---|
| `EXISTING_MATERIALIZER` (default) | Prompt-4/8 inferred subtree (`build_inferred_behavior_subtree`) |
| `REGISTRY_TEMPLATE_MATERIALIZER` | Post-freeze Registry template ref → domain resolver |
| `REGISTRY_THEN_EXISTING` | Pre-replay fallback only if template unavailable/invalid |

Requires `BTRACE_REGISTRY_SEMANTIC_DIR` + `BTRACE_REGISTRY_DOMAIN_ID` for Registry modes.

## Flow

```
causal gap → candidates → qualification → hypothesis → planner
  → FROZEN INSERT B / REPLACE A→B + binding
  → Registry template lookup(B, domain)
  → validate → resolve → structural mutate (BTRACE location)
  → executable replay → AC2/AC3
```

## Template refs

Reuse R2 field `executable_template_ref`, e.g. `kios_lab://behavior/screw/v1`.

Allowlisted schemes only. No `eval`, arbitrary imports, or filesystem code exec.

## KIOS resolver

`btrace.integrations.kios.template_resolver.KiosExecutableTemplateResolver`

Builds the **same** subtree as the existing inferred materializer from domain
world definition (equivalence for the 11 imported schemas).

## Hard stops

No pre-freeze lookup; no behavior/location choice; no replay template search;
no hidden multi-repair templates; no full-plan / node_signature / success_rate /
root_cause / benchmark templates; default path ≡ phase33/R4.
