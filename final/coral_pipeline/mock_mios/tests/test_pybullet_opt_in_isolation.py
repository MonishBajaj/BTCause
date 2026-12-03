"""The PyBullet extension must remain opt-in from the original stub."""

from __future__ import annotations

import ast
from pathlib import Path

_PACKAGE = Path(__file__).resolve().parents[1]


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def test_original_stub_does_not_import_pybullet_backend() -> None:
    original_files = (
        _PACKAGE / "__init__.py",
        _PACKAGE / "server.py",
        _PACKAGE / "run_mock_mios.py",
    )
    hits = {
        f"{path.name}:{module}"
        for path in original_files
        for module in _imports(path)
        if "pybullet" in module
    }
    assert hits == set()


def test_pybullet_launcher_is_guarded_by_main() -> None:
    launcher = (_PACKAGE / "run_pybullet_mios.py").read_text(encoding="utf-8")
    assert 'if __name__ == "__main__":' in launcher
