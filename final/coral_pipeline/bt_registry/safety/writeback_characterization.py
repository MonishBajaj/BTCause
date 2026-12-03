"""Characterization of Registry diagnostic writeback (R1 quarantine).

Where written
    bt_registry.feedback.writeback.record_execution_result
    → store.api.append_execution_with_optional_diagnostic
    → ExperienceRecord (outcome only)
    → DiagnosticAnnotation.root_cause (quarantined; trust FORBIDDEN_CAUSAL)

Compatibility view
    BTCard.execution_history[*].root_cause is a NON-AUTHORITATIVE projection
    assembled from DiagnosticAnnotation for legacy callers.

Where readable (reporting only)
    store.api.list_diagnostics
    load_document(...).diagnostics
    BTCard façade projection (compatibility)

Does retrieval use it?
    NO. find_best_match / score_candidate / historical_score use only:
        goal_predicates, key_objects, domain_id, success_rate (derived),
        execution_history length (tie-break), bt_id —
        never DiagnosticAnnotation.root_cause / ExecutionRecord.root_cause.

Does BTRACE consume it?
    NO. coral_pipeline/btrace causal core has zero imports of bt_registry.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any, Dict, List, Set

_CORAL = Path(__file__).resolve().parents[2]
_BTRACE = _CORAL / "btrace"
_REGISTRY = _CORAL / "bt_registry"


def writeback_characterization() -> Dict[str, Any]:
    return {
        "write_site": "bt_registry.feedback.writeback.record_execution_result",
        "experience_field": "ExperienceRecord.outcome",
        "diagnostic_field": "DiagnosticAnnotation.root_cause",
        "compatibility_view": "ExecutionRecord.root_cause (non-authoritative)",
        "source": "mission_explanation.root_cause.node_name (BTRACE explanation dict)",
        "read_sites_reporting": [
            "bt_registry.store.api.list_diagnostics",
            "bt_registry.store.registry_store.load_document",
        ],
        "used_by_retrieval": False,
        "retrieval_uses": [
            "goal_predicates (Jaccard)",
            "key_objects (scene filter)",
            "domain_id (hard filter when query domain known)",
            "success_rate / historical_score (derived from experience outcomes)",
            "execution_history length (tie-break)",
            "bt_id (tie-break)",
        ],
        "consumed_by_btrace_causal_core": False,
        "quarantine_status": "QUARANTINED_AS_DIAGNOSTIC_ANNOTATION",
        "r1_policy": (
            "diagnostic root_cause is reporting/history only; forbidden in causal "
            "decision payloads and retrieval scoring"
        ),
    }


def python_files_under(root: Path) -> List[Path]:
    return sorted(p for p in root.rglob("*.py") if "__pycache__" not in p.parts)


def imported_modules_in_file(path: Path) -> Set[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:
        return set()
    names: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                names.add(node.module.split(".")[0])
    return names


def btrace_imports_bt_registry() -> List[str]:
    hits: List[str] = []
    for path in python_files_under(_BTRACE):
        mods = imported_modules_in_file(path)
        if "bt_registry" in mods:
            hits.append(str(path.relative_to(_CORAL)))
    return hits


def causal_core_imports_bt_registry() -> List[str]:
    roots = [
        _BTRACE / "shared",
        _BTRACE / "runner.py",
        _BTRACE / "step1_tick_capture",
        _BTRACE / "step2_temporal_analysis",
        _BTRACE / "step3_causal_graph",
        _BTRACE / "step4_causality_testing",
        _BTRACE / "step5_explanation",
        _BTRACE / "step6_merit",
    ]
    hits: List[str] = []
    for root in roots:
        paths = [root] if root.is_file() else python_files_under(root)
        for path in paths:
            if "bt_registry" in imported_modules_in_file(path):
                hits.append(str(path.relative_to(_CORAL)))
    return hits


def matching_reads_root_cause_field() -> bool:
    """Static check: structural matching source must not reference root_cause."""
    path = _REGISTRY / "matching" / "structural.py"
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        stripped = line.split("#", 1)[0]
        if "root_cause" in stripped:
            return True
    return False


def retriever_reads_root_cause_field() -> bool:
    path = _REGISTRY / "retriever.py"
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        stripped = line.split("#", 1)[0]
        if "root_cause" in stripped:
            return True
    return False
