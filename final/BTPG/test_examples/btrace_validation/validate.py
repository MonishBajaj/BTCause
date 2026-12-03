"""
validate.py — Master validation runner with clear scorecard output.

Usage:
    BTRACE_ROOT=/path/to/coral_pipeline python validate.py
    BTRACE_ROOT=/path/to/coral_pipeline python validate.py --verbose

Save baseline:
    BTRACE_ROOT=... python validate.py > before_prompt1.txt
Apply Cursor prompt, then:
    BTRACE_ROOT=... python validate.py > after_prompt1.txt
    diff before_prompt1.txt after_prompt1.txt
"""
from __future__ import annotations
import sys, os, traceback
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

VERBOSE = "--verbose" in sys.argv or "-v" in sys.argv

BTRACE_ROOT = os.environ.get("BTRACE_ROOT", "")
if BTRACE_ROOT:
    sys.path.insert(0, BTRACE_ROOT)
sys.path.insert(0, os.path.dirname(__file__))

# ── Colors ────────────────────────────────────────────────────────────────────
class C:
    GREEN="\033[92m"; RED="\033[91m"; YELLOW="\033[93m"
    BOLD="\033[1m";   DIM="\033[2m";  RESET="\033[0m"

def green(s):  return f"{C.GREEN}{s}{C.RESET}"
def red(s):    return f"{C.RED}{s}{C.RESET}"
def yellow(s): return f"{C.YELLOW}{s}{C.RESET}"
def bold(s):   return f"{C.BOLD}{s}{C.RESET}"
def dim(s):    return f"{C.DIM}{s}{C.RESET}"

PASS = green("PASS"); FAIL = red("FAIL"); SKIP = yellow("SKIP")

# ── Import checks ─────────────────────────────────────────────────────────────
def check_imports() -> Dict[str, bool]:
    status = {}
    for key, mod in [
        ("data_types",        "btrace.shared.data_types"),
        ("failure_collector", "btrace.step3_causal_graph.failure_collector"),
        ("halpern_pearl",     "btrace.step4_causality_testing.halpern_pearl"),
        ("explainer",         "btrace.step5_explanation.explainer"),
        ("provenance_runner", "btrace.integrations.provenance_runner"),
    ]:
        try: __import__(mod); status[key] = True
        except ImportError: status[key] = False

    try:
        from btrace.step3_causal_graph.failure_collector import collect_anonymous_failure_events
        status["anon_collection"] = True
    except ImportError:
        status["anon_collection"] = False
    return status


# ── Individual checks ─────────────────────────────────────────────────────────
Result = Tuple[bool, str]

def check_structure_map_no_null_root() -> Result:
    """
    DOCUMENTS REAL BEHAVIOR: structure map has NO node with parent_name=None.
    All nodes have parent_name='Sequence'. This is expected — not a bug.
    _infer_root_name Option 1 never fires in the real system.
    """
    from fixtures import make_real_structure_map
    smap = make_real_structure_map()
    null_roots = [n for n, fn in smap.items() if fn.parent_name is None]
    if null_roots:
        return False, f"Unexpected null-root nodes found: {null_roots}"
    seq_roots = [n for n, fn in smap.items() if fn.parent_name == "Sequence"]
    return True, f"Confirmed: all {len(seq_roots)} nodes have parent_name='Sequence' (no null root)"


def check_collect_known_nodes() -> Result:
    """REGRESSION: collect_failure_events must find Open(microwave) FAILURE at tick 2."""
    try:
        from btrace.step3_causal_graph.failure_collector import collect_failure_events
        from fixtures import make_block_open_microwave_ticks, make_real_structure_map
        result = collect_failure_events(make_block_open_microwave_ticks(), make_real_structure_map())
        if "Open(microwave)" in result and result["Open(microwave)"] == 2:
            return True, "Open(microwave) collected at tick 2 ✓"
        return False, f"Expected Open(microwave):2, got: {result}"
    except Exception as e:
        return False, str(e)


