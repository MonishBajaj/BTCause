"""R7 evaluation helpers — no causal-semantic changes.

Catalogue filtering and metric harvest for scientific ablation studies.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

from btrace.shared.domain_catalogue import CatalogueEntry, DomainBehaviorCatalogue, InMemoryDomainBehaviorCatalogue


def filter_catalogue(
    base: DomainBehaviorCatalogue,
    *,
    exclude_schemas: Sequence[str],
) -> InMemoryDomainBehaviorCatalogue:
    """Return a catalogue copy with selected schemas removed (knowledge ablation)."""
    excluded: Set[str] = {str(s) for s in exclude_schemas}
    kept: List[CatalogueEntry] = [
        e for e in base.iter_behaviors() if e.behavior_id not in excluded
    ]
    return InMemoryDomainBehaviorCatalogue(kept)


def progressive_exclude(
    all_schemas: Sequence[str],
    *,
    fraction: float,
    seed: str = "r7_ablation",
) -> List[str]:
    """Deterministic subset to exclude (knowledge-availability stress test)."""
    schemas = sorted(all_schemas)
    n = int(round(len(schemas) * float(fraction)))
    # Stable selection: hash-order then take first n
    import hashlib

    def key(s: str) -> str:
        return hashlib.sha256(f"{seed}:{s}".encode()).hexdigest()

    ordered = sorted(schemas, key=key)
    return ordered[:n]


def _as_int(val: Any, default: int = 0) -> int:
    if val is None:
        return default
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, int):
        return val
    text = str(val)
    if "/" in text:
        try:
            return int(text.split("/")[0])
        except ValueError:
            return default
    try:
        return int(float(text))
    except ValueError:
        return default


def suite_metrics(overall_json: Path) -> Dict[str, Any]:
    """Extract corrected-fidelity headline metrics from a benchmark summary."""
    data = json.loads(overall_json.read_text(encoding="utf-8"))
    combined = data.get("combined") or {}
    tier = (data.get("tier2") or {}).get("metrics") or {}
    phase6 = (data.get("phase6") or {}).get("metrics") or {}
    rows = list((data.get("tier2") or {}).get("rows") or []) + list(
        (data.get("phase6") or {}).get("rows") or []
    )
    by_name: Dict[str, Mapping[str, Any]] = {}
    for r in rows:
        if isinstance(r, Mapping) and r.get("scenario"):
            by_name[str(r["scenario"])] = r

    v2 = combined.get("v2") or "UNKNOWN"
    wrong = _as_int(tier.get("v2_wrong_answer"))
    wrong = max(wrong, _as_int(phase6.get("v2_wrong_answer")))

    available = 0
    abstention = 0
    for r in by_name.values():
        if r.get("btrace_v2_available"):
            available += 1
        if r.get("btrace_v2_abstention"):
            abstention += 1

    n = len(by_name) or 12
    correct = 0
    if isinstance(v2, str) and "/" in v2:
        try:
            correct = int(v2.split("/")[0])
            n = int(v2.split("/")[1])
        except ValueError:
            correct = _as_int(tier.get("btrace_v2_match")) + _as_int(
                phase6.get("btrace_v2_match")
            )
    else:
        correct = _as_int(tier.get("btrace_v2_match")) + _as_int(
            phase6.get("btrace_v2_match")
        )

    resolved_precision = None
    if available > 0:
        resolved_precision = round(max(available - wrong, 0) / available, 4)

    return {
        "combined_v2": v2,
        "correct": correct,
        "wrong_available": wrong,
        "n_scenarios": n,
        "v2_available": available,
        "v2_abstention": abstention,
        "unknown_or_unresolved": max(n - correct, 0),
        "resolved_precision_approx": resolved_precision,
        "tier2_metrics": {k: tier[k] for k in list(tier)[:30]},
        "phase6_metrics": {k: phase6[k] for k in list(phase6)[:30]},
    }


def contribution_class(
    *,
    registry_only: bool,
    final_changed: bool,
    template_used: bool,
    coverage_restored: bool,
) -> str:
    if coverage_restored:
        return "CAUSAL_COVERAGE_RESTORED"
    if template_used and not final_changed:
        return "TEMPLATE_MATERIALIZATION"
    if registry_only and not final_changed:
        return "SEMANTIC_SUPPLEMENT"
    if not registry_only and not final_changed:
        return "SEMANTIC_REDUNDANCY"
    if not final_changed:
        return "NO_CAUSAL_EFFECT"
    return "NO_CAUSAL_EFFECT"
