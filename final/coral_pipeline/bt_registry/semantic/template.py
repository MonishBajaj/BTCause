"""R5: executable template references, frozen-intervention gate, validation.

Registry answers: \"BTRACE already selected B — construct B faithfully.\"
It must not choose B, location, or alternate templates after replay failure.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.executable_replay import (
    INT_INSERT_BEHAVIOR,
    INT_REPLACE_BEHAVIOR,
    ReplayIntervention,
)

from bt_registry.shared.provenance import (
    SOURCE_ADAPTER_METADATA,
    SOURCE_BENCHMARK_REFERENCE,
    SOURCE_DECLARED_DOMAIN_MODEL,
    SOURCE_DIAGNOSTIC_HISTORY,
    SOURCE_GENERATED_UNVERIFIED,
    SOURCE_VERIFIED_SEMANTIC_IMPORT,
    TRUST_EVALUATION_ONLY,
    TRUST_FORBIDDEN_CAUSAL,
    TRUST_SEMANTIC_CANDIDATE,
)

# Materializer modes (default = existing path)
MATERIALIZER_EXISTING = "EXISTING_MATERIALIZER"
MATERIALIZER_REGISTRY = "REGISTRY_TEMPLATE_MATERIALIZER"
MATERIALIZER_REGISTRY_THEN_EXISTING = "REGISTRY_THEN_EXISTING"  # pre-replay only

MATERIALIZER_MODES = frozenset(
    {
        MATERIALIZER_EXISTING,
        MATERIALIZER_REGISTRY,
        MATERIALIZER_REGISTRY_THEN_EXISTING,
    }
)

_ENV_MATERIALIZER = "BTRACE_TEMPLATE_MATERIALIZER"
_ENV_SEMANTIC_DIR = "BTRACE_REGISTRY_SEMANTIC_DIR"
_ENV_DOMAIN = "BTRACE_REGISTRY_DOMAIN_ID"

# Template trust: eligible sources for executable refs
ELIGIBLE_TEMPLATE_SOURCES = frozenset(
    {
        SOURCE_DECLARED_DOMAIN_MODEL,
        SOURCE_VERIFIED_SEMANTIC_IMPORT,
        SOURCE_ADAPTER_METADATA,
    }
)

FORBIDDEN_TEMPLATE_SOURCES = frozenset(
    {
        SOURCE_GENERATED_UNVERIFIED,
        SOURCE_BENCHMARK_REFERENCE,
        SOURCE_DIAGNOSTIC_HISTORY,
    }
)

# Allowlisted URI schemes for template refs
ALLOWED_TEMPLATE_SCHEMES = frozenset({"kios_lab", "workflow", "toy", "generic"})

_REF_RE = re.compile(
    r"^(?P<scheme>[a-zA-Z][a-zA-Z0-9_]*)"
    r"://behavior/(?P<schema>[A-Za-z_][A-Za-z0-9_]*)"
    r"/v(?P<version>\d+)$"
)

STATUS_OK = "TEMPLATE_OK"
STATUS_UNAVAILABLE = "TEMPLATE_UNAVAILABLE"
STATUS_INVALID = "TEMPLATE_INVALID"
STATUS_GATE_FAILED = "FROZEN_INTERVENTION_GATE_FAILED"
STATUS_UNSUPPORTED = "TEMPLATE_UNSUPPORTED"


@dataclass(frozen=True)
class ParsedTemplateRef:
    scheme: str
    schema_id: str
    version: int
    raw: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scheme": self.scheme,
            "schema_id": self.schema_id,
            "version": self.version,
            "raw": self.raw,
        }


def get_template_materializer_mode(default: str = MATERIALIZER_EXISTING) -> str:
    raw = (os.environ.get(_ENV_MATERIALIZER) or "").strip().upper()
    if not raw:
        return default
    # Accept short aliases
    aliases = {
        "EXISTING": MATERIALIZER_EXISTING,
        "REGISTRY": MATERIALIZER_REGISTRY,
        "REGISTRY_TEMPLATE": MATERIALIZER_REGISTRY,
        "REGISTRY_THEN_EXISTING": MATERIALIZER_REGISTRY_THEN_EXISTING,
    }
    mode = aliases.get(raw, raw)
    if mode not in MATERIALIZER_MODES:
        raise ValueError(
            f"invalid {_ENV_MATERIALIZER}={raw!r}; allowed: {sorted(MATERIALIZER_MODES)}"
        )
    return mode


def parse_template_ref(ref: str) -> Optional[ParsedTemplateRef]:
    text = str(ref or "").strip()
    match = _REF_RE.match(text)
    if not match:
        return None
    scheme = match.group("scheme")
    if scheme not in ALLOWED_TEMPLATE_SCHEMES:
        return None
    return ParsedTemplateRef(
        scheme=scheme,
        schema_id=match.group("schema"),
        version=int(match.group("version")),
        raw=text,
    )


@dataclass
class FrozenInterventionGate:
    """Assert schema/binding frozen before any Registry template lookup."""

    ok: bool
    status: str
    kind: Optional[str] = None
    behavior_schema: Optional[str] = None
    existing_behavior: Optional[str] = None
    binding: Dict[str, Any] = field(default_factory=dict)
    hypothesis_id: Optional[str] = None
    insertion_before: Optional[str] = None
    reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "status": self.status,
            "kind": self.kind,
            "behavior_schema": self.behavior_schema,
            "existing_behavior": self.existing_behavior,
            "binding": dict(self.binding),
            "hypothesis_id": self.hypothesis_id,
            "insertion_before": self.insertion_before,
            "reasons": list(self.reasons),
        }


def assert_frozen_intervention(intervention: ReplayIntervention) -> FrozenInterventionGate:
    reasons: List[str] = []
    kind = intervention.kind
    if kind not in {INT_INSERT_BEHAVIOR, INT_REPLACE_BEHAVIOR}:
        return FrozenInterventionGate(
            ok=False,
            status=STATUS_GATE_FAILED,
            kind=kind,
            reasons=["not_insert_or_replace"],
        )
    meta = dict(intervention.metadata or {})
    hypothesis_id = meta.get("hypothesis_id") or getattr(intervention, "hypothesis_id", None)
    if not hypothesis_id:
        # Some planners store id only on request; allow cause linkage via metadata
        hypothesis_id = meta.get("source_hypothesis_id")
    if not hypothesis_id:
        reasons.append("missing_hypothesis_id")

    if kind == INT_INSERT_BEHAVIOR:
        schema = str(intervention.subject or "")
        if not schema:
            reasons.append("missing_insert_schema_B")
        if not intervention.binding:
            reasons.append("missing_frozen_binding")
        if not intervention.insertion_before:
            reasons.append("missing_insertion_before")
        return FrozenInterventionGate(
            ok=not reasons,
            status=STATUS_OK if not reasons else STATUS_GATE_FAILED,
            kind=kind,
            behavior_schema=schema or None,
            binding=dict(intervention.binding or {}),
            hypothesis_id=str(hypothesis_id) if hypothesis_id else None,
            insertion_before=intervention.insertion_before,
            reasons=reasons,
        )

    # REPLACE
    existing = str(intervention.subject or "")
    schema_b = str(intervention.replacement_behavior or "")
    if not existing:
        reasons.append("missing_existing_A")
    if not schema_b:
        reasons.append("missing_replacement_B")
    if existing and schema_b and existing == schema_b:
        reasons.append("A_equals_B")
    if not intervention.binding:
        reasons.append("missing_frozen_binding")
    return FrozenInterventionGate(
        ok=not reasons,
        status=STATUS_OK if not reasons else STATUS_GATE_FAILED,
        kind=kind,
        behavior_schema=schema_b or None,
        existing_behavior=existing or None,
        binding=dict(intervention.binding or {}),
        hypothesis_id=str(hypothesis_id) if hypothesis_id else None,
        reasons=reasons,
    )


@dataclass
class TemplateFootprint:
    root_type: Optional[str]
    node_count: int
    action_schemas: List[str]
    child_type_names: List[str]
    authorized_schema: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "root_type": self.root_type,
            "node_count": self.node_count,
            "action_schemas": list(self.action_schemas),
            "child_type_names": list(self.child_type_names),
            "authorized_schema": self.authorized_schema,
        }


def _walk_nodes(node: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    out = [node]
    for child in node.get("children") or []:
        if isinstance(child, Mapping):
            out.extend(_walk_nodes(child))
    return out


def compute_footprint(subtree: Mapping[str, Any], authorized_schema: str) -> TemplateFootprint:
    nodes = _walk_nodes(subtree)
    actions: List[str] = []
    types: List[str] = []
    for n in nodes:
        t = str(n.get("type_name") or "")
        types.append(t)
        name = str(n.get("name") or "")
        if t == "action" or name.startswith("action:"):
            # action: screw(a, b, ...)
            body = name.split(":", 1)[-1].strip()
            schema = body.split("(", 1)[0].strip()
            if schema:
                actions.append(schema)
    return TemplateFootprint(
        root_type=str(subtree.get("type_name") or "") or None,
        node_count=len(nodes),
        action_schemas=sorted(set(actions)),
        child_type_names=sorted(set(types)),
        authorized_schema=authorized_schema,
    )


def validate_no_hidden_repair(
    footprint: TemplateFootprint, authorized_schema: str
) -> List[str]:
    """Reject independent action schemas other than authorized B."""
    errors: List[str] = []
    for schema in footprint.action_schemas:
        if schema != authorized_schema:
            errors.append(f"hidden_repair_action:{schema}")
    return errors


@dataclass
class TemplateResolution:
    status: str
    template_ref: Optional[str] = None
    parsed: Optional[ParsedTemplateRef] = None
    subtree: Optional[Dict[str, Any]] = None
    footprint: Optional[TemplateFootprint] = None
    materialization_source: str = "REGISTRY_TEMPLATE"
    provenance: Dict[str, Any] = field(default_factory=dict)
    reasons: List[str] = field(default_factory=list)
    lookup_count: int = 0

    @property
    def ok(self) -> bool:
        return self.status == STATUS_OK and self.subtree is not None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "ok": self.ok,
            "template_ref": self.template_ref,
            "parsed": None if self.parsed is None else self.parsed.to_dict(),
            "materialization_source": self.materialization_source,
            "footprint": None if self.footprint is None else self.footprint.to_dict(),
            "provenance": dict(self.provenance),
            "reasons": list(self.reasons),
            "lookup_count": self.lookup_count,
            "no_reference_tree": True,
            "no_template_search": True,
        }


@dataclass
class TemplateQueryStats:
    lookups: int = 0
    schemas: List[str] = field(default_factory=list)
    after_freeze: int = 0
    before_freeze_attempts: int = 0
    rejected: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "lookups": self.lookups,
            "schemas": list(self.schemas),
            "after_freeze": self.after_freeze,
            "before_freeze_attempts": self.before_freeze_attempts,
            "rejected": self.rejected,
        }


# Process-wide instrumentation for order-of-events tests
_TEMPLATE_STATS = TemplateQueryStats()


def template_query_stats() -> TemplateQueryStats:
    return _TEMPLATE_STATS


def reset_template_query_stats() -> None:
    global _TEMPLATE_STATS
    _TEMPLATE_STATS = TemplateQueryStats()
