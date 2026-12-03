#!/usr/bin/env python3
"""M2 protocol with gpt-4o: same prompt, stored evidence bundles, temp 0, 3 reps, majority.

Does not edit the frozen mini runner or stored mini outputs.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("PYTHONHASHSEED", "0")
os.environ.setdefault("BTRACE_D1B_TICK_NODE_LOCATORS", "1")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib as L  # noqa: E402

os.environ["HP_ROOT"] = str(L.HERE / "m2_gpt4o_scratch")
os.environ["HP_SCEN"] = str(L.HO_SCEN)
os.environ["HP_BTC"] = str(L.DIAG18_RAW)
(L.HERE / "m2_gpt4o_scratch").mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(L.HP / "scripts"))
import frozen_run_m2 as FM  # noqa: E402
import experiments.paper_evaluation_redesign.run_m2_llm_diagnosis as m2  # noqa: E402
from experiments.paper_evaluation_redesign.paper_match_001 import (  # noqa: E402
    _node_names,
    score_diagnosis,
)

MODEL = "gpt-4o"
TEMPERATURE = 0.0
REPS = 3
OUT = L.HERE / "m2_gpt4o"
BUCKET = {
    "CONFIRMED_CORRECT": "CORRECT",
    "WRONG_RESOLVED": "WRONG",
    "UNKNOWN": "UNKNOWN",
    "MULTIPLE": "MULTIPLE",
}

CALLS = 0
CAP = 0
LOCK = threading.Lock()
FINGERPRINTS = Counter()
USAGE = {"prompt_tokens": 0, "completion_tokens": 0}


def record_call() -> None:
    global CALLS
    with LOCK:
        if CALLS >= CAP:
            raise SystemExit(f"STOP: gpt-4o calls would exceed cap {CAP}")
        CALLS += 1
        L.write_json(OUT / "CALL_COUNTER.json", {"planned": CAP, "cap": CAP, "used": CALLS, "utc": L.utc()})


def call_llm(prompt: str) -> tuple[str, dict]:
    from openai import OpenAI

    record_call()
    client = OpenAI(timeout=m2.TIMEOUT_S)
    resp = client.chat.completions.create(
        model=MODEL,
        temperature=TEMPERATURE,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
    )
    text = resp.choices[0].message.content or ""
    usage = getattr(resp, "usage", None)
    meta = {
        "id": getattr(resp, "id", None),
        "model": getattr(resp, "model", None),
        "system_fingerprint": getattr(resp, "system_fingerprint", None),
        "usage": {
            "prompt_tokens": getattr(usage, "prompt_tokens", None),
            "completion_tokens": getattr(usage, "completion_tokens", None),
        },
    }
    with LOCK:
        if meta["system_fingerprint"]:
            FINGERPRINTS[str(meta["system_fingerprint"])] += 1
        if meta["model"]:
            FINGERPRINTS["model:" + str(meta["model"])] += 1
        pt = meta["usage"]["prompt_tokens"] or 0
        ct = meta["usage"]["completion_tokens"] or 0
        USAGE["prompt_tokens"] += pt
        USAGE["completion_tokens"] += ct
    return text, meta


def stored_bundle(sid: str) -> dict:
    root = L.CTL_M2 if sid.startswith("HO-NC") else L.M2_RUN
    return L.read_json(root / "evidence_bundles" / f"{sid}.json")


def run_trial(sid: str, rep: int, bundle: dict, prompt_hash: str) -> dict:
    evidence_json = json.dumps(bundle, sort_keys=True, default=str)
    prompt = m2.PROMPT_TEMPLATE.replace("{EVIDENCE_BUNDLE_JSON}", evidence_json)
    L.write_text(OUT / "prompts" / f"{sid}_rep{rep}.txt", prompt)
    row = {
        "scenario_id": sid,
        "repetition": rep,
        "model": MODEL,
        "temperature": TEMPERATURE,
        "prompt_version": m2.PROMPT_ID,
        "prompt_hash": prompt_hash,
        "evidence_hash": m2._fp_obj(bundle),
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
    }
    for attempt in range(m2.MAX_JSON_RETRIES + 1):
        try:
            raw, meta = call_llm(prompt)
            row["raw_response"] = raw
            row["system_fingerprints"].append(meta.get("system_fingerprint"))
            row["response_models"].append(meta.get("model"))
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
        OUT / "raw_responses" / f"{sid}_rep{rep}.json",
        {
            "trial": {k: v for k, v in row.items() if k != "parsed_response"},
            "parsed_response": row.get("parsed_response"),
            "raw_response": row.get("raw_response"),
            "timestamp_utc": L.utc(),
        },
    )
    return row


def finish(sid: str, rows: list) -> dict:
    oracle = L.oracle(sid)
    payload_root = L.CTL_SCEN if sid.startswith("HO-NC") else L.HO_SCEN
    payload = L.read_json(payload_root / sid / "scenario.json")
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
            "metadata": {"subject": None if abstain else modal, "subject_required": None if abstain else modal},
            "counterfactual_repair": None,
        },
    }
    family = oracle.get("fault_family") or oracle.get("raw_fault_family") or ""
    if family in ("WRONG_PARAMETER_BINDING", "PARAMETER_GROUNDING") and not abstain:
        diag["primary_root_cause"]["counterfactual_repair"] = f"Parameter({modal})={modal}"
    o = dict(oracle)
    tree = L.clean_tree(sid)
    if tree is not None:
        o["tree_node_names"] = _node_names(tree)
    sd = score_diagnosis(diag, o)
    rec = {
        "method": "M2",
        "scenario_id": sid,
        "model": MODEL,
        "abstain": abstain,
        "primary_root_cause_v2": diag["primary_root_cause_v2"],
        "primary_root_cause_v2_display": diag["primary_root_cause_v2_display"],
        "primary_root_cause": {
            "node_name": None if abstain else modal,
            "node_id": None if abstain else FM.resolve_node_id(modal, index),
            "display": diag["primary_root_cause"]["display"],
            "metadata": diag["primary_root_cause"]["metadata"],
        },
        "selection_detail": {
            "aggregation": agg,
            "trials": [{k: v for k, v in r.items() if k != "raw_response"} for r in rows],
            "prompt_id": m2.PROMPT_ID,
            "model": MODEL,
            "temperature": TEMPERATURE,
            "reps": REPS,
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
    L.write_json(OUT / "scenarios" / sid / "m2.json", rec)
    return rec


def main() -> int:
    global CAP
    if not m2._bootstrap_openai_key():
        print("STOP: OPENAI_API_KEY not available")
        return 2
    ho_ids = L.ho_ids()
    ctl_ids = L.ctl_ids()
    all_ids = ho_ids + ctl_ids
    CAP = len(all_ids) * REPS
    for d in ("prompts", "raw_responses", "scenarios"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    L.write_json(
        OUT / "CALL_CAP.json",
        {
            "model": MODEL,
            "temperature": TEMPERATURE,
            "reps": REPS,
            "prompt_id": m2.PROMPT_ID,
            "planned_calls": CAP,
            "hard_cap": CAP,
            "evidence": "stored M2 evidence bundles (X3 confirmed canonical-identical)",
            "formula": f"{len(ho_ids)} HO-120 + {len(ctl_ids)} controls × {REPS}",
        },
    )
    print(f"M2 gpt-4o planned {CAP} cap {CAP} prompt {m2.PROMPT_ID}", flush=True)

    bundles = {}
    missing = []
    for sid in all_ids:
        try:
            bundles[sid] = stored_bundle(sid)
        except FileNotFoundError:
            missing.append(sid)
    if missing:
        print("STOP: missing evidence bundles", missing)
        return 2
    print(f"loaded {len(bundles)} stored evidence bundles", flush=True)

    prompt_hash = m2._fp_obj(m2.PROMPT_TEMPLATE)
    jobs = [(sid, rep) for sid in all_ids for rep in range(1, REPS + 1)]
    trials = {sid: [None] * REPS for sid in all_ids}

    def work(job):
        sid, rep = job
        return sid, rep, run_trial(sid, rep, bundles[sid], prompt_hash)

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=6) as ex:
        done = 0
        for sid, rep, row in ex.map(work, jobs):
            trials[sid][rep - 1] = row
            done += 1
            if done % 30 == 0:
                print(f"  {done}/{len(jobs)} used={CALLS}", flush=True)

    rows = []
    maj_vs_mini = []
    fam_strict = defaultdict(lambda: Counter())
    mini_fam = defaultdict(lambda: Counter())
    for sid in all_ids:
        rec = finish(sid, trials[sid])
        mini = L.stored_m2(sid)
        control = sid.startswith("HO-NC")
        fam = None if control else L.family_of(sid)
        same_maj = (rec.get("primary_root_cause_v2_display") or None) == (
            mini.get("primary_root_cause_v2_display") or None
        )
        row = {
            "scenario": sid,
            "set": "controls" if control else "HO-120",
            "family": fam,
            "gpt4o_claim": rec.get("primary_root_cause_v2_display"),
            "mini_claim": mini.get("primary_root_cause_v2_display"),
            "majority_same_as_mini": same_maj,
            "gpt4o_strict": rec["scoring"]["strict"]["bucket"],
            "gpt4o_loose": rec["scoring"]["loose"]["bucket"],
            "mini_strict": (mini.get("scoring") or {}).get("strict", {}).get("bucket"),
            "mini_loose": (mini.get("scoring") or {}).get("loose", {}).get("bucket"),
            "gpt4o_abstain": rec.get("abstain"),
            "mini_abstain": mini.get("abstain"),
            "gpt4o_named": (not rec.get("abstain")) and not L.is_control(sid),
        }
        rows.append(row)
        if not same_maj:
            maj_vs_mini.append(row)
        if fam:
            fam_strict[fam][rec["scoring"]["strict"]["bucket"]] += 1
            mini_fam[fam][(mini.get("scoring") or {}).get("strict", {}).get("bucket")] += 1

    L.write_csv(OUT / "per_scenario.csv", rows)
    L.write_json(OUT / "vs_mini.json", {"majority_diffs": maj_vs_mini})

    ho = [r for r in rows if r["set"] == "HO-120"]
    ctl = [r for r in rows if r["set"] == "controls"]
    c4 = Counter(r["gpt4o_strict"] for r in ho)
    cmini = Counter(r["mini_strict"] for r in ho)
    named_ctl = sum(1 for r in ctl if not r["gpt4o_abstain"])
    mini_named_ctl = sum(1 for r in ctl if not r["mini_abstain"])
    usd = (USAGE["prompt_tokens"] * 2.50 + USAGE["completion_tokens"] * 10.00) / 1e6

    lines = [
        "# M2 with gpt-4o",
        "",
        "Same frozen protocol as mini: PAPER-LLM-DX-v1 prompt, stored evidence bundles,",
        f"temperature {TEMPERATURE}, {REPS} reps, modal aggregate. Only the model is `{MODEL}`.",
        "",
        f"- calls used **{CALLS}** / cap **{CAP}**",
        f"- tokens prompt {USAGE['prompt_tokens']} completion {USAGE['completion_tokens']} (~${usd:.3f} at $2.50/$10 per M)",
        f"- fingerprints: {dict(FINGERPRINTS)}",
        f"- elapsed_s {round(time.time() - t0, 1)}",
        "",
        "## HO-120 strict buckets",
        "",
        f"- gpt-4o: {dict(c4)}  CORRECT={c4.get('CORRECT', 0)} / 120",
        f"- gpt-4o-mini (stored): {dict(cmini)}  CORRECT={cmini.get('CORRECT', 0)} / 120",
        f"- majority claim differs from mini: **{len([r for r in maj_vs_mini if r['set']=='HO-120'])}** / 120",
        "",
        "## Correct per family (strict, 20 each)",
        "",
        "| family | gpt-4o | gpt-4o-mini |",
        "| --- | ---: | ---: |",
    ]
    for fam in L.FAMILIES:
        lines.append(
            f"| {fam} | {fam_strict[fam].get('CORRECT', 0)} | {mini_fam[fam].get('CORRECT', 0)} |"
        )
    lines += [
        "",
        "## 18 controls",
        "",
        f"- gpt-4o named a cause: **{named_ctl}** / 18",
        f"- mini named a cause: **{mini_named_ctl}** / 18",
        "",
        "## Majority diffs vs mini (first 25)",
        "",
    ]
    show = maj_vs_mini[:25]
    if not show:
        lines.append("none")
    else:
        for r in show:
            lines.append(
                f"- {r['scenario']}: mini `{r['mini_claim']}` → gpt-4o `{r['gpt4o_claim']}` "
                f"(mini {r['mini_strict']} / 4o {r['gpt4o_strict']})"
            )
        if len(maj_vs_mini) > 25:
            lines.append(f"- … {len(maj_vs_mini) - 25} more")
    L.write_text(OUT / "RESULTS.md", "\n".join(lines) + "\n")
    print("HO-120 gpt-4o strict", dict(c4), "CORRECT", c4.get("CORRECT", 0))
    print("vs mini majority diffs", len(maj_vs_mini), "calls", CALLS)
    print("wrote", OUT / "RESULTS.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
