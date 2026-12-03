"""P8.2 structural guidance renderer — pure presentation over P8.1 contract."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

from btrace.integrations.kios_repair.dto import (
    FINAL_CONFIRMED,
    FINAL_UNKNOWN,
    GUIDANCE_CONFIRMED,
    GUIDANCE_POSSIBLE,
    STATUS_CONTRADICTED,
    CausalDiagnosisPackage,
)
from btrace.integrations.kios_repair.guidance import AssistedAuthority

STRUCTURAL_RENDERER_VERSION = "p8.2.0"

_MINIMAL_EDIT_LINES = [
    "=== REPAIR CONSTRAINTS (MINIMAL LOCAL EDIT) ===",
    "When structural guidance is provided:",
    "- modify only the indicated local region",
    "- preserve unrelated branches",
    "- preserve unrelated targets",
    "- preserve unrelated preconditions",
    "- preserve unrelated selectors and sequences",
    "- do not redesign the full behavior tree unless required",
]


def _payload_dict(p: Any) -> Dict[str, Any]:
    if hasattr(p, "to_dict"):
        return p.to_dict()
    return dict(p)


def _payload_index(pkg: CausalDiagnosisPackage) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for raw in pkg.structural_interventions or []:
        d = _payload_dict(raw)
        hid = d.get("hypothesis_id")
        if hid:
            out[str(hid)] = d
    return out


def _behavior_label(payload: Mapping[str, Any]) -> str:
    subj = payload.get("subject") or ""
    binding = payload.get("binding") or {}
    if binding:
        return f"{subj} binding={binding}"
    return str(subj)


def _validation_lines(prov: Mapping[str, Any]) -> List[str]:
    lines = [
        "Validation:",
        f"  replay_validated: {str(bool(prov.get('replay_validated'))).lower()}",
    ]
    if prov.get("validation_source"):
        lines.append(f"  validation_source: {prov.get('validation_source')}")
    if prov.get("no_reference_tree") is not None:
        lines.append(f"  no_reference_tree: {str(bool(prov.get('no_reference_tree'))).lower()}")
    return lines


def _render_insert_confirmed(payload: Mapping[str, Any]) -> List[str]:
    st = payload.get("structural_target") or {}
    prov = payload.get("provenance") or {}
    lines = [
        "Intervention: INSERT_BEHAVIOR",
        f"Status: {payload.get('causal_status')}",
        f"Behavior: {_behavior_label(payload)}",
        "",
        "Validated placement:",
        f"  Parent: {st.get('parent_name')}",
        f"  Child index: {st.get('child_index')}",
        f"  Insert before: {st.get('insertion_before')}",
        "",
    ]
    lines.extend(_validation_lines(prov))
    lines.extend(
        [
            "",
            "Constraint:",
            "  Apply the smallest local edit.",
            "  Preserve unrelated parents, siblings, selectors, targets, conditions, and actions.",
            "  Do not infer another insertion location.",
        ]
    )
    return lines


def _render_remove_confirmed(payload: Mapping[str, Any]) -> List[str]:
    st = payload.get("structural_target") or {}
    prov = payload.get("provenance") or {}
    lines = [
        "Intervention: REMOVE_NODE",
        f"Status: {payload.get('causal_status')}",
        "",
        f"Node: {st.get('node_name')}",
        f"Parent: {st.get('parent_name')}",
        f"Child index: {st.get('child_index')}",
        f"Structural path: {st.get('structural_path')}",
        "",
    ]
    if st.get("structural_path") is not None:
        lines.append(
            "Note: structural_path identifies the exact target occurrence in the faulty tree."
        )
        lines.append("")
    lines.extend(_validation_lines(prov))
    lines.extend(
        [
            "",
            "Constraint:",
            "  Remove only the identified node.",
            "  Preserve the parent and unrelated siblings.",
        ]
    )
    return lines


def _render_replace_partial(payload: Mapping[str, Any]) -> List[str]:
    rep = payload.get("replacement") or {}
    prov = payload.get("provenance") or {}
    st = payload.get("structural_target") or {}
    lines = [
        "Intervention: REPLACE_BEHAVIOR",
        f"Status: {payload.get('causal_status')}",
        "",
        f"Existing behavior: {rep.get('old_behavior')}",
        f"Replacement behavior: {rep.get('new_behavior')}",
        "",
    ]
    if st.get("structural_path") or st.get("parent_name"):
        lines.append(f"Exact tree path: {st.get('structural_path')}")
    else:
        lines.append("Exact tree path: not validated")
    lines.append("")
    lines.extend(_validation_lines(prov))
    lines.extend(
        [
            "",
            "Guidance:",
            "  Match the identified behavior occurrence using the provided behavior identity",
            "  and the full faulty behavior tree.",
            "  Do NOT treat this as replay-validated structural placement.",
        ]
    )
    return lines


def _render_structural_evidence(payload: Mapping[str, Any]) -> List[str]:
    st = payload.get("structural_target") or {}
    rep = payload.get("replacement") or {}
    pt = payload.get("parameter_target") or {}
    prov = payload.get("provenance") or {}
    lines = [f"  intervention: {payload.get('intervention_kind')}"]
    if payload.get("subject"):
        lines.append(f"  subject: {payload.get('subject')}")
    if st:
        lines.append(f"  structural_target: {st}")
    if rep:
        lines.append(f"  replacement: {rep}")
    if pt:
        lines.append(f"  parameter_target: {pt}")
    lines.append(f"  replay_validated: {str(bool(prov.get('replay_validated'))).lower()}")
    if not st and not rep and not pt:
        lines.append("  structural evidence: none validated")
    return lines


def _render_possible_block(
    payloads: Sequence[Mapping[str, Any]],
    *,
    package_final_status: str,
) -> List[str]:
    lines = [
        "=== UNCERTAINTY ===",
        "BTRACE has NOT confirmed one of these as the unique cause.",
        "Do not interpret list order as ranking.",
        f"Package final status: {package_final_status}",
        "",
    ]
    for p in payloads:
        hid = p.get("hypothesis_id")
        lines.append(f"Possible hypothesis {hid}:")
        lines.append(f"  status: {p.get('causal_status')}")
        lines.extend(_render_structural_evidence(p))
        lines.append("")
    return lines


def _render_parameter_ambiguity(payloads: Sequence[Mapping[str, Any]]) -> List[str]:
    param_payloads = [
        p for p in payloads if p.get("intervention_kind") == "REBIND_PARAMETER"
    ]
    if len(param_payloads) < 1:
        return []
    lines = [
        "=== PARAMETER LOCUS AMBIGUITY ===",
        "These alternatives are unranked.",
        "BTRACE does not establish a unique causal locus.",
        "Do not provide a preferred choice.",
        "",
    ]
    labels = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    for i, p in enumerate(param_payloads):
        label = labels[i] if i < len(labels) else str(i + 1)
        pt = p.get("parameter_target") or {}
        lines.append(f"Possible parameter locus {label}:")
        lines.append(f"  hypothesis_id: {p.get('hypothesis_id')}")
        lines.append(f"  status: {p.get('causal_status')}")
        lines.append(f"  localization: {pt.get('localization')}")
        lines.append(f"  subject: {p.get('subject')}")
        if pt.get("parameter_name"):
            lines.append(f"  parameter: {pt.get('parameter_name')}")
        if pt.get("proposed_value"):
            lines.append(f"  proposed_value: {pt.get('proposed_value')}")
        lines.append("")
    return lines


def render_structural_guidance(
    pkg: CausalDiagnosisPackage,
    authority: AssistedAuthority,
) -> str:
    """Render structural repair guidance from pkg.structural_interventions only."""
    if not pkg.structural_interventions:
        return ""

    idx = _payload_index(pkg)
    if not idx:
        return ""

    sections: List[str] = ["=== STRUCTURAL REPAIR GUIDANCE ===", ""]

    if authority.guidance_status == GUIDANCE_CONFIRMED:
        primary = pkg.confirmed_root_cause
        hid = primary.hypothesis_id if primary else None
        payload = idx.get(str(hid)) if hid else None
        if payload:
            kind = payload.get("intervention_kind")
            prov = payload.get("provenance") or {}
            if kind == "INSERT_BEHAVIOR" and prov.get("replay_validated"):
                sections.extend(_render_insert_confirmed(payload))
            elif kind == "REMOVE_NODE" and prov.get("replay_validated"):
                sections.extend(_render_remove_confirmed(payload))
            elif kind == "REPLACE_BEHAVIOR":
                sections.extend(_render_replace_partial(payload))
            elif payload.get("structural_target") or payload.get("replacement"):
                sections.extend(_render_structural_evidence(payload))

    elif authority.guidance_status == GUIDANCE_POSSIBLE:
        possible_hids = [
            str(c.hypothesis_id)
            for c in authority.primary_candidates
            if c.hypothesis_id and c.causal_status != STATUS_CONTRADICTED
        ]
        possible_payloads = [idx[h] for h in possible_hids if h in idx]
        if possible_payloads:
            final_st = (
                FINAL_UNKNOWN
                if pkg.final_status == FINAL_UNKNOWN
                else pkg.final_status
            )
            sections.extend(
                _render_possible_block(possible_payloads, package_final_status=final_st)
            )
        param_block = _render_parameter_ambiguity(
            [idx[h] for h in possible_hids if h in idx]
        )
        if param_block:
            sections.extend(param_block)

    text = "\n".join(sections).strip()
    if text == "=== STRUCTURAL REPAIR GUIDANCE ===":
        return ""
    return text


def render_minimal_edit_constraint() -> str:
    return "\n".join(_MINIMAL_EDIT_LINES).strip()
