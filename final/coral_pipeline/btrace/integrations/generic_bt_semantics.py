"""
Phase 5F — Generic behavior-tree semantics extraction from deterministic records.

No domain-specific vocabulary. Uses tick_records, structure_map, blackboard state,
and optional metadata only.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

_SYMBOL_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\((.*)\)$")


def parse_bt_symbol(name: str) -> Dict[str, Any]:
    """
    Parse generic BT symbol forms: ``Verb(arg)``, ``Verb(a,b)``, ``Predicate(x)``.

    Returns symbol, arguments, arity, raw_name. Does not interpret semantics.
    """
    raw = str(name).strip()
    m = _SYMBOL_RE.match(raw)
    if not m:
        return {
            "symbol": raw,
            "arguments": [],
            "arity": 0,
            "raw_name": raw,
            "parsed": False,
        }
    symbol = m.group(1)
    inner = m.group(2).strip()
    if not inner:
        args: List[str] = []
    else:
        args = [a.strip() for a in inner.split(",") if a.strip()]
    return {
        "symbol": symbol,
        "arguments": args,
        "arity": len(args),
        "raw_name": raw,
        "parsed": True,
    }


def _truthy(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return bool(value)


def _metadata_goal_keys(metadata: Dict[str, Any]) -> List[Tuple[str, str, float, str]]:
    """Return (key, source, confidence, evidence) from explicit metadata."""
    out: List[Tuple[str, str, float, str]] = []
    for field in ("runtime_goal_predicates", "goal_predicates"):
        vals = metadata.get(field)
        if vals:
            for g in vals:
                key = str(g).strip()
                if key:
                    out.append(
                        (
                            key,
                            f"metadata.{field}",
                            0.98,
                            f"Explicit goal predicate in metadata field '{field}'.",
                        )
                    )
    # Optional metadata expression only; never required for inference.  # audit:allow
    meta_goal_expr = metadata.get("goal_str")
    if meta_goal_expr and isinstance(meta_goal_expr, str):
        for part in re.split(r"\s*&\s*|\s*\|\s*", meta_goal_expr.strip()):
            part = part.strip()
            if part:
                out.append(
                    (
                        part,
                        "metadata.goal_str",
                        0.85,
                        "Token from metadata goal_str expression.",
                    )
                )
    return out


def _final_tick_record(tick_records: List[Any]) -> Optional[Any]:
    if not tick_records:
        return None
    return max(tick_records, key=lambda r: getattr(r, "tick", 0))


def _keys_from_blackboard(bb: Dict[str, Any]) -> Set[str]:
    skip = {"__decision_signature__"}
    return {str(k) for k, v in bb.items() if k not in skip and _truthy(v)}


def infer_goal_candidates(
    tick_records: List[Any],
    structure_map: Dict[str, Any],
    metadata: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Infer ranked goal candidates from metadata, blackboard, and structure_map.
    """
    metadata = metadata or {}
    candidates: Dict[str, Dict[str, Any]] = {}

    def add(key: str, source: str, confidence: float, evidence: str) -> None:
        key = str(key).strip()
        if not key:
            return
        prev = candidates.get(key)
        if prev is None or confidence > prev["confidence"]:
            candidates[key] = {
                "key": key,
                "source": source,
                "confidence": round(confidence, 3),
                "evidence": evidence,
            }
        elif prev and confidence == prev["confidence"]:
            prev["evidence"] = prev["evidence"] + f"; also: {evidence}"

    for key, source, conf, ev in _metadata_goal_keys(metadata):
        add(key, source, conf, ev)

    last = _final_tick_record(tick_records)
    final_bb: Dict[str, Any] = getattr(last, "blackboard_state", None) or {} if last else {}
    final_tick = getattr(last, "tick", None) if last else None

    final_success_conditions: Set[str] = set()
    if last:
        for ev in getattr(last, "node_events", []) or []:
            if getattr(ev, "node_type", "") == "Condition" and getattr(ev, "status", "") == "SUCCESS":
                final_success_conditions.add(str(getattr(ev, "node_name", "")))

    for key in final_success_conditions:
        add(
            key,
            "final_tick.condition_success",
            0.72,
            f"Condition `{key}` returned SUCCESS on final tick {final_tick}.",
        )

    became_true: Dict[str, int] = {}
    for rec in tick_records:
        tick = getattr(rec, "tick", 0)
        for delta in getattr(rec, "blackboard_updates", []) or []:
            k = str(getattr(delta, "key", ""))
            old_v = getattr(delta, "old_value", None)
            new_v = getattr(delta, "new_value", None)
            if k and _truthy(new_v) and not _truthy(old_v):
                if k not in became_true:
                    became_true[k] = tick

    for key, tick in became_true.items():
        conf = 0.55
        if key in final_success_conditions:
            conf = 0.78
        if key in _keys_from_blackboard(final_bb):
            conf = min(0.88, conf + 0.1)
        add(
            key,
            "blackboard_update.false_to_true",
            conf,
            f"Blackboard key `{key}` became true at tick {tick}.",
        )

    condition_nodes = [
        (name, fn)
        for name, fn in (structure_map or {}).items()
        if getattr(fn, "node_type", None) == "Condition"
    ]
    if condition_nodes:
        success_counts: Counter[str] = Counter()
        for rec in tick_records:
            for ev in getattr(rec, "node_events", []) or []:
                if getattr(ev, "node_type", "") == "Condition" and getattr(ev, "status", "") == "SUCCESS":
                    success_counts[str(getattr(ev, "node_name", ""))] += 1
        shallow = sorted(
            condition_nodes,
            key=lambda x: (getattr(x[1], "depth", 99), x[0]),
        )[:20]
        for name, fn in shallow:
            depth = getattr(fn, "depth", 99)
            if name in final_success_conditions:
                conf = 0.65 - min(depth, 10) * 0.02
                add(
                    name,
                    "structure_map.shallow_condition",
                    max(0.4, conf),
                    f"Shallow Condition (depth={depth}) with SUCCESS on final tick.",
                )
            if success_counts.get(name, 0) >= max(2, len(tick_records) // 3):
                add(
                    name,
                    "structure_map.repeated_success",
                    0.5,
                    f"Condition succeeded in {success_counts[name]} ticks (repeated check).",
                )

    ranked = sorted(candidates.values(), key=lambda c: (-c["confidence"], c["key"]))
    return ranked[:30]


def _goal_key_set(goal_candidates: Optional[List[Dict[str, Any]]]) -> Set[str]:
    if not goal_candidates:
        return set()
    return {str(c["key"]) for c in goal_candidates}


def _related_goal(node_or_key: str, goal_candidates: Set[str]) -> Optional[str]:
    if node_or_key in goal_candidates:
        return node_or_key
    parsed = parse_bt_symbol(node_or_key)
    for g in goal_candidates:
        gp = parse_bt_symbol(g)
        if parsed["symbol"] and parsed["symbol"] == gp["symbol"]:
            if not parsed["arguments"] or parsed["arguments"] == gp["arguments"]:
                return g
        if node_or_key == g:
            return g
    return None


def generic_meaning(node_name: str, node_type: str, status: str) -> str:
    """Evidence-based description without domain templates."""
    return f"{node_type} `{node_name}` {status.lower()}."


def classify_event_relevance(
    event: Dict[str, Any],
    goal_candidates: List[Dict[str, Any]],
    tick_records: List[Any],
    structure_map: Dict[str, Any],
) -> str:
    """Generic relevance label for a single node event."""
    del structure_map
    node_name = str(event.get("node_name", ""))
    node_type = str(event.get("node_type", ""))
    status = str(event.get("status", ""))
    tick = event.get("tick")
    goals = _goal_key_set(goal_candidates)
    related = _related_goal(node_name, goals)

    if status == "SUCCESS":
        if node_type == "Action":
            if related:
                return "goal_candidate"
            for rec in tick_records:
                if getattr(rec, "tick", None) != tick:
                    continue
                for delta in getattr(rec, "blackboard_updates", []) or []:
                    if _truthy(getattr(delta, "new_value", None)):
                        return "achievement_action"
            return "supporting_action"
        if node_type == "Condition":
            if related:
                return "goal_candidate"
            return "non_goal_condition"

    if status == "FAILURE":
        if node_type == "Condition":
            if related:
                return "failed_condition"
            last = _final_tick_record(tick_records)
            if last and tick == getattr(last, "tick", None) and related is None:
                return "failed_condition"
            return "non_goal_condition"
        return "failed_condition"

    return "unknown"


def build_achievement_timeline(
    tick_records: List[Any],
    structure_map: Dict[str, Any],
    goal_candidates: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """
  Build chronological achievement evidence from tick records (no hardcoded action prefixes).
    """
    del structure_map
    goals = _goal_key_set(goal_candidates)
    timeline: List[Dict[str, Any]] = []
    seen: Set[Tuple[int, str, str]] = set()
    first_goal_true: Dict[str, int] = {}

    def append_entry(
        tick: int,
        node: str,
        node_type: str,
        status: str,
        evidence_type: str,
        related_goal: Optional[str],
        confidence: float,
    ) -> None:
        key = (tick, node, evidence_type)
        if key in seen:
            return
        seen.add(key)
        timeline.append(
            {
                "tick": tick,
                "node": node,
                "node_type": node_type,
                "status": status,
                "evidence_type": evidence_type,
                "related_goal": related_goal,
                "confidence": round(confidence, 3),
                "meaning": generic_meaning(node, node_type, status),
            }
        )

    for rec in sorted(tick_records, key=lambda r: getattr(r, "tick", 0)):
        tick = int(getattr(rec, "tick", 0))
        for ev in getattr(rec, "node_events", []) or []:
            status = str(getattr(ev, "status", ""))
            if status != "SUCCESS":
                continue
            node_name = str(getattr(ev, "node_name", ""))
            node_type = str(getattr(ev, "node_type", "Action"))
            rel = _related_goal(node_name, goals)
            if node_type == "Action":
                conf = 0.85 if rel else 0.7
                append_entry(
                    tick,
                    node_name,
                    node_type,
                    status,
                    "action_success",
                    rel,
                    conf,
                )
            elif node_type == "Condition":
                if node_name not in first_goal_true:
                    first_goal_true[node_name] = tick
                    conf = 0.9 if rel else 0.65
                    append_entry(
                        tick,
                        node_name,
                        node_type,
                        status,
                        "condition_success",
                        rel,
                        conf,
                    )

        for delta in getattr(rec, "blackboard_updates", []) or []:
            k = str(getattr(delta, "key", ""))
            if not k or not _truthy(getattr(delta, "new_value", None)):
                continue
            rel = _related_goal(k, goals)
            if rel and k not in first_goal_true:
                first_goal_true[k] = tick
                append_entry(
                    tick,
                    k,
                    "Blackboard",
                    "SUCCESS",
                    "blackboard_update",
                    rel,
                    0.88,
                )

    last = _final_tick_record(tick_records)
    if last and goals:
        ft = int(getattr(last, "tick", 0))
        for g in sorted(goals):
            bb = getattr(last, "blackboard_state", None) or {}
            if _truthy(bb.get(g)) or g in {
                str(getattr(ev, "node_name", ""))
                for ev in getattr(last, "node_events", []) or []
                if getattr(ev, "status", "") == "SUCCESS"
                and getattr(ev, "node_type", "") == "Condition"
            }:
                append_entry(
                    ft,
                    g,
                    "Condition",
                    "SUCCESS",
                    "final_goal_confirmation",
                    g,
                    0.92,
                )

    timeline.sort(key=lambda e: (e["tick"], e["node"]))
    return timeline


def build_evidence_summary(
    tick_records: List[Any],
    goal_candidates: List[Dict[str, Any]],
    achievement_timeline: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Aggregate terminal and achievement evidence for reports."""
    last = _final_tick_record(tick_records)
    final_bb = dict(getattr(last, "blackboard_state", None) or {}) if last else {}
    skip = {"__decision_signature__"}
    final_bb = {k: v for k, v in final_bb.items() if k not in skip}

    successful_actions = [
        e for e in achievement_timeline if e.get("evidence_type") == "action_success"
    ]
    unresolved_failures: List[Dict[str, Any]] = []
    goals = _goal_key_set(goal_candidates)

    if last:
        for ev in getattr(last, "node_events", []) or []:
            if getattr(ev, "status", "") != "FAILURE":
                continue
            name = str(getattr(ev, "node_name", ""))
            rel = classify_event_relevance(
                {
                    "node_name": name,
                    "node_type": getattr(ev, "node_type", ""),
                    "status": "FAILURE",
                    "tick": getattr(last, "tick", None),
                },
                goal_candidates,
                tick_records,
                {},
            )
            if rel in ("failed_condition",):
                unresolved_failures.append(
                    {"node": name, "tick": getattr(last, "tick", None), "relevance": rel}
                )

    first_achievement_tick = (
        min(e["tick"] for e in achievement_timeline) if achievement_timeline else None
    )
    high_conf_goals = [g for g in goal_candidates if g.get("confidence", 0) >= 0.7]

    return {
        "final_blackboard_keys_true": sorted(k for k, v in final_bb.items() if _truthy(v)),
        "final_tick": getattr(last, "tick", None) if last else None,
        "first_achievement_tick": first_achievement_tick,
        "successful_action_count": len(successful_actions),
        "achievement_entry_count": len(achievement_timeline),
        "inferred_goal_count": len(goal_candidates),
        "high_confidence_goal_count": len(high_conf_goals),
        "unresolved_failed_conditions": unresolved_failures,
        "goal_inference_low_confidence": len(high_conf_goals) == 0 and len(goal_candidates) > 0,
    }


def count_relevance_labels(
    tick_records: List[Any],
    goal_candidates: List[Dict[str, Any]],
    structure_map: Dict[str, Any],
) -> Dict[str, int]:
    counts: Dict[str, int] = defaultdict(int)
    for rec in tick_records:
        tick = getattr(rec, "tick", None)
        for ev in getattr(rec, "node_events", []) or []:
            label = classify_event_relevance(
                {
                    "tick": tick,
                    "node_name": getattr(ev, "node_name", ""),
                    "node_type": getattr(ev, "node_type", ""),
                    "status": getattr(ev, "status", ""),
                },
                goal_candidates,
                tick_records,
                structure_map,
            )
            counts[label] += 1
    return dict(counts)


class GenericBTSemantics:
    """Extract mission semantics from generic BT execution records."""

    def infer_goal_candidates(
        self,
        tick_records: List[Any],
        structure_map: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        return infer_goal_candidates(tick_records, structure_map, metadata)

    def build_achievement_timeline(
        self,
        tick_records: List[Any],
        structure_map: Dict[str, Any],
        goal_candidates: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        if goal_candidates is None:
            goal_candidates = self.infer_goal_candidates(
                tick_records, structure_map, {}
            )
        return build_achievement_timeline(tick_records, structure_map, goal_candidates)

    def classify_event_relevance(
        self,
        event: Dict[str, Any],
        goal_candidates: List[Dict[str, Any]],
        tick_records: List[Any],
        structure_map: Dict[str, Any],
    ) -> str:
        return classify_event_relevance(
            event, goal_candidates, tick_records, structure_map
        )

    def build_full_semantics(
        self,
        tick_records: List[Any],
        structure_map: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
        *,
        btrace_mission_outcome: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Complete generic semantics bundle for overlays and LLM context."""
        from btrace.integrations.generic_outcome import infer_runtime_outcome_without_goal

        metadata = metadata or {}
        goals = self.infer_goal_candidates(tick_records, structure_map, metadata)
        timeline = self.build_achievement_timeline(
            tick_records, structure_map, goals
        )
        relevance = count_relevance_labels(tick_records, goals, structure_map)
        evidence = build_evidence_summary(tick_records, goals, timeline)
        inferred_outcome = infer_runtime_outcome_without_goal(
            tick_records,
            structure_map,
            metadata,
            goal_candidates=goals,
            achievement_timeline=timeline,
            btrace_mission_outcome=btrace_mission_outcome,
        )
        return {
            "inferred_goal_candidates": goals,
            "achievement_timeline": timeline,
            "event_relevance_counts": relevance,
            "evidence_summary": evidence,
            "inferred_outcome": inferred_outcome,
            "semantics_source": "generic_bt_records",
            "inference_mode": "goal_free",
        }
