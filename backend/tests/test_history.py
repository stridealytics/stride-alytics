"""Recommendation history rows (BR-121)."""

from __future__ import annotations

from datetime import date

import pytest

from app.domain import history, paper
from app.domain.downtrend import pick_text

TODAY = date(2026, 1, 7)  # Wednesday


def leg(action, side, strike):
    return {"action": action, "type": side, "strike": float(strike)}


PUT = [leg("Sell", "put", 90)]
DEBIT = [leg("Buy", "call", 100), leg("Sell", "call", 110)]
CONDOR = [
    leg("Sell", "put", 90),
    leg("Buy", "put", 85),
    leg("Sell", "call", 110),
    leg("Buy", "call", 115),
]


def pick(symbol="AAA", week="2026-01-05", **over):
    base = {
        "symbol": symbol,
        "week_of": week,
        "company_name": None,
        "strategy": "Short Put",
        "strike": 90.0,
        "long_strike": None,
        "expiry": "2026-03-20",
        "entry_price": 1.5,
        "underlying_price": 100.0,
        "spread": None,
        "confidence": 0.5,
    }
    return {**base, **over}


def trade(ident="t1", **over):
    base = {
        "id": ident,
        "week_of": "2026-01-05",
        "symbol": "AAA",
        "strategy": "short_put",
        "variant": "",
        "published": True,
        "expiry": "2026-03-20",
        "legs": PUT,
        "opened_on": "2026-01-05",
        "underlying_price": 100.0,
        "fee": 0.65,
        "open_cash": 1.5,
        "max_loss": 8850.0,
        "status": "open",
        "closed_on": None,
        "exit_reason": None,
        "realized_pnl": None,
    }
    return {**base, **over}


def close(price, day="2026-01-07", symbol="AAA", split=None):
    return {"symbol": symbol, "as_of": day, "close": price, "split_ratio": split}


def test_breakeven_of_each_strategy():
    assert paper.breakeven("short_put", PUT, 1.5) == [88.5]
    assert paper.breakeven("call_spread", [leg("Sell", "call", 110)], 1.0) == [111.0]
    assert paper.breakeven("iron_condor", CONDOR, 2.0) == [88.0, 112.0]
    assert paper.breakeven("bull_call_debit", DEBIT, -4.0) == [104.0]
    put_debit = [leg("Buy", "put", 100), leg("Sell", "put", 90)]
    assert paper.breakeven("bear_put_debit", put_debit, -4.0) == [96.0]


@pytest.mark.parametrize(
    ("price", "cash"), [(80, -5.0), (87, -3.0), (100, 0.0), (112, -2.0), (130, -5.0)]
)
def test_condor_value_at_expiry(price, cash):
    assert paper.expiry_cash(CONDOR, price) == cash


@pytest.mark.parametrize(
    ("close_cash", "status"), [(-1.0, "in_profit"), (-2.0, "behind"), (-2.6, "at_risk")]
)
def test_open_trade_status(close_cash, status):
    marks = {"t1": {"close_cash": close_cash}}
    [row] = history.build([pick()], [trade()], marks, [close(95)], TODAY, 200)
    assert row["status"] == status
    assert row["pnl"] == paper.net_pnl(1.5, close_cash, 1, 0.65)


def test_missing_and_absent_marks():
    [row] = history.build([pick()], [trade()], {"t1": {"close_cash": None}}, [], TODAY, 200)
    assert (row["status"], row["pnl"]) == ("quote_missing", None)
    [row] = history.build([pick()], [trade()], {}, [], TODAY, 200)
    assert row["status"] == "waiting"


def test_closed_trade_and_holding_to_expiry():
    done = trade(
        expiry="2026-01-02",
        status="closed",
        exit_reason="stop",
        closed_on="2025-12-30",
        opened_on="2025-12-01",
        realized_pnl=-151.3,
    )
    [row] = history.build([], [done], {}, [close(95, "2026-01-02")], TODAY, 200)
    assert (row["status"], row["result"]) == ("stopped_out", "loss")
    assert row["expiry_pnl"] == 148.7 and row["published"] is True


def test_a_split_leaves_results_uncalculated():
    done = trade(expiry="2026-01-02", opened_on="2025-12-01")
    closes = [close(25, "2025-12-15", split=4.0), close(24, "2026-01-02")]
    [row] = history.build([pick()], [done], {}, closes, TODAY, 200)
    assert row["split"] and row["expiry_pnl"] is None and row["price_change"] is None


def test_picks_without_a_trade():
    picks = [
        pick("NEW"),
        pick("OLD", week="2025-12-01"),
        pick("NONE", strike=None, expiry=None, entry_price=50.0, underlying_price=None),
        pick("AAA", week="2026-01-12"),
    ]
    rows = history.build(picks, [trade()], {}, [close(55, symbol="NONE")], TODAY, 200)
    status = {(r["symbol"], r["week_of"]): r["status"] for r in rows}
    assert status[("NEW", "2026-01-05")] == "waiting"
    assert status[("OLD", "2025-12-01")] == "not_tracked"
    assert status[("NONE", "2026-01-05")] == "no_contract"
    assert status[("AAA", "2026-01-12")] == "already_tracked"
    none = next(r for r in rows if r["symbol"] == "NONE")
    assert (none["price_then"], none["price_change"], none["price_tone"]) == (50.0, 10.0, "green")


def test_debit_versions_get_a_row_each_and_newest_comes_first():
    spread = {"kind": "bull_call_debit", "net": 4.0, "expiry": "2026-03-20", "legs": DEBIT}
    bull = pick(strategy="Bull Call Debit Spread", strike=None, spread=spread)
    versions = [
        trade(v, variant=v, strategy="bull_call_debit", legs=DEBIT, open_cash=-4.0) for v in "AB"
    ]
    older = pick("ZZZ", week="2025-12-29")
    rows = history.build([older, bull], versions, {}, [], TODAY, 200)
    assert [(r["symbol"], r["variant"]) for r in rows] == [("AAA", "A"), ("AAA", "B"), ("ZZZ", "")]
    assert len(history.build([older, bull], versions, {}, [], TODAY, 2)) == 2


@pytest.mark.parametrize(("now", "tone"), [(120, "green"), (90, "amber"), (80, "red")])
def test_price_colour_against_breakeven(now, tone):
    assert history.price_tone([88.5], "short_put", 100, now) == tone


@pytest.mark.parametrize("tag", ["Directional Spread", "No Clear Setup"])
def test_a_pick_without_a_setup_says_so(tag):
    rationale, note = pick_text(f"{tag}; option score 5/9", "old note")
    assert rationale == "No Clear Setup; option score 5/9"
    assert "none is suggested" in note
