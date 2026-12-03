#!/usr/bin/env python3
"""TL-B S5 analysis. Reads ONLY the raw JSONL (tlb/raw/), builds MASTER_RESULTS
first, and derives every other table from MASTER_RESULTS (TL-B S5.9).

MASTER_RESULTS has one row per scenario x condition:
  replay: clean | faulted | det | oneshot | la      (a non-deployed arm is a
          not_attempted row)
  loop:   <mode>/<policy>/rep<n> for each repeat, plus <mode>/<policy>/all
          (repeats aggregated) for llm and hybrid
Every cell is filled; a value that does not apply carries "n/a: <reason>".

usage: s5_analysis.py   -> tlb/analysis/*.csv|md|xlsx|png|pdf|tex
"""
from __future__ import annotations

import csv
import json
import statistics as stat
from collections import Counter, defaultdict
from pathlib import Path

from scipy.stats import fisher_exact

from physics_gear.tlb import common as C

RAW = C.OUT / "raw"
AN = C.OUT / "analysis"
MODES = ["det", "llm", "hybrid"]
POLICIES = ["A", "B"]
ARMS = ["det", "oneshot", "la"]
NA = "n/a"


def jl(p):
    p = Path(p)
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.is_file() else []


def fisher(a_s, a_n, b_s, b_n):
    """Two-sided Fisher exact on successes among valid runs."""
    if a_n == 0 or b_n == 0:
        return None
    return float(fisher_exact([[a_s, a_n - a_s], [b_s, b_n - b_s]])[1])


def fmt_p(p):
    return NA + ": no valid runs" if p is None else f"{p:.4g}"


def mode_of(values):
    c = Counter(v for v in values if v not in (None, ""))
    return c.most_common(1)[0][0] if c else None


# ------------------------------------------------------------------ inputs

def load():
    D = {"scen": [r for r in jl(RAW / "meta" / "scenarios.jsonl")],
         "arms": {(r["scenario"], r["arm"]): r for r in jl(RAW / "meta" / "arms.jsonl")},
         "clean": jl(RAW / "clean" / "rollouts.jsonl"),
         "faulted": jl(RAW / "faulted" / "rollouts.jsonl"),
         "repaired": jl(RAW / "repaired" / "rollouts.jsonl"),
         "loops": jl(RAW / "loop" / "loops.jsonl"),
         "rounds": jl(RAW / "loop" / "rounds.jsonl"),
         "final": jl(RAW / "loop" / "final_eval.jsonl")}
    return D


def runs_stats(runs, n_keys):
    ok = [r for r in runs if r.get("status", "ok") == "ok"]
    valid = [r for r in ok if r.get("valid")]
    succ = sum(1 for r in valid if r.get("success"))
    comp = [r["completion"] for r in ok if r.get("completion") is not None]
    fails = [r for r in ok if not r.get("success")]
    fc = Counter(r.get("failure_class") for r in fails if r.get("failure_class"))
    dp = Counter(r.get("deciding_precondition") for r in fails if r.get("deciding_precondition"))
    fn = Counter((r.get("failing_action") and f"action: {r['failing_action']}") or r.get("tip_name")
                 for r in fails)
    ticks = [r["ticks"] for r in ok if r.get("ticks") is not None]
    sims = [r["sim_seconds"] for r in ok if r.get("sim_seconds") is not None]
    ft = [r["tick_at_failure"] for r in fails if r.get("tick_at_failure") is not None]
    fs = [r["sim_s_at_failure"] for r in fails if r.get("sim_s_at_failure") is not None]
    return {"n_runs": len(runs), "valid_runs": len(valid), "invalid_runs": len(ok) - len(valid),
            "not_simulable_runs": sum(1 for r in runs if r.get("status") == "not_simulable"),
            "successes": succ,
            "success_rate": round(succ / len(valid), 4) if valid else None,
            "completion_mean": round(stat.mean(comp), 4) if comp else None,
            "completion_min": round(min(comp), 4) if comp else None,
            "completion_max": round(max(comp), 4) if comp else None,
            "failure_class_mode": fc.most_common(1)[0][0] if fc else None,
            "failure_classes_all": "; ".join(f"{k}x{v}" for k, v in sorted(fc.items())) or None,
            "deciding_precondition_mode": dp.most_common(1)[0][0] if dp else None,
            "deciding_preconditions_all": " | ".join(f"{k} x{v}" for k, v in sorted(dp.items())) or None,
            "failing_node_mode": fn.most_common(1)[0][0] if fn else None,
            "ticks_mean": round(stat.mean(ticks), 3) if ticks else None,
            "sim_seconds_mean": round(stat.mean(sims), 3) if sims else None,
            "tick_at_failure_mean": round(stat.mean(ft), 3) if ft else None,
            "sim_s_at_failure_mean": round(stat.mean(fs), 3) if fs else None}


def agreement(sym, runs):
    vals = [bool(r.get("success")) for r in runs if r.get("status", "ok") == "ok" and r.get("valid")]
    if sym is None or not vals:
        return None
    same = sum(v == sym for v in vals)
    return "y" if same == len(vals) else ("n" if same == 0 else f"mixed ({same}/{len(vals)})")


# ------------------------------------------------------------------ v1.1 categories

PARSE_GATES = {"A", "B"}
LOOP_CATS = ["success", "declined", "llm_parse_error", "physics_failure", "budget_exhausted"]


def round_category(r):
    """Round-level outcome: success | physics_failure (ran in physics, failed) |
    llm_parse_error (proposal failed gate A or B: not a parseable KIOS tree) |
    not_buildable (gate C) | not_simulable | declined."""
    st = r["status"]
    if st == "ran":
        return "success" if r.get("success") else "physics_failure"
    if st == "not_buildable":
        return "llm_parse_error" if r.get("first_gate_failure") in PARSE_GATES else "not_buildable"
    return st


def loop_category(l, rr):
    """Loop-level, mutually exclusive: success | declined (not_attempted) |
    llm_parse_error (budget exhausted, every round a parse error) | physics_failure
    (budget exhausted, every round ran in physics and failed) | budget_exhausted
    (budget exhausted, mixed causes)."""
    ts = l["terminal_status"]
    if ts == "success":
        return "success"
    if ts == "not_attempted":
        return "declined"
    if ts != "budget_exhausted":
        return ts
    cats = {round_category(r) for r in rr if r["round"] > 0}
    if cats == {"llm_parse_error"}:
        return "llm_parse_error"
    if cats == {"physics_failure"}:
        return "physics_failure"
    return "budget_exhausted"


def divergent_round(policy, rr):
    """First round whose BTCause input differs between policies A and B, or None.
    B (observed): the round sent a tree other than the original faulted tree, or
    evidence other than round 0's. A (by rule): the round (>= 2) follows a round
    that ran in physics, so B would have sent that tree and its evidence."""
    rr = sorted(rr, key=lambda r: r["round"])
    for r in rr:
        if r["round"] < 2:
            continue
        if policy == "B":
            if r.get("input_is_original") is False or (r.get("evidence_round") or 0) > 0:
                return r["round"]
        elif any(x["status"] == "ran" for x in rr if 1 <= x["round"] < r["round"]):
            return r["round"]
    return None


# ------------------------------------------------------------------ MASTER

COLS = ["scenario", "line", "family", "fault_type", "base_tree", "part", "condition", "leg_or_mode",
        "policy", "repeat", "runtime_faults",
        "clean_nodes", "faulted_nodes", "final_nodes", "fault_edit_size", "repair_edit_size",
        "final_identical_to_clean", "final_equivalent_to_clean", "world_modifying",
        "root_cause_diagnosed", "diagnosis_correct", "round1_diagnosis_correct",
        "final_diagnosis_correct", "remedy_summary", "symbolic_outcome", "symbolic_goal",
        "symbolic_failing_node",
        "n_runs", "valid_runs", "invalid_runs", "successes", "success_rate",
        "completion_mean", "completion_min", "completion_max",
        "failure_class_mode", "failure_classes_all", "deciding_precondition_mode",
        "deciding_preconditions_all", "failing_node_mode", "ticks_mean", "sim_seconds_mean",
        "tick_at_failure_mean", "sim_s_at_failure_mean",
        "terminal_status", "rounds_used", "first_success_round", "regression",
        "llm_api_calls", "llm_tokens", "llm_latency_s", "wall_s", "sim_seconds_loop",
        "rounds_not_buildable", "rounds_not_simulable", "llm_fingerprints",
        "repair_class", "difference_from_clean", "failure_category", "rounds_physics_failure", "rounds_parse_error",
        "rounds_declined", "policy_inputs_diverged", "first_divergent_round",
        "clean_successes", "clean_valid", "faulted_successes", "faulted_valid",
        "fisher_p_vs_clean", "fisher_p_vs_faulted", "agrees_with_symbolic",
        "status_note", "link_trees", "link_video", "link_contact_sheet", "link_raw_rows"]


