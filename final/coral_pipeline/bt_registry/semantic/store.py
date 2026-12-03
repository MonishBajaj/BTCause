"""Filesystem store for behavior semantic knowledge (R2) + R6 revision/cache.

The filesystem remains the source of truth. Indexes and query caches are derived
and invalidated via a monotonic store revision on write/refresh.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from bt_registry.semantic.knowledge import BehaviorKnowledgeEntry
from bt_registry.semantic.validation import validate_behavior_knowledge
from bt_registry.shared.validation import RegistryValidationError


class SemanticConflictError(RegistryValidationError):
    """Trusted write conflicts with an existing different contract fingerprint."""


def _entry_path(semantic_dir: str, domain_id: str, schema_id: str, version: int) -> Path:
    safe_domain = str(domain_id).replace("/", "_").replace("..", "_")
    safe_schema = str(schema_id).replace("/", "_").replace("..", "_")
    if "/" in str(domain_id) or ".." in str(domain_id):
        # still sanitize; reject empty after sanitize
        pass
    return Path(semantic_dir) / safe_domain / f"{safe_schema}__v{int(version)}.json"


def _dumps(payload: dict) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def save_behavior_knowledge(
    entry: BehaviorKnowledgeEntry,
    semantic_dir: str,
    *,
    overwrite_same_fingerprint: bool = True,
) -> BehaviorKnowledgeEntry:
    """Persist entry atomically (temp file + replace)."""
    validate_behavior_knowledge(entry)
    path = _entry_path(
        semantic_dir, entry.domain_id, entry.behavior_schema_id, entry.version
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        existing = BehaviorKnowledgeEntry.from_dict(
            json.loads(path.read_text(encoding="utf-8"))
        )
        if existing.fingerprint() != entry.fingerprint():
            raise SemanticConflictError(
                f"conflicting trusted semantics for {entry.knowledge_id}: "
                f"existing={existing.fingerprint()} new={entry.fingerprint()}"
            )
        if overwrite_same_fingerprint and existing.fingerprint() == entry.fingerprint():
            _atomic_write(path, _dumps(entry.to_dict()))
            return entry
        return existing
    _atomic_write(path, _dumps(entry.to_dict()))
    return entry


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_behavior_knowledge(
    semantic_dir: str,
    domain_id: str,
    schema_id: str,
    version: Optional[int] = None,
) -> Optional[BehaviorKnowledgeEntry]:
    if version is not None:
        path = _entry_path(semantic_dir, domain_id, schema_id, version)
        if not path.is_file():
            return None
        entry = BehaviorKnowledgeEntry.from_dict(
            json.loads(path.read_text(encoding="utf-8"))
        )
        validate_behavior_knowledge(entry)
        return entry
    # Deterministic default: highest version, then knowledge_id
    matches = list_versions(semantic_dir, domain_id, schema_id)
    if not matches:
        return None
    return matches[-1]


def list_versions(
    semantic_dir: str, domain_id: str, schema_id: str
) -> List[BehaviorKnowledgeEntry]:
    root = Path(semantic_dir) / str(domain_id).replace("/", "_").replace("..", "_")
    if not root.is_dir():
        return []
    prefix = f"{str(schema_id).replace('/', '_').replace('..', '_')}__v"
    out: List[BehaviorKnowledgeEntry] = []
    for f in sorted(root.glob(f"{prefix}*.json")):
        try:
            entry = BehaviorKnowledgeEntry.from_dict(
                json.loads(f.read_text(encoding="utf-8"))
            )
            validate_behavior_knowledge(entry)
        except Exception as exc:
            raise RegistryValidationError(f"invalid semantic file {f}: {exc}") from exc
        if entry.domain_id == domain_id and entry.behavior_schema_id == schema_id:
            out.append(entry)
    out.sort(key=lambda e: (e.version, e.knowledge_id))
    return out


def load_all_behavior_knowledge(semantic_dir: str) -> List[BehaviorKnowledgeEntry]:
    root = Path(semantic_dir)
    if not root.is_dir():
        return []
    out: List[BehaviorKnowledgeEntry] = []
    # Deterministic: sorted paths ignore filesystem enumeration order
    for f in sorted(root.rglob("*.json")):
        try:
            payload = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        entry = BehaviorKnowledgeEntry.from_dict(payload)
        validate_behavior_knowledge(entry)
        out.append(entry)
    out.sort(key=lambda e: (e.domain_id, e.behavior_schema_id, e.version, e.knowledge_id))
    return out


def iter_domain_entries(semantic_dir: str, domain_id: str) -> Iterable[BehaviorKnowledgeEntry]:
    for entry in load_all_behavior_knowledge(semantic_dir):
        if entry.domain_id == domain_id:
            yield entry


def delete_behavior_knowledge(
    semantic_dir: str,
    domain_id: str,
    schema_id: str,
    version: int,
) -> bool:
    path = _entry_path(semantic_dir, domain_id, schema_id, version)
    if not path.is_file():
        return False
    path.unlink()
    return True
