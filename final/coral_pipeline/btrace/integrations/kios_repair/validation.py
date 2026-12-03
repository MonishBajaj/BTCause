"""Validate CausalDiagnosisPackage invariants (no oracle, no status inflation)."""

from __future__ import annotations

from typing import List

from btrace.integrations.kios_repair.dto import (
    FINAL_CONFIRMED,
    FINAL_UNKNOWN,
    FORBIDDEN_ORACLE_KEYS,
    STATUS_CONTRADICTED,
    STATUS_INCONCLUSIVE,
    STATUS_POSSIBLE,
    STATUS_POSSIBLE_UNCONFIRMED,
    CausalDiagnosisPackage,
)


class CausalPackageValidationError(ValueError):
    pass


def validate_causal_diagnosis_package(pkg: CausalDiagnosisPackage) -> None:
    errors: List[str] = []

    if pkg.final_status not in {FINAL_CONFIRMED, FINAL_UNKNOWN}:
        errors.append(f"invalid final_status {pkg.final_status!r}")

    if pkg.final_status == FINAL_CONFIRMED and pkg.confirmed_root_cause is None:
        errors.append("final_status CONFIRMED requires confirmed_root_cause")

    if pkg.final_status == FINAL_UNKNOWN and pkg.confirmed_root_cause is not None:
        errors.append("final_status UNKNOWN must not carry confirmed_root_cause")

    if pkg.confirmed_root_cause is not None:
        if pkg.confirmed_root_cause.causal_status == STATUS_CONTRADICTED:
            errors.append("confirmed_root_cause must not be CONTRADICTED")

    possible_ids = set()
    for c in pkg.possible_root_causes:
        if c.causal_status == STATUS_CONTRADICTED:
            errors.append(
                f"contradicted candidate {c.hypothesis_id or c.cause_id} in possible list"
            )
        if c.causal_status not in {
            STATUS_POSSIBLE,
            STATUS_INCONCLUSIVE,
            STATUS_POSSIBLE_UNCONFIRMED,
        }:
            errors.append(
                f"possible list entry {c.hypothesis_id} has status {c.causal_status}"
            )
        key = c.cause_id or c.hypothesis_id
        if key:
            possible_ids.add(key)

    for c in pkg.excluded_root_causes:
        key = c.cause_id or c.hypothesis_id
        if key and key in possible_ids:
            errors.append(f"excluded candidate {key} also appears in possible list")

    # Guidance consistency
    if not pkg.causal_guidance_available:
        if pkg.confirmed_root_cause is not None or pkg.possible_root_causes:
            # possible empty + no confirmed → guidance false is OK;
            # if lists non-empty, guidance should be true
            if pkg.confirmed_root_cause is not None or any(
                c.causal_status
                in {STATUS_POSSIBLE, STATUS_INCONCLUSIVE, STATUS_POSSIBLE_UNCONFIRMED}
                for c in pkg.possible_root_causes
            ):
                errors.append(
                    "causal_guidance_available=False but confirmed/possible causes present"
                )

    # Oracle isolation on serialized form
    blob = pkg.to_dict()

    def _walk(obj, path=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in FORBIDDEN_ORACLE_KEYS:
                    errors.append(f"oracle key {k!r} at {path}")
                _walk(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                _walk(v, f"{path}[{i}]")

    _walk(blob)

    if errors:
        raise CausalPackageValidationError("; ".join(errors))