def build_master(D):
    rows = []
    scen = {s["scenario"]: s for s in D["scen"] if s["scenario"]}
    loops_by = defaultdict(list)
    for l in D["loops"]:
        loops_by[(l["scenario"], l["mode"], l["policy"])].append(l)
    rounds_by = defaultdict(list)
    for r in D["rounds"]:
        rounds_by[(r["scenario"], r["mode"], r["policy"], r["repeat"])].append(r)
    final_by = defaultdict(list)
    for r in D["final"]:
        final_by[(r["scenario"], r["mode"], r["policy"], r["repeat"])].append(r)
    for sid, s in scen.items():
        nk = len(s["checklist"])
        clean = [r for r in D["clean"] if sid in r["applies_to"]]
        faulted = [r for r in D["faulted"] if r["scenario"] == sid]
        cst, fst = runs_stats(clean, nk), runs_stats(faulted, nk)
        base = {"scenario": sid, "line": s["line"], "family": s["family"], "fault_type": s["fault_type"],
                "base_tree": s["base_tree"], "runtime_faults": s["runtime_faults"],
                "clean_nodes": s["clean_nodes"], "faulted_nodes": s["faulted_nodes"],
                "fault_edit_size": s["fault_edit_size"],
                "clean_successes": cst["successes"], "clean_valid": cst["valid_runs"],
                "faulted_successes": fst["successes"], "faulted_valid": fst["valid_runs"],
                "link_trees": s["links"]["trees"], "link_contact_sheet": s["links"]["contact_sheet"]}

        def comps(st):
            return {"fisher_p_vs_clean": fmt_p(fisher(st["successes"], st["valid_runs"],
                                                      cst["successes"], cst["valid_runs"])),
                    "fisher_p_vs_faulted": fmt_p(fisher(st["successes"], st["valid_runs"],
                                                        fst["successes"], fst["valid_runs"]))}
        # clean
        rows.append({**base, "part": "replay", "condition": "replay/clean", "leg_or_mode": "clean",
                     "policy": NA + ": replay", "repeat": NA + ": replay",
                     "final_nodes": s["clean_nodes"], "repair_edit_size": NA + ": clean leg",
                     "final_identical_to_clean": "y", "final_equivalent_to_clean": NA + ": clean leg",
                     "world_modifying": "n",
                     "root_cause_diagnosed": NA + ": clean leg", "diagnosis_correct": NA + ": clean leg",
                     "remedy_summary": NA + ": clean leg",
                     "symbolic_outcome": "symbolic clean run reaches the goal", "symbolic_goal": True,
                     "symbolic_failing_node": NA + ": clean leg",
                     **cst, **comps(cst), "agrees_with_symbolic": agreement(True, clean),
                     "repair_class": NA + ": clean leg",
                     "status_note": f"clean leg run once per clean group (rep {s['clean_rep']})",
                     "link_video": f"scenarios/{sid}/media/clean.mp4",
                     "link_raw_rows": f"raw/clean/rollouts.jsonl (applies_to contains {sid})"})
        # faulted
        rows.append({**base, "part": "replay", "condition": "replay/faulted", "leg_or_mode": "faulted",
                     "policy": NA + ": replay", "repeat": NA + ": replay",
                     "final_nodes": s["faulted_nodes"], "repair_edit_size": NA + ": faulted leg",
                     "final_identical_to_clean": "n" if s["fault_edit_size"] else "y",
                     "final_equivalent_to_clean": NA + ": faulted leg", "world_modifying": "n",
                     "root_cause_diagnosed": s["canonical_diagnosis"],
                     "diagnosis_correct": "y" if s["canonical_strict_bucket"] == "CORRECT" else "n",
                     "remedy_summary": NA + ": faulted leg",
                     "symbolic_outcome": f"symbolic faulted run: {s['symbolic_faulted_result']} at "
                                         f"{s['symbolic_faulted_node']}",
                     "symbolic_goal": s["symbolic_faulted_goal"],
                     "symbolic_failing_node": s["symbolic_faulted_node"],
                     **fst, **comps(fst), "agrees_with_symbolic": agreement(s["symbolic_faulted_goal"], faulted),
                     "repair_class": NA + ": faulted leg",
                     "status_note": f"canonical strict bucket {s['canonical_strict_bucket']}",
                     "link_video": f"scenarios/{sid}/media/faulted.mp4",
                     "link_raw_rows": f"raw/faulted/rollouts.jsonl (scenario={sid})"})
        # open-loop arms
        for a in ARMS:
            ar = D["arms"][(sid, a)]
            common = {**base, "part": "replay", "condition": f"replay/{a}", "leg_or_mode": a,
                      "policy": NA + ": replay", "repeat": NA + ": replay"}
            if ar["repaired"] != "y":
                why = "not_attempted: " + (ar.get("not_attempted_reason") or ar["repaired"])
                rows.append({**common, **{c: why for c in COLS if c not in common and c not in base},
                             "status_note": why, "link_raw_rows": why, "link_video": why,
                             "symbolic_goal": why})
                continue
            runs = [r for r in D["repaired"] if r["scenario"] == sid and r["arm"] == a]
            st = runs_stats(runs, nk)
            eq = st["valid_runs"] > 0 and st["successes"] == st["n_runs"] == cst["successes"]
            rows.append({**common, "final_nodes": ar["final_nodes"], "repair_edit_size": ar["repair_edit_size"],
                         "final_identical_to_clean": "y" if ar["tree_equals_clean"] else "n",
                         "final_equivalent_to_clean": ("n/a: identical" if ar["tree_equals_clean"]
                                                       else ("y" if eq else "n")),
                         "world_modifying": "y" if ar["world_modifying"] else "n",
                         "root_cause_diagnosed": ar["diagnosis"],
                         "diagnosis_correct": "y" if ar["strict_bucket"] == "CORRECT" else "n",
                         "remedy_summary": ar["edit_kind"] or "model proposal",
                         "symbolic_outcome": f"{ar['verdict']} (symbolic faulted replay goal="
                                             f"{ar['symbolic_goal']}, V3 addressed={ar['symbolic_v3_addressed']})",
                         "symbolic_goal": ar["symbolic_goal"],
                         "symbolic_failing_node": NA + ": repaired tree",
                         **st, **comps(st), "agrees_with_symbolic": agreement(ar["symbolic_goal"], runs),
                         "repair_class": "identical_to_clean" if ar["tree_equals_clean"] else "new_repair",
                         "difference_from_clean": ar["diff_vs_clean"],
                         "status_note": f"deployed ({ar['verdict']})",
                         "link_video": f"scenarios/{sid}/media/repaired_{a}.mp4",
                         "link_raw_rows": f"raw/repaired/rollouts.jsonl (scenario={sid}, arm={a})"})
        # closed loop
        for m in MODES:
            for p in POLICIES:
                group = sorted(loops_by.get((sid, m, p), []), key=lambda l: l["repeat"])
                if not group:
                    continue
                agg_runs = []
                for l in group:
                    k = (sid, m, p, l["repeat"])
                    fe = final_by.get(k, [])
                    for r in fe:
                        r.setdefault("status", "ok")
                        r["completion"] = (r["completion_done"] / nk) if nk else 1.0
                    agg_runs += fe
                    rr = sorted(rounds_by.get(k, []), key=lambda r: r["round"])
                    ran = [r for r in rr if r["round"] > 0 and r["status"] == "ran"]
                    lastp = ran[-1] if ran else None
                    st = runs_stats(fe, nk)
                    sym_goal = None if lastp is None else bool(lastp.get("symbolic_replay_goal_ok"))
                    no_final = l["final_tree"] is None
                    na_final = NA + f": no final tree ({l['terminal_status']} at round {l.get('declined_round')})"
                    eq = (not no_final) and st["successes"] == st["n_runs"] > 0 and cst["successes"] == cst["valid_runs"]
                    ld = l["dir"]
                    rows.append({**base, "part": "loop", "condition": f"loop/{m}/{p}/rep{l['repeat']}",
                                 "leg_or_mode": m, "policy": p, "repeat": str(l["repeat"]),
                                 "final_nodes": na_final if no_final else l["final_nodes"],
                                 "repair_edit_size": na_final if no_final else l["repair_edit_size"],
                                 "final_identical_to_clean": na_final if no_final else
                                 ("y" if l["final_identical_to_clean"] else "n"),
                                 "final_equivalent_to_clean": na_final if no_final else
                                 ("n/a: identical" if l["final_identical_to_clean"] else ("y" if eq else "n")),
                                 "world_modifying": na_final if no_final else ("y" if l["final_world_modified"] else "n"),
                                 "root_cause_diagnosed": l["final_diagnosis"] or NA + ": no BTCause round",
                                 "diagnosis_correct": NA + ": see round1/final" if l["round1_strict"] else NA + ": no BTCause round",
                                 "round1_diagnosis_correct": ("y" if l["round1_strict"] == "CORRECT" else "n")
                                 if l["round1_strict"] else NA + ": no BTCause round",
                                 "final_diagnosis_correct": ("y" if l["final_strict"] == "CORRECT" else "n")
                                 if l["final_strict"] else NA + ": no BTCause round",
                                 "remedy_summary": (f"{lastp.get('proposal_source')}: {lastp.get('edit_kind') or ''} "
                                                    f"{lastp.get('edit_summary')}") if lastp else NA + ": no proposal ran",
                                 "symbolic_outcome": (f"final proposal symbolic verdict {lastp.get('symbolic_verdict')}"
                                                      if lastp else NA + ": no proposal ran"),
                                 "symbolic_goal": sym_goal if lastp else NA + ": no proposal ran",
                                 "symbolic_failing_node": NA + ": loop",
                                 **(st if not no_final else {k2: na_final for k2 in st}),
                                 **(comps(st) if not no_final else {"fisher_p_vs_clean": na_final,
                                                                    "fisher_p_vs_faulted": na_final}),
                                 "agrees_with_symbolic": agreement(sym_goal, fe) if (lastp and not no_final) else
                                 NA + ": no proposal ran",
                                 "terminal_status": l["terminal_status"], "rounds_used": l["rounds_used"],
                                 "first_success_round": l["first_success_round"] if l["first_success_round"]
                                 else NA + ": no successful round",
                                 "regression": "y" if l["regression"] else "n",
                                 "llm_api_calls": l["llm_api_calls"], "llm_tokens": l["llm_tokens"],
                                 "llm_latency_s": round(l["llm_latency_ms"] / 1000.0, 3),
                                 "wall_s": l["loop_wall_s"], "sim_seconds_loop": round(l["sim_seconds_rounds"], 3),
                                 "rounds_not_buildable": sum(r["status"] == "not_buildable" for r in rr),
                                 "rounds_not_simulable": sum(r["status"] == "not_simulable" for r in rr),
                                 "llm_fingerprints": "; ".join(sorted({f for r in rr for f in json.loads(r.get("system_fingerprint") or "null") or [] if f})) or NA + ": no model call",
                                 "repair_class": NA + ": loop (see final_identical_to_clean)",
                                 "failure_category": loop_category(l, rr),
                                 "rounds_physics_failure": sum(round_category(r) == "physics_failure" for r in rr if r["round"] > 0),
                                 "rounds_parse_error": sum(round_category(r) == "llm_parse_error" for r in rr if r["round"] > 0),
                                 "rounds_declined": sum(round_category(r) == "declined" for r in rr if r["round"] > 0),
                                 "policy_inputs_diverged": "y" if divergent_round(p, rr) else "n",
                                 "first_divergent_round": divergent_round(p, rr) or NA + ": inputs never diverged",
                                 "status_note": f"{l['terminal_status']}; final tree {l['final_tree'] or 'none'}",
                                 "link_video": ld.replace("loop/", "loop_media/", 1) + "/loop.mp4", "link_raw_rows":
                                 f"raw/loop/loops.jsonl+rounds.jsonl+final_eval.jsonl (scenario={sid}, mode={m}, "
                                 f"policy={p}, repeat={l['repeat']}); {ld}/"})
                if m in ("llm", "hybrid"):
                    st = runs_stats(agg_runs, nk)
                    ts = Counter(l["terminal_status"] for l in group)
                    rows.append({**base, "part": "loop", "condition": f"loop/{m}/{p}/all", "leg_or_mode": m,
                                 "policy": p, "repeat": f"all ({len(group)})",
                                 "final_nodes": "; ".join(str(l["final_nodes"]) for l in group),
                                 "repair_edit_size": "; ".join(str(l["repair_edit_size"]) for l in group),
                                 "final_identical_to_clean": f"{sum(bool(l['final_identical_to_clean']) for l in group)}/{len(group)}",
                                 "final_equivalent_to_clean": NA + ": see per-repeat rows",
                                 "world_modifying": f"{sum(bool(l['final_world_modified']) for l in group)}/{len(group)}",
                                 "root_cause_diagnosed": "; ".join(str(l["final_diagnosis"]) for l in group),
                                 "diagnosis_correct": NA + ": see round1/final",
                                 "round1_diagnosis_correct": f"{sum(l['round1_strict'] == 'CORRECT' for l in group)}/{len(group)}",
                                 "final_diagnosis_correct": f"{sum(l['final_strict'] == 'CORRECT' for l in group)}/{len(group)}",
                                 "remedy_summary": NA + ": see per-repeat rows",
                                 "symbolic_outcome": NA + ": see per-repeat rows",
                                 "symbolic_goal": NA + ": see per-repeat rows",
                                 "symbolic_failing_node": NA + ": loop",
                                 **st, **comps(st),
                                 "agrees_with_symbolic": NA + ": see per-repeat rows",
                                 "terminal_status": "; ".join(f"{k} {v}/{len(group)}" for k, v in sorted(ts.items())),
                                 "rounds_used": round(stat.mean(l["rounds_used"] for l in group), 3),
                                 "first_success_round": "; ".join(str(l["first_success_round"]) for l in group),
                                 "regression": f"{sum(bool(l['regression']) for l in group)}/{len(group)}",
                                 "llm_api_calls": sum(l["llm_api_calls"] for l in group),
                                 "llm_tokens": sum(l["llm_tokens"] for l in group),
                                 "llm_latency_s": round(sum(l["llm_latency_ms"] for l in group) / 1000.0, 3),
                                 "wall_s": round(sum(l["loop_wall_s"] for l in group), 2),
                                 "sim_seconds_loop": round(sum(l["sim_seconds_rounds"] for l in group), 3),
                                 "rounds_not_buildable": sum(r["status"] == "not_buildable" for l in group for r in rounds_by.get((sid, m, p, l["repeat"]), [])),
                                 "rounds_not_simulable": sum(r["status"] == "not_simulable" for l in group for r in rounds_by.get((sid, m, p, l["repeat"]), [])),
                                 "llm_fingerprints": "; ".join(sorted({f for l in group for r in rounds_by.get((sid, m, p, l["repeat"]), []) for f in json.loads(r.get("system_fingerprint") or "null") or [] if f})) or NA + ": no model call",
                                 "repair_class": NA + ": loop (see final_identical_to_clean)",
                                 "failure_category": "; ".join(f"{c} {n}/{len(group)}" for c, n in sorted(Counter(
                                     loop_category(l, rounds_by.get((sid, m, p, l["repeat"]), [])) for l in group).items())),
                                 **{f"rounds_{c}": sum(round_category(r) == cat for l in group
                                                       for r in rounds_by.get((sid, m, p, l["repeat"]), []) if r["round"] > 0)
                                    for c, cat in (("physics_failure", "physics_failure"), ("parse_error", "llm_parse_error"),
                                                   ("declined", "declined"))},
                                 "policy_inputs_diverged": f"{sum(bool(divergent_round(p, rounds_by.get((sid, m, p, l['repeat']), []))) for l in group)}/{len(group)}",
                                 "first_divergent_round": "; ".join(str(divergent_round(p, rounds_by.get((sid, m, p, l["repeat"]), [])) or "-") for l in group),
                                 "status_note": f"{len(group)} independent repeats aggregated",
                                 "link_video": f"loop_media/{sid}/{m}/{p}/rep1/loop.mp4",
                                 "link_raw_rows": f"raw/loop/*.jsonl (scenario={sid}, mode={m}, policy={p})"})
    # fill: every cell carries a value or its reason
    for r in rows:
        for c in COLS:
            v = r.get(c)
            if v is None or v == "":
                r[c] = _reason(r, c)
    return rows


