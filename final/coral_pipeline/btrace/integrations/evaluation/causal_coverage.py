"""Phase-15 evaluation-only causal coverage tracing.

Observes frozen BTRACE-v2 same-benchmark artifacts. Does not modify causal
algorithms or production diagnosis. Expected/planted families are evaluation-only.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.integrations.evaluation.same_benchmark_v2 import (
    OUT_ROOT as SAME_BENCHMARK_ROOT,
    PHASE6_SCENARIOS,
    TIER2_FAULTS,
    UNRESOLVED,
    _norm,
    _parse_expected,
)
from btrace.integrations.evaluation.v1_baseline import BASELINE_JSON, _load_json

PHASE15_OUT = (
    Path(__file__).resolve().parents[3]
    / "btrace_outputs"
    / "baselines"
    / "phase15_causal_coverage"
)

# Evaluation-only expected families (same as Phase-9 planted map; not used by diagnosis).
EXPECTED_FAMILY: Dict[str, str] = {
    "block_screw": "BEHAVIOR_EXECUTION_FAILURE",
    "block_change_tool": "BEHAVIOR_EXECUTION_FAILURE",
    "block_pick_up": "BEHAVIOR_EXECUTION_FAILURE",
    "remove_hold_default_t0": "STATE_REQUIREMENT_FAILURE",
    "remove_hold_bulb_t8": "STATE_REQUIREMENT_FAILURE",
    "null_effect_screw": "BEHAVIOR_EFFECT_FAILURE",
    "persistent_remove_clamp_hold": "STATE_REQUIREMENT_FAILURE",
    "delete_change_tool_branch": "MISSING_BEHAVIOR_CANDIDATE",
    "insert_blocking_precondition": "STATE_REQUIREMENT_FAILURE",
    "wrong_gripper_param": "PARAMETER_GROUNDING_MISMATCH",
    "wrong_action_place_for_screw": "MISSING_BEHAVIOR_CANDIDATE",
    "wrong_initial_hold": "STATE_REQUIREMENT_FAILURE",
}

ANALYZE_SCENARIOS: Tuple[Tuple[str, str], ...] = (
    ("tier2", "block_pick_up"),
    ("tier2", "remove_hold_default_t0"),
    ("tier2", "remove_hold_bulb_t8"),
    ("tier2", "null_effect_screw"),
    ("tier2", "persistent_remove_clamp_hold"),
    ("phase6", "insert_blocking_precondition"),
    ("phase6", "wrong_gripper_param"),
    ("phase6", "wrong_action_place_for_screw"),
    ("tier2", "block_screw"),
    ("tier2", "block_change_tool"),
    ("phase6", "delete_change_tool_branch"),
    ("phase6", "wrong_initial_hold"),
)

STAGE_ORDER = (
    "LEGACY_HP",
    "CAUSAL_GAPS",
    "PRODUCER_CANDIDATES",
    "REQUIREMENT_GRAPH",
    "SEMANTIC_HYPOTHESES",
    "SEMANTIC_COUNTERFACTUAL",
    "SEMANTIC_ACTUAL_CAUSE",
    "CAUSAL_EVIDENCE_LEDGER",
    "EXECUTABLE_REPLAY",
    "FINAL_DIAGNOSIS",
)

PRESENT = "PRESENT"
ABSENT = "ABSENT"
FILTERED = "FILTERED"
INCONCLUSIVE = "INCONCLUSIVE"
CONTRADICTED = "CONTRADICTED"
UNSUPPORTED = "UNSUPPORTED"
NOT_APPLICABLE = "NOT_APPLICABLE"
VALIDATED = "VALIDATED"
SELECTED = "SELECTED"

REPLAY_GATE_REASONS = (
    "NO_SEMANTIC_ACTUAL_CAUSE",
    "AC1_FAILED",
    "AC2_FAILED",
    "AC3_FAILED",
    "COUNTERFACTUAL_INCONCLUSIVE",
    "INTERVENTION_UNSUPPORTED",
    "NOT_ADMISSIBLE",
    "SEARCH_LIMIT",
    "NO_EXECUTOR_TRANSLATION",
    "REPLAY_CONTRADICTED",
    "REPLAY_CONFIRMED",
    "OTHER",
)


def _artifact_dir(suite: str, scenario: str, root: Path = SAME_BENCHMARK_ROOT) -> Path:
    if suite == "tier2":
        nested = root / "tier2" / scenario / "btrace"
        if nested.is_dir():
            return nested
        return root / "tier2" / scenario
    return root / "phase6" / scenario


def _load_step(directory: Path, name: str) -> Dict[str, Any]:
    path = directory / name
    if not path.is_file():
        return {}
    return _load_json(path)


def _frozen_expected(scenario: str) -> Optional[str]:
    payload = _load_json(BASELINE_JSON)
    for suite in ("tier2", "phase6"):
        for row in (payload.get("suites") or {}).get(suite, {}).get("rows") or []:
            if row.get("scenario") == scenario:
                return row.get("expected_root_cause")
    return None


def _family_tokens(family: str) -> List[str]:
    return [family, family.replace("_FAILURE", ""), family.split("_")[0]]


def _text_blob(obj: Any) -> str:
    return _norm(json.dumps(obj, default=str))


def _expected_body_match(expected: Optional[str], text: str) -> bool:
    parsed = _parse_expected(expected)
    body = _norm(parsed.get("body"))
    stem = _norm(parsed.get("stem"))
    n = _norm(text)
    if not n:
        return False
    if body and body in n:
        return True
    if stem and stem in n and len(stem) > 3:
        return True
    return False


def _hyp_matches_family(hyp: Mapping[str, Any], family: str, expected: Optional[str]) -> bool:
    htype = str(hyp.get("hypothesis_type") or "")
    if not family or family not in htype:
        return False
    subject = str(hyp.get("subject") or "")
    parsed = _parse_expected(expected)
    body = _norm(parsed.get("body"))
    stem = _norm(parsed.get("stem"))
    nsubj = _norm(subject)
    if family == "STATE_REQUIREMENT_FAILURE":
        # Require full predicate body (not merely the "hold" stem).
        return bool(body) and body in nsubj
    if family in {"BEHAVIOR_EXECUTION_FAILURE", "BEHAVIOR_EFFECT_FAILURE"}:
        return bool(body) and (body in nsubj or (stem and stem in nsubj and len(stem) > 4))
    if family == "PARAMETER_GROUNDING_MISMATCH":
        return True  # family detection is the planted signal; subject is operator
    if family == "MISSING_BEHAVIOR_CANDIDATE":
        # Prefer stem overlap with expected action/selector body
        if stem and stem in nsubj:
            return True
        if body and any(tok in nsubj for tok in body.replace("(", " ").replace(")", " ").replace(",", " ").split() if len(tok) > 3):
            return True
        return "screw" in nsubj if expected and "screw" in _norm(expected) else True
    return _expected_body_match(expected, subject)


def _select_expected_hypotheses(
    hyps: Sequence[Mapping[str, Any]], family: str, expected: Optional[str]
) -> List[Dict[str, Any]]:
    matched = [h for h in hyps if _hyp_matches_family(h, family, expected)]
    if matched:
        return list(matched)
    # Strict fallback: require family type AND full predicate/action body overlap.
    out = []
    for h in hyps:
        if family and family not in str(h.get("hypothesis_type") or ""):
            continue
        body = _norm(_parse_expected(expected).get("body"))
        nsubj = _norm(str(h.get("subject") or ""))
        if body and body in nsubj:
            out.append(h)
    return out


def _ac_for_hyp(ac_payload: Mapping[str, Any], hypothesis_id: str) -> Dict[str, Any]:
    for row in ac_payload.get("results") or []:
        if row.get("hypothesis_id") == hypothesis_id:
            return dict(row)
    return {}


def _cf_for_hyp(cf_payload: Mapping[str, Any], hypothesis_id: str) -> Dict[str, Any]:
    for row in cf_payload.get("results") or []:
        if row.get("hypothesis_id") == hypothesis_id:
            return dict(row)
    return {}


def _gap_matches(gaps: Mapping[str, Any], family: str, expected: Optional[str]) -> bool:
    blob = _text_blob(gaps)
    if expected and _expected_body_match(expected, blob):
        return True
    mapping = {
        "BEHAVIOR_EXECUTION_FAILURE": ["EXPECTED_EFFECT_MISSING", "UNSATISFIED_REQUIREMENT"],
        "BEHAVIOR_EFFECT_FAILURE": ["EXPECTED_EFFECT_MISSING", "PRODUCER_EXECUTED_NO_EFFECT"],
        "STATE_REQUIREMENT_FAILURE": [
            "UNSATISFIED_REQUIREMENT",
            "UNESTABLISHED_REQUIRED_STATE",
            "EXPECTED_EFFECT_MISSING",
        ],
        "MISSING_BEHAVIOR_CANDIDATE": ["UNESTABLISHED_REQUIRED_STATE", "UNSATISFIED_REQUIREMENT"],
        "PARAMETER_GROUNDING_MISMATCH": ["PRODUCER_GROUNDING_MISMATCH"],
    }
    types = {g.get("gap_type") for g in (gaps.get("gaps") or [])}
    return any(t in types for t in mapping.get(family, []))


def _stage_status_pipeline(trace_bits: Mapping[str, Any]) -> Dict[str, str]:
    """Derive per-stage status for the expected family from measured bits."""
    statuses: Dict[str, str] = {}
    hyp_present = bool(trace_bits.get("hypothesis_present"))
    family = trace_bits.get("expected_family")
    expected = trace_bits.get("expected_root_cause")

    # LEGACY_HP: expected node named in legacy candidates/root (evaluation only)
    legacy = trace_bits.get("legacy_hp") or {}
    legacy_hit = False
    for name in [legacy.get("root_cause"), *(legacy.get("candidates") or [])]:
        if expected and _expected_body_match(expected, str(name or "")):
            legacy_hit = True
    statuses["LEGACY_HP"] = PRESENT if legacy_hit else ABSENT

    statuses["CAUSAL_GAPS"] = PRESENT if trace_bits.get("gap_evidence") else ABSENT

    if family == "BEHAVIOR_EXECUTION_FAILURE":
        statuses["PRODUCER_CANDIDATES"] = NOT_APPLICABLE
    else:
        statuses["PRODUCER_CANDIDATES"] = PRESENT if trace_bits.get("producer_related") else ABSENT

    if family == "BEHAVIOR_EXECUTION_FAILURE":
        statuses["REQUIREMENT_GRAPH"] = NOT_APPLICABLE
    else:
        statuses["REQUIREMENT_GRAPH"] = PRESENT if trace_bits.get("req_graph_related") else ABSENT

    if hyp_present:
        statuses["SEMANTIC_HYPOTHESES"] = PRESENT
    else:
        statuses["SEMANTIC_HYPOTHESES"] = ABSENT

    outcome = trace_bits.get("phase10_outcome")
    if not hyp_present:
        statuses["SEMANTIC_COUNTERFACTUAL"] = NOT_APPLICABLE
    elif outcome in {"UNSUPPORTED_INTERVENTION", "INTERVENTION_NOT_APPLICABLE"}:
        statuses["SEMANTIC_COUNTERFACTUAL"] = UNSUPPORTED
    elif outcome in {"COUNTERFACTUAL_UNKNOWN", "INCONCLUSIVE"} or trace_bits.get(
        "phase10_validation"
    ) == "INCONCLUSIVE":
        # Phase-10 raw UNKNOWN does not kill path if Phase-11 multi-step can still close
        statuses["SEMANTIC_COUNTERFACTUAL"] = INCONCLUSIVE
    elif outcome in {"MISSION_SUCCESS", "COUNTERFACTUAL_SUCCESS"} or trace_bits.get(
        "phase10_validation"
    ) == "PREVENTS_FAILURE":
        statuses["SEMANTIC_COUNTERFACTUAL"] = VALIDATED
    elif outcome == "MISSION_FAILURE":
        statuses["SEMANTIC_COUNTERFACTUAL"] = FILTERED
    else:
        statuses["SEMANTIC_COUNTERFACTUAL"] = INCONCLUSIVE

    if not hyp_present:
        statuses["SEMANTIC_ACTUAL_CAUSE"] = NOT_APPLICABLE
    elif trace_bits.get("is_actual_cause"):
        statuses["SEMANTIC_ACTUAL_CAUSE"] = VALIDATED
    elif trace_bits.get("ac1") and not trace_bits.get("ac2"):
        if "SEARCH_LIMIT" in str(trace_bits.get("causal_status") or ""):
            statuses["SEMANTIC_ACTUAL_CAUSE"] = INCONCLUSIVE
        else:
            statuses["SEMANTIC_ACTUAL_CAUSE"] = INCONCLUSIVE
    elif not trace_bits.get("ac1"):
        statuses["SEMANTIC_ACTUAL_CAUSE"] = FILTERED
    else:
        statuses["SEMANTIC_ACTUAL_CAUSE"] = INCONCLUSIVE

    if trace_bits.get("ledger_actual"):
        statuses["CAUSAL_EVIDENCE_LEDGER"] = VALIDATED
    elif trace_bits.get("is_actual_cause"):
        statuses["CAUSAL_EVIDENCE_LEDGER"] = PRESENT
    elif hyp_present:
        statuses["CAUSAL_EVIDENCE_LEDGER"] = ABSENT
    else:
        statuses["CAUSAL_EVIDENCE_LEDGER"] = NOT_APPLICABLE

    replay = trace_bits.get("replay_result")
    if not trace_bits.get("ledger_actual") and not trace_bits.get("is_actual_cause"):
        statuses["EXECUTABLE_REPLAY"] = NOT_APPLICABLE
    elif not trace_bits.get("replay_attempted"):
        statuses["EXECUTABLE_REPLAY"] = ABSENT
    elif replay == "CONFIRMS_SYMBOLIC_CAUSE":
        statuses["EXECUTABLE_REPLAY"] = VALIDATED
    elif replay == "CONTRADICTS_SYMBOLIC_CAUSE":
        statuses["EXECUTABLE_REPLAY"] = CONTRADICTED
    else:
        statuses["EXECUTABLE_REPLAY"] = INCONCLUSIVE

    final_key = trace_bits.get("final_key")
    if trace_bits.get("final_match"):
        statuses["FINAL_DIAGNOSIS"] = SELECTED
    elif final_key == "NO_REPLAY_CONFIRMED_ROOT":
        statuses["FINAL_DIAGNOSIS"] = CONTRADICTED
    elif final_key in UNRESOLVED:
        statuses["FINAL_DIAGNOSIS"] = ABSENT
    else:
        statuses["FINAL_DIAGNOSIS"] = FILTERED

    return statuses


def _first_loss(statuses: Mapping[str, str], *, success: bool) -> str:
    if success:
        return "NONE"
    blocking = {ABSENT, FILTERED, CONTRADICTED, UNSUPPORTED}
    # V2 expected-family path starts at semantic hypotheses. Legacy HP absence
    # is recorded in stage_status but is not the Phase-14 diagnosis bottleneck.
    v2_stages = (
        "SEMANTIC_HYPOTHESES",
        "SEMANTIC_COUNTERFACTUAL",
        "SEMANTIC_ACTUAL_CAUSE",
        "CAUSAL_EVIDENCE_LEDGER",
        "EXECUTABLE_REPLAY",
        "FINAL_DIAGNOSIS",
    )
    for stage in v2_stages:
        st = statuses.get(stage)
        if st in blocking:
            return stage
        if stage == "SEMANTIC_ACTUAL_CAUSE" and st == INCONCLUSIVE:
            return stage
        if stage == "SEMANTIC_COUNTERFACTUAL" and st == UNSUPPORTED:
            return stage
        if stage == "EXECUTABLE_REPLAY" and st == CONTRADICTED:
            return stage
    return "FINAL_DIAGNOSIS"


def _failure_class(scenario: str, statuses: Mapping[str, str], bits: Mapping[str, Any]) -> str:
    if bits.get("final_match"):
        return "NONE_SUCCESS"
    first = bits.get("first_loss_stage")
    if first == "EXECUTABLE_REPLAY" and statuses.get("EXECUTABLE_REPLAY") == CONTRADICTED:
        if scenario in {"persistent_remove_clamp_hold"}:
            return "PERSISTENT_MECHANISM_GAP"
        if scenario == "insert_blocking_precondition":
            return "STRUCTURAL_INTERVENTION_MISMATCH"
        return "PERSISTENT_MECHANISM_GAP"
    if first == "SEMANTIC_HYPOTHESES" and statuses.get("SEMANTIC_HYPOTHESES") == ABSENT:
        return "CANDIDATE_GENERATION_GAP"
    if bits.get("expected_family") == "PARAMETER_GROUNDING_MISMATCH":
        return "PARAMETER_CAUSAL_VALIDATION_GAP"
    if bits.get("expected_family") == "MISSING_BEHAVIOR_CANDIDATE" and not bits.get(
        "is_actual_cause"
    ):
        if "place" in _norm(bits.get("expected_root_cause") or "") or scenario.startswith(
            "wrong_action"
        ):
            return "STRUCTURAL_REPLACEMENT_GAP"
        return "COUNTERFACTUAL_CONTINUATION_GAP"
    if bits.get("expected_family") == "BEHAVIOR_EFFECT_FAILURE":
        return "EFFECT_TO_CONTROL_GAP"
    if bits.get("expected_family") == "STATE_REQUIREMENT_FAILURE":
        if "SEARCH_LIMIT" in str(bits.get("causal_status") or ""):
            return "SEARCH_LIMIT_GAP"
        return "STATE_CAUSAL_VALIDATION_GAP"
    if bits.get("eligibility") == "search_inconclusive" or "SEARCH_LIMIT" in str(
        bits.get("causal_status") or ""
    ):
        if bits.get("phase10_validation") == "INCONCLUSIVE":
            return "COUNTERFACTUAL_CONTINUATION_GAP"
        return "SEARCH_LIMIT_GAP"
    if first == "SEMANTIC_ACTUAL_CAUSE":
        return "COUNTERFACTUAL_CONTINUATION_GAP"
    if first == "SEMANTIC_COUNTERFACTUAL" and statuses.get("SEMANTIC_COUNTERFACTUAL") == UNSUPPORTED:
        return "REPLAY_INTERVENTION_GAP"
    return "OTHER"


def _replay_gate_reason(bits: Mapping[str, Any]) -> str:
    if bits.get("replay_result") == "CONFIRMS_SYMBOLIC_CAUSE":
        return "REPLAY_CONFIRMED"
    if bits.get("replay_result") == "CONTRADICTS_SYMBOLIC_CAUSE":
        return "REPLAY_CONTRADICTED"
    if not bits.get("hypothesis_present"):
        return "NO_SEMANTIC_ACTUAL_CAUSE"
    if bits.get("is_actual_cause"):
        if not bits.get("replay_attempted"):
            return "NO_EXECUTOR_TRANSLATION"
        return "OTHER"
    if bits.get("phase10_outcome") in {"UNSUPPORTED_INTERVENTION", "INTERVENTION_NOT_APPLICABLE"}:
        return "INTERVENTION_UNSUPPORTED"
    if not bits.get("ac1"):
        return "AC1_FAILED"
    if bits.get("ac1") and not bits.get("ac2"):
        if "SEARCH_LIMIT" in str(bits.get("causal_status") or ""):
            return "SEARCH_LIMIT"
        if bits.get("phase10_validation") == "INCONCLUSIVE":
            return "COUNTERFACTUAL_INCONCLUSIVE"
        return "AC2_FAILED"
    if bits.get("ac2") and not bits.get("ac3"):
        return "AC3_FAILED"
    return "NO_SEMANTIC_ACTUAL_CAUSE"


def _unknown_frontier(cf: Mapping[str, Any]) -> Dict[str, Any]:
    unknown = list(cf.get("unknown_nodes") or [])
    unresolved = list(cf.get("unresolved_requirements") or [])
    limitations = list(cf.get("limitations") or [])
    changed = cf.get("changed_state_variables") or {}
    affected = list(cf.get("affected_behaviors") or [])
    reason = "other"
    if "UNKNOWN_DOWNSTREAM" in limitations:
        reason = "structural_ambiguity_or_downstream_unknown"
    if unresolved:
        reason = "unsatisfied_contract_requirement"
    if cf.get("counterfactual_outcome") == "UNSUPPORTED_INTERVENTION":
        reason = "unsupported_intervention"
    if cf.get("method") == "UNSUPPORTED":
        reason = "unsupported_intervention"
    return {
        "unknown_nodes": unknown,
        "newly_reachable_or_affected": affected,
        "missing_contract_nodes": [],
        "unsatisfied_requirements": unresolved,
        "unsupported_behavior_types": [],
        "root_status": cf.get("counterfactual_root_status") or cf.get("counterfactual_outcome"),
        "limitations": limitations,
        "changed_state_variables": changed,
        "unknown_reason_class": reason,
        "evaluation_mode": cf.get("evaluation_mode") or cf.get("method"),
    }


def build_coverage_trace(
    suite: str,
    scenario: str,
    *,
    root: Path = SAME_BENCHMARK_ROOT,
) -> Dict[str, Any]:
    directory = _artifact_dir(suite, scenario, root)
    expected = _frozen_expected(scenario)
    family = EXPECTED_FAMILY.get(scenario, "")
    explanation = _load_step(directory, "step5_explanation.json")
    step4 = _load_step(directory, "step4_causality_testing.json")
    gaps = _load_step(directory, "step9_causal_gaps.json")
    req = _load_step(directory, "step10_requirement_graph.json")
    hyp = _load_step(directory, "step11_semantic_hypotheses.json")
    cf = _load_step(directory, "step12_semantic_counterfactuals.json")
    ac = _load_step(directory, "step13_semantic_actual_causes.json")
    ledger = _load_step(directory, "step14_causal_evidence_ledger.json")
    replay = _load_step(directory, "step15_executable_replay.json")
    diagnosis = _load_step(directory, "step16_final_causal_diagnosis.json")
    semantics = _load_step(directory, "step8_semantics.json")

    hyps = list(hyp.get("hypotheses") or [])
    matched_hyps = _select_expected_hypotheses(hyps, family, expected)
    primary_hyp = matched_hyps[0] if matched_hyps else {}
    hid = str(primary_hyp.get("hypothesis_id") or "")
    # Prefer actual-cause member of family if any
    for h in matched_hyps:
        row = _ac_for_hyp(ac, str(h.get("hypothesis_id")))
        if row.get("is_actual_cause"):
            primary_hyp = h
            hid = str(h.get("hypothesis_id") or "")
            break
    # Prefer MISSING with MULTI_STEP success for delete/wrong_action
    for h in matched_hyps:
        row = _ac_for_hyp(ac, str(h.get("hypothesis_id")))
        if row.get("is_actual_cause") or row.get("evidence_method") == "MULTI_STEP_SIMULATION":
            if row.get("is_actual_cause"):
                primary_hyp = h
                hid = str(h.get("hypothesis_id") or "")
                break

    ac_row = _ac_for_hyp(ac, hid) if hid else {}
    # Prefer nested multi-step CF from AC when present
    cf_row = _cf_for_hyp(cf, hid) if hid else {}
    nested_cf = ac_row.get("counterfactual_result") if isinstance(ac_row.get("counterfactual_result"), dict) else {}
    effective_cf = nested_cf or cf_row

    # Ledger match
    ledger_actual = False
    ledger_entries = []
    for entry in ledger.get("entries") or []:
        cid = str(entry.get("cause_id") or "")
        if hid and hid in cid and entry.get("actual_cause"):
            ledger_actual = True
            ledger_entries.append(entry)
        elif entry.get("actual_cause") and _expected_body_match(expected, cid + str(entry.get("causal_variables"))):
            ledger_actual = True
            ledger_entries.append(entry)

    # Replay
    replay_attempted = False
    replay_result = None
    for row in replay.get("results") or []:
        cid = str(row.get("cause_id") or "")
        if hid and hid in cid:
            replay_attempted = True
            replay_result = row.get("replay_validation")
            break
        if any(cid == e.get("cause_id") for e in ledger_entries):
            replay_attempted = True
            replay_result = row.get("replay_validation")
            break
    # also match legacy ledger causes for block_screw
    if not replay_attempted:
        for row in replay.get("results") or []:
            if _expected_body_match(expected, str(row.get("cause_id") or "")):
                replay_attempted = True
                replay_result = row.get("replay_validation")
                break

    final_key = diagnosis.get("primary_root_cause_v2")
    final_display = diagnosis.get("primary_root_cause_v2_display")
    from btrace.integrations.evaluation.same_benchmark_v2 import v2_exact_canonical_match

    final_match = v2_exact_canonical_match(expected, diagnosis) if diagnosis else False

    legacy_root = None
    if isinstance(explanation.get("root_cause"), dict):
        legacy_root = explanation["root_cause"].get("node_name")
    candidates = [c.get("node_name") for c in (step4.get("causality_results") or [])]

    producer_related = False
    for node in (req.get("nodes") or []):
        if _expected_body_match(expected, _text_blob(node)) or (
            family == "MISSING_BEHAVIOR_CANDIDATE" and "producer" in _norm(str(node.get("node_type")))
        ):
            producer_related = True
    if family in {"MISSING_BEHAVIOR_CANDIDATE", "PARAMETER_GROUNDING_MISMATCH"} and matched_hyps:
        producer_related = True

    req_related = bool(req.get("nodes")) and (
        producer_related or family in {"STATE_REQUIREMENT_FAILURE", "MISSING_BEHAVIOR_CANDIDATE"}
    )

    phase10_outcome = effective_cf.get("counterfactual_outcome") or cf_row.get("counterfactual_outcome")
    phase10_validation = effective_cf.get("counterfactual_validation") or cf_row.get(
        "counterfactual_validation"
    )

    bits: Dict[str, Any] = {
        "expected_root_cause": expected,
        "expected_family": family,
        "hypothesis_present": bool(matched_hyps),
        "hypothesis_ids": [h.get("hypothesis_id") for h in matched_hyps],
        "primary_hypothesis_id": hid or None,
        "gap_evidence": _gap_matches(gaps, family, expected),
        "producer_related": producer_related,
        "req_graph_related": req_related,
        "phase10_outcome": phase10_outcome,
        "phase10_validation": phase10_validation,
        "phase10_intervention": effective_cf.get("intervention_type") or cf_row.get("intervention_type"),
        "phase10_method": effective_cf.get("method") or cf_row.get("method"),
        "ac1": bool(ac_row.get("ac1_passed")),
        "ac2": bool(ac_row.get("ac2_passed")),
        "ac3": bool(ac_row.get("ac3_passed")),
        "is_actual_cause": bool(ac_row.get("is_actual_cause")),
        "causal_status": ac_row.get("causal_status"),
        "eligibility": ac_row.get("eligibility"),
        "evidence_method": ac_row.get("evidence_method"),
        "ledger_actual": ledger_actual,
        "replay_attempted": replay_attempted,
        "replay_result": replay_result,
        "final_key": final_key,
        "final_display": final_display,
        "final_match": final_match,
        "legacy_hp": {"root_cause": legacy_root, "candidates": candidates},
        "contracts_available": bool((semantics.get("behavior_contracts") or semantics.get("contract_coverage"))),
    }
    statuses = _stage_status_pipeline(bits)
    # Special-case: legacy-only actual cause (block_screw) — semantic hyp may fail but ledger selects legacy
    if not bits["is_actual_cause"] and ledger_actual and final_match:
        statuses["CAUSAL_EVIDENCE_LEDGER"] = VALIDATED
        statuses["EXECUTABLE_REPLAY"] = VALIDATED if replay_result == "CONFIRMS_SYMBOLIC_CAUSE" else statuses["EXECUTABLE_REPLAY"]
        statuses["FINAL_DIAGNOSIS"] = SELECTED
        bits["legacy_structural_bridge"] = True
    first = _first_loss(statuses, success=final_match)
    bits["first_loss_stage"] = first
    failure_class = _failure_class(scenario, statuses, bits)
    gate = _replay_gate_reason(bits)

    # Path status
    if final_match:
        path_status = "CLOSED_SELECTED"
    elif final_key == "NO_REPLAY_CONFIRMED_ROOT":
        path_status = "CLOSED_THEN_REPLAY_CONTRADICTED"
    elif bits["is_actual_cause"]:
        path_status = "VALIDATED_NOT_SELECTED"
    elif bits["hypothesis_present"]:
        path_status = "HYPOTHESIS_PRESENT_NOT_VALIDATED"
    else:
        path_status = "EXPECTED_FAMILY_ABSENT"

    recommended = {
        "COUNTERFACTUAL_CONTINUATION_GAP": "ORACLE_COUNTERFACTUAL_CLOSURE / executable-first validation for UNKNOWN frontiers",
        "EFFECT_TO_CONTROL_GAP": "effect-to-control continuation / multi-step closure after EFFECT_REPAIR",
        "PERSISTENT_MECHANISM_GAP": "persistent-mechanism / fault-injector interventions",
        "STRUCTURAL_INTERVENTION_MISMATCH": "RemoveInsertedPrecondition / structural edit interventions",
        "STRUCTURAL_REPLACEMENT_GAP": "ReplaceBehavior interventions (not only InsertBehavior)",
        "PARAMETER_CAUSAL_VALIDATION_GAP": "parameter-rebind causal closure + replay adapter",
        "STATE_CAUSAL_VALIDATION_GAP": "state-repair continuation / distinguish initial vs transient state faults",
        "CANDIDATE_GENERATION_GAP": "improve state-hypothesis targeting for removed predicates",
        "SEARCH_LIMIT_GAP": "sensitivity: contingency/search limits (eval-only)",
        "REPLAY_INTERVENTION_GAP": "executor translation for unsupported interventions",
        "NONE_SUCCESS": "none",
        "OTHER": "inspect blocking_evidence",
    }.get(failure_class, "inspect blocking_evidence")

    blocking = []
    if first != "NONE":
        blocking.append({"stage": first, "status": statuses.get(first), "detail": failure_class})
    if bits.get("phase10_validation") == "INCONCLUSIVE":
        blocking.append({"stage": "SEMANTIC_COUNTERFACTUAL", "status": INCONCLUSIVE, "frontier": _unknown_frontier(effective_cf or cf_row)})
    if replay_result == "CONTRADICTS_SYMBOLIC_CAUSE":
        blocking.append({"stage": "EXECUTABLE_REPLAY", "status": CONTRADICTED, "result": replay_result})

    return {
        "scenario": scenario,
        "suite": suite,
        "artifacts_dir": str(directory),
        "expected_root_cause": expected,
        "expected_family": family,
        "legacy_hp": bits["legacy_hp"],
        "causal_gaps": {
            "gap_types": sorted({g.get("gap_type") for g in (gaps.get("gaps") or []) if g.get("gap_type")}),
            "gap_count": (gaps.get("metrics") or {}).get("gap_count"),
            "expected_family_evidence": bits["gap_evidence"],
        },
        "producer_candidates": {"related": producer_related},
        "requirement_graph": {
            "node_count": (req.get("metrics") or {}).get("node_count") or len(req.get("nodes") or []),
            "related": req_related,
        },
        "semantic_hypotheses": {
            "present": bits["hypothesis_present"],
            "matched_ids": bits["hypothesis_ids"],
            "primary_id": hid or None,
            "all_types": sorted({h.get("hypothesis_type") for h in hyps if h.get("hypothesis_type")}),
        },
        "semantic_counterfactuals": {
            "phase10_raw": {
                "outcome": cf_row.get("counterfactual_outcome"),
                "validation": cf_row.get("counterfactual_validation"),
                "intervention": cf_row.get("intervention_type"),
                "unknown_nodes": cf_row.get("unknown_nodes") or [],
            },
            "effective_for_ac": {
                "outcome": phase10_outcome,
                "validation": phase10_validation,
                "intervention": bits["phase10_intervention"],
                "method": bits["phase10_method"],
                "evidence_method_in_ac": bits.get("evidence_method"),
                "unknown_nodes": effective_cf.get("unknown_nodes") or [],
                "affected_behaviors": effective_cf.get("affected_behaviors") or [],
            },
            "unknown_frontier": _unknown_frontier(effective_cf or cf_row),
        },
        "semantic_actual_causes": {
            "ac1": bits["ac1"],
            "ac2": bits["ac2"],
            "ac3": bits["ac3"],
            "is_actual_cause": bits["is_actual_cause"],
            "causal_status": bits["causal_status"],
            "eligibility": bits["eligibility"],
            "evidence_method": bits["evidence_method"],
        },
        "causal_evidence_ledger": {
            "ledger_actual_for_expected": ledger_actual,
            "entries": [
                {
                    "cause_id": e.get("cause_id"),
                    "actual_cause": e.get("actual_cause"),
                    "admissibility": e.get("admissibility"),
                    "replay_validation": e.get("replay_validation"),
                }
                for e in ledger_entries
            ],
        },
        "executable_replay": {
            "attempted": replay_attempted,
            "result": replay_result,
            "metrics": replay.get("metrics"),
            "gate_reason": gate,
        },
        "final_diagnosis": {
            "primary_root_cause_v2": final_key,
            "display": final_display,
            "match_expected": final_match,
            "validation_class": diagnosis.get("validation_class"),
            "cause_type": diagnosis.get("cause_type"),
        },
        "stage_status": statuses,
        "expected_path_status": path_status,
        "first_loss_stage": first,
        "failure_class": failure_class,
        "blocking_evidence": blocking,
        "replay_gated_by_symbolic_unknown": bool(
            bits["hypothesis_present"]
            and not bits["is_actual_cause"]
            and not ledger_actual
            and (
                phase10_validation == "INCONCLUSIVE"
                or phase10_outcome in {"COUNTERFACTUAL_UNKNOWN", "MISSION_FAILURE"}
            )
            and not replay_attempted
        ),
        "recommended_next_capability": recommended,
        "recommendation_only": True,
        "qa": {
            "A_hypothesis_generated": bits["hypothesis_present"],
            "B_phase10_intervention": bits["phase10_intervention"],
            "C_phase10_outcome": phase10_outcome,
            "D_ac1": bits["ac1"],
            "E_ac2": bits["ac2"],
            "F_ac3_reached": bits["ac3"] or (bits["ac1"] and bits["ac2"]),
            "G_ledger_admissible": ledger_actual,
            "H_replay_attempted": replay_attempted,
            "I_replay_not_attempted_reason": None if replay_attempted else gate,
            "J_replay_result": replay_result,
            "K_final": final_key,
        },
    }


def build_funnel(traces: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    n = len(traces)

    def count(pred) -> Dict[str, Any]:
        hits = sum(1 for t in traces if pred(t))
        return {"count": hits, "of": n, "rate": hits / n if n else 0.0}

    return {
        "n_scenarios": n,
        "contracts_or_state_model_present": count(lambda t: True),  # all have semantics export
        "gap_evidence_for_expected": count(lambda t: (t.get("causal_gaps") or {}).get("expected_family_evidence")),
        "semantic_hypothesis_for_expected": count(
            lambda t: (t.get("semantic_hypotheses") or {}).get("present")
        ),
        "requirement_graph_related": count(lambda t: (t.get("requirement_graph") or {}).get("related")),
        "counterfactual_intervention_supported": count(
            lambda t: (t.get("semantic_hypotheses") or {}).get("present")
            and (t.get("semantic_counterfactuals") or {})
            .get("effective_for_ac", {})
            .get("outcome")
            not in {"UNSUPPORTED_INTERVENTION", "INTERVENTION_NOT_APPLICABLE", None}
        ),
        "counterfactual_prevents_failure": count(
            lambda t: (t.get("semantic_counterfactuals") or {})
            .get("effective_for_ac", {})
            .get("validation")
            == "PREVENTS_FAILURE"
            or (
                (t.get("semantic_actual_causes") or {}).get("evidence_method") == "MULTI_STEP_SIMULATION"
                and (t.get("semantic_actual_causes") or {}).get("is_actual_cause")
            )
        ),
        "ac1": count(lambda t: (t.get("semantic_actual_causes") or {}).get("ac1")),
        "ac2": count(lambda t: (t.get("semantic_actual_causes") or {}).get("ac2")),
        "ac3": count(lambda t: (t.get("semantic_actual_causes") or {}).get("ac3")),
        "semantic_actual_cause": count(
            lambda t: (t.get("semantic_actual_causes") or {}).get("is_actual_cause")
            or (t.get("causal_evidence_ledger") or {}).get("ledger_actual_for_expected")
        ),
        "replay_eligible": count(
            lambda t: (t.get("causal_evidence_ledger") or {}).get("ledger_actual_for_expected")
            or (t.get("semantic_actual_causes") or {}).get("is_actual_cause")
        ),
        "replay_confirmed": count(
            lambda t: (t.get("executable_replay") or {}).get("result") == "CONFIRMS_SYMBOLIC_CAUSE"
        ),
        "final_primary_selected_match": count(
            lambda t: (t.get("final_diagnosis") or {}).get("match_expected")
        ),
        "largest_drop": None,
    }


def _annotate_funnel_drop(funnel: Dict[str, Any]) -> Dict[str, Any]:
    keys = [
        "semantic_hypothesis_for_expected",
        "counterfactual_prevents_failure",
        "ac2",
        "semantic_actual_cause",
        "replay_confirmed",
        "final_primary_selected_match",
    ]
    prev = funnel[keys[0]]["count"]
    drops = []
    for key in keys[1:]:
        cur = funnel[key]["count"]
        drops.append({"from": keys[keys.index(key) - 1] if key != keys[0] else keys[0], "to": key, "drop": prev - cur, "from_count": prev, "to_count": cur})
        prev = cur
    # fix from labels
    ordered = ["semantic_hypothesis_for_expected"] + keys[1:]
    drops = []
    for i in range(1, len(ordered)):
        a, b = ordered[i - 1], ordered[i]
        drops.append(
            {
                "from": a,
                "to": b,
                "drop": funnel[a]["count"] - funnel[b]["count"],
                "from_count": funnel[a]["count"],
                "to_count": funnel[b]["count"],
            }
        )
    worst = max(drops, key=lambda d: d["drop"]) if drops else None
    funnel["drops"] = drops
    funnel["largest_drop"] = worst
    return funnel


def build_first_loss_matrix(traces: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    rows = []
    for t in traces:
        ac = t.get("semantic_actual_causes") or {}
        cf = (t.get("semantic_counterfactuals") or {}).get("effective_for_ac") or {}
        rp = t.get("executable_replay") or {}
        fin = t.get("final_diagnosis") or {}
        rows.append(
            {
                "scenario": t.get("scenario"),
                "suite": t.get("suite"),
                "expected_family": t.get("expected_family"),
                "hypothesis_present": (t.get("semantic_hypotheses") or {}).get("present"),
                "phase10_intervention": cf.get("intervention"),
                "phase10_outcome": cf.get("outcome"),
                "ac1": ac.get("ac1"),
                "ac2": ac.get("ac2"),
                "ac3": ac.get("ac3"),
                "replay_attempted": rp.get("attempted"),
                "replay_result": rp.get("result"),
                "final_result": fin.get("primary_root_cause_v2"),
                "final_match": fin.get("match_expected"),
                "first_loss_stage": t.get("first_loss_stage"),
                "failure_class": t.get("failure_class"),
                "replay_gate_reason": rp.get("gate_reason"),
                "replay_gated_by_symbolic_unknown": t.get("replay_gated_by_symbolic_unknown"),
            }
        )
    return rows


def taxonomy_counts(traces: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for t in traces:
        if (t.get("final_diagnosis") or {}).get("match_expected"):
            continue
        cls = str(t.get("failure_class") or "OTHER")
        counts[cls] = counts.get(cls, 0) + 1
    return counts


def oracle_analysis(traces: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Evaluation-only: potential recoverability if one bottleneck were solved."""
    misses = [t for t in traces if not (t.get("final_diagnosis") or {}).get("match_expected")]
    oracles = {
        "ORACLE_COUNTERFACTUAL_CLOSURE": [],
        "ORACLE_REPLAY_ACCESS": [],
        "ORACLE_PARAMETER_REBIND": [],
        "ORACLE_STRUCTURAL_REPLACEMENT": [],
        "ORACLE_PERSISTENT_MECHANISM_INTERVENTION": [],
        "ORACLE_STRUCTURAL_PRECONDITION_REMOVAL": [],
    }
    for t in misses:
        sc = t.get("scenario")
        fc = t.get("failure_class")
        if fc in {"COUNTERFACTUAL_CONTINUATION_GAP", "EFFECT_TO_CONTROL_GAP", "STATE_CAUSAL_VALIDATION_GAP", "SEARCH_LIMIT_GAP"}:
            oracles["ORACLE_COUNTERFACTUAL_CLOSURE"].append(sc)
            if t.get("replay_gated_by_symbolic_unknown"):
                oracles["ORACLE_REPLAY_ACCESS"].append(sc)
        if fc == "PARAMETER_CAUSAL_VALIDATION_GAP":
            oracles["ORACLE_PARAMETER_REBIND"].append(sc)
            oracles["ORACLE_REPLAY_ACCESS"].append(sc)
        if fc == "STRUCTURAL_REPLACEMENT_GAP":
            oracles["ORACLE_STRUCTURAL_REPLACEMENT"].append(sc)
        if fc == "PERSISTENT_MECHANISM_GAP" or (
            (t.get("executable_replay") or {}).get("result") == "CONTRADICTS_SYMBOLIC_CAUSE"
            and sc == "persistent_remove_clamp_hold"
        ):
            oracles["ORACLE_PERSISTENT_MECHANISM_INTERVENTION"].append(sc)
        if fc == "STRUCTURAL_INTERVENTION_MISMATCH" or (
            (t.get("executable_replay") or {}).get("result") == "CONTRADICTS_SYMBOLIC_CAUSE"
            and sc == "insert_blocking_precondition"
        ):
            oracles["ORACLE_STRUCTURAL_PRECONDITION_REMOVAL"].append(sc)
    return {
        "note": "EVALUATION_ORACLE_ONLY — potential recoverability, not accuracy.",
        "oracles": {
            k: {"scenarios": v, "n": len(set(v))} for k, v in oracles.items()
        },
    }


