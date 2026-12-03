"""Prompt-8.5 characterization: fault-injector fidelity (evaluation-only).

Documents LEGACY RemovePredicateFault wipe vs faithful PersistentRemovalFault.
Updated in Prompt-9 so source inspection targets apply_remove_predicate_fault.
Does not change production causal diagnosis.
"""

from __future__ import annotations

import copy
import inspect

from btrace.integrations.kios import symbolic_runner as sr
from btrace.integrations.kios.world_blackboard import remove_predicate_from_world


def test_remove_predicate_legacy_helper_clears_before_read() -> None:
    """Characterization: LEGACY branch clears world before snapshot."""
    src = inspect.getsource(sr.apply_remove_predicate_fault)
    # Legacy path still present for Track A reproducibility.
    assert "clear_world()" in src
    assert "PREDICATE_REMOVAL_FIDELITY_CORRECTED" in src
    # In the legacy branch: clear then get_world_to_json
    legacy_idx = src.find("LEGACY")
    assert legacy_idx >= 0
    legacy_block = src[legacy_idx:]
    assert legacy_block.find("clear_world()") < legacy_block.find("get_world_to_json()")


def test_remove_predicate_fault_order_wipes_all_relations() -> None:
    """Simulated LEGACY order → total wipe, not single-key delete."""

    class FakeWorld:
        def __init__(self, state):
            self.state = copy.deepcopy(state)

        def clear_world(self):
            self.state = {"objects": [], "constraints": [], "relations": []}

        def get_world_to_json(self):
            return copy.deepcopy(self.state)

        def load_world_from_json(self, s):
            self.state = copy.deepcopy(s)

    initial = {
        "objects": [{"name": "left_hand", "properties": []}],
        "constraints": [],
        "relations": [
            {"source": "left_hand", "name": "hold", "target": "defaultgripper"},
            {"source": "clampgripper", "name": "hold", "target": "lampbulb"},
        ],
    }
    world = FakeWorld(initial)
    sr.apply_remove_predicate_fault(
        world,
        "hold(left_hand, defaultgripper)",
        fidelity=sr.PREDICATE_REMOVAL_FIDELITY_LEGACY,
    )
    assert world.state["relations"] == []
    assert world.state["objects"] == []


def test_persistent_removal_source_reads_before_clear() -> None:
    src = inspect.getsource(sr.run_kios_skeleton)
    idx = src.find("if persistent:")
    block = src[idx : idx + 450]
    assert "state = world.get_world_to_json()" in block
    assert block.find("get_world_to_json()") < block.find("clear_world()")


def test_persistent_removal_order_deletes_single_key() -> None:
    initial = {
        "objects": [],
        "constraints": [],
        "relations": [
            {"source": "left_hand", "name": "hold", "target": "defaultgripper"},
            {"source": "left_hand", "name": "hold", "target": "clampgripper"},
        ],
    }
    state = remove_predicate_from_world(initial, "hold(left_hand, clampgripper)")
    holds = {(r["source"], r["target"]) for r in state["relations"]}
    assert ("left_hand", "defaultgripper") in holds
    assert ("left_hand", "clampgripper") not in holds


def test_analysis_script_imports_without_production_side_effects() -> None:
    from btrace.integrations.evaluation.analyze_phase31_remaining_coverage import (
        inspect_remove_predicate_injector,
    )

    audit = inspect_remove_predicate_injector()
    # Historical Prompt-8.5 characterization of default/legacy wipe semantics.
    assert audit["RemovePredicateFault"]["fidelity"] == "BROADER_THAN_DECLARED"
    assert audit["PersistentRemovalFault"]["fidelity"] == "FAITHFUL_TO_DECLARED_MUTATION"


def test_default_run_kios_skeleton_fidelity_is_legacy() -> None:
    assert sr.DEFAULT_PREDICATE_REMOVAL_FIDELITY == sr.PREDICATE_REMOVAL_FIDELITY_LEGACY
