"""Structural validation for KIOS trees before Registry registration (P9.3)."""

from __future__ import annotations

import json
from typing import Any, Dict, Mapping, Optional

from btrace.integrations.kios.naming import is_composite_type, parse_kios_node_type
from bt_registry.store.tree_storage import stable_artifact_hash
from bt_registry.shared.plan_schema import REPRESENTATION_KIOS_JSON
from experiments.kios_repair.gates import gate_a_parse, gate_b_vocabulary
from experiments.kios_repair.world_definition import load_world_definition

from integration.kios_registry_loop.models import KIOSTreeValidationResult


def validate_kios_tree_for_registration(
    tree: Mapping[str, Any],
    *,
    check_vocabulary: bool = True,
) -> KIOSTreeValidationResult:
    """Validate structure only — valid tree ≠ successful task execution."""
    checks: Dict[str, bool] = {}
    errors: list[str] = []

    if not isinstance(tree, Mapping):
        return KIOSTreeValidationResult(
            valid=False,
            checks={"json_structure": False},
            errors=["tree is not a mapping"],
        )
    checks["json_structure"] = True

    gate_a = gate_a_parse(dict(tree))
    checks["gate_a_parse"] = gate_a.ok
    if not gate_a.ok:
        errors.extend(gate_a.messages)

    root_name = str(tree.get("name") or "")
    root_type = parse_kios_node_type(root_name)
    checks["root_valid"] = bool(root_name and root_type and is_composite_type(root_type))
    if not checks["root_valid"]:
        errors.append(f"root must be a composite KIOS node, got {root_name!r}")

    if check_vocabulary:
        try:
            world_def = load_world_definition()
            gate_b = gate_b_vocabulary(dict(tree), world_def=world_def)
            checks["gate_b_vocabulary"] = gate_b.ok
            if not gate_b.ok:
                errors.extend(gate_b.messages)
        except (OSError, json.JSONDecodeError, KeyError) as exc:
            checks["gate_b_vocabulary"] = True
            checks["gate_b_skipped"] = True
            errors.append(f"vocabulary check skipped: {exc}")

    try:
        blob = json.dumps(dict(tree), sort_keys=True, separators=(",", ":"))
        reloaded = json.loads(blob)
        hash_before = stable_artifact_hash(
            representation_type=REPRESENTATION_KIOS_JSON, tree=tree
        )
        hash_after = stable_artifact_hash(
            representation_type=REPRESENTATION_KIOS_JSON, tree=reloaded
        )
        checks["serialization_round_trip"] = hash_before == hash_after
        if not checks["serialization_round_trip"]:
            errors.append("serialization round-trip changed artifact hash")
        normalized = reloaded
    except (TypeError, ValueError) as exc:
        checks["serialization_round_trip"] = False
        normalized = None
        errors.append(f"serialization failed: {exc}")

    valid = all(checks.get(k, False) for k in ("json_structure", "gate_a_parse", "root_valid", "serialization_round_trip"))
    if check_vocabulary and "gate_b_vocabulary" in checks and not checks.get("gate_b_skipped"):
        valid = valid and checks["gate_b_vocabulary"]

    return KIOSTreeValidationResult(
        valid=valid,
        checks=checks,
        errors=errors,
        normalized_tree=normalized if valid else None,
    )


def validate_kios_repair_candidate(
    tree: Mapping[str, Any],
    *,
    check_vocabulary: bool = True,
) -> KIOSTreeValidationResult:
    """Validate a repaired tree before re-execution (production-safe gates only)."""
    result = validate_kios_tree_for_registration(tree, check_vocabulary=check_vocabulary)
    checks = dict(result.checks)
    checks["valid_repair_candidate"] = result.valid
    return KIOSTreeValidationResult(
        valid=result.valid,
        checks=checks,
        errors=list(result.errors),
        normalized_tree=result.normalized_tree,
    )
