"""Static isolation checks for the additive-only HeRoSwarm demo package."""

from __future__ import annotations

import ast
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
_DEMO = Path(__file__).resolve().parents[1]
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


def test_hero_demo_runtime_does_not_import_kios_or_mios() -> None:
    """Stage scripts must stay off the MIOS/KIOS robot stack."""
    hits: list[str] = []
    for path in (
        _DEMO / "stage1_hero_clean_sequence.py",
        _DEMO / "stage2_faulty_sequence.py",
        _DEMO / "stage3_capture_faulty_run.py",
        _DEMO / "stage4_diagnose_from_capture.py",
        _DEMO / "stage5_apply_repair.py",
        _DEMO / "stage6_execute_repaired.py",
    ):
        if not path.is_file():
            continue
        for module in _imports(path):
            top = module.split(".", 1)[0]
            if top in {"kios", "mock_mios"} or top.startswith("kios_"):
                hits.append(f"{path.name}:{module}")
    assert hits == [], f"stage scripts import KIOS/MIOS: {hits}"


def test_existing_code_does_not_import_hero_swarm_demo() -> None:
    hits: list[str] = []
    for path in _python_files(_ROOT):
        if _DEMO in path.parents or path == _DEMO:
            continue
        for module in _imports(path):
            if (
                module == "hero_swarm_demo"
                or module.startswith("hero_swarm_demo.")
                or module == "coral_pipeline.hero_swarm_demo"
                or module.startswith("coral_pipeline.hero_swarm_demo.")
            ):
                hits.append(f"{path.relative_to(_ROOT)}:{module}")
    assert hits == [], f"existing code imports hero_swarm_demo: {hits}"
