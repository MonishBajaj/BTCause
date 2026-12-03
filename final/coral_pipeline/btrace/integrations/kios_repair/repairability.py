"""Map BTRACE intervention kinds → interface repairability classes."""

from __future__ import annotations

from typing import Any, Dict, FrozenSet, Iterable, Mapping, Optional, Sequence

from btrace.integrations.kios_repair.dto import (
    REPAIR_CF_ONLY,
    REPAIR_DIRECT,
    REPAIR_HINT,
    REPAIR_NONE,
)

# Confirmed against kios-main capabilities (LLM may rewrite JSON trees;
# cannot remove injected runtime faults as deployable edits).
INTERVENTION_REPAIRABILITY = {
    "INSERT_BEHAVIOR": REPAIR_DIRECT,
    "REPLACE_BEHAVIOR": REPAIR_DIRECT,
    "REMOVE_NODE": REPAIR_DIRECT,
    "REBIND_PARAMETER": REPAIR_DIRECT,  # via JSON rewrite / param names
    "STATE_INITIALIZATION_REPAIR": REPAIR_HINT,
    "ENVIRONMENT_INITIALIZATION_REPAIR": REPAIR_HINT,
    "ENSURE_STATE_BEFORE_BEHAVIOR": REPAIR_HINT,
    "REACHABILITY_REPAIR": REPAIR_HINT,
    "ORDER_REPAIR": REPAIR_HINT,
    "REMOVE_EXECUTION_FAULT": REPAIR_CF_ONLY,
    "REMOVE_EFFECT_FAULT": REPAIR_CF_ONLY,
    "UNSUPPORTED_INTERVENTION": REPAIR_NONE,
}

# Hypothesis type → default intervention kind when escalation row missing
HYP_DEFAULT_INTERVENTION = {
    "MISSING_BEHAVIOR_CANDIDATE": "INSERT_BEHAVIOR",
    "BEHAVIOR_SUBSTITUTION_CANDIDATE": "REPLACE_BEHAVIOR",
    "UNEXPECTED_STRUCTURE_CANDIDATE": "REMOVE_NODE",
    "PARAMETER_GROUNDING_MISMATCH": "REBIND_PARAMETER",
    "STATE_REQUIREMENT_FAILURE": "STATE_INITIALIZATION_REPAIR",
    "ENVIRONMENTAL_STATE_FAILURE": "ENVIRONMENT_INITIALIZATION_REPAIR",
    "MID_RUN_STATE_LOSS": "ENSURE_STATE_BEFORE_BEHAVIOR",
    "BEHAVIOR_EXECUTION_FAILURE": "REMOVE_EXECUTION_FAULT",
    "BEHAVIOR_EFFECT_FAILURE": "REMOVE_EFFECT_FAULT",
    "REACHABILITY_CANDIDATE": "REACHABILITY_REPAIR",
    "ORDERING_CANDIDATE": "ORDER_REPAIR",
}

_NO_PRODUCER_NOTES = frozenset(
    {
        "no_known_producer",
        "no_declared_producer_in_catalogue",
    }
)

# Step-9 gap fields that, when non-empty, prove *some* behavior could establish
# the predicate.
_PRODUCER_LIST_KEYS = (
    "producer_candidates",
    "qualified_domain_producers",
    "producer_candidate_records",
    "in_tree_candidates",
    "off_tree_candidates",
)
_PRODUCER_SCALAR_KEYS = (
    "producer_behavior",
    "off_tree_producer_candidate",
)

# Only a predicate Step 8/9 classified as a genuine state requirement may be
# deleted. MECHANISM predicates (KIOS ``can_place_to`` / ``can_screw_to`` /
# ``can_manipulate``) are static domain axioms: they are declared in
# world_definition.json and legitimately have no producing action, so "no
# producer" means "should have held at init", not "illegitimate check".
# Deleting those would be the exact mistake this routing exists to avoid.
_REMOVABLE_SEMANTIC_ROLES = frozenset({"STATE_REQUIREMENT"})


def _predicate_key_of_gap(gap: Mapping[str, Any]) -> Optional[str]:
    pred = gap.get("state_predicate")
    if isinstance(pred, Mapping):
        key = pred.get("key")
        if key:
            return str(key)
    key = gap.get("state_key") or gap.get("predicate")
    return str(key) if key else None


def gap_producer_candidate_count(gap: Mapping[str, Any]) -> int:
    """How many producer candidates a single Step-9 gap records.

    Counts both the gap's top-level ``producer_candidates`` and the richer
    per-population lists nested under ``evidence``. A single gap reporting zero
    is NOT sufficient to call the predicate an orphan -- see
    :func:`orphan_state_predicates`.
    """
    total = 0
    sources = [gap]
    ev = gap.get("evidence")
    if isinstance(ev, Mapping):
        sources.append(ev)
    for src in sources:
        for key in _PRODUCER_LIST_KEYS:
            val = src.get(key)
            if isinstance(val, (list, tuple, set)):
                total += len(val)
        for key in _PRODUCER_SCALAR_KEYS:
            if src.get(key):
                total += 1
    return total


