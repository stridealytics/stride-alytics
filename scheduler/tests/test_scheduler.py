"""Smoke tests for the scheduler scripts: no network, no Supabase."""

import importlib
import os
import sys
from datetime import date, datetime, timezone

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")
sys.path.insert(0, SCRIPTS)


def test_every_script_imports_with_scheduler_dependencies_only():
    """Regression: three scripts crashed on import because scipy/structlog were not installed."""
    for name in (
        "calculate_greeks",
        "fetch_market_data",
        "generate_picks",
        "generate_regime",
        "health_check",
        "prune_data",
        "record_iv",
    ):
        importlib.import_module(name)
    # the backend modules the scheduler reuses must import too
    import app.services.greeks  # noqa: F401
    import app.services.screener  # noqa: F401


def test_greeks_use_the_underlying_spot():
    import calculate_greeks as cg

    rows = [
        {"symbol": "AAA", "strike": 100, "expiry": "2030-01-18", "option_type": "call", "implied_vol": 0.3},
        {"symbol": "AAA", "strike": 100, "expiry": "2030-01-18", "option_type": "put", "implied_vol": None},
        {"symbol": "AAA", "strike": 100, "expiry": "2020-01-17", "option_type": "call", "implied_vol": 0.3},
    ]
    updates = cg.compute_updates(rows, spot=100.0, today=date(2029, 12, 1))
    assert len(updates) == 1  # no IV -> skipped; expired -> skipped
    assert 0.4 < updates[0]["delta"] < 0.7  # ATM call
    assert set(updates[0]) >= {"symbol", "strike", "expiry", "option_type", "delta", "vega"}


def test_prune_plan_never_touches_user_data():
    import prune_data as pd

    plan = pd.plan(date(2026, 6, 1), datetime(2026, 6, 1, tzinfo=timezone.utc))
    tables = {t for t, _, _ in plan}
    assert "options" in tables and "daily_metrics" in tables
    assert not tables & {"trades", "portfolios", "audit_events", "signal_log", "ticker_universe", "alpha_state"}
    assert all(flt.startswith("lt.") for _, _, flt in plan)


def test_picks_are_alphas_list_not_a_second_rule_set():
    import generate_picks as gp

    rows = [
        {"ticker": "aapl", "price": 190.5, "option_score": 8, "iv_rank_1y": 60,
         "strategy": "Short Put / Bull Put Spread", "next_earnings_date": "2027-01-20T00:00:00"},
        {"ticker": "TSLA", "price": 250, "option_score": 6, "iv_rank_1y": 70,
         "strategy": "Bear Call Spread / Iron Condor"},
        {"ticker": "MSFT", "price": 330, "option_score": 9, "iv_rank_1y": 40,
         "strategy": "Iron Condor / Short Strangle"},
        {"ticker": "NOPRICE", "price": None, "option_score": 9},
    ]
    picks = gp.build_picks(rows, "2026-11-23", limit=3)
    assert [p["symbol"] for p in picks] == ["MSFT", "AAPL", "TSLA"]
    assert [p["side"] for p in picks] == ["stock", "put", "call"]  # option type, not direction
    assert picks[0]["confidence"] == 1.0 and picks[1]["confidence"] == 0.89
    assert picks[0]["strike"] is None and picks[0]["expiry"] is None  # never invented
    assert "next earnings 2027-01-20" in picks[1]["rationale"]
    assert all(p["week_of"] == "2026-11-23" for p in picks)


def test_picks_carry_the_chosen_contract_and_exit_levels():
    import generate_picks as gp

    row = {
        "ticker": "AAPL", "price": 285.39, "option_score": 8,
        "strategy": "Short Put / Bull Put Spread", "contract_note": None,
        "contract_strike": 260, "contract_expiry": "2027-01-15",
        "contract_credit": 2.4, "contract_delta": -0.14,
    }
    missing = {**row, "ticker": "MSFT", "contract_strike": None, "contract_credit": None,
               "contract_note": "No expiry 45 to 60 days out."}
    with_one, without = gp.build_picks([row, missing], "2026-11-23")
    assert (with_one["strike"], with_one["expiry"]) == (260, "2027-01-15")
    assert (with_one["entry_price"], with_one["target_price"], with_one["stop_loss"]) == (2.4, 1.2, 4.8)
    assert with_one["underlying_price"] == 285.39 and with_one["delta"] == -0.14
    assert without["entry_price"] == 285.39 and without["target_price"] is None
    assert without["contract_note"] == "No expiry 45 to 60 days out."
    assert set(with_one) == set(without)  # one bulk insert needs the same keys on every row


