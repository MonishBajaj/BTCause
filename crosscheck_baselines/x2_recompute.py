#!/usr/bin/env python3
"""X2: recompute M0 and B1 from stored traces; independent raw-trace M0."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("PYTHONHASHSEED", "0")
os.environ.setdefault("BTRACE_D1B_TICK_NODE_LOCATORS", "1")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib as L  # noqa: E402

# frozen runner reads these at import
os.environ["HP_ROOT"] = str(L.HERE / "x2_scratch")
os.environ["HP_SCEN"] = str(L.HO_SCEN)
os.environ["HP_BTC"] = str(L.DIAG18_RAW)
(L.HERE / "x2_scratch").mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(L.HP / "scripts"))
import frozen_run_baselines as FB  # noqa: E402
import corpus  # noqa: E402
import armv13  # noqa: E402
from btlib import read_json  # noqa: E402


def m0_from_raw_trace(tick_capture: dict) -> dict:
    """Last node whose status is FAILURE on the failing tick.

    Failing tick = last tick in the stored capture. If that tick has no FAILURE
    event, walk earlier ticks from the end. Does not call the baseline runner.
    """
    records = list(tick_capture.get("tick_records") or [])
    if not records:
        return {
            "name": None,
            "tick": None,
            "abstain": True,
            "reason": "no tick_records",
        }
    failing = records[-1]
    failing_tick = failing.get("tick")
    events = list(failing.get("node_events") or [])
    failures = [e for e in events if str(e.get("status") or "").upper() == "FAILURE"]
    scanned = "last_tick"
    if not failures:
        for rec in reversed(records[:-1]):
            ev = list(rec.get("node_events") or [])
            f = [e for e in ev if str(e.get("status") or "").upper() == "FAILURE"]
            if f:
                failing, failing_tick, failures = rec, rec.get("tick"), f
                scanned = "earlier_tick_with_FAILURE"
                break
    if not failures:
        return {
            "name": None,
            "tick": failing_tick,
            "abstain": True,
            "reason": "no FAILURE event on any tick",
            "scan": scanned,
        }
    node = failures[-1]
    return {
        "name": node.get("node_name"),
        "tick": failing_tick,
        "node_id": node.get("node_id"),
        "abstain": False,
        "scan": scanned,
        "n_failure_events_on_tick": len(failures),
    }


def run_one(sid: str, scen_root: Path, run) -> dict:
    payload = read_json(scen_root / sid / "scenario.json")
    oracle = read_json(scen_root / sid / "oracle.json")
    tree, world = payload["behavior_tree"], payload["initial_world_state"]
    rt = payload.get("runtime_faults") or {}
    res = run(
        tree,
        world,
        loop_max=int(payload["loop_max"]),
        block_actions=rt.get("block_actions"),
        null_effect_actions=rt.get("null_effect_actions"),
        remove_predicates=rt.get("remove_predicates"),
        persistent_removals=rt.get("persistent_removals"),
        predicate_removal_fidelity=payload.get("predicate_removal_fidelity", "corrected"),
    )
    index = FB.name_to_node_ids(tree)
    m0 = FB.run_m0(res, oracle, sid, index)
    b1 = FB.run_b1(sid, oracle, res, index)
    fn = res.final_node if isinstance(res.final_node, dict) else {}
    return {
        "mission_outcome": res.result,
        "tick_count": res.tick_count,
        "runner_final_node": fn.get("name") if fn else None,
        "M0": m0,
        "B1": b1,
    }


def claims_equal(a, b) -> bool:
    return (a or None) == (b or None)


def main() -> int:
    ho_ck = L.read_json(L.HERE / "CHECKSUM.json")["heldout120"]
    if not ho_ck["combined_match"]:
        print("STOP: checksum")
        return 2

    armv13.arm()
    run = corpus.make_runner()
    ho_ids = L.ho_ids()
    ctl_ids = L.ctl_ids()
    rows = []
    diffs = {"M0_code_vs_stored": [], "B1_code_vs_stored": [], "M0_raw_vs_code": [], "M0_raw_vs_stored": []}

    # HO-120: BTC already pointed at ho18
    for n, sid in enumerate(ho_ids, 1):
        stored = L.stored_methods(sid)
        sm0 = stored["methods"]["M0"]
        sb1 = stored["methods"]["B1"]
        got = run_one(sid, L.HO_SCEN, run)
        raw = m0_from_raw_trace(L.stored_tick_capture(sid))
        m0_claim = got["M0"].get("primary_root_cause_v2_display")
        b1_claim = got["B1"].get("primary_root_cause_v2_display")
        stored_m0 = sm0.get("primary_root_cause_v2_display")
        stored_b1 = sb1.get("primary_root_cause_v2_display")
        row = {
            "scenario": sid,
            "set": "HO-120",
            "family": L.family_of(sid),
            "mission_outcome": got["mission_outcome"],
            "stored_mission": stored.get("mission_outcome_on_faulted_tree"),
            "stored_M0": stored_m0,
            "recomputed_M0": m0_claim,
            "rawtrace_M0": raw.get("name"),
            "rawtrace_tick": raw.get("tick"),
            "runner_final_node": got["runner_final_node"],
            "stored_B1": stored_b1,
            "recomputed_B1": b1_claim,
            "stored_M0_strict": sm0["scoring"]["strict"]["bucket"],
            "recomputed_M0_strict": got["M0"]["scoring"]["strict"]["bucket"],
            "stored_B1_strict": sb1["scoring"]["strict"]["bucket"],
            "recomputed_B1_strict": got["B1"]["scoring"]["strict"]["bucket"],
            "M0_code_vs_stored": not claims_equal(m0_claim, stored_m0)
            or got["M0"]["scoring"]["strict"]["bucket"] != sm0["scoring"]["strict"]["bucket"],
            "B1_code_vs_stored": not claims_equal(b1_claim, stored_b1)
            or got["B1"]["scoring"]["strict"]["bucket"] != sb1["scoring"]["strict"]["bucket"],
            "M0_raw_vs_code": (raw.get("name") or None) != (got["runner_final_node"] or None),
            "M0_raw_vs_stored": (raw.get("name") or None) != (
                (stored.get("failed_node") or {}).get("name") if isinstance(stored.get("failed_node"), dict) else stored_m0
            ),
            "raw_abstain": raw.get("abstain"),
            "raw_reason": raw.get("reason"),
        }
        # stored failed_node name
        sfn = stored.get("failed_node") or {}
        row["stored_failed_node"] = sfn.get("name") if isinstance(sfn, dict) else None
        row["M0_raw_vs_stored"] = (raw.get("name") or None) != (row["stored_failed_node"] or None)
        rows.append(row)
        if row["M0_code_vs_stored"]:
            diffs["M0_code_vs_stored"].append(sid)
        if row["B1_code_vs_stored"]:
            diffs["B1_code_vs_stored"].append(sid)
        if row["M0_raw_vs_code"]:
            diffs["M0_raw_vs_code"].append(
                {
                    "scenario": sid,
                    "raw": raw.get("name"),
                    "code": got["runner_final_node"],
                    "tick": raw.get("tick"),
                }
            )
        if row["M0_raw_vs_stored"]:
            diffs["M0_raw_vs_stored"].append(
                {
                    "scenario": sid,
                    "raw": raw.get("name"),
                    "stored": row["stored_failed_node"],
                }
            )
        if n % 20 == 0:
            print(f"  HO {n}/{len(ho_ids)}", flush=True)

    # controls: retarget SCEN and BTC
    FB.SCEN = L.CTL_SCEN
    FB.BTC = L.CTL_BTC_RAW
    for sid in ctl_ids:
        got = run_one(sid, L.CTL_SCEN, run)
        raw = m0_from_raw_trace(L.stored_tick_capture(sid))
        m0_claim = got["M0"].get("primary_root_cause_v2_display")
        b1_claim = got["B1"].get("primary_root_cause_v2_display")
        row = {
            "scenario": sid,
            "set": "controls",
            "family": None,
            "mission_outcome": got["mission_outcome"],
            "stored_mission": None,
            "stored_M0": None,
            "recomputed_M0": m0_claim,
            "rawtrace_M0": raw.get("name"),
            "rawtrace_tick": raw.get("tick"),
            "runner_final_node": got["runner_final_node"],
            "stored_B1": None,
            "recomputed_B1": b1_claim,
            "stored_M0_strict": None,
            "recomputed_M0_strict": got["M0"]["scoring"]["strict"]["bucket"],
            "stored_B1_strict": None,
            "recomputed_B1_strict": got["B1"]["scoring"]["strict"]["bucket"],
            "M0_code_vs_stored": False,
            "B1_code_vs_stored": False,
            "M0_raw_vs_code": (raw.get("name") or None) != (got["runner_final_node"] or None),
            "M0_raw_vs_stored": False,
            "raw_abstain": raw.get("abstain"),
            "raw_reason": raw.get("reason"),
            "M0_abstain": got["M0"].get("abstain"),
            "B1_abstain": got["B1"].get("abstain"),
            "control_M0_output": m0_claim if not got["M0"].get("abstain") else "UNKNOWN/abstain",
            "control_B1_output": b1_claim if not got["B1"].get("abstain") else "UNKNOWN/abstain",
        }
        rows.append(row)
        if row["M0_raw_vs_code"]:
            diffs["M0_raw_vs_code"].append(
                {
                    "scenario": sid,
                    "raw": raw.get("name"),
                    "code": got["runner_final_node"],
                    "tick": raw.get("tick"),
                }
            )

    L.write_csv(L.HERE / "x2_per_scenario.csv", rows)
    L.write_json(L.HERE / "x2_disagreements.json", diffs)

    ctl_rows = [r for r in rows if r["set"] == "controls"]
    lines = [
        "# X2 recompute M0 and B1",
        "",
        "M0/B1 recomputed with `heldout_paper/scripts/frozen_run_baselines.py` unchanged",
        "(symbolic runner on stored `scenario.json`; B1 reads stored step9 gaps).",
        "Independent M0: last `FAILURE` node on the last tick of stored `step1_tick_capture.json`.",
        "",
        "## HO-120 vs stored",
        "",
        f"- M0 code vs stored: **{len(diffs['M0_code_vs_stored'])}** disagreements {diffs['M0_code_vs_stored'][:20]}",
        f"- B1 code vs stored: **{len(diffs['B1_code_vs_stored'])}** disagreements {diffs['B1_code_vs_stored'][:20]}",
        f"- M0 raw-trace vs runner final_node: **{len(diffs['M0_raw_vs_code'])}** disagreements",
        f"- M0 raw-trace vs stored failed_node: **{len(diffs['M0_raw_vs_stored'])}** disagreements",
        "",
    ]
    if diffs["M0_raw_vs_code"]:
        lines.append("Raw vs code (first 15):")
        for d in diffs["M0_raw_vs_code"][:15]:
            lines.append(f"- {d['scenario']}: raw=`{d['raw']}` code=`{d['code']}` tick={d.get('tick')}")
        lines.append("")
    lines += [
        "## 18 controls (successful missions)",
        "",
        "Each method's output on a successful run:",
        "",
        "| id | mission | M0 | B1 | raw-trace M0 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in ctl_rows:
        lines.append(
            f"| {r['scenario']} | {r['mission_outcome']} | {r.get('control_M0_output')} | "
            f"{r.get('control_B1_output')} | {r.get('rawtrace_M0')} |"
        )
    L.write_text(L.HERE / "X2_RECOMPUTE.md", "\n".join(lines) + "\n")
    print("M0 diffs", len(diffs["M0_code_vs_stored"]), "B1 diffs", len(diffs["B1_code_vs_stored"]))
    print("raw vs code", len(diffs["M0_raw_vs_code"]))
    print("wrote X2_RECOMPUTE.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
