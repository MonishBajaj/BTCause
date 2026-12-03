"""Threshold calibration for registry structural matching (Jaccard).

Registers a 3-predicate goal, then scores:
  - a close partial-overlap query (2/3 shared)
  - a loose partial-overlap query (1 shared among 4+ total)

Reports actual scores and hit/miss at threshold=0.6 without tuning the threshold.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

_BTPG_ROOT = Path(__file__).resolve().parent.parent
_REPO_ROOT = _BTPG_ROOT.parent
_CORAL = _REPO_ROOT / "coral_pipeline"
if str(_BTPG_ROOT) not in sys.path:
    sys.path.insert(0, str(_BTPG_ROOT))
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

from btpg.algos.llm_client.tools import goal_transfer_str
from btpg.envs.virtualhome.envs.vh_env_test import VHEnvTest as _VHEnvTest
from btpg.utils.tools import setup_environment
from bt_registry.matching.structural import find_best_match, score_candidate
from bt_registry.retriever import get_or_plan_tree
from bt_registry.store import load_all_cards


THRESHOLD = 0.6


def _flatten(goal_str: str) -> set[str]:
    out: set[str] = set()
    for clause in goal_transfer_str(goal_str):
        out |= {str(x) for x in clause}
    return out


def run_calibration() -> dict:
    _VHEnvTest.headless = True
    env, cur_cond_set = setup_environment("VH")

    base_dir = (
        Path(__file__).resolve().parent
        / "btrace_outputs"
        / "vh"
        / "bt_registry_threshold_cal"
    )
    cards_dir = base_dir / "cards"
    trees_dir = base_dir / "trees"
    if base_dir.exists():
        shutil.rmtree(base_dir)
    cards_dir.mkdir(parents=True, exist_ok=True)
    trees_dir.mkdir(parents=True, exist_ok=True)

    # Registered tree: 3 predicates
    registered_goal = (
        "IsIn_condimentshaker_kitchencabinet & IsClose_kitchencabinet & IsOn_book_desk"
    )
    registered_objects = ["condimentshaker", "kitchencabinet", "book", "desk"]

    # Close variant: drop 1 of 3 → share 2; union size 3 → Jaccard = 2/3 ≈ 0.667
    close_goal = "IsIn_condimentshaker_kitchencabinet & IsClose_kitchencabinet"

    # Loose variant: only 1 shared of registered 3, plus 3 unrelated →
    # intersection 1, union 3+3 = 6 → Jaccard = 1/6 ≈ 0.167
    loose_goal = (
        "IsClose_kitchencabinet & IsSwitchedOn_tv & IsSwitchedOn_computer "
        "& IsIn_cutlets_microwave"
    )

    res = get_or_plan_tree(
        goal_str=registered_goal,
        behavior_lib=env.behavior_lib,
        cur_cond_set=set(cur_cond_set),
        key_objects=registered_objects,
        cards_dir=str(cards_dir),
        trees_dir=str(trees_dir),
        threshold=THRESHOLD,
    )
    assert res.source == "planned_fresh"
    cards = load_all_cards(str(cards_dir))
    assert len(cards) == 1
    card = cards[0]

    registered_preds = set(card.goal_predicates or set())
    close_preds = _flatten(close_goal)
    loose_preds = _flatten(loose_goal)

    close_score = score_candidate(close_preds, card)
    loose_score = score_candidate(loose_preds, card)
    close_match = find_best_match(close_preds, cards, threshold=THRESHOLD)
    loose_match = find_best_match(loose_preds, cards, threshold=THRESHOLD)

    close_hit = close_match is not None
    loose_hit = loose_match is not None

    # Manual inspection flags (not auto-tuning):
    # Close: 2/3 overlap — intuitively should match at 0.6
    # Loose: 1/6 overlap — intuitively should miss at 0.6
    flags: list[str] = []
    if not close_hit:
        flags.append(
            f"WARNING: close variant scored {close_score:.4f} and MISSED at "
            f"threshold={THRESHOLD} — threshold may be too high for 2/3 overlap."
        )
    if loose_hit:
        flags.append(
            f"WARNING: loose variant scored {loose_score:.4f} and HIT at "
            f"threshold={THRESHOLD} — threshold may be too low for weak overlap."
        )
    if not flags:
        flags.append(
            f"threshold={THRESHOLD} looks consistent with intuition on these cases "
            "(close hits, loose misses)."
        )

    rows = [
        {
            "case": "close_variant",
            "registered_goal": registered_goal,
            "query_goal": close_goal,
            "registered_predicates": sorted(registered_preds),
            "query_predicates": sorted(close_preds),
            "intersection": sorted(registered_preds & close_preds),
            "union_size": len(registered_preds | close_preds),
            "jaccard_score": close_score,
            "threshold": THRESHOLD,
            "decision": "HIT" if close_hit else "MISS",
            "expected_intuition": "HIT (2 of 3 shared)",
        },
        {
            "case": "loose_variant",
            "registered_goal": registered_goal,
            "query_goal": loose_goal,
            "registered_predicates": sorted(registered_preds),
            "query_predicates": sorted(loose_preds),
            "intersection": sorted(registered_preds & loose_preds),
            "union_size": len(registered_preds | loose_preds),
            "jaccard_score": loose_score,
            "threshold": THRESHOLD,
            "decision": "HIT" if loose_hit else "MISS",
            "expected_intuition": "MISS (1 shared among 4+ total)",
        },
    ]

    report = {
        "threshold": THRESHOLD,
        "registered_bt_id": card.bt_id,
        "rows": rows,
        "calibration_flags": flags,
        "summary_table": [
            {
                "case": r["case"],
                "jaccard_score": round(r["jaccard_score"], 6),
                "decision_at_0_6": r["decision"],
                "expected_intuition": r["expected_intuition"],
            }
            for r in rows
        ],
    }

    out_path = base_dir / "threshold_calibration_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    report["report_path"] = str(out_path.resolve())
    return report


if __name__ == "__main__":
    result = run_calibration()
    print(json.dumps(result, indent=2))
    print("\n=== Calibration table (threshold=0.6) ===")
    for row in result["summary_table"]:
        print(
            f"  {row['case']:16s}  score={row['jaccard_score']:.6f}  "
            f"decision={row['decision_at_0_6']:4s}  "
            f"intuition={row['expected_intuition']}"
        )
    print("\nFlags:")
    for f in result["calibration_flags"]:
        print(f"  - {f}")
