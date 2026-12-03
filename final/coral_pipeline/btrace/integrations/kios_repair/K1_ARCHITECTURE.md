# K1 — BTRACE ↔ kios-main Repair Interface Architecture

## Beginner-friendly concepts

| Concept | Meaning | Example |
|---|---|---|
| **Failed execution node** | Where the BT *visibly* stopped | screw precondition fails |
| **Possible cause** | BTRACE-supported but **unconfirmed** explanation | “maybe missing change_tool” |
| **Confirmed cause** | BTRACE **validated** explanation | Present(change_tool)=FALSE (replay-confirmed) |
| **Repair** | kios-main modification intended to recover the task | rewrite / insert subtree |
| **Repair success** | Mission succeeds after repair | **does not** prove causal correctness |

These may differ: tip = screw precondition, confirmed cause = missing `change_tool` earlier.

## Three systems

1. **BTRACE** — “What caused this failure?” (frozen)
2. **ORIGINAL_KIOS_MAIN** — “How should the BT be repaired?” (unchanged)
3. **Orchestration (`integrations/kios_repair`)** — neutral DTOs / adapters only

## Closed loop (future K2; not executed in K1)

```
                    FAILED BT
                       │
                       ▼
                    BTRACE
                       │
          ┌────────────┴─────────────┐
          │                          │
    confirmed cause           final UNKNOWN
          │                          │
          │                 supported possible?
          │                    /           \
          │                  YES            NO
          │                   │              │
          ▼                   ▼              ▼
   CONFIRMED GUIDANCE   POSSIBLE GUIDANCE  NO BTRACE
                                           REPAIR TARGET
          \                   /
           \                 /
            ▼               ▼
          BTRACE-ASSISTED KIOS
                   │
                   ▼
             REPAIR PROPOSAL
                   │
                   ▼
                EXECUTE
                   │
                   ▼
           REPAIR VALIDATION
                   │
                   ▼
              EVALUATION

Meanwhile ORIGINAL_KIOS_MAIN runs separately with no BTRACE guidance.

NO arrow: Repair Validation → BTRACE diagnosis.
```

## Assisted authority

```
CONFIRMED BTRACE root cause
        ↓ (else)
POSSIBLE BTRACE root cause(s)  [all retained; no arbiter]
        ↓ (else)
NO BTRACE-guided repair target
```

Failed node remains **execution context**, never causal authority under assisted mode.

## Package layout

```
btrace/integrations/kios/          # runtime / counterfactual execution (unchanged role)
btrace/integrations/kios_repair/   # K1 interface (this package)
```

## Hard rules

- No live LLM / repair runs in K1
- No repair → diagnosis feedback APIs
- No oracle / reference trees in causal packages
- No changes to frozen BTRACE causal core or ORIGINAL_KIOS_MAIN
