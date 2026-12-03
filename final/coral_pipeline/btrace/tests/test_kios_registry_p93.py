"""P9.3 — Registry MISS → KIOS generation → validation → registration tests (no LLM)."""

from __future__ import annotations

import ast
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from bt_registry.matching.structural import find_best_match
from bt_registry.shared.data_types import BTCard, document_to_bt_card
from bt_registry.shared.plan_schema import (
    LIFECYCLE_ACTIVE,
    LIFECYCLE_CANDIDATE,
    REPRESENTATION_BTML,
    REPRESENTATION_KIOS_JSON,
    SOURCE_GENERATED,
    SOURCE_PLANNED,
)
from bt_registry.shared.provenance import SOURCE_GENERATED_UNVERIFIED, make_provenance
from bt_registry.shared.records import PlanRecord, RegistryDocument
from bt_registry.store.api import get_plan, register_plan
from bt_registry.store.registry_store import load_all_cards, load_document
from bt_registry.store.tree_storage import save_kios_json_to_library, stable_artifact_hash
from integration.kios_registry_loop.generation_adapter import (
    KIOS_GENERATION_ENTRYPOINT,
    build_initial_generation_request,
    generate_kios_tree_for_registry,
)
from integration.kios_registry_loop.models import KIOS_DOMAIN_ID
from integration.kios_registry_loop.provision import (
    get_or_generate_kios_tree,
    handle_kios_registry_miss,
)
from integration.kios_registry_loop.registration_adapter import (
    KiosRegistrationError,
    register_kios_generated_plan,
)
from integration.kios_registry_loop.registry_adapter import find_kios_registry_match
from integration.kios_registry_loop.tree_adapter import build_kios_plan_metadata
from integration.kios_registry_loop.validation_adapter import validate_kios_tree_for_registration

_REPO_ROOT = Path(__file__).resolve().parents[3]
_LAMP_FIXTURE = _REPO_ROOT / "kios-main/experiments/lamp/iterative_record/0/result.json"

_INTEGRATION_PKG = _REPO_ROOT / "coral_pipeline/integration/kios_registry_loop"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _load_lamp() -> dict:
    if not _LAMP_FIXTURE.is_file():
        pytest.skip(f"missing fixture: {_LAMP_FIXTURE}")
    data = json.loads(_LAMP_FIXTURE.read_text(encoding="utf-8"))
    return {
        "target": data["problem"]["target"],
        "initial_world_state": data["problem"]["initial_world_state"],
        "behavior_tree": data["behavior_tree"],
    }


