#!/usr/bin/env python3
"""Four labeled diagnosis arms + BTCause timing.

Write-only under crosscheck_baselines/unbiased_arms/. Does not edit stored
M0/M2/B1/BTCause outputs, prompts, or scorers.

Arms
----
M0              failed-node reporting (no LLM)
M2_failed_node  frozen PAPER-LLM-DX-v1 bundle (observed_failed_node + step8 contracts)
M2_raw          tree + tick summary + world + mission outcome only
M2_gaps         M2_raw + unordered UNSATISFIED_REQUIREMENT gaps (no failed-skill filter)

LLM protocol: gpt-4o-mini, temperature 0, 3 reps, modal aggregate, hard call cap.
Scorers: SCORE-003 (score_diagnosis) and independent_identity_v1. Both reported.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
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
import independent_score as IND  # noqa: E402

os.environ["HP_ROOT"] = str(L.HERE / "unbiased_arms" / "_scratch")
os.environ["HP_SCEN"] = str(L.HO_SCEN)
os.environ["HP_BTC"] = str(L.DIAG18_RAW)
(L.HERE / "unbiased_arms" / "_scratch").mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(L.HP / "scripts"))
import frozen_run_m2 as FM  # noqa: E402
import experiments.paper_evaluation_redesign.run_m2_llm_diagnosis as m2  # noqa: E402
import corpus  # noqa: E402
from experiments.paper_evaluation_redesign.paper_match_001 import (  # noqa: E402
    _node_names,
    score_diagnosis,
)

MODEL = m2.MODEL  # gpt-4o-mini — frozen paper model
TEMPERATURE = 0.0
REPS = 3
WORKERS = 6
OUT = L.HERE / "unbiased_arms"
BUCKET = {
    "CONFIRMED_CORRECT": "CORRECT",
    "WRONG_RESOLVED": "WRONG",
    "UNKNOWN": "UNKNOWN",
    "MULTIPLE": "MULTIPLE",
}
LLM_ARMS = ("M2_failed_node", "M2_raw", "M2_gaps")
ALL_ARMS = ("M0",) + LLM_ARMS

SCHEMA_BLOCK = """Schema:
{
  "predicted_causal_subject": "<BT node or state subject string, or null>",
  "predicted_causal_variable": "<optional causal variable string, or null>",
  "predicted_fault_type": "<taxonomy fault type string or UNKNOWN>",
  "abstain": true/false,
  "confidence": <number 0-1 or null>
}

If evidence is insufficient for a unique causal subject, set abstain=true and predicted_causal_subject=null.

EVIDENCE:
{EVIDENCE_BUNDLE_JSON}
"""

PROMPT_RAW = """You are a diagnostic analyst for Behavior Tree execution failures in a robot assembly domain.

Given the evidence below, return ONLY a JSON object matching the schema. Do not include chain-of-thought or explanation text outside JSON.

Evidence classes provided:
- Behavior tree structure (JSON)
- Execution tick trace with node SUCCESS/FAILURE
- Mission outcome (success or failure)
- Relevant world-state relations/properties available to the symbolic runner

Forbidden: oracle labels, expected fault type, benchmark answers, diagnosis/repair outcomes, scenario IDs as hints, a distinguished failed-node field, behavior-contract dumps, causal-gap lists.

""" + SCHEMA_BLOCK

PROMPT_GAPS = """You are a diagnostic analyst for Behavior Tree execution failures in a robot assembly domain.

Given the evidence below, return ONLY a JSON object matching the schema. Do not include chain-of-thought or explanation text outside JSON.

Evidence classes provided:
- Behavior tree structure (JSON)
- Execution tick trace with node SUCCESS/FAILURE
- Mission outcome (success or failure)
- Relevant world-state relations/properties available to the symbolic runner
- Unordered unsatisfied-requirement gaps (consumer, predicate, tick). No gap is pre-selected as the winner.

Forbidden: oracle labels, expected fault type, benchmark answers, diagnosis/repair outcomes, scenario IDs as hints, a distinguished failed-node field.

