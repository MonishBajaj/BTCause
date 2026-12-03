"""12-scenario BTRACE guidance inventory (read-only over frozen artifacts). No repair runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from btrace.integrations.kios_repair.diagnosis_adapter import (
    PHASE33_ROOT,
    build_package_for_scenario,
)
from btrace.integrations.kios_repair.guidance import resolve_assisted_authority
from btrace.integrations.kios_repair.dto import FINAL_CONFIRMED, REPAIR_CF_ONLY, REPAIR_DIRECT

SCENARIOS = (
    "block_screw",
    "block_change_tool",
    "block_pick_up",
    "remove_hold_default_t0",
    "remove_hold_bulb_t8",
    "null_effect_screw",
    "persistent_remove_clamp_hold",
    "delete_change_tool_branch",
    "insert_blocking_precondition",
    "wrong_gripper_param",
    "wrong_action_place_for_screw",
    "wrong_initial_hold",
)

HEALTHY_UNKNOWN = (
    "remove_hold_default_t0",
    "remove_hold_bulb_t8",
    "wrong_gripper_param",
    "persistent_remove_clamp_hold",
)


def classify_guidance_bucket(pkg) -> str:
    auth = resolve_assisted_authority(pkg)
    if pkg.confirmed_root_cause is not None:
        rep = pkg.confirmed_root_cause.repairability
        if rep == REPAIR_DIRECT:
            return "CONFIRMED_DIRECT_REPAIR"
        if rep == REPAIR_CF_ONLY:
            return "CONFIRMED_HINT_ONLY"  # CF-only → not direct deployable
        return "CONFIRMED_HINT_ONLY"
    if not pkg.possible_root_causes and pkg.excluded_root_causes:
        return "CONTRADICTED_ONLY"
    if not pkg.possible_root_causes:
        return "UNKNOWN_NO_SUPPORTED_TARGET"
    if len(pkg.possible_root_causes) == 1:
        return "UNKNOWN_WITH_POSSIBLE_CAUSE"
    return "UNKNOWN_WITH_MULTIPLE_POSSIBLE"


def inventory_scenario(scenario_id: str, *, root: Optional[Path] = None) -> Dict[str, Any]:
    pkg = build_package_for_scenario(scenario_id, root=root)
    auth = resolve_assisted_authority(pkg)
    return {
        "scenario_id": scenario_id,
        "bucket": classify_guidance_bucket(pkg),
        "final_status": pkg.final_status,
        "primary_root_cause_v2": pkg.primary_root_cause_v2,
        "validation_class": pkg.validation_class,
        "confirmed_cause": (
            pkg.confirmed_root_cause.to_dict() if pkg.confirmed_root_cause else None
        ),
        "possible_causes": [c.to_dict() for c in pkg.possible_root_causes],
        "excluded_causes": [c.to_dict() for c in pkg.excluded_root_causes],
        "n_possible": len(pkg.possible_root_causes),
        "n_excluded": len(pkg.excluded_root_causes),
        "failed_node": (
            pkg.failed_execution_node.to_dict() if pkg.failed_execution_node else None
        ),
        "causal_guidance_available": pkg.causal_guidance_available,
        "assisted_guidance_status": auth.guidance_status,
        "repairability_confirmed": (
            pkg.confirmed_root_cause.repairability if pkg.confirmed_root_cause else None
        ),
    }


def build_full_inventory(*, root: Optional[Path] = None) -> Dict[str, Any]:
    rows = [inventory_scenario(s, root=root) for s in SCENARIOS]
    healthy = [inventory_scenario(s, root=root) for s in HEALTHY_UNKNOWN]
    return {
        "schema_version": "k1.0.0",
        "phase33_root": str(root or PHASE33_ROOT),
        "scenarios": rows,
        "healthy_unknown_analysis": healthy,
        "bucket_counts": _counts(rows),
    }


def _counts(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for r in rows:
        out[r["bucket"]] = out.get(r["bucket"], 0) + 1
    return out


def write_inventory(out_path: Path, *, root: Optional[Path] = None) -> Dict[str, Any]:
    data = build_full_inventory(root=root)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return data


if __name__ == "__main__":
    out = (
        Path(__file__).resolve().parents[3]
        / "btrace_outputs"
        / "baselines"
        / "k1_kios_repair_interface"
        / "scenario_guidance_inventory.json"
    )
    data = write_inventory(out)
    print(json.dumps(data["bucket_counts"], indent=2))
    print("wrote", out)
