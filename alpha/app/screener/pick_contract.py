"""Choose the single short option contract shown on a weekly pick.

Preferred DTE window depends on the layer assigned to the pick (BR-019 / §4.1):
- Base layer (bands A/B, score ≥ 6): 45–60 DTE preferred
- Growth layer (bands C/D, score < 6): 30–45 DTE preferred

Delta 0.10 to 0.18, bid/ask spread at most 10% (BR-017), open interest at least 500 (BR-018).
Monthly expiries are 28 to 35 days apart, so when none falls in the preferred window the nearest
one from 28 to 65 days is used; the pick shows its actual days to expiry. Credit is the mid price.
When no contract passes the pick keeps its blank values and ``contract_note`` says why; nothing is
estimated.

A call is only ever offered as a call credit spread (BR-111): a higher call is bought, as close to
$5 above the short strike as is quoted, and the credit is net of it. Without one the pick is blank.

Yahoo publishes no delta, so it is computed with Black-Scholes from the contract's implied
volatility (dividends ignored).
"""

from __future__ import annotations

import math
import re
from datetime import date

import pandas as pd
import yfinance as yf

DTE_MIN, DTE_MAX = 28, 65  # allowed window
# Preferred windows by layer (BR-019 / §4.1)
_DTE_PREFERRED: dict[str, tuple[int, int]] = {
    "base": (45, 60),
    "growth": (30, 45),
}
# Fallback for unknown layer keys
DTE_PREFERRED_MIN, DTE_PREFERRED_MAX = 45, 60
EARNINGS_GAP_DAYS = 5  # the option must expire at least this many days before earnings
DELTA_MIN, DELTA_MAX = 0.10, 0.18
SPREAD_MAX_PCT = 10.0  # BR-017
OPEN_INTEREST_MIN = 500  # BR-018
RISK_FREE_RATE = 0.05
MIN_IV = 0.01  # Yahoo reports about 0 for a contract with no quote
SPREAD_WIDTH = 5.0  # dollars between the sold and the bought call

FIELDS = (
    "contract_expiry",
    "contract_strike",
    "contract_credit",
    "contract_delta",
    "contract_note",
    "contract_long_strike",
)


def short_side(strategy: str | None) -> str | None:
    """'put' or 'call' for a premium-selling tag, else None.

    Debit tags ("Bull Call Debit Spread") buy premium, so selling a contract for them would be the
    opposite trade.
    """
    text = (strategy or "").lower()
    if "debit" in text:
        return None
    if re.search(r"\bshort put\b|\bbull put\b", text):
        return "put"
    if re.search(r"\bbear call\b", text):
        return "call"
    return None


def bs_delta(spot: float, strike: float, days: int, iv: float, side: str) -> float:
    years = days / 365
    d1 = (math.log(spot / strike) + (RISK_FREE_RATE + iv * iv / 2) * years) / (
        iv * math.sqrt(years)
    )
    call = (1 + math.erf(d1 / math.sqrt(2))) / 2
    return call if side == "call" else call - 1


def _blank(note: str) -> dict:
    return {**dict.fromkeys(FIELDS), "contract_note": note}


def candidates(chain: pd.DataFrame, spot: float, expiry: str, days: int, side: str) -> list[dict]:
    """Contracts of one expiry that pass the delta, spread and open-interest limits."""
    found = []
    columns = ["strike", "bid", "ask", "openInterest", "impliedVolatility"]
    if chain is None or not set(columns) <= set(chain.columns):
        return found
    numbers = chain[columns].apply(pd.to_numeric, errors="coerce").dropna()
    for strike, bid, ask, interest, iv in numbers.itertuples(index=False):
        if strike <= 0 or bid <= 0 or ask < bid or iv <= MIN_IV:
            continue
        mid = (bid + ask) / 2
        if (ask - bid) / mid * 100 > SPREAD_MAX_PCT or interest < OPEN_INTEREST_MIN:
            continue
        delta = bs_delta(spot, strike, days, iv, side)
        if DELTA_MIN <= abs(delta) <= DELTA_MAX:
            found.append(
                {
                    "contract_expiry": expiry,
                    "contract_strike": float(strike),
                    "contract_credit": round(float(mid), 2),
                    "contract_delta": round(float(delta), 4),
                    "contract_note": None,
                    "contract_long_strike": None,
                }
            )
    return found


