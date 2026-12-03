"""Contextual producer-role disambiguation (Prompt 3.5 / 3.7).

Evidence-only. No scoring totals, no repair search, no interventions.
Selects a unique non-dominated producer among already-qualified candidates
for a required predicate, or reports ambiguity.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.behavior_role import (
    ROLE_COMPAT_EXACT,
    ROLE_COMPAT_INCOMPATIBLE,
    ROLE_COMPAT_PARTIAL,
    ROLE_COMPAT_UNKNOWN,
    compare_parameter_roles,
    grounded_deletes,
    preserve_conflict,
)
from btrace.shared.domain_catalogue import apply_binding_to_text, parse_term

# Grounding ranks (higher = better). Not summed across dimensions into a score.
GROUNDING_FULL = 2
GROUNDING_PARTIAL = 1
GROUNDING_NONE = 0

EVIDENCE_RANKS = {
    "DIRECT_FEASIBLE": 4,
    "REQUIRES_ADDITIONAL_BEHAVIOR": 3,
    "PARTIALLY_GROUNDED": 2,
    "AMBIGUOUS": 1,
    "DEAD_END": 0,
    "TRUNCATED": 0,
}


@dataclass
class ProducerRoleContext:
    """Causal/dependency context for disambiguating producers of q (evidence only)."""

    required_predicate: str
    consumer: Optional[str] = None
    existing_behavior: Optional[str] = None
    existing_behavior_schema: Optional[str] = None
    existing_behavior_args: Set[str] = field(default_factory=set)
    consumer_args: Set[str] = field(default_factory=set)
    effect_frontier: Set[str] = field(default_factory=set)
    gap_ids: List[str] = field(default_factory=list)
    # Optional Prompt-3.6 local frontier diagnostics (not a score).
    frontier_diagnostics: Optional[Dict[str, Any]] = None
    # Prompt-3.7 structured role signature (optional / UNKNOWN-safe).
    expected_parameter_roles: Optional[Set[str]] = None
    must_preserve: Set[str] = field(default_factory=set)
    role_signature_diagnostics: Optional[Dict[str, Any]] = None


@dataclass
class ProducerCandidateEvidence:
    schema: str
    binding: Dict[str, Any] = field(default_factory=dict)
    unbound_parameters: List[str] = field(default_factory=list)
    grounding_status: Optional[str] = None
    binding_status: Optional[str] = None
    evidence_class: Optional[str] = None
    requirements_total: int = 0
    requirements_satisfied: int = 0
    requirements_unsatisfied: int = 0
    requirements_unknown: int = 0
    provides_templates: List[str] = field(default_factory=list)
    delete_templates: List[str] = field(default_factory=list)
    parameter_roles: Optional[Set[str]] = None
    role_descriptor: Optional[Dict[str, Any]] = None
    node_id: Optional[str] = None
    eliminated: bool = False
    elimination_reason: Optional[str] = None

    def grounding_rank(self) -> int:
        if self.unbound_parameters:
            return GROUNDING_PARTIAL if self.grounding_status in {
                "FULLY_GROUNDED",
                "GROUNDED",
            } else GROUNDING_NONE
        status = str(self.grounding_status or "")
        if status in {"FULLY_GROUNDED", "GROUNDED"} and not self.unbound_parameters:
            return GROUNDING_FULL
        if status in {"PARTIALLY_GROUNDED", "PARTIAL"} or self.unbound_parameters:
            return GROUNDING_PARTIAL
        if str(self.binding_status or "") == "GROUNDED" and not self.unbound_parameters:
            return GROUNDING_FULL
        return GROUNDING_NONE

    def feasibility_rank(self) -> int:
        """Higher is better. Contradicted requirements are weakest."""
        if str(self.binding_status or "") == "UNSATISFIABLE":
            return -2
        if self.evidence_class == "DEAD_END":
            return -2
        if self.requirements_unsatisfied > 0:
            return -1
        if self.requirements_unknown > 0:
            return 0
        if self.requirements_total > 0 and self.requirements_satisfied == self.requirements_total:
            return 2
        if self.requirements_unsatisfied == 0 and self.requirements_unknown == 0:
            return 1
        return 0

    def evidence_rank(self) -> int:
        return int(EVIDENCE_RANKS.get(str(self.evidence_class or ""), 0))

    def binding_values(self) -> Set[str]:
        return {str(v) for v in (self.binding or {}).values() if v is not None}

    def object_overlap(self, objs: Set[str]) -> int:
        if not objs:
            return 0
        return len(self.binding_values() & objs)

    def grounded_provides(self) -> Set[str]:
        out: Set[str] = set()
        binding = {str(k): str(v) for k, v in (self.binding or {}).items()}
        for template in self.provides_templates or []:
            grounded = apply_binding_to_text(str(template), binding)
            if grounded:
                out.add(str(grounded))
        return out

    def frontier_coverage(self, frontier: Set[str]) -> int:
        if not frontier:
            return 0
        return len(self.grounded_provides() & set(frontier))

    def grounded_delete_set(self) -> Set[str]:
        return grounded_deletes(self.delete_templates, self.binding or {})

    def role_compat_rank(self, ctx: ProducerRoleContext) -> int:
        """Structured role compatibility (Prompt 3.7).

        Ranks (higher better):
          2 — exact parameter-role match when both sides known, or UNKNOWN
              (unknown stays neutral so missing metadata is not a hard loss)
          1 — partial overlap of known role sets
          0 — known incompatible roles, or deletes a must-preserve predicate

        Object types alone are not used here.
        """
        if ctx.must_preserve and preserve_conflict(self.grounded_delete_set(), set(ctx.must_preserve)):
            return 0
        status = compare_parameter_roles(
            None if self.parameter_roles is None else set(self.parameter_roles),
            None if ctx.expected_parameter_roles is None else set(ctx.expected_parameter_roles),
        )
        if status == ROLE_COMPAT_EXACT:
            return 2
        if status == ROLE_COMPAT_UNKNOWN:
            return 2  # neutral with exact: do not punish missing metadata
        if status == ROLE_COMPAT_PARTIAL:
            return 1
        if status == ROLE_COMPAT_INCOMPATIBLE:
            return 0
        return 2

    def consumer_compat_rank(self, ctx: ProducerRoleContext) -> int:
        """Compatibility with consumer/predicate objects (hard dimension)."""
        needed = set(ctx.consumer_args) | set(predicate_arg_constants(ctx.required_predicate))
        needed = {x for x in needed if x and not str(x).startswith("?")}
        if not needed:
            return 1
        vals = self.binding_values()
        pred_args = predicate_arg_constants(ctx.required_predicate)
        if pred_args and pred_args <= vals:
            return 2
        if vals & needed:
            return 1
        return 0

    def existing_overlap_rank(self, ctx: ProducerRoleContext) -> int:
        """Overlap with existing role occupant A (soft; cannot alone decide)."""
        return self.object_overlap(ctx.existing_behavior_args)

    def hard_tuple(self, ctx: ProducerRoleContext) -> Tuple[int, ...]:
        return (
            self.grounding_rank(),
            self.feasibility_rank(),
            self.evidence_rank(),
            self.consumer_compat_rank(ctx),
            self.frontier_coverage(ctx.effect_frontier),
            self.role_compat_rank(ctx),
        )

    def soft_tuple(self, ctx: ProducerRoleContext) -> Tuple[int, ...]:
        return (self.existing_overlap_rank(ctx),)

    def dimension_tuple(self, ctx: ProducerRoleContext) -> Tuple[int, ...]:
        return self.hard_tuple(ctx) + self.soft_tuple(ctx)


@dataclass
class DisambiguationResult:
    selected_schema: Optional[str]
    ambiguous: bool
    candidate_set: List[str]
    eliminated: List[Dict[str, str]] = field(default_factory=list)
    non_dominated: List[str] = field(default_factory=list)
    dominance_notes: List[str] = field(default_factory=list)
    ambiguity_reason: Optional[str] = None
    path: str = "contextual_dominance"
    frontier: Optional[Dict[str, Any]] = None
    role_signature: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "selected_schema": self.selected_schema,
            "ambiguous": self.ambiguous,
            "candidate_set": list(self.candidate_set),
            "eliminated": list(self.eliminated),
            "non_dominated": list(self.non_dominated),
            "dominance_notes": list(self.dominance_notes),
            "ambiguity_reason": self.ambiguity_reason,
            "path": self.path,
        }
        if self.frontier is not None:
            out["frontier"] = dict(self.frontier)
        if self.role_signature is not None:
            out["role_signature"] = dict(self.role_signature)
        return out


def _hard_eliminate(cand: ProducerCandidateEvidence) -> Optional[str]:
    if str(cand.binding_status or "") == "UNSATISFIABLE":
        return "binding_unsatisfiable"
    if cand.evidence_class == "DEAD_END":
        return "evidence_class_dead_end"
    if cand.requirements_unsatisfied > 0:
        return "requirements_contradicted_by_observation"
    return None


def dominates(
    left: ProducerCandidateEvidence,
    right: ProducerCandidateEvidence,
    ctx: ProducerRoleContext,
) -> bool:
    """Hard-dimension dominance only. Soft (A-arg overlap) never decides alone."""
    hard_l = left.hard_tuple(ctx)
    hard_r = right.hard_tuple(ctx)
    if any(a < b for a, b in zip(hard_l, hard_r)):
        return False
    return any(a > b for a, b in zip(hard_l, hard_r))


def disambiguate_producers(
    candidates: Sequence[ProducerCandidateEvidence],
    ctx: ProducerRoleContext,
) -> DisambiguationResult:
    """Return a unique non-dominated winner or ambiguity.

    Operates only on the provided candidate set (already q-qualified).
    Deterministic: candidates sorted by schema before comparison.
    """
    frontier_diag = ctx.frontier_diagnostics
    role_diag = ctx.role_signature_diagnostics

    def _finish(result: DisambiguationResult) -> DisambiguationResult:
        result.frontier = frontier_diag
        result.role_signature = role_diag
        return result

    ordered = sorted(candidates, key=lambda c: str(c.schema))
    schemas = [c.schema for c in ordered]
    if not ordered:
        return _finish(
            DisambiguationResult(
                selected_schema=None,
                ambiguous=True,
                candidate_set=[],
                ambiguity_reason="empty_candidate_set",
            )
        )
    if len(ordered) == 1:
        return _finish(
            DisambiguationResult(
                selected_schema=ordered[0].schema,
                ambiguous=False,
                candidate_set=schemas,
                non_dominated=[ordered[0].schema],
                path="unique_prequalified",
                dominance_notes=[
                    f"{ordered[0].schema}: sole qualified producer for {ctx.required_predicate}"
                ],
            )
        )

    eliminated: List[Dict[str, str]] = []
    surviving: List[ProducerCandidateEvidence] = []
    for cand in ordered:
        reason = _hard_eliminate(cand)
        if reason:
            cand.eliminated = True
            cand.elimination_reason = reason
            eliminated.append({"schema": cand.schema, "reason": reason})
        else:
            surviving.append(cand)

    if not surviving:
        return _finish(
            DisambiguationResult(
                selected_schema=None,
                ambiguous=True,
                candidate_set=schemas,
                eliminated=eliminated,
                ambiguity_reason="all_candidates_eliminated",
            )
        )
    if len(surviving) == 1:
        win = surviving[0]
        notes = [f"{e['schema']} eliminated: {e['reason']}" for e in eliminated]
        notes.append(
            f"{win.schema} uniquely survives hard elimination for {ctx.required_predicate}"
        )
        return _finish(
            DisambiguationResult(
                selected_schema=win.schema,
                ambiguous=False,
                candidate_set=schemas,
                eliminated=eliminated,
                non_dominated=[win.schema],
                dominance_notes=notes,
                path="hard_elimination",
            )
        )

    non_dom: List[ProducerCandidateEvidence] = []
    notes: List[str] = [f"{e['schema']} eliminated: {e['reason']}" for e in eliminated]
    hard_labels = [
        "grounding",
        "feasibility",
        "evidence_class",
        "consumer_object_compat",
        "causal_frontier_coverage",
        "behavior_role_compat",
    ]
    for cand in surviving:
        dominated = False
        for other in surviving:
            if other.schema == cand.schema:
                continue
            if dominates(other, cand, ctx):
                dominated = True
                dims_o = other.hard_tuple(ctx)
                dims_c = cand.hard_tuple(ctx)
                better = [
                    f"{label}:{b}->{a}"
                    for label, a, b in zip(hard_labels, dims_o, dims_c)
                    if a > b
                ]
                notes.append(
                    f"{cand.schema} dominated by {other.schema} ({', '.join(better)})"
                )
                break
        if not dominated:
            non_dom.append(cand)

    non_dom_schemas = [c.schema for c in non_dom]
    if len(non_dom) == 1:
        win = non_dom[0]
        notes.append(
            f"{win.schema} uniquely non-dominated for role context "
            f"q={ctx.required_predicate} C={ctx.consumer} A={ctx.existing_behavior}"
        )
        return _finish(
            DisambiguationResult(
                selected_schema=win.schema,
                ambiguous=False,
                candidate_set=schemas,
                eliminated=eliminated,
                non_dominated=non_dom_schemas,
                dominance_notes=notes,
                path="contextual_dominance",
            )
        )

    # Soft-only differences are recorded but do not select a winner.
    if len(non_dom) > 1:
        soft = [(c.schema, c.soft_tuple(ctx)) for c in non_dom]
        notes.append(
            f"soft_existing_overlap_not_decisive: {soft}"
        )

    return _finish(
        DisambiguationResult(
            selected_schema=None,
            ambiguous=True,
            candidate_set=schemas,
            eliminated=eliminated,
            non_dominated=non_dom_schemas,
            dominance_notes=notes,
            ambiguity_reason="multiple_non_dominated_producers",
            path="contextual_dominance",
        )
    )


def action_args(name: Optional[str]) -> Set[str]:
    if not name:
        return set()
    import re

    m = re.search(r"\((.*)\)\s*$", str(name))
    if m is None:
        return set()
    return {a.strip() for a in m.group(1).split(",") if a.strip()}


def predicate_arg_constants(key: Optional[str]) -> Set[str]:
    if not key:
        return set()
    _fun, args = parse_term(key)
    return {str(a) for a in args if a is not None and not str(a).startswith("?")}
