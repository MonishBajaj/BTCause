#!/usr/bin/env python3
"""TL-B54 S5 analysis. Reads ONLY the raw JSONL (tlb54/raw/), builds
MASTER_RESULTS first, and derives every other table from MASTER_RESULTS
(brief S5: "every table is derived from the master table"). Base: TL-B's
tlb/s5_analysis.py; TL-B54 changes: 54 scenarios (3 per cell), reused_from,
the §8 repair classes, the §9 loop failure categories, Holm within each
table, the extra S5 tables.

MASTER_RESULTS has one row per scenario x condition:
  replay: clean | faulted | det | oneshot | la      (a non-deployed arm is a
          not_attempted row; a not-simulable scenario's faulted and repaired
          rows carry its not_simulable runs)
  loop:   <mode>/<policy>/rep<n> for each repeat, plus <mode>/<policy>/all
          (repeats aggregated) for llm and hybrid; a not-simulable scenario
          has one loop/<mode>/<policy>/not_simulable row per mode x policy
Every cell is filled; a value that does not apply carries "n/a: <reason>".

usage: s5_analysis54.py   -> tlb54/analysis/*.csv|md|xlsx|png|pdf|tex
"""
from __future__ import annotations

from physics_gear.tlb54 import env as E                     # noqa: I001

import csv
import json
import math
import statistics as stat
from collections import Counter, defaultdict
from pathlib import Path

from scipy.stats import binom, fisher_exact

from physics_gear.tlb import common as C

RAW = E.OUT / "raw"
AN = E.OUT / "analysis"
MODES = ["det", "llm", "hybrid"]
MODE_NAME = {"det": "deterministic", "llm": "LLM", "hybrid": "hybrid"}
POLICIES = ["A", "B"]
ARMS = ["det", "oneshot", "la"]
CLASSES = ["identical_to_clean", "names_only", "structural", "sidestep", "world_modifying"]
NA = "n/a"


def jl(p):
    p = Path(p)
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.is_file() else []


def fisher(a_s, a_n, b_s, b_n):
    """Two-sided Fisher exact on successes among valid runs (or loops)."""
    if not a_n or not b_n:
        return None
    return float(fisher_exact([[a_s, a_n - a_s], [b_s, b_n - b_s]])[1])


def fmt_p(p):
    return NA + ": no valid runs" if p is None else f"{p:.4g}"


def num(v):
    if isinstance(v, (int, float)):
        return v
    try:
        return int(v)
    except (TypeError, ValueError):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None


def is_p_col(c):
    return (c.startswith("fisher_p") or c.startswith("p_vs") or c == "p") and not c.endswith("_holm")


def holm(rows):
    """Holm within one table: every p-value cell of the table is one family."""
    cells = [(i, c, num(r[c])) for i, r in enumerate(rows) for c in list(r) if is_p_col(c)]
    pcols = list(dict.fromkeys(c for _, c, _ in cells))
    vals = sorted([(p, i, c) for i, c, p in cells if isinstance(p, (int, float))])
    m = len(vals)
    adj, run = {}, 0.0
    for k, (p, i, c) in enumerate(vals):
        run = max(run, min(1.0, (m - k) * p))
        adj[(i, c)] = run
    for i, r in enumerate(rows):
        for c in pcols:
            if c in r:
                r[c + "_holm"] = f"{adj[(i, c)]:.4g}" if (i, c) in adj else r[c]
    for r in rows:
        if pcols:
            r["holm_family_size"] = m
    return rows


def mode_of(values):
    c = Counter(v for v in values if v not in (None, ""))
    return c.most_common(1)[0][0] if c else None


# ------------------------------------------------------------------ inputs

def load():
    return {"scen": jl(RAW / "meta" / "scenarios.jsonl"),
            "arms": {(r["scenario"], r["arm"]): r for r in jl(RAW / "meta" / "arms.jsonl")},
            "s3l1": {r["scenario"]: r for r in jl(RAW / "meta" / "s3l1.jsonl")},
            "manifest": jl(RAW / "meta" / "manifest_check.jsonl"),
            "clean": jl(RAW / "clean" / "rollouts.jsonl"),
            "faulted": jl(RAW / "faulted" / "rollouts.jsonl"),
            "repaired": jl(RAW / "repaired" / "rollouts.jsonl"),
            "loops": jl(RAW / "loop" / "loops.jsonl"),
            "rounds": jl(RAW / "loop" / "rounds.jsonl"),
            "final": jl(RAW / "loop" / "final_eval.jsonl")}


def runs_stats(runs, n_keys):
    ok = [r for r in runs if r.get("status", "ok") == "ok"]
    valid = [r for r in ok if r.get("valid")]
    succ = sum(1 for r in valid if r.get("success"))
    comp = [r["completion"] for r in ok if r.get("completion") is not None]
    fails = [r for r in ok if not r.get("success")]
    fc = Counter(r.get("failure_class") for r in fails if r.get("failure_class"))
    dp = Counter(r.get("deciding_precondition") for r in fails if r.get("deciding_precondition"))
    fn = Counter((r.get("failing_action") and f"action: {r['failing_action']}") or r.get("tip_name")
                 or r.get("failing_node") for r in fails)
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
            "failing_node_mode": mode_of(fn.elements()) if fn else None,
            "ticks_mean": round(stat.mean(ticks), 3) if ticks else None,
            "sim_seconds_mean": round(stat.mean(sims), 3) if sims else None,
            "tick_at_failure_mean": round(stat.mean(ft), 3) if ft else None,
            "sim_s_at_failure_mean": round(stat.mean(fs), 3) if fs else None}


def agreement(sym, runs):
    vals = [bool(r.get("success")) for r in runs if r.get("status", "ok") == "ok" and r.get("valid")]
    if sym is None or not vals:
        return None, None, None
    same = sum(v == sym for v in vals)
    return ("y" if same == len(vals) else ("n" if same == 0 else f"mixed ({same}/{len(vals)})")), same, len(vals)


# ------------------------------------------------------------------ §7.4 / §9 categories

LOOP_CATS = ["success", "no_failure", "declined", "llm_parse_error", "not_simulable_action",
             "physics_failure", "budget_exhausted"]
FAILS = [c for c in LOOP_CATS if c not in ("success", "no_failure")]


def round_category(r):
    st = r["status"]
    if st == "ran":
        return "success" if r.get("success") else "physics_failure"
    if st in ("not_buildable", "llm_parse_error"):
        return "llm_parse_error"
    if st == "not_simulable":
        return "not_simulable_action"
    return st


def loop_category(l, rr):
    ts = l["terminal_status"]
    if ts == "success":
        return "success"
    if ts == "no_failure":
        return "no_failure"
    if ts == "not_attempted":
        return "declined"
    if ts != "budget_exhausted":
        return ts
    cats = {round_category(r) for r in rr if r["round"] > 0}
    for c in ("physics_failure", "llm_parse_error", "not_simulable_action"):
        if cats == {c}:
            return c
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

COLS = ["scenario", "line", "family", "fault_type", "base_tree", "reused_from", "simulable",
        "part", "condition", "leg_or_mode", "policy", "repeat", "runtime_faults",
        "clean_nodes", "faulted_nodes", "final_nodes", "fault_edit_size", "repair_edit_size",
        "final_identical_to_clean", "final_equivalent_to_clean", "tree_class", "sidestep",
        "world_modifying", "regression", "repair_class", "difference_from_clean",
        "root_cause_diagnosed", "diagnosis_correct", "round1_diagnosis_correct",
        "final_diagnosis_correct", "diagnosis_by_round", "remedy_summary", "symbolic_outcome",
        "symbolic_goal", "symbolic_failing_node",
        "n_runs", "valid_runs", "invalid_runs", "not_simulable_runs", "successes", "success_rate",
        "completion_mean", "completion_min", "completion_max",
        "failure_class_mode", "failure_classes_all", "deciding_precondition_mode",
        "deciding_preconditions_all", "failing_node_mode", "ticks_mean", "sim_seconds_mean",
        "tick_at_failure_mean", "sim_s_at_failure_mean",
        "terminal_status", "failure_category", "rounds_used", "first_success_round",
        "rounds_success", "rounds_physics_failure", "rounds_parse_error", "rounds_not_simulable",
        "rounds_declined", "rounds_not_buildable",
        "policy_inputs_diverged", "first_divergent_round",
        "llm_api_calls", "llm_tokens", "llm_latency_s", "llm_fingerprints", "wall_s",
        "sim_seconds_loop", "cache_hits",
        "clean_successes", "clean_valid", "faulted_successes", "faulted_valid",
        "fisher_p_vs_clean", "fisher_p_vs_faulted", "fisher_p_vs_clean_holm", "fisher_p_vs_faulted_holm",
        "agrees_with_symbolic", "agree_seeds", "agree_valid_seeds",
        "status_note", "link_trees", "link_video", "link_contact_sheet", "link_raw_rows"]


