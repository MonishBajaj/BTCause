"""Registry R3 BehaviorKnowledgeProvider — no BTRACE causal routing."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from btrace.integrations.kios.domain_catalogue import KiosDomainBehaviorCatalogue
from btrace.shared.behavior_contract import SOURCE_DECLARED_DOMAIN_MODEL, BehaviorContract
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE, StateEffect, StatePredicate

from bt_registry.safety.passive_session import open_passive_session
from bt_registry.safety.registry_mode import MODE_PASSIVE, set_registry_mode
from bt_registry.semantic.catalogue_provider import DomainCatalogueKnowledgeProvider
from bt_registry.semantic.import_catalogue import KIOS_DOMAIN_ID, import_catalogue, import_kios_world_catalogue
from bt_registry.semantic.knowledge import (
    COMPLETENESS_COMPLETE_DECLARED,
    BehaviorKnowledgeEntry,
    knowledge_id_for,
)
from bt_registry.semantic.provider import (
    FORBIDDEN_PROVIDER_METHODS,
    MODE_CATALOGUE_PROVIDER,
    MODE_DIRECT_CATALOGUE,
    MODE_REGISTRY_PASSIVE_PROVIDER,
    assert_protocol_is_read_only,
    assert_provider_has_no_forbidden_methods,
)
from bt_registry.semantic.provider_audit import (
    AuditOnlyCompositeProvider,
    compare_behavior_knowledge_providers,
    compare_schema,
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
from bt_registry.shared.records import (
    DiagnosticAnnotation,
    ExperienceRecord,
    PlanRecord,
)
from bt_registry.store.api import record_diagnostic, record_execution, register_plan


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# A–C. Provider contract / read-only / forbidden methods
# ---------------------------------------------------------------------------


def test_protocol_read_only_and_forbidden_methods_absent() -> None:
    assert_protocol_is_read_only()
    cat = InMemoryDomainBehaviorCatalogue()
    p = DomainCatalogueKnowledgeProvider(cat, domain_id="d")
    assert_provider_has_no_forbidden_methods(p)
    for name in FORBIDDEN_PROVIDER_METHODS:
        assert not hasattr(p, name) or not callable(getattr(p, name, None))


def test_modes_documented_no_registry_active() -> None:
    assert MODE_DIRECT_CATALOGUE and MODE_CATALOGUE_PROVIDER and MODE_REGISTRY_PASSIVE_PROVIDER
    assert "REGISTRY_ACTIVE" not in {
        MODE_DIRECT_CATALOGUE,
        MODE_CATALOGUE_PROVIDER,
        MODE_REGISTRY_PASSIVE_PROVIDER,
    }


# ---------------------------------------------------------------------------
# D. Catalogue provider
# ---------------------------------------------------------------------------


def test_catalogue_provider_kios_lookup_and_queries() -> None:
    cat = KiosDomainBehaviorCatalogue.from_world_definition()
    prov = DomainCatalogueKnowledgeProvider(cat, domain_id=KIOS_DOMAIN_ID)
    screw = prov.get_catalogue_entry("screw", domain_id=KIOS_DOMAIN_ID)
    assert screw is not None
    assert screw.entry.behavior_id == "screw"
    assert prov.get_catalogue_entry("nope", domain_id=KIOS_DOMAIN_ID) is None
    assert prov.get_catalogue_entry("screw", domain_id="other") is None
    roles = prov.get_parameter_roles("screw", domain_id=KIOS_DOMAIN_ID)
    assert roles == ["hand", "tool", "part1", "part2"]
    contract = prov.get_behavior_contract("screw", domain_id=KIOS_DOMAIN_ID)
    assert contract is not None
    assert any(e.polarity == EFFECT_ADD for e in contract.provides)
    assert any(e.polarity == EFFECT_DELETE for e in contract.provides)
    schemas = prov.list_behavior_schemas(domain_id=KIOS_DOMAIN_ID)
    assert schemas == sorted(schemas)
    assert "screw" in schemas
    # Deterministic repeat
    assert schemas == prov.list_behavior_schemas(domain_id=KIOS_DOMAIN_ID)


def test_catalogue_provider_equals_direct_catalogue() -> None:
    cat = KiosDomainBehaviorCatalogue.from_world_definition()
    prov = DomainCatalogueKnowledgeProvider(cat, domain_id=KIOS_DOMAIN_ID)
    for entry in cat.iter_behaviors():
        direct = cat.get_behavior(entry.behavior_id)
        via = prov.get_catalogue_entry(entry.behavior_id, domain_id=KIOS_DOMAIN_ID)
        assert direct is not None and via is not None
        assert direct.to_dict() == via.entry.to_dict()
        assert direct.contract.to_dict() == via.behavior_contract().to_dict()
        d_roles = [p.role for p in direct.parameters]
        p_roles = prov.get_parameter_roles(entry.behavior_id, domain_id=KIOS_DOMAIN_ID)
        assert d_roles == p_roles


# ---------------------------------------------------------------------------
# E–M. Registry provider + cross equality
# ---------------------------------------------------------------------------


@pytest.fixture()
def kios_pair(tmp_path: Path):
    cat = KiosDomainBehaviorCatalogue.from_world_definition()
    sem = tmp_path / "semantic"
    report = import_kios_world_catalogue(str(sem), domain_id=KIOS_DOMAIN_ID)
    assert report.ok
    cat_prov = DomainCatalogueKnowledgeProvider(cat, domain_id=KIOS_DOMAIN_ID)
    reg_prov = RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=KIOS_DOMAIN_ID)
    return cat, cat_prov, reg_prov, sem


def test_registry_provider_lookup_version_domain(kios_pair) -> None:
    _, _, reg, _ = kios_pair
    screw = reg.get_catalogue_entry("screw", domain_id=KIOS_DOMAIN_ID)
    assert screw is not None
    assert screw.audit.version == 1
    assert screw.audit.trust_class == TRUST_SEMANTIC_CANDIDATE
    assert screw.audit.completeness == COMPLETENESS_COMPLETE_DECLARED
    assert reg.get_catalogue_entry("screw", domain_id=KIOS_DOMAIN_ID, version=1) is not None
    assert reg.get_catalogue_entry("screw", domain_id=KIOS_DOMAIN_ID, version=99) is None
    assert reg.get_catalogue_entry("screw", domain_id="wrong") is None
    assert reg.get_executable_template_ref("screw", domain_id=KIOS_DOMAIN_ID)


def test_cross_provider_semantic_equality_all_11(kios_pair) -> None:
    cat, cat_prov, reg_prov, _ = kios_pair
    schemas = sorted(e.behavior_id for e in cat.iter_behaviors())
    assert len(schemas) == 11
    for sid in schemas:
        a = cat_prov.get_catalogue_entry(sid, domain_id=KIOS_DOMAIN_ID)
        b = reg_prov.get_catalogue_entry(sid, domain_id=KIOS_DOMAIN_ID)
        assert a is not None and b is not None
        assert a.entry.contract.to_dict() == b.entry.contract.to_dict()
        assert a.entry.parameter_schema == b.entry.parameter_schema
        assert [p.to_dict() for p in a.entry.parameters] == [
            p.to_dict() for p in b.entry.parameters
        ]
        assert cat_prov.get_parameter_roles(sid, domain_id=KIOS_DOMAIN_ID) == reg_prov.get_parameter_roles(
            sid, domain_id=KIOS_DOMAIN_ID
        )
        # ADD / DELETE
        a_add = sorted(
            (e.key, e.value) for e in a.entry.contract.provides if e.polarity == EFFECT_ADD
        )
        b_add = sorted(
            (e.key, e.value) for e in b.entry.contract.provides if e.polarity == EFFECT_ADD
        )
        a_del = sorted(
            (e.key, e.value) for e in a.entry.contract.provides if e.polarity == EFFECT_DELETE
        )
        b_del = sorted(
            (e.key, e.value) for e in b.entry.contract.provides if e.polarity == EFFECT_DELETE
        )
        assert a_add == b_add and a_del == b_del
        assert a.entry.contract.reads == b.entry.contract.reads
        assert a.entry.contract.writes == b.entry.contract.writes


def test_producer_consumer_set_equality(kios_pair) -> None:
    _, cat_prov, reg_prov, _ = kios_pair
    preds = [
        StatePredicate(key="is_empty(clampgripper)", value=True),
        StatePredicate(key="hold(clampgripper, lampbulb)", value=True),
        StatePredicate(key="is_screwed_to(lampbulb, lampbase)", value=True),
        StatePredicate(key="hold(left_hand, clampgripper)", value=True),
    ]
    for pred in preds:
        cp = {h.schema_id for h in cat_prov.find_producers(pred, domain_id=KIOS_DOMAIN_ID)}
        rp = {h.schema_id for h in reg_prov.find_producers(pred, domain_id=KIOS_DOMAIN_ID)}
        assert cp == rp, pred.key
        cc = {h.schema_id for h in cat_prov.find_consumers(pred, domain_id=KIOS_DOMAIN_ID)}
        rc = {h.schema_id for h in reg_prov.find_consumers(pred, domain_id=KIOS_DOMAIN_ID)}
        assert cc == rc, pred.key


def test_audit_compare_all_consistent(kios_pair) -> None:
    _, cat_prov, reg_prov, _ = kios_pair
    report = compare_behavior_knowledge_providers(
        cat_prov,
        reg_prov,
        KIOS_DOMAIN_ID,
        predicates=[StatePredicate(key="is_empty(clampgripper)", value=True)],
    )
    assert report["n_conflict"] == 0
    assert report["missing_on_right"] == []
    assert report["extra_on_right"] == []
    assert all(r["status"] == "CONSISTENT" for r in report["schema_reports"])


def test_conflict_reporting_no_silent_merge(tmp_path: Path) -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        CatalogueEntry(
            behavior_id="screw",
            contract=BehaviorContract(
                behavior_id="screw",
                provides=[StateEffect(key="q(?x)", value=True, polarity=EFFECT_ADD)],
                parameters={"x": "?x"},
                source=SOURCE_DECLARED_DOMAIN_MODEL,
            ),
            parameter_schema=["x"],
            parameters=[BehaviorParameter(name="x", role="x")],
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        )
    )
    sem = tmp_path / "semantic"
    # Import then overwrite path with different contract via conflicting second write attempt
    import_catalogue(cat, str(sem), domain_id="d")
    # Manually plant conflicting registry entry under different fingerprint by using v2
    from bt_registry.semantic.knowledge import BehaviorKnowledgeEntry

    bad = BehaviorKnowledgeEntry(
        knowledge_id=knowledge_id_for("d", "screw", 1),
        behavior_schema_id="screw",
        domain_id="d",
        version=1,
        contract_payload=BehaviorContract(
            behavior_id="screw",
            requires=[StatePredicate(key="hold(?x)", value=True)],
            parameters={"x": "?x"},
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        ).to_dict(),
        parameter_schema=["x"],
        parameters=[{"name": "x", "type": None, "role": "x", "metadata": {}}],
        completeness=COMPLETENESS_COMPLETE_DECLARED,
        provenance=make_provenance(
            source_type=SOURCE_VERIFIED_SEMANTIC_IMPORT,
            domain_id="d",
            trust_class=TRUST_SEMANTIC_CANDIDATE,
            created_at=_now(),
        ),
    )
    # Replace file directly to simulate divergent store (conflict state for audit)
    path = sem / "d" / "screw__v1.json"
    import json

    path.write_text(json.dumps(bad.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    cat_prov = DomainCatalogueKnowledgeProvider(cat, domain_id="d")
    reg_prov = RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id="d")
    report = compare_schema(cat_prov, reg_prov, "screw", "d")
    assert report.status == "CONFLICT"
    # Composite still serves primary only — no merge
    composite = AuditOnlyCompositeProvider(cat_prov, reg_prov, domain_id="d")
    served = composite.get_behavior_contract("screw", domain_id="d")
    assert served is not None
    assert served.to_dict() == cat.get_behavior("screw").contract.to_dict()
    audit = composite.audit_conflicts(domain_id="d")
    assert audit["n_conflict"] >= 1


# ---------------------------------------------------------------------------
# Trust filter / leakage
# ---------------------------------------------------------------------------


def test_untrusted_and_benchmark_excluded(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    for schema, source, trust in (
        (
            "gen",
            SOURCE_GENERATED_UNVERIFIED,
            TRUST_PLANNING_OK,
        ),
        (
            "bench",
            SOURCE_BENCHMARK_REFERENCE,
            TRUST_EVALUATION_ONLY,
        ),
    ):
        entry = BehaviorKnowledgeEntry(
            knowledge_id=knowledge_id_for("d", schema, 1),
            behavior_schema_id=schema,
            domain_id="d",
            version=1,
            contract_payload=BehaviorContract(
                behavior_id=schema,
                provides=[StateEffect(key="q(?x)", value=True, polarity=EFFECT_ADD)],
                parameters={"x": "?x"},
                source=SOURCE_DECLARED_DOMAIN_MODEL,
            ).to_dict(),
            parameter_schema=["x"],
            parameters=[{"name": "x", "type": None, "role": "x", "metadata": {}}],
            completeness=COMPLETENESS_COMPLETE_DECLARED,
            provenance=make_provenance(
                source_type=source,
                domain_id="d",
                trust_class=trust,
                created_at=_now(),
            ),
        )
        # Bypass eligibility at write; provider must filter
        path = sem / "d"
        path.mkdir(parents=True, exist_ok=True)
        import json

        (path / f"{schema}__v1.json").write_text(
            json.dumps(entry.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    # Also add one eligible
    good = BehaviorKnowledgeEntry(
        knowledge_id=knowledge_id_for("d", "ok", 1),
        behavior_schema_id="ok",
        domain_id="d",
        version=1,
        contract_payload=BehaviorContract(
            behavior_id="ok",
            provides=[StateEffect(key="q(?x)", value=True, polarity=EFFECT_ADD)],
            parameters={"x": "?x"},
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        ).to_dict(),
        parameter_schema=["x"],
        parameters=[{"name": "x", "type": None, "role": "x", "metadata": {}}],
        completeness=COMPLETENESS_COMPLETE_DECLARED,
        provenance=make_provenance(
            source_type=SOURCE_VERIFIED_SEMANTIC_IMPORT,
            domain_id="d",
            trust_class=TRUST_SEMANTIC_CANDIDATE,
            created_at=_now(),
        ),
    )
    save_behavior_knowledge(good, str(sem))
    reg = RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id="d")
    assert reg.list_behavior_schemas(domain_id="d") == ["ok"]
    assert reg.get_catalogue_entry("gen", domain_id="d") is None
    assert reg.get_catalogue_entry("bench", domain_id="d") is None
    hits = reg.find_producers(StatePredicate(key="q(a)", value=True), domain_id="d")
    assert [h.schema_id for h in hits] == ["ok"]


def test_success_rate_root_cause_tree_do_not_affect_provider(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    sem = tmp_path / "semantic"
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        CatalogueEntry(
            behavior_id="screw",
            contract=BehaviorContract(
                behavior_id="screw",
                provides=[StateEffect(key="q(?x)", value=True, polarity=EFFECT_ADD)],
                parameters={"x": "?x"},
                source=SOURCE_DECLARED_DOMAIN_MODEL,
            ),
            parameter_schema=["x"],
            parameters=[BehaviorParameter(name="x", role="x")],
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        )
    )
    import_catalogue(cat, str(sem), domain_id="d")
    reg = RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id="d")
    before = [h.to_dict() for h in reg.find_producers(StatePredicate(key="q(a)", value=True), domain_id="d")]
    plan = PlanRecord(
        plan_id="p1",
        domain_id="d",
        btml_path=str(tmp_path / "t.btml"),
        goal_predicates={"q(a)"},
        node_signature={"place", "evil"},
        nl_description="poison tree",
        key_objects=[],
        provenance=make_provenance(
            source_type=SOURCE_GENERATED_UNVERIFIED, domain_id="d", created_at=_now()
        ),
        created_at=_now(),
        updated_at=_now(),
        metadata={"full_tree": "Sequence(evil)"},
    )
    (tmp_path / "t.btml").write_text("selector\n", encoding="utf-8")
    register_plan(plan, str(cards))
    for i in range(5):
        record_execution(
            ExperienceRecord(
                execution_id=f"e{i}",
                plan_id="p1",
                domain_id="d",
                outcome="SUCCESS" if i % 2 == 0 else "FAILURE",
                timestamp=_now(),
                provenance=make_provenance(
                    source_type=SOURCE_OBSERVED_EXECUTION, domain_id="d", created_at=_now()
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
            root_cause="B is cause",
            timestamp=_now(),
            provenance=make_provenance(
                source_type=SOURCE_DIAGNOSTIC_HISTORY,
                domain_id="d",
                trust_class=TRUST_FORBIDDEN_CAUSAL,
                created_at=_now(),
            ),
        ),
        str(cards),
    )
    after = [h.to_dict() for h in reg.find_producers(StatePredicate(key="q(a)", value=True), domain_id="d")]
    assert before == after


# ---------------------------------------------------------------------------
# Cross-domain + determinism
# ---------------------------------------------------------------------------


def test_workflow_cross_domain_provider(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    entry = BehaviorKnowledgeEntry(
        knowledge_id=knowledge_id_for("workflow", "publish", 1),
        behavior_schema_id="publish",
        domain_id="workflow",
        version=1,
        contract_payload=BehaviorContract(
            behavior_id="publish",
            requires=[StatePredicate(key="validated(?document)", value=True)],
            provides=[StateEffect(key="published(?document)", value=True, polarity=EFFECT_ADD)],
            parameters={"document": "?document"},
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        ).to_dict(),
        parameter_schema=["document"],
        parameters=[
            {"name": "document", "type": None, "role": "approved_document", "metadata": {}}
        ],
        completeness=COMPLETENESS_COMPLETE_DECLARED,
        provenance=make_provenance(
            source_type=SOURCE_VERIFIED_SEMANTIC_IMPORT,
            domain_id="workflow",
            trust_class=TRUST_SEMANTIC_CANDIDATE,
            created_at=_now(),
        ),
    )
    save_behavior_knowledge(entry, str(sem))
    # Also robotics schema with same name must not collide
    save_behavior_knowledge(
        BehaviorKnowledgeEntry(
            knowledge_id=knowledge_id_for("kios_lab", "publish", 1),
            behavior_schema_id="publish",
            domain_id="kios_lab",
            version=1,
            contract_payload=BehaviorContract(
                behavior_id="publish",
                parameters={},
                source=SOURCE_DECLARED_DOMAIN_MODEL,
            ).to_dict(),
            completeness=COMPLETENESS_COMPLETE_DECLARED,
            provenance=make_provenance(
                source_type=SOURCE_VERIFIED_SEMANTIC_IMPORT,
                domain_id="kios_lab",
                trust_class=TRUST_SEMANTIC_CANDIDATE,
                created_at=_now(),
            ),
        ),
        str(sem),
    )
    reg = RegistryBehaviorKnowledgeProvider(str(sem))
    wf = reg.get_catalogue_entry("publish", domain_id="workflow")
    assert wf is not None
    assert reg.get_parameter_roles("publish", domain_id="workflow") == ["approved_document"]
    cons = reg.find_consumers(
        StatePredicate(key="validated(doc1)", value=True), domain_id="workflow"
    )
    assert [h.schema_id for h in cons] == ["publish"]
    assert reg.get_catalogue_entry("publish", domain_id="kios_lab") is not None


def test_provider_determinism(kios_pair) -> None:
    _, cat_prov, reg_prov, _ = kios_pair
    pred = StatePredicate(key="is_empty(clampgripper)", value=True)
    a = [h.schema_id for h in reg_prov.find_producers(pred, domain_id=KIOS_DOMAIN_ID)]
    b = [h.schema_id for h in reg_prov.find_producers(pred, domain_id=KIOS_DOMAIN_ID)]
    assert a == b == sorted(a)
    c = [h.schema_id for h in cat_prov.find_producers(pred, domain_id=KIOS_DOMAIN_ID)]
    assert c == sorted(c)


# ---------------------------------------------------------------------------
# Passive poison + performance
# ---------------------------------------------------------------------------


def test_passive_registry_provider_not_fed_to_causal() -> None:
    set_registry_mode(MODE_PASSIVE)
    with open_passive_session(plant_poison_card=True, plant_semantic_poison=True) as session:
        assert session.registry_provider_initialized is True
        assert session.registry_provider_queried_by_causal is False
        assert session.provider_mode == MODE_REGISTRY_PASSIVE_PROVIDER
        payload = session.causal_poison_payload()
        assert payload["registry_provider_queried_by_causal"] is False


def test_performance_baseline(kios_pair) -> None:
    cat, cat_prov, reg_prov, _ = kios_pair
    n = 100

    def avg(fn):
        t0 = time.perf_counter()
        for _ in range(n):
            fn()
        return (time.perf_counter() - t0) / n * 1000

    direct_ms = avg(lambda: cat.get_behavior("screw"))
    cat_ms = avg(lambda: cat_prov.get_catalogue_entry("screw", domain_id=KIOS_DOMAIN_ID))
    reg_ms = avg(lambda: reg_prov.get_catalogue_entry("screw", domain_id=KIOS_DOMAIN_ID))
    pred = StatePredicate(key="is_empty(clampgripper)", value=True)
    prod_ms = avg(lambda: reg_prov.find_producers(pred, domain_id=KIOS_DOMAIN_ID))
    cons_ms = avg(
        lambda: reg_prov.find_consumers(
            StatePredicate(key="hold(left_hand, clampgripper)", value=True),
            domain_id=KIOS_DOMAIN_ID,
        )
    )
    print(
        {
            "direct_ms": round(direct_ms, 4),
            "catalogue_provider_ms": round(cat_ms, 4),
            "registry_provider_ms": round(reg_ms, 4),
            "producer_ms": round(prod_ms, 4),
            "consumer_ms": round(cons_ms, 4),
        }
    )
    assert direct_ms < 5 and cat_ms < 5 and reg_ms < 5
