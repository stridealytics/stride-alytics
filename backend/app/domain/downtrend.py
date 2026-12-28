"""Downtrend mode (docs: BR-110–117). Pure functions.

SPY against its 200-day average gives one of three market modes:

* ``normal``    — the usual rules apply.
* ``caution``   — SPY closed below the average but the downtrend is not confirmed, or it has
  recovered for fewer than three closes. Nothing new may be opened.
* ``downtrend`` — confirmed. Only a call credit spread that meets every entry rule may be opened.

While the block is on (any mode but ``normal``), naked calls, leveraged inverse ETFs and new
bullish trades are refused. These bans have no override: they apply even when gate enforcement is
switched off in Settings. An unknown market keeps the bans too (fail-safe).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

NORMAL, CAUTION, DOWNTREND = "normal", "caution", "downtrend"

MA_DAYS = 200
CONFIRM_DAYS = 3  # consecutive closes to enter or leave the downtrend
CONFIRM_MARGIN = 0.01  # a confirming close is at least this far below the average

ALLOWED_UNDERLYINGS = ("SPY", "QQQ", "IWM")
DTE_MIN, DTE_MAX = 30, 45
DELTA_MIN, DELTA_MAX = 0.15, 0.20
SIZE_FACTOR = 0.5  # of the Base layer's per-trade risk
TOTAL_BEARISH_CAP = 0.05  # of equity, all open call credit spreads together
EXIT_DTE = 21

# Not exhaustive; in a downtrend only ALLOWED_UNDERLYINGS pass anyway.
LEVERAGED_INVERSE = frozenset(
    "SQQQ SPXU SPXS SDS QID SDOW DXD SOXS TZA SRTY TWM FAZ SKF LABD TECS FNGD WEBS DRV "
    "YANG EDZ SARK TSLQ NVDQ".split()
)
_BULLISH_STRATEGIES = ("pmcc", "poor man", "put credit", "bull put", "short put", "cash-secured")

ONLY_SPREADS = (
    f"only call credit spreads on {', '.join(ALLOWED_UNDERLYINGS)} may be opened in a downtrend"
)


@dataclass(frozen=True)
class Candidate:
    """A new entry, as far as the downtrend rules care."""

    symbol: str
    trade_type: str  # call | put | stock
    direction: str = "short"
    strike: float | None = None
    long_strike: float | None = None  # the bought leg of a spread
    expiry: date | None = None
    credit: float | None = None  # net credit per share
    strategy: str | None = None
    delta: float | None = None  # of the short leg
    layer: str | None = None


def market_mode(closes: list[float] | None) -> str | None:
    """Replay the closes through the confirm / recover rules. None with under 200 closes."""
    if not closes or len(closes) < MA_DAYS:
        return None
    total = sum(closes[: MA_DAYS - 1])
    episode = confirmed = False
    below = above = 0
    average = 0.0
    for i in range(MA_DAYS - 1, len(closes)):
        total += closes[i]
        average = total / MA_DAYS
        total -= closes[i - MA_DAYS + 1]
        close = closes[i]
        below = below + 1 if close < average * (1 - CONFIRM_MARGIN) else 0
        above = above + 1 if close > average else 0
        episode = episode or close < average
        confirmed = confirmed or below >= CONFIRM_DAYS
        if above >= CONFIRM_DAYS:
            episode = confirmed = False
    if not episode:
        return NORMAL
    return DOWNTREND if confirmed and closes[-1] <= average else CAUTION


def is_call_credit_spread(c: Candidate) -> bool:
    return (
        c.trade_type == "call"
        and c.direction == "short"
        and c.strike is not None
        and c.long_strike is not None
        and c.long_strike > c.strike
    )


def _is_bullish(c: Candidate) -> bool:
    name = (c.strategy or "").lower()
    if any(word in name for word in _BULLISH_STRATEGIES):
        return True
    if c.trade_type == "put":
        return c.direction == "short"
    return c.direction == "long"  # long call (incl. a PMCC's LEAPS) or long stock


def banned(c: Candidate) -> list[tuple[str, str]]:
    """``(rule_id, message)`` for the three things never allowed while the block is on."""
    out = []
    if c.symbol.upper() in LEVERAGED_INVERSE:
        out.append(("BR-112", f"{c.symbol.upper()} is a leveraged inverse ETF."))
    if c.trade_type == "call" and c.direction == "short" and not is_call_credit_spread(c):
        out.append(("BR-111", "A call sold without a higher bought call is a naked call."))
    if _is_bullish(c):
        out.append(("BR-113", "New bullish trades are not allowed while the market block is on."))
    return out


def _spread_reasons(c: Candidate, today: date) -> list[tuple[str, str]]:
    """What a candidate still fails as a downtrend call credit spread."""
    if not is_call_credit_spread(c):
        return [
            (
                "BR-114",
                f"This is not a call credit spread. {ONLY_SPREADS[0].upper()}{ONLY_SPREADS[1:]}.",
            )
        ]
    assert c.strike is not None and c.long_strike is not None
    out = []
    if c.symbol.upper() not in ALLOWED_UNDERLYINGS:
        out.append(
            f"{c.symbol.upper()} is not allowed. {ONLY_SPREADS[0].upper()}{ONLY_SPREADS[1:]}."
        )
    if c.expiry is None or not DTE_MIN <= (c.expiry - today).days <= DTE_MAX:
        out.append(f"Expiry must be {DTE_MIN} to {DTE_MAX} days out.")
    if c.credit is None or not 0 < c.credit < c.long_strike - c.strike:
        out.append("The net credit must be above zero and below the spread width.")
    if c.delta is None:
        out.append("Data unavailable: could not verify the short call's delta.")
    elif not DELTA_MIN <= abs(c.delta) <= DELTA_MAX:
        out.append(
            f"Short call delta {abs(c.delta):.2f} is outside {DELTA_MIN:.2f} to {DELTA_MAX:.2f}."
        )
    return [("BR-114", message) for message in out]


def entry_reasons(mode: str | None, c: Candidate, today: date) -> list[tuple[str, str]]:
    """Every downtrend rule this entry breaks. Empty in a normal market."""
    if mode == NORMAL:
        return []
    out = banned(c)
    if mode == DOWNTREND:
        out += _spread_reasons(c, today)
        if c.layer == "growth":
            out.append(("BR-113", "The Growth layer is closed in a downtrend."))
    return out


def max_trade_risk(equity: float, base_risk_pct: float) -> float:
    return equity * base_risk_pct / 100.0 * SIZE_FACTOR


def size_reasons(
    risk: float, *, equity: float, base_risk_pct: float, open_bearish_risk: float
) -> list[tuple[str, str]]:
    """BR-115: half the Base risk per trade, and a cap on all bearish trades together."""
    out = []
    per_trade = max_trade_risk(equity, base_risk_pct)
    total = equity * TOTAL_BEARISH_CAP
    if risk > per_trade + 0.005:
        out.append(
            (
                "BR-115",
                f"Max loss ${risk:,.0f} is above the downtrend limit of ${per_trade:,.0f} per trade.",
            )
        )
    if open_bearish_risk + risk > total + 0.005:
        out.append(
            (
                "BR-115",
                f"Bearish trades would total ${open_bearish_risk + risk:,.0f}, above "
                f"{TOTAL_BEARISH_CAP:.0%} of equity (${total:,.0f}).",
            )
        )
    return out


def pick_text(rationale: str | None, note: str | None) -> tuple[str | None, str | None]:
    """A stored pick's strategy and note as they should be shown.

    Picks published earlier still name the Short Strangle, which sells a naked call (BR-111), or
    "Directional Spread", which read like a trade and was none.
    """
    if rationale:
        rationale = rationale.replace(" / Short Strangle", "")
        strategy = rationale.split(";")[0].lower()
        if strategy in ("directional spread", "no clear setup"):
            rationale = ";".join(["No Clear Setup", *rationale.split(";")[1:]])
            note = "The trend and IV rank do not point to a specific trade, so none is suggested."
        if "iron condor" in strategy and note == "This strategy is not a single short put or call.":
            note = (
                "Alpha doesn't choose contracts for Iron Condors yet. "
                "It needs both a put spread and a call spread."
            )
    return rationale, note
