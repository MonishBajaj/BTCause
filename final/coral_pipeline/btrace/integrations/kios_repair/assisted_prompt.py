"""
K2 assisted prompt composition — outside original kios-main.

Appends structured BTRACE causal guidance to the repair prompt without
modifying kios-main prompt files or the iterative_generation_chain internals.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set

from btrace.integrations.kios_repair.dto import (
    FORBIDDEN_ORACLE_KEYS,
    GUIDANCE_CONFIRMED,
    GUIDANCE_NONE,
    GUIDANCE_POSSIBLE,
    REPAIR_CF_ONLY,
    REPAIR_DIRECT,
    REPAIR_HINT,
    CausalCandidate,
    CausalDiagnosisPackage,
)
from btrace.integrations.kios_repair.guidance import (
    AssistedAuthority,
    render_causal_guidance,
    resolve_assisted_authority,
)
from btrace.integrations.kios_repair.structural_guidance_renderer import (
    STRUCTURAL_RENDERER_VERSION,
    render_minimal_edit_constraint,
    render_structural_guidance,
)

ORIGINAL_PROMPT_VERSION = "iterative_standalone"
ASSISTED_GUIDANCE_TEMPLATE_VERSION = "k2.1.0"

_AUTHORITY_PREAMBLE = """
=== BTRACE-ASSISTED REPAIR MODE ===
BTRACE causal guidance determines the causal repair target for this attempt.
Do NOT infer an alternative root cause from the failed execution node alone.
The failed execution node is runtime context only — not causal authority.
When BTRACE guidance conflicts with blaming only the failed node, follow BTRACE.
""".strip()


def compose_assisted_target(
    original_target: str,
    pkg: CausalDiagnosisPackage,
    *,
    authority: Optional[AssistedAuthority] = None,
    include_structural: bool = True,
) -> str:
    """Augment the original task target with BTRACE guidance (wrapper-only)."""
    auth = authority or resolve_assisted_authority(pkg)
    if auth.guidance_status == GUIDANCE_NONE:
        raise NoBtraceGuidedRepairTarget(
            "BTRACE_ASSISTED_KIOS: NO_BTRACE_GUIDED_REPAIR_TARGET"
        )

    sections: List[str] = [
        str(original_target or "").strip(),
        "",
        _AUTHORITY_PREAMBLE,
        "",
        render_causal_guidance(pkg),
    ]

    if auth.guidance_status == GUIDANCE_CONFIRMED:
        sections.extend(_confirmed_instructions(auth.primary_candidates[0]))
    elif auth.guidance_status == GUIDANCE_POSSIBLE:
        if len(auth.primary_candidates) == 1:
            sections.extend(_single_possible_instructions(auth.primary_candidates[0]))
        else:
            sections.extend(_multiple_possible_instructions(auth.primary_candidates))

    sections.extend(_excluded_instructions(auth.excluded_candidates))

    if include_structural:
        structural = render_structural_guidance(pkg, auth)
        if structural:
            sections.extend(["", structural, "", render_minimal_edit_constraint()])

    return "\n".join(sections).strip()


def compose_assisted_target_p7_causal_only(
    original_target: str,
    pkg: CausalDiagnosisPackage,
    *,
    authority: Optional[AssistedAuthority] = None,
) -> str:
    """P7 causal-only prompt (no structural block) — for diff audits."""
    return compose_assisted_target(
        original_target, pkg, authority=authority, include_structural=False
    )


def _confirmed_instructions(c: CausalCandidate) -> List[str]:
    lines = [
        "",
        "=== CONFIRMED REPAIR INSTRUCTION ===",
        "BTRACE has causally confirmed the following failure cause.",
        "Repair the Behavior Tree so that this diagnosed cause is addressed.",
        "Do not replace the diagnosed cause with an independent diagnosis based "
        "only on the failed execution node.",
        f"cause_type: {c.cause_type}",
        f"subject: {c.subject}",
        f"observed: {c.observed_value or c.actual_proposition or c.display}",
        f"counterfactual: {c.counterfactual_value or c.counterfactual_repair}",
    ]
    if c.binding:
        lines.append(f"binding: {c.binding}")
    if c.validated_intervention_kind:
        lines.append(f"validated_intervention_kind: {c.validated_intervention_kind}")
        if c.repairability == REPAIR_DIRECT:
            lines.append(
                "This intervention is DIRECTLY_REPAIRABLE — you may use it as a "
                "strong repair hint, but still output a complete valid behavior tree."
            )
        elif c.repairability == REPAIR_HINT:
            lines.append(
                "This is REPAIR_HINT_ONLY — describe the causal problem; determine "
                "how to address it in the tree without a mandated structural edit."
            )
        elif c.repairability == REPAIR_CF_ONLY:
            lines.append(
                "Intervention is COUNTERFACTUAL_ONLY — use causal information only; "
                "do not treat as an automatic production tree edit."
            )
    if c.limitations:
        lines.append(f"limitations: {'; '.join(c.limitations)}")
    return lines


def _single_possible_instructions(c: CausalCandidate) -> List[str]:
    return [
        "",
        "=== POSSIBLE (UNCONFIRMED) REPAIR INSTRUCTION ===",
        "BTRACE did not confirm a final root cause.",
        "It identified the following causal hypothesis as still possible and "
        "uncontradicted.",
        "If proposing a BTRACE-guided repair, constrain the repair to this possible "
        "cause.",
        "Do not treat it as confirmed.",
        f"hypothesis_id: {c.hypothesis_id}",
        f"hypothesis_type: {c.hypothesis_type}",
        f"subject: {c.subject}",
        f"status: {c.causal_status} (UNCONFIRMED)",
        f"display: {c.display}",
    ]


def _multiple_possible_instructions(candidates: List[CausalCandidate]) -> List[str]:
    lines = [
        "",
        "=== MULTIPLE POSSIBLE (UNCONFIRMED) REPAIR INSTRUCTION ===",
        "BTRACE did not determine which of the following possible causal hypotheses "
        "is correct.",
        "The repair must remain grounded in this set.",
        "Do not invent an unrelated causal target.",
        "Do not claim any hypothesis is confirmed.",
        "Listing order does not imply confidence or preference.",
    ]
    for i, c in enumerate(candidates, 1):
        lines.append(
            f"  Possible {i}: id={c.hypothesis_id} type={c.hypothesis_type} "
            f"subject={c.subject} status={c.causal_status} display={c.display}"
        )
    return lines


def _excluded_instructions(excluded: List[CausalCandidate]) -> List[str]:
    if not excluded:
        return []
    lines = [
        "",
        "=== EXCLUDED (DO NOT USE AS PRIMARY TARGET) ===",
        "BTRACE tested and contradicted the following; do not use as primary "
        "repair target:",
    ]
    for c in excluded:
        lines.append(f"  - {c.hypothesis_id or c.cause_id}: {c.display or c.subject}")
    return lines


class NoBtraceGuidedRepairTarget(Exception):
    """Raised when assisted arm has no BTRACE-guided repair target."""


def build_invoke_request(
    *,
    target: str,
    initial_world_state: Dict[str, Any],
    runtime_world_state: Optional[Dict[str, Any]],
    last_behavior_tree: Dict[str, Any],
    last_failed_node: Optional[Dict[str, Any]],
    arm: str,
    btrace_diagnosis: Optional[CausalDiagnosisPackage] = None,
) -> Dict[str, Any]:
    """Build chain.invoke dict for ORIGINAL or BTRACE_ASSISTED arm."""
    from btrace.integrations.kios_repair.context import ARM_ASSISTED, ARM_ORIGINAL

    if arm == ARM_ORIGINAL:
        effective_target = target
    elif arm == ARM_ASSISTED:
        if btrace_diagnosis is None:
            raise ValueError("assisted arm requires btrace_diagnosis")
        effective_target = compose_assisted_target(target, btrace_diagnosis)
    else:
        raise ValueError(f"unknown arm {arm!r}")

    return {
        "target": effective_target,
        "initial_world_state": initial_world_state,
        "runtime_world_state": runtime_world_state,
        "last_behavior_tree": last_behavior_tree,
        "last_failed_node": last_failed_node,
    }


def assert_prompt_no_leakage(
    rendered: str,
    *,
    arm: str,
    allowed_btrace_text: Optional[Set[str]] = None,
) -> None:
    """Reject oracle/reference leakage before model invocation."""
    lower = rendered.lower()

    def _without_safe_denials(text: str) -> str:
        # ``no_reference_tree`` is an explicit anti-oracle flag; its substring
        # must not trip the ``reference_tree`` ban (see lamp_auto_pipeline).
        return (
            text.replace("no_reference_tree", "")
            .replace("no reference tree", "")
        )

    scanned = _without_safe_denials(lower)
    for key in FORBIDDEN_ORACLE_KEYS:
        if key.replace("_", " ") in scanned or key in scanned:
            raise PromptLeakageError(f"forbidden oracle key {key!r} in prompt")

    forbidden_phrases = [
        "expected root cause",
        "ground truth repair",
        "reference tree",
        "oracle blame",
        "planted mutation",
    ]
    for phrase in forbidden_phrases:
        if phrase in scanned:
            raise PromptLeakageError(f"forbidden phrase {phrase!r} in prompt")

    from btrace.integrations.kios_repair.context import ARM_ASSISTED, ARM_ORIGINAL

    if arm == ARM_ORIGINAL and "btrace causal guidance" in lower:
        raise PromptLeakageError("baseline prompt must not contain BTRACE guidance")

    if arm == ARM_ASSISTED and allowed_btrace_text:
        # Guidance must come from package, not injected oracle labels
        pass


class PromptLeakageError(ValueError):
    pass
