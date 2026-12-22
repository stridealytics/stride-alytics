"""weekly_watchlist: filtering, strategy tags, and column resilience."""

from __future__ import annotations

import pandas as pd

from app.screener.weekly_watchlist import weekly_watchlist

FAR = pd.Timestamp.today() + pd.Timedelta(days=45)
SOON = pd.Timestamp.today() + pd.Timedelta(days=5)


def _row(**over) -> dict:
    """A row that passes all filters (score 6, earnings 45 days out)."""
    base = {
        "Ticker": "NVDA",
        "Price": 850.0,
        "Sector": "Technology",
        "Option Score": 6,
        "IV Rank (1y)": 65,
        "IV 30d": 0.45,
        "Next Earnings Date": FAR,
        "Trend (Above/Below 20/50/200 EMA)": "Above 20, 50, 200 (Bullish)",
    }
    base.update(over)
    return base


def _df(*rows) -> pd.DataFrame:
    return pd.DataFrame(list(rows))


# --- column resilience ---


def test_missing_sector_column_does_not_crash() -> None:
    """Pipeline must not raise KeyError when the data source omits Sector."""
    row = _row()
    row.pop("Sector")
    out = weekly_watchlist(_df(row))
    assert len(out) == 1
    assert "Sector" in out.columns
    assert pd.isna(out.iloc[0]["Sector"])


def test_sector_column_preserved_when_present() -> None:
    out = weekly_watchlist(_df(_row()))
    assert out.iloc[0]["Sector"] == "Technology"


# --- earnings buffer ---


def test_ticker_excluded_when_earnings_within_14_days() -> None:
    out = weekly_watchlist(_df(_row(Next_Earnings_Date=SOON)))
    # SOON is < 14 days — the row must be dropped
    # (column name uses spaces so pass via dict)
    row = {**_row()}
    row["Next Earnings Date"] = SOON
    out = weekly_watchlist(pd.DataFrame([row]))
    assert len(out) == 0


def test_ticker_excluded_when_earnings_date_unknown() -> None:
    row = {**_row()}
    row["Next Earnings Date"] = pd.NaT
    out = weekly_watchlist(pd.DataFrame([row]))
    assert len(out) == 0


# --- score threshold ---


def test_score_below_5_excluded() -> None:
    out = weekly_watchlist(_df(_row(**{"Option Score": 4})))
    assert len(out) == 0


def test_score_5_included() -> None:
    out = weekly_watchlist(_df(_row(**{"Option Score": 5})))
    assert len(out) == 1


# --- regime-aware strategy tags ---


def test_defensive_regime_suppresses_iron_condor() -> None:
    out = weekly_watchlist(
        _df(_row(**{"IV Rank (1y)": 60, "Trend (Above/Below 20/50/200 EMA)": ""})),
        regime_state="DEFENSIVE",
    )
    assert "Iron Condor" not in out.iloc[0]["Strategy Tag"]


def test_normal_regime_allows_iron_condor() -> None:
    out = weekly_watchlist(
        _df(_row(**{"IV Rank (1y)": 60, "Trend (Above/Below 20/50/200 EMA)": ""}))
    )
    assert "Iron Condor" in out.iloc[0]["Strategy Tag"]


def test_empty_dataframe_returns_empty() -> None:
    out = weekly_watchlist(pd.DataFrame())
    assert out.empty
