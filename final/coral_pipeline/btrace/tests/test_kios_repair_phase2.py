"""Phase 2: scripted repair loop proves the harness before any LLM."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
CORAL = REPO_ROOT / "coral_pipeline"
KIOS_PACKAGE = REPO_ROOT / "kios-main" / "kios_bt_planning"
KIOS_DATA = REPO_ROOT / "kios-main" / "data"

if str(CORAL) not in sys.path:
    sys.path.insert(0, str(CORAL))
if KIOS_PACKAGE.is_dir() and str(KIOS_PACKAGE) not in sys.path:
    sys.path.insert(0, str(KIOS_PACKAGE))
os.environ.setdefault("KIOS_DATA_DIR", str(KIOS_DATA))

from experiments.kios_repair.backends import NoneBackend, ScriptedBackend, get_backend
from experiments.kios_repair.catalogue import load_catalogue, materialize
from experiments.kios_repair.gates import gate_e_goal, run_gates_abcde_proposal, all_gates_passed
from experiments.kios_repair.loop import run_repair_loop


def _kios_available() -> bool:
    try:
        from kios_bt.behavior_nodes import ActionNodeSim  # noqa: F401
        from kios_world.world_interface import WorldInterface  # noqa: F401
    except Exception:
        return False
    return True


requires_kios = pytest.mark.skipif(not _kios_available(), reason="kios not importable")


def test_get_backend_known_names():
    assert get_backend("scripted").name == "scripted"
    assert get_backend("none").name == "none"
    assert get_backend("llm", mode="cache_only").name == "llm"
    assert get_backend("oracle_blame").name == "oracle_blame"
    with pytest.raises(ValueError):
        get_backend("not_a_backend")


@requires_kios
def test_scripted_backend_restores_fixture():
    scenario = load_catalogue()[0]
    broken_tree, broken_world, _, target = materialize(scenario)
    proposal = ScriptedBackend().repair(
        scenario=scenario,
        target=target,
        current_skeleton=broken_tree,
        current_world=broken_world,
        initial_world=broken_world,
        runtime_world=None,
        last_failed_node=None,
        attempt=1,
    )
    assert proposal is not None
    assert json.dumps(proposal.skeleton, sort_keys=True) != json.dumps(
        broken_tree, sort_keys=True
    ) or json.dumps(proposal.world, sort_keys=True) != json.dumps(
        broken_world, sort_keys=True
    )
    gates = run_gates_abcde_proposal(
        proposal.skeleton, proposal.world, target=target, loop_max=40
    )
    assert all_gates_passed(gates), [g.as_dict() for g in gates]


@requires_kios
def test_scripted_loop_converges_on_attempt_two_for_every_repairable_scenario():
    for scenario in load_catalogue():
        if scenario.expected_verdict != "repairable":
            continue
        result = run_repair_loop(
            scenario, ScriptedBackend(), max_attempts=3, loop_max=40
        )
        assert result.converged, scenario.id
        assert result.attempts_to_success == 2, scenario.id
        assert result.attempts[0].kios_result != "success", scenario.id
        assert result.attempts[1].outcome == "success", scenario.id


@requires_kios
def test_none_backend_never_converges():
    for scenario in load_catalogue():
        if scenario.expected_verdict != "repairable":
            continue
        result = run_repair_loop(scenario, NoneBackend(), max_attempts=3, loop_max=40)
        assert not result.converged, scenario.id
        assert result.stop_reason == "backend_declined", scenario.id


@requires_kios
def test_gate_e_fails_when_goal_missing():
    scenario = next(s for s in load_catalogue() if s.id == "wrong_action_place_for_screw")
    tree, world, _, target = materialize(scenario)
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton
    import py_trees

    py_trees.logging.level = py_trees.logging.Level.ERROR
    run = run_kios_skeleton(tree, world, loop_max=40)
    gate = gate_e_goal(
        kios_result=run.result, final_world=run.world_state, target=target
    )
    assert not gate.ok
