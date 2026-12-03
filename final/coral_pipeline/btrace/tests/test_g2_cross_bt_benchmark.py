"""G2 benchmark construction tests — no BTRACE diagnosis."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from btrace.integrations.kios.symbolic_runner import (
    RemovePredicateFault,
    apply_remove_predicate_fault,
    run_kios_skeleton,
)
from experiments.g2_cross_bt_generalization_benchmark.build_benchmark import (
    BENCHMARK_VERSION,
    _OUT,
    assert_no_leakage,
    build_benchmark,
    load_clean_trees,
    scenario_specs,
)
from experiments.kios_repair.mutations import delete_subtree, substitute_param
from experiments.kios_repair.tree_utils import deep_copy_tree, deep_copy_world

# Lightweight world stub for fidelity unit test
class _WorldStub:
    def __init__(self, state):
        self._state = copy.deepcopy(state)

    def get_world_to_json(self):
        return copy.deepcopy(self._state)

    def clear_world(self):
        self._state = {"objects": [], "constraints": [], "relations": []}

    def load_world_from_json(self, state):
        self._state = copy.deepcopy(state)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    # Build into real G2 out dir once for integration checks; also ensure fresh
    return build_benchmark(out_dir=_OUT, repetitions=3)


def test_clean_trees_succeed():
    trees = load_clean_trees()
    for key, info in trees.items():
        r = run_kios_skeleton(
            deep_copy_tree(info["tree"]),
            deep_copy_world(info["world"]),
            loop_max=60,
            exclude_node_types=["target"],
        )
        assert r.result == "success", key


def test_twelve_scenarios_defined():
    assert len(scenario_specs()) == 12


def test_chair_is_holdout(built):
    assert built["manifest"]["holdout_tree"] == "G2_TREE_CHAIR"
    chair = [a for a in built["accepted"] if a["tree"] == "CHAIR"]
    assert len(chair) == 4
    assert all(a["holdout"] for a in chair)


def test_all_accepted_fail_faulty(built):
    assert built["manifest"]["n_accepted"] == 12
    for a in built["accepted"]:
        assert a["clean_success"]
        assert a["faulty_failure"]
        assert a["deterministic"]
        assert "success" not in a["faulty_results"]


def test_runtime_oracle_separation(built):
    runtime = _OUT / "runtime"
    oracle = _OUT / "oracle"
    for sid in built["manifest"]["scenario_ids"]:
        rp = json.loads((runtime / f"{sid}.json").read_text())
        assert "run_id" in rp
        assert_no_leakage(rp)
        op = json.loads((oracle / f"{sid}_ground_truth.json").read_text())
        assert "expected_causal_variable" in op
        assert "fault_family" in op


def test_leakage_detector_catches_oracle_key():
    with pytest.raises(AssertionError):
        assert_no_leakage({"expected_causal_variable": "x"})


def test_corrected_predicate_removal_preserves_unrelated():
    state = {
        "objects": [],
        "constraints": [],
        "relations": [
            {"source": "left_hand", "name": "hold", "target": "outwardgripper"},
            {"source": "outwardgripper", "name": "hold", "target": "gear2"},
            {"source": "a", "name": "is_inserted_to", "target": "b"},
        ],
    }
    w = _WorldStub(state)
    apply_remove_predicate_fault(
        w, "hold(outwardgripper, gear2)", fidelity="corrected"
    )
    rels = w.get_world_to_json()["relations"]
    assert {"source": "left_hand", "name": "hold", "target": "outwardgripper"} in rels
    assert {"source": "a", "name": "is_inserted_to", "target": "b"} in rels
    assert not any(
        r.get("source") == "outwardgripper" and r.get("target") == "gear2" for r in rels
    )


def test_delete_subtree_immutable_original():
    trees = load_clean_trees()
    info = trees["CHAIR"]
    orig_fp = json.dumps(info["tree"], sort_keys=True)
    mt, mw, meta = delete_subtree(
        info["tree"],
        info["world"],
        match_name_contains="selector: put_down(left_hand, defaultgripper, chairleg1)",
    )
    assert json.dumps(info["tree"], sort_keys=True) == orig_fp
    assert meta["removed_name"]


def test_param_mutation_scoped_to_subtree():
    trees = load_clean_trees()
    info = trees["PLACE"]
    mt, mw, meta = substitute_param(
        info["tree"],
        info["world"],
        find="outwardgripper",
        replace="parallelgripper",
        subtree_name_contains="selector: pick_up(left_hand, outwardgripper, lampshade)",
        first_only=False,
    )
    # change_tool branch should still mention outwardgripper as destination tool
    blob = json.dumps(mt)
    assert "change_tool(left_hand, inwardgripper, outwardgripper)" in blob
    assert "pick_up(left_hand, parallelgripper, lampshade)" in blob
    assert meta["changed_names"]


def test_manifest_stable_fields(built):
    m = built["manifest"]
    assert m["benchmark_version"] == BENCHMARK_VERSION
    assert m["btrace_not_used_for_selection"] is True
    assert m["kios_repair_not_run"] is True
    assert m["predicate_removal_fidelity"] == "corrected"
    assert m["registry_mode"] == "CATALOGUE_ONLY"


def test_reordering_is_new_family(built):
    reorder = [a for a in built["accepted"] if a["neutral_id"] == "g2_chair_04"]
    assert reorder and reorder[0]["family_label"] == "NEW_FAMILY_NEW_TREE"
