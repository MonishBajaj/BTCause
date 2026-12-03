"""KIOS JSON tree ↔ Registry PlanRecord adapters (P9.2)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Set, Tuple

from bt_registry.shared.migration import plan_provenance_for_new_registration
from bt_registry.shared.plan_schema import (
    EXPECTED_EXTENSIONS,
    LIFECYCLE_ACTIVE,
    REPRESENTATION_KIOS_JSON,
    SOURCE_GENERATED,
)
from bt_registry.shared.records import PlanRecord
from bt_registry.store.tree_storage import (
    load_kios_json_artifact,
    stable_artifact_hash,
)
from btrace.integrations.kios.structure_map import structure_map_from_kios_skeleton
from experiments.kios_repair.gates import gate_a_parse

from integration.kios_registry_loop.goal_adapter import (
    extract_kios_key_objects,
    kios_nl_description,
    normalize_kios_goal,
)
from integration.kios_registry_loop.models import KIOS_DOMAIN_ID, KiosPlanLoadMetadata


class KiosPlanLoadError(Exception):
    """Raised when a Registry plan cannot be loaded as KIOS JSON."""


def extract_kios_node_signature(
    tree: Mapping[str, Any],
    *,
    exclude_node_types: Tuple[str, ...] = ("target",),
) -> Set[str]:
    """Stable node signature for Registry ``node_signature`` (set of canonical names)."""
    smap = structure_map_from_kios_skeleton(
        tree,
        include_composites=True,
        exclude_node_types=exclude_node_types,
    )
    return set(smap.keys())


def validate_kios_tree_minimal(tree: Mapping[str, Any]) -> Tuple[bool, str]:
    """Minimal structural validation (Gate A parse only — no execution)."""
    result = gate_a_parse(dict(tree))
    if result.ok:
        return True, ""
    return False, "; ".join(result.messages)


def build_kios_plan_metadata(
    *,
    tree: Mapping[str, Any],
    target: str,
    initial_world_state: Optional[Mapping[str, Any]] = None,
    plan_id: str,
    artifact_path: str,
    source_kind: str = SOURCE_GENERATED,
    lifecycle_state: str = LIFECYCLE_ACTIVE,
    parent_plan_id: Optional[str] = None,
    domain_id: str = KIOS_DOMAIN_ID,
    artifact_hash: Optional[str] = None,
    created_at: Optional[datetime] = None,
) -> PlanRecord:
    """Build a Registry ``PlanRecord`` for a KIOS JSON tree (no Registry write)."""
    now = created_at or datetime.now(timezone.utc)
    goals = set(normalize_kios_goal(target))
    key_objs = extract_kios_key_objects(initial_world_state)
    signature = extract_kios_node_signature(tree)
    path = str(artifact_path)
    ahash = artifact_hash or stable_artifact_hash(
        representation_type=REPRESENTATION_KIOS_JSON, tree=tree
    )
    return PlanRecord(
        plan_id=plan_id,
        domain_id=domain_id,
        btml_path="",
        artifact_path=path,
        goal_predicates=goals,
        node_signature=signature,
        nl_description=kios_nl_description(target),
        key_objects=key_objs,
        provenance=plan_provenance_for_new_registration(domain_id, now),
        created_at=now,
        updated_at=now,
        representation_type=REPRESENTATION_KIOS_JSON,
        lifecycle_state=lifecycle_state,
        source_kind=source_kind,
        parent_plan_id=parent_plan_id,
        artifact_hash=ahash,
    )


def prepare_kios_registration(
    *,
    tree: Mapping[str, Any],
    target: str,
    initial_world_state: Optional[Mapping[str, Any]] = None,
    plan_id: str,
    trees_dir: str,
    source_kind: str = SOURCE_GENERATED,
    lifecycle_state: str = LIFECYCLE_ACTIVE,
    parent_plan_id: Optional[str] = None,
    domain_id: str = KIOS_DOMAIN_ID,
) -> Dict[str, Any]:
    """Prepare registration payload for P9.3 (writes artifact only when path missing)."""
    from bt_registry.store.tree_storage import save_kios_json_to_library

    artifact_id, artifact_path = save_kios_json_to_library(tree, trees_dir)
    plan = build_kios_plan_metadata(
        tree=tree,
        target=target,
        initial_world_state=initial_world_state,
        plan_id=plan_id or artifact_id,
        artifact_path=artifact_path,
        source_kind=source_kind,
        lifecycle_state=lifecycle_state,
        parent_plan_id=parent_plan_id,
        domain_id=domain_id,
    )
    return {
        "plan": plan.to_dict(),
        "artifact_path": artifact_path,
        "artifact_id": artifact_id,
        "goal_predicates": sorted(plan.goal_predicates or []),
        "key_objects": list(plan.key_objects or []),
        "node_signature": sorted(plan.node_signature),
        "artifact_hash": plan.artifact_hash,
    }


def _plan_from_any(plan_or_card: Any) -> PlanRecord:
    from bt_registry.matching.lifecycle import card_plan
    from bt_registry.shared.data_types import BTCard

    if isinstance(plan_or_card, PlanRecord):
        return plan_or_card
    if isinstance(plan_or_card, BTCard):
        return card_plan(plan_or_card)
    raise KiosPlanLoadError(f"unsupported plan type: {type(plan_or_card)!r}")


def load_kios_tree_from_plan(
    plan_or_card: Any,
    *,
    include_candidates: bool = False,
    verify_hash: bool = True,
) -> Tuple[Dict[str, Any], KiosPlanLoadMetadata]:
    """Load and validate a KIOS JSON tree from a Registry plan."""
    from bt_registry.matching.lifecycle import is_lifecycle_eligible_for_retrieval

    plan = _plan_from_any(plan_or_card)
    if plan.representation_type != REPRESENTATION_KIOS_JSON:
        raise KiosPlanLoadError(
            f"representation_type must be {REPRESENTATION_KIOS_JSON!r}, got {plan.representation_type!r}"
        )
    if not is_lifecycle_eligible_for_retrieval(plan, include_candidates=include_candidates):
        raise KiosPlanLoadError(
            f"lifecycle_state {plan.lifecycle_state!r} not eligible for retrieval"
        )
    artifact_path = plan.resolved_artifact_path()
    if not artifact_path:
        raise KiosPlanLoadError("missing artifact_path")
    path = Path(artifact_path)
    if not path.is_file():
        raise KiosPlanLoadError(f"artifact not found: {artifact_path}")
    expected_ext = EXPECTED_EXTENSIONS[REPRESENTATION_KIOS_JSON][0]
    if path.suffix.lower() != expected_ext:
        raise KiosPlanLoadError(
            f"artifact extension {path.suffix!r} inconsistent with {REPRESENTATION_KIOS_JSON}"
        )
    try:
        tree = load_kios_json_artifact(artifact_path)
    except json.JSONDecodeError as exc:
        raise KiosPlanLoadError(f"malformed JSON: {exc}") from exc
    if verify_hash and plan.artifact_hash:
        actual = stable_artifact_hash(representation_type=REPRESENTATION_KIOS_JSON, tree=tree)
        if actual != plan.artifact_hash:
            raise KiosPlanLoadError(
                f"artifact_hash mismatch: expected {plan.artifact_hash}, got {actual}"
            )
    ok, msg = validate_kios_tree_minimal(tree)
    if not ok:
        raise KiosPlanLoadError(f"tree validation failed: {msg}")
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
    return tree, meta
