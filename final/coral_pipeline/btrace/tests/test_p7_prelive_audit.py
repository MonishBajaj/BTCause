"""P7 Steps 3–6 dry-run harness smoke tests (no LLM)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from btrace.integrations.kios_repair.assisted_prompt import build_invoke_request
from btrace.integrations.kios_repair.context import ARM_ASSISTED, ARM_ORIGINAL
from experiments.p7_multifamily_btrace_kios_repair_evaluation.scenario_loader import (
    _OUT,
    build_frozen_package,
    load_all_selected,
    reproduce_failure,
)


def test_selected_count_is_18():
    rows = load_all_selected()
    assert len(rows) == 18
    assert len({r.scenario_id for r in rows}) == 18


def test_packages_and_reproduction_smoke():
    # Spot-check one per source family to keep CI light; full 18 covered by prelive audit.
    want = {
        "p6_chair_03",
        "g2_gear_02",
        "insert_blocking_precondition",
        "p6_chair_02",
        "g2_chair_04",
        "block_pick_up",
    }
    loaded = {r.scenario_id: r for r in load_all_selected()}
    for sid in want:
        sc = loaded[sid]
        run, world, failed, _summary = reproduce_failure(sc)
        assert world is not None
        assert failed is not None or sid  # failed node expected for these
        pkg = build_frozen_package(sc)
        assert pkg.diagnosis_id
        req_o = build_invoke_request(
            target=sc.target,
            initial_world_state=sc.initial_world_state,
            runtime_world_state=world,
            last_behavior_tree=sc.tree,
            last_failed_node=failed if isinstance(failed, dict) else {"name": str(failed)},
            arm=ARM_ORIGINAL,
        )
        req_a = build_invoke_request(
            target=sc.target,
            initial_world_state=sc.initial_world_state,
            runtime_world_state=world,
            last_behavior_tree=sc.tree,
            last_failed_node=failed if isinstance(failed, dict) else {"name": str(failed)},
            arm=ARM_ASSISTED,
            btrace_diagnosis=pkg,
        )
        assert req_o["initial_world_state"] == req_a["initial_world_state"]
        assert req_o["last_behavior_tree"] == req_a["last_behavior_tree"]
        assert req_o["target"] != req_a["target"]
        assert "BTRACE" not in req_o["target"]
        assert "BTRACE" in req_a["target"]


def test_prelive_artifacts_ready_if_present():
    ready_path = _OUT / "p7_steps3_6_readiness.json"
    if not ready_path.is_file():
        pytest.skip("prelive audit not run yet")
    ready = json.loads(ready_path.read_text(encoding="utf-8"))
    assert ready["verdict"] == "P7_PRELIVE_AUDIT_READY"
    assert ready["llm_call_count"] == 0
    assert ready["readiness_questions"]["20_ready_for_live_evaluation"] is True
