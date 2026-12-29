"""GET /api/v1/analysis/{symbol}."""

from __future__ import annotations

import asyncio
import time
from datetime import date, timedelta

import pytest

from app import database
from app.models import IvHistory
from app.services import analysis
from app.services.analysis_data import Profile, EventDates, _next_date
from app.utils.asyncio_utils import psycopg_loop_factory
from tests.conftest import make_bars


def _get(client, headers, symbol="AAPL", **params):
    return client.get(f"/api/v1/analysis/{symbol}", headers=headers, params=params)


def _data(client, headers, symbol="AAPL", **params):
    response = _get(client, headers, symbol, **params)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _rules(data):
    return {r["rule_id"]: r["status"] for r in data["gate"]["rules"]}


def test_needs_sign_in(client) -> None:
    assert client.get("/api/v1/analysis/AAPL").status_code == 401


def test_full_analysis(client, dev_headers) -> None:
    d = _data(client, dev_headers, "aapl")
    assert d["symbol"] == "AAPL" and d["company_name"] == "Apple Inc." and d["layer"] == "base"
    assert d["quote"]["price"] == 249.5 and d["quote"]["data"]["status"] == "available"
    assert d["technicals"]["trend"] == "bullish"
    assert d["relative_strength"]["periods"][0]["sector_etf"] == "XLK"
    assert [c["kind"] for c in d["catalysts"]] == ["ex_dividend", "earnings"]
    assert d["catalysts_data"]["missing_fields"] == ["macro"]
    assert d["gate"]["market_status"] == "clear"
    assert d["gate"]["entry_status"] == "contract_check_required"
    rules = _rules(d)
    assert rules["BR-010"] == "clear" and rules["BR-020"] == "clear"
    assert rules["BR-017"] == rules["BR-018"] == rules["BR-024"] == "not_evaluated"


@pytest.mark.parametrize("symbol", ["1ABC", "AB CD", "TOOLONGNAME", "A$B"])
def test_badly_formed_symbol_is_422(client, dev_headers, symbol) -> None:
    assert _get(client, dev_headers, symbol).status_code == 422


def test_unknown_symbol_is_404_and_fetches_nothing_else(client, dev_headers, analysis_data) -> None:
    assert _get(client, dev_headers, "ZZZZ").status_code == 404
    assert analysis_data.calls == [("history", "ZZZZ")]


def test_dotted_share_class_uses_a_hyphen(client, dev_headers) -> None:
    assert _data(client, dev_headers, "brk.b")["symbol"] == "BRK-B"


def test_etf_has_no_company_rules_and_no_sector(client, dev_headers, analysis_data) -> None:
    analysis_data.events = EventDates()
    d = _data(client, dev_headers, "SPY")
    assert d["layer"] == "base" and d["quote"]["data"]["status"] == "available"
    assert d["relative_strength"]["periods"][0]["sector_etf"] is None
    assert d["catalysts"] == [] and d["catalysts_data"]["missing_fields"] == ["macro"]
    assert not {"BR-019", "BR-020", "BR-042"} & set(_rules(d))


def test_missing_sections_are_reported_and_never_filled_in(
    client, dev_headers, analysis_data
) -> None:
    del analysis_data.bars["SPY"]
    analysis_data.profiles = {}
    analysis_data.events = None
    d = _data(client, dev_headers)
    assert d["quote"]["data"]["status"] == "partial" and d["company_name"] is None
    assert d["relative_strength"]["periods"][0]["spy_return_pct"] is None
    assert d["catalysts_data"]["status"] == "unavailable"
    assert d["gate"]["entry_status"] == "review_only"
    assert _rules(d)["BR-020"] == "not_evaluated"


def test_short_history_gives_partial_technicals(client, dev_headers, analysis_data) -> None:
    analysis_data.bars["AAPL"] = make_bars([10.0 + i for i in range(30)])
    t = _data(client, dev_headers)["technicals"]
    assert t["trend"] == "unavailable" and t["moving_averages"]["sma_200"] is None
    assert t["data"]["status"] == "partial" and "sma_200" in t["data"]["missing_fields"]


def test_partial_last_bar_is_priced_but_not_used_in_indicators(
    client, dev_headers, analysis_data
) -> None:
    closes = [100.0] * 250 + [200.0]
    analysis_data.bars["AAPL"] = make_bars(closes, partial_last=True)
    d = _data(client, dev_headers)
    assert d["quote"]["price"] == 200.0
    assert d["technicals"]["moving_averages"]["sma_20"] == 100.0


def test_a_slow_section_times_out_without_failing_the_page(
    client, dev_headers, analysis_data, monkeypatch
) -> None:
    monkeypatch.setattr(analysis, "SECTION_TIMEOUT_SECONDS", 0.2)

    def slow(symbol):
        time.sleep(1.0)

    monkeypatch.setattr(analysis_data, "profile", slow)
    d = _data(client, dev_headers)
    assert d["company_name"] is None and d["gate"]["entry_status"] == "review_only"


def test_falling_market_pauses_entries(client, dev_headers, regime_inputs) -> None:
    regime_inputs.falling_market()
    d = _data(client, dev_headers)
    assert d["gate"]["market_status"] == "blocked" and d["gate"]["entry_status"] == "paused"
    assert _rules(d)["BR-010"] == "blocked"


