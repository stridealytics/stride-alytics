"""The facts the AI is given about one pick. Fetched by the app, never recalled by the model.

Read-only: it reuses the analysis page's providers and pure calculations. Anything that cannot be
fetched is left out. No account size, holdings or user details are included.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Collection
from datetime import date, timedelta
from typing import Any, Protocol, TypeVar

from app.ai import ranking, trade
from app.ai import rules as ai
from app.domain import indicators as ind
from app.domain import valuation as val
from app.services.analysis_data import AnalysisData, YahooAnalysisData

log = logging.getLogger(__name__)

MAX_NEWS = 8
NEWS_SEARCHED = 40  # many of Yahoo's headlines for a ticker are about other companies
YEARS = 4
QUARTERS = 4
MAX_FILINGS = 6
FILING_DAYS = 120
FILING_TYPES = ("8-K", "8-K/A", "10-Q", "10-K", "6-K")
STATEMENT_ROWS = {
    "income_stmt": ("Total Revenue", "Gross Profit", "Operating Income", "Net Income"),
    "balance_sheet": ("Total Debt", "Cash And Cash Equivalents", "Stockholders Equity"),
    "cashflow": ("Operating Cash Flow", "Capital Expenditure", "Free Cash Flow"),
}
# The screener's own confidence and expected value are left out, so the opinion is its own.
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
    "week_of",
)
# What a daily pick says about today, under the names the model is given. Its daily score is left
# out for the same reason as the confidence.
TODAY_SIGNALS = {
    "price_change_pct": "price_change_pct",
    "implied_volatility_change": "iv_change",
    "listed": "day_status",
    "days_listed": "days_listed",
    "wait_reason": "wait_reason",
    "compared_to": "compared_to",
}
_SCORE_IN_RATIONALE = re.compile(r";?\s*option score \d+/\d+")
# Names headlines use that the company name does not give.
ALIASES = {
    "AMD": ("AMD",),
    "BAC": ("BofA",),
    "BRK-B": ("Berkshire",),
    "GOOG": ("Google",),
    "GOOGL": ("Google",),
    "META": ("Facebook", "Instagram"),
}
_LEGAL = re.compile(
    r"(,?\s+(Incorporated|Inc|Corporation|Corp|Company|Co|Limited|Ltd|PLC|plc|N\.V|S\.A|AG|SE|"
    r"Holdings?|Group|The)\b\.?|\.com\b|\s+&\s*$|\s+Class [A-C]\b.*$)"
)
# A first word too common to identify a company by itself.
_GENERIC = frozenset(
    "Advanced American Applied Bank Capital First General Global International National New "
    "Royal Southern The United US West".split()
)

T = TypeVar("T")


class Research(Protocol):
    def financials(self, symbol: str) -> dict[str, dict[str, float]]: ...

    def quarterly(self, symbol: str) -> dict[str, dict[str, float]]: ...

    def news(self, symbol: str) -> list[dict[str, str]]: ...

    def filings(self, symbol: str) -> list[dict[str, str]]: ...

    def quotes(self, symbol: str, expiry: str, legs: list[trade.Leg]) -> list[dict[str, Any]]: ...


def _statements(ticker: Any, prefix: str, periods: int) -> dict[str, dict[str, float]]:
    """``{row: {period end: value}}`` for the newest ``periods`` columns."""
    found: dict[str, dict[str, float]] = {}
    for statement, rows in STATEMENT_ROWS.items():
        frame = getattr(ticker, prefix + statement)
        if frame is None or frame.empty:
            continue
        for row in rows:
            if row not in frame.index:
                continue
            values = {
                str(column)[:10]: float(value)
                for column, value in list(frame.loc[row].items())[:periods]
                if value == value  # not NaN
            }
            if values:
                found[row] = values
    return found


class YahooResearch:
    def financials(self, symbol: str) -> dict[str, dict[str, float]]:
        """The last few fiscal years."""
        import yfinance as yf

        return _statements(yf.Ticker(symbol), "", YEARS)

    def quarterly(self, symbol: str) -> dict[str, dict[str, float]]:
        import yfinance as yf

        return _statements(yf.Ticker(symbol), "quarterly_", QUARTERS)

    def news(self, symbol: str) -> list[dict[str, str]]:
        import yfinance as yf

        entries = yf.Ticker(symbol).get_news(count=NEWS_SEARCHED) or []
        return [item for entry in entries if (item := _headline(entry))]

    def filings(self, symbol: str) -> list[dict[str, str]]:
        """Recent SEC filings, as Yahoo lists them: the type and its broad subject."""
        import yfinance as yf

        since = date.today() - timedelta(days=FILING_DAYS)
        return [
            {
                "date": entry["date"].isoformat(),
                "type": str(entry["type"]),
                "subject": str(entry.get("title") or "")[:200],
            }
            for entry in yf.Ticker(symbol).sec_filings or []
            if entry.get("type") in FILING_TYPES and entry.get("date") and entry["date"] >= since
        ][:MAX_FILINGS]

    def quotes(self, symbol: str, expiry: str, legs: list[trade.Leg]) -> list[dict[str, Any]]:
        """Bid, ask and open interest of each leg that can be found."""
        import yfinance as yf

        chain = yf.Ticker(symbol).option_chain(expiry)
        found = []
        for leg in legs:
            table = chain.puts if leg["type"] == "put" else chain.calls
            rows = table[(table["strike"] - leg["strike"]).abs() < 0.001]
            if len(rows) != 1:
                continue
            row = rows.iloc[0]
            found.append({**leg, **_quote(row.get("bid"), row.get("ask"), row.get("openInterest"))})
        return found


def _quote(bid: Any, ask: Any, open_interest: Any) -> dict[str, float]:
    """Yahoo quotes zero after the market closes, so such prices are left out."""
    values: dict[str, float] = {}
    if open_interest == open_interest and open_interest is not None:
        values["open_interest"] = float(open_interest)
    if bid is not None and ask is not None and bid > 0 and ask >= bid:
        values.update(
            bid=round(float(bid), 2),
            ask=round(float(ask), 2),
            spread_pct=round(200 * float(ask - bid) / float(ask + bid), 1),
        )
    return values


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


def company_terms(symbol: str, company_name: str | None) -> list[str]:
    """The words a headline about this company would use."""
    terms = list(ALIASES.get(symbol, ()))
    # A one-letter ticker is also an ordinary letter, so it counts only as "(F)".
    terms.append(symbol if len(symbol) > 1 else f"({symbol})")
    name = _LEGAL.sub("", company_name or "").strip(" ,.&")
    words = name.split()
    if words:
        terms.append(name if words[0] in _GENERIC else words[0])
    return terms


def relevant(
    items: list[dict[str, str]], symbol: str, company_name: str | None
) -> list[dict[str, str]]:
    """The headlines that name the company. Case matters: "Strategy" is not "strategy"."""
    patterns = [
        re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])")
        for term in company_terms(symbol, company_name)
    ]
    return [i for i in items if any(p.search(i["title"]) for p in patterns)][:MAX_NEWS]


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


def _pick_facts(pick: dict[str, Any]) -> dict[str, Any]:
    values = {k: pick.get(k) for k in PICK_FIELDS}
    if values["rationale"]:
        values["rationale"] = _SCORE_IN_RATIONALE.sub("", str(values["rationale"]))
    return values


def facts(
    pick: dict[str, Any],
    data: AnalysisData,
    research: Research,
    weights: dict[str, float] | None = None,
    flagged: Collection[str] = (),
) -> dict[str, Any]:
    """Everything about one pick: what the model is sent, plus ``your_rules``, which it is not."""
    symbol = pick["symbol"]
    result: dict[str, Any] = {"pick": _pick_facts(pick), "today": date.today().isoformat()}
    if pick.get("pick_date"):  # the daily list
        result["today_signals"] = {name: pick.get(key) for name, key in TODAY_SIGNALS.items()}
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
    price = technicals["price"] if technicals else None
    result["trade_numbers"] = _optional(
        lambda: trade.numbers(pick, price, result["events"], date.today()), "numbers", symbol
    )
    expiry = trade.expiry_of(pick)
    result["contract_quotes"] = None
    if expiry and trade.has_contract(pick):
        result["contract_quotes"] = _optional(
            lambda: research.quotes(symbol, expiry, trade.legs(pick)), "quotes", symbol
        )
    result["market"] = _optional(lambda: ranking.market_context(data, weights), "market", symbol)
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
    result["quarterly_financials"] = _optional(
        lambda: research.quarterly(symbol), "quarterly", symbol
    )
    result["sec_filings"] = _optional(lambda: research.filings(symbol), "filings", symbol)
    found = _optional(lambda: research.news(symbol), "news", symbol) or []
    news = relevant(found, symbol, pick.get("company_name"))
    result["news"] = [{"id": i, **item} for i, item in enumerate(news, start=1)]
    rules = _optional(
        lambda: ranking.your_rules(symbol, data, weights, news_flag=symbol in flagged),
        "ranking",
        symbol,
    )
    result["your_rules"] = rules
    # Why nothing but "Wait" is offered; the ranking itself is not shown to the model.
    result["paused_reasons"] = rules["paused_reasons"] if rules else []
    result["allowed_strategies"] = ai.allowed_strategies(symbol, rules)
    return result


def providers() -> tuple[AnalysisData, Research]:
    return YahooAnalysisData(), YahooResearch()
