"""Strategy ranking: score table, coverage and regime/layer filtering."""

from __future__ import annotations

import pandas as pd
import pytest

from app.domain import recommend as r
from app.services.analysis_data import _usable_iv


def _rank(**over):
    inputs = {
        "layer": "base",
        "trend": "bullish",
        "adx": 30.0,
        "regime_state": "NORMAL",
        "premium_ratio": 1.3,
        "relative_points": 8.0,
    }
    return r.rank(**{**inputs, **over})


@pytest.mark.parametrize(
    "trend,first",
    [("bullish", r.PUT_SPREAD), ("bearish", r.CALL_SPREAD), ("mixed", r.IRON_CONDOR)],
)
def test_trend_decides_the_leader(trend, first) -> None:
    points = {"bullish": 8.0, "bearish": -8.0, "mixed": 0.0}[trend]
    ranking = _rank(trend=trend, relative_points=points)
    assert ranking.status == "ranked" and ranking.ideas[0].strategy == first
    assert ranking.ideas[0].match_score == 100 and ranking.ideas[0].score_coverage == 100


@pytest.mark.parametrize("ratio,score", [(1.2, 100), (1.19, 60), (1.0, 60), (0.99, 20)])
def test_premium_score(ratio, score) -> None:
    assert r.premium_score(ratio) == score


@pytest.mark.parametrize(
    "strategy,points,score",
    [
        (r.PUT_SPREAD, 6, 100),
        (r.PUT_SPREAD, 5, 50),
        (r.PUT_SPREAD, -6, 0),
        (r.CALL_SPREAD, -6, 100),
        (r.CALL_SPREAD, 6, 0),
        (r.IRON_CONDOR, -5, 100),
        (r.IRON_CONDOR, 6, 30),
    ],
)
def test_relative_strength_score(strategy, points, score) -> None:
    assert r.relative_strength_score(strategy, points) == score


def test_match_score_is_the_weighted_average_of_what_is_known() -> None:
    put = next(i for i in _rank(premium_ratio=None).ideas if i.strategy == r.PUT_SPREAD)
    assert put.score_coverage == 80 and put.match_score == 100


def test_coverage_below_70_is_not_ranked() -> None:
    ranking = _rank(premium_ratio=None, relative_points=None)
    assert ranking.status == "insufficient_data" and ranking.ideas == [] and ranking.reason


@pytest.mark.parametrize("over", [{"trend": "unavailable"}, {"regime_state": "UNKNOWN"}])
def test_trend_and_regime_are_required(over) -> None:
    assert _rank(**over).status == "insufficient_data"


def test_locked_growth_layer_gets_nothing() -> None:
    ranking = _rank(layer="growth", regime_state="DEFENSIVE")
    assert ranking.status == "none_suitable" and "locked" in (ranking.reason or "")


def test_strategies_must_suit_the_layer_in_this_regime() -> None:
    names = [i.strategy for i in _rank(layer="growth", regime_state="GROWTH").ideas]
    assert names == [r.PUT_SPREAD]  # condor and call spread are base-only in a GROWTH regime


def test_growth_layer_notes_a_weak_trend() -> None:
    idea = _rank(layer="growth", adx=18.0).ideas[0]
    assert any("strong trend" in line for line in idea.rationale)


@pytest.mark.parametrize(
    "bid,ask,iv,expected",
    [(1.0, 1.2, 0.3, 0.3), (0.0, 0.0, 0.3, None), (1.0, 1.2, 0.00001, None)],
)
def test_implied_volatility_needs_a_real_quote(bid, ask, iv, expected) -> None:
    rows = pd.DataFrame({"strike": [100.0], "bid": [bid], "ask": [ask], "impliedVolatility": [iv]})
    assert _usable_iv(rows, 101.0) == expected
