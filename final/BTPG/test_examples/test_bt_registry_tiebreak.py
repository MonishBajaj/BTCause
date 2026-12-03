"""Force genuine TIE_EPSILON ties and verify each tie-break criterion independently.

Does NOT retune TIE_EPSILON / W_STRUCTURAL / W_HISTORICAL.
Cards are constructed so abs(combined_i - combined_j) <= TIE_EPSILON by design;
the test fails loudly if that precondition is not met.
"""

from __future__ import annotations

import json
import random
import sys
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
    TIE_EPSILON,
    W_HISTORICAL,
    W_STRUCTURAL,
    _pick_tie_winner,
    combined_score,
    find_best_match,
    historical_score,
    score_candidate,
)
from bt_registry.shared.data_types import BTCard, ExecutionRecord  # noqa: E402

PREDS = {
    "IsClose(kitchencabinet)",
    "IsIn(condimentshaker,kitchencabinet)",
    "IsOn(book,desk)",
}
QUERY = set(PREDS)
OBJS = ["condimentshaker", "kitchencabinet", "book", "desk"]


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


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


def _card(
    *,
    bt_id: str,
    successes: int,
    failures: int,
    success_rate: float | None = None,
) -> BTCard:
    hist = _hist(successes, failures)
    total = successes + failures
    rate = float(success_rate) if success_rate is not None else (
        (successes / total) if total else 0.0
    )
    now = datetime.now(timezone.utc)
    return BTCard(
        bt_id=bt_id,
        domain_id="vh_symbolic",
        btml_path=f"/synthetic/{bt_id}.btml",
        goal_predicates=set(PREDS),
        node_signature=set(PREDS),
        nl_description=bt_id,
        execution_history=hist,
        success_rate=rate,
        created_at=now,
        updated_at=now,
        key_objects=list(OBJS),
    )


def _metrics(card: BTCard) -> dict:
    structural = score_candidate(QUERY, card)
    historical = historical_score(card)
    comb = combined_score(structural, historical)
    return {
        "bt_id": card.bt_id,
        "structural": structural,
        "historical": historical,
        "combined": comb,
        "success_rate": card.success_rate,
        "history_len": len(card.execution_history),
        "math": (
            f"combined = {W_STRUCTURAL}*{structural:.6f} + "
            f"{W_HISTORICAL}*{historical:.6f} = {comb:.6f}"
        ),
    }


def _tied_band(cards: list[BTCard]) -> list[BTCard]:
    """Mirror find_best_match's eligible + epsilon band (for len>=2 assertion)."""
    eligible: list[tuple[BTCard, float]] = []
    for c in cards:
        structural = score_candidate(QUERY, c)
        if structural < 0.6:
            continue
        comb = combined_score(structural, historical_score(c))
        eligible.append((c, comb))
    _assert(eligible, "no eligible cards")
    best = max(comb for _, comb in eligible)
    return [c for c, comb in eligible if abs(comb - best) <= TIE_EPSILON]


def _order_stability(
    cards: list[BTCard],
    expected_winner: str,
    *,
    n_shuffles: int = 0,
) -> dict:
    orders = [
        list(cards),
        list(reversed(cards)),
    ]
    rng = random.Random(0)
    for _ in range(n_shuffles):
        shuffled = list(cards)
        rng.shuffle(shuffled)
        orders.append(shuffled)

    winners = []
    for ordered in orders:
        pick = find_best_match(
            QUERY, ordered, threshold=0.6, request_key_objects=OBJS
        )
        winners.append(pick.bt_id if pick else None)

    unique = sorted({w for w in winners if w is not None})
    stable = unique == [expected_winner]
    _assert(
        stable,
        f"expected stable winner {expected_winner!r}, got unique={unique}, winners={winners}",
    )
    return {
        "n_orderings": len(orders),
        "winners": winners,
        "unique_winners": unique,
        "stable_across_orders": stable,
        "expected_winner": expected_winner,
    }


