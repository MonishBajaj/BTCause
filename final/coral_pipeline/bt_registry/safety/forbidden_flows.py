"""Forbidden Registry → BTRACE causal information flows (R0).

These fields may remain available to planning, reporting, dashboards, and
offline evaluation. They MUST NOT reach BTRACE causal decision APIs.
"""

from __future__ import annotations

from typing import Any, Mapping, Set

# Explicit forbid-list for causal inference / diagnosis paths.
FORBIDDEN_CAUSAL_FIELDS: frozenset[str] = frozenset(
    {
        # Full / reference tree structure
        "btml_path",
        "btml_text",
        "full_tree",
        "reference_tree",
        "successful_tree",
        "stored_tree",
        "tree_structure",
        # Structural fingerprints that invite tree-diff diagnosis
        "node_signature",
        # Mission-success-driven priors
        "success_rate",
        # Stored diagnoses / repairs (writeback quarantine)
        "root_cause",
        "stored_root_cause",
        "previously_successful_repair",
        "known_repair",
        "expected_repair",
        # R1 diagnostic annotation payload keys
        "diagnostic_annotation",
        "diagnostics",
        "causal_status",
        # P9.1 repair lineage (observational only)
        "repair_lineage",
        "diagnosis_artifact_path",
        "kios_invoke_fingerprint",
        # Benchmark leakage
        "benchmark_expected_repair",
        "benchmark_labels",
        "ground_truth",
        "expected_root_cause",
        "mutation_answer",
    }
)

# Nested keys commonly found inside ExecutionRecord / BTCard dumps.
_NESTED_SCAN_KEYS = frozenset({"execution_history", "registry_card", "bt_card", "registry"})


class ForbiddenRegistryFlowError(ValueError):
    """Raised when a forbidden Registry field reaches a causal API surface."""


def _scan_mapping(payload: Mapping[str, Any], *, path: str, hits: Set[str]) -> None:
    for key, value in payload.items():
        key_s = str(key)
        here = f"{path}.{key_s}" if path else key_s
        if key_s in FORBIDDEN_CAUSAL_FIELDS:
            hits.add(here)
        if isinstance(value, Mapping):
            _scan_mapping(value, path=here, hits=hits)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                if isinstance(item, Mapping):
                    _scan_mapping(item, path=f"{here}[{i}]", hits=hits)


def find_forbidden_causal_fields(payload: Any) -> Set[str]:
    """Return dotted paths of forbidden fields present in ``payload``."""
    hits: Set[str] = set()
    if isinstance(payload, Mapping):
        _scan_mapping(payload, path="", hits=hits)
    return hits


def assert_no_forbidden_causal_payload(payload: Any, *, context: str = "") -> None:
    hits = find_forbidden_causal_fields(payload)
    if hits:
        where = f" ({context})" if context else ""
        raise ForbiddenRegistryFlowError(
            f"forbidden Registry fields in causal payload{where}: {sorted(hits)}"
        )


def strip_forbidden_for_causal_view(
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Return a shallow+recursive copy without forbidden keys.

    Intended for PASSIVE reporting views — not for inventing causal evidence.
    """
    out: dict[str, Any] = {}
    for key, value in payload.items():
        if str(key) in FORBIDDEN_CAUSAL_FIELDS:
            continue
        if isinstance(value, Mapping):
            out[str(key)] = strip_forbidden_for_causal_view(value)
        elif isinstance(value, list):
            cleaned = []
            for item in value:
                if isinstance(item, Mapping):
                    cleaned.append(strip_forbidden_for_causal_view(item))
                else:
                    cleaned.append(item)
            out[str(key)] = cleaned
        else:
            out[str(key)] = value
    return out


def causal_api_reject_registry_card(card_like: Mapping[str, Any]) -> None:
    """Hard reject if a BTCard-shaped object is passed into a causal API."""
    assert_no_forbidden_causal_payload(card_like, context="registry_card→causal_api")
