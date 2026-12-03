from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from bt_registry.shared.data_types import recompute_success_rate
from bt_registry.store.api import append_execution_with_optional_diagnostic
from bt_registry.store.registry_store import load_all_cards, load_document, update_card
from bt_registry.shared.validation import RegistryValidationError


def _extract_outcome(explanation) -> tuple[str, str | None, float | None]:
    outcome = "FAILURE"
    root_cause = None
    merit_score = None

    if explanation is None:
        return outcome, root_cause, merit_score

    mission_outcome = getattr(explanation, "mission_outcome", None)
    if mission_outcome in ("SUCCESS", "FAILURE"):
        outcome = mission_outcome

    rc = getattr(explanation, "root_cause", None)
    if isinstance(rc, dict):
        name = rc.get("node_name")
        if name is not None:
            root_cause = str(name)

    return outcome, root_cause, merit_score


def record_execution_result(bt_id: str, mission_explanation, cards_dir: str) -> None:
    """Append observed execution; quarantine root_cause as DiagnosticAnnotation.

    Compatibility: still callable with the same signature as R0. Success rate is
    derived from experience outcomes only (diagnostic root_cause excluded).
    """
    cards = load_all_cards(cards_dir)
    target = next((c for c in cards if c.bt_id == bt_id), None)
    if target is None:
        return

    outcome, root_cause, merit_score = _extract_outcome(mission_explanation)
    try:
        append_execution_with_optional_diagnostic(
            plan_id=bt_id,
            cards_dir=cards_dir,
            outcome=outcome,
            root_cause=root_cause,
            merit_score=merit_score,
            diagnostic_system="btrace",
            diagnostic_version="unknown",
        )
    except RegistryValidationError:
        # Fall back to façade mutation for partially migrated stores.
        from bt_registry.shared.data_types import ExecutionRecord

        rec = ExecutionRecord(
            run_id=uuid4().hex,
            outcome=outcome,
            root_cause=root_cause,
            merit_score=merit_score,
            timestamp=datetime.now(timezone.utc),
        )
        target.execution_history.append(rec)
        recompute_success_rate(target)
        target.updated_at = datetime.now(timezone.utc)
        update_card(target, cards_dir)
        return

    # Refresh façade success_rate semantics via reload
    doc = load_document(cards_dir, bt_id)
    assert doc is not None
    # derived_success_rate ignores diagnostics by construction
    _ = doc.derived_success_rate()
