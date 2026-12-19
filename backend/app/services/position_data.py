"""Live prices and Greeks for open positions (yfinance), with a short cache.

Best-effort: whatever cannot be fetched stays ``None`` and ``available`` is False, so the alert
rules skip the price-based checks instead of guessing. Blocking (network): callers use a thread.
Injected as a dependency so tests can substitute a fake.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import date

from app.domain.alerts import CONTRACT_MULTIPLIER, MarketInput
from app.services.greeks import calculate_greeks
from app.utils.logger import get_logger

log = get_logger(__name__)

CACHE_TTL_SECONDS = 60
# Failures are remembered briefly so a flapping/blocked yfinance is not hammered by every refetch
# (the alerts page polls), but recovers quickly.
NEGATIVE_TTL_SECONDS = 30
CACHE_MAX_ENTRIES = 256
PositionDataProvider = Callable[..., MarketInput]
PositionCacheKey = tuple[str, str, float | None, date | None, float | None]

_lock = threading.Lock()
_cache: dict[PositionCacheKey, tuple[float, MarketInput]] = {}


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def _spot(ticker: object) -> float | None:
    try:
        price = ticker.fast_info["last_price"]  # type: ignore[attr-defined]
        if price and price > 0:
            return float(price)
    except Exception:  # noqa: BLE001
        pass
    try:
        hist = ticker.history(period="1d")  # type: ignore[attr-defined]
        if not hist.empty:
            return float(hist["Close"].iloc[-1])
    except Exception:  # noqa: BLE001
        pass
    return None


def _option_quote(
    ticker: object, expiry: date, strike: float, trade_type: str
) -> tuple[float | None, float | None]:
    """(mark, implied vol) for one contract, or (None, None)."""
    try:
        chain = ticker.option_chain(expiry.isoformat())  # type: ignore[attr-defined]
        frame = chain.calls if trade_type == "call" else chain.puts
        row = frame[(frame["strike"] - strike).abs() < 1e-6]
        if row.empty:
            return None, None
        bid, ask = float(row.iloc[0]["bid"]), float(row.iloc[0]["ask"])
        last = float(row.iloc[0]["lastPrice"])
        iv = float(row.iloc[0]["impliedVolatility"])
        mark = (bid + ask) / 2 if bid > 0 and ask > 0 else (last if last > 0 else None)
        return mark, (iv if iv == iv and iv > 0 else None)
    except Exception as exc:  # noqa: BLE001
        log.warning("position_data.chain_failed", error=str(exc))
        return None, None


def fetch_position_market(
    symbol: str,
    *,
    trade_type: str,
    strike: float | None = None,
    expiry: date | None = None,
    long_strike: float | None = None,
) -> MarketInput:
    """With ``long_strike`` the mark and theta are net of the bought leg; delta is the short leg's."""
    if long_strike is not None:
        short = fetch_position_market(symbol, trade_type=trade_type, strike=strike, expiry=expiry)
        long = fetch_position_market(
            symbol, trade_type=trade_type, strike=long_strike, expiry=expiry
        )
        return _net(short, long)
    key = (symbol, trade_type, strike, expiry, long_strike)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit:
            ttl = CACHE_TTL_SECONDS if hit[1].available else NEGATIVE_TTL_SECONDS
            if now - hit[0] < ttl:
                return hit[1]

    result = MarketInput(available=False)
    try:
        import yfinance as yf

        ticker = yf.Ticker(symbol)
        spot = _spot(ticker)
        if trade_type == "stock":
            result = MarketInput(available=spot is not None, spot=spot, mark=spot)
        elif strike and expiry:
            mark, iv = _option_quote(ticker, expiry, strike, trade_type)
            delta = theta = None
            if spot and iv:
                try:
                    days = max((expiry - date.today()).days, 0.5)
                    g = calculate_greeks(
                        spot=spot,
                        strike=strike,
                        time_to_expiry=days / 365.0,
                        volatility=iv,
                        option_type=trade_type,
                    )
                    delta, theta = g.delta, round(g.theta * CONTRACT_MULTIPLIER, 2)
                except ValueError:
                    pass
            result = MarketInput(
                available=spot is not None or mark is not None,
                spot=spot,
                mark=mark,
                delta=delta,
                theta=theta,
                iv=iv,
            )
    except Exception as exc:  # noqa: BLE001
        log.warning("position_data.failed", symbol=symbol, error=str(exc))

    with _lock:
        if len(_cache) >= CACHE_MAX_ENTRIES:  # bounded: drop the oldest entries first
            for stale in sorted(_cache, key=lambda k: _cache[k][0])[: CACHE_MAX_ENTRIES // 4]:
                del _cache[stale]
        _cache[key] = (now, result)
    return result


def _net(short: MarketInput, long: MarketInput) -> MarketInput:
    """A spread's market. Without both marks there is no spread price (never just one leg's)."""
    mark = None
    if short.mark is not None and long.mark is not None:
        mark = max(short.mark - long.mark, 0.0)
    theta = None
    if short.theta is not None and long.theta is not None:
        theta = round(short.theta - long.theta, 2)
    return replace(short, mark=mark, theta=theta, long_delta=long.delta)


def get_position_data_provider() -> PositionDataProvider:
    """FastAPI dependency; tests override it with a fake."""
    return fetch_position_market
