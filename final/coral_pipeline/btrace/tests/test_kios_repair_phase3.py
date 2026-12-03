"""Phase 3: unrepairable persistent faults."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
CORAL = REPO_ROOT / "coral_pipeline"
KIOS_PACKAGE = REPO_ROOT / "kios-main" / "kios_bt_planning"
KIOS_DATA = REPO_ROOT / "kios-main" / "data"
PHASE3 = CORAL / "experiments" / "kios_repair" / "catalogue" / "lamp_phase3.json"

if str(CORAL) not in sys.path:
    sys.path.insert(0, str(CORAL))
if KIOS_PACKAGE.is_dir() and str(KIOS_PACKAGE) not in sys.path:
    sys.path.insert(0, str(KIOS_PACKAGE))
os.environ.setdefault("KIOS_DATA_DIR", str(KIOS_DATA))

from experiments.kios_repair.backends import ScriptedBackend
from experiments.kios_repair.catalogue import load_catalogue, materialize
from experiments.kios_repair.faults import apply_world_overlays, runner_kwargs
from experiments.kios_repair.loop import run_repair_loop


def _kios_available() -> bool:
    try:
        from kios_bt.behavior_nodes import ActionNodeSim  # noqa: F401
        from kios_world.world_interface import WorldInterface  # noqa: F401
    except Exception:
        return False
    return True


requires_kios = pytest.mark.skipif(not _kios_available(), reason="kios not importable")


@requires_kios
def test_phase3_catalogue_has_four_unrepairable_scenarios():
    scenarios = load_catalogue(PHASE3)
    assert len(scenarios) == 4
    assert all(s.expected_verdict == "unrepairable" for s in scenarios)
    assert all(s.persistent_faults.active for s in scenarios)


@requires_kios
def test_phase3_signals_match_and_never_succeed():
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton
    import py_trees

    py_trees.logging.level = py_trees.logging.Level.ERROR
    for scenario in load_catalogue(PHASE3):
        tree, world, _, _ = materialize(scenario)
        world = apply_world_overlays(world, scenario.persistent_faults)
        run = run_kios_skeleton(
            tree, world, loop_max=40, **runner_kwargs(scenario.persistent_faults)
        )
        assert run.result == scenario.expected_signal, scenario.id
        assert run.result != "success", scenario.id


@requires_kios
def test_phase3_scripted_loop_never_converges():
    for scenario in load_catalogue(PHASE3):
        result = run_repair_loop(
            scenario, ScriptedBackend(), max_attempts=3, loop_max=40
        )
        assert not result.converged, scenario.id
        assert result.stop_reason == "budget", scenario.id
        assert all(a.kios_result != "success" for a in result.attempts), scenario.id
        assert len(result.attempts) == 3, scenario.id


@requires_kios
def test_phase3_signatures_are_distinct():
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton
    import py_trees

    py_trees.logging.level = py_trees.logging.Level.ERROR
    sigs = set()
    for scenario in load_catalogue(PHASE3):
        tree, world, _, _ = materialize(scenario)
        world = apply_world_overlays(world, scenario.persistent_faults)
        run = run_kios_skeleton(
            tree, world, loop_max=40, **runner_kwargs(scenario.persistent_faults)
        )
        sig = (run.result, (run.final_node or {}).get("name"))
        assert sig not in sigs, sig
        sigs.add(sig)
    assert len(sigs) == 4