def check_anonymous_dropped_documents_bug() -> Result:
    """
    DOCUMENTS BUG: collect_failure_events must NOT collect ?fails (it's not in structure_map).
    This check PASSES before Prompt 1 is applied, then becomes irrelevant after.
    """
    try:
        from btrace.step3_causal_graph.failure_collector import collect_failure_events
        from fixtures import make_remove_isopen_microwave_ticks, make_real_structure_map
        result = collect_failure_events(make_remove_isopen_microwave_ticks(), make_real_structure_map())
        if "?fails" not in result:
            return True, "?fails absent from collect_failure_events — bug confirmed/documented"
        return False, "?fails unexpectedly present — has the fix already been applied?"
    except Exception as e:
        return False, str(e)


def check_anonymous_collection_captures_fails() -> Result:
    """TARGET (after Prompt 1): collect_anonymous_failure_events captures ?fails."""
    try:
        from btrace.step3_causal_graph.failure_collector import (
            collect_anonymous_failure_events, ANONYMOUS_NODE_SENTINEL_DEPTH
        )
        from fixtures import make_remove_isopen_microwave_ticks, make_real_structure_map
        result = collect_anonymous_failure_events(
            make_remove_isopen_microwave_ticks(), make_real_structure_map()
        )
        if "?fails" in result and result["?fails"] == 4:
            return True, f"?fails captured at tick 4 (sentinel depth={ANONYMOUS_NODE_SENTINEL_DEPTH}) ✓"
        return False, f"Expected {{'?fails': 4}}, got: {result}"
    except ImportError:
        return False, "collect_anonymous_failure_events not yet implemented (apply Cursor Prompt 1)"
    except Exception as e:
        return False, str(e)


def check_infer_root_behavior() -> Result:
    """
    DOCUMENTS REAL BEHAVIOR: _infer_root_name falls to frequency heuristic
    because no node has parent_name=None. Documents what actually happens
    so we can verify the depth-based fix (Prompt 3) works correctly.
    """
    try:
        from btrace.step4_causality_testing.halpern_pearl import _infer_root_name
        from fixtures import make_block_switchon_tv_ticks, make_real_structure_map
        smap = make_real_structure_map()
        ticks = make_block_switchon_tv_ticks()
        root = _infer_root_name(ticks, smap)
        # With real structure map, Option 1 fails → frequency used
        # Walk(microwave) appears at ticks 0 and 4 → highest frequency → wrong answer
        if root == "Walk(microwave)":
            return True, (
                f"Confirmed current behavior: returns '{root}' via frequency heuristic. "
                f"This is the Gap 2 bug — Prompt 3 will fix this."
            )
        # After Prompt 3 fix — depth-based heuristic should pick a depth=2 node
        # (lowest depth in real structure map, since no depth=0 root exists)
        min_depth = min(fn.depth for fn in smap.values())
        depth2_nodes = [n for n, fn in smap.items() if fn.depth == min_depth]
        if root in depth2_nodes:
            return True, (
                f"Gap 2 FIXED: returns '{root}' (depth={min_depth}) via depth heuristic ✓"
            )
        return False, f"_infer_root_name returns unexpected '{root}'"
    except Exception as e:
        return False, str(e)


def check_outcome_correct_for_real_ticks() -> Result:
    """recompute_mission_outcome must handle RUNNING-only traces correctly."""
    try:
        from btrace.step4_causality_testing.halpern_pearl import recompute_mission_outcome
        from fixtures import (
            make_baseline_ticks, make_block_open_microwave_ticks,
            make_block_switchon_tv_ticks, make_real_structure_map
        )
        smap = make_real_structure_map()
        cases = [
            ("baseline",            make_baseline_ticks(),             "SUCCESS"),
            ("block_open_microwave",make_block_open_microwave_ticks(), "FAILURE"),
            ("block_switchon_tv",   make_block_switchon_tv_ticks(),    "FAILURE"),
        ]
        failures = []
        for name, ticks, expected in cases:
            got = recompute_mission_outcome(ticks, smap)
            if got != expected:
                failures.append(f"{name}: expected {expected}, got {got}")
        if not failures:
            return True, "All 3 outcome checks correct ✓"
        return False, "; ".join(failures)
    except Exception as e:
        return False, str(e)


