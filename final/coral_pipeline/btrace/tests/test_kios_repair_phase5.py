"""Phase 5: blame-signal ablation (offline oracle path)."""

from __future__ import annotations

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

from experiments.kios_repair.ablation import run_ablation
from experiments.kios_repair.backends import get_backend
from experiments.kios_repair.blame import BLAME_ARMS, select_blame, select_perturbed_node
from experiments.kios_repair.catalogue import load_catalogue, materialize


def _kios_available() -> bool:
    try:
        from kios_bt.behavior_nodes import ActionNodeSim  # noqa: F401
        from kios_world.world_interface import WorldInterface  # noqa: F401
    except Exception:
        return False
    return True


requires_kios = pytest.mark.skipif(not _kios_available(), reason="kios not importable")


def test_get_backend_oracle_blame():
    assert get_backend("oracle_blame").name == "oracle_blame"


def test_select_blame_arms_differ_on_content():
    skeleton = {
        "name": "selector: root",
        "children": [
            {"name": "precondition: a", "summary": "a"},
            {"name": "precondition: b", "summary": "b"},
        ],
    }
    tip = {"name": "precondition: a", "summary": "a"}
    tip_sel = select_blame("tip", tip_node=tip, skeleton=skeleton)
    none_sel = select_blame("none", tip_node=tip, skeleton=skeleton)
    pert = select_blame("perturbed", tip_node=tip, skeleton=skeleton)
    btr = select_blame(
        "btrace",
        tip_node=tip,
        skeleton=skeleton,
        btrace_root_cause_name="precondition: b",
    )
    missing = select_blame(
        "btrace", tip_node=tip, skeleton=skeleton, btrace_root_cause_name=None
    )

    assert tip_sel.node["name"] == "precondition: a"
    assert none_sel.node is None and not none_sel.blame_available
    assert pert.node["name"] == "precondition: b"
    assert btr.node["name"] == "precondition: b" and btr.blame_available
    assert missing.node is None and not missing.blame_available


def test_perturbed_is_sibling():
    skeleton = {
        "name": "sequence: root",
        "children": [
            {"name": "action: x", "summary": "x"},
            {"name": "action: y", "summary": "y"},
        ],
    }
    tip = {"name": "action: x"}
    node = select_perturbed_node(skeleton, tip)
    assert node is not None
    assert node["name"] == "action: y"


@requires_kios
def test_ablation_identity_and_none_floor(tmp_path):
    import py_trees

    py_trees.logging.level = py_trees.logging.Level.ERROR
    scenarios = [
        s
        for s in load_catalogue()
        if s.id in ("insert_blocking_precondition", "wrong_initial_hold")
    ]
    matrix = run_ablation(
        scenarios=scenarios,
        backend=get_backend("oracle_blame"),
        max_attempts=3,
        loop_max=40,
        reps=1,
        btrace_out_dir=tmp_path / "btrace",
        validate_proposals=False,
    )
    assert matrix.identity_ok, matrix.identity_failures
    summary = matrix.as_dict()["summary"]
    assert summary["by_arm"]["none"]["converged"] == 0
    # These two scenarios have tip == ground_truth.
    assert summary["by_arm"]["tip"]["converged"] >= 1
    assert set(summary["by_arm"]) == set(BLAME_ARMS)
