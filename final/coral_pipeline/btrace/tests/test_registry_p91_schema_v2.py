"""P9.1 — Registry schema v2 and representation-neutral artifact storage tests."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from bt_registry.matching.lifecycle import (
    filter_cards_for_retrieval,
    is_lifecycle_eligible_for_retrieval,
)
from bt_registry.matching.structural import find_best_match
from bt_registry.shared.migration import document_from_payload, migrate_legacy_card_dict
from bt_registry.shared.plan_schema import (
    LIFECYCLE_ACTIVE,
    LIFECYCLE_CANDIDATE,
    LIFECYCLE_FAILED,
    REPAIR_LINEAGE_CAUSAL_USAGE,
    REPRESENTATION_BTML,
    REPRESENTATION_KIOS_JSON,
    SOURCE_GENERATED,
    SOURCE_PLANNED,
)
from bt_registry.shared.provenance import (
    SCHEMA_VERSION_DOCUMENT_V1,
    SCHEMA_VERSION_DOCUMENT_V2,
    SOURCE_GENERATED_UNVERIFIED,
    TRUST_FORBIDDEN_CAUSAL,
    make_provenance,
)
from bt_registry.shared.records import (
    PlanRecord,
    RegistryDocument,
    RepairLineageRecord,
    repair_lineage_provenance,
)
from bt_registry.shared.validation import RegistryValidationError, validate_document, validate_representation_path
from bt_registry.store.api import register_plan
from bt_registry.store.registry_store import load_all_cards, save_document
from bt_registry.store.tree_storage import (
    artifact_metadata,
    load_kios_json_artifact,
    save_kios_json_to_library,
    save_tree_to_library,
    stable_artifact_hash,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _plan(
    plan_id: str,
    *,
    domain: str = "vh_symbolic",
    preds: set[str] | None = None,
    path: str = "/tmp/x.btml",
    representation: str = REPRESENTATION_BTML,
    lifecycle: str = LIFECYCLE_ACTIVE,
    source: str = SOURCE_PLANNED,
    parent: str | None = None,
) -> PlanRecord:
    now = _now()
    return PlanRecord(
        plan_id=plan_id,
        domain_id=domain,
        btml_path=path if representation == REPRESENTATION_BTML else "",
        artifact_path=path,
        goal_predicates=preds or {"IsOn(book,desk)"},
        node_signature={"Walk(x)"},
        nl_description="test",
        key_objects=["book", "desk"],
        provenance=make_provenance(
            source_type=SOURCE_GENERATED_UNVERIFIED,
            domain_id=domain,
            created_at=now,
        ),
        created_at=now,
        updated_at=now,
        representation_type=representation,
        lifecycle_state=lifecycle,
        source_kind=source,
        parent_plan_id=parent,
    )


SYNTHETIC_KIOS_TREE = {
    "name": "selector: change_tool(left_hand, defaultgripper, clampgripper)",
    "summary": "synthetic fixture",
    "children": [
        {
            "name": "target: hold(left_hand, clampgripper)",
            "summary": "goal",
        },
        {
            "name": "sequence: change_tool(left_hand, defaultgripper, clampgripper)",
            "summary": "seq",
            "children": [
                {
                    "name": "action: change_tool(left_hand, defaultgripper, clampgripper)",
                    "summary": "act",
                }
            ],
        },
    ],
}


def test_legacy_plan_record_loads_from_btml_path_only() -> None:
    now = _now()
    payload = {
        "plan_id": "legacy1",
        "domain_id": "vh_symbolic",
        "btml_path": "/trees/abc.btml",
        "goal_predicates": ["IsOn(book,desk)"],
        "node_signature": ["Walk(x)"],
        "nl_description": "legacy",
        "key_objects": ["book"],
        "provenance": make_provenance(
            source_type=SOURCE_GENERATED_UNVERIFIED,
            domain_id="vh_symbolic",
            created_at=now,
        ).to_dict(),
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "metadata": {},
    }
    plan = PlanRecord.from_dict(payload)
    assert plan.representation_type == REPRESENTATION_BTML
    assert plan.resolved_artifact_path() == "/trees/abc.btml"
    assert plan.lifecycle_state == LIFECYCLE_ACTIVE
    assert plan.source_kind == SOURCE_PLANNED
    assert plan.parent_plan_id is None


def test_btml_v2_round_trip(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    plan = _plan("v2btml", path=str(tmp_path / "t.btml"))
    doc = RegistryDocument(schema_version=SCHEMA_VERSION_DOCUMENT_V2, plan=plan)
    save_document(doc, str(cards))
    loaded = document_from_payload(json.loads((cards / "v2btml.json").read_text()))
    assert loaded.schema_version == SCHEMA_VERSION_DOCUMENT_V2
    assert loaded.plan.representation_type == REPRESENTATION_BTML
    assert loaded.plan.artifact_path.endswith(".btml")
    assert "btml_path" in loaded.plan.to_dict()


def test_kios_json_v2_round_trip(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    plan = _plan(
        "kios1",
        domain="kios_lab",
        path=str(tmp_path / "kios.json"),
        representation=REPRESENTATION_KIOS_JSON,
        lifecycle=LIFECYCLE_CANDIDATE,
        source=SOURCE_GENERATED,
    )
    doc = RegistryDocument(schema_version=SCHEMA_VERSION_DOCUMENT_V2, plan=plan)
    save_document(doc, str(cards))
    loaded = document_from_payload(json.loads((cards / "kios1.json").read_text()))
    assert loaded.plan.representation_type == REPRESENTATION_KIOS_JSON
    assert loaded.plan.lifecycle_state == LIFECYCLE_CANDIDATE
    assert loaded.plan.source_kind == SOURCE_GENERATED


def test_enums_serialize_deterministically() -> None:
    plan = _plan("e1", representation=REPRESENTATION_KIOS_JSON, path="/x.json")
    assert plan.to_dict() == plan.to_dict()


def test_parent_plan_id_optional() -> None:
    plan = _plan("p", parent="parent0")
    assert PlanRecord.from_dict(plan.to_dict()).parent_plan_id == "parent0"


def test_legacy_btcard_migration_defaults() -> None:
    now = _now()
    legacy = {
        "bt_id": "old1",
        "domain_id": "vh_symbolic",
        "btml_path": "/tmp/old.btml",
        "goal_predicates": ["G(a)"],
        "node_signature": ["N1"],
        "nl_description": "n",
        "execution_history": [],
        "success_rate": 0.0,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    doc = migrate_legacy_card_dict(legacy)
    assert doc.plan.representation_type == REPRESENTATION_BTML
    assert doc.plan.resolved_artifact_path() == "/tmp/old.btml"
    assert doc.schema_version == SCHEMA_VERSION_DOCUMENT_V1


def test_v1_document_still_loads() -> None:
    now = _now()
    v1 = {
        "schema_version": SCHEMA_VERSION_DOCUMENT_V1,
        "plan": {
            "plan_id": "v1p",
            "domain_id": "vh_symbolic",
            "btml_path": "/a.btml",
            "goal_predicates": ["G"],
            "node_signature": ["N"],
            "nl_description": "",
            "key_objects": None,
            "provenance": make_provenance(
                source_type=SOURCE_GENERATED_UNVERIFIED,
                domain_id="vh_symbolic",
                created_at=now,
            ).to_dict(),
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "metadata": {},
        },
        "experiences": [],
        "diagnostics": [],
    }
    doc = document_from_payload(v1)
    assert doc.plan.representation_type == REPRESENTATION_BTML


def test_kios_json_in_registry_does_not_crash_vh_loading(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    register_plan(_plan("vh1", preds={"IsOn(a,b)"}), str(cards))
    register_plan(
        _plan(
            "kios_x",
            domain="kios_lab",
            preds={"hold(left_hand,clampgripper)"},
            path=str(tmp_path / "k.json"),
            representation=REPRESENTATION_KIOS_JSON,
        ),
        str(cards),
    )
    loaded = load_all_cards(str(cards))
    assert len(loaded) == 2
    hit = find_best_match({"IsOn(a,b)"}, loaded, threshold=0.6, request_domain_id="vh_symbolic")
    assert hit is not None
    assert hit.bt_id == "vh1"


def test_btml_register_plan_still_works(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    plan = _plan("vhreg", path=str(tmp_path / "t.btml"))
    register_plan(plan, str(cards))
    loaded = load_all_cards(str(cards))
    assert len(loaded) == 1
    assert loaded[0].btml_path.endswith(".btml")


def test_synthetic_kios_json_store_load(tmp_path: Path) -> None:
    trees = tmp_path / "trees"
    _aid, path = save_kios_json_to_library(SYNTHETIC_KIOS_TREE, str(trees))
    assert path.endswith(".json")
    loaded = load_kios_json_artifact(path)
    assert loaded["name"] == SYNTHETIC_KIOS_TREE["name"]
    meta = artifact_metadata(path)
    assert meta["representation_type"] == REPRESENTATION_KIOS_JSON
    assert meta["content_hash"] == stable_artifact_hash(
        representation_type=REPRESENTATION_KIOS_JSON, tree=SYNTHETIC_KIOS_TREE
    )


def test_artifact_hash_stable() -> None:
    h1 = stable_artifact_hash(representation_type=REPRESENTATION_BTML, content="x")
    h2 = stable_artifact_hash(representation_type=REPRESENTATION_BTML, content="x")
    assert h1 == h2


def test_representation_path_mismatch_rejected() -> None:
    with pytest.raises(RegistryValidationError):
        validate_representation_path(REPRESENTATION_BTML, "/x.json")
    with pytest.raises(RegistryValidationError):
        validate_representation_path(REPRESENTATION_KIOS_JSON, "/x.btml")


def test_btml_save_unchanged_api(tmp_path: Path) -> None:
    _aid, path = save_tree_to_library("<btml/>", str(tmp_path / "trees"))
    assert path.endswith(".btml")


def test_repair_lineage_round_trip() -> None:
    now = _now()
    plan = _plan("parent")
    lineage = RepairLineageRecord(
        repair_id="r1",
        parent_plan_id="parent",
        child_plan_id="child",
        diagnosis_id="d1",
        causal_status="UNKNOWN",
        intervention_kind="REMOVE_NODE",
        timestamp=now,
        provenance=repair_lineage_provenance("vh_symbolic", created_at=now),
    )
    doc = RegistryDocument(
        schema_version=SCHEMA_VERSION_DOCUMENT_V2,
        plan=plan,
        repair_lineage=[lineage],
    )
    validate_document(doc)
    restored = RegistryDocument.from_dict(doc.to_dict())
    assert restored.repair_lineage[0].child_plan_id == "child"
    assert restored.repair_lineage[0].causal_usage == REPAIR_LINEAGE_CAUSAL_USAGE
    assert restored.repair_lineage[0].provenance.trust_class == TRUST_FORBIDDEN_CAUSAL


def test_repair_lineage_causal_usage_invariant() -> None:
    now = _now()
    with pytest.raises(ValueError):
        RepairLineageRecord(
            repair_id="r",
            parent_plan_id="a",
            child_plan_id="b",
            timestamp=now,
            provenance=repair_lineage_provenance("vh_symbolic", created_at=now),
            causal_usage="ALLOWED",
        )


def test_lifecycle_active_eligible() -> None:
    assert is_lifecycle_eligible_for_retrieval(_plan("a", lifecycle=LIFECYCLE_ACTIVE))


def test_lifecycle_failed_excluded() -> None:
    assert not is_lifecycle_eligible_for_retrieval(_plan("a", lifecycle=LIFECYCLE_FAILED))


def test_lifecycle_candidate_policy() -> None:
    p = _plan("c", lifecycle=LIFECYCLE_CANDIDATE)
    assert not is_lifecycle_eligible_for_retrieval(p)
    assert is_lifecycle_eligible_for_retrieval(p, include_candidates=True)


def test_filter_excludes_kios_from_vh_request(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    register_plan(_plan("vh1"), str(cards))
    register_plan(
        _plan(
            "k1",
            domain="kios_lab",
            path="/k.json",
            representation=REPRESENTATION_KIOS_JSON,
        ),
        str(cards),
    )
    all_cards = load_all_cards(str(cards))
    vh_only = filter_cards_for_retrieval(
        all_cards,
        requested_representation=REPRESENTATION_BTML,
        requested_domain_id="vh_symbolic",
    )
    assert len(vh_only) == 1
    assert vh_only[0].bt_id == "vh1"


def test_find_best_match_unchanged_for_vh_fixture(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    register_plan(_plan("hit", preds={"IsOn(x,y)", "P"}), str(cards))
    register_plan(_plan("miss", preds={"Other"}), str(cards))
    loaded = load_all_cards(str(cards))
    best = find_best_match({"IsOn(x,y)", "P"}, loaded, threshold=0.6)
    assert best is not None
    assert best.bt_id == "hit"
