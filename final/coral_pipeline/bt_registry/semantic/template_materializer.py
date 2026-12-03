"""R5: Registry template materialization after frozen intervention.

Lookup uses only behavior_schema_id + domain (+ version). Instantiation
receives frozen binding. No mission/failure/gap/success/root_cause inputs.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional, Protocol, Tuple

from btrace.shared.executable_replay import (
    INT_INSERT_BEHAVIOR,
    INT_REPLACE_BEHAVIOR,
    ReplayIntervention,
)

from bt_registry.semantic.api import BehaviorSemanticStore, eligible_for_future_btrace_semantic_use
from bt_registry.semantic.knowledge import BehaviorKnowledgeEntry
from bt_registry.semantic.template import (
    ALLOWED_TEMPLATE_SCHEMES,
    ELIGIBLE_TEMPLATE_SOURCES,
    FORBIDDEN_TEMPLATE_SOURCES,
    MATERIALIZER_EXISTING,
    MATERIALIZER_REGISTRY,
    MATERIALIZER_REGISTRY_THEN_EXISTING,
    STATUS_GATE_FAILED,
    STATUS_INVALID,
    STATUS_OK,
    STATUS_UNAVAILABLE,
    STATUS_UNSUPPORTED,
    TemplateQueryStats,
    TemplateResolution,
    assert_frozen_intervention,
    compute_footprint,
    get_template_materializer_mode,
    parse_template_ref,
    reset_template_query_stats,
    template_query_stats,
    validate_no_hidden_repair,
)
from bt_registry.shared.provenance import (
    SOURCE_BENCHMARK_REFERENCE,
    SOURCE_DIAGNOSTIC_HISTORY,
    SOURCE_GENERATED_UNVERIFIED,
    TRUST_EVALUATION_ONLY,
    TRUST_FORBIDDEN_CAUSAL,
)

_ENV_SEMANTIC_DIR = "BTRACE_REGISTRY_SEMANTIC_DIR"
_ENV_DOMAIN = "BTRACE_REGISTRY_DOMAIN_ID"


class ExecutableTemplateResolver(Protocol):
    """Domain adapter: template_ref → executable subtree."""

    resolver_id: str

    def supports_scheme(self, scheme: str) -> bool: ...

    def resolve(
        self,
        *,
        template_ref: str,
        schema_id: str,
        binding: Mapping[str, Any],
        version: int,
    ) -> TemplateResolution: ...


@dataclass
class MaterializationAudit:
    """Provenance for replay results (does not change causal classification)."""

    materialization_source: str
    template_ref: Optional[str] = None
    template_version: Optional[int] = None
    template_provider: Optional[str] = None
    template_provenance: Optional[str] = None
    template_trust: Optional[str] = None
    behavior_schema: Optional[str] = None
    frozen_binding: Dict[str, Any] = field(default_factory=dict)
    hypothesis_id: Optional[str] = None
    intervention_kind: Optional[str] = None
    lookup_ms: float = 0.0
    resolve_ms: float = 0.0
    no_reference_tree: bool = True
    no_template_search: bool = True
    gate: Dict[str, Any] = field(default_factory=dict)
    footprint: Dict[str, Any] = field(default_factory=dict)
    status: str = STATUS_OK
    reasons: list = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "materialization_source": self.materialization_source,
            "template_ref": self.template_ref,
            "template_version": self.template_version,
            "template_provider": self.template_provider,
            "template_provenance": self.template_provenance,
            "template_trust": self.template_trust,
            "behavior_schema": self.behavior_schema,
            "frozen_binding": dict(self.frozen_binding),
            "hypothesis_id": self.hypothesis_id,
            "intervention_kind": self.intervention_kind,
            "lookup_ms": self.lookup_ms,
            "resolve_ms": self.resolve_ms,
            "no_reference_tree": self.no_reference_tree,
            "no_template_search": self.no_template_search,
            "gate": dict(self.gate),
            "footprint": dict(self.footprint),
            "status": self.status,
            "reasons": list(self.reasons),
        }


def _semantic_dir_and_domain(
    *,
    semantic_dir: Optional[str] = None,
    domain_id: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    sdir = semantic_dir or os.environ.get(_ENV_SEMANTIC_DIR)
    dom = domain_id or os.environ.get(_ENV_DOMAIN) or "kios_lab"
    return (str(sdir) if sdir else None, str(dom) if dom else None)


def _validate_entry_trust(entry: BehaviorKnowledgeEntry) -> list:
    errors = []
    src = entry.provenance.source_type
    trust = entry.provenance.trust_class
    if src in FORBIDDEN_TEMPLATE_SOURCES or src in {
        SOURCE_GENERATED_UNVERIFIED,
        SOURCE_BENCHMARK_REFERENCE,
        SOURCE_DIAGNOSTIC_HISTORY,
    }:
        errors.append(f"forbidden_template_source:{src}")
    if trust in {TRUST_EVALUATION_ONLY, TRUST_FORBIDDEN_CAUSAL}:
        errors.append(f"forbidden_template_trust:{trust}")
    if src not in ELIGIBLE_TEMPLATE_SOURCES:
        errors.append(f"ineligible_template_source:{src}")
    if not eligible_for_future_btrace_semantic_use(entry):
        errors.append("entry_not_eligible_for_template_use")
    return errors


def _validate_binding(
    entry: BehaviorKnowledgeEntry,
    binding: Mapping[str, Any],
) -> list:
    errors = []
    roles = entry.parameter_roles() or entry.parameter_schema or []
    # Prefer declared parameter names from contract payload
    names = []
    for p in entry.parameters or []:
        if isinstance(p, Mapping) and p.get("name"):
            names.append(str(p["name"]))
    if not names:
        names = [str(r) for r in roles if r]
    for name in names:
        if name not in binding or binding.get(name) in (None, ""):
            errors.append(f"missing_binding_key:{name}")
    return errors


def _validate_contract_consistency(
    entry: BehaviorKnowledgeEntry, schema_id: str, domain_id: str
) -> list:
    errors = []
    if entry.behavior_schema_id != schema_id:
        errors.append("schema_mismatch")
    if entry.domain_id != domain_id:
        errors.append("domain_mismatch")
    return errors


class RegistryTemplateMaterializer:
    """Post-freeze template lookup + domain resolver instantiation."""

    def __init__(
        self,
        *,
        semantic_dir: Optional[str] = None,
        domain_id: Optional[str] = None,
        resolvers: Optional[Mapping[str, ExecutableTemplateResolver]] = None,
        stats: Optional[TemplateQueryStats] = None,
    ) -> None:
        self._semantic_dir, self._domain_id = _semantic_dir_and_domain(
            semantic_dir=semantic_dir, domain_id=domain_id
        )
        self._resolvers: Dict[str, ExecutableTemplateResolver] = dict(resolvers or {})
        self._stats_override = stats
        self._store: Optional[BehaviorSemanticStore] = None
        if self._semantic_dir:
            self._store = BehaviorSemanticStore(self._semantic_dir)

    @property
    def _stats(self) -> TemplateQueryStats:
        if self._stats_override is not None:
            return self._stats_override
        return template_query_stats()

    def register_resolver(self, resolver: ExecutableTemplateResolver) -> None:
        for scheme in ALLOWED_TEMPLATE_SCHEMES:
            if resolver.supports_scheme(scheme):
                self._resolvers[scheme] = resolver

    def _reject(
        self,
        status: str,
        reasons: list,
        *,
        gate: Optional[Dict[str, Any]] = None,
        audit_extra: Optional[Dict[str, Any]] = None,
    ) -> Tuple[None, MaterializationAudit]:
        self._stats.rejected += 1
        audit = MaterializationAudit(
            materialization_source="REGISTRY_TEMPLATE",
            status=status,
            reasons=list(reasons),
            gate=dict(gate or {}),
        )
        if audit_extra:
            for k, v in audit_extra.items():
                setattr(audit, k, v)
        return None, audit

    def materialize(
        self,
        intervention: ReplayIntervention,
        *,
        request_hypothesis_id: Optional[str] = None,
        frozen_template_ref: Optional[str] = None,
        allow_alternate_after_failure: bool = False,
    ) -> Tuple[Optional[Dict[str, Any]], MaterializationAudit]:
        """Return executable subtree or None + audit.

        ``allow_alternate_after_failure`` must remain False (no replay search).
        ``frozen_template_ref`` if set: resolve exactly that ref (one frozen template).
        """
        if allow_alternate_after_failure:
            return self._reject(
                STATUS_UNSUPPORTED,
                ["replay_driven_template_search_forbidden"],
            )

        gate = assert_frozen_intervention(intervention)
        # Allow request-level hypothesis_id to satisfy freeze gate
        if not gate.ok and "missing_hypothesis_id" in gate.reasons and request_hypothesis_id:
            gate.reasons = [r for r in gate.reasons if r != "missing_hypothesis_id"]
            gate.hypothesis_id = str(request_hypothesis_id)
            gate.ok = not gate.reasons
            gate.status = STATUS_OK if gate.ok else STATUS_GATE_FAILED

        if not gate.ok:
            self._stats.before_freeze_attempts += 1
            return self._reject(
                STATUS_GATE_FAILED,
                list(gate.reasons) or ["gate_failed"],
                gate=gate.to_dict(),
            )

        schema_b = str(gate.behavior_schema or "")
        domain_id = str(self._domain_id or "")
        if not self._store or not domain_id:
            return self._reject(
                STATUS_UNAVAILABLE,
                ["semantic_store_or_domain_unavailable"],
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                },
            )

        t0 = time.perf_counter()
        self._stats.lookups += 1
        self._stats.after_freeze += 1
        self._stats.schemas.append(schema_b)

        # Template lookup inputs: schema + domain (+ version from entry). No mission.
        entry = self._store.get_behavior_knowledge(schema_b, domain_id)
        lookup_ms = (time.perf_counter() - t0) * 1000.0
        if entry is None:
            return self._reject(
                STATUS_UNAVAILABLE,
                ["behavior_knowledge_missing"],
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                    "lookup_ms": lookup_ms,
                },
            )

        trust_errs = _validate_entry_trust(entry)
        if trust_errs:
            return self._reject(
                STATUS_INVALID,
                trust_errs,
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "template_provenance": entry.provenance.source_type,
                    "template_trust": entry.provenance.trust_class,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                    "lookup_ms": lookup_ms,
                },
            )

        consistency = _validate_contract_consistency(entry, schema_b, domain_id)
        if consistency:
            return self._reject(
                STATUS_INVALID,
                consistency,
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "lookup_ms": lookup_ms,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                },
            )

        binding_errs = _validate_binding(entry, gate.binding)
        if binding_errs:
            return self._reject(
                STATUS_INVALID,
                binding_errs,
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "lookup_ms": lookup_ms,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                    "template_provenance": entry.provenance.source_type,
                    "template_trust": entry.provenance.trust_class,
                },
            )

        template_ref = frozen_template_ref or entry.executable_template_ref
        if not template_ref:
            return self._reject(
                STATUS_UNAVAILABLE,
                ["executable_template_ref_missing"],
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "lookup_ms": lookup_ms,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                },
            )

        parsed = parse_template_ref(template_ref)
        if parsed is None:
            return self._reject(
                STATUS_INVALID,
                ["template_ref_parse_failed_or_scheme_not_allowlisted"],
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "template_ref": template_ref,
                    "lookup_ms": lookup_ms,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                },
            )

        if parsed.schema_id != schema_b:
            return self._reject(
                STATUS_INVALID,
                [f"wrong_schema_template:{parsed.schema_id}"],
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "template_ref": template_ref,
                    "lookup_ms": lookup_ms,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                },
            )

        if parsed.scheme != domain_id and parsed.scheme not in ALLOWED_TEMPLATE_SCHEMES:
            return self._reject(
                STATUS_INVALID,
                [f"wrong_domain_scheme:{parsed.scheme}"],
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "template_ref": template_ref,
                    "lookup_ms": lookup_ms,
                },
            )
        # Domain match: scheme should equal domain_id for imported KIOS entries
        if domain_id and parsed.scheme != domain_id:
            return self._reject(
                STATUS_INVALID,
                [f"wrong_domain_template:{parsed.scheme}!={domain_id}"],
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "template_ref": template_ref,
                    "lookup_ms": lookup_ms,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                },
            )

        if parsed.version != int(entry.version):
            return self._reject(
                STATUS_INVALID,
                [f"version_mismatch:ref={parsed.version},entry={entry.version}"],
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "template_ref": template_ref,
                    "template_version": parsed.version,
                    "lookup_ms": lookup_ms,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                },
            )

        resolver = self._resolvers.get(parsed.scheme)
        if resolver is None:
            return self._reject(
                STATUS_UNAVAILABLE,
                [f"no_resolver_for_scheme:{parsed.scheme}"],
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "template_ref": template_ref,
                    "lookup_ms": lookup_ms,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                },
            )

        t1 = time.perf_counter()
        resolution = resolver.resolve(
            template_ref=template_ref,
            schema_id=schema_b,
            binding=gate.binding,
            version=parsed.version,
        )
        resolve_ms = (time.perf_counter() - t1) * 1000.0
        if not resolution.ok or resolution.subtree is None:
            return self._reject(
                resolution.status if resolution.status != STATUS_OK else STATUS_INVALID,
                list(resolution.reasons) or ["resolver_failed"],
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "template_ref": template_ref,
                    "template_version": parsed.version,
                    "template_provider": resolver.resolver_id,
                    "template_provenance": entry.provenance.source_type,
                    "template_trust": entry.provenance.trust_class,
                    "lookup_ms": lookup_ms,
                    "resolve_ms": resolve_ms,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                },
            )

        footprint = resolution.footprint or compute_footprint(
            resolution.subtree, schema_b
        )
        hidden = validate_no_hidden_repair(footprint, schema_b)
        if hidden:
            return self._reject(
                STATUS_INVALID,
                hidden,
                gate=gate.to_dict(),
                audit_extra={
                    "behavior_schema": schema_b,
                    "template_ref": template_ref,
                    "template_version": parsed.version,
                    "template_provider": resolver.resolver_id,
                    "template_provenance": entry.provenance.source_type,
                    "template_trust": entry.provenance.trust_class,
                    "footprint": footprint.to_dict(),
                    "lookup_ms": lookup_ms,
                    "resolve_ms": resolve_ms,
                    "hypothesis_id": gate.hypothesis_id,
                    "intervention_kind": gate.kind,
                    "frozen_binding": dict(gate.binding),
                },
            )

        # Freeze template identity on subtree metadata (immutable semantic entry untouched)
        subtree = dict(resolution.subtree)
        meta = dict(subtree.get("metadata") or {})
        meta.update(
            {
                "constructed_from": "REGISTRY_TEMPLATE",
                "materialization_source": "REGISTRY_TEMPLATE",
                "template_ref": template_ref,
                "template_version": parsed.version,
                "resolver": resolver.resolver_id,
                "not_planted_reference_restore": True,
                "binding": dict(gate.binding),
                "hypothesis_id": gate.hypothesis_id,
            }
        )
        subtree["metadata"] = meta

        audit = MaterializationAudit(
            materialization_source="REGISTRY_TEMPLATE",
            template_ref=template_ref,
            template_version=parsed.version,
            template_provider=resolver.resolver_id,
            template_provenance=entry.provenance.source_type,
            template_trust=entry.provenance.trust_class,
            behavior_schema=schema_b,
            frozen_binding=dict(gate.binding),
            hypothesis_id=gate.hypothesis_id,
            intervention_kind=gate.kind,
            lookup_ms=lookup_ms,
            resolve_ms=resolve_ms,
            gate=gate.to_dict(),
            footprint=footprint.to_dict(),
            status=STATUS_OK,
        )
        return subtree, audit


def try_registry_materialize(
    intervention: ReplayIntervention,
    *,
    mode: Optional[str] = None,
    request_hypothesis_id: Optional[str] = None,
    semantic_dir: Optional[str] = None,
    domain_id: Optional[str] = None,
    resolvers: Optional[Mapping[str, ExecutableTemplateResolver]] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[MaterializationAudit], str]:
    """Dispatch by materializer mode.

    Returns (subtree|None, audit|None, mode_used).
    For EXISTING: (None, None, EXISTING) — caller uses inferred builder.
    For REGISTRY: requires success or returns None with audit (no post-fail fallback).
    For REGISTRY_THEN_EXISTING: if unavailable/invalid BEFORE replay, returns
    (None, audit, EXISTING) so caller may use existing materializer once.
    """
    used = mode or get_template_materializer_mode()
    if used == MATERIALIZER_EXISTING:
        return None, None, MATERIALIZER_EXISTING
    if intervention.kind not in {INT_INSERT_BEHAVIOR, INT_REPLACE_BEHAVIOR}:
        return None, None, used

    mat = RegistryTemplateMaterializer(
        semantic_dir=semantic_dir,
        domain_id=domain_id,
        resolvers=resolvers,
    )
    if resolvers is None:
        # Lazy default KIOS resolver registration
        from btrace.integrations.kios.template_resolver import (
            default_kios_resolver,
        )

        mat.register_resolver(default_kios_resolver())

    subtree, audit = mat.materialize(
        intervention, request_hypothesis_id=request_hypothesis_id
    )
    if subtree is not None:
        return subtree, audit, MATERIALIZER_REGISTRY

    if used == MATERIALIZER_REGISTRY_THEN_EXISTING:
        # Pre-replay fallback only — never after a Registry replay attempt.
        if audit.status in {STATUS_UNAVAILABLE, STATUS_INVALID, STATUS_GATE_FAILED, STATUS_UNSUPPORTED}:
            return None, audit, MATERIALIZER_EXISTING
    return None, audit, MATERIALIZER_REGISTRY


__all__ = [
    "ExecutableTemplateResolver",
    "MaterializationAudit",
    "RegistryTemplateMaterializer",
    "get_template_materializer_mode",
    "reset_template_query_stats",
    "template_query_stats",
    "try_registry_materialize",
    "MATERIALIZER_EXISTING",
    "MATERIALIZER_REGISTRY",
    "MATERIALIZER_REGISTRY_THEN_EXISTING",
]