def check_step5_step4_agree() -> Result:
    """Step 5 and Step 4 must agree on mission outcome for real tick format."""
    try:
        from btrace.step4_causality_testing.halpern_pearl import recompute_mission_outcome
        from btrace.step5_explanation.explainer import Explainer
        from btrace.shared.data_types import CausalGraphResult, ChainOrderingResult
        from fixtures import (
            make_baseline_ticks, make_block_open_microwave_ticks, make_real_structure_map
        )
        smap = make_real_structure_map()
        disagreements = []
        for name, ticks in [
            ("baseline",             make_baseline_ticks()),
            ("block_open_microwave", make_block_open_microwave_ticks()),
        ]:
            step4 = recompute_mission_outcome(ticks, smap)
            exp = Explainer(
                tick_records=ticks, structure_map=smap, causality_results=[],
                causal_graph=CausalGraphResult(),
                chain_ordering=ChainOrderingResult([], {}, {}),
                patterns=[], changepoints=[],
            )
            step5 = exp._mission_outcome()
            if step4 != step5:
                disagreements.append(f"{name}: Step4={step4}, Step5={step5}")
        if not disagreements:
            return True, "Step 4 and Step 5 agree ✓"
        return False, "DISAGREEMENTS: " + "; ".join(disagreements)
    except Exception as e:
        return False, str(e)


def check_hp_confirmed_working_from_real_run() -> Result:
    """
    VERIFIED FROM REAL RUN: block_open_microwave was confirmed as root_cause_match=True
    in actual pipeline output. Run the real pipeline on our fixture ticks to confirm
    our fixtures reproduce the same result.
    """
    try:
        from btrace.integrations.provenance_runner import ProvenanceBTRACERunner
        from fixtures import make_block_open_microwave_ticks, make_real_structure_map
        result = ProvenanceBTRACERunner().run(
            make_block_open_microwave_ticks(), make_real_structure_map()
        )
        outcome = result.explanation.mission_outcome
        rc = result.explanation.root_cause
        rc_name = rc["node_name"] if rc else None
        if outcome == "FAILURE" and rc_name == "Open(microwave)":
            return True, f"block_open_microwave: FAILURE / Open(microwave) ✓ (matches real run)"
        return False, (
            f"Expected FAILURE/Open(microwave), got {outcome}/{rc_name}. "
            f"Fixture ticks may not match real system format."
        )
    except Exception as e:
        return False, str(e)


def check_hp_regression_all_early_cases() -> Result:
    """
    REGRESSION GUARD: All 3 early block_action cases must be correctly diagnosed.
    Uses full pipeline (ProvenanceBTRACERunner) not just HP in isolation.
    """
    try:
        from btrace.integrations.provenance_runner import ProvenanceBTRACERunner
        from fixtures import (
            make_block_walk_microwave_ticks,
            make_block_open_microwave_ticks,
            make_block_leftgrab_cutlets_ticks,
            make_real_structure_map,
        )
        smap = make_real_structure_map()
        runner = ProvenanceBTRACERunner()
        cases = [
            ("Walk(microwave)",   make_block_walk_microwave_ticks()),
            ("Open(microwave)",   make_block_open_microwave_ticks()),
            ("LeftGrab(cutlets)", make_block_leftgrab_cutlets_ticks()),
        ]
        failures = []
        for expected_rc, ticks in cases:
            result = runner.run(ticks, smap)
            rc = result.explanation.root_cause
            rc_name = rc["node_name"] if rc else None
            if rc_name != expected_rc:
                failures.append(f"Expected {expected_rc}, got {rc_name}")
        if not failures:
            return True, "All 3 early cases correctly diagnosed ✓"
        return False, "REGRESSION: " + "; ".join(failures)
    except Exception as e:
        return False, str(e)