def _reason(r, c):
    if c in ("terminal_status", "rounds_used", "first_success_round", "regression", "llm_api_calls",
             "llm_tokens", "llm_latency_s", "wall_s", "sim_seconds_loop", "rounds_not_buildable",
             "rounds_not_simulable", "llm_fingerprints", "failure_category", "rounds_physics_failure",
             "rounds_parse_error", "rounds_declined", "policy_inputs_diverged",
             "first_divergent_round") and r["part"] == "replay":
        return NA + ": replay"
    if c == "difference_from_clean":
        return NA + (": loop (see final_identical_to_clean)" if r["part"] == "loop" else f": {r['leg_or_mode']} leg")
    if c in ("round1_diagnosis_correct", "final_diagnosis_correct") and r["part"] == "replay":
        return NA + ": replay (one diagnosis)"
    if c.startswith("failure_class") or c.startswith("deciding_precondition") or c in (
            "failing_node_mode", "tick_at_failure_mean", "sim_s_at_failure_mean"):
        return NA + ": no failing run"
    if c == "success_rate":
        return NA + ": no valid runs"
    if c == "agrees_with_symbolic":
        return NA + ": no symbolic outcome or no valid run"
    if c == "llm_api_calls" or c == "llm_tokens":
        return "0"
    return NA + ": not recorded"


