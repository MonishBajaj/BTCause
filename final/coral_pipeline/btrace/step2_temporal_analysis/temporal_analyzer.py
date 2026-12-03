from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import ruptures as rpt
from prefixspan import PrefixSpan

from btrace.shared.data_types import ChangePoint, FrequentPattern, TickRecord

DecisionTuple = Tuple[str, Optional[str], str]


class TemporalAnalyzer:
    def __init__(self) -> None:
        self.tick_records: List[TickRecord] = []
        self.decision_history: List[DecisionTuple] = []
        self.decision_ticks: List[int] = []
        self.state_history: List[Tuple[int, Dict[str, Any]]] = []
        self._status_counter: Counter[str] = Counter()

    def add_tick_data(self, tick_record: TickRecord) -> None:
        self.tick_records.append(tick_record)

        for event in tick_record.node_events:
            self._status_counter[event.status] += 1

        for entry in tick_record.control_flow:
            self.decision_history.append(
                (
                    entry.composite_name,
                    entry.failed_child,
                    entry.final_status,
                )
            )
            self.decision_ticks.append(tick_record.tick)

        state_snapshot = dict(tick_record.blackboard_state)
        if tick_record.control_flow:
            last = tick_record.control_flow[-1]
            state_snapshot["__decision_signature__"] = (
                last.composite_name,
                last.failed_child,
                last.final_status,
            )
        self.state_history.append((tick_record.tick, state_snapshot))

    def analyze_patterns(self, max_pattern_length: int = 5) -> List[FrequentPattern]:
        if not self.decision_history:
            return []

        min_support = max(2, len(self.decision_history) // 10)
        suffix_db = [self.decision_history[i:] for i in range(len(self.decision_history))]
        miner = PrefixSpan(suffix_db)
        miner.maxlen = max_pattern_length

        try:
            mined_pairs = miner.frequent(minsup=min_support, closed=True)
        except TypeError:
            mined_pairs = miner.frequent(minsup=min_support)
            mined_pairs = self._closed_filter_pairs(mined_pairs)

        patterns: List[FrequentPattern] = []
        for _, raw_pattern in mined_pairs:
            if not raw_pattern:
                continue
            pattern: List[DecisionTuple] = [tuple(item) for item in raw_pattern]  # type: ignore[arg-type]
            tick_ranges = self._find_pattern_ranges(pattern)
            support = len(tick_ranges)
            if support < min_support:
                continue
            patterns.append(
                FrequentPattern(
                    pattern=pattern,
                    support=support,
                    tick_ranges=tick_ranges,
                )
            )

        patterns.sort(key=lambda p: (p.support, len(p.pattern)), reverse=True)
        return patterns[:100]

    def detect_changepoints(self) -> List[ChangePoint]:
        if len(self.state_history) < 4:
            return []

        ticks = [tick for tick, _ in self.state_history]
        signal_values = self._build_delta_signal([state for _, state in self.state_history])
        signal = np.array(signal_values, dtype=float).reshape(-1, 1)
        n = len(signal_values)

        variance = float(np.var(signal_values))
        bic_penalty = float(np.log(max(n, 2)) * max(variance, 1e-3) * 0.5)

        algo = rpt.Pelt(model="normal").fit(signal)
        breakpoints = algo.predict(pen=bic_penalty)

        changepoints: List[ChangePoint] = []
        window = 3
        for bp in breakpoints:
            if bp >= n:
                continue
            tick = ticks[bp]
            before = signal_values[max(0, bp - window) : bp]
            after = signal_values[bp : min(n, bp + window)]
            before_mean = float(np.mean(before)) if before else 0.0
            after_mean = float(np.mean(after)) if after else before_mean
            changepoints.append(
                ChangePoint(
                    tick=tick,
                    magnitude=abs(after_mean - before_mean),
                    before_mean=before_mean,
                    after_mean=after_mean,
                )
            )

        return changepoints

    @staticmethod
    def _build_delta_signal(state_history: Sequence[Dict[str, Any]]) -> List[int]:
        if not state_history:
            return []

        signal: List[int] = [0]
        prev = state_history[0]
        for cur in state_history[1:]:
            keys = set(prev.keys()).union(cur.keys())
            signal.append(sum(1 for k in keys if prev.get(k) != cur.get(k)))
            prev = cur
        return signal

    def _find_pattern_ranges(self, pattern: List[DecisionTuple]) -> List[Tuple[int, int]]:
        if not pattern or len(pattern) > len(self.decision_history):
            return []

        ranges: List[Tuple[int, int]] = []
        plen = len(pattern)
        for i in range(0, len(self.decision_history) - plen + 1):
            if self.decision_history[i : i + plen] == pattern:
                ranges.append((self.decision_ticks[i], self.decision_ticks[i + plen - 1]))
        return ranges

    @staticmethod
    def _is_subsequence(shorter: List[Any], longer: List[Any]) -> bool:
        if len(shorter) > len(longer):
            return False
        i = 0
        for item in longer:
            if i < len(shorter) and item == shorter[i]:
                i += 1
        return i == len(shorter)

    def _closed_filter_pairs(
        self,
        mined: List[Tuple[int, List[Any]]],
    ) -> List[Tuple[int, List[Any]]]:
        filtered: List[Tuple[int, List[Any]]] = []
        for i, (support_i, pattern_i) in enumerate(mined):
            redundant = False
            for j, (support_j, pattern_j) in enumerate(mined):
                if i == j:
                    continue
                if support_i != support_j:
                    continue
                if len(pattern_j) <= len(pattern_i):
                    continue
                if self._is_subsequence(pattern_i, pattern_j):
                    redundant = True
                    break
            if not redundant:
                filtered.append((support_i, pattern_i))
        return filtered
