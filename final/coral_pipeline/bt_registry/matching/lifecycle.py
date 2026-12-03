"""Lifecycle and representation eligibility helpers (P9.1).

Not wired into ``find_best_match`` globally — callers opt in during P9.2+.
Legacy plans without explicit lifecycle fields deserialize as ACTIVE and remain
eligible, preserving existing VH retrieval behavior.
"""

from __future__ import annotations

from typing import Optional

from bt_registry.shared.data_types import BTCard
from bt_registry.shared.plan_schema import (
    LIFECYCLE_ACTIVE,
    LIFECYCLE_CANDIDATE,
    LIFECYCLE_DEFAULT_LEGACY,
    LIFECYCLE_FAILED,
    LIFECYCLE_SUPERSEDED,
    REPRESENTATION_BTML,
)
from bt_registry.shared.records import PlanRecord


def plan_lifecycle_state(plan: PlanRecord) -> str:
    return str(plan.lifecycle_state or LIFECYCLE_DEFAULT_LEGACY)


def is_lifecycle_eligible_for_retrieval(
    plan: PlanRecord,
    *,
    include_candidates: bool = False,
) -> bool:
    """Return whether a plan may be considered for retrieval ranking.

    Policy (Phase 0):
    - ACTIVE: eligible
    - CANDIDATE: excluded unless ``include_candidates=True``
    - FAILED, SUPERSEDED: always excluded
    - Legacy/default ACTIVE: eligible
    """
    state = plan_lifecycle_state(plan)
    if state == LIFECYCLE_ACTIVE:
        return True
    if state == LIFECYCLE_CANDIDATE:
        return include_candidates
    if state in {LIFECYCLE_FAILED, LIFECYCLE_SUPERSEDED}:
        return False
    return False


def is_representation_compatible(
    *,
    requested_representation: Optional[str],
    plan: PlanRecord,
    requested_domain_id: Optional[str] = None,
) -> bool:
    """Prevent cross-stack misuse (e.g. VH/BTML loader on KIOS_JSON plans)."""
    if requested_representation is not None:
        if plan.representation_type != requested_representation:
            return False
    if requested_domain_id is not None and plan.domain_id != requested_domain_id:
        if plan.domain_id != "UNKNOWN" and requested_domain_id != "UNKNOWN":
            return False
    return True


def card_plan(card: BTCard) -> PlanRecord:
    if card._document is not None:
        return card._document.plan
    from bt_registry.shared.migration import plan_provenance_for_new_registration

    return PlanRecord(
        plan_id=card.bt_id,
        domain_id=card.domain_id,
        btml_path=card.btml_path,
        goal_predicates=card.goal_predicates,
        node_signature=set(card.node_signature or []),
        nl_description=card.nl_description,
        key_objects=card.key_objects,
        provenance=plan_provenance_for_new_registration(card.domain_id, card.created_at),
        created_at=card.created_at,
        updated_at=card.updated_at,
        representation_type=REPRESENTATION_BTML,
        lifecycle_state=LIFECYCLE_DEFAULT_LEGACY,
    )


def card_representation_type(card: BTCard) -> str:
    return card_plan(card).representation_type


def is_card_eligible_for_retrieval(
    card: BTCard,
    *,
    include_candidates: bool = False,
    requested_representation: Optional[str] = None,
    requested_domain_id: Optional[str] = None,
) -> bool:
    plan = card_plan(card)
    if not is_lifecycle_eligible_for_retrieval(plan, include_candidates=include_candidates):
        return False
    return is_representation_compatible(
        requested_representation=requested_representation,
        plan=plan,
        requested_domain_id=requested_domain_id,
    )


def filter_cards_for_retrieval(
    cards: list[BTCard],
    *,
    include_candidates: bool = False,
    requested_representation: Optional[str] = None,
    requested_domain_id: Optional[str] = None,
) -> list[BTCard]:
    """Optional pre-filter for P9.2+; NOT applied by ``find_best_match`` in P9.1."""
    return [
        c
        for c in cards
        if is_card_eligible_for_retrieval(
            c,
            include_candidates=include_candidates,
            requested_representation=requested_representation,
            requested_domain_id=requested_domain_id,
        )
    ]
