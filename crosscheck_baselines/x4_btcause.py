#!/usr/bin/env python3
"""X4: re-run frozen 18-flag BTCause diagnosis on HO-120 and 18 controls."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

# strip BTRACE flags so rediagnose arms the sealed stack itself
os.environ["PYTHONHASHSEED"] = "0"
for k in list(os.environ):
    if k.startswith("BTRACE_"):
        os.environ.pop(k, None)
os.environ.pop("CL120_FLAGS_FROM_RECORD", None)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib as L  # noqa: E402

sys.path.insert(0, str(L.CP))
sys.path.insert(0, str(L.KIOS / "kios_bt_planning"))
os.environ.setdefault("KIOS_DATA_DIR", str(L.KIOS / "data"))


def point_cl120(corpus_root: Path, expect: str):
    sys.path.insert(0, str(L.CP / "btrace_outputs" / "closed_loop_120_run"))
    import cl120_lib as CL

    CL.CORPUS = corpus_root
    CL.SCEN = corpus_root / "scenarios"
    CL.DIAG = corpus_root / "diagnosis"
    CL.DIAG_RAW = CL.DIAG / "raw_btrace"
    CL.OUT = L.HERE / "x4" / "_cl120_default_out"
    CL.EXPECT_CORPUS = expect
    CL._BUCKETS = None
    os.environ["BTRACE_CORPUS_ROOT"] = str(corpus_root)
    return CL


def armed() -> dict:
    return {
        k: v
        for k, v in os.environ.items()
        if k.startswith("BTRACE_")
        and k != "BTRACE_CORPUS_ROOT"
        and str(v) not in ("", "0", "false", "False")
    }


def accepted_causes(s16: dict) -> list:
    fc = s16.get("final_causal_diagnosis") or s16
    pr = fc.get("primary_root_cause") or {}
    ids = []
    for x in pr.get("member_cause_ids") or []:
        ids.append(str(x))
    if pr.get("cause_id") and str(pr.get("cause_id")) not in ids:
        ids.append(str(pr.get("cause_id")))
    for c in fc.get("co_root_causes") or []:
        cid = (c or {}).get("cause_id")
        if cid and str(cid) not in ids:
            ids.append(str(cid))
    key = fc.get("primary_root_cause_v2")
    if key and str(key) not in ids:
        ids.append(str(key))
    return sorted(ids)


def run_pass(name: str, corpus: Path, expect: str, dest: Path) -> dict:
    dest.mkdir(parents=True, exist_ok=True)
    CL = point_cl120(corpus, expect)
    sys.path.insert(0, str(L.CP / "btrace_outputs" / "deterministic_only_120"))
    import dlib as D

    D.EXPECT_CORPUS = expect
    sys.path.insert(0, str(L.CP / "btrace_outputs" / "final"))
    import rediagnose as RD

    RD.HERE = dest
    sys.argv = ["rediagnose.py", name]
    t0 = time.time()
    rc = RD.main()
    flags = armed()
    record = {
        k: str(v)
        for k, v in L.read_json(L.FLAGS18)["env"].items()
        if k.startswith("BTRACE_")
        and k != "BTRACE_CORPUS_ROOT"
        and str(v) not in ("", "0", "false", "False")
    }
    differs = sorted(k for k in set(record) | set(flags) if record.get(k) != flags.get(k))
    L.write_json(
        dest / "diagnosis" / name / "FLAGS_AT_RUN.json",
        {
            "corpus_root": str(corpus),
            "n_flags": len(flags),
            "flags": flags,
            "record": str(L.FLAGS18),
            "differs_from_record": differs,
            "elapsed_seconds": round(time.time() - t0, 2),
            "rc": rc,
        },
    )
    return {
        "rc": rc,
        "differs_from_record": differs,
        "n_flags": len(flags),
        "elapsed": round(time.time() - t0, 2),
        "raw": dest / "diagnosis" / name / "raw_btrace",
        "CL": CL,
    }


def compare_pass(ids, stored_raw: Path, fresh_raw: Path, corpus: Path, expect: str, set_name: str, controls: bool):
    point_cl120(corpus, expect)
    sys.path.insert(0, str(L.CP / "btrace_outputs" / "final"))
    import diag_score as DS

    DS.raw_root = lambda name: fresh_raw
    rows = []
    diffs = []
    for sid in ids:
        stored = L.read_json(stored_raw / sid / "step16_final_causal_diagnosis.json")
        fresh = L.read_json(fresh_raw / sid / "step16_final_causal_diagnosis.json")
        sfc = stored.get("final_causal_diagnosis") or stored
        ffc = fresh.get("final_causal_diagnosis") or fresh
        s_acc = accepted_causes(stored)
        f_acc = accepted_causes(fresh)
        scored = DS.score_one("heldout", sid)
        if controls:
            stored_named = L.named_a_cause(sfc.get("primary_root_cause_v2"))
            row = {
                "scenario": sid,
                "set": set_name,
                "stored_primary": sfc.get("primary_root_cause_v2"),
                "fresh_primary": ffc.get("primary_root_cause_v2"),
                "stored_display": sfc.get("primary_root_cause_v2_display"),
                "fresh_display": ffc.get("primary_root_cause_v2_display"),
                "stored_accepted": "|".join(s_acc),
                "fresh_accepted": "|".join(f_acc),
                "stored_bucket_strict": "NAMED" if stored_named else "ABSTAIN",
                "fresh_bucket_strict": scored["strict_bucket"],
                "fresh_named": scored["named_a_cause"],
                "disagree_primary": sfc.get("primary_root_cause_v2") != ffc.get("primary_root_cause_v2"),
                "disagree_display": sfc.get("primary_root_cause_v2_display") != ffc.get("primary_root_cause_v2_display"),
                "disagree_accepted": s_acc != f_acc,
                "disagree_bucket": stored_named != scored["named_a_cause"],
            }
        else:
            stored_scored = L.read_json(L.HP / "step1" / "DIAGNOSIS_18FLAG.json")["rows"][sid]
            row = {
                "scenario": sid,
                "set": set_name,
                "stored_primary": sfc.get("primary_root_cause_v2"),
                "fresh_primary": ffc.get("primary_root_cause_v2"),
                "stored_display": sfc.get("primary_root_cause_v2_display"),
                "fresh_display": ffc.get("primary_root_cause_v2_display"),
                "stored_accepted": "|".join(s_acc),
                "fresh_accepted": "|".join(f_acc),
                "stored_bucket_strict": stored_scored["strict_bucket"],
                "fresh_bucket_strict": scored["strict_bucket"],
                "stored_bucket_loose": stored_scored["loose_bucket"],
                "fresh_bucket_loose": scored["loose_bucket"],
                "disagree_primary": sfc.get("primary_root_cause_v2") != ffc.get("primary_root_cause_v2"),
                "disagree_display": sfc.get("primary_root_cause_v2_display") != ffc.get("primary_root_cause_v2_display"),
                "disagree_accepted": s_acc != f_acc,
                "disagree_bucket": stored_scored["strict_bucket"] != scored["strict_bucket"]
                or stored_scored["loose_bucket"] != scored["loose_bucket"],
            }
        rows.append(row)
        if (
            row["disagree_primary"]
            or row["disagree_display"]
            or row["disagree_accepted"]
            or row["disagree_bucket"]
        ):
            diffs.append(row)
    return rows, diffs


def main() -> int:
    ho_ck = L.read_json(L.HERE / "CHECKSUM.json")["heldout120"]
    ctl_ck = L.read_json(L.HERE / "CHECKSUM.json")["controls"]
    if not ho_ck["combined_match"]:
        print("STOP: checksum")
        return 2

    print("X4 HO-120 diagnosis...", flush=True)
    ho = run_pass("ho18_x4", L.HO, ho_ck["recomputed_combined_hash"], L.HERE / "x4" / "ho120")
    print("HO-120 rc", ho["rc"], "flags_diff", ho["differs_from_record"], "s", ho["elapsed"], flush=True)
    if ho["differs_from_record"]:
        print("FLAG SET DIFFERS FROM THE 18-FLAG RECORD:", ho["differs_from_record"], flush=True)

    print("X4 controls diagnosis...", flush=True)
    ctl = run_pass(
        "new18_x4",
        L.HP / "controls",
        ctl_ck["recomputed_combined_hash"],
        L.HERE / "x4" / "controls",
    )
    print("controls rc", ctl["rc"], "flags_diff", ctl["differs_from_record"], "s", ctl["elapsed"], flush=True)

    ho_rows, ho_diffs = compare_pass(
        L.ho_ids(), L.DIAG18_RAW, ho["raw"], L.HO, ho_ck["recomputed_combined_hash"], "HO-120", False
    )
    ctl_rows, ctl_diffs = compare_pass(
        L.ctl_ids(), L.CTL_BTC_RAW, ctl["raw"], L.HP / "controls", ctl_ck["recomputed_combined_hash"], "controls", True
    )
    rows = ho_rows + ctl_rows
    L.write_csv(L.HERE / "x4_per_scenario.csv", rows)
    L.write_json(
        L.HERE / "x4_disagreements.json",
        {"HO-120": ho_diffs, "controls": ctl_diffs},
    )
    lines = [
        "# X4 BTCause re-run",
        "",
        "Frozen `final/rediagnose.py`, 18-flag record, PYTHONHASHSEED=0.",
        "",
        f"- HO-120: rc={ho['rc']} elapsed={ho['elapsed']}s flags vs record: {ho['differs_from_record'] or 'none'}",
        f"- controls: rc={ctl['rc']} elapsed={ctl['elapsed']}s flags vs record: {ctl['differs_from_record'] or 'none'}",
        "",
        "## Differences vs stored diagnosis",
        "",
        f"- HO-120: **{len(ho_diffs)}** / 120",
        f"- controls: **{len(ctl_diffs)}** / 18",
        "",
    ]
    for row in (ho_diffs + ctl_diffs)[:40]:
        lines.append(
            f"- {row['scenario']}: stored `{row['stored_primary']}` / `{row['stored_bucket_strict']}`"
            f" vs fresh `{row['fresh_primary']}` / `{row['fresh_bucket_strict']}`"
            f" accepted stored=`{row['stored_accepted']}` fresh=`{row['fresh_accepted']}`"
        )
    if not ho_diffs and not ctl_diffs:
        lines.append("No per-scenario differences.")
    L.write_text(L.HERE / "X4_BTCAUSE_RERUN.md", "\n".join(lines) + "\n")
    print("HO diffs", len(ho_diffs), "ctl diffs", len(ctl_diffs))
    print("wrote X4_BTCAUSE_RERUN.md")
    return 0 if ho["rc"] == 0 and ctl["rc"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
