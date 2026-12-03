"""Generic effect-commit policies and observational evidence.

Default policy is UNKNOWN. Status SUCCESS/RUNNING never implies a commit
unless the declared policy or an explicit commit event says so.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

COMMIT_ON_SUCCESS = "ON_SUCCESS"
COMMIT_ON_START = "ON_START"
COMMIT_DURING_EXECUTION = "DURING_EXECUTION"
COMMIT_EXTERNAL_CONFIRMATION = "EXTERNAL_CONFIRMATION"
COMMIT_UNKNOWN = "UNKNOWN"

COMMIT_POLICIES = frozenset(
    {
        COMMIT_ON_SUCCESS,
        COMMIT_ON_START,
        COMMIT_DURING_EXECUTION,
        COMMIT_EXTERNAL_CONFIRMATION,
        COMMIT_UNKNOWN,
    }
)


@dataclass
class BehaviorEffectCommit:
    """Observed commit, separate from NodeEvent.status."""

    behavior_id: str
    tick: int
    policy: str = COMMIT_UNKNOWN
    source: str = "UNKNOWN"
    commit_observed: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "behavior_id": self.behavior_id,
            "tick": self.tick,
            "policy": self.policy,
            "source": self.source,
            "commit_observed": bool(self.commit_observed),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BehaviorEffectCommit":
        return cls(
            behavior_id=str(payload["behavior_id"]),
            tick=int(payload["tick"]),
            policy=str(payload.get("policy") or COMMIT_UNKNOWN),
            source=str(payload.get("source") or "UNKNOWN"),
            commit_observed=bool(payload.get("commit_observed", True)),
            metadata=dict(payload.get("metadata") or {}),
        )


@dataclass
class EffectCommitEvidence:
    behavior: str
    policy: str
    commit_observed: bool
    commit_tick: Optional[int]
    confidence: float
    source: str
    checkable: bool
    reason: str
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "behavior": self.behavior,
            "policy": self.policy,
            "commit_observed": self.commit_observed,
            "commit_tick": self.commit_tick,
            "confidence": self.confidence,
            "source": self.source,
            "checkable": self.checkable,
            "reason": self.reason,
            "metadata": dict(self.metadata),
        }


def normalize_policy(value: Optional[str]) -> str:
    if not value:
        return COMMIT_UNKNOWN
    text = str(value)
    return text if text in COMMIT_POLICIES else COMMIT_UNKNOWN


def collect_commits(tick_records: Sequence[Any]) -> List[BehaviorEffectCommit]:
    out: List[BehaviorEffectCommit] = []
    for rec in tick_records:
        for item in getattr(rec, "effect_commits", None) or []:
            if isinstance(item, BehaviorEffectCommit):
                out.append(item)
            elif isinstance(item, Mapping):
                out.append(BehaviorEffectCommit.from_dict(item))
    return out


def evaluate_commit(
    *,
    behavior_id: str,
    policy: str,
    events: Sequence[Tuple[int, str]],
    commits: Sequence[BehaviorEffectCommit],
) -> EffectCommitEvidence:
    """Whether declared effects may be checked for this execution.

    Conservative: RUNNING never commits ON_SUCCESS. DURING_EXECUTION and
    EXTERNAL_CONFIRMATION require an explicit commit event.
    """
    policy = normalize_policy(policy)
    explicit = [
        c
        for c in commits
        if c.behavior_id == behavior_id and c.commit_observed
    ]
    if explicit:
        last = explicit[-1]
        return EffectCommitEvidence(
            behavior=behavior_id,
            policy=policy,
            commit_observed=True,
            commit_tick=last.tick,
            confidence=0.9,
            source=last.source,
            checkable=True,
            reason="explicit_commit_event",
        )
    if not events:
        return EffectCommitEvidence(
            behavior=behavior_id,
            policy=policy,
            commit_observed=False,
            commit_tick=None,
            confidence=0.2,
            source="none",
            checkable=False,
            reason="behavior_not_executed",
        )
    success_ticks = [t for t, st in events if st == "SUCCESS"]
    first_tick, first_status = events[0]
    last_tick, last_status = events[-1]

    if policy == COMMIT_ON_SUCCESS:
        if success_ticks:
            return EffectCommitEvidence(
                behavior=behavior_id,
                policy=policy,
                commit_observed=True,
                commit_tick=success_ticks[-1],
                confidence=0.85,
                source="node_status_SUCCESS",
                checkable=True,
                reason="on_success",
            )
        return EffectCommitEvidence(
            behavior=behavior_id,
            policy=policy,
            commit_observed=False,
            commit_tick=None,
            confidence=0.3,
            source="node_status",
            checkable=False,
            reason="on_success_no_SUCCESS",
        )
    if policy == COMMIT_ON_START:
        if first_status in ("RUNNING", "SUCCESS"):
            return EffectCommitEvidence(
                behavior=behavior_id,
                policy=policy,
                commit_observed=True,
                commit_tick=first_tick,
                confidence=0.7,
                source="first_execution_tick",
                checkable=True,
                reason="on_start",
            )
        return EffectCommitEvidence(
            behavior=behavior_id,
            policy=policy,
            commit_observed=False,
            commit_tick=None,
            confidence=0.3,
            source="node_status",
            checkable=False,
            reason="on_start_no_execution",
        )
    if policy == COMMIT_DURING_EXECUTION:
        return EffectCommitEvidence(
            behavior=behavior_id,
            policy=policy,
            commit_observed=False,
            commit_tick=last_tick,
            confidence=0.25,
            source="none",
            checkable=False,
            reason="during_execution_no_commit_event",
        )
    if policy == COMMIT_EXTERNAL_CONFIRMATION:
        return EffectCommitEvidence(
            behavior=behavior_id,
            policy=policy,
            commit_observed=False,
            commit_tick=None,
            confidence=0.2,
            source="none",
            checkable=False,
            reason="external_confirmation_not_observed",
        )
    return EffectCommitEvidence(
        behavior=behavior_id,
        policy=COMMIT_UNKNOWN,
        commit_observed=False,
        commit_tick=None,
        confidence=0.2,
        source="none",
        checkable=False,
        reason="policy_unknown_no_independent_commit",
    )
