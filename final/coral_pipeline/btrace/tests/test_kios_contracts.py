"""KIOS adapter maps world_definition / ground_action onto generic contracts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from btrace.integrations.kios.contracts import (
    KiosBehaviorContractProvider,
    ground_from_world_definition,
    load_world_definition,
)
from btrace.integrations.kios.structure_map import structure_map_from_kios_skeleton
from btrace.integrations.kios.world_blackboard import object_property_key, object_property_status
from btrace.shared.behavior_contract import overlay_declared_vs_observed, summarize_contract_coverage
from btrace.shared.data_types import FailureNode
from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE

REPO_ROOT = Path(__file__).resolve().parents[3]
WORLD_DEF = REPO_ROOT / "kios-main" / "data" / "world_definition.json"
LAMP_FIXTURE = REPO_ROOT / "kios-main" / "experiments" / "lamp" / "iterative_record" / "0" / "result.json"


def _world() -> dict:
    loaded = load_world_definition(WORLD_DEF)
    if loaded is None:
        pytest.skip("world_definition.json not available")
    return loaded


def _provider(world: dict) -> KiosBehaviorContractProvider:
    return KiosBehaviorContractProvider(
        world_definition=world,
        use_kios_runtime_grounder=False,
    )


def test_action_contracts_match_world_definition_schemas() -> None:
    world = _world()
    provider = _provider(world)
    cases = [
        ("action: pick_up(left_hand, clampgripper, lampbulb)", "pick_up", ["left_hand", "clampgripper", "lampbulb"]),
        ("action: screw(left_hand, clampgripper, lampbulb, lampbase)", "screw", ["left_hand", "clampgripper", "lampbulb", "lampbase"]),
        ("action: change_tool(left_hand, defaultgripper, clampgripper)", "change_tool", ["left_hand", "defaultgripper", "clampgripper"]),
        ("action: place(left_hand, clampgripper, lampbulb, lampbase)", "place", ["left_hand", "clampgripper", "lampbulb", "lampbase"]),
    ]
    for behavior_id, action, params in cases:
        contract = provider.get_contract(behavior_id)
        assert contract is not None, action
        pre, effects = ground_from_world_definition(action, params, world)
        require_keys = [(p.key, p.value) for p in contract.requires]
        expected_req = [
            (object_property_key(item), bool(object_property_status(item))) for item in pre
        ]
        assert require_keys == expected_req
        provide = [(e.key, e.polarity) for e in contract.provides]
        expected_prov = [
            (object_property_key(item), EFFECT_ADD if object_property_status(item) else EFFECT_DELETE)
            for item in effects
        ]
        assert provide == expected_prov
        assert contract.parameters
        assert contract.source == "DECLARED_DOMAIN_MODEL"


def test_negative_effect_for_change_tool() -> None:
    world = _world()
    contract = _provider(world).get_contract(
        "action: change_tool(left_hand, defaultgripper, clampgripper)"
    )
    assert contract is not None
    deleted = [e for e in contract.provides if e.polarity == EFFECT_DELETE]
    added = [e for e in contract.provides if e.polarity == EFFECT_ADD]
    assert any(e.key == "hold(left_hand, defaultgripper)" for e in deleted)
    assert any(e.key == "hold(left_hand, clampgripper)" for e in added)


def test_pick_up_requires_is_empty_and_hold() -> None:
    world = _world()
    contract = _provider(world).get_contract(
        "action: pick_up(left_hand, clampgripper, lampbulb)"
    )
    assert contract is not None
    keys = [p.key for p in contract.requires]
    assert "is_empty(clampgripper)" in keys
    assert "hold(left_hand, clampgripper)" in keys
    assert any(e.key == "hold(clampgripper, lampbulb)" and e.polarity == EFFECT_ADD for e in contract.provides)
    assert any(e.key == "is_empty(clampgripper)" and e.polarity == EFFECT_DELETE for e in contract.provides)


def test_condition_reads_but_does_not_provide() -> None:
    world = _world()
    provider = _provider(world)
    guard = provider.get_contract("precondition: hold(left_hand, clampgripper)")
    assert guard is not None
    assert guard.requires[0].key == "hold(left_hand, clampgripper)"
    assert guard.reads == ["hold(left_hand, clampgripper)"]
    assert guard.provides == []
    assert guard.metadata["role"] == "observation"
    assert guard.metadata["provides_state"] is False
    target = provider.get_contract("target: is_screwed_to(lampbulb, lampbase)")
    assert target is not None
    assert target.metadata["role"] == "goal"
    assert target.provides == []


def test_composites_have_no_contract() -> None:
    world = _world()
    provider = _provider(world)
    assert provider.get_contract("sequence: screw(lampbulb, lampbase, clampgripper, left_hand)") is None
    assert provider.get_contract("selector: change_tool(left_hand, defaultgripper, clampgripper)") is None


def test_declared_requires_are_not_merged_into_observed_reads() -> None:
    world = _world()
    name = "action: screw(left_hand, clampgripper, lampbulb, lampbase)"
    smap = {
        name: FailureNode(
            name, -1, "Action", 1, 0, 1, None, None, [], ["is_screwed_to(lampbulb, lampbase)"]
        )
    }
    contract = _provider(world).get_contract(name)
    overlay = overlay_declared_vs_observed(smap, [contract])[0]
    assert overlay["observed_writes"] == ["is_screwed_to(lampbulb, lampbase)"]
    assert overlay["observed_reads"] == []
    assert "hold(left_hand, clampgripper)" in overlay["declared_requires"]
    assert overlay["declared_reads"] != overlay["observed_reads"]


def test_lamp_skeleton_contract_coverage() -> None:
    if not LAMP_FIXTURE.is_file():
        pytest.skip("lamp fixture missing")
    world = _world()
    skeleton = json.loads(LAMP_FIXTURE.read_text(encoding="utf-8"))["behavior_tree"]
    smap = structure_map_from_kios_skeleton(skeleton, ground_action=None)
    provider = KiosBehaviorContractProvider(
        world_definition=world,
        structure_map=smap,
        use_kios_runtime_grounder=False,
    )
    contracts = [c for c in (provider.get_contract(node) for node in smap.values()) if c is not None]
    summary = summarize_contract_coverage(smap, contracts)
    assert summary["with_contract"] > 0
    assert summary["requires_count"] > 0
    assert summary["provides_count"] > 0
    assert summary["behavior_count"] == len(smap)
    assert summary["without_contract"] >= 1


def test_domain_catalogue_lists_all_world_actions_not_just_tree() -> None:
    from btrace.integrations.kios.domain_catalogue import KiosDomainBehaviorCatalogue
    from btrace.shared.state_model import eq_true

    world = _world()
    cat = KiosDomainBehaviorCatalogue.from_world_definition(world)
    names = {e.behavior_id for e in cat.iter_behaviors()}
    assert names == set((world.get("actions") or {}).keys())
    assert "change_tool" in names
    producers = cat.find_producers(eq_true("hold(left_hand, clampgripper)"))
    schemas = {p.behavior for p in producers}
    assert "change_tool" in schemas
    tool = next(p for p in producers if p.behavior == "change_tool")
    assert tool.in_current_tree is False
    assert tool.parameter_binding.get("hand") == "left_hand"
    assert tool.parameter_binding.get("tool2") == "clampgripper"
    assert tool.parameter_grounding_status == "PARTIALLY_GROUNDED"
    assert "MISSING_BEHAVIOR" not in schemas

