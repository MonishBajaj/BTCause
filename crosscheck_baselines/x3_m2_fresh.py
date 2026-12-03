#!/usr/bin/env python3
"""X3: rebuild M2 evidence bundles, then a fresh gpt-4o-mini run under a hard call cap."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("PYTHONHASHSEED", "0")
os.environ.setdefault("BTRACE_D1B_TICK_NODE_LOCATORS", "1")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib as L  # noqa: E402

os.environ["HP_ROOT"] = str(L.HERE / "x3_scratch")
os.environ["HP_SCEN"] = str(L.HO_SCEN)
os.environ["HP_BTC"] = str(L.DIAG18_RAW)
(L.HERE / "x3_scratch").mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(L.HP / "scripts"))
import frozen_run_m2 as FM  # noqa: E402
import experiments.paper_evaluation_redesign.run_m2_llm_diagnosis as m2  # noqa: E402
from experiments.paper_evaluation_redesign.paper_match_001 import score_diagnosis  # noqa: E402
import corpus  # noqa: E402
from btlib import read_json, write_json  # noqa: E402

BUCKET = {
    "CONFIRMED_CORRECT": "CORRECT",
    "WRONG_RESOLVED": "WRONG",
    "UNKNOWN": "UNKNOWN",
    "MULTIPLE": "MULTIPLE",
}

PLANNED = 0  # filled in main
CAP = 0
CALLS = 0
CALL_LOCK = threading.Lock()
FINGERPRINTS = Counter()


def remaining_cap() -> int:
    with CALL_LOCK:
        return CAP - CALLS


def record_call() -> None:
    global CALLS
    with CALL_LOCK:
        if CALLS >= CAP:
            raise SystemExit(f"STOP: model calls would exceed cap {CAP}")
        CALLS += 1
        L.write_json(
            L.HERE / "CALL_COUNTER.json",
            {"planned": PLANNED, "cap": CAP, "used": CALLS, "utc": L.utc()},
        )


def call_llm(prompt: str) -> tuple[str, dict]:
    from openai import OpenAI

    record_call()
    client = OpenAI(timeout=m2.TIMEOUT_S)
    resp = client.chat.completions.create(
        model=m2.MODEL,
        temperature=m2.TEMPERATURE,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
    )
    text = resp.choices[0].message.content or ""
    meta = {
        "id": getattr(resp, "id", None),
        "model": getattr(resp, "model", None),
        "system_fingerprint": getattr(resp, "system_fingerprint", None),
        "usage": {
            "prompt_tokens": getattr(getattr(resp, "usage", None), "prompt_tokens", None),
            "completion_tokens": getattr(getattr(resp, "usage", None), "completion_tokens", None),
        },
    }
    if meta["system_fingerprint"]:
        FINGERPRINTS[meta["system_fingerprint"]] += 1
    if meta["model"]:
        FINGERPRINTS["model:" + str(meta["model"])] += 1
    return text, meta


def run_trial(sid: str, rep: int, bundle: dict, prompt_hash: str, out: Path) -> dict:
    evidence_json = json.dumps(bundle, sort_keys=True, default=str)
    prompt = m2.PROMPT_TEMPLATE.replace("{EVIDENCE_BUNDLE_JSON}", evidence_json)
    ev_hash = m2._fp_obj(bundle)
    L.write_text(out / "prompts" / f"{sid}_rep{rep}.txt", prompt)
    row = {
        "scenario_id": sid,
        "repetition": rep,
        "model": m2.MODEL,
        "temperature": m2.TEMPERATURE,
        "prompt_version": m2.PROMPT_ID,
        "prompt_hash": prompt_hash,
        "evidence_hash": ev_hash,
        "raw_response": None,
        "parsed_response": None,
        "parse_success": False,
        "predicted_subject": None,
        "predicted_causal_variable": None,
        "predicted_fault_type": None,
        "abstain": True,
        "confidence": None,
        "retry_count": 0,
        "trial_status": "PENDING",
        "error": None,
        "system_fingerprints": [],
        "response_models": [],
        "response_ids": [],
    }
    for attempt in range(m2.MAX_JSON_RETRIES + 1):
        try:
            raw, meta = call_llm(prompt)
            row["raw_response"] = raw
            row["system_fingerprints"].append(meta.get("system_fingerprint"))
            row["response_models"].append(meta.get("model"))
            row["response_ids"].append(meta.get("id"))
            row["last_usage"] = meta.get("usage")
            parsed, err = m2._parse_llm_json(raw)
            if parsed is None:
                row["retry_count"] = attempt
                if attempt < m2.MAX_JSON_RETRIES:
                    continue
                row["trial_status"] = "EXECUTION_ERROR"
                row["error"] = f"parse_failed: {err}"
                break
            row["parsed_response"] = parsed
            row["parse_success"] = True
            row["predicted_subject"] = parsed.get("predicted_causal_subject")
            row["predicted_causal_variable"] = parsed.get("predicted_causal_variable")
            row["predicted_fault_type"] = parsed.get("predicted_fault_type")
            row["abstain"] = bool(parsed.get("abstain"))
            row["confidence"] = parsed.get("confidence")
            row["trial_status"] = "COMPLETED"
            row["retry_count"] = attempt
            break
        except SystemExit:
            raise
        except Exception as e:
            row["retry_count"] = attempt
            row["error"] = str(e)
            if attempt >= m2.MAX_JSON_RETRIES:
                row["trial_status"] = "EXECUTION_ERROR"
                break
            time.sleep(1.0)
    L.write_json(
        out / "raw_responses" / f"{sid}_rep{rep}.json",
        {
            "trial": {k: v for k, v in row.items() if k != "parsed_response"},
            "parsed_response": row.get("parsed_response"),
            "raw_response": row.get("raw_response"),
            "timestamp_utc": L.utc(),
        },
    )
    return row


def rebuild_one(sid: str, scen: Path, btc: Path, run, out_ev: Path) -> dict:
    FM.SCEN = scen
    FM.BTC = btc
    bundle, res = FM.build_bundle(sid, run)
    write_json(out_ev / f"{sid}.json", bundle)
    stored_path = (
        (L.CTL_M2 if sid.startswith("HO-NC") else L.M2_RUN) / "evidence_bundles" / f"{sid}.json"
    )
    stored = read_json(stored_path)
    rebuilt_canon = json.dumps(bundle, sort_keys=True, default=str, ensure_ascii=False)
    stored_canon = json.dumps(stored, sort_keys=True, default=str, ensure_ascii=False)
    rebuilt_bytes = json.dumps(bundle, indent=2, sort_keys=True, ensure_ascii=False, default=str) + "\n"
    stored_bytes = stored_path.read_text(encoding="utf-8")
    why = []
    if rebuilt_canon != stored_canon:
        why.append("canonical_json_differs")
        rb, sb = json.loads(rebuilt_canon), json.loads(stored_canon)
        for k in sorted(set(rb) | set(sb)):
            if rb.get(k) != sb.get(k):
                why.append(f"key:{k}")
    elif rebuilt_bytes != stored_bytes:
        why.append("canonical_equal_bytes_differ")
    return {
        "scenario": sid,
        "canonical_match": rebuilt_canon == stored_canon,
        "bytes_match": rebuilt_bytes == stored_bytes,
        "why": why,
        "rebuilt_hash": m2._fp_obj(bundle),
        "stored_hash": m2._fp_obj(stored),
        "bundle": bundle,
        "mission": getattr(res, "result", None),
    }


def finish_m2(sid: str, bundle: dict, rows: list, out: Path) -> dict:
    oracle = L.oracle(sid)
    if sid.startswith("HO-NC"):
        payload = read_json(L.CTL_SCEN / sid / "scenario.json")
    else:
        payload = read_json(L.HO_SCEN / sid / "scenario.json")
    index = FM.name_to_node_ids(payload["behavior_tree"])
    agg = m2._modal_aggregate(rows)
    modal = agg["modal_prediction"]
    abstain = bool(agg["aggregated_abstain"]) or not modal
    key = "MULTIPLE" if agg["aggregated_label"] == "MULTIPLE" else ("UNKNOWN" if abstain else modal)
    diag = {
        "primary_root_cause_v2": key,
        "primary_root_cause_v2_display": key if abstain else modal,
        "cause_type": None,
        "primary_root_cause": {
            "display": key if abstain else modal,
            "metadata": {
                "subject": None if abstain else modal,
                "subject_required": None if abstain else modal,
            },
            "counterfactual_repair": None,
        },
    }
    family = oracle.get("fault_family") or oracle.get("raw_fault_family") or ""
    if family in ("WRONG_PARAMETER_BINDING", "PARAMETER_GROUNDING") and not abstain:
        diag["primary_root_cause"]["counterfactual_repair"] = f"Parameter({modal})={modal}"
    tree = L.clean_tree(sid)
    o = dict(oracle)
    if tree is not None:
        from experiments.paper_evaluation_redesign.paper_match_001 import _node_names

        o["tree_node_names"] = _node_names(tree)
    sd = score_diagnosis(diag, o)
    rec = {
        "method": "M2",
        "scenario_id": sid,
        "abstain": abstain,
        "primary_root_cause_v2": diag["primary_root_cause_v2"],
        "primary_root_cause_v2_display": diag["primary_root_cause_v2_display"],
        "primary_root_cause": {
            "node_name": None if abstain else modal,
            "node_id": None if abstain else FM.resolve_node_id(modal, index),
            "display": diag["primary_root_cause"]["display"],
            "counterfactual_repair": diag["primary_root_cause"]["counterfactual_repair"],
            "metadata": diag["primary_root_cause"]["metadata"],
        },
        "selection_detail": {
            "aggregation": agg,
            "trials": [{k: v for k, v in r.items() if k != "raw_response"} for r in rows],
            "prompt_id": m2.PROMPT_ID,
            "model": m2.MODEL,
            "temperature": m2.TEMPERATURE,
            "reps": m2.REPS,
        },
        "scoring": {
            "convention": sd["convention"],
            "strict": {
                "bucket": BUCKET.get(sd["strict_outcome"], sd["strict_outcome"]),
                "matched": bool(sd["strict_match"]),
                "matcher_rule": sd["strict_reason"],
                "outcome": sd["strict_outcome"],
            },
            "loose": {
                "bucket": BUCKET.get(sd["loose_outcome"], sd["loose_outcome"]),
                "matched": bool(sd["loose_match"]),
                "matcher_rule": sd["loose_reason"],
                "outcome": sd["loose_outcome"],
            },
        },
        "diagnosis_scored": diag,
        "fingerprints": [fp for r in rows for fp in (r.get("system_fingerprints") or [])],
    }
    L.write_json(out / "scenarios" / sid / "m2.json", rec)
    return rec


def stored_run_subject(sid: str, rep: int) -> str | None:
    root = L.CTL_M2 if sid.startswith("HO-NC") else L.M2_RUN
    raw = read_json(root / "raw_responses" / f"{sid}_rep{rep}.json")
    return raw.get("trial", {}).get("predicted_subject") or (
        (raw.get("parsed_response") or {}).get("predicted_causal_subject")
    )


def main() -> int:
    global PLANNED, CAP
    ho_ck = L.read_json(L.HERE / "CHECKSUM.json")["heldout120"]
    if not ho_ck["combined_match"]:
        print("STOP: checksum")
        return 2
    if not m2._bootstrap_openai_key():
        print("STOP: OPENAI_API_KEY not available")
        return 2

    ho_ids = L.ho_ids()
    ctl_ids = L.ctl_ids()
    all_ids = ho_ids + ctl_ids
    PLANNED = len(all_ids) * m2.REPS
    CAP = PLANNED
    L.write_json(
        L.HERE / "CALL_CAP.json",
        {
            "planned_calls": PLANNED,
            "hard_cap": CAP,
            "formula": f"{len(ho_ids)} HO-120 + {len(ctl_ids)} controls × {m2.REPS} reps",
            "model": m2.MODEL,
            "temperature": m2.TEMPERATURE,
            "prompt_id": m2.PROMPT_ID,
            "max_json_retries": m2.MAX_JSON_RETRIES,
            "note": "every HTTP completion counts; a retry that would pass the cap stops",
        },
    )
    print(f"planned M2 calls {PLANNED}; hard cap {CAP}", flush=True)

    out = L.HERE / "x3"
    (out / "evidence_bundles").mkdir(parents=True, exist_ok=True)
    (out / "prompts").mkdir(parents=True, exist_ok=True)
    (out / "raw_responses").mkdir(parents=True, exist_ok=True)
    (out / "scenarios").mkdir(parents=True, exist_ok=True)

    run = corpus.make_runner()
    print("rebuilding evidence bundles...", flush=True)
    bundle_rows = []
    bundles = {}
    for sid in ho_ids:
        info = rebuild_one(sid, L.HO_SCEN, L.DIAG18_RAW, run, out / "evidence_bundles")
        bundle_rows.append({k: v for k, v in info.items() if k != "bundle"})
        bundles[sid] = info["bundle"]
    for sid in ctl_ids:
        info = rebuild_one(sid, L.CTL_SCEN, L.CTL_BTC_RAW, run, out / "evidence_bundles")
        bundle_rows.append({k: v for k, v in info.items() if k != "bundle"})
        bundles[sid] = info["bundle"]
    differ = [r for r in bundle_rows if not r["canonical_match"]]
    L.write_json(L.HERE / "x3_bundle_compare.json", {"n": len(bundle_rows), "differ": differ, "rows": bundle_rows})
    print(f"bundles {len(bundles)}; canonical diffs {len(differ)}", flush=True)

    prompt_hash = m2._fp_obj(m2.PROMPT_TEMPLATE)
    jobs = [(sid, rep) for sid in all_ids for rep in range(1, m2.REPS + 1)]
    if len(jobs) > CAP:
        print("STOP: planned jobs exceed cap")
        return 2

    trials = {sid: [None] * m2.REPS for sid in all_ids}

    def work(job):
        sid, rep = job
        return sid, rep, run_trial(sid, rep, bundles[sid], prompt_hash, out)

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=6) as ex:
        done = 0
        for sid, rep, row in ex.map(work, jobs):
            trials[sid][rep - 1] = row
            done += 1
            if done % 30 == 0:
                print(f"  {done}/{len(jobs)} trials used={CALLS}", flush=True)

    cmp_rows = []
    majority_diffs = []
    run_diffs = []
    for sid in all_ids:
        rec = finish_m2(sid, bundles[sid], trials[sid], out)
        stored = L.stored_m2(sid)
        fresh_maj = rec.get("primary_root_cause_v2_display")
        stored_maj = stored.get("primary_root_cause_v2_display")
        maj_diff = (fresh_maj or None) != (stored_maj or None)
        per = []
        for rep in range(1, m2.REPS + 1):
            fr = trials[sid][rep - 1].get("predicted_subject")
            st = stored_run_subject(sid, rep)
            same = (fr or None) == (st or None)
            per.append({"rep": rep, "fresh": fr, "stored": st, "same": same})
            if not same:
                run_diffs.append({"scenario": sid, "rep": rep, "fresh": fr, "stored": st})
        row = {
            "scenario": sid,
            "set": "controls" if sid.startswith("HO-NC") else "HO-120",
            "stored_majority": stored_maj,
            "fresh_majority": fresh_maj,
            "majority_same": not maj_diff,
            "stored_strict": (stored.get("scoring") or {}).get("strict", {}).get("bucket"),
            "fresh_strict": rec["scoring"]["strict"]["bucket"],
            "stored_loose": (stored.get("scoring") or {}).get("loose", {}).get("bucket"),
            "fresh_loose": rec["scoring"]["loose"]["bucket"],
            "fresh_abstain": rec.get("abstain"),
            "fingerprints": rec.get("fingerprints"),
            "run1_same": per[0]["same"],
            "run2_same": per[1]["same"],
            "run3_same": per[2]["same"],
        }
        cmp_rows.append(row)
        if maj_diff:
            majority_diffs.append(row)

    L.write_csv(L.HERE / "x3_per_scenario.csv", cmp_rows)
    L.write_json(
        L.HERE / "x3_disagreements.json",
        {"majority": majority_diffs, "per_run": run_diffs, "bundle_canonical_diffs": differ},
    )
    fps = sorted({fp for r in cmp_rows for fp in (r.get("fingerprints") or []) if fp})
    lines = [
        "# X3 fresh M2 run",
        "",
        f"Model `{m2.MODEL}` temp `{m2.TEMPERATURE}` prompt `{m2.PROMPT_ID}` reps `{m2.REPS}`.",
        f"Planned calls **{PLANNED}**; hard cap **{CAP}**; used **{CALLS}**.",
        f"Evidence bundles rebuilt with `frozen_run_m2.build_bundle`; canonical diffs: **{len(differ)}** / {len(bundle_rows)}.",
        "",
        "## Bundle diffs",
        "",
    ]
    if not differ:
        lines.append("All rebuilt bundles are canonical-JSON identical to stored.")
    else:
        for d in differ:
            lines.append(f"- {d['scenario']}: {d['why']}")
    lines += [
        "",
        "## Majority vs stored",
        "",
        f"- majority answer differs: **{len(majority_diffs)}** / {len(cmp_rows)}",
        f"- per-run answer differs: **{len(run_diffs)}** / {len(jobs)}",
        "",
        "## System fingerprints",
        "",
        f"- distinct fingerprints: {fps or ['(none returned)']}",
        f"- counts: {dict(FINGERPRINTS)}",
        f"- elapsed_s: {round(time.time() - t0, 1)}",
        "",
    ]
    for r in majority_diffs[:30]:
        lines.append(f"- {r['scenario']}: stored `{r['stored_majority']}` fresh `{r['fresh_majority']}`")
    L.write_text(L.HERE / "X3_M2_FRESH.md", "\n".join(lines) + "\n")
    print("majority diffs", len(majority_diffs), "run diffs", len(run_diffs), "calls", CALLS)
    print("wrote X3_M2_FRESH.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
