"""Prompt-7.5 characterization artifacts + Prompt-8 implementation regression."""

from __future__ import annotations

from btrace.integrations.evaluation.analyze_remove_node_feasibility import (
    build_report,
    inspect_insert_blocking,
)
from btrace.shared.executable_replay import INT_REMOVE_NODE, SUPPORTED_INTERVENTION_KINDS, ReplayIntervention
from btrace.shared.hypothesis_intervention import HYP_TO_REPLAY_KIND
from btrace.shared.semantic_fault import HYP_UNEXPECTED_STRUCTURE
from btrace.shared.structural_tree_ops import DictStructuralAdapter, remove_at_path


def test_remove_node_implemented_in_prompt8() -> None:
    assert INT_REMOVE_NODE in SUPPORTED_INTERVENTION_KINDS
    assert HYP_TO_REPLAY_KIND[HYP_UNEXPECTED_STRUCTURE] == INT_REMOVE_NODE
    assert remove_at_path is not None


def test_dict_adapter_accepts_remove() -> None:
    adapter = DictStructuralAdapter()
    assert adapter.can_apply(
        ReplayIntervention(kind=INT_REMOVE_NODE, subject="precondition: p")
    )


def test_insert_blocking_inspection_valid_under_restrictions() -> None:
    info = inspect_insert_blocking()
    assert info["executed_removal"] is False
    assert info["target"]["node_type"] == "Condition"
    assert info["target"]["parent_type"] == "Sequence"
    assert info["target"]["child_index"] == 0
    assert info["remaining_children_if_removed"] == 3
    assert info["name_uniqueness_in_structure_map"] is True
    assert info["justification_status"] == "NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS"
    assert info["removal_structurally_valid_under_restrictions"] is True


def test_build_report_readiness_historical() -> None:
    """phase30 investigation artifact remains READY_WITH_RESTRICTIONS (pre-execution)."""
    report = build_report()
    assert report["recommendation"]["readiness"] == "READY_WITH_RESTRICTIONS"
    assert report["recommendation"]["preferred_operator"] == "REMOVE_NODE"
    assert report["removal_executed"] is False