def _minimal_valid_tree() -> dict:
    return {
        "name": "selector: root()",
        "summary": "test root",
        "children": [
            {"name": "target: is_screwed_to(lampbulb,lampbase)", "summary": "goal"},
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


def _fake_generator(tree: dict | None = None):
    payload = tree or _minimal_valid_tree()

    def _gen(target: str, world: dict) -> dict:
        return {"behavior_tree": payload, "thought": "fake", "action_sequence": []}

    return _gen


def _fake_fail_generator():
    def _gen(target: str, world: dict) -> dict:
        raise RuntimeError("generator unavailable")

    return _gen


def _fake_malformed_generator():
    def _gen(target: str, world: dict) -> dict:
        return {"behavior_tree": {"bad": True}}

    return _gen


def _active_kios_card(tmp_path, fx, plan_id: str = "active-plan") -> BTCard:
    _, path = save_kios_json_to_library(fx["behavior_tree"], str(tmp_path / "trees"))
    plan = build_kios_plan_metadata(
        tree=fx["behavior_tree"],
        target=fx["target"],
        initial_world_state=fx["initial_world_state"],
        plan_id=plan_id,
        artifact_path=path,
        lifecycle_state=LIFECYCLE_ACTIVE,
        source_kind=SOURCE_PLANNED,
    )
    register_plan(plan, str(tmp_path / "cards"))
    return document_to_bt_card(
        RegistryDocument(schema_version=2, plan=plan)
    )


# --- generation adapter ---


class TestGenerationAdapter:
    def test_entrypoint_documented(self):
        assert "iterative_generation_ppt_ppl" in KIOS_GENERATION_ENTRYPOINT

    def test_initial_request_has_null_repair_fields(self):
        req = build_initial_generation_request(
            target="target: hold(a,b)",
            initial_world_state={"objects": []},
        )
        assert req["last_behavior_tree"] is None
        assert req["last_failed_node"] is None
        assert req["runtime_world_state"] is None

    def test_injected_generator_success(self):
        result = generate_kios_tree_for_registry(
            target="target: is_screwed_to(lampbulb,lampbase)",
            initial_world_state={"objects": [{"name": "lampbulb"}]},
            generate_fn=_fake_generator(),
        )
        assert result.status == "GENERATED"
        assert result.tree is not None

    def test_injected_generator_failure(self):
        result = generate_kios_tree_for_registry(
            target="target: x()",
            initial_world_state={"objects": []},
            generate_fn=_fake_fail_generator(),
        )
        assert result.status == "GENERATION_FAILED"

    def test_malformed_output_classified(self):
        result = generate_kios_tree_for_registry(
            target="target: x()",
            initial_world_state={"objects": []},
            generate_fn=_fake_malformed_generator(),
        )
        assert result.status == "INVALID_GENERATION"


# --- validation ---


class TestValidation:
    def test_valid_tree_passes(self):
        tree = _minimal_valid_tree()
        result = validate_kios_tree_for_registration(tree, check_vocabulary=False)
        assert result.valid
        assert result.normalized_tree is not None

    def test_malformed_tree_fails(self):
        result = validate_kios_tree_for_registration({"name": "not_kios"}, check_vocabulary=False)
        assert not result.valid

    def test_round_trip_check(self):
        fx = _load_lamp()
        result = validate_kios_tree_for_registration(
            fx["behavior_tree"], check_vocabulary=False
        )
        assert result.checks.get("serialization_round_trip")


# --- registration ---


class TestRegistration:
    def test_registers_candidate_generated(self, tmp_path):
        fx = _load_lamp()
        cards = tmp_path / "cards"
        trees = tmp_path / "trees"
        reg = register_kios_generated_plan(
            tree=fx["behavior_tree"],
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(cards),
            trees_dir=str(trees),
        )
        plan = reg["plan"]
        assert plan.representation_type == REPRESENTATION_KIOS_JSON
        assert plan.source_kind == SOURCE_GENERATED
        assert plan.lifecycle_state == LIFECYCLE_CANDIDATE
        assert plan.parent_plan_id is None
        assert Path(reg["artifact_path"]).is_file()
        stored = get_plan(plan.plan_id, str(cards))
        assert stored is not None
        assert stored.artifact_hash == plan.artifact_hash

    def test_registration_failure_no_plan(self, tmp_path):
        with patch(
            "integration.kios_registry_loop.registration_adapter.register_plan",
            side_effect=RuntimeError("registry down"),
        ):
            with pytest.raises(KiosRegistrationError):
                register_kios_generated_plan(
                    tree=_minimal_valid_tree(),
                    target="target: is_screwed_to(a,b)",
                    initial_world_state={"objects": []},
                    cards_dir=str(tmp_path / "cards"),
                    trees_dir=str(tmp_path / "trees"),
                )
        assert load_all_cards(str(tmp_path / "cards")) == []
        assert list((tmp_path / "trees").glob("*.json")) == []


# --- provision integration ---


class TestProvisionIntegration:
    def test_hit_bypasses_generator(self, tmp_path):
        fx = _load_lamp()
        card = _active_kios_card(tmp_path, fx)
        called = {"n": 0}

        def gen(*_a, **_k):
            called["n"] += 1
            return {"behavior_tree": _minimal_valid_tree()}

        result = get_or_generate_kios_tree(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            cards=[card],
            generate_fn=gen,
            check_vocabulary=False,
        )
        assert result.status == "REGISTRY_HIT"
        assert called["n"] == 0
        assert len(load_all_cards(str(tmp_path / "cards"))) == 1

    def test_miss_registers_candidate(self, tmp_path):
        fx = _load_lamp()
        cards = str(tmp_path / "cards")
        trees = str(tmp_path / "trees")
        result = get_or_generate_kios_tree(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=trees,
            cards=[],
            generate_fn=_fake_generator(fx["behavior_tree"]),
            check_vocabulary=False,
        )
        assert result.status == "GENERATED_CANDIDATE"
        assert result.plan_id is not None
        assert len(load_all_cards(cards)) == 1
        doc = load_document(cards, result.plan_id)
        assert doc is not None
        assert doc.plan.lifecycle_state == LIFECYCLE_CANDIDATE
        assert not doc.diagnostics
        assert not doc.repair_lineage

    def test_candidate_excluded_from_normal_retrieval(self, tmp_path):
        fx = _load_lamp()
        cards = str(tmp_path / "cards")
        trees = str(tmp_path / "trees")
        prov = get_or_generate_kios_tree(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=trees,
            cards=[],
            generate_fn=_fake_generator(fx["behavior_tree"]),
            check_vocabulary=False,
        )
        assert prov.status == "GENERATED_CANDIDATE"
        lookup = find_kios_registry_match(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards=load_all_cards(cards),
        )
        assert lookup.status == "MISS"

    def test_generator_failure_no_registry_mutation(self, tmp_path):
        cards = str(tmp_path / "cards")
        trees = str(tmp_path / "trees")
        result = handle_kios_registry_miss(
            target="target: is_screwed_to(a,b)",
            initial_world_state={"objects": []},
            cards_dir=cards,
            trees_dir=trees,
            generate_fn=_fake_fail_generator(),
        )
        assert result.status == "MISS_GENERATION_FAILED"
        assert load_all_cards(cards) == []
        assert list(Path(trees).glob("*.json")) == []

    def test_invalid_generation_no_registry_mutation(self, tmp_path):
        cards = str(tmp_path / "cards")
        trees = str(tmp_path / "trees")
        result = handle_kios_registry_miss(
            target="target: is_screwed_to(a,b)",
            initial_world_state={"objects": []},
            cards_dir=cards,
            trees_dir=trees,
            generate_fn=_fake_malformed_generator(),
        )
        assert result.status == "MISS_GENERATION_INVALID"
        assert load_all_cards(cards) == []

    def test_btml_not_kios_hit(self, tmp_path):
        fx = _load_lamp()
        now = _now()
        btml = BTCard(
            bt_id="vh-only",
            domain_id=KIOS_DOMAIN_ID,
            btml_path="/tmp/x.btml",
            goal_predicates=set(fx["target"].split()),
            node_signature=set(),
            nl_description="vh",
            execution_history=[],
            success_rate=1.0,
            created_at=now,
            updated_at=now,
        )
        lookup = find_kios_registry_match(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards=[btml],
        )
        assert lookup.status == "MISS"

    def test_deterministic_metadata(self, tmp_path):
        fx = _load_lamp()
        trees = str(tmp_path / "trees")
        a = register_kios_generated_plan(
            tree=fx["behavior_tree"],
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards_a"),
            trees_dir=trees,
            plan_id="det-plan",
        )
        b = register_kios_generated_plan(
            tree=fx["behavior_tree"],
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards_b"),
            trees_dir=trees,
            plan_id="det-plan",
        )
        assert a["plan"].goal_predicates == b["plan"].goal_predicates
        assert a["plan"].artifact_hash == b["plan"].artifact_hash
        assert stable_artifact_hash(
            representation_type=REPRESENTATION_KIOS_JSON, tree=fx["behavior_tree"]
        ) == a["plan"].artifact_hash


# --- causal / VH safety ---


class TestSafety:
    def test_no_causal_btrace_imports_in_miss_path_modules(self):
        forbidden_prefixes = (
            "btrace.integrations.kios_repair",
            "btrace.runner",
            "btrace.causal",
            "btrace.hypothesis",
            "btrace.intervention",
            "btrace.replay",
        )
        for name in (
            "generation_adapter.py",
            "provision.py",
            "registration_adapter.py",
        ):
            path = _INTEGRATION_PKG / name
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert not any(
                            alias.name.startswith(p) for p in forbidden_prefixes
                        ), f"{path.name} imports {alias.name}"
                if isinstance(node, ast.ImportFrom) and node.module:
                    assert not any(
                        node.module.startswith(p) for p in forbidden_prefixes
                    ), f"{path.name} imports from {node.module}"

    def test_vh_find_best_match_unchanged(self):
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
        ]
        assert find_best_match(preds, cards, threshold=0.6, request_domain_id="vh_symbolic")
