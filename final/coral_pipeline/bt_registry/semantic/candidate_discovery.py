"""R4: gap-first Registry semantic candidate discovery (bounded merge).

Wraps ``DomainBehaviorCatalogue`` so existing BTRACE discovery
(``find_producers`` / ``get_behavior``) can optionally include eligible
Registry producers without changing hypothesis / AC / final diagnosis logic.

Default mode is catalogue-only (identity with pre-R4). Registry discovery
requires explicit ``BTRACE_CANDIDATE_DISCOVERY=CATALOGUE_PLUS_REGISTRY_DISCOVERY``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from btrace.shared.domain_catalogue import (
    POPULATION_DOMAIN,
    CatalogueEntry,
    DomainBehaviorCatalogue,
    ProducerCandidate,
    grounding_status,
)
from btrace.shared.state_model import StatePredicate

from bt_registry.semantic.knowledge import COMPLETENESS_COMPLETE_DECLARED
from bt_registry.semantic.provider import ProducerKnowledgeHit
from bt_registry.semantic.registry_provider import RegistryBehaviorKnowledgeProvider

# Explicit discovery modes (separate from R0 OFF/PASSIVE)
DISCOVERY_CATALOGUE_ONLY = "CATALOGUE_ONLY"
DISCOVERY_CATALOGUE_PLUS_REGISTRY = "CATALOGUE_PLUS_REGISTRY_DISCOVERY"

DISCOVERY_MODES = frozenset(
    {
        DISCOVERY_CATALOGUE_ONLY,
        DISCOVERY_CATALOGUE_PLUS_REGISTRY,
    }
)

_ENV_DISCOVERY = "BTRACE_CANDIDATE_DISCOVERY"
_ENV_SEMANTIC_DIR = "BTRACE_REGISTRY_SEMANTIC_DIR"
_ENV_DOMAIN = "BTRACE_REGISTRY_DOMAIN_ID"
_ENV_MAX = "BTRACE_MAX_REGISTRY_CANDIDATES"

DEFAULT_MAX_REGISTRY_CANDIDATES = 20
DEFAULT_DOMAIN_ID = "kios_lab"

SOURCE_REGISTRY_SEMANTIC = "REGISTRY_SEMANTIC"
SOURCE_DOMAIN_CATALOGUE = "DOMAIN_CATALOGUE"
POPULATION_REGISTRY = "REGISTRY_SEMANTIC"


@dataclass
class DiscoveryQueryStats:
    """Instrumentation: Registry is only queried via find_producers (gap path)."""

    producer_queries: int = 0
    registry_queries: int = 0
    catalogue_producer_count: int = 0
    registry_hit_count: int = 0
    registry_only_added: int = 0
    registry_confirmed_overlap: int = 0
    conflicts_skipped: int = 0
    incomplete_skipped: int = 0
    bound_truncated: int = 0
    last_predicate_keys: List[str] = field(default_factory=list)
    conflicts: List[Dict[str, Any]] = field(default_factory=list)
    # R6 truncation audit (does not change hypothesis logic)
    last_total_matched: int = 0
    last_returned: int = 0
    last_truncated: bool = False
    last_bound: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "producer_queries": self.producer_queries,
            "registry_queries": self.registry_queries,
            "catalogue_producer_count": self.catalogue_producer_count,
            "registry_hit_count": self.registry_hit_count,
            "registry_only_added": self.registry_only_added,
            "registry_confirmed_overlap": self.registry_confirmed_overlap,
            "conflicts_skipped": self.conflicts_skipped,
            "incomplete_skipped": self.incomplete_skipped,
            "bound_truncated": self.bound_truncated,
            "last_predicate_keys": list(self.last_predicate_keys),
            "conflicts": list(self.conflicts),
            "last_total_matched": self.last_total_matched,
            "last_returned": self.last_returned,
            "last_truncated": self.last_truncated,
            "last_bound": self.last_bound,
        }

    def reset(self) -> None:
        self.__dict__.update(DiscoveryQueryStats().__dict__)


def get_candidate_discovery_mode(default: str = DISCOVERY_CATALOGUE_ONLY) -> str:
    raw = (os.environ.get(_ENV_DISCOVERY) or "").strip().upper()
    if not raw:
        return default
    if raw not in DISCOVERY_MODES:
        raise ValueError(
            f"invalid {_ENV_DISCOVERY}={raw!r}; allowed: "
            f"{DISCOVERY_CATALOGUE_ONLY}, {DISCOVERY_CATALOGUE_PLUS_REGISTRY}"
        )
    return raw


def max_registry_candidates(default: int = DEFAULT_MAX_REGISTRY_CANDIDATES) -> int:
    raw = (os.environ.get(_ENV_MAX) or "").strip()
    if not raw:
        return int(default)
    return max(0, int(raw))


class RegistryDiscoveryCatalogue(DomainBehaviorCatalogue):
    """Catalogue facade: authoritative base + optional Registry producer merge.

    Gap-first: Registry ``find_producers`` runs only when this object's
    ``find_producers`` is called — which BTRACE does from
    ``CausalGapAnalyzer._follow_unsatisfied`` after an unsatisfied requirement.
    """

    def __init__(
        self,
        base: DomainBehaviorCatalogue,
        registry: Optional[RegistryBehaviorKnowledgeProvider] = None,
        *,
        domain_id: str = DEFAULT_DOMAIN_ID,
        enabled: bool = False,
        max_registry_candidates: int = DEFAULT_MAX_REGISTRY_CANDIDATES,
    ) -> None:
        # Seed with base entries so inherited helpers see catalogue schemas.
        super().__init__(base.iter_behaviors())
        self._base = base
        self._registry = registry
        self._domain_id = str(domain_id)
        self._enabled = bool(enabled) and registry is not None
        self._max_registry = int(max_registry_candidates)
        self.stats = DiscoveryQueryStats()
        # Cache Registry-only entries for get_behavior / iter_behaviors
        self._registry_only_cache: Dict[str, CatalogueEntry] = {}
        if self._enabled and self._registry is not None:
            self._prefetch_registry_only_schemas()

    def _prefetch_registry_only_schemas(self) -> None:
        """Load eligible Registry-only schemas so RG fallback via iter_behaviors works.

        Required because RequirementGraphBuilder may expand UNSATISFIED_REQUIREMENT
        with ``qualified_domain_producers=None`` and then qualify
        ``catalogue.iter_behaviors()`` (memoized before UNESTABLISHED gaps).
        """
        assert self._registry is not None
        base_ids = {e.behavior_id for e in self._base.iter_behaviors()}
        for sid in self._registry.list_behavior_schemas(domain_id=self._domain_id):
            if sid in base_ids:
                continue
            result = self._registry.get_catalogue_entry(sid, domain_id=self._domain_id)
            if result is None:
                continue
            if result.audit.completeness != COMPLETENESS_COMPLETE_DECLARED:
                continue
            self._registry_only_cache[sid] = self._annotate_registry_entry(
                result.entry, result.audit.to_dict()
            )

    @property
    def registry_discovery_enabled(self) -> bool:
        return self._enabled

    @property
    def base_catalogue(self) -> DomainBehaviorCatalogue:
        return self._base

    def get_behavior(self, behavior_type_or_signature: str) -> Optional[CatalogueEntry]:
        # Catalogue remains authoritative for existing schemas.
        found = self._base.get_behavior(behavior_type_or_signature)
        if found is not None:
            return found
        key = str(behavior_type_or_signature)
        if key in self._registry_only_cache:
            return self._registry_only_cache[key]
        if not self._enabled or self._registry is None:
            return None
        result = self._registry.get_catalogue_entry(key, domain_id=self._domain_id)
        if result is None:
            return None
        entry = self._annotate_registry_entry(result.entry, result.audit.to_dict())
        self._registry_only_cache[entry.behavior_id] = entry
        return entry

    def iter_behaviors(self) -> List[CatalogueEntry]:
        # Preserve base catalogue iteration order for default-path identity.
        out = list(self._base.iter_behaviors())
        base_ids = {e.behavior_id for e in out}
        for sid in sorted(self._registry_only_cache):
            if sid not in base_ids:
                out.append(self._registry_only_cache[sid])
        return out

    def find_producers(self, predicate: StatePredicate) -> List[ProducerCandidate]:
        self.stats.producer_queries += 1
        self.stats.last_predicate_keys.append(str(predicate.key))
        catalogue_cands = list(self._base.find_producers(predicate))
        self.stats.catalogue_producer_count += len(catalogue_cands)
        if not self._enabled or self._registry is None:
            return catalogue_cands

        self.stats.registry_queries += 1
        reg_hits = self._registry.find_producers(
            predicate,
            domain_id=self._domain_id,
            max_results=None,  # apply bound after eligibility/conflict filter
        )
        self.stats.registry_hit_count += len(reg_hits)

        catalogue_ids = {c.schema_id or c.behavior for c in catalogue_cands}
        catalogue_schemas = {e.behavior_id for e in self._base.iter_behaviors()}
        reg_ids = {h.schema_id for h in reg_hits}

        # Keep catalogue ProducerCandidate objects unchanged (identity-preserving).
        for cand in catalogue_cands:
            sid = str(cand.schema_id or cand.behavior)
            if sid in reg_ids:
                self.stats.registry_confirmed_overlap += 1
        merged: List[ProducerCandidate] = list(catalogue_cands)

        supplements: List[ProducerCandidate] = []
        for hit in reg_hits:
            sid = hit.schema_id
            if sid in catalogue_ids:
                continue  # already present from catalogue
            if sid in catalogue_schemas:
                self.stats.conflicts_skipped += 1
                self.stats.conflicts.append(
                    {
                        "schema_id": sid,
                        "predicate": predicate.key,
                        "status": "CONFLICT",
                        "rule": "catalogue_authoritative_non_producer",
                    }
                )
                continue
            if hit.audit.completeness != COMPLETENESS_COMPLETE_DECLARED:
                self.stats.incomplete_skipped += 1
                continue
            supplements.append(self._hit_to_candidate(hit))

        supplements.sort(key=lambda c: (c.schema_id or c.behavior, c.behavior))
        total_matched = len(supplements)
        self.stats.last_total_matched = total_matched
        self.stats.last_bound = self._max_registry
        truncated = False
        if self._max_registry >= 0 and len(supplements) > self._max_registry:
            self.stats.bound_truncated += len(supplements) - self._max_registry
            supplements = supplements[: self._max_registry]
            truncated = True
        self.stats.last_returned = len(supplements)
        self.stats.last_truncated = truncated

        for cand in supplements:
            self.stats.registry_only_added += 1
            sid = str(cand.schema_id or cand.behavior)
            if sid not in self._registry_only_cache and self._registry is not None:
                result = self._registry.get_catalogue_entry(sid, domain_id=self._domain_id)
                if result is not None:
                    self._registry_only_cache[sid] = self._annotate_registry_entry(
                        result.entry, result.audit.to_dict()
                    )
            merged.append(cand)
        return merged

    def _hit_to_candidate(self, hit: ProducerKnowledgeHit) -> ProducerCandidate:
        entry = hit.entry
        binding = dict(hit.binding or {})
        status = (
            grounding_status(entry, binding)
            if entry is not None
            else hit.parameter_grounding_status or "UNGROUNDED"
        )
        unbound = []
        if entry is not None:
            unbound = [p for p in entry.parameter_schema if p not in binding]
        return ProducerCandidate(
            behavior=hit.schema_id,
            schema_id=hit.schema_id,
            contract_source=f"{SOURCE_REGISTRY_SEMANTIC}:{hit.audit.source_type}",
            in_domain_catalogue=True,
            in_current_tree=False,
            executed_in_trace=False,
            parameter_grounding_status=str(status),
            parameter_binding=binding,
            unbound_parameters=unbound,
            populations=[POPULATION_DOMAIN, POPULATION_REGISTRY],
        )

    def _annotate_registry_entry(
        self, entry: CatalogueEntry, audit: Dict[str, Any]
    ) -> CatalogueEntry:
        payload = entry.to_dict()
        meta = dict(payload.get("metadata") or {})
        meta.update(
            {
                "candidate_source": SOURCE_REGISTRY_SEMANTIC,
                "registry_knowledge": True,
                "provider_id": audit.get("provider_id"),
                "knowledge_id": audit.get("knowledge_id"),
                "source_type": audit.get("source_type"),
                "trust_class": audit.get("trust_class"),
                "completeness": audit.get("completeness"),
                "semantic_version": audit.get("version"),
                "domain_id": audit.get("domain_id"),
                # Explicit: Registry is knowledge, not runtime evidence
                "runtime_evidence": False,
                "knowledge_vs_evidence": "REGISTRY_KNOWLEDGE_NOT_RUNTIME_EVIDENCE",
            }
        )
        payload["metadata"] = meta
        return CatalogueEntry.from_dict(payload)


def maybe_wrap_registry_discovery(
    catalogue: DomainBehaviorCatalogue,
    *,
    domain_id: Optional[str] = None,
    semantic_dir: Optional[str] = None,
    enabled: Optional[bool] = None,
) -> DomainBehaviorCatalogue:
    """Orchestration helper: wrap catalogue when discovery mode is enabled."""
    mode = get_candidate_discovery_mode()
    use = enabled if enabled is not None else (mode == DISCOVERY_CATALOGUE_PLUS_REGISTRY)
    if not use:
        return catalogue
    sem = semantic_dir or (os.environ.get(_ENV_SEMANTIC_DIR) or "").strip()
    if not sem:
        raise ValueError(
            f"{_ENV_SEMANTIC_DIR} required when "
            f"{_ENV_DISCOVERY}={DISCOVERY_CATALOGUE_PLUS_REGISTRY}"
        )
    dom = domain_id or (os.environ.get(_ENV_DOMAIN) or DEFAULT_DOMAIN_ID).strip()
    registry = RegistryBehaviorKnowledgeProvider(sem, default_domain_id=dom)
    return RegistryDiscoveryCatalogue(
        catalogue,
        registry,
        domain_id=dom,
        enabled=True,
        max_registry_candidates=max_registry_candidates(),
    )
