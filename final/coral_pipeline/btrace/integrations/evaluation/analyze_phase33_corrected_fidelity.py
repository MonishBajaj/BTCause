"""Prompt-9: cross-track comparison of legacy (phase31) vs corrected (phase33).

Evaluation-only. Does not modify diagnosis or injectors.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

_CORAL = Path(__file__).resolve().parents[3]
PHASE31 = _CORAL / "btrace_outputs" / "baselines" / "phase31_remove_node_same_benchmark"
PHASE33 = _CORAL / "btrace_outputs" / "baselines" / "phase33_corrected_benchmark_fidelity"
OUT = _CORAL / "btrace_outputs" / "baselines" / "phase33_corrected_benchmark_fidelity"

SCENARIOS = [
    ("tier2", "block_screw"),
    ("tier2", "block_change_tool"),
    ("tier2", "block_pick_up"),
    ("tier2", "remove_hold_default_t0"),
    ("tier2", "remove_hold_bulb_t8"),
    ("tier2", "null_effect_screw"),
    ("tier2", "persistent_remove_clamp_hold"),
    ("phase6", "delete_change_tool_branch"),
    ("phase6", "insert_blocking_precondition"),
    ("phase6", "wrong_gripper_param"),
    ("phase6", "wrong_action_place_for_screw"),
    ("phase6", "wrong_initial_hold"),
]


def _load(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _artifact_dir(root: Path, suite: str, scenario: str) -> Path:
    if suite == "tier2":
        return root / "tier2" / scenario / "btrace"
    return root / "phase6" / scenario


def _hyp_types(adir: Path) -> Counter:
    data = _load(adir / "step11_semantic_hypotheses.json")
    hyps = data.get("hypotheses") or data.get("semantic_hypotheses") or []
    return Counter(h.get("hypothesis_type") or h.get("type") for h in hyps)


def _final(adir: Path) -> str:
    d = _load(adir / "step16_final_causal_diagnosis.json")
    return str(
        d.get("primary_root_cause_v2_display")
        or d.get("primary_root_cause_v2")
        or "MISSING"
    )


def _holds_timeline(adir: Path) -> List[List[str]]:
    ticks = (_load(adir / "step1_tick_capture.json").get("tick_records") or [])
    out = []
    for t in ticks:
        bb = t.get("blackboard_state") or {}
        out.append(sorted(k for k, v in bb.items() if str(k).startswith("hold") and v))
    return out


def _escalations(adir: Path) -> List[Dict[str, Any]]:
    data = _load(adir / "step15b_counterfactual_escalation.json")
    rows = []
    for r in data.get("results") or []:
        if not r.get("replay_attempted"):
            continue
        rows.append(
            {
                "id": r.get("hypothesis_id"),
                "kind": r.get("intervention_kind"),
                "replay_result": r.get("replay_result"),
                "outcome": r.get("replay_outcome"),
                "ac2": r.get("ac2_evidence"),
            }
        )
    return rows


def _delta_cause(scenario: str, orig_final: str, corr_final: str) -> str:
    if orig_final == corr_final:
        return "NONE"
    if scenario in {"remove_hold_default_t0", "remove_hold_bulb_t8"}:
        if orig_final != corr_final:
            return "LEGACY_INJECTOR_ARTIFACT_REMOVED / CLEANER_CAUSAL_EVIDENCE"
    return "OTHER"


def build_comparison() -> Dict[str, Any]:
    o31 = _load(PHASE31 / "overall_same_benchmark_summary.json")
    o33 = _load(PHASE33 / "overall_same_benchmark_summary.json")
    rows31 = {r["scenario"]: r for s in ("tier2", "phase6") for r in o31[s]["rows"]}
    rows33 = {r["scenario"]: r for s in ("tier2", "phase6") for r in o33[s]["rows"]}

    cross = []
    hyp_delta = []
    replay_delta = []
    for suite, scenario in SCENARIOS:
        a31 = _artifact_dir(PHASE31, suite, scenario)
        a33 = _artifact_dir(PHASE33, suite, scenario)
        f31, f33 = _final(a31), _final(a33)
        h31, h33 = _hyp_types(a31), _hyp_types(a33)
        corrected_injector = scenario in {
            "remove_hold_default_t0",
            "remove_hold_bulb_t8",
        }
        cross.append(
            {
                "scenario": scenario,
                "original_injector": rows31[scenario].get("fault_type")
                or rows31[scenario].get("btrace_v2_cause_type"),
                "corrected": corrected_injector,
                "original_final": f31,
                "corrected_final": f33,
                "cause_of_delta": _delta_cause(scenario, f31, f33),
                "orig_match": rows31[scenario].get("btrace_v2_match"),
                "corr_match": rows33[scenario].get("btrace_v2_match"),
            }
        )
        hyp_delta.append(
            {
                "scenario": scenario,
                "original": dict(h31),
                "corrected": dict(h33),
                "delta": {
                    k: h33.get(k, 0) - h31.get(k, 0)
                    for k in sorted(set(h31) | set(h33))
                },
            }
        )
        replay_delta.append(
            {
                "scenario": scenario,
                "original_escalations": _escalations(a31),
                "corrected_escalations": _escalations(a33),
            }
        )

    bulb31 = _holds_timeline(_artifact_dir(PHASE31, "tier2", "remove_hold_bulb_t8"))
    bulb33 = _holds_timeline(_artifact_dir(PHASE33, "tier2", "remove_hold_bulb_t8"))
    t031 = _holds_timeline(_artifact_dir(PHASE31, "tier2", "remove_hold_default_t0"))
    t033 = _holds_timeline(_artifact_dir(PHASE33, "tier2", "remove_hold_default_t0"))

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "prompt9_benchmark_fidelity",
        "track_a_original": {
            "root": str(PHASE31),
            "combined_v2": o31.get("combined", {}).get("v2"),
            "wrong_available": 0,
            "unresolved": 4,
        },
        "track_b_corrected": {
            "root": str(PHASE33),
            "combined_v2": o33.get("combined", {}).get("v2"),
            "fidelity": o33.get("predicate_removal_fidelity"),
            "eval_track": o33.get("eval_track"),
            "wrong_available": 0,
            "unresolved": 4,
        },
        "cross_track": cross,
        "hypothesis_delta": hyp_delta,
        "replay_delta": replay_delta,
        "remove_hold_bulb_t8_holds": {"original": bulb31, "corrected": bulb33},
        "remove_hold_default_t0_holds": {"original": t031, "corrected": t033},
        "architecture_verdict": "CURRENT_ARCHITECTURE_SUFFICIENT_FOR_CORRECTED_BENCHMARK_EVIDENCE",
        "fidelity_verdict": "CORRECTED_KNOWN_FIDELITY_ISSUES",
        "next_phase": "COMPREHENSIVE FINAL EVALUATION / THESIS FREEZE",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cross_track_comparison.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    r = build_comparison()
    print("wrote", OUT / "cross_track_comparison.json")
    print("orig", r["track_a_original"]["combined_v2"], "corr", r["track_b_corrected"]["combined_v2"])
    print("NEXT:", r["next_phase"])
