# Paper-Ready End-to-End Table (Evidence D)

| Scenario | Fault family | Repairability | BTRACE result | True cause? | True guidance? | Oracle-aligned /3 | Valid /3 | Mission /3 | Strict /3 | Primary limitation |
|----------|--------------|---------------|---------------|-------------|----------------|-------------------|----------|------------|-----------|-------------------|
| BT01 | — | — | NOT_INVOKED | — | — | — | — | SUCCESS | — | N/A |
| BT02 | — | — | NOT_INVOKED | — | — | — | — | SUCCESS | — | N/A |
| BT03 | MISSING_BEHAVIOR | DIRECT_STATIC | CONFIRMED (CONFIRMED) | Yes | Yes | 0/3 | 3/3 | 1/3 | 0/3 | KIOS_CORRECT_CONCEPT_WRONG_LOCATION |
| BT04 | SUBSTITUTION | DIRECT_STATIC | UNKNOWN (POSSIBLE) | Yes | Yes | 2/3 | 3/3 | 0/3 | 0/3 | VALID_ALIGNED_REPAIR_EXECUTION_FAILURE |
| BT05 | PARAMETER_GROUNDING | AMBIGUOUS_STATIC | UNKNOWN (POSSIBLE_UNCONFIRMED) | Yes | Yes | 3/3 | 3/3 | 0/3 | 0/3 | VALID_ALIGNED_REPAIR_EXECUTION_FAILURE |
| BT06 | BLOCKING_STRUCTURE | DIRECT_STATIC | CONFIRMED (CONFIRMED) | Yes | Yes | 0/3 | 0/3 | 0/3 | 0/3 | KIOS_GENERATION_FAILURE |
| BT07 | ORDERING | AMBIGUOUS_STATIC | UNKNOWN (ABSENT) | No | No | 3/3 | 3/3 | 0/3 | 0/3 | UPSTREAM_BTRACE_CAUSE_MISSING |
| BT08 | NULL_EFFECT | NON_STATIC | UNKNOWN (ABSENT) | No | No | 0/3 | 3/3 | 0/3 | 0/3 | PERSISTENT_RUNTIME_ENVIRONMENT_LIMIT |
| BT09 | MID_RUN_STATE | NON_STATIC | UNKNOWN (POSSIBLE_UNCONFIRMED) | Yes | Yes | 0/3 | 3/3 | 0/3 | 0/3 | KIOS_WRONG_CAUSAL_EDIT |
| BT10 | STRUCTURAL_BRANCH_MISPLACEMENT | DIRECT_STATIC | UNKNOWN (ABSENT) | No | No | 3/3 | 3/3 | 0/3 | 0/3 | UPSTREAM_BTRACE_CAUSE_MISSING |
