"""G3 harness: oracle isolation + G2 immutability (evaluation-only)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

_CORAL = Path(__file__).resolve().parents[2]
_G2 = _CORAL / "btrace_outputs" / "baselines" / "g2_cross_bt_generalization_benchmark"
_G3 = _CORAL / "btrace_outputs" / "baselines" / "g3_cross_bt_generalization_evaluation"

pytest.importorskip("pathlib")


def test_g2_immutable_manifest_present() -> None:
    man = json.loads((_G2 / "benchmark_manifest.json").read_text(encoding="utf-8"))
    assert man.get("immutable_for_g3") is True
    assert man.get("registry_mode") == "CATALOGUE_ONLY"
    assert len(man.get("scenario_ids") or []) == 12


def test_g2_oracle_hashes_stable() -> None:
    man = json.loads((_G2 / "benchmark_manifest.json").read_text(encoding="utf-8"))
    for sid, expected in man["oracle_hashes"].items():
        oracle = json.loads(
            (_G2 / "oracle" / f"{sid}_ground_truth.json").read_text(encoding="utf-8")
        )
        assert oracle.get("oracle_hash") == expected


def test_runtime_payloads_lack_oracle_keys() -> None:
    from experiments.g3_cross_bt_generalization_evaluation.run_g3 import (
        assert_runtime_only_path,
    )

    man = json.loads((_G2 / "benchmark_manifest.json").read_text(encoding="utf-8"))
    for sid in man["scenario_ids"]:
        assert_runtime_only_path(_G2 / "runtime" / f"{sid}.json")


@pytest.mark.skipif(not (_G3 / "g3_results.json").is_file(), reason="G3 not run yet")
def test_g3_results_shape() -> None:
    results = json.loads((_G3 / "g3_results.json").read_text(encoding="utf-8"))
    assert results["aggregate"]["n"] == 12
    assert len(results["scenarios"]) == 12
    # diagnoses frozen before oracle scoring invariant in bundle
    bundle = json.loads(
        (_G3 / "g3_diagnosis_bundle_frozen.json").read_text(encoding="utf-8")
    )
    assert all(
        r.get("oracle_accessed_during_diagnosis") is False for r in bundle["records"]
    )


@pytest.mark.skipif(not (_G3 / "g3_freeze_manifest.json").is_file(), reason="no freeze")
def test_g3_freeze_manifest_catalogue_only() -> None:
    freeze = json.loads((_G3 / "g3_freeze_manifest.json").read_text(encoding="utf-8"))
    assert freeze.get("catalogue_mode") == "CATALOGUE_ONLY"
    assert len(freeze.get("btrace_module_fingerprints") or {}) >= 20
