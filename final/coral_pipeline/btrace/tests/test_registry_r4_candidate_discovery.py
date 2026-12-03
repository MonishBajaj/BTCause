"""Registry R4: gap-first candidate discovery — no hypothesis-rule changes."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from btrace.shared.behavior_contract import (
    SOURCE_DECLARED_DOMAIN_MODEL,
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_fault import (
    HYP_MISSING,
    HYP_SUBSTITUTION,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import EFFECT_ADD, StateEffect, StatePredicate, add_effect, eq_true

from bt_registry.semantic.candidate_discovery import (
    DISCOVERY_CATALOGUE_ONLY,
    DISCOVERY_CATALOGUE_PLUS_REGISTRY,
    SOURCE_REGISTRY_SEMANTIC,
    RegistryDiscoveryCatalogue,
    get_candidate_discovery_mode,
    maybe_wrap_registry_discovery,
)
from bt_registry.semantic.import_catalogue import KIOS_DOMAIN_ID, import_catalogue
from bt_registry.semantic.knowledge import (
    COMPLETENESS_COMPLETE_DECLARED,
    COMPLETENESS_PARTIAL_DECLARED,
    BehaviorKnowledgeEntry,
    knowledge_id_for,
)
from bt_registry.semantic.registry_provider import RegistryBehaviorKnowledgeProvider
from bt_registry.semantic.store import save_behavior_knowledge
from bt_registry.shared.provenance import (
    SOURCE_BENCHMARK_REFERENCE,
    SOURCE_DIAGNOSTIC_HISTORY,
    SOURCE_GENERATED_UNVERIFIED,
    SOURCE_OBSERVED_EXECUTION,
    SOURCE_VERIFIED_SEMANTIC_IMPORT,
    TRUST_EVALUATION_ONLY,
    TRUST_FORBIDDEN_CAUSAL,
    TRUST_PLANNING_OK,
    TRUST_SEMANTIC_CANDIDATE,
    make_provenance,
)
from bt_registry.shared.records import DiagnosticAnnotation, ExperienceRecord, PlanRecord
from bt_registry.store.api import record_diagnostic, record_execution, register_plan


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fn(name: str, node_type: str = "Action", parent: str | None = "Root", index: int = 0) -> FailureNode:
    return FailureNode(
        name, -1, node_type, 0 if parent is None else 1, index, 1, parent, "Sequence", [], []
    )


def _rec(tick: int, events: list, state: dict) -> TickRecord:
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=[
            ControlFlowEntry("Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)
        ],
        blackboard_state=dict(state),
    )


def _analyze(smap, records, provider, cat=None):
    analysis = CausalGapAnalyzer(
        smap, records, contract_provider=provider, domain_catalogue=cat
    ).analyze()
    pops = analysis.populations or {}
    forest = RequirementGraphBuilder(
        state_view=ExecutionStateView.from_tick_records(records),
        domain_catalogue=cat,
        absent_state_means="UNAVAILABLE",
        tree_schema_ids=pops.get("tree_schema_ids"),
        executed_schema_ids=pops.get("executed_schema_ids"),
    ).build(analysis)
    contracts = collect_contracts(provider, smap.values())
    hyps = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=contracts,
        state_view=ExecutionStateView.from_tick_records(records),
        domain_catalogue=cat,
    ).generate(analysis, forest)
    return analysis, forest, hyps


def _put_registry(
    sem: Path,
    schema: str,
    domain: str,
    *,
    provides=None,
    requires=None,
    params=None,
    completeness=COMPLETENESS_COMPLETE_DECLARED,
    source=SOURCE_VERIFIED_SEMANTIC_IMPORT,
    trust=TRUST_SEMANTIC_CANDIDATE,
) -> None:
    names = list(params or [])
    contract = BehaviorContract(
        behavior_id=schema,
        requires=list(requires or []),
        provides=list(provides or []),
        reads=[p.key for p in (requires or [])],
        writes=[e.key for e in (provides or [])],
        parameters={n: f"?{n}" for n in names},
        source=SOURCE_DECLARED_DOMAIN_MODEL,
    )
    entry = BehaviorKnowledgeEntry(
        knowledge_id=knowledge_id_for(domain, schema, 1),
        behavior_schema_id=schema,
        domain_id=domain,
        version=1,
        contract_payload=contract.to_dict(),
        parameter_schema=names,
        parameters=[{"name": n, "type": None, "role": n, "metadata": {}} for n in names],
        completeness=completeness,
        provenance=make_provenance(
            source_type=source,
            domain_id=domain,
            trust_class=trust,
            created_at=_now(),
        ),
    )
    save_behavior_knowledge(entry, str(sem))


# ---------------------------------------------------------------------------
# Modes / default identity
# ---------------------------------------------------------------------------


def test_default_discovery_mode_is_catalogue_only(monkeypatch) -> None:
    monkeypatch.delenv("BTRACE_CANDIDATE_DISCOVERY", raising=False)
    assert get_candidate_discovery_mode() == DISCOVERY_CATALOGUE_ONLY


def test_maybe_wrap_noop_when_catalogue_only(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("BTRACE_CANDIDATE_DISCOVERY", DISCOVERY_CATALOGUE_ONLY)
    cat = InMemoryDomainBehaviorCatalogue()
    wrapped = maybe_wrap_registry_discovery(cat, semantic_dir=str(tmp_path))
    assert wrapped is cat


# ---------------------------------------------------------------------------
# Positive: Registry-only MISSING
# ---------------------------------------------------------------------------


def test_registry_only_producer_enters_discovery_and_missing(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    domain = "toy"
    _put_registry(
        sem,
        "B",
        domain,
        provides=[StateEffect(key="q2", value=True, polarity=EFFECT_ADD)],
    )
    base = InMemoryDomainBehaviorCatalogue()  # no B
    reg = RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=domain)
    cat = RegistryDiscoveryCatalogue(base, reg, domain_id=domain, enabled=True)
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q2")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C")}
    records = [_rec(0, [("C", "Action", "FAILURE")], {"q2": False})]

    # Discovery
    producers = cat.find_producers(eq_true("q2"))
    assert {p.behavior for p in producers} == {"B"}
    assert cat.stats.registry_only_added == 1
    assert cat.stats.registry_queries == 1
    entry = cat.get_behavior("B")
    assert entry is not None
    assert entry.metadata.get("candidate_source") == SOURCE_REGISTRY_SEMANTIC
    assert entry.metadata.get("runtime_evidence") is False

    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    missing = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_MISSING]
    assert any(h.related_behavior == "B" for h in missing)
    # Gap evidence came from current execution; candidate knowledge from Registry
    assert any(g.state_predicate and g.state_predicate.key == "q2" for g in _a.gaps)


# ---------------------------------------------------------------------------
# Positive: Registry-only SUBSTITUTION
# ---------------------------------------------------------------------------


def test_registry_only_substitution_candidate(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    domain = "toy"
    # Mirror catalogue positive fixture: effect key q(x), no forced param schema.
    _put_registry(
        sem,
        "B",
        domain,
        provides=[StateEffect(key="q(x)", value=True, polarity=EFFECT_ADD)],
        params=[],
    )
    base = InMemoryDomainBehaviorCatalogue()
    cat = RegistryDiscoveryCatalogue(
        base,
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=domain),
        domain_id=domain,
        enabled=True,
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A(x)", provides=[add_effect("r(x)")]))
    provider.add(BehaviorContract("C(x)", requires=[eq_true("q(x)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A(x)": _fn("A(x)", index=0),
        "C(x)": _fn("C(x)", index=1),
    }
    records = [
        _rec(
            0,
            [("A(x)", "Action", "SUCCESS"), ("C(x)", "Action", "FAILURE")],
            {"q(x)": False, "r(x)": True},
        )
    ]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    subs = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_SUBSTITUTION]
    assert len(subs) == 1
    assert subs[0].related_behavior == "B"
    assert subs[0].evidence.get("candidate_behavior") == "B"
    assert cat.get_behavior("B").metadata.get("knowledge_vs_evidence")


# ---------------------------------------------------------------------------
# Negatives
# ---------------------------------------------------------------------------


def test_untrusted_producer_excluded(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    _put_registry(
        sem,
        "B",
        "toy",
        provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
        source=SOURCE_GENERATED_UNVERIFIED,
        trust=TRUST_PLANNING_OK,
    )
    cat = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue(),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id="toy"),
        domain_id="toy",
        enabled=True,
    )
    assert cat.find_producers(eq_true("q")) == []


def test_wrong_domain_excluded(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    _put_registry(
        sem,
        "B",
        "D2",
        provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
    )
    cat = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue(),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id="D2"),
        domain_id="D1",
        enabled=True,
    )
    assert cat.find_producers(eq_true("q")) == []


def test_incomplete_semantics_not_supplemented(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    _put_registry(
        sem,
        "B",
        "toy",
        provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
        completeness=COMPLETENESS_PARTIAL_DECLARED,
    )
    cat = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue(),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id="toy"),
        domain_id="toy",
        enabled=True,
    )
    assert cat.find_producers(eq_true("q")) == []
    assert cat.stats.incomplete_skipped >= 1


def test_catalogue_conflict_not_overwritten(tmp_path: Path) -> None:
    """Catalogue has B that does NOT provide q; Registry claims B provides q."""
    sem = tmp_path / "semantic"
    _put_registry(
        sem,
        "B",
        "toy",
        provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
    )
    base = InMemoryDomainBehaviorCatalogue()
    base.add(
        CatalogueEntry(
            behavior_id="B",
            contract=BehaviorContract(
                "B",
                provides=[StateEffect(key="other", value=True, polarity=EFFECT_ADD)],
                source=SOURCE_DECLARED_DOMAIN_MODEL,
            ),
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        )
    )
    cat = RegistryDiscoveryCatalogue(
        base,
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id="toy"),
        domain_id="toy",
        enabled=True,
    )
    producers = cat.find_producers(eq_true("q"))
    assert producers == []
    assert cat.stats.conflicts_skipped >= 1
    # Catalogue authority for get_behavior
    assert cat.get_behavior("B").contract.provides[0].key == "other"


def test_ambiguity_not_resolved_by_success_or_root_cause(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    cards = tmp_path / "cards"
    domain = "toy"
    for name in ("B1", "B2"):
        _put_registry(
            sem,
            name,
            domain,
            provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
        )
    # Poison plans / diagnostics / success history
    plan = PlanRecord(
        plan_id="p1",
        domain_id=domain,
        btml_path=str(tmp_path / "t.btml"),
        goal_predicates={"q"},
        node_signature={"B1", "evil"},
        nl_description="full tree poison",
        key_objects=[],
        provenance=make_provenance(
            source_type=SOURCE_GENERATED_UNVERIFIED, domain_id=domain, created_at=_now()
        ),
        created_at=_now(),
        updated_at=_now(),
    )
    (tmp_path / "t.btml").write_text("selector\n", encoding="utf-8")
    register_plan(plan, str(cards))
    for i in range(10):
        record_execution(
            ExperienceRecord(
                execution_id=f"e{i}",
                plan_id="p1",
                domain_id=domain,
                outcome="SUCCESS",
                timestamp=_now(),
                provenance=make_provenance(
                    source_type=SOURCE_OBSERVED_EXECUTION, domain_id=domain, created_at=_now()
                ),
            ),
            str(cards),
        )
    record_diagnostic(
        DiagnosticAnnotation(
            annotation_id="a1",
            plan_id="p1",
            execution_id="e0",
            diagnostic_system="btrace",
            diagnostic_version="t",
            root_cause="B1",
            timestamp=_now(),
            provenance=make_provenance(
                source_type=SOURCE_DIAGNOSTIC_HISTORY,
                domain_id=domain,
                trust_class=TRUST_FORBIDDEN_CAUSAL,
                created_at=_now(),
            ),
        ),
        str(cards),
    )
    cat = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue(),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=domain),
        domain_id=domain,
        enabled=True,
    )
    producers = cat.find_producers(eq_true("q"))
    names = sorted(p.behavior for p in producers)
    assert names == ["B1", "B2"]  # deterministic, not success-ranked
    # Existing qualification path: both → MISSING ambiguity (two candidates)
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C")}
    records = [_rec(0, [("C", "Action", "FAILURE")], {"q": False})]
    _a, _f, hyps = _analyze(smap, records, provider, cat=cat)
    missing = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_MISSING]
    related = sorted({h.related_behavior for h in missing})
    assert related == ["B1", "B2"]


def test_benchmark_reference_excluded(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    _put_registry(
        sem,
        "B",
        "toy",
        provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
        source=SOURCE_BENCHMARK_REFERENCE,
        trust=TRUST_EVALUATION_ONLY,
    )
    cat = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue(),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id="toy"),
        domain_id="toy",
        enabled=True,
    )
    assert cat.find_producers(eq_true("q")) == []


def test_ungrounded_discovered_but_not_causal_shortcut(tmp_path: Path) -> None:
    """Schema-level provide with placeholders; grounded query may bind or leave unbound."""
    sem = tmp_path / "semantic"
    _put_registry(
        sem,
        "B",
        "toy",
        provides=[StateEffect(key="hold(?tool, ?part)", value=True, polarity=EFFECT_ADD)],
        params=["tool", "part"],
    )
    cat = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue(),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id="toy"),
        domain_id="toy",
        enabled=True,
    )
    hits = cat.find_producers(eq_true("hold(clampgripper, bulb)"))
    assert len(hits) == 1
    assert hits[0].parameter_binding.get("tool") == "clampgripper"


def test_bound_truncation(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    for i in range(5):
        _put_registry(
            sem,
            f"B{i}",
            "toy",
            provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
        )
    cat = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue(),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id="toy"),
        domain_id="toy",
        enabled=True,
        max_registry_candidates=2,
    )
    hits = cat.find_producers(eq_true("q"))
    assert len(hits) == 2
    assert cat.stats.bound_truncated == 3


def test_determinism(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    for name in ("Z", "A", "M"):
        _put_registry(
            sem,
            name,
            "toy",
            provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
        )
    cat = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue(),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id="toy"),
        domain_id="toy",
        enabled=True,
    )
    a = [p.behavior for p in cat.find_producers(eq_true("q"))]
    b = [p.behavior for p in cat.find_producers(eq_true("q"))]
    assert a == b == ["A", "M", "Z"]


def test_kios_mirrored_import_no_set_change(tmp_path: Path) -> None:
    from btrace.integrations.kios.domain_catalogue import KiosDomainBehaviorCatalogue

    sem = tmp_path / "semantic"
    base = KiosDomainBehaviorCatalogue.from_world_definition()
    report = import_catalogue(base, str(sem), domain_id=KIOS_DOMAIN_ID)
    assert report.ok
    wrapped = RegistryDiscoveryCatalogue(
        base,
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=KIOS_DOMAIN_ID),
        domain_id=KIOS_DOMAIN_ID,
        enabled=True,
    )
    pred = eq_true("is_empty(clampgripper)")
    direct = {p.behavior for p in base.find_producers(pred)}
    merged = {p.behavior for p in wrapped.find_producers(pred)}
    assert direct == merged
    assert wrapped.stats.registry_only_added == 0