def check_hp_late_cases_after_fix() -> Result:
    """
    TARGET (after Prompt 3): Late block_action cases must be correctly diagnosed.
    Currently fails — Walk(microwave) frequency wins over correct root.
    """
    try:
        from btrace.integrations.provenance_runner import ProvenanceBTRACERunner
        from fixtures import (
            make_block_close_microwave_ticks,
            make_block_switchon_tv_ticks,
            make_real_structure_map,
        )
        smap = make_real_structure_map()
        runner = ProvenanceBTRACERunner()
        cases = [
            ("Close(microwave)", make_block_close_microwave_ticks()),
            ("SwitchOn(tv)",     make_block_switchon_tv_ticks()),
        ]
        failures = []
        for expected_rc, ticks in cases:
            result = runner.run(ticks, smap)
            rc = result.explanation.root_cause
            rc_name = rc["node_name"] if rc else None
            if rc_name != expected_rc:
                failures.append(f"Expected {expected_rc}, got {rc_name} (Gap 2 not fixed)")
        if not failures:
            return True, "Both late cases correctly diagnosed — Gap 2 FIXED ✓"
        return False, "; ".join(failures)
    except Exception as e:
        return False, str(e)


def check_gap1_pipeline_sees_fails_node() -> Result:
    """
    TARGET (after Prompts 1+2): Full pipeline must include ?fails in failure_nodes.
    Currently causal_graph.failure_nodes is empty for remove_predicate scenarios.
    """
    try:
        from btrace.integrations.provenance_runner import ProvenanceBTRACERunner
        from fixtures import make_remove_isopen_microwave_ticks, make_real_structure_map
        result = ProvenanceBTRACERunner().run(
            make_remove_isopen_microwave_ticks(), make_real_structure_map()
        )
        names = [fn.node_name for fn in result.causal_graph.failure_nodes]
        if "?fails" in names:
            return True, f"?fails in failure_nodes — Gap 1 FIXED ✓"
        return False, (
            f"?fails not in failure_nodes (currently: {names}). "
            f"Apply Cursor Prompts 1 and 2 to fix."
        )
    except Exception as e:
        return False, str(e)


# ── Check registry ────────────────────────────────────────────────────────────
@dataclass
class Check:
    id: str
    label: str
    fn: object
    category: str
    target_prompt: str
    is_regression_guard: bool = False

CHECKS = [
    Check("C1", "Structure map confirmed: no null-root node (real system behavior)",
          check_structure_map_no_null_root,          "Fixtures",  "PRE",  False),
    Check("C2", "collect_failure_events finds Open(microwave) at tick 2",
          check_collect_known_nodes,                 "Gap 1",     "PRE",  True),
    Check("C3", "?fails currently dropped by collect_failure_events (bug documented)",
          check_anonymous_dropped_documents_bug,     "Gap 1",     "PRE",  False),
    Check("C4", "collect_anonymous_failure_events captures ?fails at tick 4",
          check_anonymous_collection_captures_fails, "Gap 1",     "P1",   False),
    Check("C5", "_infer_root_name behavior documented (frequency OR depth heuristic)",
          check_infer_root_behavior,                 "Gap 2",     "PRE+P3",False),
    Check("C6", "recompute_mission_outcome returns SUCCESS for baseline (Gap 3 target)",
          check_outcome_correct_for_real_ticks,      "Gap 3",     "P4",   False),
    Check("C7", "Step 5 and Step 4 outcome logic agree (Gap 3 target)",
          check_step5_step4_agree,                   "Gap 3",     "P4",   False),
    Check("C8", "Full pipeline: block_open_microwave → Open(microwave) [verified from real run]",
          check_hp_confirmed_working_from_real_run,  "Regression","PRE",  True),
    Check("C9", "Full pipeline: all 3 early block_action cases correct [regression guard]",
          check_hp_regression_all_early_cases,       "Regression","PRE",  True),
    Check("C10","Full pipeline: late block_action cases correct [Gap 2 target]",
          check_hp_late_cases_after_fix,             "Gap 2",     "P3",   False),
    Check("C11","Full pipeline: ?fails in failure_nodes for remove_predicate [Gap 1 target]",
          check_gap1_pipeline_sees_fails_node,       "Gap 1",     "P1+P2",False),
]


