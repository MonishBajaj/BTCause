"""KIOS Registry miss handler and provisioning orchestration (P9.3).

Stops after generation + CANDIDATE registration — no execution, no BTRACE.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Mapping, Optional

from bt_registry.shared.data_types import BTCard
from bt_registry.store.registry_store import load_all_cards

from integration.kios_registry_loop.generation_adapter import (
    GeneratorCallable,
    generate_kios_tree_for_registry,
)
from integration.kios_registry_loop.models import (
    KIOSGenerationResult,
    KIOSRegistryLookupResult,
    KIOSRegistryProvisionResult,
    KiosPlanLoadMetadata,
)
from integration.kios_registry_loop.registration_adapter import (
    KiosRegistrationError,
    register_kios_generated_plan,
)
from integration.kios_registry_loop.registry_adapter import find_kios_registry_match
from integration.kios_registry_loop.validation_adapter import validate_kios_tree_for_registration


def handle_kios_registry_miss(
    *,
    target: str,
    initial_world_state: Mapping[str, Any],
    cards_dir: str,
    trees_dir: str,
    generate_fn: Optional[GeneratorCallable] = None,
    model: Optional[str] = None,
    check_vocabulary: bool = True,
) -> KIOSRegistryProvisionResult:
    """MISS path: generate → validate → register CANDIDATE (no execution)."""
    generation = generate_kios_tree_for_registry(
        target=target,
        initial_world_state=initial_world_state,
        generate_fn=generate_fn,
        model=model,
    )
    if generation.status == "UNAVAILABLE":
        return KIOSRegistryProvisionResult(
            status="MISS_GENERATION_FAILED",
            generation=generation,
            error=generation.error or "generation unavailable",
        )
    if generation.status == "GENERATION_FAILED":
        return KIOSRegistryProvisionResult(
            status="MISS_GENERATION_FAILED",
            generation=generation,
            error=generation.error,
        )
    if generation.status != "GENERATED" or generation.tree is None:
        return KIOSRegistryProvisionResult(
            status="MISS_GENERATION_INVALID",
            generation=generation,
            error=generation.error or "invalid generation output",
        )

    validation = validate_kios_tree_for_registration(
        generation.tree,
        check_vocabulary=check_vocabulary,
    )
    if not validation.valid:
        return KIOSRegistryProvisionResult(
            status="MISS_GENERATION_INVALID",
            generation=generation,
            validation=validation,
            tree=generation.tree,
            error="; ".join(validation.errors) or "tree validation failed",
        )

    tree = validation.normalized_tree or generation.tree
    try:
        reg = register_kios_generated_plan(
            tree=tree,
            target=target,
            initial_world_state=initial_world_state,
            cards_dir=cards_dir,
            trees_dir=trees_dir,
        )
    except KiosRegistrationError as exc:
        return KIOSRegistryProvisionResult(
            status="REGISTRY_ERROR",
            generation=generation,
            validation=validation,
            tree=tree,
            error=str(exc),
        )

    plan: Any = reg["plan"]
    meta: KiosPlanLoadMetadata = reg["plan_metadata"]
    return KIOSRegistryProvisionResult(
        status="GENERATED_CANDIDATE",
        tree=tree,
        plan_id=plan.plan_id,
        source="generated",
        generation=generation,
        validation=validation,
        plan_metadata=meta,
    )


def get_or_generate_kios_tree(
    *,
    target: str,
    initial_world_state: Mapping[str, Any],
    cards_dir: str,
    trees_dir: str,
    cards: Optional[List[BTCard]] = None,
    threshold: float = 0.6,
    generate_fn: Optional[GeneratorCallable] = None,
    model: Optional[str] = None,
    check_vocabulary: bool = True,
) -> KIOSRegistryProvisionResult:
    """Registry lookup first; on MISS generate, validate, register CANDIDATE."""
    card_list = cards if cards is not None else load_all_cards(cards_dir)
    lookup = find_kios_registry_match(
        target=target,
        initial_world_state=initial_world_state,
        cards=card_list,
        threshold=threshold,
    )
    if lookup.status == "HIT":
        return KIOSRegistryProvisionResult(
            status="REGISTRY_HIT",
            tree=lookup.tree,
            plan_id=lookup.plan_id,
            source="registry",
            lookup=lookup,
            plan_metadata=lookup.plan_metadata,
        )
    if lookup.status == "INVALID_ARTIFACT":
        return KIOSRegistryProvisionResult(
            status="REGISTRY_ERROR",
            lookup=lookup,
            error=lookup.error or "invalid registry artifact on hit path",
        )

    miss = handle_kios_registry_miss(
        target=target,
        initial_world_state=initial_world_state,
        cards_dir=cards_dir,
        trees_dir=trees_dir,
        generate_fn=generate_fn,
        model=model,
        check_vocabulary=check_vocabulary,
    )
    miss.lookup = lookup
    return miss
