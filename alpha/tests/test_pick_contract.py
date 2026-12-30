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
        "Iron Condor",
        "No Clear Setup",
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
    assert asked == ["2027-01-01", "2027-01-20"] and got["contract_strike"] == 89.0
    assert got["contract_expiry"] == "2027-01-20"  # 50 days beats 31 days when both pass


def _one_expiry_chain(options, rows_by_expiry):
    class Ticker:
        def __init__(self, symbol):
            pass

        def option_chain(self, expiry):
            return type("Chain", (), {"puts": _chain(rows_by_expiry[expiry]), "calls": None})

    Ticker.options = options
    return Ticker


def test_a_30_day_expiry_is_used_when_nothing_is_in_45_to_60(monkeypatch):
    ticker = _one_expiry_chain(
        ("2027-01-15", "2027-04-16"),
        {
            "2027-01-15": [[92, 1.38, 1.42, 900, 0.30]],
        },
    )
    monkeypatch.setattr(pc.yf, "Ticker", ticker)
    # 2027-01-15 is 30 days out from 2026-12-16; 2027-04-16 is beyond the window
    got = pc.choose("AAA", 100, "Short Put / Bull Put Spread", today=date(2026, 12, 16))
    assert got["contract_expiry"] == "2027-01-15"
    assert got["contract_strike"] == 92.0


def test_nothing_in_28_to_65_days_leaves_the_pick_blank(monkeypatch):
    ticker = _one_expiry_chain(("2026-12-24", "2027-04-16"), {})
    monkeypatch.setattr(pc.yf, "Ticker", ticker)
    got = pc.choose("AAA", 100, "Short Put / Bull Put Spread", today=date(2026, 12, 16))
    assert got["contract_strike"] is None and "28 to 65" in got["contract_note"]


def test_the_expiry_ends_five_days_before_earnings(monkeypatch):
    rows = [[90, 1.20, 1.25, 900, 0.30]]
    ticker = _one_expiry_chain(
        ("2027-01-15", "2027-01-29", "2027-02-19"),
        {"2027-01-15": rows, "2027-01-29": rows, "2027-02-19": rows},
    )
    monkeypatch.setattr(pc.yf, "Ticker", ticker)
    today = date(2026, 12, 22)
    # Earnings on Feb 3: the latest expiry is 5 days earlier, so Feb 19 is out and Jan 29 is in.
    got = pc.choose(
        "AAA", 100, "Short Put / Bull Put Spread", today=today, earnings=date(2027, 2, 3)
    )
    assert got["contract_expiry"] == "2027-01-29"
    # Earnings on Feb 1 leave no listed expiry of 28 days or more that ends 5 days before them.
    none = pc.choose(
        "AAA", 100, "Short Put / Bull Put Spread", today=today, earnings=date(2027, 1, 20)
    )
    assert (
        none["contract_strike"] is None and "Earnings are on Jan 20, 2027" in none["contract_note"]
    )
    # An unknown or distant report changes nothing.
    far = pc.choose(
        "AAA", 100, "Short Put / Bull Put Spread", today=today, earnings=date(2027, 6, 1)
    )
    assert far["contract_expiry"] in {"2027-01-29", "2027-02-19"}


def test_no_contract_leaves_fields_blank_with_a_reason(monkeypatch):
    class Ticker:
        options = ()

        def __init__(self, symbol):
            pass

    monkeypatch.setattr(pc.yf, "Ticker", Ticker)
    got = pc.choose("AAA", 100, "Short Put / Bull Put Spread")
    assert got["contract_strike"] is None and "No expiry" in got["contract_note"]
    assert pc.choose("AAA", 100, "No Clear Setup")["contract_note"] == pc.NO_SETUP_NOTE
    assert pc.choose("AAA", 100, "Straddle")["contract_spread"] is None


def test_a_call_is_only_offered_as_a_spread():
    chain = pd.DataFrame(
        [[105, 1.90, 2.10], [110, 0.90, 1.10], [115, 0.30, 0.50]], columns=["strike", "bid", "ask"]
    )
    short = {"contract_strike": 105.0, "contract_credit": 2.0}
    spread = pc.add_long_leg(chain, short)
    assert (spread["contract_long_strike"], spread["contract_credit"]) == (110.0, 1.0)
    # No higher call quoted: no pick, never a naked call.
    assert pc.add_long_leg(chain.head(1), short) is None


def _quotes(rows):
    """Rows of (strike, mid, delta); the implied volatility is irrelevant once delta is faked."""
    return pd.DataFrame(
        [
            {
                "strike": k,
                "bid": m - 0.02,
                "ask": m + 0.02,
                "openInterest": 900,
                "impliedVolatility": d,
            }
            for k, m, d in rows
        ]
    )


def test_a_debit_spread_buys_near_60_delta_and_sells_near_30(monkeypatch):
    monkeypatch.setattr(pc, "bs_delta", lambda spot, strike, days, iv, side: iv)
    chain = _quotes([(95, 8.0, 0.6), (105, 3.0, 0.3), (115, 1.0, 0.12)])
    (spread,) = pc.debit_spreads(chain, 100, "2027-02-19", 50, "call")
    assert [(leg["action"], leg["strike"]) for leg in spread["legs"]] == [
        ("Buy", 95),
        ("Sell", 105),
    ]
    assert (spread["net"], spread["max_profit"], spread["max_loss"]) == (5.0, 5.0, 5.0)
    assert spread["targets"] == [7.5, 8.75]
    assert spread["stop"] == 2.5


