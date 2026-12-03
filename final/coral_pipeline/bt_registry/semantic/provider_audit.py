"""Provider comparison / conflict audit (R3) — does not change BTRACE behavior."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE, StatePredicate

from bt_registry.semantic.provider import (
    CONFLICT_CONFLICT,
    CONFLICT_CONSISTENT,
    CONFLICT_REGISTRY_SUPPLEMENT,
    CONFLICT_UNKNOWN,
    BehaviorKnowledgeProvider,
    ProviderConflictReport,
)


def _contract_fingerprint(result) -> Optional[str]:
    if result is None:
        return None
    import hashlib
    import json

    blob = json.dumps(result.entry.contract.to_dict(), sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _roles(result) -> Optional[List[Optional[str]]]:
    if result is None:
        return None
    params = result.entry.parameters
    if not params:
        return None
    return [p.role for p in params]


def compare_schema(
    left: BehaviorKnowledgeProvider,
    right: BehaviorKnowledgeProvider,
    schema_id: str,
    domain_id: str,
) -> ProviderConflictReport:
    """Compare one schema across two providers. No merge / voting."""
    a = left.get_catalogue_entry(schema_id, domain_id=domain_id)
    b = right.get_catalogue_entry(schema_id, domain_id=domain_id)
    if a is None and b is None:
        status = CONFLICT_UNKNOWN
    elif a is not None and b is None:
        status = CONFLICT_UNKNOWN  # right missing — not a merge
    elif a is None and b is not None:
        # Registry-only supplement relative to catalogue-first ordering
        status = CONFLICT_REGISTRY_SUPPLEMENT
        if left.provider_id.startswith("registry"):
            status = CONFLICT_UNKNOWN
    else:
        assert a is not None and b is not None
        fa, fb = _contract_fingerprint(a), _contract_fingerprint(b)
        if fa == fb and _roles(a) == _roles(b):
            status = CONFLICT_CONSISTENT
        else:
            status = CONFLICT_CONFLICT
    return ProviderConflictReport(
        schema_id=schema_id,
        domain_id=domain_id,
        status=status,
        left_provider_id=left.provider_id,
        right_provider_id=right.provider_id,
        details={
            "left_present": a is not None,
            "right_present": b is not None,
            "left_fingerprint": _contract_fingerprint(a),
            "right_fingerprint": _contract_fingerprint(b),
            "left_roles": _roles(a),
            "right_roles": _roles(b),
            "left_completeness": None if a is None else a.audit.completeness,
            "right_completeness": None if b is None else b.audit.completeness,
        },
    )


def compare_behavior_knowledge_providers(
    left: BehaviorKnowledgeProvider,
    right: BehaviorKnowledgeProvider,
    domain_id: str,
    *,
    predicates: Optional[Sequence[StatePredicate]] = None,
) -> Dict[str, Any]:
    """Diagnostic comparison report. Never mutates knowledge or BTRACE state."""
    left_schemas = set(left.list_behavior_schemas(domain_id=domain_id))
    right_schemas = set(right.list_behavior_schemas(domain_id=domain_id))
    all_schemas = sorted(left_schemas | right_schemas)
    schema_reports = [
        compare_schema(left, right, sid, domain_id).to_dict() for sid in all_schemas
    ]
    producer_diffs: List[Dict[str, Any]] = []
    consumer_diffs: List[Dict[str, Any]] = []
    for pred in predicates or []:
        lp = {h.schema_id for h in left.find_producers(pred, domain_id=domain_id)}
        rp = {h.schema_id for h in right.find_producers(pred, domain_id=domain_id)}
        if lp != rp:
            producer_diffs.append(
                {
                    "predicate": pred.to_dict(),
                    "left_only": sorted(lp - rp),
                    "right_only": sorted(rp - lp),
                    "status": CONFLICT_CONFLICT,
                }
            )
        else:
            producer_diffs.append(
                {
                    "predicate": pred.to_dict(),
                    "left_only": [],
                    "right_only": [],
                    "status": CONFLICT_CONSISTENT,
                }
            )
        lc = {h.schema_id for h in left.find_consumers(pred, domain_id=domain_id)}
        rc = {h.schema_id for h in right.find_consumers(pred, domain_id=domain_id)}
        consumer_diffs.append(
            {
                "predicate": pred.to_dict(),
                "left_only": sorted(lc - rc),
                "right_only": sorted(rc - lc),
                "status": CONFLICT_CONSISTENT if lc == rc else CONFLICT_CONFLICT,
            }
        )
    n_conflict = sum(1 for r in schema_reports if r["status"] == CONFLICT_CONFLICT)
    n_consistent = sum(1 for r in schema_reports if r["status"] == CONFLICT_CONSISTENT)
    return {
        "domain_id": domain_id,
        "left_provider_id": left.provider_id,
        "right_provider_id": right.provider_id,
        "left_schemas": sorted(left_schemas),
        "right_schemas": sorted(right_schemas),
        "missing_on_right": sorted(left_schemas - right_schemas),
        "extra_on_right": sorted(right_schemas - left_schemas),
        "schema_reports": schema_reports,
        "producer_diffs": producer_diffs,
        "consumer_diffs": consumer_diffs,
        "n_conflict": n_conflict,
        "n_consistent": n_consistent,
        "source_priority_documented": [
            "declared_domain_catalogue",
            "verified_registry_semantic_import",
            "partial_or_inferred_registry_semantic",
        ],
        "merge_policy": "NO_SILENT_MERGE",
    }


class AuditOnlyCompositeProvider:
    """Ordered providers for audit only — never merges into one causal set.

    ``primary`` answers all read methods. ``secondary`` is consulted only by
    ``audit_conflicts``. Registry contribution to candidate sets is disabled.
    """

    provider_id: str = "audit_only_composite"

    def __init__(
        self,
        primary: BehaviorKnowledgeProvider,
        secondary: Optional[BehaviorKnowledgeProvider] = None,
        *,
        domain_id: Optional[str] = None,
    ) -> None:
        self.primary = primary
        self.secondary = secondary
        self._domain_id = domain_id

    def get_catalogue_entry(self, schema_id, domain_id=None, version=None):
        return self.primary.get_catalogue_entry(schema_id, domain_id=domain_id, version=version)

    def get_behavior_contract(self, schema_id, domain_id=None, version=None):
        return self.primary.get_behavior_contract(schema_id, domain_id=domain_id, version=version)

    def find_producers(self, predicate, domain_id=None, max_results=None):
        return self.primary.find_producers(predicate, domain_id=domain_id, max_results=max_results)

    def find_consumers(self, predicate, domain_id=None, max_results=None):
        return self.primary.find_consumers(predicate, domain_id=domain_id, max_results=max_results)

    def get_parameter_roles(self, schema_id, domain_id=None, version=None):
        return self.primary.get_parameter_roles(schema_id, domain_id=domain_id, version=version)

    def get_executable_template_ref(self, schema_id, domain_id=None, version=None):
        return self.primary.get_executable_template_ref(
            schema_id, domain_id=domain_id, version=version
        )

    def list_behavior_schemas(self, domain_id=None):
        return self.primary.list_behavior_schemas(domain_id=domain_id)

    def audit_conflicts(self, domain_id: Optional[str] = None, predicates=None) -> Dict[str, Any]:
        if self.secondary is None:
            return {"status": CONFLICT_UNKNOWN, "reason": "no_secondary"}
        dom = domain_id or self._domain_id
        if not dom:
            return {"status": CONFLICT_UNKNOWN, "reason": "domain_required"}
        return compare_behavior_knowledge_providers(
            self.primary, self.secondary, dom, predicates=predicates
        )
