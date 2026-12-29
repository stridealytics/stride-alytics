"""Price history, company profile and event dates for ticker analysis (yfinance, cached).

Best-effort: anything that cannot be fetched is ``None``. No fallback or synthetic values are ever
returned. Blocking (network); callers use threads. Injected so tests can substitute a fake.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Protocol, TypeVar, cast

from app.utils.logger import get_logger

log = get_logger(__name__)

HISTORY_TTL_SECONDS = 15 * 60
COMPANY_TTL_SECONDS = 24 * 3600
MAX_CACHE_ENTRIES = 500
MARKET_CLOSE_HOUR = 16  # exchange local time
IV_TARGET_DTE = 30
IV_MIN_DTE = 7  # nearer expiries give erratic implied volatility
IV_MIN, IV_MAX = 0.05, 5.0
AAA_YIELD_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
AAA_YIELD_SERIES = "DAAA"

T = TypeVar("T")


@dataclass
class Bars:
    """Daily bars, oldest first."""

    highs: list[float]
    lows: list[float]
    closes: list[float]
    last_date: date
    # True while the last bar's trading day is still open.
    partial_last: bool = False


@dataclass
class Profile:
    quote_type: str | None = None
    name: str | None = None
    sector: str | None = None
    market_cap: float | None = None
    revenue_growth: float | None = None  # 0.05 = 5%
    profit_margin: float | None = None  # 0.20 = 20%
    debt_to_equity: float | None = None  # percent: 150 = 1.5 times
    eps_ttm: float | None = None
    book_value: float | None = None  # per share
    revenue: float | None = None  # trailing 12 months
    industry: str | None = None
    target_price: float | None = None  # analysts' mean
    analyst_count: int | None = None


@dataclass
class AtmIv:
    """At-the-money implied volatility (0.30 = 30%) of the expiry nearest the target."""

    implied_vol: float
    dte: int


@dataclass
class EventDates:
    next_earnings: date | None = None
    ex_dividend: date | None = None


class AnalysisData(Protocol):
    def history(self, symbol: str) -> Bars | None: ...

    def profile(self, symbol: str) -> Profile | None: ...

    def dates(self, symbol: str) -> EventDates | None: ...

    def atm_iv(self, symbol: str, price: float) -> AtmIv | None: ...

    def growth(self, symbol: str) -> Growth | None: ...

    def sector_pe(self, etf: str) -> float | None: ...

    def aaa_yield(self) -> float | None: ...


_lock = threading.Lock()
_cache: dict[tuple[str, str], tuple[float, Any]] = {}


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def _cached(kind: str, symbol: str, ttl: float, fetch: Callable[[str], T | None]) -> T | None:
    key, now = (kind, symbol), time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return cast("T", hit[1])
    try:
        value = fetch(symbol)
    except Exception as exc:  # noqa: BLE001 - yfinance raises many types
        log.warning("analysis_data.failed", kind=kind, symbol=symbol, error=str(exc))
        return None
    if value is not None:  # failures are not cached
        with _lock:
            if len(_cache) >= MAX_CACHE_ENTRIES:
                _cache.clear()
            _cache[key] = (now, value)
    return value


def _fetch_history(symbol: str) -> Bars | None:
    import yfinance as yf

    frame = yf.Ticker(symbol).history(period="2y")
    frame = frame.dropna(subset=["High", "Low", "Close"]) if not frame.empty else frame
    if len(frame) < 2:
        return None
    last = frame.index[-1]
    now = datetime.now(last.tzinfo)
    return Bars(
        highs=[float(v) for v in frame["High"]],
        lows=[float(v) for v in frame["Low"]],
        closes=[float(v) for v in frame["Close"]],
        last_date=last.date(),
        partial_last=last.date() == now.date() and now.hour < MARKET_CLOSE_HOUR,
    )


def _as_number(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and math.isfinite(value) else None


def _fetch_profile(symbol: str) -> Profile | None:
    import yfinance as yf

    info = yf.Ticker(symbol).info or {}
    if not info.get("quoteType"):
        return None
    cap = info.get("marketCap")
    return Profile(
        quote_type=info.get("quoteType"),
        name=info.get("longName") or info.get("shortName"),
        sector=info.get("sector"),
        market_cap=float(cap) if cap else None,
        revenue_growth=_as_number(info.get("revenueGrowth")),
        profit_margin=_as_number(info.get("profitMargins")),
        debt_to_equity=_as_number(info.get("debtToEquity")),
        eps_ttm=_as_number(info.get("trailingEps")),
        book_value=_as_number(info.get("bookValue")),
        revenue=_as_number(info.get("totalRevenue")),
        industry=info.get("industry"),
        target_price=_as_number(info.get("targetMeanPrice")),
        analyst_count=info.get("numberOfAnalystOpinions"),
    )


@dataclass
class Growth:
    """Expected yearly EPS growth as a whole number (12.5 = 12.5%)."""

    rate: float
    basis: str  # "long_term" or "next_year"


def _fetch_growth(symbol: str) -> Growth | None:
    """The analysts' long-term estimate; Yahoo rarely has it, so else the one for next year."""
    import yfinance as yf

    table = yf.Ticker(symbol).growth_estimates
    if table is None or table.empty or "stockTrend" not in table:
        return None
    for period, basis in (("LTG", "long_term"), ("+1y", "next_year")):
        value = _as_number(table["stockTrend"].get(period))
        if value is not None:
            return Growth(round(value * 100, 2), basis)
    return None


