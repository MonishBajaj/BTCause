"""Producer/consumer semantic indexes (R2/R6) — no success_rate / diagnostics.

R6: predicate-functor indexes narrow candidates; final matching still uses
``unify_terms`` + ``effect_satisfies_predicate``. Indexes are derived; the
filesystem semantic store remains source of truth.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from btrace.shared.domain_catalogue import apply_binding_to_text, parse_term, unify_terms
from btrace.shared.semantic_index import effect_satisfies_predicate
from btrace.shared.state_model import StateEffect, StatePredicate

from bt_registry.semantic.knowledge import BehaviorKnowledgeEntry
from bt_registry.semantic.store import load_all_behavior_knowledge
from bt_registry.shared.provenance import TRUST_EVALUATION_ONLY, TRUST_FORBIDDEN_CAUSAL

# Normalized index key: relation/functor name + arity (grounded args stripped).
# Example: hold(left_hand, clampgripper) → "hold/2"
# Does NOT include object names (schema-reusable matching).


def predicate_functor_key(key: str) -> str:
    """Schema-level index key: functor/arity (placeholders normalized away)."""
    fun, args = parse_term(key)
    return f"{fun}/{len(args)}"


def get_registry_index_mode(default: str = "ON") -> str:
    """BTRACE_REGISTRY_INDEX=ON|OFF — OFF forces full-scan reference path."""
    raw = (os.environ.get("BTRACE_REGISTRY_INDEX") or "").strip().upper()
    if not raw:
        return default
    if raw in {"ON", "OFF", "1", "0", "TRUE", "FALSE"}:
        if raw in {"OFF", "0", "FALSE"}:
            return "OFF"
        return "ON"
    raise ValueError(f"invalid BTRACE_REGISTRY_INDEX={raw!r}; use ON or OFF")


def get_registry_cache_mode(default: str = "ON") -> str:
    """BTRACE_REGISTRY_CACHE=ON|OFF — query-result cache (semantic only)."""
    raw = (os.environ.get("BTRACE_REGISTRY_CACHE") or "").strip().upper()
    if not raw:
        return default
    if raw in {"ON", "OFF", "1", "0", "TRUE", "FALSE"}:
        if raw in {"OFF", "0", "FALSE"}:
            return "OFF"
        return "ON"
    raise ValueError(f"invalid BTRACE_REGISTRY_CACHE={raw!r}; use ON or OFF")


@dataclass
class SemanticHit:
    entry: BehaviorKnowledgeEntry
    binding: Dict[str, str] = field(default_factory=dict)
    matched_key: str = ""

    def to_dict(self) -> Dict:
        return {
            "knowledge_id": self.entry.knowledge_id,
            "behavior_schema_id": self.entry.behavior_schema_id,
            "domain_id": self.entry.domain_id,
            "version": self.entry.version,
            "completeness": self.entry.completeness,
            "trust_class": self.entry.provenance.trust_class,
            "source_type": self.entry.provenance.source_type,
            "matched_key": self.matched_key,
            "binding": dict(self.binding),
            "fingerprint": self.entry.fingerprint(),
        }


@dataclass
class IndexMetrics:
    """Performance diagnostics only — never used for causal decisions."""

    producer_query_count: int = 0
    consumer_query_count: int = 0
    schema_lookup_count: int = 0
    template_lookup_count: int = 0
    cache_hit: int = 0
    cache_miss: int = 0
    index_narrow_count: int = 0
    scan_fallback_count: int = 0
    candidate_truncation_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.__dict__)

    def reset(self) -> None:
        self.__dict__.update(IndexMetrics().__dict__)


def _eligible(entry: BehaviorKnowledgeEntry) -> bool:
    trust = entry.provenance.trust_class
    return trust not in {TRUST_FORBIDDEN_CAUSAL, TRUST_EVALUATION_ONLY}


class BehaviorSemanticIndex:
    """In-memory indexes rebuilt from the semantic store (deterministic).

    Indexes:
      (domain, schema) → versioned entries
      (domain, schema, version) → entry
      (domain, provided_functor/arity) → entries (producer narrow)
      (domain, required_functor/arity) → entries (consumer narrow)
      template_ref → entry (eligible only)

    Final producer/consumer match always uses unify_terms + effect_satisfies_predicate
    (or consumer grounded equality). Never success_rate / root_cause / plans.
    """

    def __init__(
        self,
        entries: Sequence[BehaviorKnowledgeEntry],
        *,
        use_predicate_index: Optional[bool] = None,
        revision: int = 0,
    ) -> None:
        if use_predicate_index is None:
            use_predicate_index = get_registry_index_mode() == "ON"
        self.use_predicate_index = bool(use_predicate_index)
        self.revision = int(revision)
        self.metrics = IndexMetrics()

        self._by_schema: Dict[Tuple[str, str], List[BehaviorKnowledgeEntry]] = {}
        self._by_id: Dict[Tuple[str, str, int], BehaviorKnowledgeEntry] = {}
        self._producers: Dict[Tuple[str, str], List[BehaviorKnowledgeEntry]] = {}
        self._consumers: Dict[Tuple[str, str], List[BehaviorKnowledgeEntry]] = {}
        self._by_template_ref: Dict[str, BehaviorKnowledgeEntry] = {}
        self._entries: List[BehaviorKnowledgeEntry] = []
        self._all_loaded: List[BehaviorKnowledgeEntry] = list(entries)

        for entry in sorted(
            entries,
            key=lambda e: (e.domain_id, e.behavior_schema_id, e.version, e.knowledge_id),
        ):
            if not _eligible(entry):
                continue
            self._entries.append(entry)
            key = (entry.domain_id, entry.behavior_schema_id)
            self._by_schema.setdefault(key, []).append(entry)
            self._by_id[(entry.domain_id, entry.behavior_schema_id, entry.version)] = entry
            if entry.executable_template_ref:
                # Deterministic: later version overwrites same ref if collision
                self._by_template_ref[str(entry.executable_template_ref)] = entry

            for effect in entry.all_effects():
                fk = predicate_functor_key(effect.key)
                pkey = (entry.domain_id, fk)
                bucket = self._producers.setdefault(pkey, [])
                if entry not in bucket:
                    bucket.append(entry)
            for req in entry.requires():
                fk = predicate_functor_key(req.key)
                ckey = (entry.domain_id, fk)
                bucket = self._consumers.setdefault(ckey, [])
                if entry not in bucket:
                    bucket.append(entry)

        for key in self._by_schema:
            self._by_schema[key].sort(key=lambda e: (e.version, e.knowledge_id))
        for bucket in self._producers.values():
            bucket.sort(
                key=lambda e: (e.behavior_schema_id, e.version, e.knowledge_id)
            )
        for bucket in self._consumers.values():
            bucket.sort(
                key=lambda e: (e.behavior_schema_id, e.version, e.knowledge_id)
            )
        self._entries.sort(
            key=lambda e: (e.domain_id, e.behavior_schema_id, e.version, e.knowledge_id)
        )

    @classmethod
    def from_dir(
        cls,
        semantic_dir: str,
        *,
        use_predicate_index: Optional[bool] = None,
        revision: int = 0,
    ) -> "BehaviorSemanticIndex":
        return cls(
            load_all_behavior_knowledge(semantic_dir),
            use_predicate_index=use_predicate_index,
            revision=revision,
        )

    @property
    def index_entry_count(self) -> int:
        return len(self._entries)

    @property
    def producer_index_keys(self) -> int:
        return len(self._producers)

    @property
    def consumer_index_keys(self) -> int:
        return len(self._consumers)

    def integrity_check(self) -> Dict[str, Any]:
        """Diagnostic: every indexed schema/effect/req exists in canonical entries."""
        errors: List[str] = []
        by_kid = {e.knowledge_id: e for e in self._entries}
        for (dom, schema), rows in self._by_schema.items():
            for e in rows:
                if e.knowledge_id not in by_kid:
                    errors.append(f"schema_index_orphan:{e.knowledge_id}")
                if e.domain_id != dom or e.behavior_schema_id != schema:
                    errors.append(f"schema_index_mismatch:{e.knowledge_id}")
        for (dom, fk), rows in self._producers.items():
            for e in rows:
                functors = {predicate_functor_key(eff.key) for eff in e.all_effects()}
                if fk not in functors:
                    errors.append(f"producer_index_stale:{e.knowledge_id}:{fk}")
                if e.domain_id != dom:
                    errors.append(f"producer_domain_mismatch:{e.knowledge_id}")
        for (dom, fk), rows in self._consumers.items():
            for e in rows:
                functors = {predicate_functor_key(r.key) for r in e.requires()}
                if fk not in functors:
                    errors.append(f"consumer_index_stale:{e.knowledge_id}:{fk}")
        return {
            "ok": not errors,
            "errors": errors,
            "eligible_entries": len(self._entries),
            "producer_keys": len(self._producers),
            "consumer_keys": len(self._consumers),
            "template_refs": len(self._by_template_ref),
            "revision": self.revision,
        }

    def inspect_producer_index(
        self, predicate_key: str, domain_id: str
    ) -> Dict[str, Any]:
        fk = predicate_functor_key(predicate_key)
        rows = self._producers.get((domain_id, fk), [])
        return {
            "domain_id": domain_id,
            "predicate_key": predicate_key,
            "functor_key": fk,
            "n_candidates": len(rows),
            "schema_ids": [e.behavior_schema_id for e in rows],
            "knowledge_ids": [e.knowledge_id for e in rows],
        }

    def get(
        self,
        schema_id: str,
        domain_id: str,
        version: Optional[int] = None,
    ) -> Optional[BehaviorKnowledgeEntry]:
        self.metrics.schema_lookup_count += 1
        if version is not None:
            return self._by_id.get((domain_id, schema_id, int(version)))
        rows = self._by_schema.get((domain_id, schema_id)) or []
        if not rows:
            return None
        return rows[-1]

    def get_by_template_ref(self, template_ref: str) -> Optional[BehaviorKnowledgeEntry]:
        self.metrics.template_lookup_count += 1
        return self._by_template_ref.get(str(template_ref))

    def _candidate_entries_for_producer(
        self, predicate: StatePredicate, domain_id: str
    ) -> List[BehaviorKnowledgeEntry]:
        if not self.use_predicate_index:
            self.metrics.scan_fallback_count += 1
            return [e for e in self._entries if e.domain_id == domain_id]
        fk = predicate_functor_key(predicate.key)
        narrowed = list(self._producers.get((domain_id, fk), []))
        self.metrics.index_narrow_count += 1
        return narrowed

    def _candidate_entries_for_consumer(
        self, predicate: StatePredicate, domain_id: str
    ) -> List[BehaviorKnowledgeEntry]:
        if not self.use_predicate_index:
            self.metrics.scan_fallback_count += 1
            return [e for e in self._entries if e.domain_id == domain_id]
        fk = predicate_functor_key(predicate.key)
        narrowed = list(self._consumers.get((domain_id, fk), []))
        self.metrics.index_narrow_count += 1
        return narrowed

    def find_producers(
        self,
        predicate: StatePredicate,
        domain_id: str,
        *,
        max_results: Optional[int] = None,
    ) -> List[SemanticHit]:
        self.metrics.producer_query_count += 1
        hits: List[SemanticHit] = []
        for entry in self._candidate_entries_for_producer(predicate, domain_id):
            if entry.domain_id != domain_id:
                continue
            for effect in entry.all_effects():
                binding = unify_terms(effect.key, predicate.key)
                if binding is None:
                    continue
                grounded = StateEffect(
                    key=apply_binding_to_text(effect.key, binding),
                    value=effect.value,
                    polarity=effect.polarity,
                    metadata=dict(effect.metadata),
                )
                if effect_satisfies_predicate(grounded, predicate):
                    hits.append(
                        SemanticHit(
                            entry=entry,
                            binding=dict(binding),
                            matched_key=effect.key,
                        )
                    )
                    break
        hits.sort(
            key=lambda h: (
                h.entry.behavior_schema_id,
                h.entry.version,
                h.entry.knowledge_id,
            )
        )
        total = len(hits)
        if max_results is not None and total > int(max_results):
            self.metrics.candidate_truncation_count += 1
            hits = hits[: int(max_results)]
        return hits

    def find_consumers(
        self,
        predicate: StatePredicate,
        domain_id: str,
        *,
        max_results: Optional[int] = None,
    ) -> List[SemanticHit]:
        self.metrics.consumer_query_count += 1
        hits: List[SemanticHit] = []
        for entry in self._candidate_entries_for_consumer(predicate, domain_id):
            if entry.domain_id != domain_id:
                continue
            for req in entry.requires():
                binding = unify_terms(req.key, predicate.key)
                if binding is None:
                    continue
                grounded = StatePredicate(
                    key=apply_binding_to_text(req.key, binding),
                    value=req.value,
                    negated=req.negated,
                )
                if (
                    grounded.key == predicate.key
                    and grounded.value == predicate.value
                    and grounded.negated == predicate.negated
                ):
                    hits.append(
                        SemanticHit(
                            entry=entry,
                            binding=dict(binding),
                            matched_key=req.key,
                        )
                    )
                    break
        hits.sort(
            key=lambda h: (
                h.entry.behavior_schema_id,
                h.entry.version,
                h.entry.knowledge_id,
            )
        )
        total = len(hits)
        if max_results is not None and total > int(max_results):
            self.metrics.candidate_truncation_count += 1
            hits = hits[: int(max_results)]
        return hits

    def list_schema_ids(self, domain_id: Optional[str] = None) -> List[str]:
        ids = {
            e.behavior_schema_id
            for e in self._entries
            if domain_id is None or e.domain_id == domain_id
        }
        return sorted(ids)


def rebuild_semantic_indexes(
    semantic_dir: str,
    *,
    use_predicate_index: Optional[bool] = None,
    revision: int = 0,
) -> BehaviorSemanticIndex:
    """Rebuild derived indexes from canonical semantic store (source of truth)."""
    return BehaviorSemanticIndex.from_dir(
        semantic_dir,
        use_predicate_index=use_predicate_index,
        revision=revision,
    )