def test_picks_rank_a_contract_first_then_liquid_and_drop_very_wide_spreads():
    import generate_picks as gp

    contract = {"contract_note": None, "contract_strike": 90, "contract_expiry": "2027-01-15",
                "contract_credit": 1.0, "contract_delta": -0.14}
    blank = {"contract_note": "No expiry 28 to 65 days out.", "contract_strike": None}
    rows = [
        {"ticker": "HIGHNOCONTRACT", "price": 100, "option_score": 9, **blank},
        {"ticker": "THIN", "price": 100, "option_score": 8, **contract},
        {"ticker": "LIQUID", "price": 100, "option_score": 6, **contract},
        {"ticker": "WIDE", "price": 100, "option_score": 9, **blank},
        {"ticker": "UNKNOWN", "price": 100, "option_score": 7, **contract},
    ]
    liquidity = {
        "THIN": {"spread": 4, "volume": 900},
        "LIQUID": {"spread": 4, "volume": 9000},
        "WIDE": {"spread": 16, "volume": 9000},
        "HIGHNOCONTRACT": {"spread": 3, "volume": 9000},
    }
    picks = gp.build_picks(rows, "2026-12-14", liquidity=liquidity)
    # WIDE (no contract, 16%) is dropped; UNKNOWN has no metrics, so it is kept and counts as liquid
    assert [p["symbol"] for p in picks] == ["UNKNOWN", "LIQUID", "THIN", "HIGHNOCONTRACT"]
    by_symbol = {p["symbol"]: p for p in picks}
    assert "thin liquidity (volume 900)" in by_symbol["THIN"]["rationale"]
    assert "thin liquidity" not in by_symbol["LIQUID"]["rationale"]
    assert "thin liquidity" not in by_symbol["UNKNOWN"]["rationale"]


def test_low_volume_alone_marks_a_pick_thin():
    import generate_picks as gp

    assert gp.thin_reason({"spread": 5, "volume": 900}) == "volume 900"
    assert gp.thin_reason({"spread": 5, "volume": 9000}) is None
    assert gp.thin_reason(None) is None


def test_a_missing_liquidity_lookup_never_blocks_publishing():
    import generate_picks as gp

    class Failing:
        def get(self, *args, **kwargs):
            raise RuntimeError("down")

    assert gp.fetch_liquidity(Failing(), "2026-12-14") == {}


def test_contracts_are_added_only_to_picks_that_have_none():
    import generate_picks as gp

    calls = []

    class Resp:
        def __init__(self, data=None):
            self._data = data or []

        def raise_for_status(self):
            pass

        def json(self):
            return self._data

    class Client:
        def get(self, url, **kwargs):
            return Resp([{"symbol": "AAA"}, {"symbol": "BBB"}])

        def patch(self, url, **kwargs):
            calls.append(kwargs)
            return Resp()

    picks = [
        {"symbol": "AAA", "strike": 90, "expiry": "2027-01-15", "entry_price": 1.0,
         "target_price": 0.5, "stop_loss": 2.0, "delta": -0.14, "underlying_price": 100,
         "contract_note": None},
        {"symbol": "BBB", "strike": None},  # still no contract: nothing to add
        {"symbol": "CCC", "strike": 50},  # already has a strike in the database or is new
    ]
    assert gp.backfill_contracts(Client(), "2026-12-14", picks) == 1
    assert calls[0]["params"]["symbol"] == "eq.AAA" and calls[0]["params"]["strike"] == "is.null"
    assert calls[0]["json"]["strike"] == 90


