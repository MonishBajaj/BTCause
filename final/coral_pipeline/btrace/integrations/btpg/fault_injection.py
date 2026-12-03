"""
Phase 4B — controlled symbolic fault injection for BTPG ``execute_bt`` (BTRACE-agnostic).

Faults mutate the live symbolic condition ``state`` (same object as ``cur_cond_set``)
via :meth:`btpg.algos.bt_planning.bt_planner_interface.BTPlannerInterface.execute_bt`
``symbolic_state_fault_hook``, which runs **after** ``state_transition`` and **before**
``on_after_state_transition`` on the symbolic execute hook.

Configs are JSON objects loaded from ``BTPG_BTRACE_FAULT_CONFIG`` (see test_examples/fault_configs/).

Phase 4B.1: :func:`make_symbolic_state_fault_hook` returns a mutable **application report**
(dict) updated during execution; call :func:`finalize_fault_application_report` after
``execute_bt`` completes to classify ``no_op_action_not_seen`` / ``no_op_tick_not_reached``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

FaultHook = Callable[..., Optional[str]]
FaultHookPackage = Tuple[FaultHook, Dict[str, Any]]


def new_fault_application_report() -> Dict[str, Any]:
    """Mutable report updated by the fault hook and :func:`finalize_fault_application_report`."""
    return {
        "fault_applied": False,
        "fault_application_tick": None,
        "fault_effect": "pending",
        "fault_message": "",
        "_last_transition_index": -1,
        "_remove_tick_reached": False,
        "_block_action_seen": False,
    }


def load_fault_config(path: str | Path) -> Optional[Dict[str, Any]]:
    """Load and minimally validate a fault JSON. Returns ``None`` on missing/invalid file."""
    p = Path(path)
    if not p.is_file():
        return None
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    ft = raw.get("fault_type")
    if ft not in ("remove_predicate", "block_action"):
        return None
    if ft == "remove_predicate":
        if "tick" not in raw or "predicate" not in raw:
            return None
    elif ft == "block_action":
        if "action" not in raw:
            return None
    return raw


def _norm_obj(obj: object) -> str:
    return str(obj).strip() if obj is not None else ""


def _norm_action_key(s: str) -> str:
    return "".join(s.split()).lower()


def finalize_fault_application_report(
    config: Dict[str, Any], report: Dict[str, Any]
) -> None:
    """
    Post-``execute_bt`` classification for cases the hook cannot resolve alone.

    Mutates ``report`` in place (removes internal ``_`` keys when building export rows).
    """
    ft = config.get("fault_type")
    if report.get("fault_applied"):
        return
    if ft == "block_action":
        if not report.get("_block_action_seen"):
            report["fault_effect"] = "no_op_action_not_seen"
            report["fault_message"] = (
                f"Configured action {config.get('action')!r} never matched a "
                "transition object during symbolic execution."
            )
        return
    if ft == "remove_predicate":
        tick = int(config["tick"])
        if not report.get("_remove_tick_reached"):
            report["fault_effect"] = "no_op_tick_not_reached"
            report["fault_message"] = (
                f"Transition index {tick} was never reached "
                f"(last transition index: {report.get('_last_transition_index', -1)})."
            )
        return


def _strip_internal_report_keys(report: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in report.items() if not k.startswith("_")}


def fault_application_public_dict(
    report: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Public fields only (for metadata / UI)."""
    if not report:
        return {}
    return _strip_internal_report_keys(report)


