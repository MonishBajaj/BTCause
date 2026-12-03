"""Multi-candidate registry matching: baseline (pre-fix) + post-fix verification.

Phase 1 documents order-dependence / history-blindness of the original Jaccard-only
``find_best_match``. Phases 2–4 land in matching code; Phase 5 re-runs the same
X/Y/Z scenario and an incompatible-key_objects case.
"""

from __future__ import annotations

import json
import random
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

_BTPG_ROOT = Path(__file__).resolve().parent.parent
_REPO_ROOT = _BTPG_ROOT.parent
_CORAL = _REPO_ROOT / "coral_pipeline"
if str(_BTPG_ROOT) not in sys.path:
    sys.path.insert(0, str(_BTPG_ROOT))
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

from bt_registry.matching.structural import (  # noqa: E402
    find_best_match,
    score_candidate,
)
from bt_registry.shared.data_types import BTCard, ExecutionRecord  # noqa: E402

# ---------------------------------------------------------------------------
# Canonical predicate labels used in this experiment
# ---------------------------------------------------------------------------
A = "IsClose(kitchencabinet)"
B = "IsIn(condimentshaker,kitchencabinet)"
C = "IsOn(book,desk)"
D = "IsSwitchedOn(tv)"

QUERY = {A, B, C}


def _hist(successes: int, failures: int) -> list[ExecutionRecord]:
    now = datetime.now(timezone.utc)
    out: list[ExecutionRecord] = []
    for i in range(successes):
        out.append(
            ExecutionRecord(
                run_id=f"s{i}",
                outcome="SUCCESS",
                root_cause=None,
                merit_score=None,
                timestamp=now,
            )
        )
    for i in range(failures):
        out.append(
            ExecutionRecord(
                run_id=f"f{i}",
                outcome="FAILURE",
                root_cause="synthetic",
                merit_score=None,
                timestamp=now,
            )
        )
    return out


def _make_card(
    *,
    bt_id: str,
    predicates: set[str],
    successes: int,
    failures: int,
    key_objects: list[str] | None,
) -> BTCard:
    hist = _hist(successes, failures)
    total = successes + failures
    rate = (successes / total) if total else 0.0
    now = datetime.now(timezone.utc)
    return BTCard(
        bt_id=bt_id,
        domain_id="vh_symbolic",
        btml_path=f"/synthetic/{bt_id}.btml",
        goal_predicates=set(predicates),
        node_signature=set(predicates),
        nl_description=f"synthetic card {bt_id}",
        execution_history=hist,
        success_rate=rate,
        created_at=now,
        updated_at=now,
        key_objects=list(key_objects) if key_objects is not None else None,
    )


def build_xyz_cards(
    *,
    key_objects_x: list[str] | None = None,
    key_objects_y: list[str] | None = None,
    key_objects_z: list[str] | None = None,
) -> dict[str, BTCard]:
    default_objs = ["condimentshaker", "kitchencabinet", "book", "desk"]
    return {
        "X": _make_card(
            bt_id="tree_x_high",
            predicates={A, B, C},
            successes=4,
            failures=1,
            key_objects=key_objects_x if key_objects_x is not None else default_objs,
        ),
        "Y": _make_card(
            bt_id="tree_y_low",
            predicates={A, B, D},
            successes=1,
            failures=4,
            key_objects=key_objects_y if key_objects_y is not None else default_objs + ["tv"],
        ),
        "Z": _make_card(
            bt_id="tree_z_mid",
            predicates={A, B, C},
            successes=2,
            failures=3,
            key_objects=key_objects_z if key_objects_z is not None else default_objs,
        ),
    }


# ---------------------------------------------------------------------------
# Baseline matcher (frozen copy of pre-fix Jaccard-only logic)
# ---------------------------------------------------------------------------
def find_best_match_baseline(
    request_predicates: set[str],
    cards: list[BTCard],
    threshold: float = 0.6,
) -> BTCard | None:
    """Exact pre-fix behavior: first strict Jaccard max wins (order-dependent)."""
    best: BTCard | None = None
    best_score = -1.0
    for c in cards:
        s = score_candidate(request_predicates, c)
        if s > best_score:
            best_score = s
            best = c
    if best is None or best_score < threshold:
        return None
    return best


def _score_table(cards: list[BTCard], query: set[str]) -> list[dict]:
    rows = []
    for c in cards:
        j = score_candidate(query, c)
        rows.append(
            {
                "bt_id": c.bt_id,
                "goal_predicates": sorted(c.goal_predicates or []),
                "jaccard": j,
                "success_rate": c.success_rate,
                "history_len": len(c.execution_history),
                "key_objects": list(c.key_objects) if getattr(c, "key_objects", None) else None,
            }
        )
    return rows