def summarize_gap_predicates(
    gaps: Optional[Iterable[Mapping[str, Any]]],
) -> Dict[str, Dict[str, Any]]:
    """predicate key -> aggregated producer/role evidence over all its gap rows.

    Aggregation across rows is essential: BTRACE emits several gap rows per
    predicate and the ``UNSATISFIED_REQUIREMENT`` row carries an empty
    ``producer_candidates`` list even when a real producer exists (peg_slot
    Fault #5), which a per-row test would misread as an orphan.

    Keys present here are exactly the predicates Step 9 reported on, letting
    callers distinguish "gap data says zero producers" from "no gap data".
    """
    out: Dict[str, Dict[str, Any]] = {}
    if not gaps:
        return out
    for gap in gaps:
        if not isinstance(gap, Mapping):
            continue
        key = _predicate_key_of_gap(gap)
        if not key:
            continue
        rec = out.setdefault(
            key, {"producers": 0, "structural_unknown": False, "roles": set()}
        )
        rec["producers"] += gap_producer_candidate_count(gap)
        ev = gap.get("evidence")
        if isinstance(ev, Mapping) and ev.get("structural_unknown_candidate"):
            rec["structural_unknown"] = True
        role = gap.get("semantic_role")
        if role is None:
            pred = gap.get("state_predicate")
            if isinstance(pred, Mapping):
                meta = pred.get("metadata")
                if isinstance(meta, Mapping):
                    role = meta.get("semantic_role")
        if role:
            rec["roles"].add(str(role))
    return out


def gap_predicate_producer_counts(
    gaps: Optional[Iterable[Mapping[str, Any]]],
) -> Dict[str, int]:
    """predicate key -> producer candidates summed over all its gap rows."""
    return {k: v["producers"] for k, v in summarize_gap_predicates(gaps).items()}


def orphan_state_predicates(
    gaps: Optional[Iterable[Mapping[str, Any]]],
) -> FrozenSet[str]:
    """Predicate keys whose precondition is illegitimate and should be deleted.

    All three conditions must hold:

    1. Zero producer candidates across *every* gap row for the predicate --
       nothing in the tree or the domain catalogue can establish it.
    2. Step 9 flagged the consumer as ``structural_unknown_candidate`` -- BTRACE
       itself could not account for the node structurally.
    3. The predicate's semantic role is STATE_REQUIREMENT, not MECHANISM /
       OUTCOME -- see :data:`_REMOVABLE_SEMANTIC_ROLES`.

    Conditions 2 and 3 are what separate a genuine orphan (peg_slot Fault #1's
    ``seating_confirmed(peg_green)``, absent from world_definition.json) from a
    declared-but-unproduced domain axiom (``can_place_to(...)``). Without them
    this routing deletes legitimate feasibility checks.

    Returns an empty set when no gap data is available, so callers fall back to
    their existing behavior rather than guessing.
    """
    out = set()
    for key, rec in summarize_gap_predicates(gaps).items():
        if rec["producers"] != 0:
            continue
        if not rec["structural_unknown"]:
            continue
        if not (rec["roles"] & _REMOVABLE_SEMANTIC_ROLES):
            continue
        out.add(key)
    return frozenset(out)



def has_no_known_producer(
    *,
    evidence: Optional[Mapping[str, Any]] = None,
    producer_candidates: Optional[Sequence[Any]] = None,
) -> bool:
    """True when the required state has no catalogue/tree producer candidates.

    Init-repair is only coherent when some real producer/domain fact could
    plausibly have established the predicate. Empty producer lists (with or
    without structural_unknown / no_known_producer notes) mean the requirement
    itself is the orphan — route to REMOVE_NODE instead.
    """
    ev: Mapping[str, Any] = evidence or {}
    if producer_candidates is None and "producer_candidates" in ev:
        producer_candidates = ev.get("producer_candidates")  # type: ignore[assignment]
    if producer_candidates is not None:
        return len(list(producer_candidates)) == 0
    if ev.get("no_known_producer") is True:
        return True
    note = ev.get("note")
    if note in _NO_PRODUCER_NOTES:
        return True
    nested = ev.get("evidence") if isinstance(ev.get("evidence"), Mapping) else {}
    if isinstance(nested, Mapping):
        if nested.get("note") in _NO_PRODUCER_NOTES:
            return True
        if nested.get("no_known_producer") is True:
            return True
    return False


def intervention_for_state_requirement_failure(
    *,
    evidence: Optional[Mapping[str, Any]] = None,
    producer_candidates: Optional[Sequence[Any]] = None,
    no_producer: Optional[bool] = None,
    default: str = "STATE_INITIALIZATION_REPAIR",
) -> str:
    """Map STATE_REQUIREMENT_FAILURE → REMOVE_NODE when no producers exist.

    ``no_producer`` is the authoritative signal when the caller has aggregated
    Step-9 gap data (see :func:`orphan_state_predicates`); it overrides the
    weaker per-hypothesis ``evidence`` heuristics in both directions.
    """
    if no_producer is not None:
        return "REMOVE_NODE" if no_producer else default
    if has_no_known_producer(
        evidence=evidence, producer_candidates=producer_candidates
    ):
        return "REMOVE_NODE"
    return default


def classify_repairability(intervention_kind: Optional[str]) -> str:
    if not intervention_kind:
        return REPAIR_NONE
    return INTERVENTION_REPAIRABILITY.get(str(intervention_kind), REPAIR_NONE)


def default_intervention_for_hypothesis(
    hypothesis_type: Optional[str],
    *,
    evidence: Optional[Mapping[str, Any]] = None,
    producer_candidates: Optional[Sequence[Any]] = None,
    no_producer: Optional[bool] = None,
) -> Optional[str]:
    if not hypothesis_type:
        return None
    kind = HYP_DEFAULT_INTERVENTION.get(str(hypothesis_type))
    if str(hypothesis_type) == "STATE_REQUIREMENT_FAILURE":
        return intervention_for_state_requirement_failure(
            evidence=evidence,
            producer_candidates=producer_candidates,
            no_producer=no_producer,
            default=kind or "STATE_INITIALIZATION_REPAIR",
        )
    return kind
