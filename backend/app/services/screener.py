"""Screener service — filter options chains by user-supplied criteria.

Data comes from yfinance. When yfinance is unavailable the screener falls back
to a *synthetic* chain so the UI keeps working in dev; that data is random and
must never be mistaken for (or stored as) market data, so every result carries
a ``source`` of ``"live"`` or ``"synthetic"``.
"""

from __future__ import annotations

import math
import random
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import httpx
import yfinance as yf

from app.services.greeks import calculate_greeks
from app.utils.logger import get_logger
from app.utils.validators import normalize_symbol

log = get_logger(__name__)


# --- Tracked symbols for scheduler integration ---
TRACKED_SYMBOLS = ["SPY", "QQQ", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "TSLA", "NVDA", "AMD"]


@dataclass
class ScreenerFilters:
    symbol: str
    min_strike: float | None = None
    max_strike: float | None = None
    expiry_days_min: int = 0
    expiry_days_max: int = 60
    option_type: str | None = None  # 'call' | 'put' | None (=both)
    min_volume: int = 0
    min_open_interest: int = 0
    max_iv: float | None = None
    min_iv: float | None = None
    limit: int = 50


def _stable_seed(text: str) -> int:
    """Process-independent seed (``hash()`` of a str is randomized per run)."""
    return zlib.crc32(text.encode())


def _get_spot_from_yfinance(symbol: str) -> float | None:
    """Fetch the latest spot price via yfinance."""
    try:
        ticker = yf.Ticker(symbol)
        hist = ticker.history(period="1d")
        if not hist.empty:
            return float(hist["Close"].iloc[-1])
        # Fallback to fast_info
        info = ticker.fast_info
        if hasattr(info, "last_price"):
            return float(info.last_price)
        return None
    except Exception as exc:
        log.warning("screener.yfinance_spot_failed", symbol=symbol, error=str(exc))
        return None


def _chain_row_greeks(
    spot: float, strike: float, dte: int, iv: float, option_type: str
) -> dict[str, float]:
    """Black-Scholes Greeks (yfinance chains do not include them)."""
    try:
        g = calculate_greeks(
            spot=spot,
            strike=strike,
            time_to_expiry=max(dte, 0.5) / 365.0,
            volatility=iv,
            option_type=option_type,
        )
    except ValueError:
        return {"delta": 0.0, "gamma": 0.0, "theta": 0.0, "vega": 0.0}
    return {"delta": g.delta, "gamma": g.gamma, "theta": g.theta, "vega": g.vega}


def _num(value: Any, default: float = 0.0) -> float:
    """A finite float, or ``default`` for None / NaN / inf / non-numbers.

    yfinance returns NaN for missing quote fields (volume and open interest are often NaN after
    hours). ``int(nan)`` raises, and a NaN in a response is not valid JSON.
    """
    try:
        number = float(value)
    except TypeError, ValueError:
        return default
    return number if math.isfinite(number) else default


MAX_EXPIRIES = 8  # network calls per symbol: one per expiry
DEFAULT_CHAIN_DAYS = 90


def select_expirations(
    expirations: list[str], today: date, max_dte: int, limit: int = MAX_EXPIRIES
) -> list[str]:
    """Up to ``limit`` expirations from today to ``max_dte`` days out, spread across the window.

    Taking only the nearest few is not enough: a heavily traded name lists Monday/Wednesday/Friday
    weeklies, so its nearest eight can all fall within five weeks and never reach the monthlies.
    When there are more than ``limit`` in the window, they are picked evenly, always keeping the
    nearest and the furthest. If none fall inside the window, the nearest three are used so the
    chain is never empty.
    """
    dated = sorted((date.fromisoformat(e), e) for e in expirations)
    inside = [e for d, e in dated if 0 <= (d - today).days <= max_dte]
    if not inside:
        return [e for d, e in dated if d >= today][:3]
    if len(inside) <= limit:
        return inside
    last = len(inside) - 1
    return [inside[round(i * last / (limit - 1))] for i in range(limit)]