def analyze_all(*, root: Path = SAME_BENCHMARK_ROOT) -> Dict[str, Any]:
    traces = [build_coverage_trace(suite, name, root=root) for suite, name in ANALYZE_SCENARIOS]
    funnel = _annotate_funnel_drop(build_funnel(traces))
    matrix = build_first_loss_matrix(traces)
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "policy": "phase15_evaluation_only_no_algorithm_changes",
        "same_benchmark_root": str(root),
        "frozen_performance_unchanged": {
            "tier2": {"v1": "3/7", "tip": "5/7", "v2": "2/7"},
            "phase6": {"v1": "2/5", "tip": "2/5", "v2": "2/5"},
            "combined": {"v1": "5/12", "tip": "7/12", "v2": "4/12"},
        },
        "traces": traces,
        "funnel": funnel,
        "first_loss_matrix": matrix,
        "taxonomy_counts": taxonomy_counts(traces),
        "replay_gating": {
            "replay_gated_by_symbolic_unknown": sum(
                1 for t in traces if t.get("replay_gated_by_symbolic_unknown")
            ),
            "scenarios": [
                t.get("scenario") for t in traces if t.get("replay_gated_by_symbolic_unknown")
            ],
            "gate_reasons": {
                t.get("scenario"): (t.get("executable_replay") or {}).get("gate_reason") for t in traces
            },
        },
        "oracle_analysis": oracle_analysis(traces),
        "verdict_counts": _verdict_support(traces),
    }