""" + SCHEMA_BLOCK

PROMPTS = {
    "M2_failed_node": m2.PROMPT_TEMPLATE,
    "M2_raw": PROMPT_RAW,
    "M2_gaps": PROMPT_GAPS,
}
PROMPT_IDS = {
    "M2_failed_node": m2.PROMPT_ID,
    "M2_raw": "PAPER-LLM-DX-v1-raw",
    "M2_gaps": "PAPER-LLM-DX-v1-gaps",
}

CALLS = 0
CAP = 0
LOCK = threading.Lock()
FINGERPRINTS = Counter()
USAGE = {"prompt_tokens": 0, "completion_tokens": 0}


def scen_root(sid: str) -> Path:
    return L.CTL_SCEN if sid.startswith("HO-NC") else L.HO_SCEN


def btc_raw(sid: str) -> Path:
    return L.CTL_BTC_RAW if sid.startswith("HO-NC") else L.DIAG18_RAW


def leak_check(bundle: dict, sid: str, arm: str) -> None:
    blob = json.dumps(bundle, default=str)
    for bad in m2.FORBIDDEN_EVIDENCE_KEYS:
        if bad in blob.lower():
            raise RuntimeError(f"evidence leak keyword {bad} in {arm} bundle for {sid}")


def contracts_from_step8(sid: str) -> dict:
    p = btc_raw(sid) / sid / "step8_semantics.json"
    if not p.is_file():
        return {"requires": [], "provides": []}
    blob = L.read_json(p)
    requires, provides = [], []
    for bc in blob.get("behavior_contracts") or []:
        bid = bc.get("behavior_id")
        for req in bc.get("requires") or []:
            requires.append({"behavior": bid, "requirement": req})
        for prov in bc.get("provides") or []:
            provides.append({"behavior": bid, "provision": prov})
    return {"requires": requires[:40], "provides": provides[:40]}


def sanitize_gaps(sid: str) -> list:
    blob = L.stored_gaps(sid)
    out = []
    for g in blob.get("gaps") or []:
        if g.get("gap_type") != "UNSATISFIED_REQUIREMENT":
            continue
        pred = g.get("state_predicate") or {}
        out.append(
            {
                "gap_type": g.get("gap_type"),
                "consumer_behavior": g.get("consumer_behavior"),
                "producer_behavior": g.get("producer_behavior"),
                "predicate_key": pred.get("key"),
                "predicate_value": pred.get("value"),
                "predicate_negated": pred.get("negated"),
                "expected": g.get("expected"),
                "observed": g.get("observed"),
                "tick": g.get("tick"),
                "producer_candidates": (g.get("producer_candidates") or [])[:8],
            }
        )
    out.sort(
        key=lambda x: (
            x.get("tick") is None,
            x.get("tick") if x.get("tick") is not None else 0,
            str(x.get("consumer_behavior") or ""),
            str(x.get("predicate_key") or ""),
        )
    )
    return out[:40]


def execute(sid: str, run) -> tuple[dict, object, float]:
    payload = L.read_json(scen_root(sid) / sid / "scenario.json")
    tree, world = payload["behavior_tree"], payload["initial_world_state"]
    rt = payload.get("runtime_faults") or {}
    t0 = time.perf_counter()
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
    return payload, res, time.perf_counter() - t0


def failed_name(res) -> str | None:
    fn = res.final_node or None
    if isinstance(fn, dict) and fn.get("name"):
        return str(fn.get("name"))
    return None


def base_fields(payload, res) -> dict:
    world = payload["initial_world_state"]
    return {
        "behavior_tree": payload["behavior_tree"],
        "tick_trace_summary": m2._summarize_ticks(res.tick_records),
        "execution_result": "failure" if res.result != "success" else "success",
        "world_state_snapshot": {
            "relations": (world.get("relations") or [])[:30],
            "objects": (world.get("objects") or [])[:30],
        },
    }


def build_bundles(sid: str, payload, res) -> dict:
    base = base_fields(payload, res)
    failed = failed_name(res)
    bundles = {
        "M2_failed_node": {
            **base,
            "observed_failed_node": failed,
            "behavior_contracts": contracts_from_step8(sid),
        },
        "M2_raw": dict(base),
        "M2_gaps": {**base, "unsatisfied_requirement_gaps": sanitize_gaps(sid)},
    }
    for arm, bundle in bundles.items():
        leak_check(bundle, sid, arm)
    return bundles


def record_call() -> None:
    global CALLS
    with LOCK:
        if CALLS >= CAP:
            raise SystemExit(f"STOP: model calls would exceed cap {CAP}")
        CALLS += 1
        L.write_json(
            OUT / "CALL_COUNTER.json",
            {"planned": CAP, "cap": CAP, "used": CALLS, "utc": L.utc()},
        )


def call_llm(prompt: str) -> tuple[str, dict]:
    from openai import OpenAI

    record_call()
    client = OpenAI(timeout=m2.TIMEOUT_S)
    t0 = time.perf_counter()
    resp = client.chat.completions.create(
        model=MODEL,
        temperature=TEMPERATURE,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
    )
    elapsed = time.perf_counter() - t0
    text = resp.choices[0].message.content or ""
    usage = getattr(resp, "usage", None)
    meta = {
        "id": getattr(resp, "id", None),
        "model": getattr(resp, "model", None),
        "system_fingerprint": getattr(resp, "system_fingerprint", None),
        "elapsed_s": elapsed,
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
        USAGE["prompt_tokens"] += meta["usage"]["prompt_tokens"] or 0
        USAGE["completion_tokens"] += meta["usage"]["completion_tokens"] or 0
    return text, meta


def run_trial(arm: str, sid: str, rep: int, bundle: dict) -> dict:
    raw_path = OUT / "raw_responses" / arm / f"{sid}_rep{rep}.json"
    prompt = PROMPTS[arm].replace(
        "{EVIDENCE_BUNDLE_JSON}", json.dumps(bundle, sort_keys=True, default=str)
    )
    prompt_hash = m2._fp_obj(PROMPTS[arm])
    L.write_text(OUT / "prompts" / arm / f"{sid}_rep{rep}.txt", prompt)
    if raw_path.is_file():
        stored = L.read_json(raw_path)
        trial = stored.get("trial") or {}
        trial["parsed_response"] = stored.get("parsed_response")
        trial["raw_response"] = stored.get("raw_response")
        trial["resumed"] = True
        return trial

    row = {
        "arm": arm,
        "scenario_id": sid,
        "repetition": rep,
        "model": MODEL,
        "temperature": TEMPERATURE,
        "prompt_version": PROMPT_IDS[arm],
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
        "elapsed_s": None,
        "attempt_elapsed_s": [],
        "system_fingerprints": [],
        "response_models": [],
        "resumed": False,
    }
    t_all = time.perf_counter()
    for attempt in range(m2.MAX_JSON_RETRIES + 1):
        try:
            raw, meta = call_llm(prompt)
            row["raw_response"] = raw
            row["system_fingerprints"].append(meta.get("system_fingerprint"))
            row["response_models"].append(meta.get("model"))
            row["attempt_elapsed_s"].append(meta.get("elapsed_s"))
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
    row["elapsed_s"] = round(time.perf_counter() - t_all, 4)
    L.write_json(
        raw_path,
        {
            "trial": {k: v for k, v in row.items() if k != "parsed_response"},
            "parsed_response": row.get("parsed_response"),
            "raw_response": row.get("raw_response"),
            "timestamp_utc": L.utc(),
        },
    )
    return row


def with_tree_names(sid: str, oracle: dict) -> dict:
    if oracle.get("tree_node_names"):
        return oracle
    tree = L.clean_tree(sid)
    if tree is None:
        return oracle
    o = dict(oracle)
    o["tree_node_names"] = _node_names(tree)
    return o


def score_rec(method: str, sid: str, diag: dict, abstain: bool, node_name, extra: dict) -> dict:
    oracle = with_tree_names(sid, L.oracle(sid))
    payload = L.read_json(scen_root(sid) / sid / "scenario.json")
    index = FM.name_to_node_ids(payload["behavior_tree"])
    sd = score_diagnosis(diag, oracle)
    rec = {
        "method": method,
        "scenario_id": sid,
        "abstain": bool(abstain),
        "primary_root_cause_v2": diag.get("primary_root_cause_v2"),
        "primary_root_cause_v2_display": diag.get("primary_root_cause_v2_display"),
        "primary_root_cause": {
            "node_name": None if abstain else node_name,
            "node_id": None if abstain else FM.resolve_node_id(node_name, index),
            "display": (diag.get("primary_root_cause") or {}).get("display"),
            "metadata": (diag.get("primary_root_cause") or {}).get("metadata"),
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
        **extra,
    }
    rec["identity"] = IND.score(oracle, rec)
    return rec


def subject_diag(predicted, oracle) -> dict:
    diag = {
        "primary_root_cause_v2": predicted,
        "primary_root_cause_v2_display": predicted,
        "cause_type": None,
        "primary_root_cause": {
            "display": predicted,
            "metadata": {"subject": predicted, "subject_required": predicted},
            "counterfactual_repair": None,
        },
    }
    family = oracle.get("fault_family") or oracle.get("raw_fault_family") or ""
    if family in ("WRONG_PARAMETER_BINDING", "PARAMETER_GROUNDING") and predicted:
        diag["primary_root_cause"]["counterfactual_repair"] = f"Parameter({predicted})={predicted}"
    return diag


def finish_m0(sid: str, res, execution_s: float) -> dict:
    oracle = L.oracle(sid)
    t0 = time.perf_counter()
    name = failed_name(res)
    diagnose_s = time.perf_counter() - t0
    abstain = name is None
    diag = subject_diag(name if not abstain else "UNKNOWN", oracle)
    rec = score_rec(
        "M0",
        sid,
        diag,
        abstain,
        name,
        {
            "timing": {
                "execution_s": round(execution_s, 6),
                "diagnose_s": round(diagnose_s, 6),
                "total_s": round(execution_s + diagnose_s, 6),
                "n_llm_calls": 0,
            },
            "selection_rule": "failed-node reporting: TreeResult.final_node['name']",
        },
    )
    L.write_json(OUT / "scenarios" / "M0" / f"{sid}.json", rec)
    return rec


def finish_llm(arm: str, sid: str, rows: list, execution_s: float, n_gaps=None) -> dict:
    oracle = L.oracle(sid)
    agg = m2._modal_aggregate(rows)
    modal = agg["modal_prediction"]
    abstain = bool(agg["aggregated_abstain"]) or not modal
    key = "MULTIPLE" if agg["aggregated_label"] == "MULTIPLE" else ("UNKNOWN" if abstain else modal)
    diag = subject_diag(key if abstain else modal, oracle)
    trial_times = [float(r.get("elapsed_s") or 0.0) for r in rows]
    diagnose_s = sum(trial_times)
    rec = score_rec(
        arm,
        sid,
        diag,
        abstain,
        None if abstain else modal,
        {
            "timing": {
                "execution_s": round(execution_s, 6),
                "diagnose_s": round(diagnose_s, 6),
                "diagnose_if_3way_parallel_s": round(max(trial_times) if trial_times else 0.0, 6),
                "per_trial_s": [round(x, 6) for x in trial_times],
                "total_s": round(execution_s + diagnose_s, 6),
                "n_llm_calls": len(rows),
            },
            "selection_rule": f"{PROMPT_IDS[arm]} / {MODEL} / temp {TEMPERATURE} / {REPS} reps / modal",
            "selection_detail": {
                "aggregation": agg,
                "trials": [{k: v for k, v in r.items() if k != "raw_response"} for r in rows],
                "n_gaps": n_gaps,
            },
        },
    )
    L.write_json(OUT / "scenarios" / arm / f"{sid}.json", rec)
    return rec


def stats(xs: list[float]) -> dict:
    vals = [float(x) for x in xs if x is not None]
    if not vals:
        return {"n": 0}
    s = sorted(vals)
    n = len(s)
    return {
        "n": n,
        "mean": round(sum(s) / n, 4),
        "median": round(statistics.median(s), 4),
        "p95": round(s[min(n - 1, int(round(0.95 * (n - 1))))], 4),
        "min": round(s[0], 4),
        "max": round(s[-1], 4),
        "sum": round(sum(s), 2),
    }


def row_of(arm: str, sid: str, rec: dict) -> dict:
    control = L.is_control(sid)
    named = (not rec.get("abstain")) and bool(rec.get("primary_root_cause_v2_display"))
    if named and str(rec.get("primary_root_cause_v2_display")).upper() in L.ABSTAIN:
        named = False
    return {
        "arm": arm,
        "scenario": sid,
        "set": "controls" if control else "HO-120",
        "family": None if control else L.family_of(sid),
        "claim": rec.get("primary_root_cause_v2_display"),
        "abstain": rec.get("abstain"),
        "named_a_cause": named,
        "score003_strict": rec["scoring"]["strict"]["bucket"],
        "score003_loose": rec["scoring"]["loose"]["bucket"],
        "identity_strict": rec["identity"]["strict_bucket"],
        "identity_loose": rec["identity"]["loose_bucket"],
        "execution_s": rec["timing"]["execution_s"],
        "diagnose_s": rec["timing"]["diagnose_s"],
        "total_s": rec["timing"]["total_s"],
        "n_llm_calls": rec["timing"].get("n_llm_calls", 0),
        "copies_m0": None,
    }


def write_protocol(ids: list[str]) -> None:
    L.write_json(
        OUT / "PROTOCOL.json",
        {
            "utc": L.utc(),
            "corpus": "HO-120 + 18 HO-NC controls",
            "n_scenarios": len(ids),
            "model": MODEL,
            "temperature": TEMPERATURE,
            "reps": REPS,
            "aggregation": "modal over 3 reps (frozen _modal_aggregate)",
            "hard_call_cap": CAP,
            "arms": {
                "M0": "failed-node reporting from TreeResult.final_node; no LLM",
                "M2_failed_node": "frozen PAPER-LLM-DX-v1: tree, ticks, observed_failed_node, contracts, world, outcome",
                "M2_raw": "tree, ticks, world, outcome only — no failed-node field, no contracts, no gaps",
                "M2_gaps": "M2_raw plus unordered UNSATISFIED_REQUIREMENT gaps, not filtered by failed skill, no winner",
            },
            "btcause": "frozen 18-flag rediagnose per scenario; simulate_s + diagnose_s timed separately",
            "scorers": ["BTRACE-SCORE-003 score_diagnosis", "independent_identity_v1"],
            "timing_definitions": {
                "execution_s": "symbolic run used to build the bundle (M0/M2) or BTCause simulate()",
                "diagnose_s": "M0: extract final_node; M2: sum of 3 API-call walls; BTCause: diagnose() after simulate",
                "total_s": "execution_s + diagnose_s",
            },
            "prompt_hashes": {arm: m2._fp_obj(PROMPTS[arm]) for arm in LLM_ARMS},
            "writes_only": str(OUT),
        },
    )
    for arm, text in PROMPTS.items():
        L.write_text(OUT / "prompt_templates" / f"{arm}.txt", text)


def summarize_arm(rows: list[dict], arm: str) -> dict:
    ho = [r for r in rows if r["arm"] == arm and r["set"] == "HO-120"]
    ctl = [r for r in rows if r["arm"] == arm and r["set"] == "controls"]
    c003 = Counter(r["score003_strict"] for r in ho)
    cid = Counter(r["identity_strict"] for r in ho)
    fam = defaultdict(lambda: Counter())
    fam_id = defaultdict(lambda: Counter())
    for r in ho:
        if r["family"]:
            fam[r["family"]][r["score003_strict"]] += 1
            fam_id[r["family"]][r["identity_strict"]] += 1
    return {
        "arm": arm,
        "ho120_score003": dict(c003),
        "ho120_identity": dict(cid),
        "ho120_correct_score003": c003.get("CORRECT", 0),
        "ho120_correct_identity": cid.get("CORRECT", 0),
        "controls_named_a_cause": sum(1 for r in ctl if r["named_a_cause"]),
        "controls_abstain": sum(1 for r in ctl if r["abstain"]),
        "per_family_score003_correct": {f: fam[f].get("CORRECT", 0) for f in L.FAMILIES},
        "per_family_identity_correct": {f: fam_id[f].get("CORRECT", 0) for f in L.FAMILIES},
        "timing_ho120_execution": stats([r["execution_s"] for r in ho]),
        "timing_ho120_diagnose": stats([r["diagnose_s"] for r in ho]),
        "timing_ho120_total": stats([r["total_s"] for r in ho]),
        "timing_all_diagnose": stats([r["diagnose_s"] for r in ho + ctl]),
        "timing_all_total": stats([r["total_s"] for r in ho + ctl]),
    }


def md_table(headers, rows) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" if i == 0 else "---:" for i in range(len(headers))) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def write_results(rows: list[dict], summaries: dict, btcause: dict | None, batch_s: dict) -> None:
    lines = [
        "# Unbiased-arms diagnosis run",
        "",
        "Four labeled arms on HO-120 + 18 controls. Model is the frozen paper LLM",
        f"`{MODEL}`, temperature {TEMPERATURE}, {REPS} reps, modal aggregate.",
        "M2_failed_node is the current stacked protocol (failed node in the bundle).",
        "M2_raw is the honest LLM diagnoser. M2_gaps tests ranking among unordered gaps.",
        "M0 is failed-node reporting with no LLM. BTCause is timed separately with the frozen 18-flag stack.",
        "",
        f"- LLM calls used **{CALLS}** / cap **{CAP}**",
        f"- tokens prompt {USAGE['prompt_tokens']} completion {USAGE['completion_tokens']}",
        f"- fingerprints: {dict(FINGERPRINTS)}",
        f"- bundle+M0 wall_s {batch_s.get('bundle_m0')}",
        f"- LLM wall_s {batch_s.get('llm')}",
        f"- BTCause wall_s {batch_s.get('btcause')}",
        "",
        "## HO-120 SCORE-003 strict",
        "",
    ]
    lines += md_table(
        ["arm", "CORRECT", "WRONG", "UNKNOWN", "MULTIPLE"],
        [
            [
                arm,
                summaries[arm]["ho120_score003"].get("CORRECT", 0),
                summaries[arm]["ho120_score003"].get("WRONG", 0),
                summaries[arm]["ho120_score003"].get("UNKNOWN", 0),
                summaries[arm]["ho120_score003"].get("MULTIPLE", 0),
            ]
            for arm in list(ALL_ARMS) + (["BTCause"] if "BTCause" in summaries else [])
        ],
    )
    lines += ["", "## HO-120 independent identity (planted subject)", "",]
    lines += md_table(
        ["arm", "CORRECT", "WRONG", "UNKNOWN", "MULTIPLE"],
        [
            [
                arm,
                summaries[arm]["ho120_identity"].get("CORRECT", 0),
                summaries[arm]["ho120_identity"].get("WRONG", 0),
                summaries[arm]["ho120_identity"].get("UNKNOWN", 0),
                summaries[arm]["ho120_identity"].get("MULTIPLE", 0),
            ]
            for arm in list(ALL_ARMS) + (["BTCause"] if "BTCause" in summaries else [])
        ],
    )
    lines += ["", "## SCORE-003 CORRECT per family (20 each)", "",]
    fam_headers = ["arm"] + list(L.FAMILIES)
    lines += md_table(
        fam_headers,
        [
            [arm] + [summaries[arm]["per_family_score003_correct"].get(f, 0) for f in L.FAMILIES]
            for arm in list(ALL_ARMS) + (["BTCause"] if "BTCause" in summaries else [])
        ],
    )
    lines += ["", "## 18 controls (named a cause = false alarm)", "",]
    lines += md_table(
        ["arm", "named_a_cause", "abstain"],
        [
            [arm, summaries[arm]["controls_named_a_cause"], summaries[arm]["controls_abstain"]]
            for arm in list(ALL_ARMS) + (["BTCause"] if "BTCause" in summaries else [])
        ],
    )
    lines += [
        "",
        "## Mean time per scenario (HO-120)",
        "",
        "diagnose_s is the method cost after the trace exists. For M2 that is the sum of 3 API calls",
        "(sequential equivalent of the frozen 3-rep protocol). total_s adds the symbolic execution.",
        "",
    ]
    time_rows = []
    for arm in list(ALL_ARMS) + (["BTCause"] if "BTCause" in summaries else []):
        s = summaries[arm]
        time_rows.append(
            [
                arm,
                s["timing_ho120_execution"].get("mean", ""),
                s["timing_ho120_diagnose"].get("mean", ""),
                s["timing_ho120_total"].get("mean", ""),
                s["timing_ho120_diagnose"].get("median", ""),
                s["timing_ho120_diagnose"].get("p95", ""),
            ]
        )
    lines += md_table(
        ["arm", "mean exec_s", "mean diagnose_s", "mean total_s", "median diagnose_s", "p95 diagnose_s"],
        time_rows,
    )
    copies = sum(
        1
        for r in rows
        if r["arm"] == "M2_failed_node" and r["set"] == "HO-120" and r.get("copies_m0")
    )
    lines += [
        "",
        "## Bias check (not a target)",
        "",
        f"- M2_failed_node majority equals M0 claim on HO-120: **{copies}** / 120",
        "",
    ]
    if btcause:
        lines += [
            "## BTCause batch",
            "",
            f"- HO-120 n={btcause.get('n_ho')} wall_s={btcause.get('wall_ho')}",
            f"- controls n={btcause.get('n_ctl')} wall_s={btcause.get('wall_ctl')}",
            f"- prior X4 batch (same stack): HO-120 448.78s / 120, controls 3.17s / 18",
            "",
        ]
    L.write_text(OUT / "RESULTS.md", "\n".join(lines) + "\n")


def time_btcause_pass(name: str, corpus: Path, expect: str, dest: Path, ids: list[str]) -> tuple[list[dict], float]:
    """Per-scenario frozen 18-flag diagnosis, timed. Called after LLM so openai patch is OK."""
    sys.path.insert(0, str(L.CP / "btrace_outputs" / "closed_loop_120_run"))
    import cl120_lib as CL

    CL.CORPUS = corpus
    CL.SCEN = corpus / "scenarios"
    CL.DIAG = corpus / "diagnosis"
    CL.DIAG_RAW = CL.DIAG / "raw_btrace"
    CL.OUT = dest / "_cl120_default_out"
    CL.EXPECT_CORPUS = expect
    CL._BUCKETS = None
    os.environ["BTRACE_CORPUS_ROOT"] = str(corpus)

    sys.path.insert(0, str(L.CP / "btrace_outputs" / "final"))
    import rediagnose as RD

    for k in RD.TASK2_FLAGS:
        os.environ.pop(k, None)
    for k in list(RD.BASE_STACK):
        os.environ.pop(k, None)
    os.environ.update(RD.BASE_STACK)
    os.environ.setdefault("PYTHONHASHSEED", "0")
    os.environ.pop("DET_ONLY_OUT_ROOT", None)

    sys.path.insert(0, str(L.CP / "btrace_outputs" / "deterministic_only_120"))
    import dlib as D

    D.OUT = dest
    D.EXPECT_CORPUS = expect
    D.bootstrap()
    from dlib import L as DL
    sys.path.insert(0, str(D.LOOP_RUN))
    import repair_loop120 as RL

    dest.mkdir(parents=True, exist_ok=True)
    rows = []
    t_batch = time.perf_counter()
    for i, sid in enumerate(ids, 1):
        t0 = time.perf_counter()
        payload = DL.scenario_payload(sid)
        tree, world = DL.faulted_tree(sid), payload["initial_world_state"]
        t1 = time.perf_counter()
        trace = DL.simulate(sid, tree, world)
        t2 = time.perf_counter()
        out = dest / "scen" / sid
        out.mkdir(parents=True, exist_ok=True)
        d = RL.diagnose(sid, tree, world, trace, out, canonical=False)
        t3 = time.perf_counter()
        src = out / "raw_btrace"
        want = dest / "raw_btrace" / sid
        want.parent.mkdir(parents=True, exist_ok=True)
        if want.exists():
            shutil.rmtree(want)
        src.rename(want)
        step16 = L.read_json(want / "step16_final_causal_diagnosis.json")
        fc = step16.get("final_causal_diagnosis") or step16
        claim = fc.get("primary_root_cause_v2_display") or fc.get("primary_root_cause_v2")
        abstain = (not claim) or str(claim).strip().upper() in L.ABSTAIN
        diag = {
            "primary_root_cause_v2": fc.get("primary_root_cause_v2"),
            "primary_root_cause_v2_display": fc.get("primary_root_cause_v2_display"),
            "cause_type": fc.get("cause_type"),
            "primary_root_cause": fc.get("primary_root_cause"),
        }
        rec = score_rec(
            "BTCause",
            sid,
            diag,
            abstain,
            None if abstain else claim,
            {
                "timing": {
                    "load_s": round(t1 - t0, 6),
                    "execution_s": round(t2 - t1, 6),
                    "diagnose_s": round(t3 - t2, 6),
                    "total_s": round(t3 - t0, 6),
                    "n_llm_calls": 0,
                },
                "diagnosis_id": d.get("diagnosis_id"),
                "selection_rule": "frozen 18-flag BTCause rediagnose",
            },
        )
        L.write_json(OUT / "scenarios" / "BTCause" / f"{sid}.json", rec)
        rows.append(rec)
        if i % 10 == 0 or i == len(ids):
            print(f"  BTCause {name} [{i}/{len(ids)}] {sid} diagnose={t3-t2:.2f}s", flush=True)
    return rows, time.perf_counter() - t_batch


def main() -> int:
    global CAP
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    ap.add_argument("--skip-btcause", action="store_true")
    ap.add_argument("--skip-llm", action="store_true")
    args = ap.parse_args()

    ck = L.read_json(L.HERE / "CHECKSUM.json")
    if not ck["heldout120"]["combined_match"] or not ck["controls"]["combined_match"]:
        print("STOP: corpus checksum mismatch")
        return 2
    if not m2._bootstrap_openai_key() and not args.skip_llm:
        print("STOP: OPENAI_API_KEY not available")
        return 2

    ho_ids = L.ho_ids()
    ctl_ids = L.ctl_ids()
    all_ids = ho_ids + ctl_ids
    if args.only:
        want = {x.strip() for x in args.only.split(",") if x.strip()}
        all_ids = [i for i in all_ids if i in want]
        ho_ids = [i for i in ho_ids if i in want]
        ctl_ids = [i for i in ctl_ids if i in want]
        if not all_ids:
            print("STOP: --only matched nothing")
            return 2

    CAP = 0 if args.skip_llm else len(all_ids) * REPS * len(LLM_ARMS)
    for d in (
        "bundles/M2_failed_node",
        "bundles/M2_raw",
        "bundles/M2_gaps",
        "prompts/M2_failed_node",
        "prompts/M2_raw",
        "prompts/M2_gaps",
        "raw_responses/M2_failed_node",
        "raw_responses/M2_raw",
        "raw_responses/M2_gaps",
        "scenarios/M0",
        "scenarios/M2_failed_node",
        "scenarios/M2_raw",
        "scenarios/M2_gaps",
        "scenarios/BTCause",
        "prompt_templates",
        "btcause/ho120",
        "btcause/controls",
    ):
        (OUT / d).mkdir(parents=True, exist_ok=True)

    L.write_json(
        OUT / "CALL_CAP.json",
        {
            "model": MODEL,
            "temperature": TEMPERATURE,
            "reps": REPS,
            "planned_calls": CAP,
            "hard_cap": CAP,
            "formula": f"{len(all_ids)} scenarios × {len(LLM_ARMS)} LLM arms × {REPS}",
            "skip_llm": bool(args.skip_llm),
        },
    )
    write_protocol(all_ids)
    print(f"unbiased arms n={len(all_ids)} cap={CAP} model={MODEL}", flush=True)

    run = corpus.make_runner()
    bundles = {}
    executions = {}
    m0 = {}
    t_bundle = time.perf_counter()
    for i, sid in enumerate(all_ids, 1):
        payload, res, execution_s = execute(sid, run)
        executions[sid] = execution_s
        b = build_bundles(sid, payload, res)
        bundles[sid] = b
        for arm, bundle in b.items():
            L.write_json(OUT / "bundles" / arm / f"{sid}.json", bundle)
        m0[sid] = finish_m0(sid, res, execution_s)
        if i % 30 == 0 or i == len(all_ids):
            print(f"  bundles+M0 {i}/{len(all_ids)}", flush=True)
    bundle_wall = round(time.perf_counter() - t_bundle, 2)
    print(f"built {len(bundles)} bundle triples + M0 in {bundle_wall}s", flush=True)

    trials = {arm: {sid: [None] * REPS for sid in all_ids} for arm in LLM_ARMS}
    llm_wall = 0.0
    if not args.skip_llm:
        jobs = [(arm, sid, rep) for arm in LLM_ARMS for sid in all_ids for rep in range(1, REPS + 1)]

        def work(job):
            arm, sid, rep = job
            return arm, sid, rep, run_trial(arm, sid, rep, bundles[sid][arm])

        t_llm = time.perf_counter()
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            done = 0
            for arm, sid, rep, row in ex.map(work, jobs):
                trials[arm][sid][rep - 1] = row
                done += 1
                if done % 60 == 0 or done == len(jobs):
                    print(f"  LLM {done}/{len(jobs)} used={CALLS}", flush=True)
        llm_wall = round(time.perf_counter() - t_llm, 2)
        print(f"LLM done calls={CALLS} wall={llm_wall}s", flush=True)

    llm_recs = {arm: {} for arm in LLM_ARMS}
    if not args.skip_llm:
        for arm in LLM_ARMS:
            for sid in all_ids:
                n_gaps = None
                if arm == "M2_gaps":
                    n_gaps = len(bundles[sid][arm].get("unsatisfied_requirement_gaps") or [])
                llm_recs[arm][sid] = finish_llm(
                    arm, sid, trials[arm][sid], executions[sid], n_gaps=n_gaps
                )

    rows = []
    m0_claim = {sid: m0[sid].get("primary_root_cause_v2_display") for sid in all_ids}
    for sid in all_ids:
        r = row_of("M0", sid, m0[sid])
        rows.append(r)
        for arm in LLM_ARMS:
            if args.skip_llm:
                continue
            rr = row_of(arm, sid, llm_recs[arm][sid])
            if arm == "M2_failed_node":
                rr["copies_m0"] = (rr["claim"] == m0_claim[sid]) and (not rr["abstain"])
            rows.append(rr)

    btcause_meta = None
    btcause_wall = 0.0
    if not args.skip_btcause:
        print("BTCause HO-120 timing...", flush=True)
        # Strip runner-only flag so rediagnose arms the sealed 18-flag stack itself.
        for k in list(os.environ):
            if k.startswith("BTRACE_"):
                os.environ.pop(k, None)
        ho_recs, wall_ho = time_btcause_pass(
            "ho18_time",
            L.HO,
            ck["heldout120"]["recomputed_combined_hash"],
            OUT / "btcause" / "ho120",
            ho_ids,
        )
        print("BTCause controls timing...", flush=True)
        for k in list(os.environ):
            if k.startswith("BTRACE_"):
                os.environ.pop(k, None)
        ctl_recs, wall_ctl = time_btcause_pass(
            "new18_time",
            L.HP / "controls",
            ck["controls"]["recomputed_combined_hash"],
            OUT / "btcause" / "controls",
            ctl_ids,
        )
        btcause_wall = round(wall_ho + wall_ctl, 2)
        for rec in ho_recs + ctl_recs:
            rows.append(row_of("BTCause", rec["scenario_id"], rec))
        btcause_meta = {
            "n_ho": len(ho_ids),
            "n_ctl": len(ctl_ids),
            "wall_ho": round(wall_ho, 2),
            "wall_ctl": round(wall_ctl, 2),
        }

    fieldnames = [
        "arm",
        "scenario",
        "set",
        "family",
        "claim",
        "abstain",
        "named_a_cause",
        "score003_strict",
        "score003_loose",
        "identity_strict",
        "identity_loose",
        "execution_s",
        "diagnose_s",
        "total_s",
        "n_llm_calls",
        "copies_m0",
    ]
    L.write_csv(OUT / "per_scenario.csv", rows, fieldnames=fieldnames)

    present = sorted({r["arm"] for r in rows})
    summaries = {arm: summarize_arm(rows, arm) for arm in present}
    L.write_json(
        OUT / "SUMMARY.json",
        {
            "utc": L.utc(),
            "calls": CALLS,
            "cap": CAP,
            "usage": USAGE,
            "fingerprints": dict(FINGERPRINTS),
            "batch_s": {"bundle_m0": bundle_wall, "llm": llm_wall, "btcause": btcause_wall},
            "btcause": btcause_meta,
            "arms": summaries,
        },
    )
    write_results(
        rows,
        summaries,
        btcause_meta,
        {"bundle_m0": bundle_wall, "llm": llm_wall, "btcause": btcause_wall},
    )
    print("wrote", OUT / "RESULTS.md")
    for arm in present:
        s = summaries[arm]
        print(
            f"  {arm}: SCORE-003 CORRECT {s['ho120_correct_score003']}/120 "
            f"identity {s['ho120_correct_identity']}/120 "
            f"ctl_named {s['controls_named_a_cause']}/18 "
            f"mean diagnose_s {s['timing_ho120_diagnose'].get('mean')}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
