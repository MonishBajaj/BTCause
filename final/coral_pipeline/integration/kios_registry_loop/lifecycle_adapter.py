"""Registry lifecycle transitions for KIOS integration (P9.4)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Set, Tuple

from bt_registry.shared.plan_schema import (
    LIFECYCLE_ACTIVE,
    LIFECYCLE_CANDIDATE,
    LIFECYCLE_FAILED,
)
from bt_registry.shared.records import PlanRecord
from bt_registry.shared.validation import RegistryValidationError
from bt_registry.store.registry_store import load_document, save_document


class LifecycleTransitionError(RegistryValidationError):
    """Disallowed or mismatched lifecycle transition."""


_ALLOWED: Set[Tuple[str, str]] = {
    (LIFECYCLE_CANDIDATE, LIFECYCLE_ACTIVE),
    (LIFECYCLE_CANDIDATE, LIFECYCLE_FAILED),
}


def transition_plan_lifecycle(
    plan_id: str,
    *,
    expected_state: str,
    new_state: str,
    cards_dir: str,
) -> PlanRecord:
    """Explicit lifecycle transition with expected-state guard."""
    pair = (expected_state, new_state)
    if pair not in _ALLOWED:
        raise LifecycleTransitionError(
            f"transition {expected_state!r} → {new_state!r} not allowed in P9.4"
        )
    doc = load_document(cards_dir, plan_id)
    if doc is None:
        raise LifecycleTransitionError(f"missing plan: {plan_id}")
    current = str(doc.plan.lifecycle_state)
    if current != expected_state:
        raise LifecycleTransitionError(
            f"plan {plan_id!r} lifecycle {current!r} != expected {expected_state!r}"
        )
    doc.plan.lifecycle_state = new_state
    doc.plan.updated_at = datetime.now(timezone.utc)
    save_document(doc, cards_dir)
    return doc.plan