def _load_chain_from_yfinance(
    symbol: str, spot: float, max_dte: int = DEFAULT_CHAIN_DAYS, include: str | None = None
) -> list[dict[str, Any]] | None:
    """Fetch the option chain from yfinance.

    Returns ``None`` if nothing usable could be fetched (callers decide
    whether to fall back). ``spot`` is used to compute the Greeks. ``include`` is an expiry to
    load even when the spread-out selection would leave it out.
    """
    try:
        ticker = yf.Ticker(symbol)
        options: list[dict[str, Any]] = []
        try:
            expirations = ticker.options
        except Exception:
            expirations = None

        if not expirations:
            log.warning("screener.no_expirations", symbol=symbol)
            return None

        today = date.today()
        selected = select_expirations(list(expirations), today, max_dte)
        if include and include in expirations and include not in selected:
            selected.append(include)
        for expiry_str in selected:
            try:
                opt_chain = ticker.option_chain(expiry_str)
                dte = (date.fromisoformat(expiry_str) - today).days

                for opt_type, chain_data in [("call", opt_chain.calls), ("put", opt_chain.puts)]:
                    for _, row in chain_data.iterrows():
                        strike = _num(row.get("strike"))
                        iv = _num(row.get("impliedVolatility"))
                        if strike <= 0 or iv <= 0:
                            # No usable implied volatility (common after hours): skip the
                            # contract rather than invent one, so Greeks are never fabricated.
                            continue
                        greeks = _chain_row_greeks(spot, strike, dte, iv, opt_type)
                        options.append(
                            {
                                "symbol": symbol,
                                "strike": strike,
                                "expiry": expiry_str,
                                "option_type": opt_type,
                                "bid": _num(row.get("bid")),
                                "ask": _num(row.get("ask")),
                                "last_price": _num(row.get("lastPrice")),
                                "implied_vol": round(iv, 4),
                                **greeks,
                                "open_interest": int(_num(row.get("openInterest"))),
                                "volume": int(_num(row.get("volume"))),
                            }
                        )
            except Exception as exc:
                log.warning(
                    "screener.option_chain_failed", symbol=symbol, expiry=expiry_str, error=str(exc)
                )
                continue

        return options or None

    except Exception as exc:
        log.warning("screener.yfinance_failed", symbol=symbol, error=str(exc))
        return None


def _load_chain_synthetic(symbol: str, spot: float) -> list[dict[str, Any]]:
    """Synthetic option chain — random placeholder data, NOT market data."""
    rng = random.Random(_stable_seed(symbol))
    chain: list[dict[str, Any]] = []
    base_date = date.today()
    for d in (7, 14, 30, 60):
        expiry = base_date + timedelta(days=d)
        for strike in (spot * m for m in (0.9, 0.95, 1.0, 1.05, 1.1)):
            for opt_type in ("call", "put"):
                iv = round(rng.uniform(0.15, 0.65), 4)
                t = d / 365.0
                greeks = calculate_greeks(
                    spot=spot,
                    strike=strike,
                    time_to_expiry=t,
                    volatility=iv,
                    option_type=opt_type,
                )
                mid = greeks.price_call if opt_type == "call" else greeks.price_put
                chain.append(
                    {
                        "symbol": symbol,
                        "strike": round(strike, 2),
                        "expiry": expiry.isoformat(),
                        "option_type": opt_type,
                        "bid": round(mid * 0.99, 4),
                        "ask": round(mid * 1.01, 4),
                        "last_price": round(mid, 4),
                        "implied_vol": iv,
                        "delta": greeks.delta,
                        "gamma": greeks.gamma,
                        "theta": greeks.theta,
                        "vega": greeks.vega,
                        "open_interest": rng.randint(10, 5000),
                        "volume": rng.randint(0, 20_000),
                    }
                )
    return chain


def _get_fallback_spot(symbol: str) -> float:
    """Placeholder spot prices when yfinance is unavailable (NOT live prices)."""
    table = {
        "AAPL": 195.0,
        "MSFT": 415.0,
        "TSLA": 245.0,
        "SPY": 555.0,
        "QQQ": 480.0,
        "AMZN": 185.0,
        "GOOGL": 175.0,
        "META": 510.0,
        "NVDA": 130.0,
        "AMD": 160.0,
    }
    if symbol in table:
        return table[symbol]
    return round(50 + (_stable_seed(symbol) % 400), 2)


async def fetch_and_cache_supabase(symbol: str, supabase_url: str, supabase_key: str) -> bool:
    """Fetch the live option chain via yfinance and upsert into Supabase ``options``.

    Called by the scheduler (fetch_market_data.py). Returns True on success.
    Synthetic data is never cached: if live data is unavailable this returns
    False without writing anything.
    """
    spot = _get_spot_from_yfinance(symbol)
    if spot is None or spot <= 0:
        log.warning("screener.cache_skipped_no_live_spot", symbol=symbol)
        return False

    chain = _load_chain_from_yfinance(symbol, spot)
    if not chain:
        log.warning("screener.cache_skipped_no_live_chain", symbol=symbol)
        return False

    headers = {
        "apikey": supabase_key,
        "Authorization": f"Bearer {supabase_key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates",
    }

    # Upsert in batches of 100 to avoid payload size limits
    batch_size = 100
    for i in range(0, len(chain), batch_size):
        batch = chain[i : i + batch_size]
        for row in batch:
            row["updated_at"] = date.today().isoformat()
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{supabase_url}/rest/v1/options",
                    headers=headers,
                    json=batch,
                )
                if resp.status_code >= 400:
                    log.warning(
                        "screener.supabase_upsert_failed",
                        symbol=symbol,
                        status=resp.status_code,
                        body=resp.text[:200],
                    )
        except Exception as exc:
            log.error("screener.supabase_upsert_error", symbol=symbol, error=str(exc))
            return False

    log.info("screener.cached_to_supabase", symbol=symbol, count=len(chain))
    return True


