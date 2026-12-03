#!/usr/bin/env python3
"""X6: summary tables, spot-check, family CSV, disagreement index."""
from __future__ import annotations

import csv
import os
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

os.environ.setdefault("PYTHONHASHSEED", "0")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib as L  # noqa: E402


def load_csv(path: Path) -> list:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def buckets_of(rows, pred) -> dict:
    c = Counter()
    n = 0
    for r in rows:
        if pred(r):
            n += 1
            c[r] += 1
    return dict(c)


def main() -> int:
    ho_ids = L.ho_ids()
    ctl_ids = L.ctl_ids()
    stored_diag = L.read_json(L.HP / "step1" / "DIAGNOSIS_18FLAG.json")["rows"]

    # --- collect per method/source/rule ---
    recs = []  # dicts: scenario, method, source, rule, bucket, claim, family, fault_type

    def add(sid, method, source, rule, bucket, claim):
        recs.append(
            {
                "scenario": sid,
                "method": method,
                "source": source,
                "rule": rule,
                "bucket": bucket,
                "claim": claim,
                "family": L.family_of(sid),
                "fault_type": L.fault_type_of(sid),
            }
        )

    for sid in ho_ids:
        methods = L.stored_methods(sid)["methods"]
        for m in ("M0", "M1", "M2", "B1", "B2"):
            rec = L.stored_m2(sid) if m == "M2" else methods[m]
            add(sid, m, "stored", "strict", rec["scoring"]["strict"]["bucket"], rec.get("primary_root_cause_v2_display"))
            add(sid, m, "stored", "loose", rec["scoring"]["loose"]["bucket"], rec.get("primary_root_cause_v2_display"))
        add(sid, "BTCause", "stored", "strict", stored_diag[sid]["strict_bucket"], stored_diag[sid].get("promoted_display"))
        add(sid, "BTCause", "stored", "loose", stored_diag[sid]["loose_bucket"], stored_diag[sid].get("promoted_display"))

    for r in load_csv(L.HERE / "x2_per_scenario.csv"):
        if r.get("set") != "HO-120":
            continue
        add(r["scenario"], "M0", "recomputed", "strict", r.get("recomputed_M0_strict"), r.get("recomputed_M0"))
        add(r["scenario"], "B1", "recomputed", "strict", r.get("recomputed_B1_strict"), r.get("recomputed_B1"))

    x3dir = L.HERE / "x3" / "scenarios"
    if x3dir.is_dir():
        for sid in ho_ids:
            p = x3dir / sid / "m2.json"
            if p.is_file():
                rec = L.read_json(p)
                add(sid, "M2", "fresh", "strict", rec["scoring"]["strict"]["bucket"], rec.get("primary_root_cause_v2_display"))
                add(sid, "M2", "fresh", "loose", rec["scoring"]["loose"]["bucket"], rec.get("primary_root_cause_v2_display"))

    for r in load_csv(L.HERE / "x4_per_scenario.csv"):
        if r.get("set") != "HO-120":
            continue
        add(r["scenario"], "BTCause", "rerun", "strict", r.get("fresh_bucket_strict"), r.get("fresh_display"))
        add(r["scenario"], "BTCause", "rerun", "loose", r.get("fresh_bucket_loose") or r.get("fresh_bucket_strict"), r.get("fresh_display"))

    # independent
    for r in load_csv(L.HERE / "x5_per_scenario.csv"):
        if r.get("source") not in ("stored", "recomputed", "fresh", "rerun"):
            continue
        add(r["scenario"], r["method"], r["source"] + "+independent", "strict", r.get("independent_strict"), r.get("reported"))
        add(r["scenario"], r["method"], r["source"] + "+independent", "loose", r.get("independent_loose"), r.get("reported"))

    def select(method, source, rule):
        return [r for r in recs if r["method"] == method and r["source"] == source and r["rule"] == rule]

    def bucket_counts(items):
        c = Counter(r["bucket"] for r in items)
        return {k: c.get(k, 0) for k in ("CORRECT", "WRONG", "MULTIPLE", "UNKNOWN")}

    def correct_ids(items):
        return {r["scenario"] for r in items if r["bucket"] == "CORRECT"}

    lines = ["# X6 summary", "", "Checksum: see CHECKSUM.json (heldout120 matched before scoring).", ""]
    family_csv = []
    type_rows = []

    sources_for = {
        "M0": ["stored", "recomputed"],
        "M2": ["stored", "fresh"],
        "B1": ["stored", "recomputed"],
        "BTCause": ["stored", "rerun"],
    }
    lines.append("## Bucket counts on the 120 (Correct / Wrong / Multiple / Unknown)")
    lines.append("")
    for method in ("M0", "M2", "B1", "BTCause"):
        for source in sources_for[method]:
            for rule in ("strict", "loose"):
                items = select(method, source, rule)
                if not items:
                    lines.append(f"- {method} {source} {rule}: *(not available)*")
                    continue
                bc = bucket_counts(items)
                lines.append(
                    f"- {method} {source} **{rule}**: CORRECT {bc['CORRECT']} / WRONG {bc['WRONG']} / "
                    f"MULTIPLE {bc['MULTIPLE']} / UNKNOWN {bc['UNKNOWN']}"
                )
                by_fam = Counter(r["family"] for r in items if r["bucket"] == "CORRECT")
                for fam in L.FAMILIES:
                    family_csv.append(
                        {
                            "family": fam,
                            "method": method,
                            "rule": rule,
                            "source": source,
                            "correct": by_fam.get(fam, 0),
                        }
                    )

    lines.append("")
    lines.append("## Correct per fault family (6 × 20)")
    lines.append("")
    lines.append("| family | M0 stored strict | M2 stored strict | B1 stored strict | BTCause stored strict |")
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    fam_lookup = {(r["family"], r["method"], r["rule"], r["source"]): r["correct"] for r in family_csv}
    for fam in L.FAMILIES:
        lines.append(
            f"| {fam} | {fam_lookup.get((fam,'M0','strict','stored'), 0)} | "
            f"{fam_lookup.get((fam,'M2','strict','stored'), 0)} | "
            f"{fam_lookup.get((fam,'B1','strict','stored'), 0)} | "
            f"{fam_lookup.get((fam,'BTCause','strict','stored'), 0)} |"
        )

    lines.append("")
    lines.append("## Correct per fault type (stored, strict)")
    lines.append("")
    type_correct = defaultdict(lambda: Counter())
    type_n = Counter()
    for sid in ho_ids:
        ft = L.fault_type_of(sid)
        type_n[ft] += 1
    for r in recs:
        if r["source"] == "stored" and r["rule"] == "strict" and r["bucket"] == "CORRECT":
            type_correct[r["fault_type"]][r["method"]] += 1
    lines.append("| fault type | n | M0 | M2 | B1 | BTCause |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
    for ft, n in sorted(type_n.items(), key=lambda x: x[0] or ""):
        lines.append(
            f"| {ft} | {n} | {type_correct[ft]['M0']} | {type_correct[ft]['M2']} | "
            f"{type_correct[ft]['B1']} | {type_correct[ft]['BTCause']} |"
        )

    # controls
    lines.append("")
    lines.append("## 18 controls: named a cause / abstained")
    lines.append("")
    ctl_json = L.read_json(L.HP / "step3" / "CONTROLS.json")["new"]["rows"]
    x2ctl = [r for r in load_csv(L.HERE / "x2_per_scenario.csv") if r.get("set") == "controls"]
    x2map = {r["scenario"]: r for r in x2ctl}

    def ctl_status(named, abstain_flag):
        if named:
            return "named_a_cause"
        return "abstained"

    lines.append("| id | M0 recomputed | M2 stored | B1 recomputed | BTCause stored |")
    lines.append("| --- | --- | --- | --- | --- |")
    m0_named = m2_named = b1_named = btc_named = 0
    for sid in ctl_ids:
        m0 = x2map.get(sid, {})
        def _abstain_claim(text: str) -> bool:
            t = (text or "").strip().upper()
            return t in ("", "UNKNOWN", "NONE", "NULL", "UNKNOWN/ABSTAIN") or t.startswith("UNKNOWN")

        m0s = (
            "not_applicable"
            if not m0
            else ("abstained" if _abstain_claim(m0.get("recomputed_M0")) else "named_a_cause")
        )
        m2 = L.stored_m2(sid)
        m2s = "abstained" if m2.get("abstain") else "named_a_cause"
        b1s = (
            "not_applicable"
            if not m0
            else ("abstained" if _abstain_claim(m0.get("recomputed_B1")) else "named_a_cause")
        )
        btcs = "named_a_cause" if ctl_json[sid]["btcause"]["named_a_cause"] else "abstained"
        if m0s == "named_a_cause":
            m0_named += 1
        if m2s == "named_a_cause":
            m2_named += 1
        if b1s == "named_a_cause":
            b1_named += 1
        if btcs == "named_a_cause":
            btc_named += 1
        lines.append(f"| {sid} | {m0s} | {m2s} | {b1s} | {btcs} |")
    lines.append("")
    lines.append(
        f"Totals named a cause: M0 {m0_named}/18, M2 {m2_named}/18, B1 {b1_named}/18, BTCause {btc_named}/18."
    )

    # union of five baselines
    lines.append("")
    lines.append("## Union of Correct sets (stored, strict)")
    lines.append("")
    sets = {}
    for m in ("M0", "M1", "M2", "B1", "B2"):
        sets[m] = correct_ids(select(m, "stored", "strict"))
    union5 = set().union(*(sets[m] for m in ("M0", "M1", "M2", "B1", "B2")))
    lines.append(f"- union(M0,M1,M2,B1,B2) size **{len(union5)}** ids `{sorted(union5)}`")
    lines.append(f"- equals M0 Correct set ({len(sets['M0'])}): **{union5 == sets['M0']}**")
    extra = sorted(union5 - sets["M0"])
    missing = sorted(sets["M0"] - union5)
    if extra:
        lines.append(f"- in union not M0: {extra}")
    if missing:
        lines.append(f"- in M0 not union: {missing}")
    lines.append(f"- B1 Correct ⊆ M0 Correct: **{sets['B1'] <= sets['M0']}** (B1 {sorted(sets['B1'])})")

    # spot-check first two IDs per family
    lines.append("")
    lines.append("## Spot-check (first two IDs per family)")
    lines.append("")
    lines.append("| scenario | family | planted | M0 | M0 bucket | M2 | M2 bucket | B1 | B1 bucket | BTCause | BTCause bucket |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    by_fam = defaultdict(list)
    for sid in ho_ids:
        by_fam[L.family_of(sid)].append(sid)
    for fam in L.FAMILIES:
        for sid in by_fam[fam][:2]:
            o = L.oracle(sid)
            planted = o.get("oracle_causal_subject")
            mm = L.stored_methods(sid)["methods"]
            m0, b1 = mm["M0"], mm["B1"]
            m2 = L.stored_m2(sid)
            btc = stored_diag[sid]
            def clip(s):
                s = str(s or "")
                return s if len(s) < 70 else s[:67] + "..."
            lines.append(
                f"| {sid} | {fam} | {clip(planted)} | {clip(m0.get('primary_root_cause_v2_display'))} | "
                f"{m0['scoring']['strict']['bucket']} | {clip(m2.get('primary_root_cause_v2_display'))} | "
                f"{m2['scoring']['strict']['bucket']} | {clip(b1.get('primary_root_cause_v2_display'))} | "
                f"{b1['scoring']['strict']['bucket']} | {clip(btc.get('promoted_display'))} | "
                f"{btc['strict_bucket']} |"
            )

    # disagreements index
    lines.append("")
    lines.append("## Disagreements by stage")
    lines.append("")
    def n_from_json(path, *keys):
        if not path.is_file():
            return "not run"
        obj = L.read_json(path)
        if not keys:
            return obj
        cur = obj
        for k in keys:
            if isinstance(cur, dict):
                cur = cur.get(k, [])
        return len(cur) if isinstance(cur, list) else cur

    lines.append(f"- X1 re-score vs stored: see X1_RESCORE.md (none if empty disagreements)")
    lines.append(f"- X2 M0 code vs stored: {n_from_json(L.HERE/'x2_disagreements.json', 'M0_code_vs_stored')}")
    lines.append(f"- X2 B1 code vs stored: {n_from_json(L.HERE/'x2_disagreements.json', 'B1_code_vs_stored')}")
    lines.append(f"- X2 M0 raw-trace vs code: {n_from_json(L.HERE/'x2_disagreements.json', 'M0_raw_vs_code')}")
    x3d = L.HERE / "x3_disagreements.json"
    if x3d.is_file():
        obj = L.read_json(x3d)
        lines.append(f"- X3 majority vs stored: {len(obj.get('majority') or [])}")
        lines.append(f"- X3 per-run vs stored: {len(obj.get('per_run') or [])}")
        lines.append(f"- X3 bundle canonical diffs: {len(obj.get('bundle_canonical_diffs') or [])}")
    else:
        lines.append("- X3: not run")
    x4d = L.HERE / "x4_disagreements.json"
    if x4d.is_file():
        obj = L.read_json(x4d)
        lines.append(f"- X4 HO-120 diagnosis diffs: {len(obj.get('HO-120') or [])}")
        lines.append(f"- X4 control diagnosis diffs: {len(obj.get('controls') or [])}")
    else:
        lines.append("- X4: not run")
    x5csv = load_csv(L.HERE / "x5_disagreements.csv")
    lines.append(f"- X5 independent vs project (strict): {len(x5csv)}")

    cap = L.HERE / "CALL_COUNTER.json"
    cap0 = L.HERE / "CALL_CAP.json"
    lines.append("")
    lines.append("## Model calls")
    lines.append("")
    if cap0.is_file():
        lines.append(f"- cap file: `{L.read_json(cap0)}`")
    if cap.is_file():
        lines.append(f"- counter: `{L.read_json(cap)}`")
    else:
        lines.append("- no calls recorded yet")

    lines.append("")
    lines.append("## Missing / not reproducible")
    lines.append("")
    lines.append("- M0/B1 were never stored for the 18 controls; X2 recomputed them.")
    lines.append("- This snapshot's coral_pipeline git tag `btcause-frozen-ho` is 90ebb671; parent repo git history is empty.")
    lines.append("- Independent raw-trace M0 uses last FAILURE on the last tick; the runner's `final_node` is py_trees `root.tip()`, which can differ.")

    L.write_csv(
        L.HERE / "x6_family_correct.csv",
        family_csv,
        ["family", "method", "rule", "source", "correct"],
    )
    L.write_text(L.HERE / "X6_SUMMARY.md", "\n".join(lines) + "\n")
    print("wrote X6_SUMMARY.md and x6_family_correct.csv")
    return 0


def zip_package() -> Path:
    day = date.today().isoformat().replace("-", "")
    zpath = L.REPO / f"crosscheck_baselines_{day}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in L.HERE.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".tmp"):
                # skip bulky diagnosis raw trees except FLAGS and step16? keep all for reproducibility
                zf.write(p, p.relative_to(L.REPO))
    return zpath


if __name__ == "__main__":
    rc = main()
    if "--zip" in sys.argv:
        p = zip_package()
        print("zip", p, "bytes", p.stat().st_size)
    raise SystemExit(rc)
