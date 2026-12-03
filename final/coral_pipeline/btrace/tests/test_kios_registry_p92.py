"""P9.2 — KIOS ↔ Registry deterministic adapter tests (no LLM)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from bt_registry.matching.structural import find_best_match
from bt_registry.shared.data_types import BTCard, document_to_bt_card
from bt_registry.shared.migration import document_from_payload
from bt_registry.shared.plan_schema import (
    LIFECYCLE_ACTIVE,
    LIFECYCLE_CANDIDATE,
    LIFECYCLE_FAILED,
    LIFECYCLE_SUPERSEDED,
    REPRESENTATION_BTML,
    REPRESENTATION_KIOS_JSON,
    SOURCE_GENERATED,
)
from bt_registry.shared.provenance import (
    SCHEMA_VERSION_DOCUMENT_V2,
    SOURCE_GENERATED_UNVERIFIED,
    make_provenance,
)
from bt_registry.shared.records import (
    DiagnosticAnnotation,
    PlanRecord,
    RegistryDocument,
    RepairLineageRecord,
    diagnostic_provenance,
    repair_lineage_provenance,
)
from bt_registry.store.registry_store import save_document
from bt_registry.store.tree_storage import save_kios_json_to_library, stable_artifact_hash
from integration.kios_registry_loop.goal_adapter import (
    build_kios_registry_query,
    extract_kios_key_objects,
    normalize_kios_goal,
)
from integration.kios_registry_loop.models import KIOS_DOMAIN_ID
from integration.kios_registry_loop.registry_adapter import (
    build_kios_execution_payload,
    find_kios_registry_match,
)
from integration.kios_registry_loop.tree_adapter import (
    KiosPlanLoadError,
    build_kios_plan_metadata,
    extract_kios_node_signature,
    load_kios_tree_from_plan,
    prepare_kios_registration,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_LAMP_FIXTURE = (
    _REPO_ROOT / "kios-main/experiments/lamp/iterative_record/0/result.json"
)
_GEARSET_FIXTURE = (
    _REPO_ROOT
    / "kios-main/experiments/gearset1/one_step_record_gpt3.5/0/result.json"
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _load_kios_fixture(path: Path) -> dict:
    if not path.is_file():
        pytest.skip(f"fixture missing: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "target": data["problem"]["target"],
        "initial_world_state": data["problem"]["initial_world_state"],
        "behavior_tree": data["behavior_tree"],
    }


def _minimal_kios_tree(name: str = "selector: root()") -> dict:
    return {
        "name": name,
        "summary": "test root",
        "children": [
            {
                "name": "target: is_screwed_to(lampbulb,lampbase)",
                "summary": "goal",
            },
            {
                "name": "sequence: work()",
                "summary": "work",
                "children": [
                    {
                        "name": "precondition: is_empty(defaultgripper)",
                        "summary": "pre",
                    },
                    {
                        "name": "action: pick_up(left_hand,defaultgripper,lampbulb)",
                        "summary": "act",
                    },
                ],
            },
        ],
    }


def _kios_plan_record(
    plan_id: str,
    artifact_path: str,
    *,
    preds: set[str] | None = None,
    lifecycle: str = LIFECYCLE_ACTIVE,
    tree: dict | None = None,
    key_objects: list[str] | None = None,
) -> PlanRecord:
    now = _now()
    ahash = None
    if tree is not None:
        ahash = stable_artifact_hash(representation_type=REPRESENTATION_KIOS_JSON, tree=tree)
    return PlanRecord(
        plan_id=plan_id,
        domain_id=KIOS_DOMAIN_ID,
        btml_path="",
        artifact_path=artifact_path,
        goal_predicates=preds or {"is_screwed_to(lampbulb,lampbase)"},
        node_signature={"action: pick_up(left_hand,defaultgripper,lampbulb)"},
        nl_description="target: is_screwed_to(lampbulb, lampbase)",
        key_objects=key_objects,
        provenance=make_provenance(
            source_type=SOURCE_GENERATED_UNVERIFIED,
            domain_id=KIOS_DOMAIN_ID,
            created_at=now,
        ),
        created_at=now,
        updated_at=now,
        representation_type=REPRESENTATION_KIOS_JSON,
        lifecycle_state=lifecycle,
        source_kind=SOURCE_GENERATED,
        artifact_hash=ahash,
    )


def _card_from_plan(plan: PlanRecord, doc_extras: dict | None = None) -> BTCard:
    doc = RegistryDocument(
        schema_version=SCHEMA_VERSION_DOCUMENT_V2,
        plan=plan,
        experiences=[],
        diagnostics=[],
        repair_lineage=[],
    )
    if doc_extras:
        for k, v in doc_extras.items():
            setattr(doc, k, v)
    return document_to_bt_card(doc)


# --- goal normalization ---


class TestNormalizeKiosGoal:
    def test_single_predicate(self):
        assert normalize_kios_goal("target: is_screwed_to(lampbulb, lampbase)") == [
            "is_screwed_to(lampbulb,lampbase)"
        ]

    def test_whitespace_variations(self):
        a = normalize_kios_goal("target: is_screwed_to( lampbulb , lampbase )")
        b = normalize_kios_goal("is_screwed_to(lampbulb,lampbase)")
        assert a == b == ["is_screwed_to(lampbulb,lampbase)"]

    def test_multiple_predicates(self):
        raw = "target: is_screwed_to(a,b) & precondition: hold(x,y)"
        got = normalize_kios_goal(raw)
        assert got == sorted(
            [
                "is_screwed_to(a,b)",
                "hold(x,y)",
            ]
        )

    def test_deterministic_ordering(self):
        goals = normalize_kios_goal("target: zebra(z) & target: alpha(a)")
        assert goals == sorted(goals)


# --- key objects ---


class TestKeyObjects:
    def test_from_world_state(self):
        world = {
            "objects": [
                {"name": "lampbulb"},
                {"name": "lampbase"},
                {"name": "left_hand"},
            ]
        }
        assert extract_kios_key_objects(world) == ["lampbase", "lampbulb", "left_hand"]

    def test_deterministic_sorted(self):
        world = {"objects": [{"name": "z"}, {"name": "a"}]}
        assert extract_kios_key_objects(world) == ["a", "z"]

    def test_no_oracle_only_objects(self):
        world = {"objects": [{"name": "lampbulb"}]}
        objs = extract_kios_key_objects(world)
        assert "oracle_fault" not in objs
        assert "reference_tree_node" not in objs

    def test_lamp_fixture_objects(self):
        fx = _load_kios_fixture(_LAMP_FIXTURE)
        objs = extract_kios_key_objects(fx["initial_world_state"])
        assert "lampbulb" in objs
        assert "lampbase" in objs
        assert objs == sorted(objs)


# --- node signature ---


class TestNodeSignature:
    def test_includes_composites_and_leaves(self):
        tree = _minimal_kios_tree()
        sig = extract_kios_node_signature(tree)
        assert "selector: root()" in sig
        assert "sequence: work()" in sig
        assert "action: pick_up(left_hand,defaultgripper,lampbulb)" in sig
        assert "precondition: is_empty(defaultgripper)" in sig

    def test_excludes_target_by_default(self):
        tree = _minimal_kios_tree()
        sig = extract_kios_node_signature(tree)
        assert not any(n.startswith("target:") for n in sig)

    def test_deterministic_same_tree(self):
        tree = _minimal_kios_tree()
        assert extract_kios_node_signature(tree) == extract_kios_node_signature(tree)

    def test_lamp_fixture_signature(self):
        fx = _load_kios_fixture(_LAMP_FIXTURE)
        a = extract_kios_node_signature(fx["behavior_tree"])
        b = extract_kios_node_signature(fx["behavior_tree"])
        assert a == b
        assert len(a) > 5


# --- tree → plan metadata ---


class TestBuildKiosPlanMetadata:
    def test_representation_and_fields(self, tmp_path):
        fx = _load_kios_fixture(_LAMP_FIXTURE)
        _, path = save_kios_json_to_library(fx["behavior_tree"], str(tmp_path))
        plan = build_kios_plan_metadata(
            tree=fx["behavior_tree"],
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            plan_id="lamp-plan-1",
            artifact_path=path,
        )
        assert plan.representation_type == REPRESENTATION_KIOS_JSON
        assert plan.domain_id == KIOS_DOMAIN_ID
        assert "is_screwed_to(lampbulb,lampbase)" in (plan.goal_predicates or set())
        assert plan.key_objects == extract_kios_key_objects(fx["initial_world_state"])
        assert plan.node_signature == extract_kios_node_signature(fx["behavior_tree"])
        assert plan.artifact_hash is not None
        assert plan.lifecycle_state == LIFECYCLE_ACTIVE


# --- plan → tree load ---


class TestLoadKiosTreeFromPlan:
    def test_valid_active_loads(self, tmp_path):
        fx = _load_kios_fixture(_LAMP_FIXTURE)
        _, path = save_kios_json_to_library(fx["behavior_tree"], str(tmp_path))
        plan = _kios_plan_record("p1", path, tree=fx["behavior_tree"])
        tree, meta = load_kios_tree_from_plan(plan)
        assert tree["name"].startswith("selector:")
        assert meta.representation_type == REPRESENTATION_KIOS_JSON

    def test_btml_rejected(self):
        now = _now()
        plan = PlanRecord(
            plan_id="btml-1",
            domain_id=KIOS_DOMAIN_ID,
            btml_path="/tmp/x.btml",
            artifact_path="/tmp/x.btml",
            goal_predicates={"IsOn(x,y)"},
            node_signature={"Walk"},
            nl_description="vh",
            key_objects=None,
            provenance=make_provenance(
                source_type=SOURCE_GENERATED_UNVERIFIED,
                domain_id=KIOS_DOMAIN_ID,
                created_at=now,
            ),
            created_at=now,
            updated_at=now,
            representation_type=REPRESENTATION_BTML,
        )
        with pytest.raises(KiosPlanLoadError, match="representation_type"):
            load_kios_tree_from_plan(plan)

    @pytest.mark.parametrize(
        "lifecycle",
        [LIFECYCLE_FAILED, LIFECYCLE_SUPERSEDED, LIFECYCLE_CANDIDATE],
    )
    def test_ineligible_lifecycle_rejected(self, tmp_path, lifecycle):
        fx = _load_kios_fixture(_LAMP_FIXTURE)
        _, path = save_kios_json_to_library(fx["behavior_tree"], str(tmp_path))
        plan = _kios_plan_record("p1", path, lifecycle=lifecycle, tree=fx["behavior_tree"])
        with pytest.raises(KiosPlanLoadError, match="lifecycle"):
            load_kios_tree_from_plan(plan)

    def test_hash_mismatch_rejected(self, tmp_path):
        fx = _load_kios_fixture(_LAMP_FIXTURE)
        _, path = save_kios_json_to_library(fx["behavior_tree"], str(tmp_path))
        plan = _kios_plan_record("p1", path, tree=fx["behavior_tree"])
        plan.artifact_hash = "deadbeef" * 8
        with pytest.raises(KiosPlanLoadError, match="hash mismatch"):
            load_kios_tree_from_plan(plan)

    def test_malformed_json_rejected(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        plan = _kios_plan_record("p1", str(bad))
        with pytest.raises(KiosPlanLoadError, match="malformed JSON"):
            load_kios_tree_from_plan(plan)


# --- retrieval wrapper ---


class TestFindKiosRegistryMatch:
    def _register_card(self, tmp_path, fx, plan_id: str, preds: set[str]) -> BTCard:
        _, path = save_kios_json_to_library(fx["behavior_tree"], str(tmp_path))
        plan = build_kios_plan_metadata(
            tree=fx["behavior_tree"],
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            plan_id=plan_id,
            artifact_path=path,
            source_kind=SOURCE_GENERATED,
        )
        plan.goal_predicates = preds
        return _card_from_plan(plan)

    def test_compatible_hit(self, tmp_path):
        fx = _load_kios_fixture(_LAMP_FIXTURE)
        preds = set(normalize_kios_goal(fx["target"]))
        card = self._register_card(tmp_path, fx, "lamp-hit", preds)
        result = find_kios_registry_match(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards=[card],
        )
        assert result.status == "HIT"
        assert result.plan_id == "lamp-hit"
        assert result.tree is not None

    def test_btml_ignored(self, tmp_path):
        fx = _load_kios_fixture(_LAMP_FIXTURE)
        preds = set(normalize_kios_goal(fx["target"]))
        now = _now()
        btml_card = BTCard(
            bt_id="vh-btml",
            domain_id=KIOS_DOMAIN_ID,
            btml_path="/tmp/vh.btml",
            goal_predicates=preds,
            node_signature=set(),
            nl_description="vh",
            execution_history=[],
            success_rate=1.0,
            created_at=now,
            updated_at=now,
        )
        result = find_kios_registry_match(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards=[btml_card],
        )
        assert result.status == "MISS"

    def test_miss(self, tmp_path):
        fx = _load_kios_fixture(_LAMP_FIXTURE)
        card = self._register_card(
            tmp_path,
            fx,
            "other-goal",
            {"is_inserted_to(gear2,shaft2)"},
        )
        result = find_kios_registry_match(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards=[card],
            threshold=0.9,
        )
        assert result.status == "MISS"

    def test_vh_find_best_match_unchanged(self):
        """VH path must not apply KIOS representation filter."""
        now = _now()
        preds = {"IsOn(book,desk)"}
        cards = [
            BTCard(
                bt_id="vh-a",
                domain_id="vh_symbolic",
                btml_path="/tmp/a.btml",
                goal_predicates=preds,
                node_signature={"Walk"},
                nl_description="a",
                execution_history=[],
                success_rate=0.9,
                created_at=now,
                updated_at=now,
            ),
            BTCard(
                bt_id="vh-b",
                domain_id="vh_symbolic",
                btml_path="/tmp/b.btml",
                goal_predicates=preds,
                node_signature={"Walk"},
                nl_description="b",
                execution_history=[],
                success_rate=0.5,
                created_at=now,
                updated_at=now,
            ),
        ]
        direct = find_best_match(preds, cards, threshold=0.6, request_domain_id="vh_symbolic")
        assert direct is not None
        assert direct.bt_id == "vh-a"


# --- causal isolation ---


class TestCausalIsolation:
    def test_execution_payload_excludes_diagnostics(self, tmp_path):
        fx = _load_kios_fixture(_LAMP_FIXTURE)
        _, path = save_kios_json_to_library(fx["behavior_tree"], str(tmp_path))
        now = _now()
        plan = _kios_plan_record("iso-1", path, tree=fx["behavior_tree"])
        diag = DiagnosticAnnotation(
            annotation_id="d1",
            execution_id="e1",
            plan_id=plan.plan_id,
            diagnostic_system="btrace",
            diagnostic_version="test",
            root_cause="action: bad_node()",
            timestamp=now,
            provenance=diagnostic_provenance(KIOS_DOMAIN_ID, created_at=now),
        )
        lineage = RepairLineageRecord(
            repair_id="rl1",
            parent_plan_id="parent",
            child_plan_id=plan.plan_id,
            timestamp=now,
            provenance=repair_lineage_provenance(KIOS_DOMAIN_ID, created_at=now),
            metadata={"btrace_root_cause": "FORBIDDEN"},
        )
        doc = RegistryDocument(
            schema_version=SCHEMA_VERSION_DOCUMENT_V2,
            plan=plan,
            experiences=[],
            diagnostics=[diag],
            repair_lineage=[lineage],
        )
        card = document_to_bt_card(doc)
        tree, meta = load_kios_tree_from_plan(card)
        payload = build_kios_execution_payload(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            tree=tree,
            plan_metadata=meta,
            plan_id=plan.plan_id,
            registry_document=doc,
        )
        body = json.dumps(payload.to_dict())
        assert "bad_node" not in body
        assert "FORBIDDEN" not in body
        assert "diagnostics" not in body
        assert "RepairLineageRecord" not in body
        assert payload.provenance_log.get("lineage_record_count") == 1


# --- round-trip ---


class TestRoundTrip:
    def test_task_query_plan_retrieve_tree(self, tmp_path):
        fx = _load_kios_fixture(_LAMP_FIXTURE)
        query = build_kios_registry_query(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
        )
        reg = prepare_kios_registration(
            tree=fx["behavior_tree"],
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            plan_id="roundtrip-lamp",
            trees_dir=str(tmp_path),
        )
        plan = PlanRecord.from_dict(reg["plan"])
        assert plan.representation_type == REPRESENTATION_KIOS_JSON
        assert set(reg["goal_predicates"]) == query.goal_predicates
        card = _card_from_plan(plan)
        loaded = find_kios_registry_match(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards=[card],
        )
        assert loaded.status == "HIT"
        assert loaded.tree["name"] == fx["behavior_tree"]["name"]

    def test_gearset_fixture_roundtrip(self, tmp_path):
        fx = _load_kios_fixture(_GEARSET_FIXTURE)
        reg = prepare_kios_registration(
            tree=fx["behavior_tree"],
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            plan_id="roundtrip-gear",
            trees_dir=str(tmp_path),
        )
        plan = PlanRecord.from_dict(reg["plan"])
        card = _card_from_plan(plan)
        loaded = find_kios_registry_match(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards=[card],
        )
        assert loaded.status == "HIT"