def run_baseline_order_sweep(n_shuffles: int = 20, seed: int = 0) -> dict:
    cards_map = build_xyz_cards()
    cards = [cards_map["X"], cards_map["Y"], cards_map["Z"]]
    score_info = _score_table(cards, QUERY)

    orders_tried = []
    winners = []
    rng = random.Random(seed)
    # Explicit orders + random shuffles
    explicit = [
        ["tree_x_high", "tree_y_low", "tree_z_mid"],
        ["tree_z_mid", "tree_y_low", "tree_x_high"],
        ["tree_y_low", "tree_x_high", "tree_z_mid"],
        ["tree_z_mid", "tree_x_high", "tree_y_low"],
    ]
    for order in explicit:
        ordered = sorted(cards, key=lambda c: order.index(c.bt_id))
        pick = find_best_match_baseline(QUERY, ordered, threshold=0.6)
        orders_tried.append(order)
        winners.append(pick.bt_id if pick else None)

    for i in range(n_shuffles):
        shuffled = cards[:]
        rng.shuffle(shuffled)
        order = [c.bt_id for c in shuffled]
        pick = find_best_match_baseline(QUERY, shuffled, threshold=0.6)
        orders_tried.append(order)
        winners.append(pick.bt_id if pick else None)

    unique_winners = sorted({w for w in winners if w is not None})
    return {
        "phase": "1_baseline_pre_fix",
        "query_predicates": sorted(QUERY),
        "score_table": score_info,
        "n_trials": len(winners),
        "winners_by_trial": winners,
        "unique_winners": unique_winners,
        "order_dependent": len(unique_winners) > 1,
        "history_blind": True,  # baseline ranks by Jaccard only; X and Z both score 1.0
        "observation": (
            "X and Z both have Jaccard=1.0; baseline uses strict '>' so the first "
            "of {X,Z} in list order wins. Y (Jaccard=0.5) is below threshold or loses. "
            "Success rates (X=0.8, Z=0.4) are ignored."
        ),
    }


def run_fixed_main_case() -> dict:
    cards_map = build_xyz_cards()
    cards = [cards_map["X"], cards_map["Y"], cards_map["Z"]]
    scene_objects = ["condimentshaker", "kitchencabinet", "book", "desk", "tv"]

    # Determinism across shuffles
    rng = random.Random(42)
    winners = []
    for _ in range(20):
        shuffled = cards[:]
        rng.shuffle(shuffled)
        pick = find_best_match(
            QUERY,
            shuffled,
            threshold=0.6,
            request_key_objects=scene_objects,
        )
        winners.append(pick.bt_id if pick else None)

    pick_default = find_best_match(
        QUERY, cards, threshold=0.6, request_key_objects=scene_objects
    )

    detail_rows = []
    for c in cards:
        j = score_candidate(QUERY, c)
        # Import helpers if available after Phase 2
        from bt_registry.matching.structural import (  # noqa: WPS433
            combined_score,
            historical_score,
        )

        h = historical_score(c)
        detail_rows.append(
            {
                "bt_id": c.bt_id,
                "jaccard": j,
                "historical": h,
                "combined": combined_score(j, h),
                "success_rate": c.success_rate,
                "history_len": len(c.execution_history),
            }
        )

    return {
        "phase": "5_fixed_main_case",
        "query_predicates": sorted(QUERY),
        "request_key_objects": scene_objects,
        "score_detail": detail_rows,
        "chosen_bt_id": pick_default.bt_id if pick_default else None,
        "shuffle_winners": winners,
        "unique_winners_across_shuffles": sorted({w for w in winners if w}),
        "deterministic": len(set(winners)) == 1 and winners[0] == "tree_x_high",
        "prefers_x_over_z": (pick_default is not None and pick_default.bt_id == "tree_x_high"),
    }


def run_fixed_incompatible_x_case() -> dict:
    # X has objects not present in the query scene → hard-exclude X
    cards_map = build_xyz_cards(
        key_objects_x=["fridge", "bananas", "wine"],  # incompatible
        key_objects_z=["condimentshaker", "kitchencabinet", "book", "desk"],
        key_objects_y=["condimentshaker", "kitchencabinet", "tv"],
    )
    cards = [cards_map["X"], cards_map["Y"], cards_map["Z"]]
    scene_objects = ["condimentshaker", "kitchencabinet", "book", "desk"]

    pick = find_best_match(
        QUERY,
        cards,
        threshold=0.6,
        request_key_objects=scene_objects,
    )
    return {
        "phase": "5_incompatible_x_excluded",
        "request_key_objects": scene_objects,
        "x_key_objects": cards_map["X"].key_objects,
        "chosen_bt_id": pick.bt_id if pick else None,
        "x_excluded": pick is None or pick.bt_id != "tree_x_high",
        "expects_z": pick is not None and pick.bt_id == "tree_z_mid",
        "note": (
            "X would win on combined score if eligible, but key_objects are not a "
            "subset of the scene → hard exclude; Z (same predicates, compatible) wins."
        ),
    }


def main() -> dict:
    out_dir = (
        Path(__file__).resolve().parent
        / "btrace_outputs"
        / "vh"
        / "bt_registry_multi_candidate"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    baseline = run_baseline_order_sweep()
    (out_dir / "phase1_baseline_report.json").write_text(
        json.dumps(baseline, indent=2), encoding="utf-8"
    )

    # Detect whether current find_best_match supports the new kwargs
    import inspect

    sig = inspect.signature(find_best_match)
    has_fix = "request_key_objects" in sig.parameters

    fixed_main = None
    fixed_incompat = None
    if has_fix:
        fixed_main = run_fixed_main_case()
        fixed_incompat = run_fixed_incompatible_x_case()
        (out_dir / "phase5_fixed_main.json").write_text(
            json.dumps(fixed_main, indent=2), encoding="utf-8"
        )
        (out_dir / "phase5_incompatible_x.json").write_text(
            json.dumps(fixed_incompat, indent=2), encoding="utf-8"
        )

    combined = {
        "before": baseline,
        "after_main": fixed_main,
        "after_incompatible_x": fixed_incompat,
        "fixes_applied": has_fix,
    }
    (out_dir / "before_after_report.json").write_text(
        json.dumps(combined, indent=2), encoding="utf-8"
    )
    return combined


if __name__ == "__main__":
    report = main()
    print(json.dumps(report, indent=2))
