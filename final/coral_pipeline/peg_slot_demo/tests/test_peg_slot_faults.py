"""Offline tests for peg/slot base + Faults #1 / #2 / #4 / #5."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_DEMO = Path(__file__).resolve().parents[1]
_CORAL = _DEMO.parent
_REPO = _CORAL.parent
_KIOS = _REPO / "kios-main" / "kios_bt_planning"
for p in (_CORAL, _KIOS, _DEMO.parent):  # coral on path for peg_slot_demo package
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

pytest.importorskip("kios_bt.behavior_nodes")
pytest.importorskip("py_trees")

import py_trees  # noqa: E402

py_trees.logging.level = py_trees.logging.Level.ERROR

from peg_slot_demo.base_tree import (  # noqa: E402
    CHANGE_TOOL_SELECTOR,
    FAULT5_TOOL,
    HOLD_PEGGRIPPER,
    INSERT_ACTION,
    SEATING_CHECK_NODE,
    SEATING_CONFIRMED,
    START_TOOL,
    build_clean_tree,
    make_clean_world,
    run_clean,
)
from peg_slot_demo.contracts import (  # noqa: E402
    contract_map,
    seating_check_contract,
)
from peg_slot_demo.faults import (  # noqa: E402
    GT_FAULT1,
    GT_FAULT2,
    GT_FAULT4,
    GT_FAULT5,
    build_fault1_tree,
    build_fault2_tree,
    build_fault5_world,
    run_fault1,
    run_fault2,
    run_fault4,
    run_fault5,
    verify_all,
)


def test_clean_base_succeeds_and_inserts_all_three():
    run = run_clean()
    assert run.result == "success"
    inserted = {
        (r["source"], r["target"])
        for r in run.world_state.get("relations", [])
        if r.get("name") == "is_inserted_to"
    }
    assert inserted == {
        ("peg_red", "slot_red"),
        ("peg_blue", "slot_blue"),
        ("peg_green", "slot_green"),
    }


def test_fault1_fails_at_seating_confirmed_after_red_blue():
    run = run_fault1()
    assert run.result == "failure"
    name = (run.final_node or {}).get("name", "")
    assert GT_FAULT1.expected_final_node_substr in name
    assert SEATING_CHECK_NODE in name or SEATING_CONFIRMED in name
    # Prior insertions genuinely landed.
    inserted = {
        (r["source"], r["target"])
        for r in run.world_state.get("relations", [])
        if r.get("name") == "is_inserted_to"
    }
    assert ("peg_red", "slot_red") in inserted
    assert ("peg_blue", "slot_blue") in inserted
    assert ("peg_green", "slot_green") not in inserted


def test_fault1_tree_contains_orphan_and_no_provider_in_contracts():
    tree = build_fault1_tree()
    blob = str(tree)
    assert SEATING_CHECK_NODE in blob
    cmap = contract_map(include_seating_check=True)
    providers = [
        c
        for c in cmap.values()
        if any(SEATING_CONFIRMED in str(e.key) for e in c.provides)
    ]
    assert providers == []
    assert seating_check_contract().requires[0].key == SEATING_CONFIRMED


def test_fault2_deletes_change_tool_fails_at_hold_peggripper():
    tree = build_fault2_tree()
    assert CHANGE_TOOL_SELECTOR not in str(tree)
    assert CHANGE_TOOL_SELECTOR in str(build_clean_tree())
    run = run_fault2()
    assert run.result == "failure"
    name = (run.final_node or {}).get("name", "")
    assert GT_FAULT2.expected_final_node_substr in name
    assert HOLD_PEGGRIPPER in name
    # No pegs inserted — equip never happened.
    inserted = {
        (r["source"], r["target"])
        for r in run.world_state.get("relations", [])
        if r.get("name") == "is_inserted_to"
    }
    assert inserted == set()


def test_fault3_wrong_slot_timeouts_and_commits_slot_blue():
    from peg_slot_demo.base_tree import (
        FAULT3_INSERT_NODE,
        FAULT3_WRONG_SLOT,
        GOAL_INSERTED_RED,
    )
    from peg_slot_demo.faults import GT_FAULT3, build_fault3_tree, run_fault3

    tree = build_fault3_tree()
    assert FAULT3_INSERT_NODE in str(tree)
    assert GOAL_INSERTED_RED in str(tree)  # lasting goal unchanged
    assert "action: insert(left_hand, peggripper, peg_red, slot_red)" not in str(tree)
    run = run_fault3()
    assert run.result == "timeout"
    inserted = {
        (r["source"], r["target"])
        for r in run.world_state.get("relations", [])
        if r.get("name") == "is_inserted_to"
    }
    assert ("peg_red", FAULT3_WRONG_SLOT) in inserted
    assert ("peg_red", "slot_red") not in inserted
    assert GT_FAULT3.taxonomy_family == "PARAMETER_GROUNDING"


def test_fault4_block_action_fails_at_blue_insert():
    run = run_fault4()
    assert run.result == "failure"
    name = (run.final_node or {}).get("name", "")
    assert INSERT_ACTION["blue"] in name
    assert GT_FAULT4.expected_final_node_substr in name
    inserted = {
        (r["source"], r["target"])
        for r in run.world_state.get("relations", [])
        if r.get("name") == "is_inserted_to"
    }
    assert ("peg_red", "slot_red") in inserted
    assert ("peg_blue", "slot_blue") not in inserted


def test_fault5_wrong_tool_fails_at_tick_1():
    run = run_fault5()
    assert run.result == "failure"
    assert run.tick_count == 1
    name = (run.final_node or {}).get("name", "")
    assert GT_FAULT5.expected_final_node_substr in name
    # World really starts wrong (not the equip source tool).
    holds = [
        r
        for r in build_fault5_world()["relations"]
        if r.get("name") == "hold" and r.get("source") == "left_hand"
    ]
    assert holds == [
        {"source": "left_hand", "name": "hold", "target": FAULT5_TOOL}
    ]
    assert FAULT5_TOOL != START_TOOL


def test_verify_all_passes():
    report = verify_all()
    assert report["all_passed"], report["checks"]


def test_clean_tree_has_no_seating_check():
    assert SEATING_CHECK_NODE not in str(build_clean_tree())
    assert SEATING_CONFIRMED not in str(make_clean_world())