def case_a_success_rate() -> dict:
    """Identical predicates + equal history length; success_rate differs slightly.

    With identical structural=1.0:
      combined_diff = W_HISTORICAL * |0.72 - 0.70| = 0.3 * 0.02 = 0.006 <= 0.01
    so both land in the tie band; higher success_rate (P) must win.
    """
    # Equal length histories; success_rate set so criterion A alone distinguishes.
    p = _card(bt_id="card_p_high_rate", successes=7, failures=3, success_rate=0.72)
    q = _card(bt_id="card_q_low_rate", successes=7, failures=3, success_rate=0.70)
    _assert(len(p.execution_history) == len(q.execution_history), "Case A needs equal history_len")
    _assert(p.success_rate > q.success_rate, "Case A needs P.success_rate > Q.success_rate")

    mp, mq = _metrics(p), _metrics(q)
    delta = abs(mp["combined"] - mq["combined"])
    _assert(
        delta <= TIE_EPSILON,
        f"Case A NOT a real tie: |combined_P - combined_Q|={delta} > TIE_EPSILON={TIE_EPSILON}",
    )

    tied = _tied_band([p, q])
    _assert(len(tied) == 2, f"Case A expected 2 cards in tie band, got {len(tied)}")

    direct = _pick_tie_winner([p, q])
    _assert(direct.bt_id == p.bt_id, "Case A: _pick_tie_winner must prefer higher success_rate")

    stability = _order_stability([p, q], expected_winner=p.bt_id, n_shuffles=0)
    return {
        "case": "A_success_rate",
        "criterion": "higher success_rate (1st)",
        "TIE_EPSILON": TIE_EPSILON,
        "card_p": mp,
        "card_q": mq,
        "combined_abs_diff": delta,
        "epsilon_check_passed": delta <= TIE_EPSILON,
        "tie_band_size": len(tied),
        "pick_tie_winner_direct": direct.bt_id,
        "find_best_match_stability": stability,
        "passed": stability["stable_across_orders"] and direct.bt_id == p.bt_id,
    }


def case_b_history_length() -> dict:
    """Identical predicates + identical success_rate; history length differs.

    R = 1S/1F → rate 0.5, len 2
    S = 5S/5F → rate 0.5, len 10
    combined scores identical → must fall through to criterion 2.
    """
    r = _card(bt_id="card_r_short_hist", successes=1, failures=1)
    s = _card(bt_id="card_s_long_hist", successes=5, failures=5)
    _assert(r.success_rate == s.success_rate, "Case B needs equal success_rate")
    _assert(
        len(s.execution_history) > len(r.execution_history),
        "Case B needs S.history_len > R.history_len",
    )

    mr, ms = _metrics(r), _metrics(s)
    delta = abs(mr["combined"] - ms["combined"])
    _assert(
        delta <= TIE_EPSILON,
        f"Case B NOT a real tie: |combined_R - combined_S|={delta} > TIE_EPSILON={TIE_EPSILON}",
    )

    tied = _tied_band([r, s])
    _assert(len(tied) == 2, f"Case B expected 2 cards in tie band, got {len(tied)}")

    direct = _pick_tie_winner([r, s])
    _assert(direct.bt_id == s.bt_id, "Case B: _pick_tie_winner must prefer longer history")

    stability = _order_stability([r, s], expected_winner=s.bt_id, n_shuffles=0)
    return {
        "case": "B_history_length",
        "criterion": "more execution_history entries (2nd)",
        "TIE_EPSILON": TIE_EPSILON,
        "card_r": mr,
        "card_s": ms,
        "combined_abs_diff": delta,
        "epsilon_check_passed": delta <= TIE_EPSILON,
        "tie_band_size": len(tied),
        "pick_tie_winner_direct": direct.bt_id,
        "find_best_match_stability": stability,
        "passed": stability["stable_across_orders"] and direct.bt_id == s.bt_id,
    }


def case_c_bt_id() -> dict:
    """Identical predicates, success_rate, and history length — only bt_id differs."""
    t = _card(bt_id="aaa_tie_card", successes=2, failures=2)
    u = _card(bt_id="zzz_tie_card", successes=2, failures=2)
    _assert(t.success_rate == u.success_rate, "Case C needs equal success_rate")
    _assert(
        len(t.execution_history) == len(u.execution_history),
        "Case C needs equal history_len",
    )
    _assert(t.bt_id < u.bt_id, "Case C expects aaa < zzz lexicographically")

    mt, mu = _metrics(t), _metrics(u)
    delta = abs(mt["combined"] - mu["combined"])
    _assert(
        delta <= TIE_EPSILON,
        f"Case C NOT a real tie: |combined_T - combined_U|={delta} > TIE_EPSILON={TIE_EPSILON}",
    )

    tied = _tied_band([t, u])
    _assert(len(tied) == 2, f"Case C expected 2 cards in tie band, got {len(tied)}")

    direct = _pick_tie_winner([t, u])
    _assert(direct.bt_id == t.bt_id, "Case C: smaller bt_id must win")

    stability = _order_stability([t, u], expected_winner=t.bt_id, n_shuffles=10)
    return {
        "case": "C_bt_id",
        "criterion": "lexicographically smallest bt_id (3rd / fallback)",
        "TIE_EPSILON": TIE_EPSILON,
        "card_t": mt,
        "card_u": mu,
        "combined_abs_diff": delta,
        "epsilon_check_passed": delta <= TIE_EPSILON,
        "tie_band_size": len(tied),
        "pick_tie_winner_direct": direct.bt_id,
        "find_best_match_stability": stability,
        "passed": stability["stable_across_orders"] and direct.bt_id == t.bt_id,
    }