def test_an_iron_condor_has_four_legs_and_adds_both_credits(monkeypatch):
    monkeypatch.setattr(pc, "bs_delta", lambda spot, strike, days, iv, side: iv)
    puts = _quotes([(85, 0.4, 0.05), (90, 1.2, 0.14)])
    calls = _quotes([(110, 1.1, 0.14), (115, 0.3, 0.05)])
    (condor,) = pc.condors(puts, calls, 100, "2027-02-19", 50)
    assert [(leg["action"], leg["strike"]) for leg in condor["legs"]] == [
        ("Sell", 90),
        ("Buy", 85),
        ("Sell", 110),
        ("Buy", 115),
    ]
    assert condor["net"] == 1.6
    assert condor["max_loss"] == 3.4
    assert condor["targets"] == [0.8]
    assert condor["stop"] == 3.2


def test_no_condor_when_one_side_has_nothing(monkeypatch):
    monkeypatch.setattr(pc, "bs_delta", lambda spot, strike, days, iv, side: iv)
    calls = _quotes([(110, 1.1, 0.14), (115, 0.3, 0.05)])
    assert pc.condors(_quotes([(90, 1.2, 0.5)]), calls, 100, "2027-02-19", 50) == []


def test_tags_that_build_spreads():
    assert pc.debit_side("Bull Call Debit Spread / Call Calendar") == "call"
    assert pc.debit_side("Bear Put Debit Spread / Put Calendar") == "put"
    assert pc.debit_side("Bear Call Spread") is None
    assert pc.is_condor("Iron Condor / Butterfly")
    assert not pc.is_condor("Bear Call Spread / Iron Condor")


def test_a_near_miss_names_the_closest_option_and_what_it_failed(monkeypatch):
    monkeypatch.setattr(pc, "bs_delta", lambda spot, strike, days, iv, side: iv)
    rows = [
        [88, 1.00, 1.04, 420, 0.14],  # open interest a little short
        [86, 0.80, 1.20, 900, 0.14],  # spread far too wide
        [99, 4.00, 4.10, 900, 0.60],  # delta nowhere near: never "closest"
    ]
    ticker = _one_expiry_chain(("2027-01-15",), {"2027-01-15": rows})
    monkeypatch.setattr(pc.yf, "Ticker", ticker)
    got = pc.choose("AAA", 100, "Short Put / Bull Put Spread", today=date(2026, 12, 1))
    assert got["contract_strike"] is None and got["contract_spread"] is None
    assert got["contract_note"].startswith("No put with delta 0.10 to 0.18")
    assert got["contract_note"].endswith(
        "Closest, for information only: Jan 15: sell 88 put, open interest 420 (needs 500)."
    )


def test_a_condor_near_miss_names_only_the_side_that_failed(monkeypatch):
    monkeypatch.setattr(pc, "bs_delta", lambda spot, strike, days, iv, side: iv)
    puts = _quotes([(85, 0.4, 0.05), (90, 1.2, 0.14)])
    calls = _quotes([(110, 1.1, 0.14), (115, 0.3, 0.05)])
    calls["openInterest"] = 450
    chain = type("Chain", (), {"puts": puts, "calls": calls})
    note = pc.near_miss([("2027-02-19", 50, chain)], 100, "Iron Condor")
    assert note == (
        "Closest, for information only: Feb 19: sell 110 call, open interest 450 (needs 500)."
    )


def test_a_near_miss_call_is_never_one_that_cannot_be_hedged(monkeypatch):
    monkeypatch.setattr(pc, "bs_delta", lambda spot, strike, days, iv, side: iv)
    calls = _quotes([(110, 1.1, 0.14)])  # nothing higher to buy
    calls["openInterest"] = 450
    chain = type("Chain", (), {"puts": None, "calls": calls})
    assert pc.near_miss([("2027-02-19", 50, chain)], 100, "Bear Call Spread") is None


def test_a_spread_only_put_tag_buys_a_lower_put(monkeypatch):
    monkeypatch.setattr(pc, "bs_delta", lambda spot, strike, days, iv, side: -iv)
    puts = _quotes([(85, 0.4, 0.05), (90, 1.2, 0.14)])
    ticker = type(
        "Ticker",
        (),
        {
            "options": ("2027-01-15",),
            "__init__": lambda self, symbol: None,
            "option_chain": lambda self, e: type("Chain", (), {"puts": puts, "calls": None}),
        },
    )
    monkeypatch.setattr(pc.yf, "Ticker", ticker)
    today = date(2026, 12, 1)

    spread = pc.choose("AAA", 100, "Bull Put Spread only", today=today)
    assert (spread["contract_strike"], spread["contract_long_strike"]) == (90.0, 85.0)
    assert spread["contract_credit"] == 0.8  # net of the bought put
    # The ordinary tag still allows the single sold put.
    single = pc.choose("AAA", 100, "Short Put / Bull Put Spread", today=today)
    assert (single["contract_strike"], single["contract_long_strike"]) == (90.0, None)

    # No lower put quoted: no pick, and nothing unprotected is named as closest.
    puts = puts[puts["strike"] == 90]
    none = pc.choose("AAA", 100, "Bull Put Spread only", today=today)
    assert none["contract_strike"] is None and "Closest" not in none["contract_note"]
