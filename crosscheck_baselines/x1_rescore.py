#!/usr/bin/env python3
"""X1: re-score stored outputs with the project's scorer, unchanged."""
from __future__ import annotations

import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

os.environ.setdefault("PYTHONHASHSEED", "0")
os.environ.setdefault("BTRACE_D1B_TICK_NODE_LOCATORS", "1")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib as L  # noqa: E402

sys.path.insert(0, str(L.CP / "btrace_outputs" / "v13_benchmark_120"))
import btlib  # noqa: E402

btlib.bootstrap()
from experiments.paper_evaluation_redesign.paper_match_001 import (  # noqa: E402
    _node_names,
    score_diagnosis,
)

BUCKET = {
    "CONFIRMED_CORRECT": "CORRECT",
    "WRONG_RESOLVED": "WRONG",
    "UNKNOWN": "UNKNOWN",
    "MULTIPLE": "MULTIPLE",
}


def with_tree_names(oracle: dict, sid: str) -> dict:
    if oracle.get("tree_node_names"):
        return oracle
    tree = L.clean_tree(sid)
    if not tree:
        return oracle
    o = dict(oracle)
    o["tree_node_names"] = _node_names(tree)
    return o


def score_diag(diag: dict, sid: str) -> dict:
    sd = score_diagnosis(diag, with_tree_names(L.oracle(sid), sid))
    return {
        "strict": BUCKET.get(sd["strict_outcome"], sd["strict_outcome"]),
        "loose": BUCKET.get(sd["loose_outcome"], sd["loose_outcome"]),
        "strict_reason": sd["strict_reason"],
        "loose_reason": sd["loose_reason"],
        "strict_outcome": sd["strict_outcome"],
        "loose_outcome": sd["loose_outcome"],
    }


def setup_diag_score(corpus, raw, expect_hash):
    sys.path.insert(0, str(L.CP / "btrace_outputs" / "closed_loop_120_run"))
    import cl120_lib as CL

    CL.CORPUS = corpus
    CL.SCEN = corpus / "scenarios"
    CL.DIAG = raw.parent
    CL.DIAG_RAW = raw
    CL.OUT = L.HERE / "_cl120_default_out"
    CL.EXPECT_CORPUS = expect_hash
    CL._BUCKETS = None
    os.environ["BTRACE_CORPUS_ROOT"] = str(corpus)
    sys.path.insert(0, str(L.CP / "btrace_outputs" / "final"))
    import diag_score as DS

    DS.raw_root = lambda name: raw
    return DS