def test_picks_carry_the_company_name_when_known():
    import generate_picks as gp

    rows = [
        {"ticker": "aapl", "price": 190.5, "option_score": 8},
        {"ticker": "AVGO", "price": 900, "option_score": 7},
    ]
    picks = gp.build_picks(rows, "2026-11-23", names={"AAPL": "Apple Inc."})
    assert {p["symbol"]: p["company_name"] for p in picks} == {"AAPL": "Apple Inc.", "AVGO": None}


def test_a_failed_name_lookup_never_blocks_publishing(monkeypatch):
    import types
    import generate_picks as gp

    class Ticker:
        def __init__(self, symbol):
            self.symbol = symbol

        @property
        def info(self):
            if self.symbol == "BAD":
                raise RuntimeError("rate limited")
            return {"longName": "Apple Inc.", "shortName": "Apple"}

    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=Ticker))
    assert gp.lookup_company_names(["AAPL", "BAD"]) == {"AAPL": "Apple Inc."}


def test_side_follows_the_option_type_in_the_strategy_tag():
    import generate_picks as gp

    expected = {
        "Short Put / Bull Put Spread": "put",
        "Bear Call Spread / Iron Condor": "call",
        "Bull Call Debit Spread / Call Calendar": "call",
        "Bear Put Debit Spread / Put Calendar": "put",
        "Iron Condor / Short Strangle": "stock",
        "Iron Condor / Butterfly": "stock",
        "Directional Spread": "stock",
        None: "stock",
    }
    assert {tag: gp.side_for(tag) for tag in expected} == expected


def test_stale_alpha_list_is_not_published():
    import pytest
    import generate_picks as gp

    gp.check_fresh("2026-11-20", date(2026, 11, 22))  # Friday's list on Sunday is fine
    with pytest.raises(RuntimeError, match="stale"):
        gp.check_fresh("2026-11-01", date(2026, 11, 22))


def test_prune_refuses_tiny_retention(monkeypatch):
    import prune_data

    assert prune_data.retention_errors() == []
    monkeypatch.setattr(prune_data, "ALPHA_DAYS", 0)
    assert prune_data.retention_errors() == ["ALPHA_RETENTION_DAYS=0"]


def test_health_check_expects_the_previous_weekday():
    import health_check

    assert health_check.expected_latest_day(date(2026, 11, 24)) == date(2026, 11, 23)  # Tue -> Mon
    assert health_check.expected_latest_day(date(2026, 11, 23)) == date(2026, 11, 20)  # Mon -> Fri
    assert health_check.expected_latest_day(date(2026, 11, 22)) == date(2026, 11, 20)  # Sun -> Fri


def test_iv_recording_skips_tickers_without_a_quote():
    import record_iv
    from app.services.analysis_data import AtmIv

    class Bars:
        closes = [100.0]
        last_date = date(2026, 12, 11)

    class Data:
        def history(self, ticker):
            if ticker == "BAD":
                raise RuntimeError("no data")
            return Bars()

        def atm_iv(self, ticker, price):
            return AtmIv(0.25, 27) if ticker == "AAA" else None

    assert record_iv.normalize(["brk.b", "BRK-B", " aaa "]) == ["AAA", "BRK-B"]
    assert record_iv.collect(["AAA", "BAD", "CCC"], Data(), pause=0) == [
        {"ticker": "AAA", "as_of": "2026-12-11", "atm_iv": 0.25, "dte": 27}
    ]


def test_picks_are_for_next_week_once_friday_has_closed():
    import generate_picks as gp

    def monday(day: int, hour: int) -> str:
        return gp.week_start(datetime(2026, 11, day, hour, tzinfo=timezone.utc)).isoformat()

    assert monday(19, 23) == "2026-11-16"  # Thursday
    assert monday(20, 15) == "2026-11-16"  # Friday, market open
    assert monday(20, 22) == "2026-11-23"  # Friday's scheduled run
    assert monday(21, 3) == "2026-11-23"  # that run started late, on Saturday
    assert monday(21, 12) == "2026-11-23"  # Saturday backup
    assert monday(22, 23) == "2026-11-23"  # Sunday, by hand
    assert monday(23, 1) == "2026-11-23"  # Sunday run started late, on Monday


