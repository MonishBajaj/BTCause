"""Prompt-6 KIOS: BEFORE_BEHAVIOR hook identity, one-shot, immutability."""

from __future__ import annotations

import copy

import pytest

from btrace.integrations.kios.counterfactual_executor import (
    KIOSCounterfactualExecutor,
    apply_state_key,
    attest_kios_state_writability,
)
from btrace.integrations.kios.symbolic_runner import (
    EnsureStateBeforeBehaviorHook,
    run_kios_skeleton,
)
from btrace.shared.executable_replay import (
    INT_ENSURE_STATE_BEFORE_BEHAVIOR,
    CounterfactualReplayRequest,
    ReplayIntervention,
)
from btrace.shared.temporal_counterfactual import WRITE_WRITABLE


pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")


def _minimal_tree(consumer_name: str) -> dict:
    # Sequence with a single precondition-like condition node name.
    return {
        "name": "sequence: root",
        "children": [
            {
                "name": consumer_name,
                "summary": "",
                "identifier": 1,
            }
        ],
    }


def test_attest_hold_relation_writable() -> None:
    assert (
        attest_kios_state_writability("hold(clampgripper, lampbulb)") == WRITE_WRITABLE
    )


def test_before_behavior_hook_mutates_world_once() -> None:
    kios = pytest.importorskip("kios_world")
    del kios
    world = {
        "objects": [
            {"name": "tool", "properties": []},
            {"name": "part", "properties": []},
        ],
        "relations": [],
    }
    # Use a property predicate that ConditionNode can check: is_empty(tool) style.
    # Simpler: hold(left_hand, tool) as relation.
    consumer = "precondition: hold(left_hand, tool)"
    tree = {
        "name": "sequence: root",
        "children": [
            {"name": consumer, "summary": "", "identifier": 1},
        ],
    }
    hook = EnsureStateBeforeBehaviorHook(
        consumer_name=consumer,
        state_key="hold(left_hand, tool)",
        state_value=True,
    )
    original_world = copy.deepcopy(world)
    run = run_kios_skeleton(
        tree,
        world,
        loop_max=5,
        ensure_before_behaviors=[hook],
        exclude_node_types=["target"],
    )
    assert original_world == world  # caller world not mutated by runner load path
    assert hook.applied is True
    assert "hold" in str(run.world_state.get("relations") or [])


def test_executor_ensure_does_not_mutate_initial_world() -> None:
    consumer = "precondition: hold(left_hand, tool)"
    tree = {
        "name": "sequence: root",
        "children": [{"name": consumer, "summary": "", "identifier": 1}],
    }
    initial = {
        "objects": [
            {"name": "left_hand", "properties": []},
            {"name": "tool", "properties": []},
        ],
        "relations": [],
    }
    snap_bt = copy.deepcopy(tree)
    snap_world = copy.deepcopy(initial)
    intervention = ReplayIntervention(
        kind=INT_ENSURE_STATE_BEFORE_BEHAVIOR,
        subject="hold(left_hand, tool)",
        state_key="hold(left_hand, tool)",
        state_value=True,
        consumer=consumer,
        metadata={
            "temporal_anchor": "BEFORE_BEHAVIOR",
            "hypothesis_id": "H1",
            "original_bt_source": "experiment_fixture",
            "initial_state_source": "experiment_fixture",
        },
    )
    assert KIOSCounterfactualExecutor().supports(intervention)
    req = CounterfactualReplayRequest(
        cause_id="t1",
        intervention=intervention,
        original_bt=tree,
        initial_state=initial,
        metadata={
            "original_bt_source": "experiment_fixture",
            "initial_state_source": "experiment_fixture",
            "fault_config": {},
            "original_mission_outcome": "FAILURE",
        },
        execution_limits={"loop_max": 8},
    )
    result = KIOSCounterfactualExecutor().execute(req)
    assert tree == snap_bt
    assert initial == snap_world
    assert result.supported is True
    applied = (result.state_changes or {}).get("applied") or {}
    assert applied.get("initial_world_unchanged") is True
    assert applied.get("temporal_anchor") == "BEFORE_BEHAVIOR"


def test_apply_state_key_does_not_alias() -> None:
    world = {"relations": [], "objects": []}
    out = apply_state_key(world, "hold(a, b)", True)
    assert world["relations"] == []
    assert any(r.get("name") == "hold" for r in out.get("relations") or [])
