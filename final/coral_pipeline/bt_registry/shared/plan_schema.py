"""Plan representation / lifecycle enums (Registry schema v2).

Artifact origin (``source_kind``) records how a plan artifact entered the Registry.
Runtime retrieval is not a persisted ``source_kind`` — it is an orchestration event.
"""

from __future__ import annotations

# Representation types
REPRESENTATION_BTML = "BTML"
REPRESENTATION_KIOS_JSON = "KIOS_JSON"

REPRESENTATION_TYPES = frozenset({REPRESENTATION_BTML, REPRESENTATION_KIOS_JSON})

# Lifecycle states (retrieval eligibility enforced by matching.lifecycle helpers)
LIFECYCLE_CANDIDATE = "CANDIDATE"
LIFECYCLE_ACTIVE = "ACTIVE"
LIFECYCLE_FAILED = "FAILED"
LIFECYCLE_SUPERSEDED = "SUPERSEDED"

LIFECYCLE_STATES = frozenset(
    {LIFECYCLE_CANDIDATE, LIFECYCLE_ACTIVE, LIFECYCLE_FAILED, LIFECYCLE_SUPERSEDED}
)

# Default for legacy v1 plans and newly registered VH trees (preserves retrieval behavior)
LIFECYCLE_DEFAULT_LEGACY = LIFECYCLE_ACTIVE

# Artifact origin — how the stored plan was produced (not how it was fetched at runtime)
SOURCE_PLANNED = "PLANNED"
SOURCE_GENERATED = "GENERATED"
SOURCE_REPAIRED = "REPAIRED"
SOURCE_IMPORTED = "IMPORTED"

SOURCE_KINDS = frozenset({SOURCE_PLANNED, SOURCE_GENERATED, SOURCE_REPAIRED, SOURCE_IMPORTED})

SOURCE_DEFAULT_LEGACY = SOURCE_PLANNED

# Extension expectations per representation (storage validation only)
EXPECTED_EXTENSIONS = {
    REPRESENTATION_BTML: (".btml",),
    REPRESENTATION_KIOS_JSON: (".json",),
}

# Repair lineage — MUST NOT be used as BTRACE causal evidence
REPAIR_LINEAGE_CAUSAL_USAGE = "FORBIDDEN_CAUSAL"
