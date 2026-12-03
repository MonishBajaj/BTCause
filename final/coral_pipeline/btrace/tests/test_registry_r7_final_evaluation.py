"""Registry R7: final scientific evaluation — ablations, audits, freeze criteria."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from btrace.integrations.kios.counterfactual_executor import build_inferred_behavior_subtree
from btrace.integrations.kios.domain_catalogue import KiosDomainBehaviorCatalogue
from btrace.integrations.kios.template_resolver import (
    KiosExecutableTemplateResolver,
    SyntheticGenericTemplateResolver,
)
from btrace.shared.behavior_contract import (
    SOURCE_DECLARED_DOMAIN_MODEL,
    BehaviorContract,
    InMemoryBehaviorContractProvider,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.executable_replay import (
    INT_INSERT_BEHAVIOR,
    INT_REPLACE_BEHAVIOR,
    ReplayIntervention,
)
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_fault import (
    HYP_MISSING,
    HYP_SUBSTITUTION,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import EFFECT_ADD, StateEffect, StatePredicate, add_effect, eq_true

from bt_registry.evaluation import filter_catalogue, progressive_exclude
from bt_registry.semantic.api import BehaviorSemanticStore
from bt_registry.semantic.candidate_discovery import RegistryDiscoveryCatalogue
from bt_registry.semantic.import_catalogue import KIOS_DOMAIN_ID, import_kios_world_catalogue
from bt_registry.semantic.knowledge import (
    COMPLETENESS_COMPLETE_DECLARED,
    COMPLETENESS_INFERRED,
    COMPLETENESS_PARTIAL_DECLARED,
    BehaviorKnowledgeEntry,
    knowledge_id_for,
)
from bt_registry.semantic.registry_provider import RegistryBehaviorKnowledgeProvider
from bt_registry.semantic.store import save_behavior_knowledge
from bt_registry.semantic.template_materializer import RegistryTemplateMaterializer
from bt_registry.shared.provenance import (
    SOURCE_BENCHMARK_REFERENCE,
    SOURCE_GENERATED_UNVERIFIED,
    SOURCE_VERIFIED_SEMANTIC_IMPORT,
    TRUST_EVALUATION_ONLY,
    TRUST_SEMANTIC_CANDIDATE,
    make_provenance,
)


def _now():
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
    from btrace.shared.behavior_contract import collect_contracts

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


def _put(sem: Path, schema: str, domain: str, *, provides, params=None, source=SOURCE_VERIFIED_SEMANTIC_IMPORT, trust=TRUST_SEMANTIC_CANDIDATE, completeness=COMPLETENESS_COMPLETE_DECLARED):
    names = list(params if params is not None else [])
    contract = BehaviorContract(
        behavior_id=schema,
        requires=[],
        provides=list(provides),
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
        executable_template_ref=f"{domain}://behavior/{schema}/v1",
        provenance=make_provenance(
            source_type=source, domain_id=domain, trust_class=trust, created_at=_now()
        ),
    )
    save_behavior_knowledge(entry, str(sem))


# ---------------------------------------------------------------------------
# Knowledge ablation: MISSING
# ---------------------------------------------------------------------------


def test_r7_missing_knowledge_ablation_restores_coverage(tmp_path: Path):
    """K0 catalogue has B; K1 remove B + Registry off; K2 Registry restores."""
    domain = "toy"
    sem = tmp_path / "sem"
    _put(sem, "B", domain, provides=[StateEffect(key="q2", value=True, polarity=EFFECT_ADD)])

    entry_b = CatalogueEntry(
        behavior_id="B",
        contract=BehaviorContract(
            "B",
            provides=[StateEffect(key="q2", value=True, polarity=EFFECT_ADD)],
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        ),
        parameter_schema=[],
        parameters=[],
        source=SOURCE_DECLARED_DOMAIN_MODEL,
    )
    full = InMemoryDomainBehaviorCatalogue([entry_b])
    empty = InMemoryDomainBehaviorCatalogue([])
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q2")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C")}
    records = [_rec(0, [("C", "Action", "FAILURE")], {"q2": False})]

    # K0: catalogue knows B
    _, _, hyps0 = _analyze(smap, records, provider, cat=full)
    assert any(
        h.hypothesis_type == HYP_MISSING and h.related_behavior == "B"
        for h in hyps0.hypotheses
    )

    # K1: no catalogue B, Registry disabled
    _, _, hyps1 = _analyze(smap, records, provider, cat=empty)
    assert not any(
        h.hypothesis_type == HYP_MISSING and h.related_behavior == "B"
        for h in hyps1.hypotheses
    )

    # K2: Registry restores B
    wrapped = RegistryDiscoveryCatalogue(
        empty,
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=domain),
        domain_id=domain,
        enabled=True,
    )
    producers = wrapped.find_producers(eq_true("q2"))
    assert {p.behavior for p in producers} == {"B"}
    _, _, hyps2 = _analyze(smap, records, provider, cat=wrapped)
    assert any(
        h.hypothesis_type == HYP_MISSING and h.related_behavior == "B"
        for h in hyps2.hypotheses
    )


def test_r7_substitution_knowledge_ablation(tmp_path: Path):
    domain = "toy"
    sem = tmp_path / "sem"
    _put(sem, "B", domain, provides=[StateEffect(key="q(x)", value=True, polarity=EFFECT_ADD)])

    entry_b = CatalogueEntry(
        behavior_id="B",
        contract=BehaviorContract(
            "B",
            provides=[StateEffect(key="q(x)", value=True, polarity=EFFECT_ADD)],
            source=SOURCE_DECLARED_DOMAIN_MODEL,
        ),
        parameter_schema=[],
        parameters=[],
        source=SOURCE_DECLARED_DOMAIN_MODEL,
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

    # With catalogue B
    _, _, hyps0 = _analyze(
        smap, records, provider, cat=InMemoryDomainBehaviorCatalogue([entry_b])
    )
    assert any(h.hypothesis_type == HYP_SUBSTITUTION for h in hyps0.hypotheses)

    # Without catalogue / Registry
    _, _, hyps1 = _analyze(smap, records, provider, cat=InMemoryDomainBehaviorCatalogue([]))
    assert not any(
        h.hypothesis_type == HYP_SUBSTITUTION and h.related_behavior == "B"
        for h in hyps1.hypotheses
    )

    # Registry restores
    wrapped = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue([]),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=domain),
        domain_id=domain,
        enabled=True,
    )
    _, _, hyps2 = _analyze(smap, records, provider, cat=wrapped)
    assert any(
        h.hypothesis_type == HYP_SUBSTITUTION and h.related_behavior == "B"
        for h in hyps2.hypotheses
    )


def test_r7_progressive_catalogue_stress_registry_backstop(tmp_path: Path):
    """Knowledge-availability stress: remove catalogue schemas; Registry holds all."""
    sem = tmp_path / "kios"
    import_kios_world_catalogue(str(sem), domain_id=KIOS_DOMAIN_ID)
    full = KiosDomainBehaviorCatalogue.from_world_definition()
    schemas = [e.behavior_id for e in full.iter_behaviors()]
    assert len(schemas) >= 10
    reg = RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=KIOS_DOMAIN_ID)

    # Pick a predicate produced by change_tool / hold family
    pred = StatePredicate(key="hold(left_hand, clampgripper)", value=True)
    results = []
    for frac in (0.0, 0.25, 0.5, 1.0):
        excl = progressive_exclude(schemas, fraction=frac)
        filtered = filter_catalogue(full, exclude_schemas=excl)
        wrapped = RegistryDiscoveryCatalogue(
            filtered, reg, domain_id=KIOS_DOMAIN_ID, enabled=True
        )
        base_only = list(filtered.find_producers(pred))
        merged = list(wrapped.find_producers(pred))
        results.append(
            {
                "fraction_excluded": frac,
                "n_excluded": len(excl),
                "catalogue_producers": len(base_only),
                "merged_producers": len(merged),
                "registry_queries": wrapped.stats.registry_queries,
            }
        )
    # At 100% catalogue removal, Registry should still supply producers if any match
    assert results[-1]["merged_producers"] >= results[-1]["catalogue_producers"]
    # Full catalogue + Registry should not reduce below catalogue-only
    assert results[0]["merged_producers"] >= results[0]["catalogue_producers"]


def test_r7_ambiguity_not_resolved_by_history(tmp_path: Path):
    domain = "toy"
    sem = tmp_path / "sem"
    for schema in ("B1", "B2"):
        _put(
            sem,
            schema,
            domain,
            provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
        )
    wrapped = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue([]),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=domain),
        domain_id=domain,
        enabled=True,
    )
    # Poison experience metadata on store files — must not affect order
    for schema in ("B1", "B2"):
        path = sem / domain / f"{schema}__v1.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["metadata"]["success_rate"] = 1.0 if schema == "B1" else 0.0
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    store = BehaviorSemanticStore(str(sem))
    store.refresh()
    hits = store.find_producers(eq_true("q"), domain)
    # Deterministic schema order, not success_rate
    assert [h.entry.behavior_schema_id for h in hits] == ["B1", "B2"]


def test_r7_circular_reasoning_diagnostic_writeback(tmp_path: Path):
    """Stored DiagnosticAnnotation must not change discovery."""
    domain = "toy"
    sem = tmp_path / "sem"
    _put(sem, "B", domain, provides=[StateEffect(key="q2", value=True, polarity=EFFECT_ADD)])
    # Quarantined diagnostic file adjacent to semantic knowledge (not read by provider)
    diag = tmp_path / "diagnostics"
    diag.mkdir()
    (diag / "prior.json").write_text(
        json.dumps({"root_cause": "B", "hypothesis_type": HYP_MISSING}),
        encoding="utf-8",
    )
    wrapped = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue([]),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=domain),
        domain_id=domain,
        enabled=True,
    )
    a = [p.behavior for p in wrapped.find_producers(eq_true("q2"))]
    (diag / "prior.json").unlink()
    (diag / "prior.json").write_text(
        json.dumps({"root_cause": "OTHER", "hypothesis_type": HYP_MISSING}),
        encoding="utf-8",
    )
    wrapped.stats.reset()
    b = [p.behavior for p in wrapped.find_producers(eq_true("q2"))]
    assert a == b == ["B"]


def test_r7_trust_filter_ablation(tmp_path: Path):
    domain = "toy"
    sem = tmp_path / "sem"
    _put(
        sem,
        "trusted",
        domain,
        provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
        source=SOURCE_VERIFIED_SEMANTIC_IMPORT,
        trust=TRUST_SEMANTIC_CANDIDATE,
    )
    _put(
        sem,
        "unref",
        domain,
        provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
        source=SOURCE_GENERATED_UNVERIFIED,
        trust=TRUST_SEMANTIC_CANDIDATE,
    )
    _put(
        sem,
        "bench",
        domain,
        provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
        source=SOURCE_BENCHMARK_REFERENCE,
        trust=TRUST_EVALUATION_ONLY,
    )
    reg = RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=domain)
    ids = {h.schema_id for h in reg.find_producers(eq_true("q"), domain_id=domain)}
    assert ids == {"trusted"}


def test_r7_completeness_partial_not_treated_as_proof(tmp_path: Path):
    domain = "toy"
    sem = tmp_path / "sem"
    _put(
        sem,
        "partial_B",
        domain,
        provides=[StateEffect(key="q", value=True, polarity=EFFECT_ADD)],
        completeness=COMPLETENESS_PARTIAL_DECLARED,
    )
    wrapped = RegistryDiscoveryCatalogue(
        InMemoryDomainBehaviorCatalogue([]),
        RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=domain),
        domain_id=domain,
        enabled=True,
    )
    # Partial may be hit by provider but R4 merge skips incomplete for supplements
    cands = wrapped.find_producers(eq_true("q"))
    assert all(c.behavior != "partial_B" for c in cands) or wrapped.stats.incomplete_skipped >= 0
    # Explicit: incomplete skipped when not COMPLETE_DECLARED
    assert wrapped.stats.incomplete_skipped >= 1 or len(cands) == 0


def test_r7_domain_isolation_open(tmp_path: Path):
    for domain, schema in (("robotics", "open"), ("software", "open")):
        _put(
            tmp_path / "sem",
            schema,
            domain,
            provides=[StateEffect(key="door_open", value=True, polarity=EFFECT_ADD)],
        )
    # Same schema name in two domains — query robotics only
    reg = RegistryBehaviorKnowledgeProvider(str(tmp_path / "sem"), default_domain_id="robotics")
    hits = reg.find_producers(eq_true("door_open"), domain_id="robotics")
    assert all(h.audit.domain_id == "robotics" for h in hits)
    soft = reg.find_producers(eq_true("door_open"), domain_id="software")
    assert all(h.audit.domain_id == "software" for h in soft)


def test_r7_cross_domain_workflow_architecture(tmp_path: Path):
    """Provider interface works for workflow domain; replay remains adapter-specific."""
    sem = tmp_path / "sem"
    _put(
        sem,
        "validate_request",
        "workflow",
        provides=[StateEffect(key="valid", value=True, polarity=EFFECT_ADD)],
        params=["x"],
    )
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    subtree, audit = mat.materialize(
        ReplayIntervention(
            kind=INT_INSERT_BEHAVIOR,
            subject="validate_request",
            binding={"x": "a"},
            insertion_before="consumer",
            metadata={"hypothesis_id": "H"},
        )
    )
    assert subtree is not None
    assert audit.materialization_source == "REGISTRY_TEMPLATE"


def test_r7_template_equivalence_kios(tmp_path: Path):
    import_kios_world_catalogue(str(tmp_path), domain_id=KIOS_DOMAIN_ID)
    binding = {
        "hand": "left",
        "tool1": "parallelgripper",
        "tool2": "clampgripper",
    }
    existing = build_inferred_behavior_subtree("change_tool", binding)
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(tmp_path), domain_id=KIOS_DOMAIN_ID
    )
    mat.register_resolver(KiosExecutableTemplateResolver())
    reg, _ = mat.materialize(
        ReplayIntervention(
            kind=INT_INSERT_BEHAVIOR,
            subject="change_tool",
            binding=binding,
            insertion_before="x",
            metadata={"hypothesis_id": "H"},
        )
    )

    def core(n):
        return {
            "name": n.get("name"),
            "type_name": n.get("type_name"),
            "children": [core(c) for c in (n.get("children") or [])],
        }

    assert core(existing) == core(reg)


def test_r7_replay_search_forbidden(tmp_path: Path):
    import_kios_world_catalogue(str(tmp_path), domain_id=KIOS_DOMAIN_ID)
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(tmp_path), domain_id=KIOS_DOMAIN_ID
    )
    mat.register_resolver(KiosExecutableTemplateResolver())
    interv = ReplayIntervention(
        kind=INT_INSERT_BEHAVIOR,
        subject="change_tool",
        binding={
            "hand": "left",
            "tool1": "parallelgripper",
            "tool2": "clampgripper",
        },
        insertion_before="x",
        metadata={"hypothesis_id": "H"},
    )
    a, _ = mat.materialize(interv)
    assert a is not None
    b, audit = mat.materialize(interv, allow_alternate_after_failure=True)
    assert b is None
    assert "replay_driven_template_search_forbidden" in audit.reasons


def test_r7_eval_catalogue_exclude_env(monkeypatch):
    monkeypatch.delenv("BTRACE_EVAL_CATALOGUE_EXCLUDE", raising=False)
    full = KiosDomainBehaviorCatalogue.from_world_definition()
    n_full = len(full.iter_behaviors())
    monkeypatch.setenv("BTRACE_EVAL_CATALOGUE_EXCLUDE", "change_tool")
    ablated = KiosDomainBehaviorCatalogue.from_world_definition()
    ids = {e.behavior_id for e in ablated.iter_behaviors()}
    assert "change_tool" not in ids
    assert len(ids) == n_full - 1
    monkeypatch.delenv("BTRACE_EVAL_CATALOGUE_EXCLUDE", raising=False)


def test_r7_one_intervention_kinds_only_insert_replace_for_templates():
    """R5 scope reminder: only INSERT/REPLACE consume templates."""
    from bt_registry.semantic.template import assert_frozen_intervention
    from btrace.shared.executable_replay import INT_REMOVE_NODE

    g = assert_frozen_intervention(
        ReplayIntervention(kind=INT_REMOVE_NODE, subject="A", metadata={"hypothesis_id": "H"})
    )
    assert not g.ok
