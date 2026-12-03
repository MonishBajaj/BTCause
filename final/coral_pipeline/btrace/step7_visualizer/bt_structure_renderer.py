from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


def _normalize_for_structure(replay_data: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure causal_annotations and display fields exist with safe fallbacks."""
    data: Dict[str, Any] = json.loads(json.dumps(replay_data, default=str))
    ca = data.get("causal_annotations")
    if not isinstance(ca, dict):
        ca = {}
    chain = ca.get("causal_chain")
    if not chain:
        chain = data.get("causal_chain") or []
    root_tick = ca.get("root_cause_tick")
    if root_tick is None:
        root_tick = data.get("root_cause_tick")
    top_changepoints = data.get("changepoints")
    if not isinstance(top_changepoints, list):
        top_changepoints = []
    data["causal_annotations"] = {
        "causal_chain": chain,
        "root_cause_tick": root_tick,
        **{k: v for k, v in ca.items() if k not in ("causal_chain", "root_cause_tick")},
    }
    ca_merged = data["causal_annotations"]
    if not ca_merged.get("changepoints"):
        ca_merged["changepoints"] = list(top_changepoints)
    # Mission outcome / MERIT breakdown (optional in payload)
    if "mission_outcome" not in data:
        expl = data.get("explanation")
        if isinstance(expl, dict) and expl.get("mission_outcome") is not None:
            data["mission_outcome"] = expl["mission_outcome"]
        else:
            data["mission_outcome"] = "—"
    if "merit_breakdown" not in data:
        merit = data.get("merit")
        comp = data.get("merit_composite")
        ta = None
        cc = None
        if isinstance(merit, dict):
            comp = merit.get("composite", comp)
            ta = merit.get("temporal_accuracy")
            cc = merit.get("causal_consistency")
            details = merit.get("details")
            if isinstance(details, dict):
                if ta is None:
                    ta = details.get("temporal_accuracy")
                if cc is None:
                    cc = details.get("causal_consistency")
        def _f(x):
            if x is None:
                return None
            try:
                return float(x)
            except (TypeError, ValueError):
                return None
        data["merit_breakdown"] = {
            "temporal_accuracy": _f(ta),
            "causal_consistency": _f(cc),
            "composite": _f(comp),
        }
    if "changepoints" not in data:
        data["changepoints"] = []
    return data


class BTStructureRenderer:
    """Renders a static BT hierarchy diagram + causal overlay as self-contained HTML."""

    def render(self, replay_data: dict, output_path: str) -> str:
        template_path = Path(__file__).resolve().parent / "templates" / "bt_structure_template.html"
        template = template_path.read_text(encoding="utf-8")
        normalized = _normalize_for_structure(replay_data)
        payload_json = json.dumps(normalized, ensure_ascii=False)
        payload_json = payload_json.replace("</script>", "<\\/script>")
        if "__REPLAY_DATA_JSON__" not in template:
            raise ValueError("bt_structure_template.html must contain __REPLAY_DATA_JSON__ placeholder")
        html = template.replace("__REPLAY_DATA_JSON__", payload_json)
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")
        return str(out.resolve())
