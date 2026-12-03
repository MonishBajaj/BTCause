"""Registry registration for KIOS-generated CANDIDATE plans (P9.3)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from bt_registry.shared.plan_schema import LIFECYCLE_CANDIDATE, SOURCE_GENERATED
from bt_registry.shared.records import PlanRecord
from bt_registry.store.api import register_plan
from bt_registry.store.tree_storage import save_kios_json_to_library

from integration.kios_registry_loop.models import KIOS_DOMAIN_ID, KiosPlanLoadMetadata
from integration.kios_registry_loop.tree_adapter import build_kios_plan_metadata


class KiosRegistrationError(Exception):
    """Raised when CANDIDATE registration fails."""


def register_kios_generated_plan(
    *,
    tree: Mapping[str, Any],
    target: str,
    initial_world_state: Optional[Mapping[str, Any]] = None,
    cards_dir: str,
    trees_dir: str,
    plan_id: Optional[str] = None,
    domain_id: str = KIOS_DOMAIN_ID,
) -> Dict[str, Any]:
    """Persist artifact and register GENERATED + CANDIDATE plan.

    On registration failure, removes a newly written artifact when possible.
    """
    os.makedirs(trees_dir, exist_ok=True)
    os.makedirs(cards_dir, exist_ok=True)

    artifact_id, artifact_path = save_kios_json_to_library(tree, trees_dir)
    artifact_file = Path(artifact_path)
    created_artifact = artifact_file.is_file()

    resolved_plan_id = plan_id or artifact_id
    try:
        plan = build_kios_plan_metadata(
            tree=tree,
            target=target,
            initial_world_state=initial_world_state,
            plan_id=resolved_plan_id,
            artifact_path=artifact_path,
            source_kind=SOURCE_GENERATED,
            lifecycle_state=LIFECYCLE_CANDIDATE,
            parent_plan_id=None,
            domain_id=domain_id,
        )
        register_plan(plan, cards_dir)
    except Exception as exc:
        if created_artifact and artifact_file.is_file():
            try:
                artifact_file.unlink()
            except OSError:
                pass
        raise KiosRegistrationError(str(exc)) from exc

    meta = KiosPlanLoadMetadata(
        plan_id=plan.plan_id,
        domain_id=plan.domain_id,
        representation_type=plan.representation_type,
        lifecycle_state=plan.lifecycle_state,
        source_kind=plan.source_kind,
        artifact_path=artifact_path,
        artifact_hash=plan.artifact_hash,
        parent_plan_id=plan.parent_plan_id,
        goal_predicates=set(plan.goal_predicates) if plan.goal_predicates else None,
    )
    return {
        "plan": plan,
        "plan_dict": plan.to_dict(),
        "artifact_path": artifact_path,
        "artifact_id": artifact_id,
        "plan_metadata": meta,
    }
