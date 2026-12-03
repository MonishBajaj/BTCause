"""P0 post-G3 validation benchmark integrity tests (construction only)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

_CORAL = Path(__file__).resolve().parents[2]
_P0 = _CORAL / "btrace_outputs" / "baselines" / "post_g3_validation_set"


def test_p0_manifest_frozen() -> None:
    man = json.loads((_P0 / "validation_manifest.json").read_text(encoding="utf-8"))
    assert man.get("immutable_before_post_g3_fixes") is True
    assert man.get("btrace_not_used_for_selection") is True
    assert 6 <= man.get("n_accepted", 0) <= 10
    assert man.get("registry_mode") == "CATALOGUE_ONLY"


def test_p0_oracle_hashes_match() -> None:
    man = json.loads((_P0 / "validation_manifest.json").read_text(encoding="utf-8"))
    for sid, expected in man["oracle_hashes"].items():
        oracle = json.loads(
            (_P0 / "oracle" / f"{sid}_ground_truth.json").read_text(encoding="utf-8")
        )
        assert oracle.get("oracle_hash") == expected


def test_p0_runtime_no_oracle_leakage() -> None:
    from experiments.post_g3_validation_set.build_validation_set import assert_no_leakage

    man = json.loads((_P0 / "validation_manifest.json").read_text(encoding="utf-8"))
    for sid in man["scenario_ids"]:
        payload = json.loads((_P0 / "runtime" / f"{sid}.json").read_text(encoding="utf-8"))
        assert_no_leakage(payload)


def test_p0_freeze_verdict() -> None:
    freeze = json.loads((_P0 / "freeze_manifest.json").read_text(encoding="utf-8"))
    assert freeze.get("verdict") == "POST_G3_VALIDATION_SET_FROZEN"


def test_p0_distinct_from_g3_dev_cases_documented() -> None:
    man = json.loads((_P0 / "validation_manifest.json").read_text(encoding="utf-8"))
    assert len(man.get("g3_development_cases") or []) >= 5
    accepted = json.loads((_P0 / "accepted_scenarios.json").read_text(encoding="utf-8"))
    for row in accepted["scenarios"]:
        assert row.get("distinct_from_g3")
