from __future__ import annotations

from bt_registry.shared.data_types import BTCard

# Adjustable blend weights for combined ranking (retunable without code surgery).
W_STRUCTURAL = 0.7
W_HISTORICAL = 0.3

# Candidates within this combined-score epsilon are treated as tied and
# resolved by the explicit tie-break order below.
TIE_EPSILON = 0.01

# Neutral prior for cards with no execution_history (neither auto-penalize nor favor).
HISTORICAL_NEUTRAL_DEFAULT = 0.5

DOMAIN_UNKNOWN = "UNKNOWN"


def score_candidate(request_predicates: set[str], candidate: BTCard) -> float:
    """Structured-only score (Jaccard over goal predicates).

    Deliberate scope: no embedding/free-text matching in this phase.
    Kept independently callable so structural overlap can be inspected alone.
    """
    if not request_predicates:
        return 0.0
    cand = candidate.goal_predicates or set()
    union = request_predicates | cand
    if not union:
        return 0.0
    inter = request_predicates & cand
    return len(inter) / len(union)


def historical_score(card: BTCard) -> float:
    """Track-record score for a card (derived planning experience only).

    Uses ``success_rate`` when ``execution_history`` is non-empty; otherwise a
    neutral default so untested trees are not auto-penalized or auto-favored.

    Does not consult diagnostic annotations or quarantined diagnosis fields.
    """
    if not card.execution_history:
        return HISTORICAL_NEUTRAL_DEFAULT
    return float(card.success_rate)


def combined_score(
    structural: float,
    historical: float,
    w_structural: float = W_STRUCTURAL,
    w_historical: float = W_HISTORICAL,
) -> float:
    return (w_structural * structural) + (w_historical * historical)


def is_scene_compatible(card: BTCard, request_key_objects: list[str] | None) -> bool:
    """Hard constraint: card.key_objects must be a subset of the request scene objects.

    Legacy cards with ``key_objects is None`` are treated as compatible (unknown).
    If the request does not provide key_objects, no filtering is applied.
    """
    if request_key_objects is None:
        return True
    if card.key_objects is None:
        return True
    available = set(request_key_objects)
    return set(card.key_objects).issubset(available)


def is_domain_compatible(
    card: BTCard,
    request_domain_id: str | None,
    *,
    allow_cross_domain: bool = False,
) -> bool:
    """Hard domain isolation (R1).

    Policies:
      - allow_cross_domain=True: no domain filter
      - request_domain_id is None: legacy no-filter (call sites that omit domain)
      - request_domain_id == UNKNOWN: only cards with domain_id UNKNOWN
      - otherwise: exact domain_id match
    """
    if allow_cross_domain:
        return True
    if request_domain_id is None:
        return True
    req = str(request_domain_id).strip() or DOMAIN_UNKNOWN
    card_dom = str(card.domain_id or DOMAIN_UNKNOWN).strip() or DOMAIN_UNKNOWN
    if req == DOMAIN_UNKNOWN:
        return card_dom == DOMAIN_UNKNOWN
    return card_dom == req


def _pick_tie_winner(tied: list[BTCard]) -> BTCard:
    """Apply explicit tie-break order among near-equal combined scores.

    Tie-break order (documented decision, not incidental):
      1. higher success_rate
      2. more execution_history entries (more evidence)
      3. lexicographically smallest bt_id (filesystem/list-order independence)
    """
    return sorted(
        tied,
        key=lambda c: (
            -float(c.success_rate),
            -len(c.execution_history),
            c.bt_id,
        ),
    )[0]


def find_best_match(
    request_predicates: set[str],
    cards: list[BTCard],
    threshold: float = 0.6,
    *,
    request_key_objects: list[str] | None = None,
    request_domain_id: str | None = None,
    allow_cross_domain: bool = False,
    w_structural: float = W_STRUCTURAL,
    w_historical: float = W_HISTORICAL,
    tie_epsilon: float = TIE_EPSILON,
) -> BTCard | None:
    """Rank by combined(structural, historical); hard-exclude incompatible cards.

    Structural Jaccard must still clear ``threshold`` (same gate as before). Among
    survivors, rank by ``combined_score``. Ties within ``tie_epsilon`` use the
    documented tie-break order in ``_pick_tie_winner``.

    Domain isolation (R1): when ``request_domain_id`` is set, only same-domain
    cards are eligible unless ``allow_cross_domain`` is True.
    """
    eligible: list[tuple[BTCard, float, float]] = []
    for c in cards:
        if not is_domain_compatible(
            c, request_domain_id, allow_cross_domain=allow_cross_domain
        ):
            continue
        if not is_scene_compatible(c, request_key_objects):
            continue
        structural = score_candidate(request_predicates, c)
        if structural < threshold:
            continue
        hist = historical_score(c)
        comb = combined_score(
            structural, hist, w_structural=w_structural, w_historical=w_historical
        )
        eligible.append((c, structural, comb))

    if not eligible:
        return None

    best_combined = max(comb for _, _, comb in eligible)
    # Explicit tie band: all candidates within epsilon of the best combined score.
    tied = [c for c, _, comb in eligible if abs(comb - best_combined) <= tie_epsilon]
    return _pick_tie_winner(tied)