# ------------------------------------------------------------------ writers

def write_table(name, rows, cols=None, title=None):
    AN.mkdir(parents=True, exist_ok=True)
    cols = cols or (list(rows[0].keys()) if rows else [])
    with (AN / f"{name}.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: _cell(r.get(c)) for c in cols})
    md = [f"# {title or name}", "", "| " + " | ".join(cols) + " |", "|" + " --- |" * len(cols)]
    for r in rows:
        md.append("| " + " | ".join(_cell(r.get(c)).replace("|", "\\|").replace("\n", " ") for c in cols) + " |")
    (AN / f"{name}.md").write_text("\n".join(md) + "\n")


def _cell(v):
    if isinstance(v, bool):
        return "y" if v else "n"
    if isinstance(v, float):
        return f"{v:.6g}"
    return "" if v is None else str(v)


def write_xlsx(rows):
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)
    for name, sub in [("all", rows)] + [(ln, [r for r in rows if r["line"] == ln]) for ln in C.LINES]:
        ws = wb.create_sheet(name)
        ws.append(COLS)
        for r in sub:
            ws.append([_cell(r.get(c)) for c in COLS])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(COLS))}{len(sub) + 1}"
    wb.save(AN / "MASTER_RESULTS.xlsx")


# ------------------------------------------------------------------ derived tables (from MASTER only)

