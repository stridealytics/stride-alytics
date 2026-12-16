"""Price history, company profile and event dates for ticker analysis (yfinance, cached).

Best-effort: anything that cannot be fetched is ``None``. No fallback or synthetic values are ever
returned. Blocking (network); callers use threads. Injected so tests can substitute a fake.
"""

from __future__ import annotations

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
    )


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


def get_analysis_data_provider() -> AnalysisData:
    """FastAPI dependency; tests override it with a fake."""
    return YahooAnalysisData()
