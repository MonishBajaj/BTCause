"""Registry R5: post-freeze executable template materialization."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

import pytest

from btrace.integrations.kios.counterfactual_executor import (
    build_inferred_behavior_subtree,
)
from btrace.integrations.kios.template_resolver import (
    KiosExecutableTemplateResolver,
    SyntheticGenericTemplateResolver,
)
from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.executable_replay import (
    INT_ENSURE_STATE_BEFORE_BEHAVIOR,
    INT_INSERT_BEHAVIOR,
    INT_REBIND_PARAMETER,
    INT_REMOVE_EFFECT_FAULT,
    INT_REMOVE_EXECUTION_FAULT,
    INT_REMOVE_NODE,
    INT_REPLACE_BEHAVIOR,
    INT_STATE_INIT_REPAIR,
    ReplayIntervention,
)
from btrace.shared.state_model import StatePredicate

from bt_registry.semantic.import_catalogue import KIOS_DOMAIN_ID, import_kios_world_catalogue
from bt_registry.semantic.knowledge import (
    COMPLETENESS_COMPLETE_DECLARED,
    BehaviorKnowledgeEntry,
    knowledge_id_for,
)
from bt_registry.semantic.store import save_behavior_knowledge
from bt_registry.semantic.template import (
    MATERIALIZER_EXISTING,
    MATERIALIZER_REGISTRY,
    STATUS_GATE_FAILED,
    STATUS_INVALID,
    STATUS_OK,
    STATUS_UNAVAILABLE,
    assert_frozen_intervention,
    compute_footprint,
    get_template_materializer_mode,
    parse_template_ref,
    reset_template_query_stats,
    template_query_stats,
    validate_no_hidden_repair,
)
from bt_registry.semantic.template_materializer import (
    RegistryTemplateMaterializer,
    try_registry_materialize,
)
from bt_registry.shared.provenance import (
    SOURCE_BENCHMARK_REFERENCE,
    SOURCE_DECLARED_DOMAIN_MODEL,
    SOURCE_DIAGNOSTIC_HISTORY,
    SOURCE_GENERATED_UNVERIFIED,
    SOURCE_VERIFIED_SEMANTIC_IMPORT,
    TRUST_EVALUATION_ONLY,
    TRUST_SEMANTIC_CANDIDATE,
    make_provenance,
)


def _contract(schema: str, params: dict) -> dict:
    return BehaviorContract(
        behavior_id=schema,
        requires=[StatePredicate(key="ready", value=True)],
        provides=[],
        parameters={k: f"?{k}" for k in params},
        source=SOURCE_DECLARED_DOMAIN_MODEL,
    ).to_dict()


def _entry(
    schema: str,
    domain: str,
    *,
    version: int = 1,
    source: str = SOURCE_VERIFIED_SEMANTIC_IMPORT,
    trust: str = TRUST_SEMANTIC_CANDIDATE,
    template_ref: str | None = None,
    params: list | None = None,
) -> BehaviorKnowledgeEntry:
    param_names = params or ["x", "y"]
    ref = template_ref if template_ref is not None else f"{domain}://behavior/{schema}/v{version}"
    return BehaviorKnowledgeEntry(
        knowledge_id=knowledge_id_for(domain, schema, version),
        behavior_schema_id=schema,
        domain_id=domain,
        version=version,
        contract_payload=_contract(schema, {n: n for n in param_names}),
        parameter_schema=list(param_names),
        parameters=[{"name": n, "role": n, "type": None, "metadata": {}} for n in param_names],
        completeness=COMPLETENESS_COMPLETE_DECLARED,
        signature=f"{schema}({', '.join('?' + n for n in param_names)})",
        executable_template_ref=ref,
        provenance=make_provenance(
            source_type=source,
            domain_id=domain,
            trust_class=trust,
            source_id=f"test:{schema}",
        ),
    )


def _insert(schema: str = "validate_request", **kw) -> ReplayIntervention:
    binding = kw.pop("binding", {"x": "a", "y": "b"})
    return ReplayIntervention(
        kind=INT_INSERT_BEHAVIOR,
        subject=schema,
        binding=binding,
        insertion_before=kw.pop("insertion_before", "consumer:node"),
        metadata={"hypothesis_id": kw.pop("hypothesis_id", "H_insert")},
        **kw,
    )


def _replace(a: str = "place", b: str = "screw", **kw) -> ReplayIntervention:
    binding = kw.pop("binding", {"hand": "left", "tool": "t", "part1": "p1", "part2": "p2"})
    return ReplayIntervention(
        kind=INT_REPLACE_BEHAVIOR,
        subject=a,
        replacement_behavior=b,
        binding=binding,
        metadata={"hypothesis_id": kw.pop("hypothesis_id", "H_replace")},
        **kw,
    )


@pytest.fixture()
def sem_dir(tmp_path: Path) -> Path:
    return tmp_path / "semantic"


@pytest.fixture(autouse=True)
def _reset_stats_and_mode(monkeypatch):
    reset_template_query_stats()
    monkeypatch.delenv("BTRACE_TEMPLATE_MATERIALIZER", raising=False)
    monkeypatch.delenv("BTRACE_REGISTRY_SEMANTIC_DIR", raising=False)
    yield
    reset_template_query_stats()


# ---------------------------------------------------------------------------
# Template ref / gate / footprint
# ---------------------------------------------------------------------------


def test_parse_template_ref_allowlist():
    ok = parse_template_ref("kios_lab://behavior/screw/v1")
    assert ok is not None
    assert ok.schema_id == "screw" and ok.version == 1
    assert parse_template_ref("file:///etc/passwd") is None
    assert parse_template_ref("evil://behavior/screw/v1") is None
    assert parse_template_ref("kios_lab://tree/full/v1") is None


def test_frozen_gate_insert_and_replace():
    g = assert_frozen_intervention(_insert())
    assert g.ok and g.behavior_schema == "validate_request"
    bad = assert_frozen_intervention(
        ReplayIntervention(kind=INT_INSERT_BEHAVIOR, subject="B", binding={"x": 1})
    )
    assert not bad.ok and "missing_hypothesis_id" in bad.reasons
    g2 = assert_frozen_intervention(_replace())
    assert g2.ok and g2.existing_behavior == "place" and g2.behavior_schema == "screw"


def test_default_materializer_is_existing(monkeypatch):
    assert get_template_materializer_mode() == MATERIALIZER_EXISTING
    monkeypatch.setenv("BTRACE_TEMPLATE_MATERIALIZER", "REGISTRY_TEMPLATE")
    assert get_template_materializer_mode() == MATERIALIZER_REGISTRY


def test_hidden_repair_footprint_rejects_extra_action():
    tree = {
        "type_name": "sequence",
        "name": "sequence: B",
        "children": [
            {"type_name": "action", "name": "action: B(x)"},
            {"type_name": "action", "name": "action: repair_q()"},
        ],
    }
    fp = compute_footprint(tree, "B")
    errs = validate_no_hidden_repair(fp, "B")
    assert any("hidden_repair_action:repair_q" in e for e in errs)


# ---------------------------------------------------------------------------
# Generic positive / negative materialization
# ---------------------------------------------------------------------------


def test_generic_insert_positive_after_freeze(sem_dir: Path, monkeypatch):
    save_behavior_knowledge(_entry("validate_request", "workflow"), str(sem_dir))
    monkeypatch.setenv("BTRACE_REGISTRY_SEMANTIC_DIR", str(sem_dir))
    monkeypatch.setenv("BTRACE_REGISTRY_DOMAIN_ID", "workflow")
    reset_template_query_stats()
    assert template_query_stats().lookups == 0

    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    # Pre-hypothesis: no lookups yet
    assert template_query_stats().lookups == 0
    subtree, audit = mat.materialize(_insert("validate_request"))
    assert subtree is not None
    assert audit.status == STATUS_OK
    assert audit.materialization_source == "REGISTRY_TEMPLATE"
    assert audit.template_ref == "workflow://behavior/validate_request/v1"
    assert template_query_stats().lookups == 1
    assert template_query_stats().after_freeze == 1
    assert template_query_stats().before_freeze_attempts == 0
    assert "action: validate_request" in json.dumps(subtree)


def test_generic_replace_positive(sem_dir: Path):
    save_behavior_knowledge(
        _entry("validate_request", "workflow", params=["x", "y"]), str(sem_dir)
    )
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    interv = ReplayIntervention(
        kind=INT_REPLACE_BEHAVIOR,
        subject="old_step",
        replacement_behavior="validate_request",
        binding={"x": "1", "y": "2"},
        metadata={"hypothesis_id": "H_r"},
    )
    subtree, audit = mat.materialize(interv)
    assert subtree is not None
    assert audit.status == STATUS_OK
    assert audit.behavior_schema == "validate_request"


def test_wrong_schema_template_rejected(sem_dir: Path):
    # Entry for B but template_ref points at C
    save_behavior_knowledge(
        _entry(
            "validate_request",
            "workflow",
            template_ref="workflow://behavior/other_schema/v1",
        ),
        str(sem_dir),
    )
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    subtree, audit = mat.materialize(_insert("validate_request"))
    assert subtree is None
    assert audit.status == STATUS_INVALID
    assert any("wrong_schema" in r for r in audit.reasons)


def test_wrong_domain_template_rejected(sem_dir: Path):
    save_behavior_knowledge(
        _entry(
            "validate_request",
            "workflow",
            template_ref="kios_lab://behavior/validate_request/v1",
        ),
        str(sem_dir),
    )
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={
            "workflow": SyntheticGenericTemplateResolver(),
            "kios_lab": KiosExecutableTemplateResolver(),
        },
    )
    subtree, audit = mat.materialize(_insert("validate_request"))
    assert subtree is None
    assert any("wrong_domain" in r for r in audit.reasons)


def test_missing_binding_rejected(sem_dir: Path):
    save_behavior_knowledge(
        _entry("validate_request", "workflow", params=["x", "y", "z"]), str(sem_dir)
    )
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    subtree, audit = mat.materialize(
        _insert("validate_request", binding={"x": "a", "y": "b"})  # missing z
    )
    assert subtree is None
    assert any("missing_binding_key:z" in r for r in audit.reasons)


def test_extra_free_variable_rejected(sem_dir: Path):
    save_behavior_knowledge(_entry("validate_request", "workflow"), str(sem_dir))
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    subtree, audit = mat.materialize(
        _insert(
            "validate_request",
            binding={"x": "a", "y": "b", "__inject_free_vars__": ["w"]},
        )
    )
    assert subtree is None
    assert any("extra_free_variable:w" in r for r in audit.reasons)


def test_hidden_repair_template_rejected(sem_dir: Path):
    save_behavior_knowledge(_entry("validate_request", "workflow"), str(sem_dir))
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    subtree, audit = mat.materialize(
        _insert(
            "validate_request",
            binding={
                "x": "a",
                "y": "b",
                "__extra_actions__": ["repair_q", "repair_r"],
            },
        )
    )
    assert subtree is None
    assert any("hidden_repair" in r for r in audit.reasons)


@pytest.mark.parametrize(
    "source,trust",
    [
        (SOURCE_BENCHMARK_REFERENCE, TRUST_EVALUATION_ONLY),
        (SOURCE_GENERATED_UNVERIFIED, TRUST_SEMANTIC_CANDIDATE),
        (SOURCE_DIAGNOSTIC_HISTORY, TRUST_SEMANTIC_CANDIDATE),
    ],
)
def test_untrusted_and_reference_templates_rejected(sem_dir: Path, source, trust):
    save_behavior_knowledge(
        _entry("validate_request", "workflow", source=source, trust=trust),
        str(sem_dir),
    )
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    subtree, audit = mat.materialize(_insert("validate_request"))
    assert subtree is None
    assert audit.status == STATUS_INVALID


def test_root_cause_poison_does_not_change_lookup(sem_dir: Path):
    save_behavior_knowledge(_entry("validate_request", "workflow"), str(sem_dir))
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    clean = _insert("validate_request")
    poisoned = _insert("validate_request")
    poisoned.metadata["root_cause"] = "use validate_request"
    poisoned.metadata["diagnostic_hint"] = "prefer T2"
    a1 = mat.materialize(clean)[1]
    a2 = mat.materialize(poisoned)[1]
    assert a1.template_ref == a2.template_ref
    assert a1.status == a2.status == STATUS_OK


def test_success_history_does_not_select_template(sem_dir: Path):
    # Only one trusted ref on the entry — success_rate must not be consulted.
    e = _entry("validate_request", "workflow")
    e.metadata["success_rate"] = 0.0
    e.metadata["alternate_templates"] = [
        {"ref": "workflow://behavior/validate_request/v2", "success_rate": 1.0}
    ]
    save_behavior_knowledge(e, str(sem_dir))
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    _, audit = mat.materialize(_insert("validate_request"))
    assert audit.template_ref == "workflow://behavior/validate_request/v1"
    assert audit.template_version == 1


def test_no_retrieval_after_replay_failure(sem_dir: Path):
    save_behavior_knowledge(_entry("validate_request", "workflow"), str(sem_dir))
    # Also store unused T2-like entry under different schema (must not be queried)
    save_behavior_knowledge(_entry("other_behavior", "workflow"), str(sem_dir))
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    reset_template_query_stats()
    subtree, audit = mat.materialize(_insert("validate_request"))
    assert subtree is not None
    # Simulate mission FAILURE — materializer must refuse alternate search
    again, audit2 = mat.materialize(
        _insert("validate_request"),
        allow_alternate_after_failure=True,
    )
    assert again is None
    assert "replay_driven_template_search_forbidden" in audit2.reasons
    assert template_query_stats().schemas.count("validate_request") == 1
    assert "other_behavior" not in template_query_stats().schemas


def test_gate_blocks_pre_freeze_lookup(sem_dir: Path):
    save_behavior_knowledge(_entry("validate_request", "workflow"), str(sem_dir))
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    reset_template_query_stats()
    incomplete = ReplayIntervention(
        kind=INT_INSERT_BEHAVIOR,
        subject="validate_request",
        binding={"x": "a", "y": "b"},
        insertion_before="c",
        # missing hypothesis_id
    )
    subtree, audit = mat.materialize(incomplete)
    assert subtree is None
    assert audit.status == STATUS_GATE_FAILED
    assert template_query_stats().before_freeze_attempts == 1
    assert template_query_stats().lookups == 0


def test_non_target_interventions_do_not_use_registry(monkeypatch, sem_dir: Path):
    monkeypatch.setenv("BTRACE_TEMPLATE_MATERIALIZER", "REGISTRY_TEMPLATE")
    monkeypatch.setenv("BTRACE_REGISTRY_SEMANTIC_DIR", str(sem_dir))
    for kind in (
        INT_REMOVE_EXECUTION_FAULT,
        INT_REMOVE_EFFECT_FAULT,
        INT_STATE_INIT_REPAIR,
        INT_REBIND_PARAMETER,
        INT_ENSURE_STATE_BEFORE_BEHAVIOR,
        INT_REMOVE_NODE,
    ):
        reset_template_query_stats()
        interv = ReplayIntervention(kind=kind, subject="A", binding={"p": 1})
        subtree, audit, used = try_registry_materialize(interv, mode=MATERIALIZER_REGISTRY)
        assert subtree is None
        assert template_query_stats().lookups == 0


def test_existing_mode_skips_registry(monkeypatch, sem_dir: Path):
    save_behavior_knowledge(_entry("validate_request", "workflow"), str(sem_dir))
    monkeypatch.setenv("BTRACE_TEMPLATE_MATERIALIZER", "EXISTING")
    monkeypatch.setenv("BTRACE_REGISTRY_SEMANTIC_DIR", str(sem_dir))
    reset_template_query_stats()
    subtree, audit, used = try_registry_materialize(
        _insert(), mode=MATERIALIZER_EXISTING
    )
    assert subtree is None and audit is None and used == MATERIALIZER_EXISTING
    assert template_query_stats().lookups == 0


def test_cross_domain_synthetic_resolver(sem_dir: Path):
    save_behavior_knowledge(_entry("validate_request", "workflow"), str(sem_dir))
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver(["workflow"])},
    )
    subtree, audit = mat.materialize(_insert("validate_request"))
    assert subtree is not None
    assert audit.template_provider == "synthetic_generic_template_resolver"


def test_immutability_of_entry_and_subtree(sem_dir: Path):
    e = _entry("validate_request", "workflow")
    save_behavior_knowledge(e, str(sem_dir))
    before = json.dumps(e.to_dict(), sort_keys=True)
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir),
        domain_id="workflow",
        resolvers={"workflow": SyntheticGenericTemplateResolver()},
    )
    subtree, _ = mat.materialize(_insert("validate_request"))
    assert subtree is not None
    subtree["name"] = "MUTATED"
    # Reload entry from disk — unchanged
    from bt_registry.semantic.api import BehaviorSemanticStore

    loaded = BehaviorSemanticStore(str(sem_dir)).get_behavior_knowledge(
        "validate_request", "workflow"
    )
    assert json.dumps(loaded.to_dict(), sort_keys=True) == before


# ---------------------------------------------------------------------------
# KIOS equivalence: inferred vs Registry template
# ---------------------------------------------------------------------------


@pytest.fixture()
def kios_sem(tmp_path: Path) -> Path:
    d = tmp_path / "kios_sem"
    import_kios_world_catalogue(str(d), domain_id=KIOS_DOMAIN_ID)
    return d


def test_kios_template_refs_present(kios_sem: Path):
    from bt_registry.semantic.api import BehaviorSemanticStore

    store = BehaviorSemanticStore(str(kios_sem))
    inv = store.inventory()
    assert inv["n_with_template_ref"] >= 11
    for schema in ("change_tool", "screw", "place"):
        e = store.get_behavior_knowledge(schema, KIOS_DOMAIN_ID)
        assert e is not None
        assert e.executable_template_ref == f"kios_lab://behavior/{schema}/v1"


def test_kios_insert_template_equivalent_to_inferred(kios_sem: Path, monkeypatch):
    monkeypatch.setenv("BTRACE_REGISTRY_SEMANTIC_DIR", str(kios_sem))
    monkeypatch.setenv("BTRACE_REGISTRY_DOMAIN_ID", KIOS_DOMAIN_ID)
    binding = {
        "hand": "left",
        "tool1": "parallelgripper",
        "tool2": "clampgripper",
    }
    existing = build_inferred_behavior_subtree("change_tool", binding)
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(kios_sem),
        domain_id=KIOS_DOMAIN_ID,
    )
    mat.register_resolver(KiosExecutableTemplateResolver())
    interv = ReplayIntervention(
        kind=INT_INSERT_BEHAVIOR,
        subject="change_tool",
        binding=binding,
        insertion_before="action: something",
        metadata={"hypothesis_id": "H_ct"},
    )
    registry, audit = mat.materialize(interv)
    assert registry is not None and audit.status == STATUS_OK
    # Structural equivalence ignoring metadata provenance tags
    def strip_meta(n):
        out = {k: v for k, v in n.items() if k != "metadata"}
        if "children" in out:
            out["children"] = [strip_meta(c) for c in out["children"]]
        # Normalize summary text that mentions construction source
        if "summary" in out and "inferred" in str(out["summary"]):
            out["summary"] = out["summary"].split(" from ")[0]
        return out

    assert strip_meta(existing) == strip_meta(registry)


def test_kios_replace_template_equivalent_to_inferred(kios_sem: Path):
    binding = {
        "hand": "left",
        "tool": "parallelgripper",
        "part1": "lampbase",
        "part2": "lampbulb",
    }
    existing = build_inferred_behavior_subtree("screw", binding)
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(kios_sem),
        domain_id=KIOS_DOMAIN_ID,
    )
    mat.register_resolver(KiosExecutableTemplateResolver())
    registry, audit = mat.materialize(
        ReplayIntervention(
            kind=INT_REPLACE_BEHAVIOR,
            subject="place",
            replacement_behavior="screw",
            binding=binding,
            metadata={"hypothesis_id": "H_scr"},
        )
    )
    assert registry is not None

    def core(n):
        return {
            "name": n.get("name"),
            "type_name": n.get("type_name"),
            "children": [core(c) for c in (n.get("children") or [])],
        }

    assert core(existing) == core(registry)


def test_provenance_chain_fields(kios_sem: Path):
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(kios_sem),
        domain_id=KIOS_DOMAIN_ID,
    )
    mat.register_resolver(KiosExecutableTemplateResolver())
    _, audit = mat.materialize(
        ReplayIntervention(
            kind=INT_INSERT_BEHAVIOR,
            subject="change_tool",
            binding={
                "hand": "left",
                "tool1": "parallelgripper",
                "tool2": "clampgripper",
            },
            insertion_before="x",
            metadata={"hypothesis_id": "H_chain"},
        )
    )
    d = audit.to_dict()
    assert d["materialization_source"] == "REGISTRY_TEMPLATE"
    assert d["hypothesis_id"] == "H_chain"
    assert d["no_reference_tree"] is True
    assert d["no_template_search"] is True
    assert d["template_provenance"] == SOURCE_VERIFIED_SEMANTIC_IMPORT


def test_template_invalid_distinguished_from_ac2(kios_sem: Path):
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(kios_sem),
        domain_id=KIOS_DOMAIN_ID,
    )
    mat.register_resolver(KiosExecutableTemplateResolver())
    # Incomplete binding → TEMPLATE_INVALID, not causal contradiction
    _, audit = mat.materialize(
        ReplayIntervention(
            kind=INT_INSERT_BEHAVIOR,
            subject="change_tool",
            binding={"hand": "left"},  # missing tool1/tool2
            insertion_before="x",
            metadata={"hypothesis_id": "H_bad"},
        )
    )
    assert audit.status == STATUS_INVALID
    assert audit.status != "CONTRADICTS_SYMBOLIC_CAUSE"


def test_determinism_repeat(kios_sem: Path):
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(kios_sem),
        domain_id=KIOS_DOMAIN_ID,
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
        metadata={"hypothesis_id": "H_det"},
    )
    a = mat.materialize(interv)[0]
    b = mat.materialize(interv)[0]
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_r4_discovery_api_separate_from_r5_materializer():
    from bt_registry.semantic import candidate_discovery, template_materializer

    assert hasattr(candidate_discovery, "RegistryDiscoveryCatalogue")
    assert hasattr(template_materializer, "RegistryTemplateMaterializer")
    assert candidate_discovery.RegistryDiscoveryCatalogue is not template_materializer.RegistryTemplateMaterializer
