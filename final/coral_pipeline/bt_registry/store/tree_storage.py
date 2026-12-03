"""Representation-neutral artifact storage (BTML + KIOS JSON)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Tuple
from uuid import uuid4

from bt_registry.shared.plan_schema import (
    EXPECTED_EXTENSIONS,
    REPRESENTATION_BTML,
    REPRESENTATION_KIOS_JSON,
    REPRESENTATION_TYPES,
)
from bt_registry.shared.validation import RegistryValidationError, validate_representation_path


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _canonical_json_text(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def extension_for_representation(representation_type: str) -> str:
    if representation_type not in REPRESENTATION_TYPES:
        raise RegistryValidationError(f"unknown representation_type: {representation_type}")
    return EXPECTED_EXTENSIONS[representation_type][0]


def save_tree_to_library(
    btml_text: str,
    trees_dir: str,
    *,
    use_content_hash: bool = True,
) -> tuple[str, str]:
    """Persist BTML into directory-backed storage.

    Returns ``(bt_id, saved_path)``.
    """
    return save_artifact_to_library(
        btml_text,
        trees_dir,
        representation_type=REPRESENTATION_BTML,
        use_content_hash=use_content_hash,
    )


def save_artifact_to_library(
    content: str,
    trees_dir: str,
    *,
    representation_type: str,
    use_content_hash: bool = True,
    artifact_id: str | None = None,
) -> tuple[str, str]:
    """Persist a tree artifact (BTML text or JSON text) to ``trees_dir``.

    Returns ``(artifact_id, saved_path)``.
    """
    if representation_type not in REPRESENTATION_TYPES:
        raise RegistryValidationError(f"unknown representation_type: {representation_type}")
    out_dir = Path(trees_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = extension_for_representation(representation_type)
    aid = artifact_id or (_content_hash(content) if use_content_hash else uuid4().hex)
    out_path = out_dir / f"{aid}{ext}"
    validate_representation_path(representation_type, str(out_path))
    if not out_path.exists():
        out_path.write_text(content, encoding="utf-8")
    return aid, str(out_path.resolve())


def save_kios_json_to_library(
    tree: Mapping[str, Any],
    trees_dir: str,
    *,
    use_content_hash: bool = True,
) -> tuple[str, str]:
    """Persist a KIOS behavior-tree JSON dict. Returns ``(artifact_id, path)``."""
    text = _canonical_json_text(tree)
    artifact_id, path = save_artifact_to_library(
        text,
        trees_dir,
        representation_type=REPRESENTATION_KIOS_JSON,
        use_content_hash=use_content_hash,
    )
    return artifact_id, path


def load_artifact_text(artifact_path: str) -> str:
    path = Path(artifact_path)
    if not path.is_file():
        raise FileNotFoundError(f"artifact not found: {artifact_path}")
    return path.read_text(encoding="utf-8")


def load_kios_json_artifact(artifact_path: str) -> dict[str, Any]:
    """Load a KIOS JSON tree artifact. Does not invoke BTML parsers."""
    return json.loads(load_artifact_text(artifact_path))


def artifact_metadata(artifact_path: str) -> dict[str, Any]:
    """Lightweight on-disk metadata (no parser invocation)."""
    path = Path(artifact_path)
    if not path.is_file():
        raise FileNotFoundError(f"artifact not found: {artifact_path}")
    text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    rep = REPRESENTATION_KIOS_JSON if suffix == ".json" else REPRESENTATION_BTML
    if rep == REPRESENTATION_KIOS_JSON:
        content_hash = stable_artifact_hash(
            representation_type=REPRESENTATION_KIOS_JSON, content=text
        )
    else:
        content_hash = stable_artifact_hash(
            representation_type=REPRESENTATION_BTML, content=text
        )
    return {
        "artifact_path": str(path.resolve()),
        "representation_type": rep,
        "extension": suffix,
        "byte_size": path.stat().st_size,
        "content_hash": content_hash,
    }


def stable_artifact_hash(
    *,
    representation_type: str,
    content: str | None = None,
    tree: Mapping[str, Any] | None = None,
) -> str:
    """Stable content hash for registry plan ``artifact_hash`` field."""
    if representation_type == REPRESENTATION_KIOS_JSON:
        if tree is None and content is None:
            raise ValueError("tree or content required for KIOS_JSON hash")
        blob = content if content is not None else _canonical_json_text(tree)
    else:
        if content is None:
            raise ValueError("content required for BTML hash")
        blob = content
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()