def build_master(D):
    rows = []
    scen = {s["scenario"]: s for s in D["scen"]}
    order = E.plan()["order"]
    loops_by = defaultdict(list)
    for l in D["loops"]:
        loops_by[(l["scenario"], l["mode"], l["policy"])].append(l)
    rounds_by = defaultdict(list)
    for r in D["rounds"]:
        rounds_by[(r["scenario"], r["mode"], r["policy"], r["repeat"])].append(r)
    final_by = defaultdict(list)
    for r in D["final"]:
        final_by[(r["scenario"], r["mode"], r["policy"], r["repeat"])].append(r)
    for sid in order:
        s = scen[sid]
        nk = len(s["checklist"])
        clean = [r for r in D["clean"] if sid in r["applies_to"]]
        faulted = [r for r in D["faulted"] if r["scenario"] == sid]
        cst, fst = runs_stats(clean, nk), runs_stats(faulted, nk)
        base = {"scenario": sid, "line": s["line"], "family": s["family"], "fault_type": s["fault_type"],
                "base_tree": s["base_tree"], "runtime_faults": s["runtime_faults"],
                "reused_from": s["reused_from"] or "none (new in TL-B54)",
                "simulable": "y" if s["simulable"] else f"n: {s['not_simulable_reason']}",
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

        def agree(sym, runs):
            a, k, n = agreement(sym, runs)
            return {"agrees_with_symbolic": a, "agree_seeds": k, "agree_valid_seeds": n}
        rows.append({**base, "part": "replay", "condition": "replay/clean", "leg_or_mode": "clean",
                     "policy": NA + ": replay", "repeat": NA + ": replay",
                     "final_nodes": s["clean_nodes"], "repair_edit_size": NA + ": clean leg",
                     "final_identical_to_clean": "y", "final_equivalent_to_clean": NA + ": clean leg",
                     "tree_class": "identical_to_clean", "sidestep": NA + ": clean leg",
                     "world_modifying": "n", "regression": NA + ": clean leg",
                     "repair_class": NA + ": clean leg", "difference_from_clean": "identical",
                     "root_cause_diagnosed": NA + ": clean leg", "diagnosis_correct": NA + ": clean leg",
                     "remedy_summary": NA + ": clean leg",
                     "symbolic_outcome": "symbolic clean run reaches the goal", "symbolic_goal": True,
                     "symbolic_failing_node": NA + ": clean leg",
                     **cst, **comps(cst), **agree(True, clean),
                     "status_note": f"clean leg run once per clean group (rep {s['clean_rep']})",
                     "link_video": f"scenarios/{sid}/media/clean.mp4",
                     "link_raw_rows": f"raw/clean/rollouts.jsonl (applies_to contains {sid})"})
        ns = not s["simulable"]
        nsr = f"not_simulable: {s['not_simulable_reason']}"
        rows.append({**base, "part": "replay", "condition": "replay/faulted", "leg_or_mode": "faulted",
                     "policy": NA + ": replay", "repeat": NA + ": replay",
                     "final_nodes": s["faulted_nodes"], "repair_edit_size": NA + ": faulted leg",
                     "final_identical_to_clean": "n" if s["fault_edit_size"] else "y",
                     "final_equivalent_to_clean": NA + ": faulted leg",
                     "tree_class": NA + ": faulted leg", "sidestep": NA + ": faulted leg",
                     "world_modifying": "n", "regression": NA + ": faulted leg",
                     "repair_class": NA + ": faulted leg", "difference_from_clean": NA + ": faulted leg",
                     "root_cause_diagnosed": s["canonical_diagnosis"],
                     "diagnosis_correct": "y" if s["canonical_strict_bucket"] == "CORRECT" else "n",
                     "remedy_summary": NA + ": faulted leg",
                     "symbolic_outcome": f"symbolic faulted run: {s['symbolic_faulted_result']} at "
                                         f"{s['symbolic_faulted_node']}",
                     "symbolic_goal": s["symbolic_faulted_goal"],
                     "symbolic_failing_node": s["symbolic_faulted_node"],
                     **fst, **comps(fst), **agree(s["symbolic_faulted_goal"], faulted),
                     "status_note": nsr if ns else f"canonical strict bucket {s['canonical_strict_bucket']}",
                     "link_video": NA + ": not simulable" if ns else f"scenarios/{sid}/media/faulted.mp4",
                     "link_raw_rows": f"raw/faulted/rollouts.jsonl (scenario={sid})"})
        fcomp = fst["completion_mean"]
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
            reg = (NA + ": not simulable" if ns else
                   ("y" if (st["completion_mean"] is not None and fcomp is not None
                            and st["completion_mean"] < fcomp) else "n"))
            rows.append({**common, "final_nodes": ar["final_nodes"], "repair_edit_size": ar["repair_edit_size"],
                         "final_identical_to_clean": "y" if ar["tree_class"] == "identical_to_clean" else "n",
                         "final_equivalent_to_clean": ("n/a: identical" if ar["tree_class"] == "identical_to_clean"
                                                       else (NA + ": not simulable" if ns else ("y" if eq else "n"))),
                         "tree_class": ar["tree_class"], "sidestep": ar["sidestep"],
                         "world_modifying": "y" if ar["world_modifying"] else "n", "regression": reg,
                         "repair_class": ar["repair_class"], "difference_from_clean": ar["difference_from_clean"],
                         "root_cause_diagnosed": ar["diagnosis"],
                         "diagnosis_correct": "y" if ar["strict_bucket"] == "CORRECT" else "n",
                         "remedy_summary": ar["edit_kind"] or "model proposal",
                         "symbolic_outcome": f"{ar['verdict']} (symbolic faulted replay goal="
                                             f"{ar['symbolic_goal']}, V3 addressed={ar['symbolic_v3_addressed']})",
                         "symbolic_goal": ar["symbolic_goal"],
                         "symbolic_failing_node": NA + ": repaired tree",
                         **st, **comps(st), **agree(ar["symbolic_goal"], runs),
                         "status_note": nsr if ns else f"deployed ({ar['verdict']})",
                         "link_video": NA + ": not simulable" if ns else f"scenarios/{sid}/media/repaired_{a}.mp4",
                         "link_raw_rows": f"raw/repaired/rollouts.jsonl (scenario={sid}, arm={a})"})
        for m in MODES:
            for p in POLICIES:
                group = sorted(loops_by.get((sid, m, p), []), key=lambda l: l["repeat"])
                if ns:
                    why = f"not_simulable: no loop ({s['not_simulable_reason']})"
                    common = {**base, "part": "loop", "condition": f"loop/{m}/{p}/not_simulable",
                              "leg_or_mode": m, "policy": p, "repeat": NA + ": not simulable"}
                    rows.append({**common, **{c: why for c in COLS if c not in common and c not in base},
                                 "terminal_status": "not_simulable", "failure_category": "not_simulable",
                                 "status_note": why})
                    continue
                agg = []
                for l in group:
                    k = (sid, m, p, l["repeat"])
                    fe = final_by.get(k, [])
                    for r in fe:
                        r["completion"] = (r["completion_done"] / nk) if nk else 1.0
                    agg += fe
                    rr = sorted(rounds_by.get(k, []), key=lambda r: r["round"])
                    ran = [r for r in rr if r["round"] > 0 and r["status"] == "ran"]
                    lastp = ran[-1] if ran else None
                    st = runs_stats(fe, nk)
                    if l["terminal_status"] == "no_failure":
                        sym_goal = s["symbolic_faulted_goal"]
                    else:
                        sym_goal = None if lastp is None else bool(lastp.get("symbolic_replay_goal_ok"))
                    no_final = l["final_tree"] is None
                    na_final = NA + f": no final tree ({l['terminal_status']} at round {l.get('declined_round')})"
                    eq = (not no_final) and st["successes"] == st["n_runs"] > 0 and cst["successes"] == cst["valid_runs"]
                    ld = l["dir"]
                    cats = Counter(round_category(r) for r in rr if r["round"] > 0)
                    rows.append({**base, "part": "loop", "condition": f"loop/{m}/{p}/rep{l['repeat']}",
                                 "leg_or_mode": m, "policy": p, "repeat": str(l["repeat"]),
                                 "reused_from": l["reused_from"] or "none (new in TL-B54)",
                                 "final_nodes": na_final if no_final else l["final_nodes"],
                                 "repair_edit_size": na_final if no_final else l["repair_edit_size"],
                                 "final_identical_to_clean": na_final if no_final else
                                 ("y" if l["final_identical_to_clean"] else "n"),
                                 "final_equivalent_to_clean": na_final if no_final else
                                 ("n/a: identical" if l["final_identical_to_clean"] else ("y" if eq else "n")),
                                 "tree_class": na_final if no_final else l["final_tree_class"],
                                 "sidestep": na_final if no_final else l["final_sidestep"],
                                 "world_modifying": na_final if no_final else ("y" if l["final_world_modified"] else "n"),
                                 "regression": "y" if l["regression"] else "n",
                                 "repair_class": na_final if no_final else l["final_repair_class"],
                                 "difference_from_clean": na_final if no_final else l["final_difference_from_clean"],
                                 "root_cause_diagnosed": l["final_diagnosis"] or NA + ": no BTCause round",
                                 "diagnosis_correct": NA + ": see round1/final" if l["round1_strict"] else NA + ": no BTCause round",
                                 "round1_diagnosis_correct": ("y" if l["round1_strict"] == "CORRECT" else "n")
                                 if l["round1_strict"] else NA + ": no BTCause round",
                                 "final_diagnosis_correct": ("y" if l["final_strict"] == "CORRECT" else "n")
                                 if l["final_strict"] else NA + ": no BTCause round",
                                 "diagnosis_by_round": " ".join(str(x) for x in l["strict_by_round"]) or NA + ": no BTCause round",
                                 "remedy_summary": (f"{lastp.get('proposal_source')}: {lastp.get('edit_kind') or ''} "
                                                    f"{lastp.get('edit_summary')}") if lastp else NA + ": no proposal ran",
                                 "symbolic_outcome": (f"final proposal symbolic verdict {lastp.get('symbolic_verdict')}"
                                                      if lastp else ("symbolic faulted run" if l["terminal_status"] == "no_failure"
                                                                     else NA + ": no proposal ran")),
                                 "symbolic_goal": sym_goal if sym_goal is not None else NA + ": no proposal ran",
                                 "symbolic_failing_node": NA + ": loop",
                                 **(st if not no_final else {k2: na_final for k2 in st}),
                                 **(comps(st) if not no_final else {"fisher_p_vs_clean": na_final,
                                                                    "fisher_p_vs_faulted": na_final}),
                                 **(agree(sym_goal, fe) if (sym_goal is not None and not no_final) else
                                    {"agrees_with_symbolic": NA + ": no proposal ran", "agree_seeds": NA,
                                     "agree_valid_seeds": NA}),
                                 "terminal_status": l["terminal_status"], "rounds_used": l["rounds_used"],
                                 "first_success_round": l["first_success_round"] if l["first_success_round"]
                                 else NA + ": no successful round",
                                 "rounds_success": cats.get("success", 0),
                                 "rounds_physics_failure": cats.get("physics_failure", 0),
                                 "rounds_parse_error": cats.get("llm_parse_error", 0),
                                 "rounds_not_simulable": cats.get("not_simulable_action", 0),
                                 "rounds_declined": cats.get("declined", 0),
                                 "rounds_not_buildable": sum(r["status"] == "not_buildable" for r in rr),
                                 "llm_api_calls": l["llm_api_calls"], "llm_tokens": l["llm_tokens"],
                                 "llm_latency_s": round(l["llm_latency_ms"] / 1000.0, 3),
                                 "llm_fingerprints": "; ".join(l["llm_fingerprints"]) or NA + ": no model call",
                                 "wall_s": l["loop_wall_s"], "sim_seconds_loop": round(l["sim_seconds_rounds"], 3),
                                 "cache_hits": l["cache_hits_rounds"] + l["cache_hits_final"],
                                 "failure_category": loop_category(l, rr),
                                 "policy_inputs_diverged": "y" if divergent_round(p, rr) else "n",
                                 "first_divergent_round": divergent_round(p, rr) or NA + ": inputs never diverged",
                                 "status_note": f"{l['terminal_status']}; final tree {l['final_tree'] or 'none'}",
                                 "link_video": (ld.replace("loop/", "loop_media/", 1) + "/loop.mp4"
                                                if (m == "det" or l["repeat"] == 1) else NA + ": media for repeat 1 only"),
                                 "link_raw_rows": f"raw/loop/loops.jsonl+rounds.jsonl+final_eval.jsonl (scenario={sid}, "
                                                  f"mode={m}, policy={p}, repeat={l['repeat']}); {ld}/"})
                if m in ("llm", "hybrid") and group:
                    st = runs_stats(agg, nk)
                    ts = Counter(l["terminal_status"] for l in group)
                    rrs = {l["repeat"]: rounds_by.get((sid, m, p, l["repeat"]), []) for l in group}
                    rc = Counter(round_category(r) for l in group for r in rrs[l["repeat"]] if r["round"] > 0)
                    rows.append({**base, "part": "loop", "condition": f"loop/{m}/{p}/all", "leg_or_mode": m,
                                 "policy": p, "repeat": f"all ({len(group)})",
                                 "reused_from": group[0]["reused_from"] or "none (new in TL-B54)",
                                 "final_nodes": "; ".join(str(l["final_nodes"]) for l in group),
                                 "repair_edit_size": "; ".join(str(l["repair_edit_size"]) for l in group),
                                 "final_identical_to_clean": f"{sum(bool(l['final_identical_to_clean']) for l in group)}/{len(group)}",
                                 "final_equivalent_to_clean": NA + ": see per-repeat rows",
                                 "tree_class": "; ".join(str(l["final_tree_class"]) for l in group),
                                 "sidestep": "; ".join(str(l["final_sidestep"]) for l in group),
                                 "world_modifying": f"{sum(bool(l['final_world_modified']) for l in group)}/{len(group)}",
                                 "regression": f"{sum(bool(l['regression']) for l in group)}/{len(group)}",
                                 "repair_class": "; ".join(str(l["final_repair_class"]) for l in group),
                                 "difference_from_clean": NA + ": see per-repeat rows",
                                 "root_cause_diagnosed": "; ".join(str(l["final_diagnosis"]) for l in group),
                                 "diagnosis_correct": NA + ": see round1/final",
                                 "round1_diagnosis_correct": f"{sum(l['round1_strict'] == 'CORRECT' for l in group)}/{len(group)}",
                                 "final_diagnosis_correct": f"{sum(l['final_strict'] == 'CORRECT' for l in group)}/{len(group)}",
                                 "diagnosis_by_round": NA + ": see per-repeat rows",
                                 "remedy_summary": NA + ": see per-repeat rows",
                                 "symbolic_outcome": NA + ": see per-repeat rows",
                                 "symbolic_goal": NA + ": see per-repeat rows",
                                 "symbolic_failing_node": NA + ": loop",
                                 **st, **comps(st),
                                 "agrees_with_symbolic": NA + ": see per-repeat rows",
                                 "agree_seeds": NA + ": see per-repeat rows", "agree_valid_seeds": NA + ": see per-repeat rows",
                                 "terminal_status": "; ".join(f"{k} {v}/{len(group)}" for k, v in sorted(ts.items())),
                                 "failure_category": "; ".join(f"{c} {n}/{len(group)}" for c, n in sorted(Counter(
                                     loop_category(l, rrs[l["repeat"]]) for l in group).items())),
                                 "rounds_used": round(stat.mean(l["rounds_used"] for l in group), 3),
                                 "first_success_round": "; ".join(str(l["first_success_round"]) for l in group),
                                 "rounds_success": rc.get("success", 0),
                                 "rounds_physics_failure": rc.get("physics_failure", 0),
                                 "rounds_parse_error": rc.get("llm_parse_error", 0),
                                 "rounds_not_simulable": rc.get("not_simulable_action", 0),
                                 "rounds_declined": rc.get("declined", 0),
                                 "rounds_not_buildable": sum(r["status"] == "not_buildable" for l in group for r in rrs[l["repeat"]]),
                                 "llm_api_calls": sum(l["llm_api_calls"] for l in group),
                                 "llm_tokens": sum(l["llm_tokens"] for l in group),
                                 "llm_latency_s": round(sum(l["llm_latency_ms"] for l in group) / 1000.0, 3),
                                 "llm_fingerprints": "; ".join(sorted({f for l in group for f in l["llm_fingerprints"]})) or NA + ": no model call",
                                 "wall_s": round(sum(l["loop_wall_s"] for l in group), 2),
                                 "sim_seconds_loop": round(sum(l["sim_seconds_rounds"] for l in group), 3),
                                 "cache_hits": sum(l["cache_hits_rounds"] + l["cache_hits_final"] for l in group),
                                 "policy_inputs_diverged": f"{sum(bool(divergent_round(p, rrs[l['repeat']])) for l in group)}/{len(group)}",
                                 "first_divergent_round": "; ".join(str(divergent_round(p, rrs[l["repeat"]]) or "-") for l in group),
                                 "status_note": f"{len(group)} repeats aggregated (they share a scenario: not independent)",
                                 "link_video": f"loop_media/{sid}/{m}/{p}/rep1/loop.mp4",
                                 "link_raw_rows": f"raw/loop/loops.jsonl+rounds.jsonl+final_eval.jsonl (scenario={sid}, "
                                                  f"mode={m}, policy={p})"})
    holm(rows)
    for r in rows:
        for c in COLS:
            v = r.get(c)
            if v is None or v == "":
                r[c] = _reason(r, c)
    return rows


def _reason(r, c):
    if c in ("terminal_status", "rounds_used", "first_success_round", "llm_api_calls", "llm_tokens",
             "llm_latency_s", "wall_s", "sim_seconds_loop", "rounds_not_buildable", "rounds_not_simulable",
             "llm_fingerprints", "failure_category", "rounds_physics_failure", "rounds_parse_error",
             "rounds_declined", "rounds_success", "policy_inputs_diverged", "first_divergent_round",
             "cache_hits", "diagnosis_by_round") and r["part"] == "replay":
        return NA + ": replay"
    if c in ("round1_diagnosis_correct", "final_diagnosis_correct") and r["part"] == "replay":
        return NA + ": replay (one diagnosis)"
    if c.startswith("deciding_precondition") and (num(r.get("successes")) or 0) < (num(r.get("valid_runs")) or 0):
        return NA + ": no failing action (a condition failed or the horizon was reached)"
    if c.startswith("failure_class") or c.startswith("deciding_precondition") or c in (
            "failing_node_mode", "tick_at_failure_mean", "sim_s_at_failure_mean"):
        return NA + ": no failing run"
    if c == "success_rate":
        return NA + ": no valid runs"
    if c in ("completion_mean", "completion_min", "completion_max", "ticks_mean", "sim_seconds_mean"):
        return NA + ": no run in physics"
    if c in ("agrees_with_symbolic", "agree_seeds", "agree_valid_seeds"):
        return NA + ": no symbolic outcome or no valid run"
    if c == "sidestep":
        return "not_evaluated"
    return NA + ": not recorded"


# ------------------------------------------------------------------ writers

def _cell(v):
    if isinstance(v, bool):
        return "y" if v else "n"
    if isinstance(v, float):
        return f"{v:.6g}"
    return "" if v is None else str(v)


def write_table(name, rows, cols=None, title=None):
    AN.mkdir(parents=True, exist_ok=True)
    cols = cols or list(dict.fromkeys(k for r in rows for k in r))
    with (AN / f"{name}.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: _cell(r.get(c)) for c in cols})
    md = [f"# {title or name}", "", "| " + " | ".join(cols) + " |", "|" + " --- |" * len(cols)]
    for r in rows:
        md.append("| " + " | ".join(_cell(r.get(c)).replace("|", "\\|").replace("\n", " ") for c in cols) + " |")
    (AN / f"{name}.md").write_text("\n".join(md) + "\n")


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

def attempted(r):
    return num(r["n_runs"]) is not None


def sv(rows):
    s = sum(num(r["successes"]) or 0 for r in rows if attempted(r))
    v = sum(num(r["valid_runs"]) or 0 for r in rows if attempted(r))
    return s, v


def manifests(c, f):
    cs, cv, fs, fv = num(c["successes"]), num(c["valid_runs"]), num(f["successes"]), num(f["valid_runs"])
    if not fv or not cv:
        return NA + ": no valid runs"
    if fs == 0 and cs == cv:
        return "y"
    if fs / fv < cs / cv:
        return "partial"
    return "n"


def pooled(rows, cond, *refs, cls=None, groups=None):
    """Pool successes over the rows of `cond` (one condition or a list), by
    line (or by `groups` = (column, values)) and pooled. `cls` keeps only
    repaired rows of that repair_class ("all" = no filter). Each reference is
    pooled over the same scenarios, so the comparison stays paired."""
    conds = [cond] if isinstance(cond, str) else list(cond)
    gcol, gvals = groups or ("line", C.LINES)
    out = []
    for g in list(gvals) + ["pooled"]:
        sub = [r for r in rows if r["condition"] in conds and (g == "pooled" or r[gcol] == g)
               and attempted(r) and (num(r["valid_runs"]) or 0) + (num(r["invalid_runs"]) or 0) > 0
               and (cls in (None, "all") or r["repair_class"] == cls)]
        s, v = sv(sub)
        row = {"group_by": gcol if g != "pooled" else "pooled", "group": g, "condition": "+".join(conds),
               "legs": len(sub), "successes": s, "valid": v}
        for ref in refs:
            refrow = {r["scenario"]: r for r in rows if r["condition"] == ref}
            rs, rv = sv([refrow[x["scenario"]] for x in sub])
            nm = ref.split("/")[-1]
            row[f"{nm}_successes"], row[f"{nm}_valid"] = rs, rv
            row[f"p_vs_{nm}"] = fmt_p(fisher(s, v, rs, rv))
        out.append(row)
    return out


def mdd(n1, n2, alpha=0.05, power=0.8, p0=None):
    """Smallest difference in success proportion a two-sided Fisher test at
    `alpha` detects with `power`, for group sizes n1, n2, by exact enumeration
    around the pooled rate p0 (rates p0 -/+ d/2, clipped to [0, 1])."""
    import numpy as np
    if not n1 or not n2:
        return None
    if (n1, n2, alpha) not in _REJECT:
        _REJECT[(n1, n2, alpha)] = np.array(
            [[fisher_exact([[a, n1 - a], [b, n2 - b]])[1] <= alpha for b in range(n2 + 1)]
             for a in range(n1 + 1)], dtype=float)
    reject = _REJECT[(n1, n2, alpha)]
    p0 = 0.5 if p0 is None else p0
    for k in range(1, 101):
        d = k / 100
        pa, pb = max(0.0, p0 - d / 2), min(1.0, p0 + d / 2)
        if pb - pa < d - 1e-9:
            pa, pb = (0.0, d) if p0 - d / 2 < 0 else (1.0 - d, 1.0)
        fa = binom.pmf(np.arange(n1 + 1), n1, pa)
        fb = binom.pmf(np.arange(n2 + 1), n2, pb)
        if float(fa @ reject @ fb) >= power:
            return d
    return None


_REJECT: dict = {}


def mdd_sentence(n1, n2, s1, s2, what):
    p0 = (s1 + s2) / (n1 + n2) if (n1 + n2) else None
    d = mdd(n1, n2, p0=p0)
    if d is None:
        return (f"With {n1} vs {n2} {what}, no difference in success proportion up to 100 points is "
                "detectable with 80% power by a two-sided Fisher test at 0.05.")
    return (f"With {n1} vs {n2} {what} (pooled success rate {p0:.2f}), the smallest difference in success "
            f"proportion a two-sided Fisher test at 0.05 detects with 80% power is {round(d * 100)} "
            "percentage points; a smaller real difference would likely go undetected.")


def derived(M, D):
    T = {}
    rep = [r for r in M if r["part"] == "replay"]
    lp = [r for r in M if r["part"] == "loop" and r["repeat"].isdigit()]
    by = {(r["scenario"], r["condition"]): r for r in M}
    order = E.plan()["order"]
    succ = lambda r: r["terminal_status"] == "success"

    def cat_counts(ss):
        c = Counter(r["failure_category"] for r in ss)
        return {k: c.get(k, 0) for k in LOOP_CATS}

    def cat_txt(ss):
        c = Counter(r["failure_category"] for r in ss)
        return "; ".join(f"{k} {c[k]}" for k in LOOP_CATS if c.get(k)) or "none"

    # 2. coverage, line x family (cells) and per scenario
    cov, covs = [], []
    for fam in C.FAMILIES:
        for ln in C.LINES:
            ss = [s for s in order if by[(s, "replay/clean")]["family"] == fam and by[(s, "replay/clean")]["line"] == ln]
            rr = [r for r in rep if r["scenario"] in ss]
            nv = sum(num(r["valid_runs"]) or 0 for r in rr if attempted(r))
            nn = sum(num(r["n_runs"]) or 0 for r in rr if attempted(r))
            man = Counter(manifests(by[(s, "replay/clean")], by[(s, "replay/faulted")]) for s in ss)
            row = {"family": fam, "line": ln, "scenarios": len(ss), "scenario_ids": ", ".join(ss),
                   "simulable": sum(by[(s, "replay/clean")]["simulable"] == "y" for s in ss),
                   "reused_from_tlb": sum(by[(s, "replay/clean")]["reused_from"] == E.REUSED_FROM for s in ss),
                   "valid": f"{nv}/{nn}",
                   "clean_success": "{}/{}".format(*sv([by[(s, "replay/clean")] for s in ss])),
                   "fault_manifests": "; ".join(f"{k} {v}" for k, v in sorted(man.items()))}
            for a in ARMS:
                ar = [by[(s, f"replay/{a}")] for s in ss]
                dep = [r for r in ar if attempted(r)]
                row[f"replay_{a}"] = "{}/{}".format(*sv(dep)) + f" ({len(dep)} deployed)"
            for m in MODES:
                for p in POLICIES:
                    ll = [r for r in lp if r["scenario"] in ss and r["leg_or_mode"] == m and r["policy"] == p]
                    row[f"loop_{m}_{p}"] = f"{sum(map(succ, ll))}/{len(ll)}"
            cov.append(row)
            for s in ss:
                c, f = by[(s, "replay/clean")], by[(s, "replay/faulted")]
                r2 = {"family": fam, "line": ln, "scenario": s, "simulable": c["simulable"],
                      "reused_from": c["reused_from"],
                      "clean_success": f"{c['successes']}/{c['valid_runs']}",
                      "faulted_success": f"{f['successes']}/{f['valid_runs']}" if f["simulable"] == "y" else "not_simulable",
                      "fault_manifests": manifests(c, f) if c["simulable"] == "y" else "not_simulable"}
                for a in ARMS:
                    x = by[(s, f"replay/{a}")]
                    r2[f"replay_{a}"] = (f"{x['successes']}/{x['valid_runs']} [{x['repair_class']}]"
                                         if attempted(x) and c["simulable"] == "y" else
                                         ("not_simulable" if attempted(x) else "not_attempted"))
                for m in MODES:
                    for p in POLICIES:
                        ll = [r for r in lp if r["scenario"] == s and r["leg_or_mode"] == m and r["policy"] == p]
                        r2[f"loop_{m}_{p}"] = f"{sum(map(succ, ll))}/{len(ll)}" if ll else "not_simulable"
                covs.append(r2)
    T["T2_coverage_line_x_family"] = cov
    T["T2b_coverage_per_scenario"] = covs
    # 3. replay per scenario x leg; totals by repair class and arm
    T["T3_replay_per_scenario_leg"] = [{k: r[k] for k in (
        "scenario", "line", "family", "condition", "reused_from", "tree_class", "sidestep", "world_modifying",
        "regression", "repair_class", "successes", "valid_runs", "invalid_runs", "not_simulable_runs",
        "completion_mean", "completion_min", "completion_max", "failure_classes_all",
        "deciding_precondition_mode", "failing_node_mode", "ticks_mean", "sim_seconds_mean",
        "tick_at_failure_mean", "fisher_p_vs_clean", "fisher_p_vs_faulted")} for r in rep]
    t3b = []
    for a in ARMS + ["all"]:
        conds = [f"replay/{x}" for x in (ARMS if a == "all" else [a])]
        for cls in ["all"] + CLASSES:
            t3b += [{"arm": a, "repair_class": cls, **x}
                    for x in pooled(rep, conds, "replay/faulted", "replay/clean", cls=cls)]
    T["T3b_replay_by_repair_class"] = t3b
    T["T3c_non_identical_repairs"] = [{
        "scenario": r["scenario"], "line": r["line"], "family": r["family"], "fault_type": r["fault_type"],
        "arm": r["leg_or_mode"], "repair_class": r["repair_class"], "tree_class": r["tree_class"],
        "difference_from_clean": r["difference_from_clean"], "sidestep": r["sidestep"],
        "world_modifying": r["world_modifying"], "regression": r["regression"],
        "symbolic_outcome": r["symbolic_outcome"], "remedy": r["remedy_summary"],
        "repair_edit_size": r["repair_edit_size"], "equivalent_to_clean": r["final_equivalent_to_clean"],
        "diagnosis_correct": r["diagnosis_correct"], "repaired": f"{r['successes']}/{r['valid_runs']}",
        "p_vs_faulted": r["fisher_p_vs_faulted"], "p_vs_clean": r["fisher_p_vs_clean"],
        "agrees_with_symbolic": r["agrees_with_symbolic"]}
        for r in rep if r["leg_or_mode"] in ARMS and attempted(r) and r["repair_class"] != "identical_to_clean"]
    # 4. fault manifestation (MASTER + the manifest-node check, raw/meta/manifest_check.jsonl)
    mc = defaultdict(list)
    for x in D["manifest"]:
        mc[x["scenario"]].append(x)
    t4 = []
    for s in order:
        c, f = by[(s, "replay/clean")], by[(s, "replay/faulted")]
        if f["simulable"] != "y":
            t4.append({"scenario": s, "line": f["line"], "family": f["family"], "fault_type": f["fault_type"],
                       "manifestation_rule": NA, "clean": f"{c['successes']}/{c['valid_runs']}",
                       "faulted": "not_simulable", "manifests": "not_simulable",
                       "flag": f"not simulable: {f['simulable'][3:]}", "explanation": f["simulable"][3:]})
            continue
        ms = [x for x in mc[s] if x.get("valid") and not x.get("success")]
        vis = sum(bool(x["manifest_visited"]) for x in ms)
        mf = sum(bool(x["manifest_failed"]) for x in ms)
        man = manifests(c, f)
        same = str(f["failing_node_mode"]) == str(f["symbolic_failing_node"])
        flags, expl = [], []
        if man != "y":
            flags.append(f"fault manifests: {man}")
            expl.append(f"faulted succeeds on {f['successes']}/{f['valid_runs']} valid seeds "
                        f"(failure classes: {f['failure_classes_all']})")
        if ms and vis < len(ms):
            flags.append("fails without reaching the manifest node")
            expl.append(f"{len(ms) - vis} failing runs never visit {mc[s][0]['manifest_node_name']}")
        if not same and ms:
            flags.append("fails elsewhere than the symbolic run")
            expl.append(f"physics fails at {f['failing_node_mode']} ({f['failure_class_mode']}, deciding "
                        f"{f['deciding_precondition_mode']}); symbolic at {f['symbolic_failing_node']}")
        t4.append({"scenario": s, "line": f["line"], "family": f["family"], "fault_type": f["fault_type"],
                   "manifestation_rule": mc[s][0]["manifestation_rule"] if mc[s] else NA,
                   "manifest_node": mc[s][0]["manifest_node_name"] if mc[s] else NA,
                   "clean": f"{c['successes']}/{c['valid_runs']}", "faulted": f"{f['successes']}/{f['valid_runs']}",
                   "fisher_p": f["fisher_p_vs_clean"], "manifests": man,
                   "failing_runs": len(ms), "failing_reach_manifest_node": vis, "failing_manifest_node_failure": mf,
                   "fails_for_predicted_reason": ("y" if ms and vis == len(ms) else ("partial" if vis else "n"))
                   if ms else NA + ": no failing run",
                   "physics_failure_class": f["failure_class_mode"], "physics_failing_node": f["failing_node_mode"],
                   "deciding_precondition": f["deciding_precondition_mode"],
                   "symbolic_failing_node": f["symbolic_failing_node"],
                   "same_failing_node_as_symbolic": "y" if same else "n",
                   "flag": "; ".join(flags), "explanation": "; ".join(expl)})
    T["T4_fault_manifestation"] = t4
    T["T4b_fault_manifestation_pooled"] = (
        pooled(rep, "replay/faulted", "replay/clean") +
        [x for x in pooled(rep, "replay/faulted", "replay/clean", groups=("family", C.FAMILIES))
         if x["group"] != "pooled"])
    # 5. closed loop
    T["T5a_loop_per_scenario"] = [{
        "scenario": r["scenario"], "line": r["line"], "family": r["family"], "mode": r["leg_or_mode"],
        "policy": r["policy"], "repeats": r["repeat"], "reused_from": r["reused_from"],
        "terminal_status": r["terminal_status"], "failure_category": r["failure_category"],
        "rounds_used": r["rounds_used"], "first_success_round": r["first_success_round"],
        "final_eval": f"{r['successes']}/{r['valid_runs']}" if num(r["n_runs"]) is not None else r["successes"],
        "round1_correct": r["round1_diagnosis_correct"], "final_correct": r["final_diagnosis_correct"],
        "repair_class": r["repair_class"], "regression": r["regression"]}
        for r in M if r["part"] == "loop" and (r["repeat"].startswith("all") or
                                                (r["leg_or_mode"] == "det" and r["repeat"].isdigit())
                                                or r["terminal_status"] == "not_simulable")]
    T["T5b_loop_per_repeat"] = [{
        "scenario": r["scenario"], "line": r["line"], "family": r["family"], "mode": r["leg_or_mode"],
        "policy": r["policy"], "repeat": r["repeat"], "reused_from": r["reused_from"],
        "terminal_status": r["terminal_status"], "failure_category": r["failure_category"],
        "rounds_used": r["rounds_used"], "first_success_round": r["first_success_round"],
        "rounds_physics_failure": r["rounds_physics_failure"], "rounds_parse_error": r["rounds_parse_error"],
        "rounds_not_simulable": r["rounds_not_simulable"], "rounds_declined": r["rounds_declined"],
        "final_eval": f"{r['successes']}/{r['valid_runs']}" if num(r["n_runs"]) is not None else r["successes"],
        "diagnosis_by_round": r["diagnosis_by_round"], "repair_class": r["repair_class"],
        "remedy": r["remedy_summary"]} for r in lp]
    tot = []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            ev = [r for r in ss if num(r["n_runs"]) is not None]
            tot.append({"mode": m, "policy": p, "loops": len(ss), **cat_counts(ss),
                        "final_eval_successes": sum(num(r["successes"]) for r in ev),
                        "final_eval_valid": sum(num(r["valid_runs"]) for r in ev)})
    T["T5c_loop_totals_by_category"] = tot
    fl = []
    for grp, vals in (("line", C.LINES), ("family", C.FAMILIES)):
        for g in vals:
            for m in MODES:
                for p in POLICIES:
                    ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p and r[grp] == g]
                    fl.append({"group_by": grp, "group": g, "mode": m, "policy": p, "loops": len(ss),
                               "success": sum(map(succ, ss)), **{k: v for k, v in cat_counts(ss).items() if k != "success"}})
    T["T5d_loop_by_line_family"] = fl
    ro = []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            ro.append({"mode": m, "policy": p, "loops": len(ss),
                       "rounds": sum(num(r["rounds_used"]) for r in ss),
                       "success": sum(num(r["rounds_success"]) for r in ss),
                       "physics_failure": sum(num(r["rounds_physics_failure"]) for r in ss),
                       "llm_parse_error": sum(num(r["rounds_parse_error"]) for r in ss),
                       "of_which_not_buildable": sum(num(r["rounds_not_buildable"]) for r in ss),
                       "not_simulable_action": sum(num(r["rounds_not_simulable"]) for r in ss),
                       "declined": sum(num(r["rounds_declined"]) for r in ss)})
    T["T5e_round_outcomes"] = ro
    rq = []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            c = Counter(r["repair_class"] for r in ss)
            rq.append({"mode": m, "policy": p, "loops": len(ss),
                       **{k: c.get(k, 0) for k in CLASSES},
                       "faulted_tree_no_repair_ran": sum(str(r["repair_class"]).startswith("faulted_tree") for r in ss),
                       "no_final_tree": sum(str(r["repair_class"]).startswith(NA) for r in ss),
                       "regression": sum(r["regression"] == "y" for r in ss),
                       "final_equivalent_not_identical": sum(r["final_equivalent_to_clean"] == "y" for r in ss)})
    T["T5f_loop_repair_classes"] = rq
    # 6. root cause vs repair
    xt, wrong_ok, drift = [], [], []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            for which, col in (("round 1", "round1_diagnosis_correct"), ("final round", "final_diagnosis_correct")):
                sc = [r for r in ss if r[col] in ("y", "n")]
                cell = Counter((r[col], succ(r)) for r in sc)
                xt.append({"mode": m, "policy": p, "diagnosis": which, "loops_scored": len(sc),
                           "correct_and_success": cell[("y", True)], "correct_and_failure": cell[("y", False)],
                           "incorrect_and_success": cell[("n", True)], "incorrect_and_failure": cell[("n", False)],
                           "fisher_p": fmt_p(fisher(cell[("y", True)], cell[("y", True)] + cell[("y", False)],
                                                    cell[("n", True)], cell[("n", True)] + cell[("n", False)]))})
            for r in ss:
                if succ(r) and r["final_diagnosis_correct"] == "n":
                    wrong_ok.append({"scenario": r["scenario"], "line": r["line"], "family": r["family"],
                                     "mode": m, "policy": p, "repeat": r["repeat"],
                                     "round1_correct": r["round1_diagnosis_correct"],
                                     "final_correct": r["final_diagnosis_correct"],
                                     "diagnosis": r["root_cause_diagnosed"], "remedy": r["remedy_summary"],
                                     "repair_class": r["repair_class"], "first_success_round": r["first_success_round"]})
                seq = str(r["diagnosis_by_round"]).split()
                if "CORRECT" in seq and any(x != "CORRECT" for x in seq[seq.index("CORRECT") + 1:]):
                    drift.append({"scenario": r["scenario"], "line": r["line"], "family": r["family"],
                                  "mode": m, "policy": p, "repeat": r["repeat"],
                                  "strict_by_round": r["diagnosis_by_round"],
                                  "terminal_status": r["terminal_status"]})
    T["T6a_rootcause_vs_repair"] = xt
    T["T6b_success_without_correct_rootcause"] = wrong_ok or [{"note": "none"}]
    T["T6c_diagnosis_drift"] = drift or [{"note": "no loop's diagnosis moves away from a CORRECT diagnosis"}]
    rc = []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            r1 = [r["round1_diagnosis_correct"] for r in ss if r["round1_diagnosis_correct"] in ("y", "n")]
            fn = [r["final_diagnosis_correct"] for r in ss if r["final_diagnosis_correct"] in ("y", "n")]
            rc.append({"mode": m, "policy": p, "loops": len(ss), "round1_correct": r1.count("y"),
                       "round1_scored": len(r1), "final_correct": fn.count("y"), "final_scored": len(fn)})
    T["T6d_root_cause_correctness"] = rc
    # 7. rounds to success
    rs = []
    for m in MODES:
        for p in POLICIES:
            group = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            xs = [num(r["first_success_round"]) for r in group if succ(r)]
            xs = [x for x in xs if x is not None]
            dist = Counter(xs)
            c = cat_counts(group)
            rs.append({"mode": m, "policy": p, "loops": len(group), "successes": len(xs),
                       "mean_rounds": round(stat.mean(xs), 3) if xs else NA,
                       "median_rounds": stat.median(xs) if xs else NA,
                       **{f"round_{k}": dist.get(k, 0) for k in range(1, 6)},
                       "not_succeeded": len(group) - len(xs), **{k: c[k] for k in FAILS + ["no_failure"]}})
    T["T7_rounds_to_success"] = rs
    # 8. policy A vs B
    dv = []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            d = [r for r in ss if r["policy_inputs_diverged"] == "y"]
            fr = Counter(num(r["first_divergent_round"]) for r in d)
            dv.append({"mode": m, "policy": p, "loops": len(ss),
                       "success_at_round_1": sum(num(r["first_success_round"]) == 1 for r in ss),
                       "declined_at_round_1": sum(r["failure_category"] == "declined" and num(r["rounds_used"]) == 1
                                                  for r in ss),
                       "reached_round_2": sum((num(r["rounds_used"]) or 0) >= 2 for r in ss),
                       "inputs_diverged": len(d),
                       "first_divergent_round": "; ".join(f"round {k}: {v}" for k, v in sorted(fr.items())) or "none",
                       "basis": "observed: a round sent a newer tree / evidence" if p == "B"
                       else "by rule: a round >= 2 followed a round that ran in physics",
                       "success_if_diverged": f"{sum(map(succ, d))}/{len(d)}",
                       "success_if_not_diverged": f"{sum(map(succ, [r for r in ss if r not in d]))}/{len(ss) - len(d)}"})
    T["T8a_policy_divergence"] = dv
    ab = []
    for m in MODES:
        for subset in ("all loops", "loops whose inputs diverged"):
            a = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == "A"]
            b = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == "B"]
            if subset != "all loops":
                a = [r for r in a if r["policy_inputs_diverged"] == "y"]
                b = [r for r in b if r["policy_inputs_diverged"] == "y"]
            sa, sb = sum(map(succ, a)), sum(map(succ, b))
            ca, cb = cat_counts(a), cat_counts(b)
            ab.append({"mode": m, "subset": subset, "A_success": sa, "A_loops": len(a), "B_success": sb,
                       "B_loops": len(b), "fisher_p": fmt_p(fisher(sa, len(a), sb, len(b))),
                       **{f"A_{k}": ca[k] for k in FAILS}, **{f"B_{k}": cb[k] for k in FAILS},
                       "smallest_detectable_difference": mdd_sentence(len(a), len(b), sa, sb, "loops")
                       if a and b else NA + ": no loops"})
    T["T8b_policy_A_vs_B"] = ab
    # 9. mode comparison
    mcmp = []
    for grp, vals in (("pooled", ["pooled"]), ("line", C.LINES), ("family", C.FAMILIES)):
        for g in vals:
            for p in POLICIES + ["both"]:
                for i, m1 in enumerate(MODES):
                    for m2 in MODES[i + 1:]:
                        def sel(m):
                            return [r for r in lp if r["leg_or_mode"] == m and (p == "both" or r["policy"] == p)
                                    and (grp == "pooled" or r[grp] == g)]
                        x, y = sel(m1), sel(m2)
                        sx, sy = sum(map(succ, x)), sum(map(succ, y))
                        mcmp.append({"group_by": grp, "group": g, "policy": p, "mode_1": m1, "success_1": sx,
                                     "loops_1": len(x), "mode_2": m2, "success_2": sy, "loops_2": len(y),
                                     "fisher_p": fmt_p(fisher(sx, len(x), sy, len(y))),
                                     "failures_1": cat_txt([r for r in x if not succ(r)]),
                                     "failures_2": cat_txt([r for r in y if not succ(r)])})
    T["T9_mode_comparison"] = mcmp
    # 10. LLM variance
    var = []
    for m in ("llm", "hybrid"):
        for p in POLICIES:
            for s in order:
                ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p and r["scenario"] == s]
                if not ss:
                    continue
                ts = [r["terminal_status"] for r in ss]
                var.append({"mode": m, "policy": p, "scenario": s, "line": ss[0]["line"], "family": ss[0]["family"],
                            "repeats": len(ss), "reused_from": ss[0]["reused_from"],
                            "terminal_statuses": "; ".join(ts),
                            "failure_categories": "; ".join(r["failure_category"] for r in ss),
                            "unanimous_status": "y" if len(set(ts)) == 1 else "n",
                            "distinct_final_remedies": len({r["remedy_summary"] for r in ss}),
                            "distinct_final_diagnoses": len({r["root_cause_diagnosed"] for r in ss}),
                            "final_successes": "; ".join(str(r["successes"]) for r in ss),
                            "rounds_used": "; ".join(str(r["rounds_used"]) for r in ss)})
    T["T10_llm_variance"] = var
    vs = []
    for m in ("llm", "hybrid"):
        for p in POLICIES:
            ss = [r for r in var if r["mode"] == m and r["policy"] == p]
            vs.append({"mode": m, "policy": p, "scenarios": len(ss),
                       "unanimous_status": sum(r["unanimous_status"] == "y" for r in ss),
                       "one_distinct_remedy": sum(r["distinct_final_remedies"] == 1 for r in ss),
                       "one_distinct_diagnosis": sum(r["distinct_final_diagnoses"] == 1 for r in ss)})
    T["T10b_llm_variance_summary"] = vs
    # 11. physics vs symbolic
    s3l = []
    for s in order:
        c = by[(s, "replay/clean")]
        x = D["s3l1"].get(s, {})
        if c["simulable"] != "y":
            s3l.append({"scenario": s, "line": c["line"], "family": c["family"], "status": "not_simulable",
                        "agree_canonical": NA, "explanation": c["simulable"][3:]})
            continue
        agree = x.get("physics_equals_canonical")
        expl = "" if agree else (
            f"physics diagnosis {(x.get('physics_diagnosis') or {}).get('diagnosis_id')} at "
            f"{(x.get('physics_diagnosis') or {}).get('diagnosed_node')} vs canonical "
            f"{(x.get('canonical') or {}).get('diagnosis_id')} at {(x.get('canonical') or {}).get('node')}; "
            f"physics run: {x.get('physics_result')} after {x.get('physics_ticks')} ticks at {x.get('physics_tip')}; "
            f"symbolic: {x.get('symbolic_result')} after {x.get('symbolic_ticks')} ticks")
        s3l.append({"scenario": s, "line": c["line"], "family": c["family"],
                    "status": x.get("status", "run"), "reused_from": c["reused_from"],
                    "hash_equal": x.get("hash_equal"), "schema_roundtrip_equal": x.get("schema_roundtrip_equal"),
                    "physics_diagnosis": (x.get("physics_diagnosis") or {}).get("diagnosis_id"),
                    "canonical_diagnosis": (x.get("canonical") or {}).get("diagnosis_id"),
                    "physics_strict": (x.get("physics_score") or {}).get("strict"),
                    "agree_canonical": "y" if agree else "n",
                    "agree_fresh_symbolic": "y" if x.get("physics_equals_fresh_symbolic") else "n",
                    "physics_ticks": x.get("physics_ticks"), "symbolic_ticks": x.get("symbolic_ticks"),
                    "explanation": expl})
    T["T11a_physics_vs_symbolic_diagnosis"] = s3l
    T["T11b_physics_vs_symbolic_replay"] = [{
        "scenario": r["scenario"], "line": r["line"], "family": r["family"], "condition": r["condition"],
        "repair_class": r["repair_class"], "symbolic_outcome": r["symbolic_outcome"],
        "symbolic_goal": r["symbolic_goal"],
        "physics": f"{r['successes']}/{r['valid_runs']}" if attempted(r) else r["status_note"],
        "agree_seeds": r["agree_seeds"], "valid_seeds": r["agree_valid_seeds"], "agrees": r["agrees_with_symbolic"],
        "explanation": "" if r["agrees_with_symbolic"] in ("y",) or str(r["agrees_with_symbolic"]).startswith(NA) else
        (f"physics: failure classes {r['failure_classes_all']}, deciding {r['deciding_precondition_mode']}, "
         f"failing node {r['failing_node_mode']}; tree vs clean: {r['difference_from_clean']}")}
        for r in rep if not str(r["status_note"]).startswith("not_attempted")]
    T["T11c_physics_vs_symbolic_loop"] = [{
        "scenario": r["scenario"], "line": r["line"], "family": r["family"], "mode": r["leg_or_mode"],
        "policy": r["policy"], "repeat": r["repeat"], "terminal_status": r["terminal_status"],
        "symbolic_outcome": r["symbolic_outcome"], "symbolic_goal": r["symbolic_goal"],
        "physics_final_eval": f"{r['successes']}/{r['valid_runs']}" if num(r["n_runs"]) is not None else r["successes"],
        "agree_seeds": r["agree_seeds"], "valid_seeds": r["agree_valid_seeds"], "agrees": r["agrees_with_symbolic"],
        "explanation": "" if r["agrees_with_symbolic"] == "y" or str(r["agrees_with_symbolic"]).startswith(NA) else
        (f"physics: failure classes {r['failure_classes_all']}, deciding {r['deciding_precondition_mode']}, "
         f"failing node {r['failing_node_mode']}; final tree vs clean: {r['difference_from_clean']}")} for r in lp]
    sm = []
    for part, rows_, key in (("S3L.1 diagnosis", s3l, "agree_canonical"),
                             ("replay (all valid seeds)", T["T11b_physics_vs_symbolic_replay"], "agrees"),
                             ("closed loop final tree", T["T11c_physics_vs_symbolic_loop"], "agrees")):
        c = Counter("mixed" if str(r[key]).startswith("mixed") else
                    ("n/a" if str(r[key]).startswith(NA) else str(r[key])) for r in rows_)
        sm.append({"part": part, "rows": len(rows_), "agree": c.get("y", 0), "disagree": c.get("n", 0),
                   "mixed": c.get("mixed", 0), "not_applicable": c.get("n/a", 0)})
    T["T11d_physics_vs_symbolic_summary"] = sm
    # 12. cost
    cost = []
    for m in MODES:
        for p in POLICIES:
            ss = [r for r in lp if r["leg_or_mode"] == m and r["policy"] == p]
            fpc = Counter(f for r in ss for f in str(r["llm_fingerprints"]).split("; ") if not f.startswith(NA))
            cost.append({"mode": m, "policy": p, "loops": len(ss),
                         "rounds_total": sum(num(r["rounds_used"]) for r in ss),
                         "sim_seconds_total": round(sum(num(r["sim_seconds_loop"]) for r in ss), 2),
                         "wall_s_total": round(sum(num(r["wall_s"]) or 0 for r in ss), 1),
                         "llm_api_calls": sum(num(r["llm_api_calls"]) for r in ss),
                         "llm_tokens": sum(num(r["llm_tokens"]) for r in ss),
                         "llm_latency_s": round(sum(num(r["llm_latency_s"]) for r in ss), 2),
                         "cache_hits": sum(num(r["cache_hits"]) for r in ss),
                         "fingerprints_by_loops": "; ".join(f"{k} x{v}" for k, v in sorted(fpc.items())) or "none"})
    T["T12_cost"] = cost
    # 13. consistency with TL-B (description only)
    cons = []
    for grp in ("reused (TL-B)", "new (TL-B54)"):
        isr = grp.startswith("reused")
        ss = [s for s in order if (by[(s, "replay/clean")]["reused_from"] == E.REUSED_FROM) == isr]
        rr = [r for r in rep if r["scenario"] in ss]
        row = {"group": grp, "scenarios": len(ss),
               "simulable": sum(by[(s, "replay/clean")]["simulable"] == "y" for s in ss),
               "clean": "{}/{}".format(*sv([r for r in rr if r["condition"] == "replay/clean"])),
               "faulted": "{}/{}".format(*sv([r for r in rr if r["condition"] == "replay/faulted"])),
               "fault_manifests_y": sum(manifests(by[(s, "replay/clean")], by[(s, "replay/faulted")]) == "y" for s in ss)}
        for a in ARMS:
            row[f"replay_{a}"] = "{}/{}".format(*sv([r for r in rr if r["condition"] == f"replay/{a}"]))
        for m in MODES:
            for p in POLICIES:
                ll = [r for r in lp if r["scenario"] in ss and r["leg_or_mode"] == m and r["policy"] == p]
                row[f"loop_{m}_{p}"] = f"{sum(map(succ, ll))}/{len(ll)}"
        cons.append(row)
    T["T13_consistency_with_tlb"] = cons
    for name, rows in T.items():
        holm(rows)
    return T


