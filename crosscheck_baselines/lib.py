"""Shared paths and helpers for the diagnosis cross-check.

Writes only under crosscheck_baselines/. Reads stored results elsewhere.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO = Path(__file__).resolve().parents[1]
CP = REPO / "coral_pipeline"
KIOS = REPO / "kios-main"
HERE = Path(__file__).resolve().parent
KPY = str(KIOS / ".venv" / "bin" / "python")

HO = CP / "btrace_outputs" / "heldout120"
HO_SCEN = HO / "scenarios"
HO_MANIFEST = HO / "FREEZE_MANIFEST.json"
DIAG18 = HO / "v1_2_18flag" / "diagnosis" / "ho18"
DIAG18_RAW = DIAG18 / "raw_btrace"
FLAGS18 = (
    CP
    / "btrace_outputs"
    / "final"
    / "arms"
    / "frozen"
    / "scenarios"
    / "DM006"
    / "D1"
    / "attempt_1"
    / "flags.json"
)

HP = CP / "heldout_paper"
BASE_RUNS = HP / "baselines" / "runs"
M2_RUN = BASE_RUNS / "m2_llm"
BL_RUN = BASE_RUNS / "baselines"

CTL_SCEN = HP / "controls" / "scenarios"
CTL_MANIFEST = HP / "controls" / "FREEZE_MANIFEST.json"
CTL_BTC = HP / "raw" / "controls_btcause" / "diagnosis" / "new18"
CTL_BTC_RAW = CTL_BTC / "raw_btrace"
CTL_M2 = HP / "controls" / "llm_new" / "runs" / "m2_llm"

CONTENT_FILES = [
    "clean_tree.json",
    "faulted_tree.json",
    "tree_diff.json",
    "mutation.json",
    "oracle.json",
    "ground_truth_remedy.json",
    "world_initial.json",
    "scenario.json",
]

FAMILIES = [
    "STRUCTURAL",
    "DEPENDENCY",
    "SEMANTIC",
    "RUNTIME",
    "INITIAL_STATE",
    "DECORATOR_MEMORY",
]
METHODS = ["M0", "M1", "M2", "B1", "B1P", "B2", "BTCause"]
FOCUS = ["M0", "M2", "B1", "BTCause"]
ABSTAIN = frozenset(
    {
        "UNKNOWN",
        "MULTIPLE",
        "NO_REPLAY_CONFIRMED_ROOT",
        "NONE",
        "",
        "NULL",
    }
)

BUCKET_MAP = {
    "CONFIRMED_CORRECT": "CORRECT",
    "WRONG_RESOLVED": "WRONG",
    "UNKNOWN": "UNKNOWN",
    "MULTIPLE": "MULTIPLE",
}


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, obj: Any) -> None:
    path = Path(path)
    if HERE not in path.resolve().parents and path.resolve() != HERE:
        raise SystemExit(f"refusing write outside crosscheck_baselines/: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)


def write_text(path: Path, text: str) -> None:
    path = Path(path)
    if HERE not in path.resolve().parents and path.resolve() != HERE:
        raise SystemExit(f"refusing write outside crosscheck_baselines/: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def sha256_obj(obj: Any) -> str:
    text = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def content_hash(sdir: Path) -> str:
    parts = {name: sha256_obj(read_json(sdir / name)) for name in CONTENT_FILES}
    return sha256_obj(parts)


def scenario_ids(root: Path, prefix: str | None = None) -> List[str]:
    ids = sorted(p.name for p in root.iterdir() if p.is_dir())
    if prefix:
        ids = [i for i in ids if i.startswith(prefix)]
    return ids


def ho_ids() -> List[str]:
    return scenario_ids(HO_SCEN, "HO-")


def ctl_ids() -> List[str]:
    return scenario_ids(CTL_SCEN, "HO-NC")


def oracle(sid: str) -> Dict[str, Any]:
    if sid.startswith("HO-NC"):
        return read_json(CTL_SCEN / sid / "oracle.json")
    return read_json(HO_SCEN / sid / "oracle.json")


def mutation(sid: str) -> Dict[str, Any]:
    if sid.startswith("HO-NC"):
        p = CTL_SCEN / sid / "mutation.json"
    else:
        p = HO_SCEN / sid / "mutation.json"
    return read_json(p) if p.is_file() else {}


def clean_tree(sid: str) -> Optional[Dict[str, Any]]:
    if sid.startswith("HO-NC"):
        p = CTL_SCEN / sid / "clean_tree.json"
    else:
        p = HO_SCEN / sid / "clean_tree.json"
    return read_json(p) if p.is_file() else None


def is_control(sid: str) -> bool:
    return sid.startswith("HO-NC") or sid.startswith("NC")


def family_of(sid: str) -> Optional[str]:
    if is_control(sid):
        return None
    return oracle(sid).get("report_family")


def fault_type_of(sid: str) -> Optional[str]:
    if is_control(sid):
        o = oracle(sid)
        return o.get("fault_type")
    o = oracle(sid)
    ft = o.get("fault_type")
    if ft == "parameter_grounding":
        return f"parameter_grounding_{o.get('fault_subtype')}"
    return ft


def bucketize(outcome: str) -> str:
    return BUCKET_MAP.get(outcome, outcome)


def named_a_cause(promoted: Any) -> bool:
    if not promoted:
        return False
    return str(promoted).strip().upper() not in ABSTAIN


def stored_methods(sid: str) -> Dict[str, Any]:
    return read_json(BL_RUN / "scenarios" / sid / "methods.json")


def stored_m2(sid: str) -> Dict[str, Any]:
    if sid.startswith("HO-NC"):
        return read_json(CTL_M2 / "scenarios" / sid / "m2.json")
    return read_json(M2_RUN / "scenarios" / sid / "m2.json")


def stored_btcause_step16(sid: str) -> Dict[str, Any]:
    if sid.startswith("HO-NC"):
        p = CTL_BTC_RAW / sid / "step16_final_causal_diagnosis.json"
    else:
        p = DIAG18_RAW / sid / "step16_final_causal_diagnosis.json"
    return read_json(p)


def stored_tick_capture(sid: str) -> Dict[str, Any]:
    if sid.startswith("HO-NC"):
        p = CTL_BTC_RAW / sid / "step1_tick_capture.json"
    else:
        p = DIAG18_RAW / sid / "step1_tick_capture.json"
    return read_json(p)


def stored_gaps(sid: str) -> Dict[str, Any]:
    if sid.startswith("HO-NC"):
        p = CTL_BTC_RAW / sid / "step9_causal_gaps.json"
    else:
        p = DIAG18_RAW / sid / "step9_causal_gaps.json"
    return read_json(p)


def claim_of(rec: Dict[str, Any]) -> Optional[str]:
    return rec.get("primary_root_cause_v2_display") or rec.get("primary_root_cause_v2")


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: Optional[List[str]] = None) -> None:
    if not rows:
        write_text(path, "")
        return
    fields = fieldnames or list(rows[0].keys())
    path = Path(path)
    if HERE not in path.resolve().parents and path.resolve() != HERE:
        raise SystemExit(f"refusing write outside crosscheck_baselines/: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow(row)


def norm_subject(s: Optional[str]) -> str:
    text = re.sub(r"\s+", " ", str(s or "").strip().lower())
    text = re.sub(
        r"^(action|precondition|selector|target|sequence|inverter|timeout|retry|repeat)\s*:\s*",
        "",
        text,
        flags=re.I,
    )
    return text


def control_label(named: bool, abstain: bool) -> str:
    if abstain and not named:
        return "abstained"
    if named:
        return "named_a_cause"
    return "not_applicable"
