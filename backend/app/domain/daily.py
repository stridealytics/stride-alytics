"""Daily picks: today's score, the wait flags and the list order (BR-140 to BR-143).

Pure functions on the standard library only, so the scheduler can use them. Alpha decides what is
safe to trade; this only orders that list by how good today looks for entering. The weights are
chosen defaults that have not been backtested.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

TRADING_DAYS = 252
SHARP_MOVE = 2.0  # multiples of the expected daily move
MIN_SCORE, MAX_SCORE = 5, 9  # alpha's watchlist starts at 5 of 9 rules
TOP_N, SECTOR_TOP, SECTOR_CAP = 30, 10, 3

PUT_CREDIT, CALL_CREDIT, CONDOR = "put_credit", "call_credit", "condor"
DEBIT_BULL, DEBIT_BEAR = "debit_bull", "debit_bear"

CHANGED = "The strategy or trend changed since the last list. Wait a day to confirm."


def trade_kind(strategy: str | None) -> str | None:
    """What the lead structure of a strategy tag needs from the price, or None when unclear."""
    lead = (strategy or "").lower().split(" / ")[0]
    if "condor" in lead:
        return CONDOR
    if "bull call debit" in lead:
        return DEBIT_BULL
    if "bear put debit" in lead:
        return DEBIT_BEAR
    if "bear call" in lead:
        return CALL_CREDIT
    if "bull put" in lead or "short put" in lead:
        return PUT_CREDIT
    return None


def trend_direction(trend: str | None) -> str:
    """'bull', 'bear' or '' (mixed or unknown), as alpha reads its trend label."""
    text = (trend or "").lower()
    if "bull" in text:
        return "bull"
    if "bear" in text:
        return "bear"
    above, below = text.count("above"), text.count("below")
    if above and not below:
        return "bull"
    return "bear" if below and not above else ""


def number(value: Any) -> float | None:
    try:
        found = float(value)
    except TypeError, ValueError:
        return None
    return found if math.isfinite(found) else None


def change_pct(now: Any, before: Any) -> float | None:
    new, old = number(now), number(before)
    return None if new is None or not old else round((new - old) / old * 100, 2)


def expected_move_pct(iv: Any) -> float | None:
    """One day's expected move in percent, from implied volatility stored as a fraction."""
    value = number(iv)
    return None if value is None or value <= 0 else value / math.sqrt(TRADING_DAYS) * 100


def move_units(change: float | None, iv: Any) -> float | None:
    """The price change as a multiple of the expected daily move."""
    expected = expected_move_pct(iv)
    return None if change is None or expected is None else change / expected


def _in_favour(kind: str | None, units: float) -> float:
    """The move, signed so that a negative value is a move against the trade's direction.

    Sellers of puts and buyers of call spreads lose on a fall; their mirrors lose on a rise.
    """
    return units if kind in (PUT_CREDIT, DEBIT_BULL) else -units


def move_points(kind: str | None, units: float | None) -> float:
    """0 to 25. A moderate move against the direction is the best entry; a sharp one is none."""
    if kind is None or units is None:
        return 12.0
    if kind == CONDOR:
        size = abs(units)
        return 25.0 if size <= 0.5 else 18.0 if size <= 1 else 8.0 if size <= SHARP_MOVE else 0.0
    signed = _in_favour(kind, units)
    if signed < -SHARP_MOVE:
        return 0.0
    if signed <= -0.5:
        return 25.0
    if signed < 0:
        return 18.0
    return 12.0 if signed <= 0.5 else 6.0


def iv_points(kind: str | None, change: float | None) -> float:
    """0 to 15. Sellers want implied volatility to rise, debit buyers want it to fall."""
    if kind is None or change is None:
        return 7.5
    if kind in (DEBIT_BULL, DEBIT_BEAR):
        change = -change
    if change >= 0.02:
        return 15.0
    if change >= 0.005:
        return 11.0
    if change > -0.005:
        return 7.5
    return 4.0 if change > -0.02 else 0.0


def quality_points(option_score: Any) -> float:
    """0 to 50, from alpha's 5 to 9 option score."""
    score = number(option_score)
    if score is None:
        return 0.0
    share = (score - MIN_SCORE) / (MAX_SCORE - MIN_SCORE)
    return 50.0 * min(1.0, max(0.0, share))


def sharp_move_against(kind: str | None, units: float | None) -> bool:
    if kind is None or units is None:
        return False
    if kind == CONDOR:
        return abs(units) > SHARP_MOVE
    return _in_favour(kind, units) < -SHARP_MOVE


def assess(
    today: Mapping[str, Any],
    previous: Mapping[str, Any] | None,
    listed: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """The daily columns of one pick.

    ``today`` is its watchlist row, ``previous`` the ticker's metrics on the previous published day
    and ``listed`` its pick on that day (None when it was not on that list).
    """
    strategy = today.get("strategy")
    kind = trade_kind(strategy)
    previous = previous or {}
    change = change_pct(today.get("price"), previous.get("price"))
    iv_now, iv_before = number(today.get("iv_30d")), number(previous.get("iv_30d"))
    iv_change = None if iv_now is None or iv_before is None else round(iv_now - iv_before, 4)
    units = move_units(change, iv_before or iv_now)

    before_strategy, before_trend = previous.get("strategy"), previous.get("trend")
    strategy_changed = bool(before_strategy) and before_strategy != strategy
    trend_changed = bool(before_trend) and trend_direction(before_trend) != trend_direction(
        today.get("trend")
    )

    wait = None
    if sharp_move_against(kind, units):
        wait = f"Sharp move against this trade ({change:+.1f}%)."
    elif strategy_changed or trend_changed:
        wait = CHANGED

    fresh = listed is None or strategy_changed
    score = (
        quality_points(today.get("option_score"))
        + move_points(kind, units)
        + iv_points(kind, iv_change)
        + (10.0 if fresh else 0.0)
    )
    return {
        "price_change_pct": change,
        "iv_change": iv_change,
        "day_status": "new" if listed is None else "repeat",
        "days_listed": 1 if listed is None else int(listed.get("days_listed") or 1) + 1,
        "daily_score": round(score),
        "wait_reason": wait,
    }


def order(picks: list[dict[str, Any]], top_n: int = TOP_N) -> list[dict[str, Any]]:
    """The published list with ``daily_rank``: clean before waiting, a chosen contract before
    none, then the score. At most ``SECTOR_CAP`` of one sector are in the first ``SECTOR_TOP``;
    the others follow them, not removed."""
    ranked = sorted(
        picks,
        key=lambda p: (
            p.get("wait_reason") is not None,
            p.get("strike") is None and not p.get("spread"),
            -(p.get("daily_score") or 0),
            -(p.get("confidence") or 0),
            p["symbol"],
        ),
    )
    head: list[dict[str, Any]] = []
    held: list[dict[str, Any]] = []
    rest: list[dict[str, Any]] = []
    sectors: dict[str, int] = {}
    for pick in ranked:
        if len(head) >= SECTOR_TOP:
            rest.append(pick)
            continue
        sector = pick.get("sector")
        if sector and sectors.get(sector, 0) >= SECTOR_CAP:
            held.append(pick)
            continue
        if sector:
            sectors[sector] = sectors.get(sector, 0) + 1
        head.append(pick)
    merged = head + held + rest
    return [{**pick, "daily_rank": i} for i, pick in enumerate(merged[:top_n], 1)]
