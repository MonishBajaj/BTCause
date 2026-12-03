"""KIOS-specific representation and lifecycle eligibility (P9.2)."""

from __future__ import annotations

from typing import List, Optional

from bt_registry.matching.lifecycle import (
    filter_cards_for_retrieval as _filter_cards_for_retrieval,
    is_card_eligible_for_retrieval,
    is_lifecycle_eligible_for_retrieval,
    is_representation_compatible,
)
from bt_registry.shared.data_types import BTCard
from bt_registry.shared.plan_schema import REPRESENTATION_KIOS_JSON
from bt_registry.shared.records import PlanRecord

from integration.kios_registry_loop.models import KIOS_DOMAIN_ID, KIOSRegistryQuery


def filter_kios_eligible_cards(
    cards: List[BTCard],
    query: KIOSRegistryQuery,
) -> List[BTCard]:
    """KIOS retrieval pre-filter: KIOS_JSON + domain + lifecycle policy."""
    return _filter_cards_for_retrieval(
        cards,
        include_candidates=query.include_candidates,
        requested_representation=query.representation_type,
        requested_domain_id=query.domain_id,
    )


def is_kios_plan_eligible(
    plan: PlanRecord,
    *,
    include_candidates: bool = False,
) -> bool:
    if not is_representation_compatible(
        requested_representation=REPRESENTATION_KIOS_JSON,
        plan=plan,
        requested_domain_id=KIOS_DOMAIN_ID,
    ):
        return False
    return is_lifecycle_eligible_for_retrieval(plan, include_candidates=include_candidates)


def is_kios_card_eligible(card: BTCard, query: KIOSRegistryQuery) -> bool:
    return is_card_eligible_for_retrieval(
        card,
        include_candidates=query.include_candidates,
        requested_representation=query.representation_type,
        requested_domain_id=query.domain_id,
    )