def num(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None


def derived(M, D):
    T = {}
    rep = [r for r in M if r["part"] == "replay"]
    by = {(r["scenario"], r["condition"]): r for r in M}
    sids = sorted({r["scenario"] for r in M}, key=lambda s: (C.LINES.index(by[(s, "replay/clean")]["line"]), s))
    # T1 coverage
    cov = []
    nc = [s for s in D["scen"] if not s["scenario"]]
    for fam in C.FAMILIES:
        for ln in C.LINES:
            hit = [s for s in sids if by[(s, "replay/clean")]["family"] == fam and by[(s, "replay/clean")]["line"] == ln]
            if not hit:
                why = next((n["reason"] for n in nc if n["family"] == fam and n["line"] == ln), "")
                cov.append({"family": fam, "line": ln, "scenario": "not_covered", "simulable": NA,
                            "valid": NA, "clean_success": NA, "fault_manifests": NA,
                            "repaired_det": NA, "repaired_oneshot": NA, "repaired_la": NA,
                            "repaired_det_class": NA, "repaired_oneshot_class": NA, "repaired_la_class": NA,
                            "note": why})
                continue
            s = hit[0]
            c, f = by[(s, "replay/clean")], by[(s, "replay/faulted")]
            reps = [by[(s, f"replay/{a}")] for a in ARMS]
            nv = sum(num(x["valid_runs"]) or 0 for x in [c, f] + reps if num(x["n_runs"]) is not None)
            nn = sum(num(x["n_runs"]) or 0 for x in [c, f] + reps if num(x["n_runs"]) is not None)
            cov.append({"family": fam, "line": ln, "scenario": s,
                        "simulable": "y" if (num(f["not_simulable_runs"]) or 0) == 0 else "n",
                        "valid": f"{nv}/{nn}", "clean_success": f"{c['successes']}/{c['valid_runs']}",
                        "fault_manifests": manifests(c, f),
                        **{f"repaired_{a}": (f"{by[(s, f'replay/{a}')]['successes']}/{by[(s, f'replay/{a}')]['valid_runs']}"
                                             if num(by[(s, f'replay/{a}')]["n_runs"]) is not None else "not_attempted")
                           for a in ARMS},
                        **{f"repaired_{a}_class": (by[(s, f'replay/{a}')]["repair_class"]
                                                   if num(by[(s, f'replay/{a}')]["n_runs"]) is not None else "not_attempted")
                           for a in ARMS}, "note": ""})
    T["T1_coverage"] = cov
    # T2 per scenario
    T["T2_per_scenario"] = [{k: r[k] for k in ("scenario", "line", "family", "condition", "repair_class",
                                               "successes", "valid_runs",
                                               "completion_mean", "completion_min", "completion_max",
                                               "failure_classes_all", "deciding_precondition_mode", "ticks_mean",
                                               "sim_seconds_mean", "tick_at_failure_mean")} for r in rep]
    # T3 fault manifestation
    t3 = []
    for s in sids:
        c, f = by[(s, "replay/clean")], by[(s, "replay/faulted")]
        same = (str(f["failing_node_mode"]) == str(f["symbolic_failing_node"]))
        t3.append({"scenario": s, "line": f["line"], "family": f["family"], "fault_type": f["fault_type"],
                   "clean": f"{c['successes']}/{c['valid_runs']}", "faulted": f"{f['successes']}/{f['valid_runs']}",
                   "fisher_p": f["fisher_p_vs_clean"], "manifests": manifests(c, f),
                   "physics_failure_class": f["failure_class_mode"], "physics_failing_node": f["failing_node_mode"],
                   "symbolic_failing_node": f["symbolic_failing_node"],
                   "same_failing_node_as_symbolic": "y" if same else "n",
                   "flag": "" if same else "CHECK: physics fails elsewhere than the symbolic run"})
    T["T3_fault_manifestation"] = t3
    T["T3b_fault_manifestation_pooled"] = pooled(rep, "replay/faulted", "replay/clean")
    # T4 repair effect
    t4 = []
    for s in sids:
        c, f = by[(s, "replay/clean")], by[(s, "replay/faulted")]
        for a in ARMS:
            r = by[(s, f"replay/{a}")]
            att = num(r["n_runs"]) is not None
            t4.append({"scenario": s, "line": r["line"], "family": r["family"], "arm": a,
                       "repaired": f"{r['successes']}/{r['valid_runs']}" if att else r["status_note"],
                       "faulted": f"{f['successes']}/{f['valid_runs']}", "clean": f"{c['successes']}/{c['valid_runs']}",
                       "p_vs_faulted": r["fisher_p_vs_faulted"] if att else NA + ": not_attempted",
                       "p_vs_clean": r["fisher_p_vs_clean"] if att else NA + ": not_attempted",
                       "repair_class": r["repair_class"] if att else "not_attempted",
                       "identical_to_clean": r["final_identical_to_clean"], "world_modifying": r["world_modifying"]})
    T["T4_repair_effect"] = t4
    p4 = []
    for a in ARMS + ["all"]:
        conds = [f"replay/{x}" for x in (ARMS if a == "all" else [a])]
        for cls in ("all", "identical_to_clean", "new_repair"):
            p4 += [{"arm": a, "repair_class": cls, **x}
                   for x in pooled(rep, conds, "replay/faulted", "replay/clean", cls=cls)]
    T["T4b_repair_effect_pooled"] = p4
    # T4c: the deployed repairs whose tree differs from the clean tree, on their own (v1.1)
    T["T4c_new_repairs"] = [{
        "scenario": r["scenario"], "line": r["line"], "family": r["family"], "fault_type": r["fault_type"],
        "arm": r["leg_or_mode"], "difference_from_clean": r["difference_from_clean"],
        "symbolic_outcome": r["symbolic_outcome"], "remedy": r["remedy_summary"],
        "repair_edit_size": r["repair_edit_size"], "world_modifying": r["world_modifying"],
        "equivalent_to_clean": r["final_equivalent_to_clean"], "diagnosis_correct": r["diagnosis_correct"],
        "repaired": f"{r['successes']}/{r['valid_runs']}", "p_vs_faulted": r["fisher_p_vs_faulted"],
        "p_vs_clean": r["fisher_p_vs_clean"], "agrees_with_symbolic": r["agrees_with_symbolic"]}
        for r in rep if r["repair_class"] == "new_repair"]
    # T5 agreement with symbolic
    T["T5_symbolic_agreement"] = [{"scenario": r["scenario"], "line": r["line"], "family": r["family"],
                                   "condition": r["condition"], "repair_class": r["repair_class"],
                                   "symbolic_outcome": r["symbolic_outcome"],
                                   "symbolic_goal": r["symbolic_goal"],
                                   "physics": f"{r['successes']}/{r['valid_runs']}" if num(r["n_runs"]) is not None else r["status_note"],
                                   "agrees": r["agrees_with_symbolic"]} for r in rep]
    # T6 markings
    T["T6_markings"] = [{"scenario": r["scenario"], "condition": r["condition"], "repair_class": r["repair_class"],
                         "identical_to_clean": r["final_identical_to_clean"], "world_modifying": r["world_modifying"],
                         "not_attempted": "y" if str(r["status_note"]).startswith("not_attempted") else "n",
                         "note": r["status_note"]} for r in rep if r["condition"] not in ("replay/clean", "replay/faulted")]
    # T8 closed loop
    lp = [r for r in M if r["part"] == "loop" and not r["repeat"].startswith("all")]
    if lp:
        T.update(loop_tables(lp, by))
    return T


def source_of(r):
    """Which MASTER_RESULTS rows a derived row comes from; each of those carries
    link_raw_rows to its raw JSONL rows."""
    if r.get("scenario") == "not_covered":
        return "s1/SELECTION.json cells (not_covered, with each candidate's reason)"
    keys = []
    if r.get("scenario"):
        keys.append(f"scenario={r['scenario']}")
    if r.get("condition"):
        keys.append(f"condition={r['condition']}")
    elif r.get("arm"):
        keys.append(f"condition=replay/{r['arm']}")
    if r.get("mode"):
        keys.append(f"part=loop, leg_or_mode={r['mode']}")
    if r.get("mode_1"):
        keys.append(f"part=loop, leg_or_mode in ({r['mode_1']}, {r['mode_2']})")
    if r.get("policy") and r["policy"] != "both":
        keys.append(f"policy={r['policy']}")
    if r.get("group_by") in ("line", "family"):
        keys.append(f"{r['group_by']}={r['group']}")
    elif r.get("line") and r["line"] != "pooled" and not r.get("scenario"):
        keys.append(f"line={r['line']}")
    return "MASTER_RESULTS[" + ", ".join(keys) + "] -> link_raw_rows" if keys else "MASTER_RESULTS"


def manifests(c, f):
    cs, cv, fs, fv = num(c["successes"]), num(c["valid_runs"]), num(f["successes"]), num(f["valid_runs"])
    if not fv or not cv:
        return NA + ": no valid runs"
    if fs == 0 and cs == cv:
        return "y"
    if fs / fv < cs / cv:
        return "partial"
    return "n"


def pooled(rows, cond, *refs, cls=None):
    """Pool successes over the rows of `cond` (one condition or a list), by line.
    `cls` keeps only repaired rows of that repair_class ("all" = no filter). Each
    reference (clean / faulted) is pooled over the same legs: a scenario counts
    once per pooled leg, so the comparison stays paired."""
    conds = [cond] if isinstance(cond, str) else list(cond)
    out = []
    for ln in C.LINES + ["pooled"]:
        sub = [r for r in rows if r["condition"] in conds and (ln == "pooled" or r["line"] == ln)
               and num(r["n_runs"]) is not None and (cls in (None, "all") or r["repair_class"] == cls)]
        s, v = sum(num(r["successes"]) for r in sub), sum(num(r["valid_runs"]) for r in sub)
        row = {"line": ln, "condition": "+".join(conds), "legs": len(sub), "successes": s, "valid": v}
        for ref in refs:
            refrow = {r["scenario"]: r for r in rows if r["condition"] == ref}
            rr = [refrow[x["scenario"]] for x in sub]
            rs, rv = sum(num(r["successes"]) for r in rr), sum(num(r["valid_runs"]) for r in rr)
            row[f"{ref.split('/')[-1]}_successes"] = rs
            row[f"{ref.split('/')[-1]}_valid"] = rv
            row[f"p_vs_{ref.split('/')[-1]}"] = fmt_p(fisher(s, v, rs, rv))
        out.append(row)
    return out


def loop_tables(lp, by):
    T = {}
    succ = lambda r: r["terminal_status"] == "success"
    FAILS = [c for c in LOOP_CATS if c != "success"]

    def cats(ss):
        c = Counter(r["failure_category"] for r in ss)
        return {k: c.get(k, 0) for k in LOOP_CATS}

    def cat_txt(ss):
        c = Counter(r["failure_category"] for r in ss)
        return "; ".join(f"{k} {c[k]}" for k in LOOP_CATS if c.get(k)) or "none"
    # final success per mode x policy, overall / per line / per family
    fs = []
    for grp, key in (("all", lambda r: "all"), ("line", lambda r: r["line"]), ("family", lambda r: r["family"])):
        for m in MODES:
            for p in POLICIES:
                sub = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
                for g in sorted({key(r) for r in sub}):
                    ss = [r for r in sub if key(r) == g]
                    ev = [r for r in ss if num(r["n_runs"]) is not None]
                    fs.append({"group_by": grp, "group": g, "mode": m, "policy": p, "loops": len(ss),
                               "loop_success": sum(succ(r) for r in ss),
                               "terminal": "; ".join(f"{k} {v}" for k, v in sorted(Counter(r['terminal_status'] for r in ss).items())),
                               **cats(ss),
                               "final_eval_successes": sum(num(r["successes"]) for r in ev),
                               "final_eval_valid": sum(num(r["valid_runs"]) for r in ev)})
    T["T8a_loop_final_success"] = fs
    rs = []
    for m in MODES:
        for p in POLICIES:
            group = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            ss = [num(r["first_success_round"]) for r in group if succ(r)]
            ss = [x for x in ss if x is not None]
            dist = Counter(ss)
            c = cats(group)
            rs.append({"mode": m, "policy": p, "loops": len(group), "successes": len(ss),
                       "mean_rounds": round(stat.mean(ss), 3) if ss else NA,
                       "median_rounds": stat.median(ss) if ss else NA,
                       **{f"round_{k}": dist.get(k, 0) for k in range(1, 6)},
                       "not_succeeded": len(group) - len(ss), **{k: c[k] for k in FAILS}})
    T["T8b_rounds_to_success"] = rs
    rc = []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            r1 = [r["round1_diagnosis_correct"] for r in ss if r["round1_diagnosis_correct"] in ("y", "n")]
            fn = [r["final_diagnosis_correct"] for r in ss if r["final_diagnosis_correct"] in ("y", "n")]
            rc.append({"mode": m, "policy": p, "loops": len(ss), "round1_correct": r1.count("y"),
                       "round1_scored": len(r1), "final_correct": fn.count("y"), "final_scored": len(fn)})
    T["T8c_root_cause_correctness"] = rc
    rq = []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            rq.append({"mode": m, "policy": p, "loops": len(ss),
                       "final_identical_to_clean": sum(r["final_identical_to_clean"] == "y" for r in ss),
                       "final_equivalent_not_identical": sum(r["final_equivalent_to_clean"] == "y" for r in ss),
                       "world_modifying": sum(r["world_modifying"] == "y" for r in ss),
                       "regression": sum(r["regression"] == "y" for r in ss),
                       "no_final_tree": sum(str(r["final_nodes"]).startswith(NA) for r in ss),
                       "rounds_not_buildable": sum(num(r["rounds_not_buildable"]) or 0 for r in ss),
                       "rounds_not_simulable": sum(num(r["rounds_not_simulable"]) or 0 for r in ss),
                       "rounds_physics_failure": sum(num(r["rounds_physics_failure"]) or 0 for r in ss),
                       "rounds_parse_error": sum(num(r["rounds_parse_error"]) or 0 for r in ss),
                       "rounds_declined": sum(num(r["rounds_declined"]) or 0 for r in ss)})
    T["T8d_repair_quality"] = rq
    ab = []
    for m in MODES:
        a = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == "A"]
        b = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == "B"]
        sa, sb = sum(map(succ, a)), sum(map(succ, b))
        ca, cb = cats(a), cats(b)
        ab.append({"mode": m, "A_success": sa, "A_loops": len(a), "B_success": sb, "B_loops": len(b),
                   "fisher_p": fmt_p(fisher(sa, len(a), sb, len(b))),
                   **{f"A_{k}": ca[k] for k in FAILS}, **{f"B_{k}": cb[k] for k in FAILS}})
    T["T8e_policy_A_vs_B"] = ab
    mc = []
    for p in POLICIES + ["both"]:
        for i, m1 in enumerate(MODES):
            for m2 in MODES[i + 1:]:
                x = [r for r in lp if r["leg_or_mode"] == m1 and (p == "both" or r["policy"] == p)]
                y = [r for r in lp if r["leg_or_mode"] == m2 and (p == "both" or r["policy"] == p)]
                sx, sy = sum(map(succ, x)), sum(map(succ, y))
                mc.append({"policy": p, "mode_1": m1, "success_1": sx, "loops_1": len(x), "mode_2": m2,
                           "success_2": sy, "loops_2": len(y), "fisher_p": fmt_p(fisher(sx, len(x), sy, len(y))),
                           "failures_1": cat_txt([r for r in x if not succ(r)]),
                           "failures_2": cat_txt([r for r in y if not succ(r)])})
    T["T8f_mode_comparison"] = mc
    var = []
    for m in ("llm", "hybrid"):
        for p in POLICIES:
            for s in sorted({r["scenario"] for r in lp}):
                ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p and r["scenario"] == s]
                if not ss:
                    continue
                ts = [r["terminal_status"] for r in ss]
                var.append({"mode": m, "policy": p, "scenario": s, "repeats": len(ss),
                            "terminal_statuses": "; ".join(ts),
                            "failure_categories": "; ".join(r["failure_category"] for r in ss),
                            "unanimous_status": "y" if len(set(ts)) == 1 else "n",
                            "distinct_final_remedies": len({r["remedy_summary"] for r in ss}),
                            "final_successes": "; ".join(str(r["successes"]) for r in ss)})
    T["T8g_llm_variance"] = var
    cost = []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            cost.append({"mode": m, "policy": p, "loops": len(ss),
                         "rounds_total": sum(num(r["rounds_used"]) for r in ss),
                         "sim_seconds_total": round(sum(num(r["sim_seconds_loop"]) for r in ss), 2),
                         "wall_s_total": round(sum(num(r["wall_s"]) for r in ss), 1),
                         "llm_api_calls": sum(num(r["llm_api_calls"]) for r in ss),
                         "llm_tokens": sum(num(r["llm_tokens"]) for r in ss),
                         "llm_latency_s": round(sum(num(r["llm_latency_s"]) for r in ss), 2)})
    T["T8h_cost"] = cost
    fp = []
    for m in ("llm", "hybrid"):
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            c = Counter(f for r in ss for f in str(r["llm_fingerprints"]).split("; ") if not f.startswith(NA))
            fp.append({"mode": m, "policy": p, "loops": len(ss),
                       "loops_with_model_calls": sum(not str(r["llm_fingerprints"]).startswith(NA) for r in ss),
                       "distinct_fingerprints": len(c),
                       "fingerprints_by_loops": "; ".join(f"{k} x{v}" for k, v in sorted(c.items()))})
    T["T8j_llm_backends"] = fp
    vr = []
    for s in sorted({r["scenario"] for r in lp}):
        reps = [by.get((s, f"replay/{a}")) for a in ARMS]
        best = [r for r in reps if r and num(r["n_runs"]) is not None]
        open_fixed = any(num(r["successes"]) == num(r["n_runs"]) for r in best)
        for m in MODES:
            for p in POLICIES:
                ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p and r["scenario"] == s]
                if not ss:
                    continue
                k = sum(succ(r) for r in ss)
                cp = {"det": ["det"], "hybrid": ["oneshot", "la"], "llm": []}[m]
                cps = [by.get((s, f"replay/{a}")) for a in cp]
                cp_txt = "; ".join(f"{a} " + (f"{r['successes']}/{r['n_runs']}" if num(r["n_runs"]) is not None
                                              else "not_attempted") for a, r in zip(cp, cps)) or "none (no open-loop LLM-only arm)"
                vr.append({"scenario": s, "mode": m, "policy": p,
                           "counterpart_replay_arms": cp_txt,
                           "loop_fixes_where_counterpart_not_deployed": "y" if (k > 0 and any(
                               num(r["n_runs"]) is None for r in cps)) else "n",
                           "open_loop_fixed_10of10_any_arm": "y" if open_fixed else "n",
                           "open_loop_arms": "; ".join(f"{r['leg_or_mode']} {r['successes']}/{r['n_runs']}" for r in best) or "none deployed",
                           "loop_success": f"{k}/{len(ss)}",
                           "loop_failure_categories": cat_txt([r for r in ss if not succ(r)]),
                           "loop_fixes_open_loop_failure": "y" if (k > 0 and not open_fixed) else "n",
                           "loop_fails_open_loop_success": "y" if (k < len(ss) and open_fixed) else "n"})
    T["T8i_loop_vs_replay"] = vr
    # T8k: did policies A and B ever send BTCause different input? (v1.1)
    dv = []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            d = [r for r in ss if r["policy_inputs_diverged"] == "y"]
            nd = [r for r in ss if r["policy_inputs_diverged"] != "y"]
            dv.append({"mode": m, "policy": p, "loops": len(ss),
                       "success_at_round_1": sum(num(r["first_success_round"]) == 1 for r in ss),
                       "declined_at_round_1": sum(r["failure_category"] == "declined" and num(r["rounds_used"]) == 1
                                                  for r in ss),
                       "reached_round_2": sum((num(r["rounds_used"]) or 0) >= 2 for r in ss),
                       "inputs_diverged": len(d),
                       "basis": "observed: a round sent a newer tree / evidence" if p == "B"
                       else "by rule: a round >= 2 followed a round that ran in physics",
                       "success_if_diverged": f"{sum(map(succ, d))}/{len(d)}",
                       "success_if_not_diverged": f"{sum(map(succ, nd))}/{len(nd)}"})
    T["T8k_policy_divergence"] = dv
    # T8l: round-level outcomes (v1.1)
    ro = []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            ro.append({"mode": m, "policy": p, "rounds": sum(num(r["rounds_used"]) for r in ss),
                       "success": sum(map(succ, ss)),
                       "physics_failure": sum(num(r["rounds_physics_failure"]) for r in ss),
                       "llm_parse_error": sum(num(r["rounds_parse_error"]) for r in ss),
                       "not_simulable": sum(num(r["rounds_not_simulable"]) for r in ss),
                       "declined": sum(num(r["rounds_declined"]) for r in ss)})
    T["T8l_round_outcomes"] = ro
    return T