def add_long_leg(chain: pd.DataFrame, short: dict) -> dict | None:
    """``short`` turned into a spread by buying a higher call, or None when none is quoted."""
    strike = short["contract_strike"]
    numbers = chain[["strike", "bid", "ask"]].apply(pd.to_numeric, errors="coerce").dropna()
    quoted = numbers[(numbers["strike"] > strike) & (numbers["ask"] >= numbers["bid"])]
    quoted = quoted[quoted["ask"] > 0]
    if quoted.empty:
        return None
    wing = quoted.loc[(quoted["strike"] - strike - SPREAD_WIDTH).abs().idxmin()]
    credit = round(short["contract_credit"] - float(wing["bid"] + wing["ask"]) / 2, 2)
    if not 0 < credit < float(wing["strike"]) - strike:
        return None
    return {**short, "contract_credit": credit, "contract_long_strike": float(wing["strike"])}


IRON_CONDOR_NOTE = (
    "Alpha doesn't choose contracts for Iron Condors yet. "
    "It needs both a put spread and a call spread."
)


def choose(
    ticker: str,
    spot: float,
    strategy: str | None,
    layer: str = "base",
    today: date | None = None,
    earnings: date | None = None,
) -> dict:
    """The contract closest to the middle of the delta range, or blank fields with the reason.

    ``layer`` shifts the preferred DTE window: ``"base"`` uses 45–60 days (longer premium),
    ``"growth"`` uses 30–45 days (tighter, faster decay for higher-score names).
    ``earnings`` caps the expiry: it must fall at least ``EARNINGS_GAP_DAYS`` days before the report.
    """
    side = short_side(strategy)
    if side is None:
        if "iron condor" in (strategy or "").lower():
            return _blank(IRON_CONDOR_NOTE)
        return _blank("This strategy is not a single short put or call.")
    today = today or date.today()
    p_min, p_max = _DTE_PREFERRED.get(layer, (DTE_PREFERRED_MIN, DTE_PREFERRED_MAX))
    try:
        source = yf.Ticker(ticker)
        dated = [(e, (date.fromisoformat(e) - today).days) for e in source.options]
        window = [(e, d) for e, d in dated if DTE_MIN <= d <= DTE_MAX]
        if not window:
            return _blank(f"No expiry {DTE_MIN} to {DTE_MAX} days out.")
        if earnings is not None:
            latest = (earnings - today).days - EARNINGS_GAP_DAYS
            window = [(e, d) for e, d in window if d <= latest]
            if not window:
                return _blank(
                    f"Earnings are on {earnings:%b} {earnings.day}, {earnings.year}. No expiry "
                    f"{DTE_MIN} or more days out ends {EARNINGS_GAP_DAYS} days before them."
                )
        found = []
        for expiry, days in window:
            chain = source.option_chain(expiry)
            table = chain.puts if side == "put" else chain.calls
            passing = candidates(table, spot, expiry, days, side)
            if side == "call":
                spreads = (add_long_leg(table, c) for c in passing)
                passing = [s for s in spreads if s is not None]
            found += passing
    except Exception as exc:  # noqa: BLE001 - yfinance is unofficial: leave the pick blank
        print(f"[INFO] no contract for {ticker}: {exc}")
        return _blank("The option chain could not be read.")
    if not found:
        return _blank(
            f"No {side} with delta {DELTA_MIN:.2f} to {DELTA_MAX:.2f}, a spread of "
            f"{SPREAD_MAX_PCT:g}% or less and open interest of {OPEN_INTEREST_MIN} or more."
        )
    days_by_expiry = dict(window)
    preferred = [c for c in found if p_min <= days_by_expiry[c["contract_expiry"]] <= p_max]
    middle = (DELTA_MIN + DELTA_MAX) / 2
    return min(preferred or found, key=lambda c: abs(abs(c["contract_delta"]) - middle))


def select_contracts(weekly: pd.DataFrame, today: date | None = None) -> dict[str, dict]:
    """``{ticker: contract fields}`` for every row of the weekly watchlist.

    Layer is derived from Option Score when a "Layer" column is absent:
    score ≥ 6 → base (bands A/B), score < 6 → growth (bands C/D).
    """
    contracts = {}
    for row in weekly.to_dict(orient="records"):
        spot = pd.to_numeric(row.get("Price"), errors="coerce")
        if pd.isna(spot) or spot <= 0:
            continue
        ticker = str(row["Ticker"])
        if "Layer" in row and row["Layer"] in _DTE_PREFERRED:
            layer = str(row["Layer"])
        else:
            score = pd.to_numeric(row.get("Option Score"), errors="coerce")
            layer = "base" if pd.notna(score) and score >= 6 else "growth"
        report = pd.to_datetime(row.get("Next Earnings Date"), errors="coerce")
        earnings = report.date() if pd.notna(report) else None
        contracts[ticker] = choose(
            ticker, float(spot), row.get("Strategy Tag"), layer, today, earnings
        )
    return contracts
