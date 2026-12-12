from datetime import date

import pandas as pd

from app.screener import pick_contract as pc


def _chain(rows):
    return pd.DataFrame(rows, columns=["strike", "bid", "ask", "openInterest", "impliedVolatility"])


def test_only_premium_selling_tags_get_a_side():
    assert pc.short_side("Short Put / Bull Put Spread") == "put"
    assert pc.short_side("Bear Call Spread / Iron Condor") == "call"
    for tag in (
        "Bull Call Debit Spread / Call Calendar",
        "Bear Put Debit Spread / Put Calendar",
        "Iron Condor / Short Strangle",
        "Directional Spread",
        None,
    ):
        assert pc.short_side(tag) is None


def test_delta_signs_and_at_the_money():
    assert 0.5 < pc.bs_delta(100, 100, 45, 0.3, "call") < 0.6
    assert -0.5 < pc.bs_delta(100, 100, 45, 0.3, "put") < -0.4


def test_limits_filter_contracts():
    chain = _chain(
        [
            [89, 0.98, 1.02, 900, 0.30],  # passes
            [86, 0.80, 1.20, 900, 0.30],  # spread too wide
            [88, 1.00, 1.04, 100, 0.30],  # too little open interest
            [99, 4.00, 4.10, 900, 0.30],  # delta too high
            [89, 0.00, 1.00, 900, 0.30],  # no bid
        ]
    )
    found = pc.candidates(chain, 100, "2027-01-15", 50, "put")
    assert [(c["contract_strike"], c["contract_credit"]) for c in found] == [(89.0, 1.0)]
    assert -0.18 <= found[0]["contract_delta"] <= -0.10


def test_choose_uses_only_expiries_in_the_window(monkeypatch):
    asked = []

    class Ticker:
        options = ("2027-01-01", "2027-01-20", "2027-03-19")

        def __init__(self, symbol):
            pass

        def option_chain(self, expiry):
            asked.append(expiry)
            return type("Chain", (), {"puts": _chain([[89, 0.98, 1.02, 900, 0.30]]), "calls": None})

    monkeypatch.setattr(pc.yf, "Ticker", Ticker)
    got = pc.choose("AAA", 100, "Short Put / Bull Put Spread", today=date(2026, 12, 1))
    assert asked == ["2027-01-20"] and got["contract_strike"] == 89.0


def test_no_contract_leaves_fields_blank_with_a_reason(monkeypatch):
    class Ticker:
        options = ()

        def __init__(self, symbol):
            pass

    monkeypatch.setattr(pc.yf, "Ticker", Ticker)
    got = pc.choose("AAA", 100, "Short Put / Bull Put Spread")
    assert got["contract_strike"] is None and "No expiry" in got["contract_note"]
    assert "not a single short" in pc.choose("AAA", 100, "Directional Spread")["contract_note"]