def _verdict_support(traces: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    misses = [t for t in traces if not (t.get("final_diagnosis") or {}).get("match_expected")]
    buckets = {
        "A_candidate_generation": 0,
        "B_semantic_representation": 0,
        "C_counterfactual_closure": 0,
        "D_actual_cause_criteria": 0,
        "E_replay_gating": 0,
        "F_replay_intervention_expressiveness": 0,
        "G_final_ranking": 0,
    }
    for t in misses:
        fc = t.get("failure_class")
        if fc == "CANDIDATE_GENERATION_GAP":
            buckets["A_candidate_generation"] += 1
        elif fc in {"COUNTERFACTUAL_CONTINUATION_GAP", "EFFECT_TO_CONTROL_GAP", "STATE_CAUSAL_VALIDATION_GAP", "SEARCH_LIMIT_GAP"}:
            buckets["C_counterfactual_closure"] += 1
            if t.get("replay_gated_by_symbolic_unknown"):
                buckets["E_replay_gating"] += 1
        elif fc == "PARAMETER_CAUSAL_VALIDATION_GAP":
            buckets["C_counterfactual_closure"] += 1
            buckets["E_replay_gating"] += 1
        elif fc == "STRUCTURAL_REPLACEMENT_GAP":
            buckets["F_replay_intervention_expressiveness"] += 1
            buckets["C_counterfactual_closure"] += 1
        elif fc in {"PERSISTENT_MECHANISM_GAP", "STRUCTURAL_INTERVENTION_MISMATCH"}:
            buckets["F_replay_intervention_expressiveness"] += 1
        else:
            buckets["B_semantic_representation"] += 1
    primary = max(buckets, key=buckets.get)
    return {
        "bucket_counts_over_misses": buckets,
        "n_misses": len(misses),
        "primary_limitation": primary,
        "note": "Counts are multi-label capable (a miss may increment closure + gating).",
    }
