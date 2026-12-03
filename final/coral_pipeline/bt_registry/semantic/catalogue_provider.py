"""DomainBehaviorCatalogue as a BehaviorKnowledgeProvider (R3).

Delegates to the existing catalogue — does not copy or rebuild contracts.
Production-equivalent path remains the catalogue itself; this adapter proves
interface equivalence without routing BTRACE causal modules.
"""

from __future__ import annotations

from typing import List, Optional

from btrace.shared.behavior_contract import SOURCE_DECLARED_DOMAIN_MODEL, BehaviorContract
from btrace.shared.domain_catalogue import DomainBehaviorCatalogue
from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE, StatePredicate

from bt_registry.semantic.knowledge import COMPLETENESS_COMPLETE_DECLARED
from bt_registry.semantic.provider import (
    BehaviorKnowledgeResult,
    ConsumerKnowledgeHit,
    KnowledgeAudit,
    ProducerKnowledgeHit,
    assert_provider_has_no_forbidden_methods,
)
from bt_registry.shared.provenance import TRUST_SEMANTIC_CANDIDATE

PROVIDER_ID_CATALOGUE = "domain_behavior_catalogue"


class DomainCatalogueKnowledgeProvider:
    """Read-only adapter around ``DomainBehaviorCatalogue``."""

    provider_id: str = PROVIDER_ID_CATALOGUE

    def __init__(
        self,
        catalogue: DomainBehaviorCatalogue,
        *,
        domain_id: str = "UNKNOWN",
        version: int = 1,
    ) -> None:
        self._catalogue = catalogue
        self._domain_id = str(domain_id)
        self._version = int(version)
        assert_provider_has_no_forbidden_methods(self)

    @property
    def catalogue(self) -> DomainBehaviorCatalogue:
        return self._catalogue

    def _audit(self, schema_id: str, *, source: Optional[str] = None) -> KnowledgeAudit:
        return KnowledgeAudit(
            provider_id=self.provider_id,
            source_type=str(source or SOURCE_DECLARED_DOMAIN_MODEL),
            trust_class=TRUST_SEMANTIC_CANDIDATE,
            completeness=COMPLETENESS_COMPLETE_DECLARED,
            domain_id=self._domain_id,
            version=self._version,
            knowledge_id=f"{self._domain_id}::{schema_id}::v{self._version}",
            metadata={"authority": "declared_domain_catalogue"},
        )

    def _resolve_domain(self, domain_id: Optional[str]) -> Optional[str]:
        if domain_id is None:
            return self._domain_id
        if domain_id != self._domain_id:
            return None  # domain mismatch → no results
        return domain_id

    def get_catalogue_entry(
        self,
        schema_id: str,
        domain_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> Optional[BehaviorKnowledgeResult]:
        if self._resolve_domain(domain_id) is None:
            return None
        if version is not None and int(version) != self._version:
            return None
        entry = self._catalogue.get_behavior(schema_id)
        if entry is None:
            return None
        return BehaviorKnowledgeResult(
            entry=entry,
            audit=self._audit(entry.behavior_id, source=entry.source),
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
        if self._resolve_domain(domain_id) is None:
            return []
        hits: List[ProducerKnowledgeHit] = []
        for cand in self._catalogue.find_producers(predicate):
            entry = self._catalogue.get_behavior(cand.behavior)
            hits.append(
                ProducerKnowledgeHit(
                    schema_id=str(cand.schema_id or cand.behavior),
                    binding=dict(cand.parameter_binding or {}),
                    audit=self._audit(
                        str(cand.schema_id or cand.behavior),
                        source=cand.contract_source,
                    ),
                    entry=entry,
                    parameter_grounding_status=cand.parameter_grounding_status,
                    unbound_parameters=list(cand.unbound_parameters or []),
                )
            )
        hits.sort(key=lambda h: (h.schema_id, h.audit.version or 0))
        if max_results is not None:
            return hits[: int(max_results)]
        return hits

    def find_consumers(
        self,
        predicate: StatePredicate,
        domain_id: Optional[str] = None,
        max_results: Optional[int] = None,
    ) -> List[ConsumerKnowledgeHit]:
        if self._resolve_domain(domain_id) is None:
            return []
        # Reuse catalogue.find_consumers names, then attach bindings via unify
        from btrace.shared.domain_catalogue import apply_binding_to_text, unify_terms

        hits: List[ConsumerKnowledgeHit] = []
        for name in self._catalogue.find_consumers(predicate):
            entry = self._catalogue.get_behavior(name)
            binding: dict = {}
            if entry is not None:
                for req in entry.contract.requires:
                    b = unify_terms(req.key, predicate.key)
                    if b is None:
                        continue
                    grounded_key = apply_binding_to_text(req.key, b)
                    if (
                        grounded_key == predicate.key
                        and req.value == predicate.value
                        and req.negated == predicate.negated
                    ):
                        binding = dict(b)
                        break
            hits.append(
                ConsumerKnowledgeHit(
                    schema_id=str(name),
                    binding=binding,
                    audit=self._audit(str(name)),
                    entry=entry,
                )
            )
        hits.sort(key=lambda h: (h.schema_id, h.audit.version or 0))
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
        result = self.get_catalogue_entry(schema_id, domain_id=domain_id, version=version)
        if result is None:
            return None
        # Catalogue has no template store; optional metadata only
        meta = result.entry.metadata or {}
        if meta.get("executable_template_ref"):
            return str(meta["executable_template_ref"])
        return None

    def list_behavior_schemas(
        self, domain_id: Optional[str] = None
    ) -> List[str]:
        if self._resolve_domain(domain_id) is None:
            return []
        return sorted(e.behavior_id for e in self._catalogue.iter_behaviors())
