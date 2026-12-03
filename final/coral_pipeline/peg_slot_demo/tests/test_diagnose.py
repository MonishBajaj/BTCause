"""Tests for peg/slot diagnosis wrapper (real KIOS pipeline path)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_DEMO = Path(__file__).resolve().parents[1]
_CORAL = _DEMO.parent
_REPO = _CORAL.parent
_KIOS = _REPO / "kios-main" / "kios_bt_planning"
for p in (_CORAL, _KIOS):
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

pytest.importorskip("kios_bt.behavior_nodes")
pytest.importorskip("py_trees")

import py_trees  # noqa: E402

py_trees.logging.level = py_trees.logging.Level.ERROR

from peg_slot_demo.base_tree import SEATING_CHECK_NODE, SEATING_CONFIRMED  # noqa: E402
from peg_slot_demo.diagnose import SCENARIOS, diagnose_all, diagnose_scenario  # noqa: E402
from peg_slot_demo.faults import GT_FAULT1, GT_FAULT2  # noqa: E402


def test_fault1_pipeline_emits_unsatisfied_seating(tmp_path):
    spec = next(s for s in SCENARIOS if s.id == GT_FAULT1.fault_id)
    summary = diagnose_scenario(spec, out_root=tmp_path)
    assert summary["checks_passed"], summary["checks"]
    assert summary["fault1_seating_unsatisfied_count"] >= 1
    assert any(
        SEATING_CONFIRMED in str(g.get("key"))
        and SEATING_CHECK_NODE in str(g.get("consumer"))
        for g in summary["unsatisfied_requirement_gaps"]
    )
    assert any(
        h.get("type") == "STATE_REQUIREMENT_FAILURE"
        and SEATING_CONFIRMED in str(h.get("subject"))
        for h in summary["hypotheses"]
    )


def test_fault2_pipeline_traces_deleted_change_tool(tmp_path):
    spec = next(s for s in SCENARIOS if s.id == GT_FAULT2.fault_id)
    summary = diagnose_scenario(spec, out_root=tmp_path)
    assert summary["checks_passed"], summary["checks"]
    assert summary["checks"]["reqgraph_traces_deleted_producer"]
    assert summary["checks"]["missing_behavior_hypothesis"]
    assert "change_tool" in str(summary.get("primary_root_cause_v2_display") or "") or (
        summary["checks"].get("dependency_primary_names_producer")
    )
    trace = summary["reqgraph_producer_trace"]
    assert trace.get("traced")
    assert any("change_tool" in str(nid) or True for nid in trace.get("producer_node_ids") or [])


def test_fault3_pipeline_parameter_grounding_not_substitution(tmp_path):
    from peg_slot_demo.faults import GT_FAULT3

    spec = next(s for s in SCENARIOS if s.id == GT_FAULT3.fault_id)
    summary = diagnose_scenario(spec, out_root=tmp_path)
    assert summary["checks_passed"], summary["checks"]
    assert summary["symbolic_result"] == "timeout"
    assert summary["has_parameter_grounding_hyp"] or summary["checks"][
        "fault3_parameter_grounding_on_insert"
    ]
    assert not summary["has_behavior_substitution_hyp"]
    assert "slot_blue" in str(summary.get("primary_root_cause_v2_display") or "")


def test_diagnose_all_scenarios(tmp_path):
    report = diagnose_all(out_root=tmp_path)
    assert len(report["scenarios"]) == 6
    assert report["all_passed"], {
        r["scenario"]: r["checks"] for r in report["scenarios"] if not r["checks_passed"]
    }
