"""Technical indicators on completed daily bars, oldest first. Pure functions.

Each returns ``None`` when there is too little history; nothing is estimated or filled in.
"""

from __future__ import annotations

from collections.abc import Sequence
from math import log, sqrt
from typing import Literal

Trend = Literal["bullish", "bearish", "mixed", "unavailable"]

SWING_LOOKBACK = 126  # days searched for support and resistance
SWING_SIDE = 5  # days on each side a swing low/high must beat
LEVEL_MERGE = 0.01  # levels within 1% of each other are one level
MAX_LEVELS = 3


def sma(values: Sequence[float], n: int) -> float | None:
    return sum(values[-n:]) / n if len(values) >= n else None


def _ema_series(values: Sequence[float], n: int) -> list[float]:
    """EMA from the ``n``-th value on, seeded with the average of the first ``n``."""
    if len(values) < n:
        return []
    k = 2.0 / (n + 1)
    out = [sum(values[:n]) / n]
    for v in values[n:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def ema(values: Sequence[float], n: int) -> float | None:
    series = _ema_series(values, n)
    return series[-1] if series else None


def _wilder(values: Sequence[float], n: int) -> list[float]:
    """Wilder smoothing (a running average with weight 1/n), seeded with a plain average."""
    if len(values) < n:
        return []
    out = [sum(values[:n]) / n]
    for v in values[n:]:
        out.append((out[-1] * (n - 1) + v) / n)
    return out


def rsi(closes: Sequence[float], n: int = 14) -> float | None:
    changes = [b - a for a, b in zip(closes, closes[1:])]
    gains = _wilder([max(c, 0.0) for c in changes], n)
    losses = _wilder([max(-c, 0.0) for c in changes], n)
    if not gains:
        return None
    if losses[-1] == 0:
        return 100.0 if gains[-1] > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + gains[-1] / losses[-1])


def macd(closes: Sequence[float]) -> tuple[float, float, float] | None:
    """``(line, signal, histogram)`` for 12/26/9."""
    slow = _ema_series(closes, 26)
    if not slow:
        return None
    fast = _ema_series(closes, 12)[-len(slow) :]
    line = [f - s for f, s in zip(fast, slow)]
    signal = ema(line, 9)
    if signal is None:
        return None
    return line[-1], signal, line[-1] - signal


def _true_ranges(
    highs: Sequence[float], lows: Sequence[float], closes: Sequence[float]
) -> list[float]:
    return [
        max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        for i in range(1, len(closes))
    ]


def atr(
    highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], n: int = 14
) -> float | None:
    series = _wilder(_true_ranges(highs, lows, closes), n)
    return series[-1] if series else None


def adx(
    highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], n: int = 14
) -> float | None:
    plus: list[float] = []
    minus: list[float] = []
    for i in range(1, len(closes)):
        up, down = highs[i] - highs[i - 1], lows[i - 1] - lows[i]
        plus.append(up if up > down and up > 0 else 0.0)
        minus.append(down if down > up and down > 0 else 0.0)
    ranges = _wilder(_true_ranges(highs, lows, closes), n)
    dx: list[float] = []
    for tr, p, m in zip(ranges, _wilder(plus, n), _wilder(minus, n)):
        total = p + m
        dx.append(0.0 if tr == 0 or total == 0 else 100.0 * abs(p - m) / total)
    series = _wilder(dx, n)
    return series[-1] if series else None


def bollinger_position(closes: Sequence[float], n: int = 20, width: float = 2.0) -> float | None:
    """Where the last close sits in the bands: 0 = lower, 1 = upper (can be outside)."""
    mean = sma(closes, n)
    if mean is None:
        return None
    deviation = sqrt(sum((v - mean) ** 2 for v in closes[-n:]) / n)
    if deviation == 0:
        return None
    lower = mean - width * deviation
    return (closes[-1] - lower) / (2 * width * deviation)


def realized_vol(closes: Sequence[float], n: int = 30) -> float | None:
    """Annualised standard deviation of the last ``n`` daily log returns (0.25 = 25%)."""
    if len(closes) < n + 1:
        return None
    window = closes[-(n + 1) :]
    returns = [log(b / a) for a, b in zip(window, window[1:])]
    mean = sum(returns) / n
    return sqrt(sum((r - mean) ** 2 for r in returns) / (n - 1)) * sqrt(252)


def _merge(levels: list[float]) -> list[float]:
    groups: list[list[float]] = []
    for level in sorted(levels):
        if groups and level <= groups[-1][0] * (1 + LEVEL_MERGE):
            groups[-1].append(level)
        else:
            groups.append([level])
    return [sum(g) / len(g) for g in groups]


def support_resistance(
    highs: Sequence[float], lows: Sequence[float], price: float
) -> tuple[list[float], list[float]]:
    """Swing lows below and swing highs above ``price``, nearest first."""
    start = max(SWING_SIDE, len(lows) - SWING_LOOKBACK)
    swing_lows: list[float] = []
    swing_highs: list[float] = []
    for i in range(start, len(lows) - SWING_SIDE):
        around = range(i - SWING_SIDE, i + SWING_SIDE + 1)
        if all(lows[i] < lows[j] for j in around if j != i):
            swing_lows.append(lows[i])
        if all(highs[i] > highs[j] for j in around if j != i):
            swing_highs.append(highs[i])
    support = [v for v in _merge(swing_lows) if v < price]
    resistance = [v for v in _merge(swing_highs) if v > price]
    return support[::-1][:MAX_LEVELS], resistance[:MAX_LEVELS]


def trend(closes: Sequence[float]) -> Trend:
    fast, slow = sma(closes, 50), sma(closes, 200)
    if fast is None or slow is None:
        return "unavailable"
    if closes[-1] > fast > slow:
        return "bullish"
    if closes[-1] < fast < slow:
        return "bearish"
    return "mixed"


def period_return_pct(closes: Sequence[float], days: int) -> float | None:
    if len(closes) <= days or closes[-days - 1] == 0:
        return None
    return (closes[-1] / closes[-days - 1] - 1.0) * 100.0
