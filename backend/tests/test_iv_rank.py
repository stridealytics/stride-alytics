"""IV Rank from stored history."""

from __future__ import annotations

from app.domain.iv_rank import MINIMUM_OBSERVATIONS, rank_and_percentile


def test_needs_enough_history_and_a_current_value() -> None:
    assert rank_and_percentile(0.3, [0.2] * (MINIMUM_OBSERVATIONS - 1)) == (None, None)
    assert rank_and_percentile(None, [0.2] * MINIMUM_OBSERVATIONS) == (None, None)


def test_rank_is_clamped_to_the_period_range() -> None:
    history = [0.2] * 100 + [0.4] * 100
    assert rank_and_percentile(0.5, history) == (100.0, 100.0)
    assert rank_and_percentile(0.1, history) == (0.0, 0.0)


def test_flat_history_has_no_rank() -> None:
    assert rank_and_percentile(0.3, [0.2] * MINIMUM_OBSERVATIONS) == (None, 100.0)
