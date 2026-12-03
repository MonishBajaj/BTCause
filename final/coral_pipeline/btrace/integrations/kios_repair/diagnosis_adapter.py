"""Build CausalDiagnosisPackage from frozen BTRACE scenario artifacts (read-only)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.integrations.kios_repair.dto import (
    FINAL_CONFIRMED,
    FINAL_UNKNOWN,
    FORBIDDEN_ORACLE_KEYS,
    PROVENANCE_BTRACE,
    STATUS_CONFIRMED,
    STATUS_CONTRADICTED,
    STATUS_INCONCLUSIVE,
    STATUS_POSSIBLE,
    STATUS_POSSIBLE_UNCONFIRMED,
    CausalCandidate,
    CausalDiagnosisPackage,
    ExecutionNodeContext,
)
from btrace.integrations.kios_repair.possible_filter import select_possible_root_causes
from btrace.integrations.kios_repair.repairability import (
    classify_repairability,
    default_intervention_for_hypothesis,
)
from btrace.integrations.kios_repair.status_mapping import (
    PRIMARY_ABSTENTIONS,
    is_replay_contradicted,
    map_ac_status,
    map_candidate_status_from_diagnosed,
    map_final_status,
)
from btrace.integrations.kios_repair.unconfirmed_guidance import collect_unconfirmed_possible
from btrace.integrations.kios_repair.structural_intervention import attach_structural_interventions
from btrace.integrations.kios_repair.validation import validate_causal_diagnosis_package

PHASE33_ROOT = (
    Path(__file__).resolve().parents[3]
    / "btrace_outputs"
    / "baselines"
    / "phase33_corrected_benchmark_fidelity"
)

def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_scenario_dir(
    scenario_id: str, *, root: Optional[Path] = None
) -> Path:
    root = Path(root) if root else PHASE33_ROOT
    candidates = [
        root / scenario_id,
        root / "phase6" / scenario_id,
        root / "tier2" / scenario_id / "btrace",
        root / "tier2" / scenario_id,
    ]
    for c in candidates:
        if (c / "step16_final_causal_diagnosis.json").is_file():
            return c
    raise FileNotFoundError(f"No frozen step16 for scenario {scenario_id!r} under {root}")


def load_scenario_artifacts(
    scenario_id: str, *, root: Optional[Path] = None
) -> Dict[str, Any]:
    d = resolve_scenario_dir(scenario_id, root=root)
    out: Dict[str, Any] = {"scenario_dir": str(d), "scenario_id": scenario_id}
    for name in (
        "step0_metadata.json",
        "step1_tick_capture.json",
        "step9_causal_gaps.json",
        "step11_semantic_hypotheses.json",
        "step13_semantic_actual_causes.json",
        "step14_causal_evidence_ledger.json",
        "step15_executable_replay.json",
        "step15b_counterfactual_escalation.json",
        "step16_final_causal_diagnosis.json",
    ):
        data = _read_json(d / name)
        if data is not None:
            out[name.replace(".json", "")] = data
    return out


def _gap_state_evidence(
    artifacts: Mapping[str, Any],
) -> Tuple[FrozenSet[str], FrozenSet[str]]:
    """(predicates Step 9 reported on, of those the orphan ones).

    Absent Step-9 data yields two empty sets, which leaves every downstream
    decision on the pre-existing (non-gap) code path.
    """
    from btrace.integrations.kios_repair.repairability import (
        orphan_state_predicates,
        summarize_gap_predicates,
    )

    step9 = artifacts.get("step9_causal_gaps") or {}
    if not isinstance(step9, Mapping):
        return frozenset(), frozenset()
    gaps = step9.get("gaps") or []
    return frozenset(summarize_gap_predicates(gaps)), orphan_state_predicates(gaps)


def _refine_state_requirement_kind(
    kind: Optional[str],
    *,
    hyp_type: Optional[str],
    evidence: Optional[Mapping[str, Any]] = None,
    subject: Optional[str] = None,
    gap_state: Optional[Tuple[FrozenSet[str], FrozenSet[str]]] = None,
) -> Optional[str]:
    """Orphan STATE_REQUIREMENT (zero producers) → REMOVE_NODE, not init-repair.

    Step-9 gap data is authoritative when available: the per-hypothesis evidence
    dict emitted by Step 11 carries no producer information at all, so the
    ``has_no_known_producer`` fallback can only ever fire on synthetic evidence.
    """
    from btrace.integrations.kios_repair.repairability import (
        has_no_known_producer,
        intervention_for_state_requirement_failure,
    )

    if str(hyp_type) != "STATE_REQUIREMENT_FAILURE" and str(kind) != "STATE_INITIALIZATION_REPAIR":
        return kind

    no_producer: Optional[bool] = None
    if gap_state and subject is not None:
        # Gap data is authoritative, but only for predicates Step 9 reported on;
        # anything else stays on the legacy heuristics.
        seen, orphans = gap_state
        if str(subject) in seen:
            no_producer = str(subject) in orphans

    if no_producer is not None:
        return intervention_for_state_requirement_failure(no_producer=no_producer)
    if has_no_known_producer(evidence=evidence):
        return intervention_for_state_requirement_failure(evidence=evidence)
    if str(hyp_type) == "STATE_REQUIREMENT_FAILURE" and not kind:
        return intervention_for_state_requirement_failure(evidence=evidence)
    return kind


def _intervention_index(artifacts: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """hypothesis_id → {kind, payload-ish} from escalation / replay."""
    idx: Dict[str, Dict[str, Any]] = {}
    esc = artifacts.get("step15b_counterfactual_escalation") or {}
    for row in esc.get("results") or []:
        if not isinstance(row, dict):
            continue
        hid = row.get("hypothesis_id") or row.get("cause_id")
        kind = row.get("intervention_kind")
        if hid and kind:
            idx[str(hid)] = {
                "kind": kind,
                "payload": {
                    k: row.get(k)
                    for k in (
                        "subject",
                        "replacement_behavior",
                        "binding",
                        "parameters",
                        "insertion_before",
                        "state_key",
                        "state_value",
                    )
                    if row.get(k) is not None
                },
                "replay_result": row.get("replay_result") or row.get("validation"),
            }
    return idx


def _hyp_index(artifacts: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    step11 = artifacts.get("step11_semantic_hypotheses") or {}
    out: Dict[str, Dict[str, Any]] = {}
    for h in step11.get("hypotheses") or []:
        if isinstance(h, dict) and h.get("hypothesis_id"):
            out[str(h["hypothesis_id"])] = h
    return out


def _ac_index(artifacts: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    step13 = artifacts.get("step13_semantic_actual_causes") or {}
    out: Dict[str, Dict[str, Any]] = {}
    for r in step13.get("results") or []:
        if isinstance(r, dict) and r.get("hypothesis_id"):
            out[str(r["hypothesis_id"])] = r
    return out


def _extract_failed_node(artifacts: Mapping[str, Any]) -> Optional[ExecutionNodeContext]:
    meta = artifacts.get("step0_metadata") or {}
    # Common shapes
    for path in (
        ("kios_tree_result", "final_node"),
        ("tree_result", "final_node"),
        ("final_node",),
    ):
        cur: Any = meta
        ok = True
        for key in path:
            if not isinstance(cur, dict) or key not in cur:
                ok = False
                break
            cur = cur[key]
        if ok and isinstance(cur, dict):
            return ExecutionNodeContext.from_failed_node_dict(cur)

    # Infer from last FAILURE in tick capture
    tick = artifacts.get("step1_tick_capture") or {}
    last_fail = None
    last_tick = None
    for rec in tick.get("tick_records") or []:
        tnum = rec.get("tick")
        for ev in rec.get("node_events") or []:
            st = str(ev.get("status") or ev.get("result") or "").upper()
            if st == "FAILURE":
                last_fail = ev
                last_tick = tnum
    if last_fail:
        name = last_fail.get("node_name") or last_fail.get("name")
        return ExecutionNodeContext(
            name=name,
            identifier=last_fail.get("identifier"),
            node_type=(name.split(":", 1)[0].strip() if isinstance(name, str) and ":" in name else None),
            status="FAILURE",
            summary=last_fail.get("summary"),
            tick=last_tick,
            raw=dict(last_fail),
        )
    return None


def _candidate_from_diagnosed(
    cause: Mapping[str, Any],
    *,
    interventions: Mapping[str, Dict[str, Any]],
    hyps: Mapping[str, Dict[str, Any]],
    force_status: Optional[str] = None,
    gap_state: Optional[Tuple[FrozenSet[str], FrozenSet[str]]] = None,
) -> CausalCandidate:
    meta = cause.get("metadata") or {}
    hid = meta.get("hypothesis_id") or cause.get("hypothesis_id")
    hyp = hyps.get(str(hid)) if hid else None
    hyp_type = (hyp or {}).get("hypothesis_type")
    if not hyp_type and hid and ":" in str(hid):
        # e.g. H36:BEHAVIOR_SUBSTITUTION_CANDIDATE
        hyp_type = str(hid).split(":", 1)[-1]

    hyp_ev = (hyp or {}).get("evidence") if isinstance(hyp, Mapping) else None
    iv = interventions.get(str(hid)) if hid else None
    kind = (iv or {}).get("kind") or default_intervention_for_hypothesis(
        hyp_type, evidence=hyp_ev
    )
    if not kind:
        # Legacy / cause_type fallbacks for CF-only families
        ct = str(cause.get("cause_type") or "")
        if ct == "BEHAVIOR_EXECUTION":
            kind = "REMOVE_EXECUTION_FAULT"
        elif ct == "BEHAVIOR_EFFECT":
            kind = "REMOVE_EFFECT_FAULT"
        elif ct == "STATE":
            kind = default_intervention_for_hypothesis(
                "STATE_REQUIREMENT_FAILURE", evidence=hyp_ev
            ) or "STATE_INITIALIZATION_REPAIR"
        elif ct == "PARAMETER":
            kind = "REBIND_PARAMETER"
        elif ct == "BT_STRUCTURE":
            kind = "REMOVE_NODE"  # may be overridden by INSERT via hyp
    kind = _refine_state_requirement_kind(
        kind,
        hyp_type=hyp_type,
        evidence=hyp_ev,
        subject=(
            meta.get("subject")
            or cause.get("subject")
            or (hyp or {}).get("subject")
        ),
        gap_state=gap_state,
    )
    payload = dict((iv or {}).get("payload") or {})
    if kind == "REMOVE_NODE" and hyp_ev and not payload.get("subject"):
        target = hyp_ev.get("consumer") or hyp_ev.get("structural_unknown_candidate")
        if target:
            payload = {**payload, "subject": target}

    status = force_status or map_candidate_status_from_diagnosed(cause)
    subject = meta.get("subject") or cause.get("subject") or (hyp or {}).get("subject")
    node_name = meta.get("node_name") or cause.get("node_name")
    if kind == "REMOVE_NODE" and not node_name:
        node_name = payload.get("subject") or (
            hyp_ev.get("consumer") if isinstance(hyp_ev, Mapping) else None
        )
    binding = dict((hyp or {}).get("proposed_binding") or {})

    observed = cause.get("actual_proposition") or cause.get("display")
    cf_val = cause.get("counterfactual_repair")

    return CausalCandidate(
        hypothesis_id=str(hid) if hid else None,
        hypothesis_type=hyp_type,
        cause_type=cause.get("cause_type"),
        subject=subject,
        implicated_node=node_name or (subject if subject and str(subject).startswith(("action:", "precondition:", "selector:", "target:")) else None),
        implicated_state=subject if cause.get("cause_type") in {"STATE", "ENVIRONMENT"} else None,
        observed_value=observed,
        counterfactual_value=cf_val,
        binding=binding,
        supporting_gap_ids=list((hyp or {}).get("source_gap_ids") or []),
        causal_status=status,
        validated_intervention_kind=kind,
        validated_intervention_payload=payload,
        repairability=classify_repairability(kind),
        evidence_summary=(
            f"confidence={cause.get('confidence')}; "
            f"validation_class={cause.get('validation_class')}; "
            f"execution_validation={cause.get('execution_validation')}"
        ),
        limitations=list(cause.get("limitations") or []),
        provenance=[PROVENANCE_BTRACE] + list(cause.get("provenance") or []),
        cause_id=cause.get("cause_id"),
        display=cause.get("display"),
        replay_status=cause.get("replay_status"),
        execution_validation=cause.get("execution_validation"),
        selection_eligibility=cause.get("selection_eligibility"),
        actual_proposition=cause.get("actual_proposition"),
        counterfactual_repair=cause.get("counterfactual_repair"),
    )


def _candidate_from_hyp_ac(
    hyp: Mapping[str, Any],
    ac: Optional[Mapping[str, Any]],
    *,
    interventions: Mapping[str, Dict[str, Any]],
    status: str,
    btrace_causal_status: Optional[str] = None,
    guidance_reason: Optional[str] = None,
    gap_state: Optional[Tuple[FrozenSet[str], FrozenSet[str]]] = None,
) -> CausalCandidate:
    hid = str(hyp.get("hypothesis_id"))
    hyp_type = hyp.get("hypothesis_type")
    hyp_ev = hyp.get("evidence") or {}
    iv = interventions.get(hid)
    kind = (iv or {}).get("kind") or default_intervention_for_hypothesis(
        hyp_type, evidence=hyp_ev
    )
    kind = _refine_state_requirement_kind(
        kind,
        hyp_type=hyp_type,
        evidence=hyp_ev,
        subject=hyp.get("subject"),
        gap_state=gap_state,
    )
    subject = hyp.get("subject")
    limitations: List[str] = []
    if guidance_reason:
        limitations.append(
            "AC2 causal confirmation not established; not a confirmed root cause."
        )
    ambig_gid = hyp_ev.get("ambiguity_group_id")
    if ambig_gid:
        limitations.append(
            f"parameter_ambiguity_group={ambig_gid}; "
            "runtime evidence also supports a competing producer/consumer binding locus."
        )
    display = f"{hyp_type}({subject})" if subject else hyp_type
    pname = hyp_ev.get("parameter_name")
    if hyp_type == "PARAMETER_GROUNDING_MISMATCH" and pname:
        loc = hyp_ev.get("localization") or ""
        display = f"{hyp_type}({subject}.{pname}; {loc})"
    payload = dict((iv or {}).get("payload") or {})
    if kind == "REMOVE_NODE" and not payload.get("subject"):
        target = hyp_ev.get("consumer") or hyp_ev.get("structural_unknown_candidate")
        if target:
            payload = {**payload, "subject": target}
    return CausalCandidate(
        hypothesis_id=hid,
        hypothesis_type=hyp_type,
        cause_type=None,
        subject=subject,
        implicated_node=(
            payload.get("subject")
            if kind == "REMOVE_NODE"
            else None
        ),
        implicated_state=subject if hyp_type in {"STATE_REQUIREMENT_FAILURE", "MID_RUN_STATE_LOSS", "ENVIRONMENTAL_STATE_FAILURE"} else None,
        observed_value=None,
        counterfactual_value=None,
        binding=dict(hyp.get("proposed_binding") or {}),
        supporting_gap_ids=list(hyp.get("source_gap_ids") or []),
        causal_status=status,
        btrace_causal_status=btrace_causal_status,
        guidance_reason=guidance_reason,
        validated_intervention_kind=kind,
        validated_intervention_payload=payload,
        repairability=classify_repairability(kind),
        evidence_summary=f"ac_status={(ac or {}).get('causal_status')}; hyp=UNTESTED",
        limitations=limitations,
        provenance=[PROVENANCE_BTRACE, "SEMANTIC_HYPOTHESIS"],
        cause_id=f"hypothesis:{hid}",
        display=display,
        replay_status=(ac or {}).get("replay_validation"),
        execution_validation=None,
        selection_eligibility=None,
        actual_proposition=None,
        counterfactual_repair=None,
    )


def _assert_no_oracle(payload: Mapping[str, Any], path: str = "") -> None:
    for k, v in payload.items():
        if k in FORBIDDEN_ORACLE_KEYS:
            raise ValueError(f"Oracle/reference key {k!r} must not enter causal package ({path})")
        if isinstance(v, dict):
            _assert_no_oracle(v, f"{path}.{k}")


def build_causal_diagnosis_package(
    artifacts: Mapping[str, Any],
    *,
    diagnosis_id: Optional[str] = None,
    failed_node_override: Optional[Dict[str, Any]] = None,
    validate: bool = True,
) -> CausalDiagnosisPackage:
    """Adapt frozen BTRACE outputs → CausalDiagnosisPackage (no mutation of inputs)."""
    step16 = artifacts.get("step16_final_causal_diagnosis") or {}
    if not step16:
        raise ValueError("artifacts missing step16_final_causal_diagnosis")

    # Shallow oracle guard on step16 metadata only (benchmark labels live elsewhere)
    meta_block = step16.get("metadata") or {}
    if isinstance(meta_block, dict):
        _assert_no_oracle(meta_block, "step16.metadata")

    interventions = _intervention_index(artifacts)
    hyps = _hyp_index(artifacts)
    acs = _ac_index(artifacts)
    gap_state = _gap_state_evidence(artifacts)

    primary_v2 = step16.get("primary_root_cause_v2")
    final_status = map_final_status(primary_v2)
    primary_obj = step16.get("primary_root_cause")
    if not isinstance(primary_obj, dict):
        primary_obj = {}

    confirmed: Optional[CausalCandidate] = None
    if final_status == FINAL_CONFIRMED and primary_obj.get("cause_id"):
        confirmed = _candidate_from_diagnosed(
            primary_obj, interventions=interventions, gap_state=gap_state, hyps=hyps
        )
        # Package-level CONFIRMED: candidate may still be INCONCLUSIVE strength;
        # if replay-confirmed, force CONFIRMED on candidate.
        if map_candidate_status_from_diagnosed(primary_obj) == STATUS_CONFIRMED:
            confirmed.causal_status = STATUS_CONFIRMED

    excluded: List[CausalCandidate] = []
    excluded_ids: Set[str] = set()

    for cause in step16.get("replay_contradicted") or []:
        if not isinstance(cause, dict):
            continue
        c = _candidate_from_diagnosed(
            cause,
            interventions=interventions, gap_state=gap_state,
            hyps=hyps,
            force_status=STATUS_CONTRADICTED,
        )
        excluded.append(c)
        if c.cause_id:
            excluded_ids.add(c.cause_id)
        if c.hypothesis_id:
            excluded_ids.add(c.hypothesis_id)
            excluded_ids.add(f"hypothesis:{c.hypothesis_id}")

    # Collect possible pool from: inconclusive_causes + AC INCONCLUSIVE hyps
    pool: List[CausalCandidate] = []

    for cause in step16.get("inconclusive_causes") or []:
        if not isinstance(cause, dict):
            continue
        if is_replay_contradicted(cause):
            if cause.get("cause_id") or cause.get("display"):
                c = _candidate_from_diagnosed(
                    cause,
                    interventions=interventions, gap_state=gap_state,
                    hyps=hyps,
                    force_status=STATUS_CONTRADICTED,
                )
                excluded.append(c)
                if c.cause_id:
                    excluded_ids.add(c.cause_id)
                if c.hypothesis_id:
                    excluded_ids.add(c.hypothesis_id)
            continue

        hid = (cause.get("metadata") or {}).get("hypothesis_id") or cause.get("hypothesis_id")
        stub_status = str(cause.get("causal_status") or "")

        # Reject disproven / ineligible AC outcomes (never promote via UNTESTED stubs)
        if stub_status in {"NOT_ACTUAL_CAUSE", "INELIGIBLE"}:
            continue

        # Hypothesis-retained UNTESTED rows: eligibility follows AC result if present
        if stub_status == "UNTESTED":
            if not hid or str(hid) not in hyps:
                continue
            ac = acs.get(str(hid))
            ac_st = str((ac or {}).get("causal_status") or "")
            if ac_st in {"NOT_ACTUAL_CAUSE", "INELIGIBLE"}:
                continue
            mapped = map_ac_status(ac_st)
            if mapped is None:
                # No AC row / still purely untested — eligible as POSSIBLE if grounded
                mapped = STATUS_POSSIBLE
            pool.append(
                _candidate_from_hyp_ac(
                    hyps[str(hid)], ac, interventions=interventions, gap_state=gap_state, status=mapped
                )
            )
            continue

        # Full DiagnosedCause-shaped rows (not hyp-retained stubs)
        if cause.get("display") or cause.get("actual_proposition"):
            st = map_candidate_status_from_diagnosed(cause)
            if st == STATUS_CONTRADICTED:
                continue
            if st == STATUS_CONFIRMED:
                st = STATUS_INCONCLUSIVE
            pool.append(
                _candidate_from_diagnosed(
                    cause, interventions=interventions, gap_state=gap_state, hyps=hyps, force_status=st
                )
            )
            continue

        # AC-stub rows: {hypothesis_id, causal_status, ...}
        if not hid or str(hid) not in hyps:
            continue
        if stub_status == "ACTUAL_CAUSE" and is_replay_contradicted(cause):
            continue
        mapped = map_ac_status(stub_status)
        if mapped is None:
            continue
        ac = acs.get(str(hid)) or cause
        pool.append(
            _candidate_from_hyp_ac(
                hyps[str(hid)], ac, interventions=interventions, gap_state=gap_state, status=mapped
            )
        )

    # Also walk all hyps with AC INCONCLUSIVE not already pooled
    pooled_hids = {c.hypothesis_id for c in pool if c.hypothesis_id}
    for hid, hyp in hyps.items():
        if hid in pooled_hids:
            continue
        if hid in excluded_ids or f"hypothesis:{hid}" in excluded_ids:
            continue
        ac = acs.get(hid)
        ac_st = (ac or {}).get("causal_status")
        mapped = map_ac_status(ac_st)
        if mapped is None:
            continue
        # Only uncontradicted inconclusive / possible
        if is_replay_contradicted(ac or {}):
            continue
        pool.append(
            _candidate_from_hyp_ac(
                hyps[str(hid)], ac, interventions=interventions, gap_state=gap_state, status=mapped
            )
        )

    # P1: forward evidence-backed but unconfirmed hypotheses when BTRACE abstained
    unconfirmed_pool, excluded_ids = collect_unconfirmed_possible(
        final_status=final_status,
        step16=step16,
        hyps=hyps,
        acs=acs,
        excluded_ids=excluded_ids,
    )
    pooled_hids = {c.hypothesis_id for c in pool if c.hypothesis_id}
    for hid, (hyp, ac, guidance_reason) in unconfirmed_pool.items():
        if hid in pooled_hids:
            continue
        btrace_st = str((ac or {}).get("causal_status") or "")
        pool.append(
            _candidate_from_hyp_ac(
                hyp,
                ac,
                interventions=interventions, gap_state=gap_state,
                status=STATUS_POSSIBLE_UNCONFIRMED,
                btrace_causal_status=btrace_st or None,
                guidance_reason=guidance_reason,
            )
        )

    # If confirmed exists, do not also list it as possible
    if confirmed and confirmed.hypothesis_id:
        excluded_ids.add(confirmed.hypothesis_id)
        if confirmed.cause_id:
            excluded_ids.add(confirmed.cause_id)

    possible = select_possible_root_causes(pool, excluded_ids=excluded_ids)

    # When final CONFIRMED, possible list is audit-only; guidance uses confirmed.
    # Keep them but mark guidance available via confirmed.
    failed = (
        ExecutionNodeContext.from_failed_node_dict(failed_node_override)
        if failed_node_override is not None
        else _extract_failed_node(artifacts)
    )

    limitations: List[str] = []
    if final_status == FINAL_UNKNOWN:
        limitations.append(
            "BTRACE final diagnosis abstained (UNKNOWN / NO_REPLAY_CONFIRMED_ROOT / MULTIPLE)."
        )
    if confirmed and confirmed.repairability == "COUNTERFACTUAL_ONLY":
        limitations.append(
            "Confirmed cause has COUNTERFACTUAL_ONLY intervention; not a deployable KIOS tree edit."
        )

    guidance_available = bool(
        confirmed is not None
        or any(
            c.causal_status
            in {STATUS_POSSIBLE, STATUS_INCONCLUSIVE, STATUS_POSSIBLE_UNCONFIRMED}
            for c in possible
        )
    )

    scenario_id = artifacts.get("scenario_id") or "unknown"
    pkg = CausalDiagnosisPackage(
        diagnosis_id=diagnosis_id or f"k1:{scenario_id}",
        trace_run_id=str(artifacts.get("scenario_dir") or scenario_id),
        final_status=final_status,
        confirmed_root_cause=confirmed,
        possible_root_causes=possible,
        excluded_root_causes=excluded,
        failed_execution_node=failed,
        limitations=limitations,
        provenance=[PROVENANCE_BTRACE, "K1_ADAPTER"],
        primary_root_cause_v2=str(primary_v2) if primary_v2 is not None else None,
        validation_class=step16.get("validation_class"),
        causal_guidance_available=guidance_available,
        metadata={
            "scenario_id": scenario_id,
            "cause_type": step16.get("cause_type"),
            "note": (
                "failed_execution_node is RUNTIME_EXECUTION context only; "
                "causal authority is confirmed_root_cause / possible_root_causes."
            ),
        },
    )

    if validate:
        validate_causal_diagnosis_package(pkg)

    scenario_dir = (
        Path(str(artifacts["scenario_dir"]))
        if artifacts.get("scenario_dir")
        else None
    )
    attach_structural_interventions(pkg, artifacts, scenario_dir=scenario_dir)
    return pkg


def build_package_for_scenario(
    scenario_id: str, *, root: Optional[Path] = None
) -> CausalDiagnosisPackage:
    arts = load_scenario_artifacts(scenario_id, root=root)
    return build_causal_diagnosis_package(arts)
