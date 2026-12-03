"""Assisted-arm authority policy + status-preserving NL guidance renderer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from btrace.integrations.kios_repair.dto import (
    FINAL_CONFIRMED,
    GUIDANCE_CONFIRMED,
    GUIDANCE_NONE,
    GUIDANCE_POSSIBLE,
    REPAIR_CF_ONLY,
    STATUS_INCONCLUSIVE,
    STATUS_POSSIBLE,
    STATUS_POSSIBLE_UNCONFIRMED,
    CausalCandidate,
    CausalDiagnosisPackage,
)


@dataclass
class AssistedAuthority:
    """What the BTRACE-assisted KIOS arm may treat as causal repair target."""

    guidance_status: str
    primary_candidates: List[CausalCandidate] = field(default_factory=list)
    excluded_candidates: List[CausalCandidate] = field(default_factory=list)
    failed_execution_node_name: Optional[str] = None
    notes: List[str] = field(default_factory=list)

    @property
    def has_btrace_repair_target(self) -> bool:
        return self.guidance_status in {GUIDANCE_CONFIRMED, GUIDANCE_POSSIBLE}

    def to_dict(self):
        return {
            "guidance_status": self.guidance_status,
            "primary_candidates": [c.to_dict() for c in self.primary_candidates],
            "excluded_candidates": [c.to_dict() for c in self.excluded_candidates],
            "failed_execution_node_name": self.failed_execution_node_name,
            "notes": list(self.notes),
            "has_btrace_repair_target": self.has_btrace_repair_target,
        }


def resolve_assisted_authority(pkg: CausalDiagnosisPackage) -> AssistedAuthority:
    """CONFIRMED > POSSIBLE(s) > NONE. Failed node is never causal authority."""
    failed_name = (
        pkg.failed_execution_node.name if pkg.failed_execution_node else None
    )
    notes = [
        "execution_context.failed_node is RUNTIME context only.",
        "In BTRACE-assisted mode, repair target authority follows BTRACE "
        "confirmed/possible causes — never reinterpret failed_node as root cause "
        "when BTRACE guidance exists.",
    ]

    if pkg.confirmed_root_cause is not None:
        notes.append(
            "Primary repair target authority = CONFIRMED BTRACE root cause."
        )
        return AssistedAuthority(
            guidance_status=GUIDANCE_CONFIRMED,
            primary_candidates=[pkg.confirmed_root_cause],
            excluded_candidates=list(pkg.excluded_root_causes),
            failed_execution_node_name=failed_name,
            notes=notes,
        )

    possibles = [
        c
        for c in pkg.possible_root_causes
        if c.causal_status
        in {STATUS_POSSIBLE, STATUS_INCONCLUSIVE, STATUS_POSSIBLE_UNCONFIRMED}
    ]
    if possibles:
        notes.append(
            "No confirmed cause; repair may reference ONLY these UNCONFIRMED "
            "BTRACE-supported possible causes. Do not invent another causal target."
        )
        if any(c.causal_status == STATUS_POSSIBLE_UNCONFIRMED for c in possibles):
            notes.append(
                "Some candidates are POSSIBLE_UNCONFIRMED: BTRACE generated "
                "evidence-backed hypotheses but did not confirm AC2/root cause. "
                "Do not treat them as BTRACE-confirmed."
            )
        return AssistedAuthority(
            guidance_status=GUIDANCE_POSSIBLE,
            primary_candidates=list(possibles),  # preserve ambiguity — all of them
            excluded_candidates=list(pkg.excluded_root_causes),
            failed_execution_node_name=failed_name,
            notes=notes,
        )

    notes.append(
        "No BTRACE-guided repair target (no confirmed, no eligible possible). "
        "Do NOT convert failed_node into an inferred BTRACE root cause. "
        "ORIGINAL_KIOS_MAIN baseline may still run separately."
    )
    return AssistedAuthority(
        guidance_status=GUIDANCE_NONE,
        primary_candidates=[],
        excluded_candidates=list(pkg.excluded_root_causes),
        failed_execution_node_name=failed_name,
        notes=notes,
    )


def _fmt_candidate(c: CausalCandidate) -> str:
    parts = []
    if c.display:
        parts.append(c.display)
    elif c.actual_proposition:
        parts.append(c.actual_proposition)
    else:
        parts.append(f"{c.hypothesis_type or 'cause'} subject={c.subject}")
    if c.counterfactual_value or c.counterfactual_repair:
        parts.append(
            f"counterfactual: {c.counterfactual_value or c.counterfactual_repair}"
        )
    if c.validated_intervention_kind:
        parts.append(f"validated_intervention_kind: {c.validated_intervention_kind}")
        if c.repairability == REPAIR_CF_ONLY:
            parts.append(
                "(COUNTERFACTUAL_ONLY — causal info only; not a deployable KIOS tree edit)"
            )
        else:
            parts.append(f"repairability: {c.repairability}")
    parts.append(f"status: {c.causal_status}")
    if c.btrace_causal_status:
        parts.append(f"btrace_causal_status: {c.btrace_causal_status}")
    if c.guidance_reason:
        parts.append(f"guidance_reason: {c.guidance_reason}")
    if c.limitations:
        parts.append(f"limitations: {'; '.join(c.limitations)}")
    return " | ".join(parts)


def render_causal_guidance(pkg: CausalDiagnosisPackage) -> str:
    """Deterministic NL section for a future assisted prompt. No LLM. No status inflation."""
    auth = resolve_assisted_authority(pkg)
    lines: List[str] = ["BTRACE CAUSAL GUIDANCE", ""]

    if auth.guidance_status == GUIDANCE_CONFIRMED:
        c = auth.primary_candidates[0]
        lines.append(
            "BTRACE causally confirmed a root cause for this failure. "
            "In BTRACE-assisted mode, repair reasoning must be anchored to this "
            "confirmed cause — not to the runtime failed node alone."
        )
        lines.append(f"Confirmed root cause: {_fmt_candidate(c)}")
        if c.repairability == REPAIR_CF_ONLY:
            lines.append(
                "Note: the associated intervention is COUNTERFACTUAL_ONLY. "
                "Use the cause information; do not treat the CF intervention as "
                "an automatic production tree edit."
            )
    elif auth.guidance_status == GUIDANCE_POSSIBLE:
        if len(auth.primary_candidates) == 1:
            lines.append(
                "BTRACE did not confirm a final root cause. It identified the "
                "following unconfirmed causal hypothesis as still plausible. "
                "Treat it as POSSIBLE / UNCONFIRMED only."
            )
        else:
            lines.append(
                "BTRACE found multiple unresolved causal hypotheses and did not "
                "determine which is correct. All of the following remain plausible "
                "and UNCONFIRMED. Do not arbitrarily collapse them to one."
            )
        param_ambig = [
            c
            for c in auth.primary_candidates
            if c.hypothesis_type == "PARAMETER_GROUNDING_MISMATCH"
            and any(
                str(x).startswith("parameter_ambiguity_group=")
                for x in (c.limitations or [])
            )
        ]
        if len(param_ambig) >= 2:
            lines.append(
                "Parameter localization ambiguity: runtime evidence supports "
                "both a producer-side binding explanation and a consumer-side "
                "binding explanation for the same grounding conflict. "
                "Do not rank them; do not invent a preferred locus."
            )
        for i, c in enumerate(auth.primary_candidates, 1):
            lines.append(f"  Possible cause {i}: {_fmt_candidate(c)}")
    else:
        lines.append(
            "BTRACE did not identify a confirmed or supported uncontradicted "
            "causal repair target."
        )
        if pkg.final_status != FINAL_CONFIRMED:
            lines.append(
                f"Final diagnosis status: {pkg.final_status} "
                f"(primary_root_cause_v2={pkg.primary_root_cause_v2!r})."
            )

    if auth.excluded_candidates:
        lines.append("")
        lines.append(
            "BTRACE tested and contradicted the following hypothesis; do not use "
            "it as the primary repair target:"
        )
        for c in auth.excluded_candidates:
            lines.append(f"  Excluded: {_fmt_candidate(c)}")

    if auth.failed_execution_node_name:
        lines.append("")
        lines.append(
            f"Execution context (not causal authority): failed_node="
            f"{auth.failed_execution_node_name!r}."
        )

    for n in auth.notes:
        lines.append(f"- {n}")

    return "\n".join(lines)
