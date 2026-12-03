#!/usr/bin/env python3
"""Independent scorer for X5.

Reads ONLY an answer-key oracle and a method's reported strings. Does not import
or copy experiments/paper_evaluation_redesign/paper_match_001.py (or diag_score).

Written definition used here (from the benchmark protocol text, not the scorer
source): a diagnosis that names no unique cause is UNKNOWN or MULTIPLE; otherwise
it is CORRECT if the reported subject identifies the planted subject the oracle
records, else WRONG.

How a reported subject is mapped onto the planted subject
--------------------------------------------------------
1. Planted string = oracle_causal_subject, else expected_causal_subject.
2. Reported string = primary_root_cause_v2_display, else primary_root_cause_v2,
   else the method's `claim` / `predicted_subject`.
3. Kind prefixes (`action:`, `precondition:`, `selector:`, `target:`,
   `sequence:`, `inverter:`, …) and extra whitespace are stripped; comparison is
   case-insensitive.
4. Abstention tokens {UNKNOWN, MULTIPLE, NO_REPLAY_CONFIRMED_ROOT, empty, null}
   never match a planted subject: MULTIPLE if the token is MULTIPLE, else UNKNOWN.
5. Match (CORRECT) if any of:
   a. normalized reported == normalized planted;
   b. normalized planted is a non-empty substring of normalized reported
      (BTCause displays wrap the planted node in a typed claim);
   c. every planted_causes entry (when the oracle lists two or more, e.g. an
      ordering pair or a substitution's two roles) appears as a substring of
      the normalized reported text after the same prefix strip.
6. Otherwise WRONG.

This is the main (strict-style) identity rule. A second, looser text matcher is
the same mapping without requiring all planted_causes members: equal-or-contain
only. Controls have an empty planted subject: a named cause is WRONG under the
identity rule and is separately labelled named_a_cause.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Optional

ABSTAIN = {
    "UNKNOWN",
    "MULTIPLE",
    "NO_REPLAY_CONFIRMED_ROOT",
    "NONE",
    "NULL",
    "",
}
KIND = re.compile(
    r"^(action|precondition|condition|selector|target|sequence|inverter|"
    r"timeout|retry|repeat|parallel|fallback)\s*:\s*",
    re.I,
)


def _norm(s: Optional[str]) -> str:
    text = re.sub(r"\s+", " ", str(s or "").strip().lower())
    text = KIND.sub("", text)
    return text.strip()


def _tokens(s: Optional[str]) -> str:
    return _norm(s)


def planted_subject(oracle: Dict[str, Any]) -> str:
    return str(oracle.get("oracle_causal_subject") or oracle.get("expected_causal_subject") or "")


def reported_subject(output: Dict[str, Any]) -> Optional[str]:
    for key in (
        "primary_root_cause_v2_display",
        "primary_root_cause_v2",
        "claim",
        "predicted_subject",
        "promoted_display",
        "promoted_cause",
    ):
        if output.get(key):
            return str(output.get(key))
    pr = output.get("primary_root_cause")
    if isinstance(pr, dict):
        for key in ("display", "node_name"):
            if pr.get(key):
                return str(pr.get(key))
    return None


def planted_members(oracle: Dict[str, Any]) -> list:
    raw = oracle.get("planted_causes") or []
    out = []
    for item in raw:
        if isinstance(item, dict):
            t = item.get("subject") or item.get("name") or item.get("node") or ""
        else:
            t = item
        n = _norm(t)
        if n:
            out.append(n)
    return out


def _is_abstain(text: Optional[str]) -> str | None:
    if text is None:
        return "UNKNOWN"
    token = str(text).strip().upper()
    if token in ABSTAIN or _norm(text) in {x.lower() for x in ABSTAIN}:
        return "MULTIPLE" if token == "MULTIPLE" else "UNKNOWN"
    return None


def score(oracle: Dict[str, Any], output: Dict[str, Any]) -> Dict[str, Any]:
    """Main identity rule + looser text matcher. Returns four-bucket labels."""
    planted = planted_subject(oracle)
    reported = reported_subject(output)
    abs_b = _is_abstain(reported)
    n_planted = _norm(planted)
    n_reported = _norm(reported)
    members = planted_members(oracle)

    if abs_b:
        return {
            "reported": reported,
            "planted": planted,
            "strict_bucket": abs_b,
            "loose_bucket": abs_b,
            "rule": "independent_identity_v1",
            "strict_reason": "abstention",
            "loose_reason": "abstention",
            "named_a_cause": False,
            "mapping": "abstain token",
        }

    equal = bool(n_planted) and n_planted == n_reported
    contain = bool(n_planted) and n_planted in n_reported
    members_ok = bool(members) and all(m in n_reported for m in members)

    # main rule: identify the planted subject (and all listed planted members)
    if members and len(members) >= 2:
        strict_ok = members_ok
        strict_reason = "all planted_causes present" if strict_ok else "missing planted_causes member"
    else:
        strict_ok = equal or contain
        strict_reason = "equal" if equal else ("planted substring of reported" if contain else "no identity match")

    loose_ok = equal or contain or members_ok
    loose_reason = (
        "equal"
        if equal
        else (
            "planted substring of reported"
            if contain
            else ("planted_causes present" if members_ok else "no text match")
        )
    )

    return {
        "reported": reported,
        "planted": planted,
        "strict_bucket": "CORRECT" if strict_ok else "WRONG",
        "loose_bucket": "CORRECT" if loose_ok else "WRONG",
        "rule": "independent_identity_v1",
        "strict_reason": strict_reason,
        "loose_reason": loose_reason,
        "named_a_cause": True,
        "mapping": f"norm(reported)={n_reported!r} vs norm(planted)={n_planted!r}",
    }