def case_negative_xz_not_a_tie() -> dict:
    """Reuse multi-candidate X/Z gap: must NOT enter multi-card tie band."""
    x = _card(bt_id="tree_x_high", successes=4, failures=1)  # rate 0.8
    z = _card(bt_id="tree_z_mid", successes=2, failures=3)  # rate 0.4
    mx, mz = _metrics(x), _metrics(z)
    delta = abs(mx["combined"] - mz["combined"])
    _assert(
        delta > TIE_EPSILON,
        f"Negative check failed: |X-Z|={delta} should be > TIE_EPSILON={TIE_EPSILON}",
    )

    tied = _tied_band([x, z])
    _assert(
        len(tied) == 1 and tied[0].bt_id == x.bt_id,
        f"X/Z must not form a multi-card tie band; tied={[c.bt_id for c in tied]}",
    )

    pick = find_best_match(QUERY, [z, x], threshold=0.6, request_key_objects=OBJS)
    _assert(pick is not None and pick.bt_id == x.bt_id, "X must win on combined_score alone")

    return {
        "case": "negative_XZ_not_a_tie",
        "criterion": "combined_score gap alone (no multi-card tie-break)",
        "TIE_EPSILON": TIE_EPSILON,
        "card_x": mx,
        "card_z": mz,
        "combined_abs_diff": delta,
        "epsilon_check_outside_tie": delta > TIE_EPSILON,
        "tie_band_size": len(tied),
        "tie_band_ids": [c.bt_id for c in tied],
        "winner": pick.bt_id if pick else None,
        "won_by_combined_score_not_tiebreak": len(tied) == 1,
        "passed": (
            delta > TIE_EPSILON
            and len(tied) == 1
            and pick is not None
            and pick.bt_id == x.bt_id
        ),
    }


def main() -> dict:
    cases = [
        case_a_success_rate(),
        case_b_history_length(),
        case_c_bt_id(),
        case_negative_xz_not_a_tie(),
    ]
    report = {
        "constants": {
            "W_STRUCTURAL": W_STRUCTURAL,
            "W_HISTORICAL": W_HISTORICAL,
            "TIE_EPSILON": TIE_EPSILON,
        },
        "cases": cases,
        "all_passed": all(c["passed"] for c in cases),
        "summary_table": [
            {
                "case": c["case"],
                "combined_abs_diff": c.get("combined_abs_diff"),
                "within_or_outside_epsilon": (
                    "WITHIN (<=)"
                    if c.get("epsilon_check_passed")
                    else (
                        "OUTSIDE (>)"
                        if c.get("epsilon_check_outside_tie")
                        else "n/a"
                    )
                ),
                "tie_band_size": c.get("tie_band_size"),
                "winner": c.get("pick_tie_winner_direct") or c.get("winner"),
                "passed": c["passed"],
            }
            for c in cases
        ],
    }

    out_dir = (
        Path(__file__).resolve().parent
        / "btrace_outputs"
        / "vh"
        / "bt_registry_tiebreak"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "tiebreak_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    report["report_path"] = str(out_path.resolve())
    return report


if __name__ == "__main__":
    result = main()
    print(json.dumps(result, indent=2))
    print("\n=== Tie-break summary ===")
    for row in result["summary_table"]:
        print(
            f"  {row['case']:28s}  diff={row['combined_abs_diff']:.6f}  "
            f"{row['within_or_outside_epsilon']:12s}  "
            f"band={row['tie_band_size']}  winner={row['winner']}  "
            f"passed={row['passed']}"
        )
    print(f"\nall_passed={result['all_passed']}")
    if not result["all_passed"]:
        raise SystemExit(1)
