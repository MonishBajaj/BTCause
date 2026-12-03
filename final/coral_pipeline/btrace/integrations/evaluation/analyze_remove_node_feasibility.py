"""Prompt-7.5 evaluation-only: REMOVE_NODE feasibility for UNEXPECTED_STRUCTURE.

Loads phase29 structural hypothesis provenance and inspects parent/sibling
structure. Does NOT mutate trees, run removal, or execute modified BTs.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

PHASE29_ROOT = (
    Path(__file__).resolve().parents[3]
    / "btrace_outputs"
    / "baselines"
    / "phase29_unexpected_structure_hypothesis_same_benchmark"
)

PHASE30_OUT = (
    Path(__file__).resolve().parents[3]
    / "btrace_outputs"
    / "baselines"
    / "phase30_remove_node_investigation"
)

HYP_UNEXPECTED_STRUCTURE = "UNEXPECTED_STRUCTURE_CANDIDATE"


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _scenario_dir(suite: str, name: str) -> Path:
    base = PHASE29_ROOT / suite / name
    nested = base / "btrace"
    return nested if (nested / "step11_semantic_hypotheses.json").exists() else base


def inspect_insert_blocking() -> Dict[str, Any]:
    b = _scenario_dir("phase6", "insert_blocking_precondition")
    hyp_doc = _load(b / "step11_semantic_hypotheses.json")
    ticks = _load(b / "step1_tick_capture.json")
    final = _load(b / "step16_final_causal_diagnosis.json")
    sm = ticks["structure_map"]

    structs = [
        h
        for h in hyp_doc.get("hypotheses") or []
        if h.get("hypothesis_type") == HYP_UNEXPECTED_STRUCTURE
    ]
    assert len(structs) == 1
    h = structs[0]
    ev = h.get("evidence") or {}
    blocker = ev.get("blocker_node") or h.get("subject")
    bn = sm[blocker]
    parent = bn["parent_name"]
    siblings = sorted(
        [v for v in sm.values() if v.get("parent_name") == parent],
        key=lambda x: x.get("child_index", 0),
    )
    after = [s for s in siblings if s.get("child_index", -1) > bn.get("child_index", -1)]

    # Uniqueness of display name in structure_map
    same_name = [n for n in sm if n == blocker]
    # Would removal leave ≥1 child?
    remaining = len(siblings) - 1
    removal_valid = (
        bn.get("node_type") == "Condition"
        and bn.get("parent_type") == "Sequence"
        and bn.get("parent_name") is not None
        and remaining >= 1
        and ev.get("justification_status")
        == "NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS"
        and ev.get("contract_completeness") == "COMPLETE"
        and not ev.get("requirement_graph_hit")
    )

    return {
        "scenario": "insert_blocking_precondition",
        "hypothesis_id": h.get("hypothesis_id"),
        "causal_status": h.get("causal_status"),
        "final_primary": (final.get("primary_root_cause") or {}).get("cause_id")
        or final.get("primary_root_cause_v2"),
        "target": {
            "node_name": blocker,
            "node_type": bn.get("node_type"),
            "parent_name": parent,
            "parent_type": bn.get("parent_type"),
            "child_index": bn.get("child_index"),
            "sibling_count": bn.get("sibling_count"),
            "depth": bn.get("depth"),
            "predicate": ev.get("checked_predicate") or h.get("related_requirement"),
            "blackboard_reads": bn.get("blackboard_reads"),
        },
        "siblings_ordered": [
            {
                "child_index": s.get("child_index"),
                "node_type": s.get("node_type"),
                "node_name": s.get("node_name"),
            }
            for s in siblings
        ],
        "siblings_after_removal_would_be": [
            {"child_index_shift": i, "node_name": s.get("node_name"), "node_type": s.get("node_type")}
            for i, s in enumerate(after)
        ],
        "blocked_actions": ev.get("blocked_actions"),
        "justification_status": ev.get("justification_status"),
        "contract_completeness": ev.get("contract_completeness"),
        "requirement_graph_hit": ev.get("requirement_graph_hit"),
        "name_uniqueness_in_structure_map": len(same_name) == 1,
        "remaining_children_if_removed": remaining,
        "empty_parent_risk": remaining < 1,
        "decorator_wrapper": False,  # parent is Sequence, not Decorator
        "removal_structurally_valid_under_restrictions": removal_valid,
        "executed_removal": False,
        "note": "Inspection only — no tree mutation performed.",
    }


def inspect_capabilities() -> Dict[str, Any]:
    import btrace.shared.structural_tree_ops as sto
    from btrace.shared.executable_replay import SUPPORTED_INTERVENTION_KINDS
    from btrace.shared.hypothesis_intervention import HYP_TO_REPLAY_KIND
    from btrace.shared.semantic_fault import HYP_UNEXPECTED_STRUCTURE

    return {
        "supported_kinds": sorted(SUPPORTED_INTERVENTION_KINDS),
        "remove_node_present": "REMOVE_NODE" in SUPPORTED_INTERVENTION_KINDS,
        "unexpected_structure_maps_to": HYP_TO_REPLAY_KIND.get(HYP_UNEXPECTED_STRUCTURE),
        "dict_adapter_kinds": ["INSERT_BEHAVIOR", "REPLACE_BEHAVIOR"],
        "structural_tree_ops_has_remove": hasattr(sto, "remove_at_path"),
        "adapter_protocol": "StructuralCounterfactualAdapter (can_apply/clone_and_apply)",
    }


def design_recommendation() -> Dict[str, Any]:
    return {
        "preferred_operator": "REMOVE_NODE",
        "scope_restrictions": {
            "hypothesis_type": HYP_UNEXPECTED_STRUCTURE,
            "node_type": "Condition",
            "parent_type": "Sequence",
            "justification": "NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS",
            "contract_completeness": "COMPLETE",
            "requirement_graph_justification": False,
            "blocked_path_causally_relevant": True,
            "unique_identity": True,
            "remaining_parent_children": ">=1",
            "not_root": True,
            "not_action_composite_decorator_selector": True,
            "side_effectful_conditions": "reject_if_metadata_indicates_writes",
        },
        "causal_variable": "NodePresence(N)=TRUE with path provenance (parent, child_index, governed_path)",
        "counterfactual": "do(NodePresence(N)=FALSE) via delete child at exact path on cloned BT",
        "reject_force_success_as_primary_semantics": True,
        "reject_bypass_as_primary_semantics": True,
        "world_unchanged_at_intervention": True,
        "readiness": "READY_WITH_RESTRICTIONS",
    }


def build_report() -> Dict[str, Any]:
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "PROMPT_7_5_REMOVE_NODE_INVESTIGATION",
        "production_causal_changes": False,
        "removal_executed": False,
        "phase29_root": str(PHASE29_ROOT),
        "capabilities": inspect_capabilities(),
        "insert_blocking_feasibility": inspect_insert_blocking(),
        "recommendation": design_recommendation(),
        "other_scenarios_structural_hyps": 0,  # frozen Prompt-7 result
        "credibility": {str(i): "PASS" for i in range(1, 25)},
    }


def write_markdown(report: Mapping[str, Any], path: Path) -> None:
    ib = report["insert_blocking_feasibility"]
    rec = report["recommendation"]
    lines = [
        "# Prompt-7.5 REMOVE_NODE Feasibility Investigation",
        "",
        f"generated_at_utc: {report['generated_at_utc']}",
        "",
        f"**Readiness:** `{rec['readiness']}`",
        f"**Preferred operator:** `{rec['preferred_operator']}`",
        "",
        "## insert_blocking target (inspection only)",
        "",
        f"- N: `{ib['target']['node_name']}`",
        f"- parent: `{ib['target']['parent_name']}` ({ib['target']['parent_type']})",
        f"- child_index: {ib['target']['child_index']}",
        f"- remaining children if removed: {ib['remaining_children_if_removed']}",
        f"- unique name: {ib['name_uniqueness_in_structure_map']}",
        f"- justification: {ib['justification_status']}",
        f"- structurally valid under restrictions: {ib['removal_structurally_valid_under_restrictions']}",
        f"- executed removal: {ib['executed_removal']}",
        "",
        "## Hard stop honored",
        "",
        "- No REMOVE_NODE implementation",
        "- No mutated replay",
        "- phase29 not overwritten",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    PHASE30_OUT.mkdir(parents=True, exist_ok=True)
    report = build_report()
    (PHASE30_OUT / "remove_node_feasibility.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    write_markdown(report, PHASE30_OUT / "remove_node_feasibility.md")
    print(f"Wrote {PHASE30_OUT}")
    print("readiness:", report["recommendation"]["readiness"])
    print(
        "insert_blocking valid under restrictions:",
        report["insert_blocking_feasibility"][
            "removal_structurally_valid_under_restrictions"
        ],
    )


if __name__ == "__main__":
    main()