def source_of(r):
    """Which MASTER_RESULTS rows a derived row comes from; each of those carries
    link_raw_rows to its raw JSONL rows."""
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
    elif r.get("family") and r.get("line") and not r.get("scenario"):
        keys.append(f"family={r['family']}, line={r['line']}")
    elif r.get("group") and str(r.get("group")).startswith(("reused", "new")):
        keys.append(f"reused_from {'=' if r['group'].startswith('reused') else '!='} {E.REUSED_FROM}")
    return "MASTER_RESULTS[" + ", ".join(keys) + "] -> link_raw_rows" if keys else "MASTER_RESULTS"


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


def _rate(s):
    try:
        a, b = str(s).split("/")
        return int(a) / int(b) if int(b) else 0
    except ValueError:
        return 0


def figures(M, T):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    (AN / "figures").mkdir(parents=True, exist_ok=True)
    cmap = LinearSegmentedColormap.from_list("seq", SEQ)
    rep = [r for r in M if r["part"] == "replay"]
    # replay success by line x leg
    legs = ["clean", "faulted"] + ARMS
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    groups = C.LINES + ["pooled"]
    w = 0.16
    for i, lg in enumerate(legs):
        vals, labs = [], []
        for g in groups:
            s, v = sv([r for r in rep if r["leg_or_mode"] == lg and (g == "pooled" or r["line"] == g)])
            vals.append(s / v if v else 0)
            labs.append(f"{s}/{v}")
        xs = [j + (i - 2) * w for j in range(len(groups))]
        ax.bar(xs, vals, width=w - 0.02, color=PAL[i], label=lg, edgecolor="white", linewidth=1)
        for x, val, lab in zip(xs, vals, labs):
            ax.text(x, val + 0.02, lab, ha="center", va="bottom", fontsize=5.5, color=INK2, rotation=90)
    ax.set_xticks(range(len(groups)), groups)
    ax.set_ylim(0, 1.3)
    ax.set_ylabel("success rate (valid runs)", fontsize=8, color=INK2)
    ax.set_title("Open-loop replay: success by line and leg (seeds 0-9)", fontsize=9, color=INK, loc="left")
    _fig_style(ax)
    ax.legend(fontsize=7, frameon=False, ncol=5, loc="upper left")
    _save(fig, "fig_replay_success_by_line_leg")
    plt.close(fig)
    # fault-manifestation matrix
    t4 = T["T4_fault_manifestation"]
    fig, ax = plt.subplots(figsize=(5.6, 0.24 * len(t4) + 1.2))

    def _mcells(r):
        if r["faulted"] == "not_simulable":
            return [(_rate(r["clean"]), r["clean"])] + [(float("nan"), "n/s")] * 3
        n = num(r["failing_runs"]) or 0
        frac = (lambda k: (num(r[k]) / n, f"{r[k]}/{n}")) if n else (lambda k: (float("nan"), "-"))
        return [(_rate(r["clean"]), r["clean"]), (_rate(r["faulted"]), r["faulted"]),
                frac("failing_reach_manifest_node"), frac("failing_manifest_node_failure")]
    cells = [_mcells(r) for r in t4]
    data = [[v for v, _ in row] for row in cells]
    ax.imshow(data, cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i, row in enumerate(cells):
        for j, (v, lab) in enumerate(row):
            ax.text(j, i, lab, ha="center", va="center", fontsize=6,
                    color="white" if v == v and v > 0.55 else INK)
    ax.set_xticks(range(4), ["clean\nsuccess", "faulted\nsuccess", "failing runs\nreach manifest node",
                             "manifest node\nreturns FAILURE"], fontsize=6)
    ax.set_yticks(range(len(t4)), [f"{r['scenario']} ({r['line']}, {r['family'][:6]})" for r in t4], fontsize=6)
    ax.set_title("Fault manifestation (seeds 0-9)", fontsize=9, loc="left", color=INK)
    _save(fig, "fig_fault_manifestation")
    plt.close(fig)
    # closed-loop success by mode x policy
    tot = T["T5c_loop_totals_by_category"]
    fig, ax = plt.subplots(figsize=(5, 3))
    for i, p in enumerate(POLICIES):
        xs = [j + (i - 0.5) * 0.36 for j in range(len(MODES))]
        rr = [next(r for r in tot if r["mode"] == m and r["policy"] == p) for m in MODES]
        vals = [r["success"] / r["loops"] if r["loops"] else 0 for r in rr]
        ax.bar(xs, vals, width=0.34, color=PAL[i], label=f"policy {p}", edgecolor="white")
        for x, v, r in zip(xs, vals, rr):
            ax.text(x, v + 0.02, f"{r['success']}/{r['loops']}", ha="center", fontsize=7, color=INK2)
    ax.set_xticks(range(len(MODES)), [MODE_NAME[m] for m in MODES])
    ax.set_ylim(0, 1.15)
    ax.set_ylabel("loops ending in success", fontsize=8, color=INK2)
    ax.set_title("Closed loop: success by mode and policy", fontsize=9, loc="left", color=INK)
    _fig_style(ax)
    ax.legend(fontsize=7, frameon=False)
    _save(fig, "fig_loop_success_mode_policy")
    plt.close(fig)
    # rounds-to-success histogram
    rs = T["T7_rounds_to_success"]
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
    # root-cause correctness matrix
    rc = T["T6d_root_cause_correctness"]
    fig, ax = plt.subplots(figsize=(4.8, 2.8))
    data = [[r["round1_correct"] / r["round1_scored"] if r["round1_scored"] else 0,
             r["final_correct"] / r["final_scored"] if r["final_scored"] else 0] for r in rc]
    ax.imshow(data, cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i, r in enumerate(rc):
        for j, (a, b) in enumerate(((r["round1_correct"], r["round1_scored"]), (r["final_correct"], r["final_scored"]))):
            ax.text(j, i, f"{a}/{b}", ha="center", va="center", fontsize=7, color="white" if data[i][j] > 0.55 else INK)
    ax.set_xticks([0, 1], ["round 1", "final round"])
    ax.set_yticks(range(len(rc)), [f"{r['mode']} {r['policy']}" for r in rc], fontsize=7)
    ax.set_title("Root-cause correctness (strict CORRECT / scored loops)", fontsize=9, loc="left", color=INK)
    _save(fig, "fig_root_cause_correctness")
    plt.close(fig)
    # root cause vs repair cross-tab
    xt = T["T6a_rootcause_vs_repair"]
    cols = ["correct_and_success", "correct_and_failure", "incorrect_and_success", "incorrect_and_failure"]
    fig, ax = plt.subplots(figsize=(6.4, 0.3 * len(xt) + 1.2))
    data = [[r[c] / r["loops_scored"] if r["loops_scored"] else 0 for c in cols] for r in xt]
    ax.imshow(data, cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i, r in enumerate(xt):
        for j, c in enumerate(cols):
            ax.text(j, i, str(r[c]), ha="center", va="center", fontsize=7, color="white" if data[i][j] > 0.55 else INK)
    ax.set_xticks(range(4), ["correct,\nsuccess", "correct,\nfailure", "incorrect,\nsuccess", "incorrect,\nfailure"], fontsize=7)
    ax.set_yticks(range(len(xt)), [f"{r['mode']} {r['policy']} ({r['diagnosis']})" for r in xt], fontsize=7)
    ax.set_title("Root cause vs repair outcome (loops)", fontsize=9, loc="left", color=INK)
    _save(fig, "fig_rootcause_vs_repair")
    plt.close(fig)
    # physics vs symbolic agreement matrix (54 scenarios x diagnosis / replay legs / loop modes)
    t11a = {r["scenario"]: r for r in T["T11a_physics_vs_symbolic_diagnosis"]}
    t11b = {(r["scenario"], r["condition"]): r for r in T["T11b_physics_vs_symbolic_replay"]}
    t11c = defaultdict(list)
    for r in T["T11c_physics_vs_symbolic_loop"]:
        t11c[(r["scenario"], r["mode"])].append(r)
    sids = E.plan()["order"]
    colsn = ["diagnosis"] + ["clean", "faulted"] + ARMS + [f"loop {m}" for m in MODES]
    colour = {"y": "#0ca30c", "n": "#d03b3b", "mixed": "#fab219", "na": "#f0efec"}

    def key_of(v):
        v = str(v)
        return "y" if v == "y" else "n" if v == "n" else "mixed" if v.startswith("mixed") else "na"
    fig, ax = plt.subplots(figsize=(6.6, 0.2 * len(sids) + 1))
    for i, s in enumerate(sids):
        vals = [t11a[s]["agree_canonical"]]
        vals += [(t11b.get((s, f"replay/{c}")) or {}).get("agrees", "na") for c in ["clean", "faulted"] + ARMS]
        for m in MODES:
            ks = [key_of(r["agrees"]) for r in t11c.get((s, m), [])]
            ks = [k for k in ks if k != "na"]
            vals.append("na" if not ks else ("y" if set(ks) == {"y"} else "n" if set(ks) == {"n"} else "mixed"))
        for j, v in enumerate(vals):
            ax.add_patch(plt.Rectangle((j - 0.48, i - 0.46), 0.96, 0.92, color=colour[key_of(v)]))
    ax.set_xlim(-0.5, len(colsn) - 0.5)
    ax.set_ylim(len(sids) - 0.5, -0.5)
    ax.set_xticks(range(len(colsn)), colsn, fontsize=6.5, rotation=30, ha="right")
    ax.set_yticks(range(len(sids)), sids, fontsize=5.5)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("Physics vs symbolic: green agree, red disagree, amber mixed, grey n/a", fontsize=8, loc="left", color=INK)
    _save(fig, "fig_physics_vs_symbolic")
    plt.close(fig)
    # one loop strip per line. Rule, fixed before looking at any strip: among
    # loops with media (det, or repeat 1) that ended in success, the one with
    # the most rounds; ties by scenario ID, then mode det/llm/hybrid, then policy.
    from PIL import Image
    picks = []
    for ln in C.LINES:
        cand = [r for r in M if r["part"] == "loop" and r["line"] == ln and r["repeat"] in ("1",)
                and r["terminal_status"] == "success"]
        cand.sort(key=lambda r: (-int(r["rounds_used"]), r["scenario"], MODES.index(r["leg_or_mode"]), r["policy"]))
        if not cand:
            picks.append({"line": ln, "loop": None, "reason": "no successful loop with media"})
            continue
        r = cand[0]
        sub = f"{r['scenario']}/{r['leg_or_mode']}/{r['policy']}" + ("/rep1" if r["leg_or_mode"] != "det" else "")
        src = E.OUT / "loop_media" / sub / "loop_strip.png"
        if src.is_file():
            im = Image.open(src).convert("RGB")
            im.save(AN / "figures" / f"fig_loop_strip_{ln.lower()}.png")
            im.save(AN / "figures" / f"fig_loop_strip_{ln.lower()}.pdf")
            picks.append({"line": ln, "loop": sub, "rounds_used": r["rounds_used"]})
        else:
            picks.append({"line": ln, "loop": sub, "reason": "loop_strip.png missing"})
    (AN / "figures" / "loop_strip_picks.json").write_text(json.dumps(picks, indent=1))
    # distribution heatmaps
    for name, rowkey, h in (("line_x_family", "line", 2.4), ("base_tree_x_family", "base_tree", None)):
        rows = [r for r in csv.DictReader((AN / "distribution" / f"{name}.csv").open()) if r["set"] == "selected_54"]
        data = [[int(r[f]) for f in C.FAMILIES] for r in rows]
        vmax = max(max(d) for d in data) or 1
        fig, ax = plt.subplots(figsize=(5.5, h or 0.25 * len(rows) + 1.2))
        ax.imshow(data, cmap=cmap, vmin=0, vmax=vmax, aspect="auto")
        for i, d in enumerate(data):
            for j, v in enumerate(d):
                if v:
                    ax.text(j, i, str(v), ha="center", va="center", fontsize=6.5, color="white" if v / vmax > 0.55 else INK)
        ax.set_xticks(range(len(C.FAMILIES)), [f.replace("_", " ").lower() for f in C.FAMILIES], fontsize=6.5,
                      rotation=30, ha="right")
        ax.set_yticks(range(len(rows)), [r[rowkey] for r in rows], fontsize=6.5)
        ax.set_title(f"{name.replace('_x_', ' x ').replace('_', ' ')}: selected_54", fontsize=9, loc="left", color=INK)
        _save(fig, f"fig_distribution_{name}")
        plt.close(fig)


# ------------------------------------------------------------------ LaTeX (from MASTER-derived tables only)

def tex_escape(s):
    return str(s).replace("_", r"\_").replace("%", r"\%").replace("&", r"\&").replace("#", r"\#")


def tex_table(name, rows, cols, caption, label):
    lines = [r"\begin{table}[t]", r"\centering", r"\small", r"\resizebox{\linewidth}{!}{%",
             r"\begin{tabular}{" + "l" * len(cols) + "}", r"\toprule",
             " & ".join(tex_escape(c) for c in cols) + r" \\", r"\midrule"]
    for r in rows:
        lines.append(" & ".join(tex_escape(_cell(r.get(c))) for c in cols) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}}", rf"\caption{{{caption}}}", rf"\label{{{label}}}", r"\end{table}"]
    (AN / f"{name}.tex").write_text("\n".join(lines) + "\n")


def paper(T):
    tex_table("paper_coverage", T["T2_coverage_line_x_family"],
              ["family", "line", "scenarios", "simulable", "clean_success", "fault_manifests"]
              + [f"replay_{a}" for a in ARMS] + [f"loop_{m}_{p}" for m in MODES for p in POLICIES],
              "TL-B54 coverage, fault family x product line (3 scenarios per cell): successes / valid runs on "
              "seeds 0--9 for replay; loops ending in success for the closed loop.", "tab:tlb54-coverage")
    tex_table("paper_fault_manifestation", T["T4_fault_manifestation"],
              ["scenario", "line", "family", "clean", "faulted", "fisher_p", "fisher_p_holm", "manifests",
               "fails_for_predicted_reason", "same_failing_node_as_symbolic"],
              "Fault manifestation in physics: faulted vs clean (Fisher exact on valid runs, Holm within the "
              "table), and whether failing runs reach the planted manifest node.", "tab:tlb54-manifest")
    tex_table("paper_replay_by_repair_class",
              [r for r in T["T3b_replay_by_repair_class"] if r["group"] == "pooled" and r["legs"]],
              ["arm", "repair_class", "legs", "successes", "valid", "faulted_successes", "faulted_valid",
               "p_vs_faulted", "p_vs_faulted_holm", "clean_successes", "clean_valid", "p_vs_clean", "p_vs_clean_holm"],
              "Open-loop replay of BTCause's stored repairs by arm and repair class, pooled over lines; "
              "references pooled over the same scenarios.", "tab:tlb54-replay-class")
    tex_table("paper_closed_loop_mode_policy", T["T5c_loop_totals_by_category"],
              ["mode", "policy", "loops"] + LOOP_CATS + ["final_eval_successes", "final_eval_valid"],
              "Closed loop with physics in the loop: loops by failure category per mode and policy, and the "
              "final tree's successes on seeds 0--9.", "tab:tlb54-loop")
    tex_table("paper_root_cause", T["T6d_root_cause_correctness"],
              ["mode", "policy", "loops", "round1_correct", "round1_scored", "final_correct", "final_scored"],
              "Root-cause correctness of BTCause's diagnosis from physics evidence (strict scorer).",
              "tab:tlb54-rootcause")
    tex_table("paper_rootcause_vs_repair", T["T6a_rootcause_vs_repair"],
              ["mode", "policy", "diagnosis", "loops_scored", "correct_and_success", "correct_and_failure",
               "incorrect_and_success", "incorrect_and_failure", "fisher_p", "fisher_p_holm"],
              "Root cause (strict CORRECT) vs loop success, in round 1 and in the final round.",
              "tab:tlb54-rc-repair")
    tex_table("paper_rounds_to_success", T["T7_rounds_to_success"],
              ["mode", "policy", "loops"] + [f"round_{k}" for k in range(1, 6)] + ["not_succeeded"] + FAILS,
              "Rounds to success per mode and policy, and the failure category of the loops that did not "
              "succeed.", "tab:tlb54-rounds")
    tex_table("paper_policy_divergence", T["T8a_policy_divergence"],
              ["mode", "policy", "loops", "success_at_round_1", "declined_at_round_1", "reached_round_2",
               "inputs_diverged", "first_divergent_round", "success_if_diverged", "success_if_not_diverged"],
              "How often policies A and B sent BTCause different input (B observed; A by rule).",
              "tab:tlb54-divergence")
    tex_table("paper_physics_vs_symbolic", T["T11d_physics_vs_symbolic_summary"],
              ["part", "rows", "agree", "disagree", "mixed", "not_applicable"],
              "Physics vs symbolic agreement: S3L.1 diagnosis, replay outcome over all valid seeds, and the "
              "closed loop's final tree vs its symbolic verdict.", "tab:tlb54-phys-sym")


TITLES = {
    "T0": "0. BT distribution", "T2": "2. Coverage", "T3": "3. Replay", "T4": "4. Fault manifestation",
    "T5": "5. Closed loop", "T6": "6. Root cause vs repair", "T7": "7. Rounds to success",
    "T8": "8. Policy A vs B", "T9": "9. Mode comparison", "T10": "10. LLM variance",
    "T11": "11. Physics vs symbolic", "T12": "12. Cost", "T13": "13. Consistency with TL-B"}


def all_tables(names):
    out = ["# TL-B54: all tables", "",
           "Every table of `tlb54/analysis/`, in one file. Each is derived from `MASTER_RESULTS.csv` "
           "(1. Master results, not repeated here: see [MASTER_RESULTS.md](MASTER_RESULTS.md)); each row's "
           "`source` names its MASTER rows, whose `link_raw_rows` names the raw JSONL. p-values: Fisher exact, "
           "two-sided; `_holm` = Holm-adjusted within the table.", ""]
    sec = None
    for n in names:
        s = n.split("_")[0].rstrip("abcdefg")
        if s != sec:
            out += [f"## {TITLES.get(s, s)}", ""]
            sec = s
        body = (AN / f"{n}.md").read_text().splitlines()
        out += ["### " + body[0].lstrip("# "), ""] + body[2:] + [""]
    (AN / "TLB54_ALL_TABLES.md").write_text("\n".join(out))


def main():
    D = load()
    M = build_master(D)
    write_table("MASTER_RESULTS", M, COLS, "MASTER_RESULTS (one row per scenario x condition)")
    write_xlsx(M)
    T = derived(M, D)
    names = []
    for f in sorted((AN / "distribution").glob("*.csv")):      # S1 output, read-only: copied
        rows = list(csv.DictReader(f.open()))
        write_table(f"T0_distribution_{f.stem}", rows, list(rows[0].keys()), f"BT distribution: {f.stem}")
        names.append(f"T0_distribution_{f.stem}")
    for name, rows in T.items():
        for r in rows:
            r["source"] = source_of(r)
        write_table(name, rows)
        names.append(name)
    figures(M, T)
    paper(T)
    all_tables(names)
    print("MASTER rows", len(M), "tables", len(T) + 1)


if __name__ == "__main__":
    main()