def make_symbolic_state_fault_hook(
    config: Dict[str, Any],
) -> Optional[FaultHookPackage]:
    """
    Build ``(hook, application_report)``.

    The hook has signature
    ``fn(state, *, transition_index, obj, state_before) -> Optional[str]``.
    Return ``\"abort_failure\"`` to end ``execute_bt`` with failure (``block_action``).
    """
    report = new_fault_application_report()
    ft = config.get("fault_type")
    if ft == "remove_predicate":
        tick = int(config["tick"])
        pred = str(config["predicate"]).strip()

        def _hook(
            state: set,
            *,
            transition_index: int,
            obj: object,
            state_before: frozenset,
        ) -> Optional[str]:
            report["_last_transition_index"] = max(
                report["_last_transition_index"], transition_index
            )
            if transition_index != tick:
                return None
            report["_remove_tick_reached"] = True
            for candidate in (pred, pred.replace(" ", "")):
                if candidate in state:
                    state.discard(candidate)
                    report["fault_applied"] = True
                    report["fault_application_tick"] = transition_index
                    report["fault_effect"] = "remove_predicate_applied"
                    report["fault_message"] = (
                        f"Removed predicate {candidate!r} at transition {transition_index}."
                    )
                    return None
            report["fault_applied"] = False
            report["fault_application_tick"] = transition_index
            report["fault_effect"] = "no_op_missing_predicate"
            report["fault_message"] = (
                f"Predicate {pred!r} not present in symbolic state after transition "
                f"{transition_index}; remove_predicate had no effect."
            )
            return None

        return _hook, report

    if ft == "block_action":
        target = _norm_action_key(str(config["action"]).strip())

        def _hook2(
            state: set,
            *,
            transition_index: int,
            obj: object,
            state_before: frozenset,
        ) -> Optional[str]:
            report["_last_transition_index"] = max(
                report["_last_transition_index"], transition_index
            )
            if _norm_action_key(_norm_obj(obj)) != target:
                return None
            report["_block_action_seen"] = True
            state.clear()
            state.update(state_before)
            report["fault_applied"] = True
            report["fault_application_tick"] = transition_index
            report["fault_effect"] = "blocked_action_abort"
            report["fault_message"] = (
                f"Blocked action {config.get('action')!r} at transition {transition_index}; "
                "state reverted and symbolic run aborted as failure."
            )
            return "abort_failure"

        return _hook2, report

    return None


def summarize_injected_fault(config: Dict[str, Any]) -> Dict[str, Any]:
    """Compact dict for matrix ``injected_fault`` column."""
    keys = ("fault_type", "tick", "predicate", "action", "delay_ticks", "scenario_name")
    return {k: config[k] for k in keys if k in config}


def build_fault_experiment_row(
    *,
    fault_config: Dict[str, Any],
    tick_records: list,
    structure_map: Any,
    btrace_result: Any,
    baseline_scenario_name: str = "vh_symbolic_default",
    fault_application_report: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    One matrix row: reuse Phase 4A baseline row fields plus fault-specific columns.
    """
    from btrace.integrations.evaluation.baseline_matrix import build_baseline_row

    scenario = str(
        fault_config.get("scenario_name") or baseline_scenario_name
    )
    fault_type = str(fault_config.get("fault_type", "unknown"))
    expected = fault_config.get("expected_root_cause")
    if expected is not None:
        expected = str(expected).strip()

    meta = {"fault_config": summarize_injected_fault(fault_config)}
    if fault_application_report:
        meta["fault_application"] = _strip_internal_report_keys(fault_application_report)

    row = build_baseline_row(
        scenario_name=scenario,
        fault_type=fault_type,
        tick_records=tick_records,
        structure_map=structure_map,
        btrace_result=btrace_result,
        expected_root_cause=expected,
        metadata=meta,
    )
    expl = getattr(btrace_result, "explanation", None)
    rc = getattr(expl, "root_cause", None) if expl is not None else None
    actual_name = None
    if isinstance(rc, dict):
        actual_name = rc.get("node_name")
    row["injected_fault"] = summarize_injected_fault(fault_config)
    row["actual_root_cause"] = actual_name
    row["fault_config_path"] = fault_config.get("_source_path")

    rep = fault_application_report or new_fault_application_report()
    pub = _strip_internal_report_keys(rep)
    row["fault_applied"] = pub.get("fault_applied", False)
    row["fault_application_tick"] = pub.get("fault_application_tick")
    row["fault_effect"] = pub.get("fault_effect", "pending")
    row["fault_message"] = pub.get("fault_message", "")
    if not row["fault_applied"]:
        row["fault_effectiveness_warning"] = (
            "Fault was configured but did not affect execution."
        )
    else:
        row["fault_effectiveness_warning"] = None
    return row
