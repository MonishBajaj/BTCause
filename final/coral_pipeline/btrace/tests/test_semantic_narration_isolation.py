"""Isolation: causal core must not import semantic_narration (and vice versa).

Mirrors test_causal_core_does_not_import_bt_registry() from
test_registry_r0_safety_baseline.py — entirely new file; no edits to causal core.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import List, Set

_CORAL = Path(__file__).resolve().parents[2]
_BTRACE = _CORAL / "btrace"
_SEMANTIC_NARRATION = _CORAL / "semantic_narration"

# Same causal-core roots as bt_registry.safety.writeback_characterization.causal_core_imports_bt_registry
_CAUSAL_CORE_ROOTS = [
    _BTRACE / "shared",
    _BTRACE / "runner.py",
    _BTRACE / "step1_tick_capture",
    _BTRACE / "step2_temporal_analysis",
    _BTRACE / "step3_causal_graph",
    _BTRACE / "step4_causality_testing",
    _BTRACE / "step5_explanation",
    _BTRACE / "step6_merit",
]


def _python_files_under(root: Path) -> List[Path]:
    if root.is_file() and root.suffix == ".py":
        return [root]
    if not root.is_dir():
        return []
    return sorted(p for p in root.rglob("*.py") if p.is_file())


def _imported_top_levels(path: Path) -> Set[str]:
    """Return top-level imported module names (ast-walk; mirrors writeback_characterization)."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:
        return set()
    mods: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name.split(".", 1)[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                mods.add(node.module.split(".", 1)[0])
    return mods


def causal_core_imports_semantic_narration() -> List[str]:
    hits: List[str] = []
    for root in _CAUSAL_CORE_ROOTS:
        for path in _python_files_under(root):
            if "semantic_narration" in _imported_top_levels(path):
                hits.append(str(path.relative_to(_CORAL)))
    return hits


def semantic_narration_imports_causal_core() -> List[str]:
    """Assert zero imports FROM the causal core INTO the new package."""
    forbidden_prefixes = (
        "btrace.shared",
        "btrace.runner",
        "btrace.step1_tick_capture",
        "btrace.step2_temporal_analysis",
        "btrace.step3_causal_graph",
        "btrace.step4_causality_testing",
        "btrace.step5_explanation",
        "btrace.step6_merit",
    )
    hits: List[str] = []
    for path in _python_files_under(_SEMANTIC_NARRATION):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            modules: List[str] = []
            if isinstance(node, ast.Import):
                modules.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.append(node.module)
            for mod in modules:
                top = mod.split(".", 1)[0]
                if top in {"btrace"} and (
                    mod == "btrace"
                    or any(mod == p or mod.startswith(p + ".") for p in forbidden_prefixes)
                ):
                    # Allow nothing under causal-core roots; integrations are outside this check.
                    if any(mod == p or mod.startswith(p + ".") for p in forbidden_prefixes) or mod in {
                        "btrace.shared",
                        "btrace.runner",
                    }:
                        hits.append(f"{path.relative_to(_CORAL)}:{mod}")
                if mod.startswith("btrace.shared") or mod.startswith("btrace.step") or mod == "btrace.runner":
                    if f"{path.relative_to(_CORAL)}:{mod}" not in hits:
                        hits.append(f"{path.relative_to(_CORAL)}:{mod}")
    return hits


def test_causal_core_does_not_import_semantic_narration() -> None:
    hits = causal_core_imports_semantic_narration()
    assert hits == [], f"causal core imports semantic_narration: {hits}"
    # Hard isolation also requires the new package not to import causal-core modules.
    reverse = semantic_narration_imports_causal_core()
    assert reverse == [], f"semantic_narration imports causal core: {reverse}"