def test_a_call_pick_is_never_published_without_its_bought_leg():
    import generate_picks as gp

    row = {
        "price": 100,
        "contract_note": None,
        "contract_strike": 105,
        "contract_credit": 1.0,
        "contract_delta": 0.17,
        "contract_expiry": "2027-01-15",
        "contract_long_strike": 110,
    }
    spread = gp.contract_fields(row, "call")
    assert (spread["strike"], spread["long_strike"]) == (105.0, 110.0)
    naked = gp.contract_fields({**row, "contract_long_strike": None}, "call")
    assert "strike" not in naked and naked["long_strike"] is None
    # Before migration 021 the column is absent: still no naked call.
    old = {k: v for k, v in row.items() if k != "contract_long_strike"}
    assert "strike" not in gp.contract_fields(old, "call")
    assert gp.contract_fields(old, "put")["strike"] == 105.0


def test_a_put_spread_is_published_with_both_strikes():
    import generate_picks as gp

    row = {
        "price": 100,
        "strategy": "Bull Put Spread only",
        "contract_note": None,
        "contract_strike": 90,
        "contract_credit": 0.8,
        "contract_delta": -0.14,
        "contract_expiry": "2027-01-15",
        "contract_long_strike": 85,
    }
    spread = gp.contract_fields(row, "put")
    assert (spread["strike"], spread["long_strike"], spread["entry_price"]) == (90.0, 85.0, 0.8)
    # Half a spread is never published, while an ordinary short put still is.
    half = {**row, "contract_long_strike": None}
    assert "strike" not in gp.contract_fields(half, "put") and not gp.has_contract(half)
    single = {**half, "strategy": "Short Put / Bull Put Spread"}
    assert gp.contract_fields(single, "put")["strike"] == 90.0 and gp.has_contract(single)


def test_a_spread_is_published_whole_with_no_strike():
    import generate_picks as gp

    spread = {"kind": "bull_call_debit", "net": 4.0}
    row = {"price": 100, "contract_note": None, "contract_strike": None, "contract_spread": spread}
    fields = gp.contract_fields(row, "call")
    assert fields["spread"] == spread
    assert "strike" not in fields


def test_a_chosen_contract_is_not_judged_by_the_ticker_level_spread():
    gp = importlib.import_module("generate_picks")
    rows = [
        {"ticker": "PUT", "price": 100, "strategy": "Short Put", "contract_strike": 90},
        {"ticker": "CONDOR", "price": 100, "strategy": "Iron Condor", "contract_spread": {}},
        {"ticker": "NAKED", "price": 100, "strategy": "Bear Call Spread", "contract_strike": 110},
        {"ticker": "NONE", "price": 100, "strategy": "Short Put"},
    ]
    liquidity = {r["ticker"]: {"spread": 40, "volume": 9000} for r in rows}
    picks = gp.build_picks(rows, "2026-01-05", liquidity=liquidity)
    assert {p["symbol"] for p in picks} == {"PUT", "CONDOR"}
    assert all("thin liquidity" not in p["rationale"] for p in picks)


def test_only_the_reason_changes_on_picks_without_a_contract(monkeypatch):
    gp = importlib.import_module("generate_picks")
    answers = [[{"week_of": "2026-12-28"}], [{"symbol": "AAPL", "contract_note": "old"}]]
    patched = []

    class Answer:
        def __init__(self, data=None):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

    class Table:
        def get(self, url, **kwargs):
            return Answer(answers.pop(0))

        def patch(self, url, **kwargs):
            patched.append(kwargs["json"])
            return Answer()

    rows = [{"ticker": "AAPL", "contract_note": "new"}, {"ticker": "MSFT", "contract_note": "x"}]
    monkeypatch.setattr(gp, "fetch_latest_watchlist", lambda client: (date(2026, 12, 29), rows))
    assert gp.refresh_notes(Table()) == 1
    assert patched == [{"contract_note": "new"}]
