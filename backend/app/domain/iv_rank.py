"""IV Rank and IV percentile from a ticker's own daily implied volatility. Pure functions."""

from __future__ import annotations

from collections.abc import Sequence

LOOKBACK_DAYS = 365  # calendar days
MINIMUM_OBSERVATIONS = 200  # about ten months of trading days; fewer is not a yearly rank


def rank_and_percentile(
    current: float | None, history: Sequence[float]
) -> tuple[float | None, float | None]:
    """Both 0-100, or ``(None, None)`` without enough history.

    Rank places ``current`` between the lowest and highest value of the period; percentile is the
    share of days that were below it.
    """
    if current is None or len(history) < MINIMUM_OBSERVATIONS:
        return None, None
    low, high = min(history), max(history)
    rank = None
    if high > low:
        rank = round(min(max((current - low) / (high - low) * 100, 0.0), 100.0), 1)
    percentile = round(sum(v < current for v in history) / len(history) * 100, 1)
    return rank, percentile
