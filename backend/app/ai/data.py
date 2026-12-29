"""The facts the AI is given about one pick. Fetched by the app, never recalled by the model.

Read-only: it reuses the analysis page's providers and pure calculations. Anything that cannot be
fetched is left out. No account size, holdings or user details are included.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Protocol, TypeVar

from app.ai import ranking
from app.ai import rules as ai
from app.domain import indicators as ind
from app.domain import valuation as val
from app.services.analysis_data import AnalysisData, YahooAnalysisData

log = logging.getLogger(__name__)

MAX_NEWS = 8
YEARS = 4
STATEMENT_ROWS = {
    "income_stmt": ("Total Revenue", "Gross Profit", "Operating Income", "Net Income"),
    "balance_sheet": ("Total Debt", "Cash And Cash Equivalents", "Stockholders Equity"),
    "cashflow": ("Operating Cash Flow", "Capital Expenditure", "Free Cash Flow"),
}
PICK_FIELDS = (
    "symbol",
    "company_name",
    "sector",
    "side",
    "strike",
    "long_strike",
    "expiry",
    "entry_price",
    "target_price",
    "stop_loss",
    "underlying_price",
    "delta",
    "spread",
    "rationale",
    "contract_note",
    "confidence",
    "ev",
    "week_of",
)

T = TypeVar("T")


class Research(Protocol):
    def financials(self, symbol: str) -> dict[str, dict[str, float]]: ...

    def news(self, symbol: str) -> list[dict[str, str]]: ...


class YahooResearch:
    def financials(self, symbol: str) -> dict[str, dict[str, float]]:
        """``{row: {fiscal year end: value}}`` for the last few years."""
        import yfinance as yf

        ticker = yf.Ticker(symbol)
        found: dict[str, dict[str, float]] = {}
        for statement, rows in STATEMENT_ROWS.items():
            frame = getattr(ticker, statement)
            if frame is None or frame.empty:
                continue
            for row in rows:
                if row not in frame.index:
                    continue
                values = {
                    str(column)[:10]: float(value)
                    for column, value in list(frame.loc[row].items())[:YEARS]
                    if value == value  # not NaN
                }
                if values:
                    found[row] = values
        return found

    def news(self, symbol: str) -> list[dict[str, str]]:
        import yfinance as yf

        items = []
        for entry in yf.Ticker(symbol).news or []:
            item = _headline(entry)
            if item:
                items.append(item)
        return items[:MAX_NEWS]


def _headline(entry: dict[str, Any]) -> dict[str, str] | None:
    """One Yahoo news entry, in either of the shapes yfinance has returned."""
    content = entry.get("content") or entry
    title = content.get("title")
    url = (content.get("canonicalUrl") or {}).get("url") or content.get("link") or ""
    if not title or not url.startswith("https://"):
        return None
    publisher = (content.get("provider") or {}).get("displayName") or content.get("publisher")
    return {
        "title": str(title)[:300],
        "url": url[:500],
        "publisher": str(publisher or ""),
        "published": str(content.get("pubDate") or "")[:10],
    }


def _optional(call: Callable[[], T], label: str, symbol: str) -> T | None:
    try:
        return call()
    except Exception as exc:  # noqa: BLE001 - yfinance raises many types; a gap is reported
        log.warning("ai_data.failed %s %s: %s", label, symbol, type(exc).__name__)
        return None


def _technicals(data: AnalysisData, symbol: str) -> dict[str, Any] | None:
    bars = data.history(symbol)
    if bars is None:
        return None
    end = -1 if bars.partial_last else None  # completed days only
    highs, lows, closes = bars.highs[:end], bars.lows[:end], bars.closes[:end]
    support, resistance = ind.support_resistance(highs, lows, bars.closes[-1])
    iv = data.atm_iv(symbol, bars.closes[-1])
    values = {
        "price": bars.closes[-1],
        "price_date": bars.last_date.isoformat(),
        "trend": ind.trend(closes),
        "sma_50": ind.sma(closes, 50),
        "sma_200": ind.sma(closes, 200),
        "rsi_14": ind.rsi(closes),
        "adx_14": ind.adx(highs, lows, closes),
        "return_3m_pct": ind.period_return_pct(closes, 63),
        "support": [round(v, 2) for v in support],
        "resistance": [round(v, 2) for v in resistance],
        "implied_volatility": None if iv is None else iv.implied_vol,
        "realized_volatility_30d": ind.realized_vol(closes),
    }
    return {k: round(v, 4) if isinstance(v, float) else v for k, v in values.items()}


def facts(
    pick: dict[str, Any],
    data: AnalysisData,
    research: Research,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Everything sent to the model about one pick."""
    symbol = pick["symbol"]
    result: dict[str, Any] = {"pick": {k: pick.get(k) for k in PICK_FIELDS}}
    technicals = _optional(lambda: _technicals(data, symbol), "technicals", symbol)
    profile = _optional(lambda: data.profile(symbol), "profile", symbol)
    dates = _optional(lambda: data.dates(symbol), "dates", symbol)
    result["technicals"] = technicals
    result["company"] = None
    if profile:
        result["company"] = {k: v for k, v in vars(profile).items() if v is not None}
    result["events"] = None
    if dates:
        result["events"] = {
            "next_earnings": dates.next_earnings and dates.next_earnings.isoformat(),
            "ex_dividend": dates.ex_dividend and dates.ex_dividend.isoformat(),
        }
    result["valuation"] = None
    if profile and profile.quote_type == "EQUITY" and technicals:
        growth = _optional(lambda: data.growth(symbol), "growth", symbol)
        valued = val.evaluate(
            price=technicals["price"],
            eps_ttm=profile.eps_ttm,
            growth_rate=growth.rate if growth else None,
            book_value=profile.book_value,
            market_cap=profile.market_cap,
            revenue=profile.revenue,
            aaa_yield=_optional(data.aaa_yield, "aaa_yield", symbol),
            sector_pe=None,
            one_year_growth=growth is not None and growth.basis == "next_year",
            industry=profile.industry,
        )
        result["valuation"] = {
            "status": valued.status,
            "fair_value": valued.intrinsic_value and round(valued.intrinsic_value, 2),
            "gap_pct": valued.gap_pct,
            "method": valued.method,
        }
    result["financials"] = _optional(lambda: research.financials(symbol), "financials", symbol)
    news = _optional(lambda: research.news(symbol), "news", symbol) or []
    result["news"] = [{"id": i, **item} for i, item in enumerate(news, start=1)]
    rules = _optional(lambda: ranking.your_rules(symbol, data, weights), "ranking", symbol)
    result["your_rules"] = rules
    result["allowed_strategies"] = ai.allowed_strategies(symbol, rules)
    return result


def providers() -> tuple[AnalysisData, Research]:
    return YahooAnalysisData(), YahooResearch()
