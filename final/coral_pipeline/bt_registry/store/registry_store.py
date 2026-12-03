"""Filesystem store for versioned Registry documents (R1)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, List, Optional

from bt_registry.shared.data_types import BTCard, bt_card_from_dict, bt_card_to_dict, document_to_bt_card
from bt_registry.shared.records import RegistryDocument
from bt_registry.shared.validation import RegistryValidationError, validate_document


def _card_path(cards_dir: str, bt_id: str) -> Path:
    return Path(cards_dir) / f"{bt_id}.json"


def _dumps(payload: dict[str, Any]) -> str:
    # Deterministic serialization: sorted keys at top level via json default sort.
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def load_document(cards_dir: str, plan_id: str) -> Optional[RegistryDocument]:
    path = _card_path(cards_dir, plan_id)
    if not path.is_file():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    from bt_registry.shared.migration import document_from_payload

    doc = document_from_payload(payload)
    validate_document(doc)
    return doc


def save_document(doc: RegistryDocument, cards_dir: str) -> None:
    validate_document(doc)
    path = Path(cards_dir)
    path.mkdir(parents=True, exist_ok=True)
    _card_path(cards_dir, doc.plan.plan_id).write_text(
        _dumps(doc.to_dict()),
        encoding="utf-8",
    )


def load_all_cards(cards_dir: str) -> list[BTCard]:
    """Load all plans as BTCard façades.

    Malformed files raise :class:`RegistryValidationError` (no silent skip for
    schema failures). Unreadable JSON still skips with a clear policy: only
    JSONDecodeError is skipped to avoid one corrupt file aborting planning;
    validation errors propagate.
    """
    path = Path(cards_dir)
    if not path.is_dir():
        return []
    cards: list[BTCard] = []
    for f in sorted(path.glob("*.json")):
        try:
            payload = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        cards.append(bt_card_from_dict(payload))
    return cards


def save_card(card: BTCard, cards_dir: str) -> None:
    from bt_registry.shared.data_types import bt_card_to_document

    doc = bt_card_to_document(card)
    save_document(doc, cards_dir)


def update_card(card: BTCard, cards_dir: str) -> None:
    save_card(card, cards_dir)


def load_all_documents(cards_dir: str) -> List[RegistryDocument]:
    path = Path(cards_dir)
    if not path.is_dir():
        return []
    docs: List[RegistryDocument] = []
    for f in sorted(path.glob("*.json")):
        try:
            payload = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        from bt_registry.shared.migration import document_from_payload

        doc = document_from_payload(payload)
        validate_document(doc)
        docs.append(doc)
    return docs
