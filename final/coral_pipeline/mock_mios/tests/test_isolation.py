"""Static isolation checks for the additive-only mock MIOS package."""

from __future__ import annotations

import ast
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
_MOCK_MIOS = Path(__file__).resolve().parents[1]
_IGNORED_PARTS = {
    ".git",
    ".pytest_cache",
    ".venv",
    ".venv311",
    ".venv_e2e",
    ".venv_btpg",
    "__pycache__",
    "venv",
}


def _python_files(root: Path):
    for path in root.rglob("*.py"):
        if not any(part in _IGNORED_PARTS for part in path.parts):
            yield path


def _imports(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    except (SyntaxError, UnicodeDecodeError):
        return []
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def test_mock_mios_does_not_import_kios_or_btrace() -> None:
    hits: list[str] = []
    for path in _python_files(_MOCK_MIOS):
        for module in _imports(path):
            top_level = module.split(".", 1)[0]
            if top_level == "btrace" or top_level.startswith("kios_"):
                hits.append(f"{path.relative_to(_ROOT)}:{module}")
            if module == "coral_pipeline.btrace" or module.startswith(
                "coral_pipeline.btrace."
            ):
                hits.append(f"{path.relative_to(_ROOT)}:{module}")
    assert hits == [], f"mock_mios imports KIOS or btrace: {hits}"


def test_existing_code_does_not_import_mock_mios() -> None:
    hits: list[str] = []
    for path in _python_files(_ROOT):
        if _MOCK_MIOS in path.parents:
            continue
        for module in _imports(path):
            if (
                module == "mock_mios"
                or module.startswith("mock_mios.")
                or module == "coral_pipeline.mock_mios"
                or module.startswith("coral_pipeline.mock_mios.")
            ):
                hits.append(f"{path.relative_to(_ROOT)}:{module}")
    assert hits == [], f"existing code imports mock_mios: {hits}"
