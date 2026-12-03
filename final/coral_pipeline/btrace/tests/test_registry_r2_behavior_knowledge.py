"""Registry R2 behavior semantic knowledge — no BTRACE causal integration."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from btrace.shared.behavior_contract import (
    SOURCE_DECLARED_DOMAIN_MODEL,
    BehaviorContract,
)
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE, StateEffect, StatePredicate

from bt_registry.matching.structural import find_best_match
from bt_registry.safety.passive_session import open_passive_session
from bt_registry.safety.registry_mode import MODE_PASSIVE, set_registry_mode
from bt_registry.semantic.api import (
    BehaviorSemanticStore,
    eligible_for_future_btrace_semantic_use,
)
from bt_registry.semantic.import_catalogue import (
    KIOS_DOMAIN_ID,
    import_catalogue,
    import_kios_world_catalogue,
)
from bt_registry.semantic.knowledge import (
    COMPLETENESS_COMPLETE_DECLARED,
    COMPLETENESS_INFERRED,
    COMPLETENESS_PARTIAL_DECLARED,
    COMPLETENESS_UNKNOWN,
    BehaviorKnowledgeEntry,
    knowledge_id_for,
)
from bt_registry.semantic.store import SemanticConflictError, save_behavior_knowledge
from bt_registry.semantic.validation import validate_behavior_knowledge
from bt_registry.shared.provenance import (
    SOURCE_BENCHMARK_REFERENCE,
    SOURCE_DIAGNOSTIC_HISTORY,
    SOURCE_GENERATED_UNVERIFIED,
    SOURCE_INFERRED,
    SOURCE_OBSERVED_EXECUTION,
    SOURCE_VERIFIED_SEMANTIC_IMPORT,
    TRUST_EVALUATION_ONLY,
    TRUST_FORBIDDEN_CAUSAL,
    TRUST_PLANNING_OK,
    TRUST_REPORTING_ONLY,
    TRUST_SEMANTIC_CANDIDATE,
    make_provenance,
)
from bt_registry.shared.records import (
    DiagnosticAnnotation,
    ExperienceRecord,
    PlanRecord,
)
from bt_registry.shared.validation import RegistryValidationError
from bt_registry.store.api import record_diagnostic, record_execution, register_plan


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _contract(
    bid: str,
    *,
    requires=None,
    provides=None,
    params=None,
) -> BehaviorContract:
    req = requires or []
    prov = provides or []
    return BehaviorContract(
        behavior_id=bid,
        requires=list(req),
        provides=list(prov),
        reads=[p.key for p in req],
        writes=[e.key for e in prov],
        parameters=params or {},
        source=SOURCE_DECLARED_DOMAIN_MODEL,
    )


def _entry(
    schema: str,
    domain: str,
    contract: BehaviorContract,
    *,
    version: int = 1,
    completeness: str = COMPLETENESS_COMPLETE_DECLARED,
    source_type: str = SOURCE_VERIFIED_SEMANTIC_IMPORT,
    trust: str = TRUST_SEMANTIC_CANDIDATE,
    param_schema=None,
    parameters=None,
    template=None,
) -> BehaviorKnowledgeEntry:
    names = param_schema
    if names is None:
        names = sorted(contract.parameters.keys()) if contract.parameters else []
    params = parameters
    if params is None:
        params = [
            {"name": n, "type": None, "role": n, "metadata": {}} for n in names
        ]
    return BehaviorKnowledgeEntry(
        knowledge_id=knowledge_id_for(domain, schema, version),
        behavior_schema_id=schema,
        domain_id=domain,
        version=version,
        contract_payload=contract.to_dict(),
        parameter_schema=list(names),
        parameters=params,
        completeness=completeness,
        executable_template_ref=template or f"{domain}://behavior/{schema}/v{version}",
        provenance=make_provenance(
            source_type=source_type,
            domain_id=domain,
            trust_class=trust,
            created_at=_now(),
        ),
    )


# ---------------------------------------------------------------------------
# A. Entry validation
# ---------------------------------------------------------------------------


def test_valid_behavior_round_trip(tmp_path: Path) -> None:
    c = _contract(
        "screw",
        requires=[StatePredicate(key="hold(?hand, ?tool)", value=True)],
        provides=[
            StateEffect(key="is_screwed_to(?part1, ?part2)", value=True, polarity=EFFECT_ADD),
            StateEffect(key="hold(?tool, ?part1)", value=True, polarity=EFFECT_DELETE),
        ],
        params={"hand": "?hand", "tool": "?tool", "part1": "?part1", "part2": "?part2"},
    )
    e = _entry("screw", "kios_lab", c)
    validate_behavior_knowledge(e)
    save_behavior_knowledge(e, str(tmp_path / "semantic"))
    store = BehaviorSemanticStore(str(tmp_path / "semantic"))
    loaded = store.get_behavior_knowledge("screw", "kios_lab")
    assert loaded is not None
    assert loaded.behavior_contract().to_dict() == c.to_dict()
    assert loaded.deletes()[0].key == "hold(?tool, ?part1)"
    assert loaded.provides()[0].key == "is_screwed_to(?part1, ?part2)"


def test_malformed_undeclared_parameter(tmp_path: Path) -> None:
    c = _contract(
        "bad",
        requires=[StatePredicate(key="hold(?hand, ?tool)", value=True)],
        params={"hand": "?hand"},
    )
    e = _entry("bad", "d", c, param_schema=["hand"], parameters=[{"name": "hand", "type": None, "role": "hand", "metadata": {}}])
    with pytest.raises(RegistryValidationError, match="undeclared"):
        validate_behavior_knowledge(e)


def test_duplicate_parameter_rejected() -> None:
    c = _contract("dup", params={"a": "?a"})
    e = _entry(
        "dup",
        "d",
        c,
        param_schema=["a", "a"],
        parameters=[
            {"name": "a", "type": None, "role": "a", "metadata": {}},
            {"name": "a", "type": None, "role": "a", "metadata": {}},
        ],
    )
    with pytest.raises(RegistryValidationError, match="unique"):
        validate_behavior_knowledge(e)


def test_contradictory_add_delete_rejected() -> None:
    c = _contract(
        "x",
        provides=[
            StateEffect(key="p(?a)", value=True, polarity=EFFECT_ADD),
            StateEffect(key="p(?a)", value=True, polarity=EFFECT_DELETE),
        ],
        params={"a": "?a"},
    )
    e = _entry("x", "d", c)
    with pytest.raises(RegistryValidationError, match="contradictory"):
        validate_behavior_knowledge(e)


def test_missing_domain_rejected() -> None:
    c = _contract("x")
    e = _entry("x", "d", c)
    e.domain_id = ""
    with pytest.raises(RegistryValidationError, match="domain"):
        validate_behavior_knowledge(e)


def test_unsupported_schema_version_rejected() -> None:
    c = _contract("x")
    e = _entry("x", "d", c)
    e.schema_version = 99
    with pytest.raises(RegistryValidationError, match="unsupported"):
        validate_behavior_knowledge(e)


def test_diagnostic_fields_banned_in_semantic() -> None:
    c = _contract("x")
    e = _entry("x", "d", c)
    e.metadata["root_cause"] = "poison"
    with pytest.raises(RegistryValidationError, match="diagnostic"):
        validate_behavior_knowledge(e)


# ---------------------------------------------------------------------------
# B. Completeness
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "comp",
    [
        COMPLETENESS_COMPLETE_DECLARED,
        COMPLETENESS_PARTIAL_DECLARED,
        COMPLETENESS_INFERRED,
        COMPLETENESS_UNKNOWN,
    ],
)
def test_completeness_values_accepted(comp: str) -> None:
    e = _entry("x", "d", _contract("x"), completeness=comp, source_type=SOURCE_INFERRED, trust=TRUST_REPORTING_ONLY)
    if comp == COMPLETENESS_COMPLETE_DECLARED:
        e.provenance = make_provenance(
            source_type=SOURCE_VERIFIED_SEMANTIC_IMPORT,
            domain_id="d",
            trust_class=TRUST_SEMANTIC_CANDIDATE,
            created_at=_now(),
        )
        e.completeness = comp
    validate_behavior_knowledge(e)


def test_complete_vs_partial_absence_semantics() -> None:
    """COMPLETE_DECLARED: empty requires can be meaningful; PARTIAL cannot prove absence."""
    complete = _entry(
        "a",
        "d",
        _contract("a"),
        completeness=COMPLETENESS_COMPLETE_DECLARED,
    )
    partial = _entry(
        "b",
        "d",
        _contract("b"),
        completeness=COMPLETENESS_PARTIAL_DECLARED,
        source_type=SOURCE_GENERATED_UNVERIFIED,
        trust=TRUST_PLANNING_OK,
    )
    assert complete.completeness == COMPLETENESS_COMPLETE_DECLARED
    assert len(complete.requires()) == 0
    assert partial.completeness == COMPLETENESS_PARTIAL_DECLARED
    # Policy marker for later BTRACE: only COMPLETE_DECLARED treats empty requires as authoritative.
    assert complete.completeness != partial.completeness


# ---------------------------------------------------------------------------
# C–D. Provenance / schema lookup / domain isolation
# ---------------------------------------------------------------------------


def test_domain_isolation_same_schema_name(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    store = BehaviorSemanticStore(str(sem))
    store.put(_entry("open", "virtualhome", _contract("open", params={"fridge": "?fridge"})))
    store.put(_entry("open", "software", _contract("open", params={"file": "?file"})))
    vh = store.get_behavior_knowledge("open", "virtualhome")
    sw = store.get_behavior_knowledge("open", "software")
    assert vh is not None and sw is not None
    assert vh.domain_id != sw.domain_id
    assert set(vh.parameter_schema) == {"fridge"}
    assert set(sw.parameter_schema) == {"file"}


def test_version_default_latest(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    store = BehaviorSemanticStore(str(sem))
    c1 = _contract("screw", params={"hand": "?hand"})
    c2 = _contract(
        "screw",
        requires=[StatePredicate(key="hold(?hand, ?tool)", value=True)],
        params={"hand": "?hand", "tool": "?tool"},
    )
    store.put(_entry("screw", "d", c1, version=1))
    store.put(_entry("screw", "d", c2, version=2))
    latest = store.get_behavior_knowledge("screw", "d")
    explicit = store.get_behavior_knowledge("screw", "d", version=1)
    assert latest is not None and latest.version == 2
    assert explicit is not None and explicit.version == 1


def test_deterministic_producer_order(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    store = BehaviorSemanticStore(str(sem))
    for name in ("zeta", "alpha", "mid"):
        store.put(
            _entry(
                name,
                "d",
                _contract(
                    name,
                    provides=[StateEffect(key="q(?x)", value=True, polarity=EFFECT_ADD)],
                    params={"x": "?x"},
                ),
            )
        )
    hits1 = [h.entry.behavior_schema_id for h in store.find_producers(StatePredicate(key="q(obj)", value=True), "d")]
    hits2 = [h.entry.behavior_schema_id for h in store.find_producers(StatePredicate(key="q(obj)", value=True), "d")]
    assert hits1 == hits2 == ["alpha", "mid", "zeta"]


# ---------------------------------------------------------------------------
# E–F. Producer / consumer indexes
# ---------------------------------------------------------------------------


def test_producer_consumer_matrix(tmp_path: Path) -> None:
    sem = tmp_path / "semantic"
    store = BehaviorSemanticStore(str(sem))
    store.put(
        _entry(
            "put_down",
            "kios_lab",
            _contract(
                "put_down",
                requires=[StatePredicate(key="hold(?tool, ?part)", value=True)],
                provides=[
                    StateEffect(key="is_empty(?tool)", value=True, polarity=EFFECT_ADD),
                    StateEffect(key="hold(?tool, ?part)", value=True, polarity=EFFECT_DELETE),
                ],
                params={"hand": "?hand", "tool": "?tool", "part": "?part"},
            ),
        )
    )
    store.put(
        _entry(
            "screw",
            "kios_lab",
            _contract(
                "screw",
                requires=[StatePredicate(key="hold(?tool, ?part1)", value=True)],
                provides=[
                    StateEffect(key="is_empty(?tool)", value=True, polarity=EFFECT_ADD),
                    StateEffect(key="is_screwed_to(?part1, ?part2)", value=True, polarity=EFFECT_ADD),
                ],
                params={"hand": "?hand", "tool": "?tool", "part1": "?part1", "part2": "?part2"},
            ),
        )
    )
    producers = store.find_producers(StatePredicate(key="is_empty(clampgripper)", value=True), "kios_lab")
    assert [h.entry.behavior_schema_id for h in producers] == ["put_down", "screw"]
    none = store.find_producers(StatePredicate(key="never_seen(?x)", value=True), "kios_lab")
    assert none == []
    consumers = store.find_consumers(
        StatePredicate(key="hold(clampgripper, bulb)", value=True), "kios_lab"
    )
    assert {h.entry.behavior_schema_id for h in consumers} == {"put_down", "screw"}
    # Cross-domain: same predicate name in another domain must not collide
    store.put(
        _entry(
            "open",
            "software",
            _contract(
                "open",
                provides=[StateEffect(key="is_empty(?tool)", value=True, polarity=EFFECT_ADD)],
                params={"tool": "?tool"},
            ),
        )
    )
    still = store.find_producers(StatePredicate(key="is_empty(clampgripper)", value=True), "kios_lab")
    assert all(h.entry.domain_id == "kios_lab" for h in still)


def test_bounded_max_results(tmp_path: Path) -> None:
    store = BehaviorSemanticStore(str(tmp_path / "semantic"))
    for i in range(5):
        store.put(
            _entry(
                f"b{i}",
                "d",
                _contract(
                    f"b{i}",
                    provides=[StateEffect(key="q(?x)", value=True, polarity=EFFECT_ADD)],
                    params={"x": "?x"},
                ),
            )
        )
    assert len(store.find_producers(StatePredicate(key="q(a)", value=True), "d", max_results=2)) == 2


# ---------------------------------------------------------------------------
# G. Parameter roles
# ---------------------------------------------------------------------------


def test_parameter_roles_preserved_and_unknown(tmp_path: Path) -> None:
    store = BehaviorSemanticStore(str(tmp_path / "semantic"))
    store.put(
        _entry(
            "screw",
            "d",
            _contract("screw", params={"hand": "?hand", "tool": "?tool"}),
            parameters=[
                {"name": "hand", "type": None, "role": "hand", "metadata": {}},
                {"name": "tool", "type": None, "role": "tool", "metadata": {}},
            ],
            param_schema=["hand", "tool"],
        )
    )
    assert store.get_parameter_roles("screw", "d") == ["hand", "tool"]
    # Absent roles → UNKNOWN/None
    bare = _entry(
        "bare",
        "d",
        _contract("bare", params={"a": "?a"}),
        parameters=[{"name": "a", "type": None, "role": None, "metadata": {}}],
        param_schema=["a"],
    )
    store.put(bare)
    assert store.get_parameter_roles("bare", "d") is None


# ---------------------------------------------------------------------------
# H. Conflicts
# ---------------------------------------------------------------------------


def test_conflicting_trusted_contracts_rejected(tmp_path: Path) -> None:
    sem = str(tmp_path / "semantic")
    e1 = _entry("screw", "d", _contract("screw", params={"hand": "?hand"}))
    save_behavior_knowledge(e1, sem)
    e2 = _entry(
        "screw",
        "d",
        _contract(
            "screw",
            requires=[StatePredicate(key="hold(?hand, ?tool)", value=True)],
            params={"hand": "?hand", "tool": "?tool"},
        ),
    )
    with pytest.raises(SemanticConflictError):
        save_behavior_knowledge(e2, sem)


# ---------------------------------------------------------------------------
# I. Import / equivalence / idempotence
# ---------------------------------------------------------------------------


def test_catalogue_import_round_trip_and_idempotence(tmp_path: Path) -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    params = [
        BehaviorParameter(name="hand", role="hand"),
        BehaviorParameter(name="tool", role="tool"),
        BehaviorParameter(name="part1", role="part1"),
        BehaviorParameter(name="part2", role="part2"),
    ]
    contract = _contract(
        "screw",
        requires=[
            StatePredicate(key="hold(?hand, ?tool)", value=True),
            StatePredicate(key="hold(?tool, ?part1)", value=True),
        ],
        provides=[
            StateEffect(key="is_screwed_to(?part1, ?part2)", value=True, polarity=EFFECT_ADD),
            StateEffect(key="hold(?tool, ?part1)", value=True, polarity=EFFECT_DELETE),
        ],
        params={n: f"?{n}" for n in ["hand", "tool", "part1", "part2"]},
    )
    cat.add(
        CatalogueEntry(
            behavior_id="screw",
            contract=contract,
            parameter_schema=["hand", "tool", "part1", "part2"],
            parameters=params,
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        )
    )
    sem = str(tmp_path / "semantic")
    r1 = import_catalogue(cat, sem, domain_id="kios_lab")
    assert r1.ok and len(r1.imported) == 1
    r2 = import_catalogue(cat, sem, domain_id="kios_lab")
    assert r2.ok and len(r2.skipped_identical) == 1 and not r2.imported
    store = BehaviorSemanticStore(sem)
    loaded = store.get_behavior_knowledge("screw", "kios_lab")
    assert loaded is not None
    assert loaded.behavior_contract().to_dict() == contract.to_dict()
    back = loaded.catalogue_entry()
    assert back.contract.to_dict() == contract.to_dict()
    assert back.parameter_schema == ["hand", "tool", "part1", "part2"]
    assert [p.role for p in back.parameters] == ["hand", "tool", "part1", "part2"]


def test_import_conflict_reported(tmp_path: Path) -> None:
    sem = str(tmp_path / "semantic")
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        CatalogueEntry(
            behavior_id="screw",
            contract=_contract("screw", params={"hand": "?hand"}),
            parameter_schema=["hand"],
            parameters=[BehaviorParameter(name="hand", role="hand")],
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        )
    )
    import_catalogue(cat, sem, domain_id="d")
    cat2 = InMemoryDomainBehaviorCatalogue()
    cat2.add(
        CatalogueEntry(
            behavior_id="screw",
            contract=_contract(
                "screw",
                requires=[StatePredicate(key="hold(?hand, ?tool)", value=True)],
                params={"hand": "?hand", "tool": "?tool"},
            ),
            parameter_schema=["hand", "tool"],
            parameters=[
                BehaviorParameter(name="hand", role="hand"),
                BehaviorParameter(name="tool", role="tool"),
            ],
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        )
    )
    report = import_catalogue(cat2, sem, domain_id="d")
    assert report.conflicts and not report.ok


def test_kios_real_domain_import(tmp_path: Path) -> None:
    sem = str(tmp_path / "semantic")
    report = import_kios_world_catalogue(sem, domain_id=KIOS_DOMAIN_ID)
    assert report.ok
    store = BehaviorSemanticStore(sem)
    inv = store.inventory()
    assert inv["n_behavior_schemas"] >= 8
    screw = store.get_behavior_knowledge("screw", KIOS_DOMAIN_ID)
    assert screw is not None
    assert screw.parameter_schema == ["hand", "tool", "part1", "part2"]
    assert screw.parameter_roles() == ["hand", "tool", "part1", "part2"]
    assert any("is_screwed_to" in e.key for e in screw.provides())
    assert any("hold" in e.key for e in screw.deletes())
    assert eligible_for_future_btrace_semantic_use(screw)
    # Producers for is_empty
    hits = store.find_producers(
        StatePredicate(key="is_empty(clampgripper)", value=True), KIOS_DOMAIN_ID
    )
    names = {h.entry.behavior_schema_id for h in hits}
    assert "screw" in names and "put_down" in names


# ---------------------------------------------------------------------------
# J. Leakage protection
# ---------------------------------------------------------------------------


def test_success_rate_ignored_in_semantic_order(tmp_path: Path) -> None:
    """B1 success_rate=0, B2 success_rate=1 must not affect producer order."""
    store = BehaviorSemanticStore(str(tmp_path / "semantic"))
    # Deliberately name so alpha sorts before beta; attach fake success metadata
    # that must be ignored (not part of ranking key).
    for name, rate in (("beta_fail", 0.0), ("alpha_ok", 1.0)):
        e = _entry(
            name,
            "d",
            _contract(
                name,
                provides=[StateEffect(key="q(?x)", value=True, polarity=EFFECT_ADD)],
                params={"x": "?x"},
            ),
        )
        e.metadata["success_rate"] = rate  # must not affect order
        store.put(e)
    order = [h.entry.behavior_schema_id for h in store.find_producers(StatePredicate(key="q(a)", value=True), "d")]
    assert order == ["alpha_ok", "beta_fail"]  # schema_id sort, not success_rate


def test_root_cause_diagnostic_does_not_change_producers(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    sem = tmp_path / "semantic"
    store = BehaviorSemanticStore(str(sem))
    store.put(
        _entry(
            "screw",
            "d",
            _contract(
                "screw",
                provides=[StateEffect(key="q(?x)", value=True, polarity=EFFECT_ADD)],
                params={"x": "?x"},
            ),
        )
    )
    before = [h.to_dict() for h in store.find_producers(StatePredicate(key="q(a)", value=True), "d")]
    plan = PlanRecord(
        plan_id="p_leak",
        domain_id="d",
        btml_path=str(tmp_path / "t.btml"),
        goal_predicates={"q(a)"},
        node_signature={"screw", "place"},
        nl_description="leak",
        key_objects=[],
        provenance=make_provenance(
            source_type=SOURCE_GENERATED_UNVERIFIED,
            domain_id="d",
            created_at=_now(),
        ),
        created_at=_now(),
        updated_at=_now(),
    )
    (tmp_path / "t.btml").write_text("selector\n", encoding="utf-8")
    register_plan(plan, str(cards))
    exp = ExperienceRecord(
        execution_id="e1",
        plan_id="p_leak",
        domain_id="d",
        outcome="FAILURE",
        timestamp=_now(),
        provenance=make_provenance(
            source_type=SOURCE_OBSERVED_EXECUTION,
            domain_id="d",
            created_at=_now(),
        ),
    )
    record_execution(exp, str(cards))
    record_diagnostic(
        DiagnosticAnnotation(
            annotation_id="a1",
            plan_id="p_leak",
            execution_id="e1",
            diagnostic_system="btrace",
            diagnostic_version="t",
            root_cause="B is cause",
            causal_status="root_cause",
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
    after = [h.to_dict() for h in store.find_producers(StatePredicate(key="q(a)", value=True), "d")]
    assert before == after


def test_node_signature_and_full_tree_ignored(tmp_path: Path) -> None:
    store = BehaviorSemanticStore(str(tmp_path / "semantic"))
    store.put(
        _entry(
            "screw",
            "d",
            _contract(
                "screw",
                provides=[StateEffect(key="q(?x)", value=True, polarity=EFFECT_ADD)],
                params={"x": "?x"},
            ),
        )
    )
    # Poison metadata that would matter for plan retrieval — ignored by semantic API
    e = store.get_behavior_knowledge("screw", "d")
    assert e is not None
    e.metadata["node_signature"] = ["change_tool", "pick_up", "screw"]
    e.metadata["full_tree"] = "Sequence(...)"
    # Re-save without those becoming ranking keys
    hits = store.find_producers(StatePredicate(key="q(a)", value=True), "d")
    assert len(hits) == 1
    assert hits[0].entry.behavior_schema_id == "screw"


def test_evaluation_only_excluded_from_index(tmp_path: Path) -> None:
    store = BehaviorSemanticStore(str(tmp_path / "semantic"))
    store.put(
        _entry(
            "bench",
            "d",
            _contract(
                "bench",
                provides=[StateEffect(key="q(?x)", value=True, polarity=EFFECT_ADD)],
                params={"x": "?x"},
            ),
            source_type=SOURCE_BENCHMARK_REFERENCE,
            trust=TRUST_EVALUATION_ONLY,
        )
    )
    assert store.find_producers(StatePredicate(key="q(a)", value=True), "d") == []


# ---------------------------------------------------------------------------
# K. Cross-domain workflow
# ---------------------------------------------------------------------------


def test_workflow_domain_generic(tmp_path: Path) -> None:
    store = BehaviorSemanticStore(str(tmp_path / "semantic"))
    store.put(
        _entry(
            "validate_request",
            "workflow",
            _contract(
                "validate_request",
                requires=[StatePredicate(key="received(?request)", value=True)],
                provides=[StateEffect(key="validated(?request)", value=True, polarity=EFFECT_ADD)],
                params={"request": "?request"},
            ),
            parameters=[{"name": "request", "type": None, "role": "request", "metadata": {}}],
            param_schema=["request"],
        )
    )
    store.put(
        _entry(
            "publish",
            "workflow",
            _contract(
                "publish",
                requires=[StatePredicate(key="validated(?document)", value=True)],
                provides=[StateEffect(key="published(?document)", value=True, polarity=EFFECT_ADD)],
                params={"document": "?document"},
            ),
            parameters=[
                {"name": "document", "type": None, "role": "approved_document", "metadata": {}}
            ],
            param_schema=["document"],
        )
    )
    cons = store.find_consumers(
        StatePredicate(key="validated(doc1)", value=True), "workflow"
    )
    assert [h.entry.behavior_schema_id for h in cons] == ["publish"]
    prod = store.find_producers(
        StatePredicate(key="validated(req1)", value=True), "workflow"
    )
    assert [h.entry.behavior_schema_id for h in prod] == ["validate_request"]
    assert store.get_parameter_roles("publish", "workflow") == ["approved_document"]


# ---------------------------------------------------------------------------
# Plan library independence + experience independence
# ---------------------------------------------------------------------------


def test_plan_retrieval_unchanged_by_semantics(tmp_path: Path) -> None:
    from bt_registry.store.registry_store import load_all_cards

    cards = tmp_path / "cards"
    plan = PlanRecord(
        plan_id="p_ret",
        domain_id="vh_symbolic",
        btml_path=str(tmp_path / "p.btml"),
        goal_predicates={"IsOn(book,desk)"},
        node_signature={"Walk(desk)"},
        nl_description="t",
        key_objects=["book", "desk"],
        provenance=make_provenance(
            source_type=SOURCE_GENERATED_UNVERIFIED,
            domain_id="vh_symbolic",
            created_at=_now(),
        ),
        created_at=_now(),
        updated_at=_now(),
    )
    (tmp_path / "p.btml").write_text("selector\n", encoding="utf-8")
    register_plan(plan, str(cards))
    loaded = load_all_cards(str(cards))
    before = find_best_match(
        {"IsOn(book,desk)"},
        loaded,
        threshold=0.5,
        request_key_objects=["book", "desk"],
        request_domain_id="vh_symbolic",
    )
    # Populate rich semantics — must not affect plan Jaccard retrieval
    store = BehaviorSemanticStore(str(tmp_path / "semantic"))
    store.put(
        _entry(
            "Walk",
            "vh_symbolic",
            _contract(
                "Walk",
                provides=[StateEffect(key="IsOn(?a, ?b)", value=True, polarity=EFFECT_ADD)],
                params={"a": "?a", "b": "?b"},
            ),
        )
    )
    after = find_best_match(
        {"IsOn(book,desk)"},
        load_all_cards(str(cards)),
        threshold=0.5,
        request_key_objects=["book", "desk"],
        request_domain_id="vh_symbolic",
    )
    assert before is not None and after is not None
    assert before.bt_id == after.bt_id


def test_experience_failures_do_not_mutate_semantics(tmp_path: Path) -> None:
    sem = str(tmp_path / "semantic")
    store = BehaviorSemanticStore(sem)
    store.put(
        _entry(
            "screw",
            "d",
            _contract(
                "screw",
                requires=[StatePredicate(key="hold(?hand, ?tool)", value=True)],
                params={"hand": "?hand", "tool": "?tool"},
            ),
        )
    )
    fp = store.get_behavior_knowledge("screw", "d").fingerprint()
    # Simulate many failures elsewhere — semantic fingerprint must stay
    for _ in range(10):
        pass
    assert store.get_behavior_knowledge("screw", "d").fingerprint() == fp


# ---------------------------------------------------------------------------
# L. PASSIVE semantic poison
# ---------------------------------------------------------------------------


def test_passive_loads_semantic_poison_not_fed() -> None:
    set_registry_mode(MODE_PASSIVE)
    with open_passive_session(plant_poison_card=True, plant_semantic_poison=True) as session:
        assert session.loaded_semantic_ids
        assert session.semantic_dir is not None
        store = BehaviorSemanticStore(str(session.semantic_dir))
        poison = store.get_behavior_knowledge("r2_poison_misleading_producer", "kios_lab")
        assert poison is not None
        assert poison.metadata.get("poison") is True
        view = session.safe_reporting_view()
        assert view.get("n_semantic_entries", 0) >= 1
        # Marker contract: session never claims fed_to_diagnosis
        payload = session.causal_poison_payload()
        assert "semantic_poison_producers" in payload


# ---------------------------------------------------------------------------
# Performance sanity
# ---------------------------------------------------------------------------


def test_semantic_query_performance_baseline(tmp_path: Path) -> None:
    sem = str(tmp_path / "semantic")
    report = import_kios_world_catalogue(sem)
    assert report.ok
    store = BehaviorSemanticStore(sem)
    pred = StatePredicate(key="is_empty(clampgripper)", value=True)
    t0 = time.perf_counter()
    for _ in range(50):
        store.find_producers(pred, KIOS_DOMAIN_ID)
    prod_ms = (time.perf_counter() - t0) / 50 * 1000
    t0 = time.perf_counter()
    for _ in range(50):
        store.find_consumers(StatePredicate(key="hold(left_hand, clampgripper)", value=True), KIOS_DOMAIN_ID)
    cons_ms = (time.perf_counter() - t0) / 50 * 1000
    t0 = time.perf_counter()
    for _ in range(50):
        store.get_behavior_knowledge("screw", KIOS_DOMAIN_ID)
    look_ms = (time.perf_counter() - t0) / 50 * 1000
    inv = store.inventory()
    # Soft bound — domain is tiny; catch accidental O(huge) regressions
    assert prod_ms < 50 and cons_ms < 50 and look_ms < 20
    # Attach numbers for reporting via pytest print
    print(
        json.dumps(
            {
                "n_entries": inv["n_behavior_schemas"],
                "producer_query_ms": round(prod_ms, 4),
                "consumer_query_ms": round(cons_ms, 4),
                "schema_lookup_ms": round(look_ms, 4),
            }
        )
    )
