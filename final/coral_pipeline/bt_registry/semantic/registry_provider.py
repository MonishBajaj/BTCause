"""Registry semantic store as a BehaviorKnowledgeProvider (R3).

Queries ONLY the R2 behavior semantic store. Never loads PlanRecord,
ExperienceRecord, diagnostics, success_rate, or node_signature.

Eligible knowledge is filtered by R2 trust/provenance rules.
Not wired into BTRACE causal candidate generation in R3.
"""

from __future__ import annotations

from typing import List, Optional

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.state_model import StatePredicate

from bt_registry.semantic.api import (
    BehaviorSemanticStore,
    eligible_for_future_btrace_semantic_use,
)
from bt_registry.semantic.knowledge import BehaviorKnowledgeEntry
from bt_registry.semantic.provider import (
    BehaviorKnowledgeResult,
    ConsumerKnowledgeHit,
    KnowledgeAudit,
    ProducerKnowledgeHit,
    assert_provider_has_no_forbidden_methods,
)

PROVIDER_ID_REGISTRY = "registry_behavior_semantics"


class RegistryBehaviorKnowledgeProvider:
    """Read-only Registry semantic adapter with eligibility filtering."""

    provider_id: str = PROVIDER_ID_REGISTRY

    def __init__(self, semantic_dir: str, *, default_domain_id: Optional[str] = None) -> None:
        self._store = BehaviorSemanticStore(str(semantic_dir))
        self._default_domain = default_domain_id
        assert_provider_has_no_forbidden_methods(self)

    @property
    def semantic_dir(self) -> str:
        return self._store.semantic_dir

    @property
    def store(self) -> BehaviorSemanticStore:
        return self._store

    def refresh(self) -> None:
        self._store.refresh()

    def _domain(self, domain_id: Optional[str]) -> Optional[str]:
        if domain_id is not None:
            return str(domain_id)
        return self._default_domain

    def _audit(self, entry: BehaviorKnowledgeEntry) -> KnowledgeAudit:
        return KnowledgeAudit(
            provider_id=self.provider_id,
            source_type=entry.provenance.source_type,
            trust_class=entry.provenance.trust_class,
            completeness=entry.completeness,
            domain_id=entry.domain_id,
            version=entry.version,
            knowledge_id=entry.knowledge_id,
            metadata={
                "fingerprint": entry.fingerprint(),
                "eligible_for_future_btrace_semantic_use": eligible_for_future_btrace_semantic_use(
                    entry
                ),
            },
        )

    def _eligible_entry(
        self, entry: Optional[BehaviorKnowledgeEntry]
    ) -> Optional[BehaviorKnowledgeEntry]:
        if entry is None:
            return None
        if not eligible_for_future_btrace_semantic_use(entry):
            return None
        return entry

    def get_catalogue_entry(
        self,
        schema_id: str,
        domain_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> Optional[BehaviorKnowledgeResult]:
        dom = self._domain(domain_id)
        if not dom:
            return None
        raw = self._store.get_behavior_knowledge(schema_id, dom, version=version)
        entry = self._eligible_entry(raw)
        if entry is None:
            return None
        return BehaviorKnowledgeResult(
            entry=entry.catalogue_entry(),
            audit=self._audit(entry),
        )

    def get_behavior_contract(
        self,
        schema_id: str,
        domain_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> Optional[BehaviorContract]:
        result = self.get_catalogue_entry(schema_id, domain_id=domain_id, version=version)
        return None if result is None else result.behavior_contract()

    def find_producers(
        self,
        predicate: StatePredicate,
        domain_id: Optional[str] = None,
        max_results: Optional[int] = None,
    ) -> List[ProducerKnowledgeHit]:
        dom = self._domain(domain_id)
        if not dom:
            return []
        # Index already drops EVALUATION_ONLY / FORBIDDEN; re-check eligibility
        hits: List[ProducerKnowledgeHit] = []
        for hit in self._store.find_producers(predicate, dom, max_results=None):
            if not eligible_for_future_btrace_semantic_use(hit.entry):
                continue
            hits.append(
                ProducerKnowledgeHit(
                    schema_id=hit.entry.behavior_schema_id,
                    binding=dict(hit.binding),
                    audit=self._audit(hit.entry),
                    entry=hit.entry.catalogue_entry(),
                )
            )
        hits.sort(key=lambda h: (h.schema_id, h.audit.version or 0, h.audit.knowledge_id or ""))
        if max_results is not None:
            return hits[: int(max_results)]
        return hits

    def find_consumers(
        self,
        predicate: StatePredicate,
        domain_id: Optional[str] = None,
        max_results: Optional[int] = None,
    ) -> List[ConsumerKnowledgeHit]:
        dom = self._domain(domain_id)
        if not dom:
            return []
        hits: List[ConsumerKnowledgeHit] = []
        for hit in self._store.find_consumers(predicate, dom, max_results=None):
            if not eligible_for_future_btrace_semantic_use(hit.entry):
                continue
            hits.append(
                ConsumerKnowledgeHit(
                    schema_id=hit.entry.behavior_schema_id,
                    binding=dict(hit.binding),
                    audit=self._audit(hit.entry),
                    entry=hit.entry.catalogue_entry(),
                )
            )
        hits.sort(key=lambda h: (h.schema_id, h.audit.version or 0, h.audit.knowledge_id or ""))
        if max_results is not None:
            return hits[: int(max_results)]
        return hits

    def get_parameter_roles(
        self,
        schema_id: str,
        domain_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> Optional[List[Optional[str]]]:
        result = self.get_catalogue_entry(schema_id, domain_id=domain_id, version=version)
        if result is None:
            return None
        params = result.entry.parameters
        if not params:
            return None
        roles = [p.role for p in params]
        if all(r is None for r in roles):
            return None
        return list(roles)

    def get_executable_template_ref(
        self,
        schema_id: str,
        domain_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> Optional[str]:
        dom = self._domain(domain_id)
        if not dom:
            return None
        raw = self._store.get_behavior_knowledge(schema_id, dom, version=version)
        entry = self._eligible_entry(raw)
        if entry is None:
            return None
        return entry.executable_template_ref

    def list_behavior_schemas(
        self, domain_id: Optional[str] = None
    ) -> List[str]:
        dom = self._domain(domain_id)
        schemas = []
        for sid in self._store.list_schema_ids(domain_id=dom):
            # Re-apply full eligibility (index uses weaker trust filter)
            if self.get_catalogue_entry(sid, domain_id=dom) is not None:
                schemas.append(sid)
        return schemas