def test_enforcement_off_is_review_only(client, dev_headers, regime_inputs) -> None:
    regime_inputs.falling_market()
    assert (
        client.put(
            "/api/v1/settings", headers=dev_headers, json={"enforce_gate": False}
        ).status_code
        == 200
    )
    gate = _data(client, dev_headers)["gate"]
    assert gate["enforce_gate"] is False and gate["entry_status"] == "review_only"


def test_small_company_defaults_to_growth_and_base_is_blocked(
    client, dev_headers, analysis_data
) -> None:
    analysis_data.profiles["AAPL"].market_cap = 5e9
    assert _data(client, dev_headers)["layer"] == "growth"
    d = _data(client, dev_headers, layer="base")
    assert d["layer"] == "base" and _rules(d)["BR-042"] == "blocked"


def test_existing_exposure_and_correlation(client, dev_headers, returns_data) -> None:
    portfolio = client.post("/api/v1/portfolio", headers=dev_headers, json={"name": "P"})
    portfolio_id = portfolio.json()["portfolio_id"]
    for symbol in ("AAPL", "NVDA"):
        response = client.post(
            "/api/v1/trades",
            headers=dev_headers,
            json={
                "portfolio_id": portfolio_id,
                "direction": "long",
                "symbol": symbol,
                "trade_type": "stock",
                "entry_date": str(date.today() - timedelta(days=30)),
                "entry_price": 100,
                "quantity": 1,
                "risk_amount": 4000,
                "band": "B",
            },
        )
        assert response.status_code in (200, 201), response.text
    same = [0.01, -0.02, 0.03] * 20
    returns_data.by_symbol = {"AAPL": same, "NVDA": same}
    p = _data(client, dev_headers)["portfolio_correlation"]
    assert p["existing_exposure"]["open_trades"] == 1
    assert p["existing_exposure"]["capital_at_risk"] == 4000
    assert p["existing_exposure"]["bands"] == ["B"]
    assert p["relationships"] == [{"held_symbol": "NVDA", "correlation": 1.0, "status": "blocked"}]


def test_past_event_dates_are_not_upcoming() -> None:
    today = date(2026, 12, 12)
    assert _next_date(date(2026, 11, 11), today) is None
    assert _next_date([date(2026, 11, 11), date(2027, 1, 28)], today) == date(2027, 1, 28)


def test_ranked_strategies_with_indicative_setup(client, dev_headers) -> None:
    d = _data(client, dev_headers)
    assert d["volatility"]["current_iv"] == 0.3 and d["volatility"]["iv_rank"] is None
    assert d["recommendations_status"] == "ranked"
    first = d["recommendations"][0]
    assert first["rank"] == 1 and first["strategy"] == "Put Credit Spread"
    assert first["setup"]["iv_rank_check"] == "not_verified"
    assert "max_loss" not in first["setup"]


def test_missing_iv_still_ranks_with_lower_coverage(client, dev_headers, analysis_data) -> None:
    analysis_data.iv = None
    d = _data(client, dev_headers)
    assert d["volatility"]["data"]["status"] == "unavailable"
    assert d["recommendations"][0]["score_coverage"] == 75


def test_blocked_gate_still_shows_strategies_for_review(client, dev_headers, regime_inputs) -> None:
    regime_inputs.falling_market()
    d = _data(client, dev_headers)
    assert d["gate"]["entry_status"] == "paused"
    assert d["recommendations_status"] == "ranked"


def _store_iv(values: list[float], ticker: str = "AAPL") -> None:
    async def go() -> None:
        async with database.async_session_factory() as session:
            session.add_all(
                IvHistory(
                    ticker=ticker, as_of=date.today() - timedelta(days=i + 1), atm_iv=v, dte=30
                )
                for i, v in enumerate(values)
            )
            await session.commit()

    asyncio.run(go(), loop_factory=psycopg_loop_factory())


def test_iv_rank_needs_enough_history(client, dev_headers) -> None:
    _store_iv([0.2, 0.4])
    d = _data(client, dev_headers)
    assert d["volatility"]["iv_rank"] is None
    assert d["volatility"]["iv_history_days"] == 2
    assert d["recommendations"][0]["setup"]["iv_rank_check"] == "not_verified"


@pytest.mark.parametrize("high,check", [(0.4, "met"), (0.9, "not_met")])
def test_iv_rank_from_a_year_of_history(client, dev_headers, high, check) -> None:
    _store_iv([0.2] * 100 + [high] * 100)
    d = _data(client, dev_headers)
    # current IV is 0.30: halfway between 0.2 and 0.4, a seventh of the way to 0.9
    assert d["volatility"]["iv_rank"] == (50.0 if high == 0.4 else 14.3)
    assert d["volatility"]["iv_percentile"] == 50.0
    assert d["recommendations"][0]["setup"]["iv_rank_check"] == check


def test_valuation_is_given_for_companies_only(client, dev_headers, analysis_data) -> None:
    analysis_data.profiles["AAPL"] = Profile(
        "EQUITY", "Apple Inc.", "Technology", 3e12, eps_ttm=20.0, book_value=50.0, revenue=4e11
    )
    value = _data(client, dev_headers)["valuation"]
    assert value["status"] == "undervalued" and value["intrinsic_value"] == 470.0
    assert value["sector_etf"] == "XLK" and value["ps"] == 7.5
    assert _data(client, dev_headers, "SPY")["valuation"] is None
