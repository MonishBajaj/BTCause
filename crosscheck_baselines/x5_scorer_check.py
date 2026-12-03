#!/usr/bin/env python3
"""X5: independent scorer vs project scorer, stored and recomputed/fresh outputs."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("PYTHONHASHSEED", "0")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib as L  # noqa: E402
import independent_score as IS  # noqa: E402


def project_buckets_from_rec(rec: dict) -> tuple:
    sc = rec.get("scoring") or {}
    return (
        (sc.get("strict") or {}).get("bucket"),
        (sc.get("loose") or {}).get("bucket"),
        rec.get("primary_root_cause_v2_display") or rec.get("primary_root_cause_v2"),
    )


def btcause_output(step16: dict) -> dict:
    fc = step16.get("final_causal_diagnosis") or step16
    return {
        "primary_root_cause_v2": fc.get("primary_root_cause_v2"),
        "primary_root_cause_v2_display": fc.get("primary_root_cause_v2_display"),
        "primary_root_cause": fc.get("primary_root_cause"),
    }


def add_row(rows, disagrees, sid, method, source, oracle, output, proj_s, proj_l):
    ind = IS.score(oracle, output)
    row = {
        "scenario": sid,
        "method": method,
        "source": source,
        "planted": ind["planted"],
        "reported": ind["reported"],
        "project_strict": proj_s,
        "project_loose": proj_l,
        "independent_strict": ind["strict_bucket"],
        "independent_loose": ind["loose_bucket"],
        "independent_strict_reason": ind["strict_reason"],
        "mapping": ind["mapping"],
        "disagree_strict": (proj_s or "") != ind["strict_bucket"],
        "disagree_loose": (proj_l or "") != ind["loose_bucket"],
    }
    rows.append(row)
    if row["disagree_strict"]:
        disagrees.append(row)
    return row


def main() -> int:
    ho_ids = L.ho_ids()
    ctl_ids = L.ctl_ids()
    stored_diag = L.read_json(L.HP / "step1" / "DIAGNOSIS_18FLAG.json")["rows"]
    rows = []
    disagrees = []

    for sid in ho_ids:
        oracle = L.oracle(sid)
        methods = L.stored_methods(sid)["methods"]
        for m in ("M0", "M2", "B1"):
            if m == "M2":
                rec = L.stored_m2(sid)
            else:
                rec = methods[m]
            ps, pl, _ = project_buckets_from_rec(rec)
            add_row(rows, disagrees, sid, m, "stored", oracle, rec, ps, pl)

        s16 = L.stored_btcause_step16(sid)
        add_row(
            rows,
            disagrees,
            sid,
            "BTCause",
            "stored",
            oracle,
            btcause_output(s16),
            stored_diag[sid]["strict_bucket"],
            stored_diag[sid]["loose_bucket"],
        )

    # recomputed M0/B1 from x2 csv if present
    x2p = L.HERE / "x2_per_scenario.csv"
    if x2p.is_file():
        import csv

        with x2p.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["set"] != "HO-120":
                    continue
                oracle = L.oracle(r["scenario"])
                for m, claim, bucket in (
                    ("M0", r.get("recomputed_M0"), r.get("recomputed_M0_strict")),
                    ("B1", r.get("recomputed_B1"), r.get("recomputed_B1_strict")),
                ):
                    add_row(
                        rows,
                        disagrees,
                        r["scenario"],
                        m,
                        "recomputed",
                        oracle,
                        {"primary_root_cause_v2_display": claim, "primary_root_cause_v2": claim},
                        bucket,
                        bucket,
                    )

    x3p = L.HERE / "x3" / "scenarios"
    if x3p.is_dir():
        for sid in ho_ids:
            p = x3p / sid / "m2.json"
            if not p.is_file():
                continue
            rec = L.read_json(p)
            ps, pl, _ = project_buckets_from_rec(rec)
            add_row(rows, disagrees, sid, "M2", "fresh", L.oracle(sid), rec, ps, pl)

    x4raw = L.HERE / "x4" / "ho120" / "diagnosis" / "ho18_x4" / "raw_btrace"
    x4csv = L.HERE / "x4_per_scenario.csv"
    if x4raw.is_dir() and x4csv.is_file():
        import csv

        buckets = {}
        with x4csv.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("set") == "HO-120":
                    buckets[r["scenario"]] = (r.get("fresh_bucket_strict"), r.get("fresh_bucket_loose"))
        for sid in ho_ids:
            p = x4raw / sid / "step16_final_causal_diagnosis.json"
            if not p.is_file():
                continue
            s16 = L.read_json(p)
            ps, pl = buckets.get(sid, (None, None))
            add_row(
                rows,
                disagrees,
                sid,
                "BTCause",
                "rerun",
                L.oracle(sid),
                btcause_output(s16),
                ps,
                pl,
            )

    # controls: named-a-cause vs independent (empty planted -> named is WRONG)
    for sid in ctl_ids:
        oracle = L.oracle(sid)
        m2 = L.stored_m2(sid)
        ps, pl, _ = project_buckets_from_rec(m2)
        add_row(rows, disagrees, sid, "M2", "stored_control", oracle, m2, ps, pl)
        s16 = L.stored_btcause_step16(sid)
        named = L.named_a_cause((s16.get("final_causal_diagnosis") or s16).get("primary_root_cause_v2"))
        add_row(
            rows,
            disagrees,
            sid,
            "BTCause",
            "stored_control",
            oracle,
            btcause_output(s16),
            "NAMED" if named else "ABSTAIN",
            "NAMED" if named else "ABSTAIN",
        )

    L.write_csv(L.HERE / "x5_disagreements.csv", [r for r in rows if r["disagree_strict"]])
    L.write_csv(L.HERE / "x5_per_scenario.csv", rows)

    by = {}
    for r in disagrees:
        by.setdefault((r["method"], r["source"]), []).append(r)

    lines = [
        "# X5 independent scorer check",
        "",
        "Independent scorer: `crosscheck_baselines/independent_score.py` (does not import the project scorer).",
        "Mapping: strip kind prefixes, case-fold; CORRECT if the planted subject equals or is contained in the reported display,",
        "or if every `planted_causes` member appears in the reported text when two or more are listed.",
        "",
        "## Disagreements (independent strict vs project strict)",
        "",
    ]
    if not disagrees:
        lines.append("none")
    else:
        for (m, src), items in sorted(by.items()):
            lines.append(f"### {m} / {src}: {len(items)}")
            lines.append("")
            lines.append("| scenario | planted | reported | project | independent |")
            lines.append("| --- | --- | --- | --- | --- |")
            for r in items[:25]:
                planted = (r["planted"] or "")[:80].replace("|", "/")
                reported = (r["reported"] or "")[:80].replace("|", "/")
                lines.append(
                    f"| {r['scenario']} | {planted} | {reported} | {r['project_strict']} | {r['independent_strict']} |"
                )
            if len(items) > 25:
                lines.append(f"| … | {len(items)-25} more | | | |")
            lines.append("")
    L.write_text(L.HERE / "X5_SCORER_CHECK.md", "\n".join(lines) + "\n")
    print("independent vs project strict disagreements", len(disagrees), "of", len(rows))
    print("wrote X5_SCORER_CHECK.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
