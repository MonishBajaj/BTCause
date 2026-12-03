"""P8.1 structural repair contract — replay-validated placement from frozen artifacts only."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.integrations.kios_repair.dto import (
    STATUS_CONFIRMED,
    STATUS_INCONCLUSIVE,
    STATUS_POSSIBLE,
    STATUS_POSSIBLE_UNCONFIRMED,
    CausalCandidate,
    CausalDiagnosisPackage,
)

STRUCTURAL_SCHEMA_VERSION = "p8.1.0"

REPLAY_CONFIRMED = frozenset(
    {
        "CONFIRMS_SYMBOLIC_CAUSE",
        "RESOLVED_SUCCESS_BY_REPLAY",
        "EXECUTABLE_REPLAY_CONFIRMED",
    }
)


def _hid_from_cause_id(cause_id: Optional[str]) -> Optional[str]:
    if not cause_id or not isinstance(cause_id, str):
        return None
    m = re.search(r"(H\d+:[A-Z0-9_]+)", cause_id)
    return m.group(1) if m else None


def _read_oracle_flags(scenario_dir: Optional[Path]) -> Dict[str, Any]:
    flags = {"oracle_accessed_during_diagnosis": False, "checked_paths": []}
    if not scenario_dir:
        return flags
    for name in ("p63_frozen_diagnosis.json", "p5_frozen_diagnosis.json"):
        p = scenario_dir / name
        if not p.is_file():
            continue
        flags["checked_paths"].append(str(p))
        import json

        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("oracle_accessed_during_diagnosis") is True:
            flags["oracle_accessed_during_diagnosis"] = True
    return flags


def _replay_confirmed(row: Optional[Mapping[str, Any]]) -> bool:
    if not row:
        return False
    rv = row.get("replay_validation")
    if rv in REPLAY_CONFIRMED:
        return True
    meta = row.get("metadata") or {}
    replay = meta.get("replay") or {}
    if replay.get("replay_validation") in REPLAY_CONFIRMED:
        return True
    if row.get("resolved_counterfactual_status") == "RESOLVED_SUCCESS_BY_REPLAY":
        return True
    return False


def _extract_applied(row: Mapping[str, Any]) -> Dict[str, Any]:
    for key in ("applied", "insertion_context", "remove_context"):
        val = row.get(key)
        if isinstance(val, dict) and val:
            return dict(val)
    intervention = row.get("intervention") or {}
    if isinstance(intervention, dict):
        meta = intervention.get("metadata") or {}
        if meta:
            return dict(meta)
    return {}


def _ledger_insertion_context(ledger: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    if not ledger:
        return {}
    meta = ledger.get("metadata") or {}
    replay = meta.get("replay") or {}
    ctx = replay.get("insertion_context") or replay.get("remove_context") or {}
    return dict(ctx) if isinstance(ctx, dict) else {}


def _index_artifacts(artifacts: Mapping[str, Any]) -> Dict[str, Any]:
    hyps: Dict[str, Dict[str, Any]] = {}
    step11 = artifacts.get("step11_semantic_hypotheses") or {}
    for h in step11.get("hypotheses") or []:
        if isinstance(h, dict) and h.get("hypothesis_id"):
            hyps[str(h["hypothesis_id"])] = h

    esc: Dict[str, Dict[str, Any]] = {}
    for row in (artifacts.get("step15b_counterfactual_escalation") or {}).get("results") or []:
        if isinstance(row, dict) and row.get("hypothesis_id"):
            esc[str(row["hypothesis_id"])] = row

    replays: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in (artifacts.get("step15_executable_replay") or {}).get("results") or []:
        if not isinstance(row, dict):
            continue
        keys: Set[str] = set()
        for k in (
            row.get("hypothesis_id"),
            _hid_from_cause_id(row.get("cause_id")),
        ):
            if k:
                keys.add(str(k))
        if row.get("cause_id"):
            keys.add(str(row["cause_id"]))
        ctx = row.get("insertion_context") or {}
        if ctx.get("hypothesis_id"):
            keys.add(str(ctx["hypothesis_id"]))
        for k in keys:
            replays[k].append(row)

    ledger: Dict[str, Dict[str, Any]] = {}
    step14 = artifacts.get("step14_causal_evidence_ledger") or {}
    for bucket in (
        "entries",
        "results",
        "confirmed",
        "inconclusive",
        "contradicted",
        "possible",
    ):
        rows = step14.get(bucket)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            hid = row.get("hypothesis_id") or _hid_from_cause_id(row.get("cause_id"))
            if hid:
                ledger[str(hid)] = row
            if row.get("cause_id"):
                ledger[str(row["cause_id"])] = row

    s12: Dict[str, Dict[str, Any]] = {}
    step12 = artifacts.get("step12_semantic_counterfactuals") or {}
    for row in step12.get("results") or step12.get("counterfactuals") or []:
        if isinstance(row, dict) and row.get("hypothesis_id"):
            s12[str(row["hypothesis_id"])] = row

    return {
        "hyps": hyps,
        "esc": esc,
        "replays": dict(replays),
        "ledger": ledger,
        "s12": s12,
    }


def _oracle_blocks_replay_fields(
    applied: Mapping[str, Any],
    oracle_flags: Mapping[str, Any],
) -> Tuple[bool, List[str]]:
    reasons: List[str] = []
    if oracle_flags.get("oracle_accessed_during_diagnosis"):
        reasons.append("oracle_accessed_during_diagnosis")
    if applied.get("no_reference_tree") is False:
        reasons.append("no_reference_tree_false")
    if applied.get("not_planted_reference_restore") is False:
        reasons.append("planted_reference_restore")
    constructed = str(applied.get("constructed_from") or "").upper()
    if any(x in constructed for x in ("REFERENCE_TREE", "ORACLE", "PLANTED_RESTORE")):
        reasons.append(f"constructed_from={applied.get('constructed_from')}")
    return bool(reasons), reasons


@dataclass
class StructuralTarget:
    node_name: Optional[str] = None
    structural_path: Optional[List[int]] = None
    parent_name: Optional[str] = None
    child_index: Optional[int] = None
    insertion_before: Optional[str] = None
    insertion_after: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        if self.node_name is not None:
            out["node_name"] = self.node_name
        if self.structural_path is not None:
            out["structural_path"] = list(self.structural_path)
        if self.parent_name is not None:
            out["parent_name"] = self.parent_name
        if self.child_index is not None:
            out["child_index"] = self.child_index
        if self.insertion_before is not None:
            out["insertion_before"] = self.insertion_before
        if self.insertion_after is not None:
            out["insertion_after"] = self.insertion_after
        return out


@dataclass
class ReplacementTarget:
    old_behavior: Optional[str] = None
    new_behavior: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        if self.old_behavior is not None:
            out["old_behavior"] = self.old_behavior
        if self.new_behavior is not None:
            out["new_behavior"] = self.new_behavior
        return out


@dataclass
class ParameterTarget:
    localization: Optional[str] = None
    parameter_name: Optional[str] = None
    current_value: Optional[Any] = None
    proposed_value: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        if self.localization is not None:
            out["localization"] = self.localization
        if self.parameter_name is not None:
            out["parameter_name"] = self.parameter_name
        if self.current_value is not None:
            out["current_value"] = self.current_value
        if self.proposed_value is not None:
            out["proposed_value"] = self.proposed_value
        return out


@dataclass
class StructuralProvenance:
    replay_validated: bool = False
    validation_source: Optional[str] = None
    no_reference_tree: Optional[bool] = None
    oracle_accessed: bool = False
    confidence_class: Optional[str] = None
    excluded_fields: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "replay_validated": self.replay_validated,
            "oracle_accessed": self.oracle_accessed,
        }
        if self.validation_source is not None:
            out["validation_source"] = self.validation_source
        if self.no_reference_tree is not None:
            out["no_reference_tree"] = self.no_reference_tree
        if self.confidence_class is not None:
            out["confidence_class"] = self.confidence_class
        if self.excluded_fields:
            out["excluded_fields"] = list(self.excluded_fields)
        return out


@dataclass
class StructuralInterventionPayload:
    hypothesis_id: str
    intervention_kind: str
    causal_status: str
    subject: Optional[str] = None
    binding: Dict[str, Any] = field(default_factory=dict)
    structural_target: Optional[StructuralTarget] = None
    replacement: Optional[ReplacementTarget] = None
    parameter_target: Optional[ParameterTarget] = None
    provenance: StructuralProvenance = field(default_factory=StructuralProvenance)
    ambiguity_group_id: Optional[str] = None
    schema_version: str = STRUCTURAL_SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "hypothesis_id": self.hypothesis_id,
            "intervention_kind": self.intervention_kind,
            "causal_status": self.causal_status,
            "schema_version": self.schema_version,
            "provenance": self.provenance.to_dict(),
        }
        if self.subject is not None:
            out["subject"] = self.subject
        if self.binding:
            out["binding"] = dict(self.binding)
        if self.structural_target is not None:
            st = self.structural_target.to_dict()
            if st:
                out["structural_target"] = st
        if self.replacement is not None:
            rep = self.replacement.to_dict()
            if rep:
                out["replacement"] = rep
        if self.parameter_target is not None:
            pt = self.parameter_target.to_dict()
            if pt:
                out["parameter_target"] = pt
        if self.ambiguity_group_id is not None:
            out["ambiguity_group_id"] = self.ambiguity_group_id
        return out


def _executable_replay_confirmed(replays: Sequence[Mapping[str, Any]]) -> bool:
    for row in replays:
        if not _replay_confirmed(row):
            continue
        if row.get("intervention_applied") or row.get("replay_completed"):
            return True
        applied = _extract_applied(row)
        if applied.get("parent_name") or applied.get("insertion_before") or applied.get("structural_path"):
            return True
    return False


def _collect_evidence(
    candidate: CausalCandidate,
    idx: Mapping[str, Any],
) -> Dict[str, Any]:
    hid = str(candidate.hypothesis_id or "")
    replays: List[Dict[str, Any]] = list(idx["replays"].get(hid, []))
    if candidate.cause_id and idx["replays"].get(str(candidate.cause_id)):
        replays.extend(idx["replays"][str(candidate.cause_id)])
    applied: Dict[str, Any] = {}
    for row in replays:
        applied.update(_extract_applied(row))
    ledger = idx["ledger"].get(hid) or (
        idx["ledger"].get(str(candidate.cause_id)) if candidate.cause_id else None
    )
    ledger_ctx = _ledger_insertion_context(ledger)
    if ledger_ctx:
        applied.update({k: v for k, v in ledger_ctx.items() if v is not None})

    esc = idx["esc"].get(hid)
    hyp = idx["hyps"].get(hid)
    s12 = idx["s12"].get(hid)

    exec_replay = _executable_replay_confirmed(replays)
    ledger_replay = bool(
        ledger
        and (
            ledger.get("replay_validation") in REPLAY_CONFIRMED
            or _ledger_insertion_context(ledger)
        )
    )
    escalation_replay = _replay_confirmed(esc)

    replay_confirmed = exec_replay or (ledger_replay and bool(ledger_ctx))
    any_replay_signal = replay_confirmed or escalation_replay

    validation_source = None
    if exec_replay:
        validation_source = "executable_replay"
    elif ledger_replay and ledger_ctx:
        validation_source = "causal_evidence_ledger"
    elif escalation_replay:
        validation_source = "escalation_validation"
    elif esc and esc.get("replay_attempted"):
        validation_source = "escalation_validation"

    return {
        "applied": applied,
        "ledger": ledger,
        "esc": esc,
        "hyp": hyp,
        "s12": s12,
        "replay_confirmed": replay_confirmed,
        "executable_replay_confirmed": exec_replay,
        "escalation_replay": escalation_replay,
        "any_replay_signal": any_replay_signal,
        "validation_source": validation_source,
    }


def _maybe_set(
    target: StructuralTarget,
    field_name: str,
    value: Any,
    *,
    replay_confirmed: bool,
    applied: Mapping[str, Any],
    oracle_flags: Mapping[str, Any],
    excluded: List[str],
) -> None:
    if value is None:
        return
    blocked, reasons = _oracle_blocks_replay_fields(applied, oracle_flags)
    if blocked:
        excluded.extend([f"{field_name}:{r}" for r in reasons])
        return
    if not replay_confirmed:
        excluded.append(f"{field_name}:not_replay_validated")
        return
    setattr(target, field_name, value)


def build_structural_payload_for_candidate(
    candidate: CausalCandidate,
    *,
    artifacts: Mapping[str, Any],
    oracle_flags: Optional[Mapping[str, Any]] = None,
    idx: Optional[Mapping[str, Any]] = None,
) -> StructuralInterventionPayload:
    """Build one structural payload from frozen artifacts for a causal candidate."""
    oracle_flags = dict(oracle_flags or {})
    idx = idx or _index_artifacts(artifacts)
    ev = _collect_evidence(candidate, idx)
    applied = ev["applied"]
    hyp = ev["hyp"] or {}
    hyp_ev = hyp.get("evidence") or {}
    s12 = ev["s12"] or {}

    excluded: List[str] = []
    if oracle_flags.get("oracle_accessed_during_diagnosis"):
        excluded.append("package:oracle_accessed_during_diagnosis")

    kind = candidate.validated_intervention_kind or "UNKNOWN"
    status = candidate.causal_status
    payload = StructuralInterventionPayload(
        hypothesis_id=str(candidate.hypothesis_id or candidate.cause_id or "unknown"),
        intervention_kind=kind,
        causal_status=status,
        subject=candidate.subject,
        binding=dict(candidate.binding or {}),
        ambiguity_group_id=hyp_ev.get("ambiguity_group_id"),
    )

    prov = StructuralProvenance(
        replay_validated=ev["replay_confirmed"],
        validation_source=ev["validation_source"],
        no_reference_tree=applied.get("no_reference_tree"),
        oracle_accessed=bool(oracle_flags.get("oracle_accessed_during_diagnosis")),
        confidence_class=status if status == STATUS_CONFIRMED else "UNCONFIRMED",
        excluded_fields=list(excluded),
    )

    if kind == "INSERT_BEHAVIOR":
        st = StructuralTarget()
        parent = applied.get("parent_name")
        index = applied.get("child_index")
        if index is None:
            index = applied.get("index")
        anchor = applied.get("insertion_before")
        _maybe_set(
            st,
            "parent_name",
            parent,
            replay_confirmed=ev["replay_confirmed"],
            applied=applied,
            oracle_flags=oracle_flags,
            excluded=excluded,
        )
        _maybe_set(
            st,
            "child_index",
            index,
            replay_confirmed=ev["replay_confirmed"],
            applied=applied,
            oracle_flags=oracle_flags,
            excluded=excluded,
        )
        _maybe_set(
            st,
            "insertion_before",
            anchor,
            replay_confirmed=ev["replay_confirmed"],
            applied=applied,
            oracle_flags=oracle_flags,
            excluded=excluded,
        )
        if st.to_dict():
            payload.structural_target = st

    elif kind == "REMOVE_NODE":
        st = StructuralTarget()
        node = (
            candidate.implicated_node
            or candidate.subject
            or applied.get("removed_node")
            or applied.get("subject")
        )
        if node:
            st.node_name = node
        path = applied.get("structural_path")
        parent = applied.get("parent_name")
        index = applied.get("child_index")
        if index is None:
            index = applied.get("index")
        _maybe_set(
            st,
            "structural_path",
            list(path) if isinstance(path, list) else path,
            replay_confirmed=ev["replay_confirmed"],
            applied=applied,
            oracle_flags=oracle_flags,
            excluded=excluded,
        )
        _maybe_set(
            st,
            "parent_name",
            parent,
            replay_confirmed=ev["replay_confirmed"],
            applied=applied,
            oracle_flags=oracle_flags,
            excluded=excluded,
        )
        _maybe_set(
            st,
            "child_index",
            index,
            replay_confirmed=ev["replay_confirmed"],
            applied=applied,
            oracle_flags=oracle_flags,
            excluded=excluded,
        )
        if st.to_dict():
            payload.structural_target = st

    elif kind == "REPLACE_BEHAVIOR":
        old = candidate.subject
        new = (
            candidate.counterfactual_value
            or candidate.counterfactual_repair
            or s12.get("counterfactual_value")
        )
        if isinstance(new, str) and "=" in new and not new.startswith("action:"):
            # BehaviorSelection(...)=pick_up → pick_up
            new = new.rsplit("=", 1)[-1].strip()
        rep = ReplacementTarget(old_behavior=old, new_behavior=new)
        payload.replacement = rep
        prov.replay_validated = ev["executable_replay_confirmed"]
        if not prov.replay_validated:
            prov.validation_source = prov.validation_source or "escalation_validation"

    elif kind == "REBIND_PARAMETER":
        pt = ParameterTarget(
            localization=hyp_ev.get("localization"),
            parameter_name=hyp_ev.get("parameter_name"),
        )
        params = (candidate.validated_intervention_payload or {}).get("parameters")
        if params:
            pt.proposed_value = dict(params)
        payload.parameter_target = pt
        prov.replay_validated = False
        prov.validation_source = prov.validation_source or "hypothesis_evidence"

    prov.excluded_fields = list(dict.fromkeys(excluded))
    payload.provenance = prov
    return payload


def build_structural_interventions(
    artifacts: Mapping[str, Any],
    candidates: Sequence[CausalCandidate],
    *,
    scenario_dir: Optional[Path] = None,
) -> List[StructuralInterventionPayload]:
    """Build structural payloads for all supplied candidates (no ranking/collapse)."""
    oracle_flags = _read_oracle_flags(scenario_dir)
    idx = _index_artifacts(artifacts)
    out: List[StructuralInterventionPayload] = []
    seen: Set[str] = set()
    for c in candidates:
        hid = c.hypothesis_id or c.cause_id
        if not hid or hid in seen:
            continue
        seen.add(str(hid))
        out.append(
            build_structural_payload_for_candidate(
                c, artifacts=artifacts, oracle_flags=oracle_flags, idx=idx
            )
        )
    return out


def attach_structural_interventions(
    pkg: CausalDiagnosisPackage,
    artifacts: Mapping[str, Any],
    *,
    scenario_dir: Optional[Path] = None,
) -> CausalDiagnosisPackage:
    """Extension hook: populate pkg.structural_interventions without mutating causal fields."""
    candidates: List[CausalCandidate] = []
    if pkg.confirmed_root_cause is not None:
        candidates.append(pkg.confirmed_root_cause)
    candidates.extend(pkg.possible_root_causes)
    pkg.structural_interventions = build_structural_interventions(
        artifacts, candidates, scenario_dir=scenario_dir
    )
    return pkg


def causal_core_dict(pkg: CausalDiagnosisPackage) -> Dict[str, Any]:
    """Serialize package without structural extension (P7 causal core fingerprint)."""
    d = pkg.to_dict()
    d.pop("structural_interventions", None)
    return d