# ── Runner ────────────────────────────────────────────────────────────────────
def run_all() -> Dict[str, Tuple[bool, str, Optional[str]]]:
    results = {}
    for c in CHECKS:
        try:
            passed, detail = c.fn()
            results[c.id] = (passed, detail, None)
        except Exception as e:
            results[c.id] = (False, str(e), traceback.format_exc())
    return results


def print_scorecard(results, import_status):
    width = 74
    print(); print(bold("=" * width))
    print(bold("  BTRACE VALIDATION SCORECARD"))
    print(bold("=" * width))

    print(); print(bold("IMPORT STATUS")); print("-" * width)
    labels = {
        "data_types":        "btrace.shared.data_types",
        "failure_collector": "btrace.step3_causal_graph.failure_collector",
        "halpern_pearl":     "btrace.step4_causality_testing.halpern_pearl",
        "explainer":         "btrace.step5_explanation.explainer",
        "provenance_runner": "btrace.integrations.provenance_runner",
        "anon_collection":   "collect_anonymous_failure_events (Post-Prompt-1)",
    }
    for key, label in labels.items():
        ok = import_status.get(key, False)
        note = "" if ok else dim(" ← not yet implemented")
        print(f"  {green('✓') if ok else red('✗')}  {label}{note}")

    print(); print(bold("CHECK RESULTS")); print("-" * width)
    pass_c = fail_c = skip_c = 0

    for c in CHECKS:
        r = results.get(c.id)
        if not r:
            continue
        passed, detail, tb = r
        is_skip = not BTRACE_ROOT or "No module named" in detail
        if is_skip:
            status_str = SKIP; skip_c += 1
        elif passed:
            status_str = PASS; pass_c += 1
        else:
            status_str = FAIL; fail_c += 1

        guard = dim(" [REGRESSION GUARD]") if c.is_regression_guard else ""
        ptag  = dim(f" → fixed by Prompt {c.target_prompt}") if c.target_prompt not in ("PRE","PRE+P3","PRE+P3") else ""
        print(f"  {status_str}  {c.id}: {c.label}{guard}{ptag}")

        if VERBOSE or (not passed and not is_skip):
            snippet = detail[:120] + "..." if len(detail) > 120 else detail
            print(f"          {dim(snippet)}")
            if tb and VERBOSE:
                for line in tb.strip().split("\n")[-3:]:
                    print(f"          {dim(line)}")

    print(); print(bold("=" * width)); print(bold("SUMMARY")); print("-" * width)
    print(f"  {green(f'PASS: {pass_c}')}   {red(f'FAIL: {fail_c}')}   {yellow(f'SKIP: {skip_c}')}")

    print(); print(bold("PROGRESS TOWARD GOAL")); print("-" * width)
    gap_map = {
        "Gap 1 (?fails anonymous nodes)":   ("C11", "C4"),
        "Gap 2 (HP late-trace root cause)":  ("C10",),
        "Gap 3 (Step 5/4 consistency)":      ("C6", "C7"),
        "Regression (early cases intact)":   ("C9", "C8"),
    }
    for label, check_ids in gap_map.items():
        # Fixed = all relevant checks pass
        fixed = all(results.get(cid, (False,))[0] for cid in check_ids)
        icon = green("✓ FIXED") if fixed else red("✗ OPEN ")
        print(f"  {icon}  {label}")

    print()
    if fail_c > 0:
        print(yellow("⚠  Failures above — apply the relevant Cursor prompt then re-run."))
    elif skip_c > 0:
        print(yellow(f"⚠  Set BTRACE_ROOT to coral_pipeline/ to run all checks."))
        print(f"   BTRACE_ROOT=/home/myid/mrb19097/Downloads/RE-BT-Espresso-main_fin/RE-BT-Espresso-main/coral_pipeline python validate.py")
    else:
        print(green("🎉 All checks passing!"))
    print(bold("=" * width)); print()
    return fail_c


def main():
    print(f"\n  BTRACE_ROOT = {BTRACE_ROOT or '(not set)'}")
    imp = check_imports()
    res = run_all()
    fails = print_scorecard(res, imp)
    sys.exit(0 if fails == 0 else 1)

if __name__ == "__main__":
    main()