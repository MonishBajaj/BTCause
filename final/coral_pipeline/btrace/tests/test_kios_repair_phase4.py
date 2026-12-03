"""Phase 4: LLM repair backend + cache (offline path)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
CORAL = REPO_ROOT / "coral_pipeline"
KIOS_PACKAGE = REPO_ROOT / "kios-main" / "kios_bt_planning"
KIOS_DATA = REPO_ROOT / "kios-main" / "data"

if str(CORAL) not in sys.path:
    sys.path.insert(0, str(CORAL))
if KIOS_PACKAGE.is_dir() and str(KIOS_PACKAGE) not in sys.path:
    sys.path.insert(0, str(KIOS_PACKAGE))
os.environ.setdefault("KIOS_DATA_DIR", str(KIOS_DATA))

from experiments.kios_repair.backends import get_backend
from experiments.kios_repair.backends_llm import LlmCallStats, LlmRepairBackend
from experiments.kios_repair.cache import RepairCache, cache_key, prompt_payload
from experiments.kios_repair.catalogue import load_catalogue, load_fixture, materialize
from experiments.kios_repair.faults import apply_world_overlays, runner_kwargs
from experiments.kios_repair.loop import run_repair_loop


def _kios_available() -> bool:
    try:
        from kios_bt.behavior_nodes import ActionNodeSim  # noqa: F401
        from kios_world.world_interface import WorldInterface  # noqa: F401
    except Exception:
        return False
    return True


requires_kios = pytest.mark.skipif(not _kios_available(), reason="kios not importable")


def test_get_backend_llm_cache_only():
    backend = get_backend("llm", mode="cache_only")
    assert backend.name == "llm"
    assert backend.mode == "cache_only"


def test_cache_roundtrip(tmp_path):
    cache = RepairCache(tmp_path)
    request = prompt_payload(
        target="target: is_screwed_to(a, b)",
        initial_world_state={"objects": []},
        runtime_world_state={"objects": []},
        last_behavior_tree={"name": "selector: x", "summary": "s", "children": []},
        last_failed_node={"name": "action: y"},
    )
    key = cache_key(request)
    cache.put(key, request=request, response={"behavior_tree": {"name": "ok", "summary": "s"}})
    hit = cache.get(key)
    assert hit is not None
    assert hit["response"]["behavior_tree"]["name"] == "ok"


@requires_kios
def test_llm_cache_only_converges_after_fixture_seed(tmp_path):
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton
    import py_trees

    py_trees.logging.level = py_trees.logging.Level.ERROR
    scenario = next(s for s in load_catalogue() if s.id == "delete_change_tool_branch")
    broken_tree, world, _, target = materialize(scenario)
    run = run_kios_skeleton(
        broken_tree,
        apply_world_overlays(world, scenario.persistent_faults),
        loop_max=40,
        **runner_kwargs(scenario.persistent_faults),
    )
    assert run.result != "success"
    fixture_tree, _, _ = load_fixture(scenario)
    cache = RepairCache(tmp_path)
    request = prompt_payload(
        target=target,
        initial_world_state=world,
        runtime_world_state=run.world_state,
        last_behavior_tree=broken_tree,
        last_failed_node=run.final_node,
    )
    cache.put(
        cache_key(request),
        request=request,
        response={
            "thought": "test seed",
            "action_sequence": [],
            "behavior_tree": fixture_tree,
        },
    )

    stats = LlmCallStats()
    backend = LlmRepairBackend(mode="cache_only", cache=cache, stats=stats)
    result = run_repair_loop(scenario, backend, max_attempts=3, loop_max=40)
    assert result.converged
    assert result.attempts_to_success == 2
    assert stats.cache_hits >= 1
    assert stats.live_invokes == 0


@requires_kios
def test_llm_cache_only_declines_on_miss(tmp_path):
    scenario = next(s for s in load_catalogue() if s.id == "delete_change_tool_branch")
    stats = LlmCallStats()
    backend = LlmRepairBackend(
        mode="cache_only", cache=RepairCache(tmp_path), stats=stats
    )
    result = run_repair_loop(scenario, backend, max_attempts=2, loop_max=40)
    assert not result.converged
    assert result.stop_reason == "backend_declined"
    assert stats.cache_misses >= 1
