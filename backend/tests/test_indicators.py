"""Indicator definitions used by ticker analysis."""

from __future__ import annotations

import pytest

from app.domain import indicators as ind

RISING = [100 + i * 0.5 for i in range(300)]
FALLING = [300 - i * 0.5 for i in range(300)]


def test_too_little_history_gives_none_not_an_estimate() -> None:
    short = [1.0, 2.0, 3.0]
    assert ind.sma(short, 20) is None and ind.ema(short, 20) is None
    assert ind.rsi(short) is None and ind.macd(short) is None
    assert ind.atr(short, short, short) is None and ind.adx(short, short, short) is None
    assert ind.bollinger_position(short) is None and ind.realized_vol(short) is None
    assert ind.trend(short) == "unavailable"
    assert ind.period_return_pct(short, 21) is None


def test_averages() -> None:
    assert ind.sma([1, 2, 3, 4], 2) == 3.5
    # Seeded with the average of the first 2 (1.5), then k = 2/3.
    assert ind.ema([1, 2, 3], 2) == pytest.approx(2.5)


def test_rsi_extremes() -> None:
    assert ind.rsi(RISING) == 100.0
    assert ind.rsi(FALLING) == pytest.approx(0.0)
    assert ind.rsi([5.0] * 30) == 50.0


def test_trend_needs_price_and_both_averages_in_order() -> None:
    assert ind.trend(RISING) == "bullish"
    assert ind.trend(FALLING) == "bearish"
    assert ind.trend([*RISING[:-1], 100.0]) == "mixed"


def test_ranges_of_a_steady_series() -> None:
    highs, lows = [c + 1 for c in RISING], [c - 1 for c in RISING]
    assert ind.atr(highs, lows, RISING) == pytest.approx(2.0)
    assert ind.adx(highs, lows, RISING) == pytest.approx(100.0)
    line, signal, histogram = ind.macd(RISING)  # type: ignore[misc]
    assert line > 0 and histogram == pytest.approx(line - signal)
    assert ind.bollinger_position([5.0] * 20) is None  # bands have no width
    assert ind.realized_vol([5.0] * 40) == 0.0


def test_support_and_resistance_are_nearby_swings() -> None:
    wave = [100.0 + (abs((i % 20) - 10)) for i in range(120)]  # swings between 100 and 110
    support, resistance = ind.support_resistance(wave, wave, 105.0)
    assert support == [100.0] and resistance == [110.0]


def test_period_return() -> None:
    assert ind.period_return_pct([100.0, 110.0], 1) == pytest.approx(10.0)
