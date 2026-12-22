"""Rank defined-risk strategies for one ticker by a match score (not a win probability).

The weights and thresholds are untested judgement, not business rules; the DTE and delta ranges
come from the Base/Growth layer profiles (business rules §4.1). Pure functions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.domain import downtrend as dt
from app.domain.allocation import growth_locked
from app.domain.regime_score import UNKNOWN
from app.domain.strategy_matrix import BLOCKED, build_matrix

PUT_SPREAD = "Put Credit Spread"
CALL_SPREAD = "Call Credit Spread"
IRON_CONDOR = "Iron Condor"
STRATEGIES = (PUT_SPREAD, CALL_SPREAD, IRON_CONDOR)  # also the order that breaks ties

WEIGHTS = {"trend": 35, "regime": 30, "premium": 20, "relative_strength": 15}
MINIMUM_COVERAGE = 70
STRONG_TREND_ADX = 25.0

Status = Literal["ranked", "none_suitable", "insufficient_data"]


@dataclass(frozen=True)
class Profile:
    dte_min: int
    dte_max: int
    delta_min: float
    delta_max: float
    iv_rank_minimum: int


PROFILES = {
    "base": Profile(45, 60, 0.10, 0.18, 30),
    "growth": Profile(30, 45, 0.20, 0.30, 50),
}

_TREND_SCORES: dict[str, dict[str, int]] = {
    PUT_SPREAD: {"bullish": 100, "mixed": 50, "bearish": 0},
    CALL_SPREAD: {"bearish": 100, "mixed": 50, "bullish": 0},
    IRON_CONDOR: {"mixed": 100, "bullish": 30, "bearish": 30},
}
_REGIME_SCORES = {"available": 100, "limited": 50}


@dataclass
class Idea:
    strategy: str
    match_score: float
    score_coverage: int
    availability: str
    rationale: list[str] = field(default_factory=list)


@dataclass
class Ranking:
    status: Status
    reason: str | None
    ideas: list[Idea] = field(default_factory=list)
    context: list[str] = field(default_factory=list)  # facts shared by every idea


def _fit(score: int) -> str:
    return "Good fit" if score >= 100 else "Partial fit" if score >= 50 else "Poor fit"


def premium_score(ratio: float) -> int:
    """``ratio`` is ATM implied volatility over 30-day realized volatility."""
    if ratio >= 1.2:
        return 100
    return 60 if ratio >= 1.0 else 20


def relative_strength_score(strategy: str, points: float) -> int:
    """``points`` is the 3-month return minus SPY's, in percentage points."""
    if strategy == IRON_CONDOR:
        return 100 if -5 <= points <= 5 else 30
    if -5 <= points <= 5:
        return 50
    return 100 if (points > 5) == (strategy == PUT_SPREAD) else 0


def rank(
    *,
    layer: str,
    trend: str,
    adx: float | None,
    regime_state: str,
    premium_ratio: float | None,
    relative_points: float | None,
    market_mode: str | None = None,
    symbol: str = "",
) -> Ranking:
    missing = [
        name
        for name, absent in (
            ("the ticker trend", trend == "unavailable"),
            ("the market regime", regime_state == UNKNOWN),
        )
        if absent
    ]
    if missing:
        return Ranking("insufficient_data", f"Ranking needs {' and '.join(missing)}.")
    # A blocked market still ranks ideas, for review only. Where a trade is actually possible
    # (SPY, QQQ, IWM in a downtrend) only the call credit spread is offered.
    downtrend = market_mode == dt.DOWNTREND and symbol.upper() in dt.ALLOWED_UNDERLYINGS
    if layer == "growth" and growth_locked(regime_state):
        return Ranking("none_suitable", f"The Growth layer is locked in a {regime_state} regime.")

    cells = {
        row["strategy"]: row["cells"][regime_state]
        for row in build_matrix(regime_state, gate_clear=None)["rows"]
    }
    ideas: list[Idea] = []
    short_of_data = False
    for strategy in (CALL_SPREAD,) if downtrend else STRATEGIES:
        cell = cells[strategy]
        if cell["base_availability"] == BLOCKED or layer not in cell["layers"]:
            continue
        availability = cell["base_availability"]
        trend_score = _TREND_SCORES[strategy][trend]
        factors: list[tuple[str, int]] = [
            ("trend", trend_score),
            ("regime", _REGIME_SCORES[availability]),
        ]
        rationale = [f"Trend: {_fit(trend_score)}.", f"Regime: {cell['note']}"]
        if premium_ratio is not None:
            factors.append(("premium", premium_score(premium_ratio)))
        if relative_points is not None:
            rs = relative_strength_score(strategy, relative_points)
            factors.append(("relative_strength", rs))
            rationale.append(f"Relative strength: {_fit(rs)}.")
        coverage = sum(WEIGHTS[name] for name, _ in factors)
        if coverage < MINIMUM_COVERAGE:
            short_of_data = True
            continue
        if layer == "growth" and (adx is None or adx < STRONG_TREND_ADX):
            rationale.append("The Growth layer expects a strong trend; this one is not confirmed.")
        total = sum(WEIGHTS[name] * score for name, score in factors)
        ideas.append(Idea(strategy, round(total / coverage, 1), coverage, availability, rationale))

    # Facts every idea shares are stated once, not repeated on each card.
    context = [f"Ticker trend is {trend}."]
    if premium_ratio is not None:
        context.append(
            f"Implied volatility is {premium_ratio:.2f} times recent realized volatility."
        )
    if relative_points is not None:
        context.append(f"3-month return is {relative_points:+.1f} points against SPY.")

    if ideas:
        return Ranking("ranked", None, sorted(ideas, key=lambda i: -i.match_score), context)
    if short_of_data:
        return Ranking(
            "insufficient_data",
            "Option premium and relative strength data are not both available enough to rank.",
        )
    return Ranking("none_suitable", f"No strategy suits this layer in a {regime_state} regime.")
