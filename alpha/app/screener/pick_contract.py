"""Choose the single short option contract shown on a weekly pick.

Preferred DTE window depends on the layer assigned to the pick (BR-019 / §4.1):
- Base layer (bands A/B, score ≥ 6): 45–60 DTE preferred
- Growth layer (bands C/D, score < 6): 30–45 DTE preferred

Delta 0.10 to 0.18, bid/ask spread at most 10% (BR-017), open interest at least 500 (BR-018).
Monthly expiries are 28 to 35 days apart, so when none falls in the preferred window the nearest
one from 28 to 65 days is used; the pick shows its actual days to expiry. Credit is the mid price.
When no contract passes the pick keeps its blank values and ``contract_note`` says why, followed by
the closest option and the limits it failed. That is information, not a pick: the limits are not
relaxed and nothing is estimated.

A call is only ever offered as a call credit spread (BR-111): a higher call is bought, as close to
$5 above the short strike as is quoted, and the credit is net of it. Without one the pick is blank.
A "spread only" put tag (the defensive-market Bull Put Spread) works the same way with a lower put.

Iron condors (both short legs in the delta range above, wings about $5 out) and debit spreads (buy
near delta 0.60, sell near 0.30) are returned in ``contract_spread`` with their legs and exit
levels. The single-contract fields stay empty for them, so code that only knows those fields shows
no contract instead of reading a debit spread as something to sell.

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
SPREAD_WIDTH = 5.0  # dollars between a sold option and the one bought to limit its loss
DEBIT_BUY_DELTA = (0.50, 0.60, 0.70)  # lowest, target, highest
DEBIT_SELL_DELTA = (0.20, 0.30, 0.40)
CREDIT_TARGET = 0.5  # credit trades: buy back at half the credit
CREDIT_STOP = 2.0  # credit trades: buy back at twice the credit
DEBIT_TARGETS = (0.5, 0.75)  # debit trades: share of the maximum profit
DEBIT_STOP = 0.5  # debit trades: share of the amount paid that is left at the stop

NO_SETUP_NOTE = "The trend and IV rank do not point to a specific trade, so none is suggested."
FIELDS = (
    "contract_expiry",
    "contract_strike",
    "contract_credit",
    "contract_delta",
    "contract_note",
    "contract_long_strike",
    "contract_spread",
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


def debit_side(strategy: str | None) -> str | None:
    """'call' for a bull call debit spread, 'put' for a bear put debit spread, else None."""
    match = re.search(r"\b(?:bull (call)|bear (put)) debit\b", (strategy or "").lower())
    return (match.group(1) or match.group(2)) if match else None


def spread_only(strategy: str | None) -> bool:
    """True when the tag allows no single sold option ("Bull Put Spread only")."""
    return "spread only" in (strategy or "").lower()


def is_condor(strategy: str | None) -> bool:
    """True when the tag leads with an iron condor ("Bear Call Spread / Iron Condor" does not)."""
    return (strategy or "").lower().startswith("iron condor")


def bs_delta(spot: float, strike: float, days: int, iv: float, side: str) -> float:
    years = days / 365
    d1 = (math.log(spot / strike) + (RISK_FREE_RATE + iv * iv / 2) * years) / (
        iv * math.sqrt(years)
    )
    call = (1 + math.erf(d1 / math.sqrt(2))) / 2
    return call if side == "call" else call - 1


def _blank(note: str) -> dict:
    return {**dict.fromkeys(FIELDS), "contract_note": note}


def _quoted(chain: pd.DataFrame, spot: float, days: int, side: str) -> list[tuple]:
    """``(strike, mid, spread %, open interest, delta)`` of every contract with a usable quote."""
    columns = ["strike", "bid", "ask", "openInterest", "impliedVolatility"]
    if chain is None or not set(columns) <= set(chain.columns):
        return []
    numbers = chain[columns].apply(pd.to_numeric, errors="coerce").dropna()
    found = []
    for strike, bid, ask, interest, iv in numbers.itertuples(index=False):
        if strike <= 0 or bid <= 0 or ask < bid or iv <= MIN_IV:
            continue
        mid = (bid + ask) / 2
        delta = bs_delta(spot, strike, days, iv, side)
        found.append(
            (float(strike), float(mid), float((ask - bid) / mid * 100), float(interest), delta)
        )
    return found


def _shortfalls(
    spread_pct: float, interest: float, delta: float, limits: tuple[float, float]
) -> list[tuple[float, str]]:
    """The limits a contract fails, as ``(how far off, words)``; empty when it passes all."""
    low, high = limits
    failed = []
    size = abs(delta)
    if not low <= size <= high:
        off = (low - size if size < low else size - high) / (high - low)
        failed.append((off, f"delta {size:.3f} (needs {low:.2f} to {high:.2f})"))
    if spread_pct > SPREAD_MAX_PCT:
        off = (spread_pct - SPREAD_MAX_PCT) / SPREAD_MAX_PCT
        failed.append((off, f"spread {spread_pct:.1f}% (limit {SPREAD_MAX_PCT:g}%)"))
    if interest < OPEN_INTEREST_MIN:
        off = (OPEN_INTEREST_MIN - interest) / OPEN_INTEREST_MIN
        failed.append((off, f"open interest {interest:,.0f} (needs {OPEN_INTEREST_MIN})"))
    return failed


def candidates(
    chain: pd.DataFrame,
    spot: float,
    expiry: str,
    days: int,
    side: str,
    limits: tuple[float, float] = (DELTA_MIN, DELTA_MAX),
) -> list[dict]:
    """Contracts of one expiry that pass the delta, spread and open-interest limits."""
    return [
        {
            "contract_expiry": expiry,
            "contract_strike": strike,
            "contract_credit": round(mid, 2),
            "contract_delta": round(float(delta), 4),
            "contract_note": None,
            "contract_long_strike": None,
            "contract_spread": None,
        }
        for strike, mid, spread_pct, interest, delta in _quoted(chain, spot, days, side)
        if not _shortfalls(spread_pct, interest, delta, limits)
    ]


def nearest(
    chain: pd.DataFrame,
    spot: float,
    days: int,
    side: str,
    limits: tuple[float, float] = (DELTA_MIN, DELTA_MAX),
) -> list[tuple[float, float, float, list[str]]]:
    """``(how far off, strike, mid, failed limits)``, closest first; a passing contract is 0.

    Only contracts whose delta is in reach of the range are listed, so a "near miss" is near.
    """
    low, high = limits
    found = []
    for strike, mid, spread_pct, interest, delta in _quoted(chain, spot, days, side):
        if not low / 2 <= abs(delta) <= high + (high - low):
            continue
        failed = _shortfalls(spread_pct, interest, delta, limits)
        found.append((sum(off for off, _ in failed), strike, mid, [words for _, words in failed]))
    return sorted(found, key=lambda c: (c[0], c[1]))


def near_miss(chains: list[tuple], spot: float, strategy: str | None) -> str | None:
    """Which option came closest and what it failed, for the reader to judge. Never a pick.

    ``chains`` holds ``(expiry, days, chain)`` for the expiries the rules allow. None when nothing
    is close, or the legs pass and the trade fails for another reason.
    """
    condor, debit = is_condor(strategy), debit_side(strategy)
    side = None if condor or debit else short_side(strategy)
    hedged = side == "call" or spread_only(strategy)
    best: tuple[float, str, list[str]] | None = None
    for expiry, days, chain in chains:
        if condor:
            wanted = [("sell", "put", None), ("sell", "call", None)]
        elif debit:
            wanted = [("buy", debit, DEBIT_BUY_DELTA), ("sell", debit, DEBIT_SELL_DELTA)]
        else:
            wanted = [("sell", side, None)]
        total, parts = 0.0, []
        for action, kind, band in wanted:
            table = chain.puts if kind == "put" else chain.calls
            limits = (band[0], band[2]) if band else (DELTA_MIN, DELTA_MAX)
            found = nearest(table, spot, days, kind, limits)
            if hedged and side:  # only offered with the protecting option bought (BR-111)
                found = [
                    c
                    for c in found
                    if add_long_leg(table, {"contract_strike": c[1], "contract_credit": c[2]}, side)
                ]
            if not found:
                break
            off, strike, _, failed = found[0]
            total += off
            if failed:
                parts.append(f"{action} {strike:g} {kind}, {' and '.join(failed)}")
        else:
            if parts and (best is None or total < best[0]):
                best = (total, expiry, parts)
    if best is None:
        return None
    when = date.fromisoformat(best[1])
    return f"Closest, for information only: {when:%b} {when.day}: {'; '.join(best[2])}."


def add_long_leg(chain: pd.DataFrame, short: dict, side: str = "call") -> dict | None:
    """``short`` turned into a spread by buying an option further out (a higher call or a lower put),
    or None when none is quoted."""
    strike = short["contract_strike"]
    step = SPREAD_WIDTH if side == "call" else -SPREAD_WIDTH
    numbers = chain[["strike", "bid", "ask"]].apply(pd.to_numeric, errors="coerce").dropna()
    further = numbers["strike"] > strike if side == "call" else numbers["strike"] < strike
    quoted = numbers[further & (numbers["ask"] >= numbers["bid"]) & (numbers["ask"] > 0)]
    if quoted.empty:
        return None
    wing = quoted.loc[(quoted["strike"] - strike - step).abs().idxmin()]
    credit = round(short["contract_credit"] - float(wing["bid"] + wing["ask"]) / 2, 2)
    if not 0 < credit < abs(float(wing["strike"]) - strike):
        return None
    return {**short, "contract_credit": credit, "contract_long_strike": float(wing["strike"])}


def _leg(action: str, side: str, strike: float, price: float, delta: float | None) -> dict:
    return {"action": action, "type": side, "strike": strike, "price": price, "delta": delta}


def debit_spreads(
    chain: pd.DataFrame, spot: float, expiry: str, days: int, side: str
) -> list[dict]:
    """The best debit spread of one expiry (as a one-item list), or nothing.

    Both legs must pass the liquidity limits. The sold strike is further out than the bought one.
    """
    low, target, high = DEBIT_BUY_DELTA
    bought = candidates(chain, spot, expiry, days, side, (low, high))
    s_low, s_target, s_high = DEBIT_SELL_DELTA
    sold = candidates(chain, spot, expiry, days, side, (s_low, s_high))
    pairs = []
    for buy in bought:
        for sell in sold:
            gap = sell["contract_strike"] - buy["contract_strike"]
            width = gap if side == "call" else -gap
            debit = round(buy["contract_credit"] - sell["contract_credit"], 2)
            if width <= 0 or not 0 < debit < width:
                continue
            miss = abs(abs(buy["contract_delta"]) - target)
            miss += abs(abs(sell["contract_delta"]) - s_target)
            pairs.append((miss, buy, sell, width, debit))
    if not pairs:
        return []
    miss, buy, sell, width, debit = min(pairs, key=lambda p: p[0])
    profit = round(width - debit, 2)
    legs = [
        _leg(action, side, c["contract_strike"], c["contract_credit"], c["contract_delta"])
        for action, c in (("Buy", buy), ("Sell", sell))
    ]
    return [
        {
            "miss": miss,
            "kind": "bull_call_debit" if side == "call" else "bear_put_debit",
            "expiry": expiry,
            "legs": legs,
            "net": debit,
            "max_profit": profit,
            "max_loss": debit,
            "targets": [round(debit + share * profit, 2) for share in DEBIT_TARGETS],
            "stop": round(debit * DEBIT_STOP, 2),
        }
    ]


def condors(
    puts: pd.DataFrame, calls: pd.DataFrame, spot: float, expiry: str, days: int
) -> list[dict]:
    """The best iron condor of one expiry (as a one-item list), or nothing.

    Both sold legs must pass the delta and liquidity limits; each wing only needs a quote, as for
    a call credit spread.
    """
    middle = (DELTA_MIN + DELTA_MAX) / 2
    legs: list[dict] = []
    credit = width = miss = 0.0
    for side, chain in (("put", puts), ("call", calls)):
        shorts = candidates(chain, spot, expiry, days, side)
        spreads = [(s, add_long_leg(chain, s, side)) for s in shorts]
        spreads = [(s, w) for s, w in spreads if w is not None]
        if not spreads:
            return []
        short, spread = min(spreads, key=lambda p: abs(abs(p[0]["contract_delta"]) - middle))
        strike, wing = short["contract_strike"], spread["contract_long_strike"]
        wing_price = round(short["contract_credit"] - spread["contract_credit"], 2)
        legs += [
            _leg("Sell", side, strike, short["contract_credit"], short["contract_delta"]),
            _leg("Buy", side, wing, wing_price, None),
        ]
        credit += spread["contract_credit"]
        width = max(width, abs(wing - strike))
        miss += abs(abs(short["contract_delta"]) - middle)
    credit = round(credit, 2)
    if not 0 < credit < width:
        return []
    return [
        {
            "miss": miss,
            "kind": "iron_condor",
            "expiry": expiry,
            "legs": legs,
            "net": credit,
            "max_profit": credit,
            "max_loss": round(width - credit, 2),
            "targets": [round(credit * CREDIT_TARGET, 2)],
            "stop": round(credit * CREDIT_STOP, 2),
        }
    ]


def choose(
    ticker: str,
    spot: float,
    strategy: str | None,
    layer: str = "base",
    today: date | None = None,
    earnings: date | None = None,
) -> dict:
    """The contract or spread closest to its target deltas, or blank fields with the reason.

    ``layer`` shifts the preferred DTE window: ``"base"`` uses 45–60 days (longer premium),
    ``"growth"`` uses 30–45 days (tighter, faster decay for higher-score names).
    ``earnings`` caps the expiry: it must fall at least ``EARNINGS_GAP_DAYS`` days before the report.
    """
    if strategy == "No Clear Setup":
        return _blank(NO_SETUP_NOTE)
    condor = is_condor(strategy)
    debit = debit_side(strategy)
    side = None if condor or debit else short_side(strategy)
    if not (condor or debit or side):
        return _blank("This strategy has no contract rules: it gives no clear trade to build.")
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
        found, chains = [], []
        for expiry, days in window:
            chain = source.option_chain(expiry)
            chains.append((expiry, days, chain))
            if condor:
                found += condors(chain.puts, chain.calls, spot, expiry, days)
                continue
            if debit:
                table = chain.puts if debit == "put" else chain.calls
                found += debit_spreads(table, spot, expiry, days, debit)
                continue
            table = chain.puts if side == "put" else chain.calls
            passing = candidates(table, spot, expiry, days, side)
            if side == "call" or spread_only(strategy):
                spreads = (add_long_leg(table, c, side) for c in passing)
                passing = [s for s in spreads if s is not None]
            found += passing
        closest = None if found else near_miss(chains, spot, strategy)
    except Exception as exc:  # noqa: BLE001 - yfinance is unofficial: leave the pick blank
        print(f"[INFO] no contract for {ticker}: {exc}")
        return _blank("The option chain could not be read.")
    if not found:
        if condor or debit:
            name = "iron condor" if condor else "debit spread"
            note = (
                f"No {name} met the delta limits, with a spread of {SPREAD_MAX_PCT:g}% or less and "
                f"open interest of {OPEN_INTEREST_MIN} or more on each main leg."
            )
        else:
            note = (
                f"No {side} with delta {DELTA_MIN:.2f} to {DELTA_MAX:.2f}, a spread of "
                f"{SPREAD_MAX_PCT:g}% or less and open interest of {OPEN_INTEREST_MIN} or more."
            )
        return _blank(f"{note} {closest}" if closest else note)
    days_by_expiry = dict(window)
    if condor or debit:
        preferred = [c for c in found if p_min <= days_by_expiry[c["expiry"]] <= p_max]
        best = min(preferred or found, key=lambda c: c["miss"])
        spread = {k: v for k, v in best.items() if k != "miss"}
        return {**dict.fromkeys(FIELDS), "contract_spread": spread}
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
