"""Registry-internal behavior semantic query API (R2) + R6 cache/revision.

Read-only knowledge surface for queries. Does **not** expose get_best_* or
feed BTRACE causal ranking. Cache/index are semantically transparent.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Tuple

from btrace.shared.state_model import StatePredicate

from bt_registry.semantic.index import (
    BehaviorSemanticIndex,
    SemanticHit,
    get_registry_cache_mode,
    get_registry_index_mode,
    rebuild_semantic_indexes,
)
from bt_registry.semantic.knowledge import BehaviorKnowledgeEntry
from bt_registry.semantic.store import (
    delete_behavior_knowledge,
    load_behavior_knowledge,
    load_all_behavior_knowledge,
    save_behavior_knowledge,
)
from bt_registry.shared.provenance import (
    SOURCE_ADAPTER_METADATA,
    SOURCE_DECLARED_DOMAIN_MODEL,
    SOURCE_VERIFIED_SEMANTIC_IMPORT,
    TRUST_SEMANTIC_CANDIDATE,
)

# Cache policy identity (bump if eligibility rules change)
TRUST_POLICY_VERSION = "r2_eligible_v1"


def eligible_for_future_btrace_semantic_use(entry: BehaviorKnowledgeEntry) -> bool:
    """Policy preview only — not wired into BTRACE ranking."""
    if entry.provenance.trust_class != TRUST_SEMANTIC_CANDIDATE:
        return False
    return entry.provenance.source_type in {
        SOURCE_DECLARED_DOMAIN_MODEL,
        SOURCE_VERIFIED_SEMANTIC_IMPORT,
        SOURCE_ADAPTER_METADATA,
    }


def _pred_cache_key(
    kind: str,
    predicate: StatePredicate,
    domain_id: str,
    max_results: Optional[int],
    revision: int,
) -> Tuple:
    return (
        kind,
        revision,
        TRUST_POLICY_VERSION,
        domain_id,
        str(predicate.key),
        predicate.value,
        bool(predicate.negated),
        max_results,
    )


class BehaviorSemanticStore:
    """Filesystem-backed semantic knowledge with deterministic indexes + optional cache.

    Assumptions: single-process / single-writer. Indexes rebuilt on put/delete/refresh.
    Cache keys include store revision — no stale cross-query leakage.
    """

    def __init__(self, semantic_dir: str) -> None:
        self.semantic_dir = str(semantic_dir)
        self._index: Optional[BehaviorSemanticIndex] = None
        self._revision: int = 0
        self._query_cache: Dict[Tuple, List[SemanticHit]] = {}
        self._cache_enabled = get_registry_cache_mode() == "ON"

    @property
    def revision(self) -> int:
        return self._revision

    @property
    def cache_enabled(self) -> bool:
        return self._cache_enabled and get_registry_cache_mode() == "ON"

    def clear_cache(self) -> None:
        self._query_cache.clear()

    def refresh(self) -> BehaviorSemanticIndex:
        """Rebuild derived index from filesystem (source of truth)."""
        self._revision += 1
        self.clear_cache()
        use_idx = get_registry_index_mode() == "ON"
        self._index = rebuild_semantic_indexes(
            self.semantic_dir,
            use_predicate_index=use_idx,
            revision=self._revision,
        )
        return self._index

    def recover_index(self) -> BehaviorSemanticIndex:
        """Rebuild if index missing/corrupt — filesystem remains authoritative."""
        return self.refresh()

    def _ensure_index(self) -> BehaviorSemanticIndex:
        """Lazy build without treating first load as a store mutation."""
        if self._index is None:
            if self._revision == 0:
                self._revision = 1
            use_idx = get_registry_index_mode() == "ON"
            self._index = rebuild_semantic_indexes(
                self.semantic_dir,
                use_predicate_index=use_idx,
                revision=self._revision,
            )
        return self._index

    @property
    def index(self) -> BehaviorSemanticIndex:
        return self._ensure_index()

    def put(self, entry: BehaviorKnowledgeEntry) -> BehaviorKnowledgeEntry:
        # Validate + atomic persist, then rebuild derived state
        saved = save_behavior_knowledge(entry, self.semantic_dir)
        self.refresh()
        return saved

    def delete(
        self, domain_id: str, schema_id: str, version: int
    ) -> bool:
        ok = delete_behavior_knowledge(self.semantic_dir, domain_id, schema_id, version)
        if ok:
            self.refresh()
        return ok

    def get_behavior_knowledge(
        self,
        schema_id: str,
        domain_id: str,
        version: Optional[int] = None,
    ) -> Optional[BehaviorKnowledgeEntry]:
        hit = self.index.get(schema_id, domain_id, version=version)
        if hit is not None:
            return hit
        return load_behavior_knowledge(
            self.semantic_dir, domain_id, schema_id, version=version
        )

    def _cached_query(
        self,
        kind: str,
        predicate: StatePredicate,
        domain_id: str,
        max_results: Optional[int],
        runner,
    ) -> List[SemanticHit]:
        self._ensure_index()
        if not self.cache_enabled:
            return runner()
        key = _pred_cache_key(kind, predicate, domain_id, max_results, self._revision)
        if key in self._query_cache:
            self.index.metrics.cache_hit += 1
            # Return shallow copies of hits so callers cannot mutate cache
            return [
                SemanticHit(
                    entry=h.entry,
                    binding=dict(h.binding),
                    matched_key=h.matched_key,
                )
                for h in self._query_cache[key]
            ]
        self.index.metrics.cache_miss += 1
        hits = runner()
        self._query_cache[key] = list(hits)
        return [
            SemanticHit(
                entry=h.entry,
                binding=dict(h.binding),
                matched_key=h.matched_key,
            )
            for h in hits
        ]

    def find_producers(
        self,
        predicate: StatePredicate,
        domain_id: str,
        *,
        max_results: Optional[int] = None,
    ) -> List[SemanticHit]:
        return self._cached_query(
            "producers",
            predicate,
            domain_id,
            max_results,
            lambda: self.index.find_producers(
                predicate, domain_id, max_results=max_results
            ),
        )

    def find_consumers(
        self,
        predicate: StatePredicate,
        domain_id: str,
        *,
        max_results: Optional[int] = None,
    ) -> List[SemanticHit]:
        return self._cached_query(
            "consumers",
            predicate,
            domain_id,
            max_results,
            lambda: self.index.find_consumers(
                predicate, domain_id, max_results=max_results
            ),
        )

    def get_parameter_roles(
        self, schema_id: str, domain_id: str, *, version: Optional[int] = None
    ) -> Optional[List[str]]:
        entry = self.get_behavior_knowledge(schema_id, domain_id, version=version)
        if entry is None:
            return None
        return entry.parameter_roles()

    def get_executable_template_ref(
        self, schema_id: str, domain_id: str, *, version: Optional[int] = None
    ) -> Optional[str]:
        entry = self.get_behavior_knowledge(schema_id, domain_id, version=version)
        if entry is None:
            return None
        return entry.executable_template_ref

    def get_by_template_ref(self, template_ref: str) -> Optional[BehaviorKnowledgeEntry]:
        return self.index.get_by_template_ref(template_ref)

    def list_all(self) -> List[BehaviorKnowledgeEntry]:
        return load_all_behavior_knowledge(self.semantic_dir)

    def list_schema_ids(self, domain_id: Optional[str] = None) -> List[str]:
        return self.index.list_schema_ids(domain_id=domain_id)

    def inspect_producer_index(
        self, predicate_key: str, domain_id: str
    ) -> Dict[str, Any]:
        return self.index.inspect_producer_index(predicate_key, domain_id)

    def integrity_check(self) -> Dict[str, Any]:
        return self.index.integrity_check()

    def metrics_snapshot(self) -> Dict[str, Any]:
        return {
            "semantic_store_revision": self._revision,
            "cache_enabled": self.cache_enabled,
            "index_mode": get_registry_index_mode(),
            "index_entry_count": self.index.index_entry_count,
            "producer_index_keys": self.index.producer_index_keys,
            "consumer_index_keys": self.index.consumer_index_keys,
            "cache_size": len(self._query_cache),
            "index_metrics": self.index.metrics.to_dict(),
            "trust_policy_version": TRUST_POLICY_VERSION,
            # Explicit: metrics never drive causal logic
            "metrics_drive_causal_logic": False,
        }

    def inventory(self) -> Dict[str, object]:
        entries = self.list_all()
        n_req = sum(len(e.requires()) for e in entries)
        n_add = sum(len(e.provides()) for e in entries)
        n_del = sum(len(e.deletes()) for e in entries)
        n_roles = sum(
            1
            for e in entries
            if e.parameter_roles() is not None
            and any(r for r in (e.parameter_roles() or []))
        )
        n_tmpl = sum(1 for e in entries if e.executable_template_ref)
        return {
            "n_behavior_schemas": len(entries),
            "n_requirements": n_req,
            "n_provides_add": n_add,
            "n_deletes": n_del,
            "n_with_parameter_roles": n_roles,
            "n_with_template_ref": n_tmpl,
            "domains": sorted({e.domain_id for e in entries}),
            "schema_ids": sorted({e.behavior_schema_id for e in entries}),
            "revision": self._revision,
        }


# Module-level helpers matching the R2 conceptual API.


def get_behavior_knowledge(
    semantic_dir: str,
    schema_id: str,
    domain_id: str,
    version: Optional[int] = None,
) -> Optional[BehaviorKnowledgeEntry]:
    return BehaviorSemanticStore(semantic_dir).get_behavior_knowledge(
        schema_id, domain_id, version=version
    )


def find_producers(
    semantic_dir: str,
    predicate: StatePredicate,
    domain_id: str,
    max_results: Optional[int] = None,
) -> List[SemanticHit]:
    return BehaviorSemanticStore(semantic_dir).find_producers(
        predicate, domain_id, max_results=max_results
    )


def find_consumers(
    semantic_dir: str,
    predicate: StatePredicate,
    domain_id: str,
    max_results: Optional[int] = None,
) -> List[SemanticHit]:
    return BehaviorSemanticStore(semantic_dir).find_consumers(
        predicate, domain_id, max_results=max_results
    )


def get_parameter_roles(
    semantic_dir: str,
    schema_id: str,
    domain_id: str,
    version: Optional[int] = None,
) -> Optional[List[str]]:
    return BehaviorSemanticStore(semantic_dir).get_parameter_roles(
        schema_id, domain_id, version=version
    )


def get_executable_template_ref(
    semantic_dir: str,
    schema_id: str,
    domain_id: str,
    version: Optional[int] = None,
) -> Optional[str]:
    return BehaviorSemanticStore(semantic_dir).get_executable_template_ref(
        schema_id, domain_id, version=version
    )