# ------------------------------------------------------------------ figures

PAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
SEQ = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e6e5e1"


def _fig_style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.yaxis.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def _save(fig, name):
    for ext in ("png", "pdf"):
        fig.savefig(AN / "figures" / f"{name}.{ext}", dpi=200, bbox_inches="tight")


def figures(M, T):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    (AN / "figures").mkdir(parents=True, exist_ok=True)
    rep = [r for r in M if r["part"] == "replay"]
    # success by line x leg
    legs = ["clean", "faulted"] + ARMS
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    groups = C.LINES + ["pooled"]
    w = 0.16
    for i, lg in enumerate(legs):
        vals, labs = [], []
        for g in groups:
            sub = [r for r in rep if r["leg_or_mode"] == lg and (g == "pooled" or r["line"] == g)
                   and num(r["n_runs"]) is not None]
            s, v = sum(num(r["successes"]) for r in sub), sum(num(r["valid_runs"]) for r in sub)
            vals.append(s / v if v else 0)
            labs.append(f"{s}/{v}")
        xs = [j + (i - 2) * w for j in range(len(groups))]
        ax.bar(xs, vals, width=w - 0.02, color=PAL[i], label=lg, edgecolor="white", linewidth=1)
        for x, val, lab in zip(xs, vals, labs):
            ax.text(x, val + 0.02, lab, ha="center", va="bottom", fontsize=5.5, color=INK2, rotation=90)
    ax.set_xticks(range(len(groups)), groups)
    ax.set_ylim(0, 1.25)
    ax.set_ylabel("success rate (valid runs)", fontsize=8, color=INK2)
    ax.set_title("Open-loop replay: success by line and leg (seeds 0-9)", fontsize=9, color=INK, loc="left")
    _fig_style(ax)
    ax.legend(fontsize=7, frameon=False, ncol=5, loc="upper left")
    _save(fig, "fig_success_by_line_leg")
    plt.close(fig)
    # fault manifestation matrix: rows scenarios, columns clean / faulted, value = success rate
    t3 = T["T3_fault_manifestation"]
    cmap = LinearSegmentedColormap.from_list("seq", SEQ)
    fig, ax = plt.subplots(figsize=(3.6, 0.32 * len(t3) + 1))
    data = [[_rate(r["clean"]), _rate(r["faulted"])] for r in t3]
    ax.imshow(data, cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i, r in enumerate(t3):
        for j, k in enumerate(("clean", "faulted")):
            ax.text(j, i, r[k], ha="center", va="center", fontsize=7,
                    color="white" if data[i][j] > 0.55 else INK)
    ax.set_xticks([0, 1], ["clean", "faulted"])
    ax.set_yticks(range(len(t3)), [f"{r['scenario']} ({r['line']}, {r['family'][:6]})" for r in t3], fontsize=7)
    ax.set_title("Fault manifestation: successes / valid runs", fontsize=9, loc="left", color=INK)
    _save(fig, "fig_fault_manifestation")
    plt.close(fig)
    # symbolic-vs-simulation agreement matrix
    t5 = T["T5_symbolic_agreement"]
    sids = list(dict.fromkeys(r["scenario"] for r in t5))
    conds = ["replay/clean", "replay/faulted"] + [f"replay/{a}" for a in ARMS]
    colour = {"y": "#0ca30c", "n": "#d03b3b", "mixed": "#fab219", "na": "#f0efec"}
    fig, ax = plt.subplots(figsize=(5.2, 0.32 * len(sids) + 1))
    for i, s in enumerate(sids):
        for j, c in enumerate(conds):
            r = next((x for x in t5 if x["scenario"] == s and x["condition"] == c), None)
            a = str(r["agrees"]) if r else "na"
            key = "y" if a == "y" else "n" if a == "n" else "mixed" if a.startswith("mixed") else "na"
            ax.add_patch(plt.Rectangle((j - 0.48, i - 0.46), 0.96, 0.92, color=colour[key]))
            lab = {"y": "agree", "n": "disagree", "mixed": "mixed", "na": "n/a"}[key]
            ax.text(j, i, lab, ha="center", va="center", fontsize=6.5,
                    color="white" if key in ("y", "n") else INK)
    ax.set_xlim(-0.5, len(conds) - 0.5)
    ax.set_ylim(len(sids) - 0.5, -0.5)
    ax.set_xticks(range(len(conds)), [c.split("/")[1] for c in conds], fontsize=7)
    ax.set_yticks(range(len(sids)), sids, fontsize=7)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("Symbolic outcome vs physics (all valid seeds)", fontsize=9, loc="left", color=INK)
    _save(fig, "fig_symbolic_agreement")
    plt.close(fig)
    if "T8a_loop_final_success" in T:
        fs = [r for r in T["T8a_loop_final_success"] if r["group_by"] == "all"]
        fig, ax = plt.subplots(figsize=(5, 3))
        for i, p in enumerate(POLICIES):
            xs = [j + (i - 0.5) * 0.36 for j in range(len(MODES))]
            vals = [next((r["loop_success"] / r["loops"] for r in fs if r["mode"] == m and r["policy"] == p), 0)
                    for m in MODES]
            labs = [next((f"{r['loop_success']}/{r['loops']}" for r in fs if r["mode"] == m and r["policy"] == p), "")
                    for m in MODES]
            ax.bar(xs, vals, width=0.34, color=PAL[i], label=f"policy {p}", edgecolor="white")
            for x, v, l in zip(xs, vals, labs):
                ax.text(x, v + 0.02, l, ha="center", fontsize=7, color=INK2)
        ax.set_xticks(range(len(MODES)), MODES)
        ax.set_ylim(0, 1.15)
        ax.set_ylabel("loops ending in success", fontsize=8, color=INK2)
        ax.set_title("Closed loop: success by mode and policy", fontsize=9, loc="left", color=INK)
        _fig_style(ax)
        ax.legend(fontsize=7, frameon=False)
        _save(fig, "fig_loop_success_mode_policy")
        plt.close(fig)
        rs = T["T8b_rounds_to_success"]
        fig, ax = plt.subplots(figsize=(5.5, 3))
        k = 0
        for m in MODES:
            for p in POLICIES:
                r = next(x for x in rs if x["mode"] == m and x["policy"] == p)
                xs = [j + (k - 2.5) * 0.13 for j in range(1, 6)]
                ax.bar(xs, [r[f"round_{j}"] for j in range(1, 6)], width=0.12, color=PAL[k],
                       label=f"{m} {p}", edgecolor="white")
                k += 1
        ax.set_xticks(range(1, 6), [f"round {j}" for j in range(1, 6)])
        ax.set_ylabel("loops succeeding at this round", fontsize=8, color=INK2)
        ax.set_title("Rounds to success", fontsize=9, loc="left", color=INK)
        _fig_style(ax)
        ax.legend(fontsize=6.5, frameon=False, ncol=3)
        _save(fig, "fig_rounds_to_success")
        plt.close(fig)
        rc = T["T8c_root_cause_correctness"]
        fig, ax = plt.subplots(figsize=(4.8, 2.8))
        rowsl = [f"{r['mode']} {r['policy']}" for r in rc]
        data = [[r["round1_correct"] / r["round1_scored"] if r["round1_scored"] else 0,
                 r["final_correct"] / r["final_scored"] if r["final_scored"] else 0] for r in rc]
        ax.imshow(data, cmap=cmap, vmin=0, vmax=1, aspect="auto")
        for i, r in enumerate(rc):
            for j, (a, b) in enumerate(((r["round1_correct"], r["round1_scored"]), (r["final_correct"], r["final_scored"]))):
                ax.text(j, i, f"{a}/{b}", ha="center", va="center", fontsize=7,
                        color="white" if data[i][j] > 0.55 else INK)
        ax.set_xticks([0, 1], ["round 1", "final round"])
        ax.set_yticks(range(len(rowsl)), rowsl, fontsize=7)
        ax.set_title("Root-cause correctness (strict CORRECT / scored loops)", fontsize=9, loc="left", color=INK)
        _save(fig, "fig_root_cause_correctness")
        plt.close(fig)
    # one loop strip per line (S5.8). Rule, fixed before looking at any strip:
    # among loops with media (det, or repeat 1) that ended in success, the one
    # with the most rounds; ties by scenario ID, then mode det/llm/hybrid, then
    # policy A/B.
    from PIL import Image
    picks = []
    for ln in C.LINES:
        cand = [r for r in M if r["part"] == "loop" and r["line"] == ln and r["repeat"] in ("0", "1")
                and r["terminal_status"] == "success"]
        cand.sort(key=lambda r: (-int(r["rounds_used"]), r["scenario"], MODES.index(r["leg_or_mode"]),
                                 r["policy"]))
        if not cand:
            continue
        r = cand[0]
        sub = f"{r['scenario']}/{r['leg_or_mode']}/{r['policy']}" + ("/rep1" if r["leg_or_mode"] != "det" else "")
        src = C.OUT / "loop_media" / sub / "loop_strip.png"
        if src.is_file():
            im = Image.open(src).convert("RGB")
            im.save(AN / "figures" / f"fig_loop_strip_{ln.lower()}.png")
            im.save(AN / "figures" / f"fig_loop_strip_{ln.lower()}.pdf")
            picks.append({"line": ln, "loop": sub, "rounds_used": r["rounds_used"]})
    (AN / "figures" / "loop_strip_picks.json").write_text(json.dumps(picks, indent=1))
    # distribution heatmaps: selected vs selected_54
    import csv as _csv
    lxf = list(_csv.DictReader((AN / "distribution" / "line_x_family.csv").open()))
    fig, axs = plt.subplots(1, 2, figsize=(9, 2.4))
    for ax, setn in zip(axs, ("selected", "selected_54")):
        sub = [r for r in lxf if r["set"] == setn]
        data = [[int(r[f]) for f in C.FAMILIES] for r in sub]
        vmax = max(max(d) for d in data) or 1
        ax.imshow(data, cmap=cmap, vmin=0, vmax=vmax, aspect="auto")
        for i, d in enumerate(data):
            for j, v in enumerate(d):
                ax.text(j, i, str(v), ha="center", va="center", fontsize=7, color="white" if v / vmax > 0.55 else INK)
        ax.set_xticks(range(len(C.FAMILIES)), [f.replace("_", " ").lower() for f in C.FAMILIES], fontsize=6.5, rotation=30, ha="right")
        ax.set_yticks(range(len(sub)), [r["line"] for r in sub], fontsize=7)
        ax.set_title(f"line x family: {setn}", fontsize=9, loc="left", color=INK)
    _save(fig, "fig_distribution_line_x_family")
    plt.close(fig)
    bxf = list(_csv.DictReader((AN / "distribution" / "base_tree_x_family.csv").open()))
    trees = sorted({r["base_tree"] for r in bxf if r["set"] == "selected_54"})
    fig, axs = plt.subplots(1, 2, figsize=(9, 0.25 * len(trees) + 1.2))
    for ax, setn in zip(axs, ("selected", "selected_54")):
        sub = {r["base_tree"]: r for r in bxf if r["set"] == setn}
        data = [[int(sub[t][f]) if t in sub else 0 for f in C.FAMILIES] for t in trees]
        vmax = max(max(d) for d in data) or 1
        ax.imshow(data, cmap=cmap, vmin=0, vmax=vmax, aspect="auto")
        for i, d in enumerate(data):
            for j, v in enumerate(d):
                if v:
                    ax.text(j, i, str(v), ha="center", va="center", fontsize=6, color="white" if v / vmax > 0.55 else INK)
        ax.set_xticks(range(len(C.FAMILIES)), [f.replace("_", " ").lower() for f in C.FAMILIES], fontsize=6.5, rotation=30, ha="right")
        ax.set_yticks(range(len(trees)), trees, fontsize=6)
        ax.set_title(f"base tree x family: {setn}", fontsize=9, loc="left", color=INK)
    _save(fig, "fig_distribution_base_tree_x_family")
    plt.close(fig)


def _rate(s):
    a, b = s.split("/")
    return int(a) / int(b) if int(b) else 0


# ------------------------------------------------------------------ LaTeX (from MASTER-derived tables only)

def tex_escape(s):
    return str(s).replace("_", r"\_").replace("%", r"\%").replace("&", r"\&").replace("#", r"\#")


def tex_table(name, rows, cols, caption, label):
    lines = [r"\begin{table}[t]", r"\centering", r"\small",
             r"\begin{tabular}{" + "l" * len(cols) + "}", r"\toprule",
             " & ".join(tex_escape(c) for c in cols) + r" \\", r"\midrule"]
    for r in rows:
        lines.append(" & ".join(tex_escape(_cell(r.get(c))) for c in cols) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", rf"\caption{{{caption}}}", rf"\label{{{label}}}",
              r"\end{table}"]
    (AN / f"{name}.tex").write_text("\n".join(lines) + "\n")


# LaTeX column sets, shared by every table built from the same source (v1.1)
TEX_COV = ["family", "line", "scenario", "clean_success", "fault_manifests", "repaired_det",
           "repaired_det_class", "repaired_oneshot", "repaired_oneshot_class", "repaired_la",
           "repaired_la_class"]
TEX_REPAIR = ["arm", "repair_class", "line", "legs", "successes", "valid", "faulted_successes",
              "faulted_valid", "p_vs_faulted", "clean_successes", "clean_valid", "p_vs_clean"]
TEX_NEW = ["scenario", "line", "family", "arm", "remedy", "difference_from_clean", "world_modifying",
           "repaired", "p_vs_faulted", "p_vs_clean", "agrees_with_symbolic"]
TEX_LOOP = ["group", "mode", "policy", "loops", "success", "declined", "llm_parse_error",
            "physics_failure", "budget_exhausted", "final_eval_successes", "final_eval_valid"]
TEX_ROUNDS = ["mode", "policy", "loops", "round_1", "round_2", "round_3", "round_4", "round_5",
              "not_succeeded", "declined", "llm_parse_error", "physics_failure", "budget_exhausted"]
TEX_DIV = ["mode", "policy", "loops", "success_at_round_1", "declined_at_round_1", "reached_round_2",
           "inputs_diverged", "success_if_diverged", "success_if_not_diverged"]


def paper(T):
    tex_table("paper_coverage", T["T1_coverage"], TEX_COV,
              "TL-B coverage: one scenario per fault family and product line on the frozen task-level "
              "simulator (successes / valid runs, seeds 0--9). The class column says whether the deployed "
              "repaired tree is identical to the clean tree or a new repair.", "tab:tlb-coverage")
    tex_table("paper_fault_manifestation", T["T3_fault_manifestation"],
              ["scenario", "line", "family", "clean", "faulted", "fisher_p", "physics_failure_class",
               "same_failing_node_as_symbolic"],
              "Fault manifestation in physics: faulted vs clean (Fisher exact on valid runs).",
              "tab:tlb-manifest")
    tex_table("paper_replay_repair_effect", T["T4b_repair_effect_pooled"], TEX_REPAIR,
              "Open-loop replay of BTCause's symbolic repairs, per arm (and all arms), split into repaired "
              "trees identical to the clean tree and new repairs, by line and pooled. References are "
              "pooled over the same legs.", "tab:tlb-repair")
    tex_table("paper_new_repairs", T["T4c_new_repairs"], TEX_NEW,
              "The deployed repairs whose tree differs from the clean tree (new repairs), in physics.",
              "tab:tlb-new-repairs")
    tex_table("paper_table_open_loop", T["T1_coverage"], TEX_COV,
              "Open-loop replay summary by line and fault family.", "tab:tlb-open-loop")
    if "T8a_loop_final_success" in T:
        mp = [r for r in T["T8a_loop_final_success"] if r["group_by"] in ("all", "line")]
        tex_table("paper_closed_loop_mode_policy", mp, TEX_LOOP,
                  "Closed loop with the simulator in the loop: loop outcomes by failure category "
                  "(declined, LLM parse error, physics failure, budget exhausted with mixed causes), and "
                  "the final tree's successes on seeds 0--9, by mode and policy.", "tab:tlb-loop")
        tex_table("paper_rounds_to_success", T["T8b_rounds_to_success"], TEX_ROUNDS,
                  "Rounds to success per mode and policy, and the failure category of the loops that "
                  "did not succeed.", "tab:tlb-rounds")
        tex_table("paper_policy_divergence", T["T8k_policy_divergence"], TEX_DIV,
                  "How often policies A and B sent BTCause different input. B is observed; A is by rule "
                  "(a round after a round that ran in physics).", "tab:tlb-divergence")
        tex_table("paper_root_cause", T["T8c_root_cause_correctness"],
                  ["mode", "policy", "loops", "round1_correct", "round1_scored", "final_correct", "final_scored"],
                  "Root-cause correctness of BTCause's diagnosis from physics evidence (strict scorer).",
                  "tab:tlb-rootcause")
        fam = [r for r in T["T8a_loop_final_success"] if r["group_by"] in ("line", "family")]
        tex_table("paper_table_closed_loop", fam, ["group_by"] + TEX_LOOP,
                  "Closed-loop summary by line and fault family, per mode and policy, with failure "
                  "categories.", "tab:tlb-closed-loop")


def main():
    D = load()
    M = build_master(D)
    write_table("MASTER_RESULTS", M, COLS, "MASTER_RESULTS (one row per scenario x condition)")
    write_xlsx(M)
    T = derived(M, D)
    for name, rows in T.items():
        for r in rows:
            r["source"] = source_of(r)
        if rows:
            write_table(name, rows)
    for f in sorted((AN / "distribution").glob("*.csv")):      # S1 output, read-only: copy
        rows = list(csv.DictReader(f.open()))
        write_table(f"T0_distribution_{f.stem}", rows, list(rows[0].keys()), f"BT distribution: {f.stem}")
    figures(M, T)
    paper(T)
    print("MASTER rows", len(M), "tables", len(T))


if __name__ == "__main__":
    main()