def main() -> int:
    ho_ids = L.ho_ids()
    ctl_ids = L.ctl_ids()
    stored_diag = L.read_json(L.HP / "step1" / "DIAGNOSIS_18FLAG.json")["rows"]
    stored_ctl = L.read_json(L.HP / "step3" / "CONTROLS.json")["new"]["rows"]

    ho_ck = L.read_json(L.HERE / "CHECKSUM.json")["heldout120"]
    if not ho_ck["combined_match"]:
        print("STOP: checksum")
        return 2

    rows = []
    disagrees = defaultdict(list)

    # --- HO-120 baselines + M2 ---
    for sid in ho_ids:
        methods = L.stored_methods(sid)["methods"]
        for m in ("M0", "M1", "B1", "B1P", "B2"):
            rec = methods[m]
            fresh = score_diag(rec["diagnosis_scored"], sid)
            stored_s = rec["scoring"]["strict"]["bucket"]
            stored_l = rec["scoring"]["loose"]["bucket"]
            row = {
                "scenario": sid,
                "set": "HO-120",
                "method": m,
                "stored_claim": rec.get("primary_root_cause_v2_display"),
                "stored_strict": stored_s,
                "stored_loose": stored_l,
                "rescore_strict": fresh["strict"],
                "rescore_loose": fresh["loose"],
                "rescore_strict_reason": fresh["strict_reason"],
                "rescore_loose_reason": fresh["loose_reason"],
                "disagree_strict": stored_s != fresh["strict"],
                "disagree_loose": stored_l != fresh["loose"],
            }
            rows.append(row)
            if row["disagree_strict"] or row["disagree_loose"]:
                disagrees[m].append(row)

        m2 = L.stored_m2(sid)
        fresh = score_diag(m2["diagnosis_scored"], sid)
        stored_s = m2["scoring"]["strict"]["bucket"]
        stored_l = m2["scoring"]["loose"]["bucket"]
        row = {
            "scenario": sid,
            "set": "HO-120",
            "method": "M2",
            "stored_claim": m2.get("primary_root_cause_v2_display"),
            "stored_strict": stored_s,
            "stored_loose": stored_l,
            "rescore_strict": fresh["strict"],
            "rescore_loose": fresh["loose"],
            "rescore_strict_reason": fresh["strict_reason"],
            "rescore_loose_reason": fresh["loose_reason"],
            "disagree_strict": stored_s != fresh["strict"],
            "disagree_loose": stored_l != fresh["loose"],
        }
        rows.append(row)
        if row["disagree_strict"] or row["disagree_loose"]:
            disagrees["M2"].append(row)

    # --- HO-120 BTCause via diag_score.score_one ---
    DS = setup_diag_score(L.HO, L.DIAG18_RAW, ho_ck["recomputed_combined_hash"])
    for sid in ho_ids:
        scored = DS.score_one("heldout", sid)
        stored = stored_diag[sid]
        row = {
            "scenario": sid,
            "set": "HO-120",
            "method": "BTCause",
            "stored_claim": stored.get("promoted_display"),
            "stored_strict": stored["strict_bucket"],
            "stored_loose": stored["loose_bucket"],
            "rescore_strict": scored["strict_bucket"],
            "rescore_loose": scored["loose_bucket"],
            "rescore_strict_reason": scored.get("strict_rule"),
            "rescore_loose_reason": "",
            "disagree_strict": stored["strict_bucket"] != scored["strict_bucket"],
            "disagree_loose": stored["loose_bucket"] != scored["loose_bucket"],
            "stored_promoted": stored.get("promoted_cause"),
            "rescore_promoted": scored.get("promoted_cause"),
            "disagree_promoted": stored.get("promoted_cause") != scored.get("promoted_cause"),
        }
        rows.append(row)
        if row["disagree_strict"] or row["disagree_loose"] or row["disagree_promoted"]:
            disagrees["BTCause"].append(row)

    # --- controls: M2 SCORE-003 + named_a_cause; BTCause named_a_cause ---
    ctl_ck = L.read_json(L.HERE / "CHECKSUM.json")["controls"]
    DS_CTL = setup_diag_score(
        L.HP / "controls", L.CTL_BTC_RAW, ctl_ck["recomputed_combined_hash"]
    )
    for sid in ctl_ids:
        m2 = L.stored_m2(sid)
        fresh = score_diag(m2["diagnosis_scored"], sid)
        stored_s = (m2.get("scoring") or {}).get("strict", {}).get("bucket")
        stored_l = (m2.get("scoring") or {}).get("loose", {}).get("bucket")
        named_stored = not m2.get("abstain")
        named_fresh = L.named_a_cause(m2.get("primary_root_cause_v2"))
        row = {
            "scenario": sid,
            "set": "controls",
            "method": "M2",
            "stored_claim": m2.get("primary_root_cause_v2_display"),
            "stored_strict": stored_s,
            "stored_loose": stored_l,
            "rescore_strict": fresh["strict"],
            "rescore_loose": fresh["loose"],
            "rescore_strict_reason": fresh["strict_reason"],
            "rescore_loose_reason": fresh["loose_reason"],
            "disagree_strict": stored_s != fresh["strict"],
            "disagree_loose": stored_l != fresh["loose"],
            "stored_named_a_cause": named_stored,
            "rescore_named_a_cause": named_fresh,
            "disagree_named": named_stored != named_fresh,
        }
        rows.append(row)
        if row["disagree_strict"] or row["disagree_loose"] or row["disagree_named"]:
            disagrees["M2_controls"].append(row)

        scored = DS_CTL.score_one("heldout", sid)
        stored_named = bool(stored_ctl[sid]["btcause"]["named_a_cause"])
        fresh_named = bool(scored["named_a_cause"])
        row = {
            "scenario": sid,
            "set": "controls",
            "method": "BTCause",
            "stored_claim": stored_ctl[sid]["btcause"].get("display"),
            "stored_strict": "NAMED" if stored_named else "ABSTAIN",
            "stored_loose": "NAMED" if stored_named else "ABSTAIN",
            "rescore_strict": scored["strict_bucket"],
            "rescore_loose": scored["loose_bucket"],
            "rescore_strict_reason": scored.get("strict_rule"),
            "rescore_loose_reason": "",
            "disagree_strict": False,
            "disagree_loose": False,
            "stored_named_a_cause": stored_named,
            "rescore_named_a_cause": fresh_named,
            "disagree_named": stored_named != fresh_named,
            "stored_promoted": stored_ctl[sid]["btcause"].get("promoted"),
            "rescore_promoted": scored.get("promoted_cause"),
            "disagree_promoted": stored_ctl[sid]["btcause"].get("promoted") != scored.get("promoted_cause"),
        }
        if row["disagree_named"] or row["disagree_promoted"]:
            disagrees["BTCause_controls"].append(row)
        rows.append(row)

    L.write_csv(L.HERE / "x1_per_scenario.csv", rows)
    L.write_json(
        L.HERE / "x1_disagreements.json",
        {k: v for k, v in disagrees.items()},
    )

    summary_lines = ["# X1 re-score stored outputs", "", "Project scorer: `paper_match_001.score_diagnosis` (BTRACE-SCORE-003)."]
    summary_lines.append("BTCause: `final/diag_score.score_one` (same SCORE-003 via cl120_lib).")
    summary_lines.append("Rules labelled **strict** (main family rule) and **loose** (text/semantic matcher).")
    summary_lines.append("")
    summary_lines.append("## Per-method disagreements vs stored scores")
    summary_lines.append("")
    methods_order = ["M0", "M1", "M2", "B1", "B1P", "B2", "BTCause", "M2_controls", "BTCause_controls"]
    n_any = 0
    for m in methods_order:
        items = disagrees.get(m, [])
        n_any += len(items)
        summary_lines.append(f"- **{m}**: {len(items)} scenario disagreements")
        for it in items:
            summary_lines.append(
                f"  - {it['scenario']}: stored strict={it.get('stored_strict')} loose={it.get('stored_loose')}"
                f" rescore strict={it.get('rescore_strict')} loose={it.get('rescore_loose')}"
                f" named stored/fresh={it.get('stored_named_a_cause')}/{it.get('rescore_named_a_cause')}"
            )
    if n_any == 0:
        summary_lines.append("")
        summary_lines.append("No per-scenario disagreements.")
    summary_lines.append("")
    # bucket counts from rescore on HO-120
    summary_lines.append("## Rescore bucket counts on HO-120 (strict / loose)")
    summary_lines.append("")
    ho_rows = [r for r in rows if r["set"] == "HO-120"]
    for m in ["M0", "M1", "M2", "B1", "B1P", "B2", "BTCause"]:
        sub = [r for r in ho_rows if r["method"] == m]
        cs = Counter(r["rescore_strict"] for r in sub)
        cl = Counter(r["rescore_loose"] for r in sub)
        summary_lines.append(
            f"- {m} strict {dict(cs)} ; loose {dict(cl)}"
        )
    L.write_text(L.HERE / "X1_RESCORE.md", "\n".join(summary_lines) + "\n")
    print("disagreements", {k: len(v) for k, v in disagrees.items()})
    print("wrote X1_RESCORE.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
