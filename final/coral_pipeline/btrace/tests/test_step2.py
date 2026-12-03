from __future__ import annotations

from btrace.step2_temporal_analysis import TemporalAnalyzer
from btrace.tests.scenarios import generate_scenario


def test_temporal_analyzer_runs_on_scenario() -> None:
    tick_records, _ = generate_scenario(num_ticks=20)
    ta = TemporalAnalyzer()
    for rec in tick_records:
        ta.add_tick_data(rec)
    patterns = ta.analyze_patterns()
    cps = ta.detect_changepoints()
    assert isinstance(patterns, list)
    assert isinstance(cps, list)