def _get_spot(symbol: str) -> tuple[float, bool]:
    """Return ``(spot, is_live)``; falls back to a static placeholder table."""
    symbol = normalize_symbol(symbol)
    spot = _get_spot_from_yfinance(symbol)
    if spot and spot > 0:
        log.info("screener.spot_from_yfinance", symbol=symbol, spot=spot)
        return spot, True
    log.warning("screener.spot_fallback", symbol=symbol)
    return _get_fallback_spot(symbol), False


def _load_chain(
    symbol: str, spot: float, max_dte: int = DEFAULT_CHAIN_DAYS, include: str | None = None
) -> tuple[list[dict[str, Any]], bool]:
    """Return ``(chain, is_live)``; falls back to a synthetic chain."""
    symbol = normalize_symbol(symbol)
    chain = (
        _load_chain_from_yfinance(symbol, spot, include=include)
        if include
        else _load_chain_from_yfinance(symbol, spot)
    )
    if chain:
        log.info("screener.using_yfinance", symbol=symbol, contracts=len(chain))
        return chain, True
    log.warning("screener.using_synthetic_chain", symbol=symbol)
    return _load_chain_synthetic(symbol, spot), False


ChainProvider = Callable[..., tuple[float, list[dict[str, Any]], str]]


# One page asks for the same chain several times, and each fetch is about ten Yahoo requests.
CHAIN_CACHE_SECONDS = 300
CHAIN_CACHE_SYMBOLS = 50
_chain_cache: dict[str, tuple[float, float, list[dict[str, Any]]]] = {}  # fetched, spot, rows


def clear_chain_cache() -> None:
    _chain_cache.clear()


def load_chain(symbol: str, expiry: str | None = None) -> tuple[float, list[dict[str, Any]], str]:
    """(spot, chain rows, source). ``source`` is ``live`` only when both came from yfinance.

    Live results are reused for a few minutes; synthetic ones are not kept, so the next request
    tries Yahoo again.
    """
    sym = normalize_symbol(symbol)
    cached = _chain_cache.get(sym)
    if cached and time.monotonic() - cached[0] < CHAIN_CACHE_SECONDS:
        _, spot, chain = cached
        if expiry is None or any(row["expiry"] == expiry for row in chain):
            return spot, chain, "live"

    spot, spot_live = _get_spot(sym)
    chain, chain_live = _load_chain(sym, spot, include=expiry)
    if not (spot_live and chain_live):
        return spot, chain, "synthetic"
    if sym not in _chain_cache and len(_chain_cache) >= CHAIN_CACHE_SYMBOLS:
        _chain_cache.clear()
    _chain_cache[sym] = (time.monotonic(), spot, chain)
    return spot, chain, "live"


def get_chain_provider() -> ChainProvider:
    """FastAPI dependency; tests override it with a fake."""
    return load_chain


def run_screener(filters: ScreenerFilters) -> dict[str, Any]:
    """Execute the screener and return a structured response payload.

    ``source`` is ``"live"`` only when both the spot price and the chain came
    from yfinance; otherwise ``"synthetic"``.
    """
    symbol = normalize_symbol(filters.symbol)
    spot, spot_live = _get_spot(symbol)
    chain, chain_live = _load_chain(symbol, spot, max(filters.expiry_days_max, 1))
    source = "live" if (spot_live and chain_live) else "synthetic"

    today = date.today()
    results: list[dict[str, Any]] = []
    for row in chain:
        expiry = date.fromisoformat(row["expiry"])
        dte = (expiry - today).days
        if not (filters.expiry_days_min <= dte <= filters.expiry_days_max):
            continue
        if filters.option_type and row["option_type"] != filters.option_type:
            continue
        if filters.min_strike is not None and row["strike"] < filters.min_strike:
            continue
        if filters.max_strike is not None and row["strike"] > filters.max_strike:
            continue
        if row["volume"] < filters.min_volume:
            continue
        if row["open_interest"] < filters.min_open_interest:
            continue
        if filters.min_iv is not None and row["implied_vol"] < filters.min_iv:
            continue
        if filters.max_iv is not None and row["implied_vol"] > filters.max_iv:
            continue
        results.append(row)

    results.sort(key=lambda r: (-r["volume"], r["strike"]))
    truncated = results[: filters.limit]

    log.info(
        "screener.run",
        symbol=symbol,
        spot=spot,
        source=source,
        matched=len(results),
        returned=len(truncated),
    )

    return {
        "symbol": symbol,
        "spot": spot,
        "count": len(truncated),
        "results": truncated,
        "source": source,
    }