def _fetch_sector_pe(etf: str) -> float | None:
    """The trailing P/E of the sector's ETF, standing in for the average of its stocks."""
    import yfinance as yf

    value = _as_number((yf.Ticker(etf).info or {}).get("trailingPE"))
    return value if value and value > 0 else None


def _fetch_aaa_yield(series: str) -> float | None:
    """The latest US AAA corporate bond yield from FRED (free, no key)."""
    import httpx

    response = httpx.get(AAA_YIELD_URL, params={"id": series}, timeout=8.0)
    response.raise_for_status()
    for line in reversed(response.text.strip().splitlines()):
        value = line.rsplit(",", 1)[-1]
        try:
            return float(value)
        except ValueError:  # a holiday row has "."
            continue
    return None


def _as_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    return value if isinstance(value, date) else None


def _next_date(raw: object, today: date) -> date | None:
    """The earliest date from today on; a past date is not an upcoming event."""
    items = raw if isinstance(raw, (list, tuple)) else [raw]
    future = sorted(d for d in (_as_date(i) for i in items) if d is not None and d >= today)
    return future[0] if future else None


def _fetch_dates(symbol: str) -> EventDates | None:
    import yfinance as yf

    calendar = yf.Ticker(symbol).calendar
    if calendar is None:
        return None
    today = date.today()
    return EventDates(
        next_earnings=_next_date(calendar.get("Earnings Date"), today),
        ex_dividend=_next_date(calendar.get("Ex-Dividend Date"), today),
    )


def _usable_iv(rows: Any, price: float) -> float | None:
    """IV of the strike nearest ``price``, only if that contract has a two-sided quote.

    Without a bid and ask Yahoo's implied volatility is a placeholder, common after hours.
    """
    if rows.empty:
        return None
    row = rows.loc[(rows["strike"] - price).abs().idxmin()]
    iv, bid, ask = float(row["impliedVolatility"]), float(row["bid"]), float(row["ask"])
    if not (bid > 0 and ask >= bid and IV_MIN <= iv <= IV_MAX):
        return None
    return iv


def _fetch_atm_iv(symbol: str, price: float) -> AtmIv | None:
    import yfinance as yf

    ticker = yf.Ticker(symbol)
    today = date.today()
    expiries = [(date.fromisoformat(e) - today).days for e in ticker.options]
    usable = [dte for dte in expiries if dte >= IV_MIN_DTE]
    if not usable:
        return None
    dte = min(usable, key=lambda d: abs(d - IV_TARGET_DTE))
    chain = ticker.option_chain((today + timedelta(days=dte)).isoformat())
    values = [v for v in (_usable_iv(f, price) for f in (chain.calls, chain.puts)) if v]
    return AtmIv(sum(values) / len(values), dte) if values else None


class YahooAnalysisData:
    def history(self, symbol: str) -> Bars | None:
        return _cached("history", symbol, HISTORY_TTL_SECONDS, _fetch_history)

    def profile(self, symbol: str) -> Profile | None:
        return _cached("profile", symbol, COMPANY_TTL_SECONDS, _fetch_profile)

    def dates(self, symbol: str) -> EventDates | None:
        return _cached("dates", symbol, COMPANY_TTL_SECONDS, _fetch_dates)

    def atm_iv(self, symbol: str, price: float) -> AtmIv | None:
        return _cached("iv", symbol, HISTORY_TTL_SECONDS, lambda s: _fetch_atm_iv(s, price))

    def growth(self, symbol: str) -> Growth | None:
        return _cached("growth", symbol, COMPANY_TTL_SECONDS, _fetch_growth)

    def sector_pe(self, etf: str) -> float | None:
        return _cached("sector_pe", etf, COMPANY_TTL_SECONDS, _fetch_sector_pe)

    def aaa_yield(self) -> float | None:
        return _cached("aaa", AAA_YIELD_SERIES, COMPANY_TTL_SECONDS, _fetch_aaa_yield)


def get_analysis_data_provider() -> AnalysisData:
    """FastAPI dependency; tests override it with a fake."""
    return YahooAnalysisData()
