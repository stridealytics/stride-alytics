"""Stock valuation: multiples, a modified Benjamin Graham fair value, and relative flags.

Banks and insurers are judged on price to book instead: earnings-growth formulas overstate them.
A one-year growth estimate is cut back, since the formula expects a multi-year rate.

Information only: it does not feed the strategy ranking or any trade rule. The formula is generous
at high growth rates (25% gives a fair P/E of 58.5 at a 4.4 yield). Pure functions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

DEFAULT_AAA_YIELD = 4.4
GROWTH_CAP = 25.0
ONE_YEAR_HAIRCUT, ONE_YEAR_CAP = 0.75, 15.0
PB_CHEAP, PB_EXPENSIVE = 1.0, 2.0  # between them is fair
# Yahoo industry names. Card networks and exchanges are also "Financial Services" but are not here.
BOOK_VALUED_INDUSTRIES = ("Banks - ", "Insurance - ", "Mortgage Finance")
GAP_THRESHOLD = 15.0
PEG_CHEAP, PEG_EXPENSIVE = 1.0, 2.0
PS_CHEAP, PS_EXPENSIVE = 2.0, 8.0  # used only for unprofitable companies

Status = Literal["undervalued", "fairly_valued", "overvalued", "not_available"]
Method = Literal["graham", "price_to_book"]


@dataclass(frozen=True)
class Valuation:
    status: Status
    intrinsic_value: float | None
    gap_pct: float | None
    pe: float | None
    peg: float | None
    pb: float | None
    ps: float | None
    growth_used: float | None
    aaa_yield: float
    is_relatively_cheap: bool
    is_relatively_expensive: bool
    method: Method
    roe_pct: float | None


def _ratio(top: float | None, bottom: float | None) -> float | None:
    """``None`` when either is unknown or the bottom is zero or negative."""
    return None if top is None or bottom is None or bottom <= 0 else top / bottom


def evaluate(
    *,
    price: float,
    eps_ttm: float | None,
    growth_rate: float | None,
    book_value: float | None,
    market_cap: float | None,
    revenue: float | None,
    aaa_yield: float | None,
    sector_pe: float | None,
    one_year_growth: bool = False,
    industry: str | None = None,
) -> Valuation:
    """``growth_rate`` and ``aaa_yield`` are whole numbers: 12.5 means 12.5%."""
    bond = aaa_yield if aaa_yield and aaa_yield > 0 else DEFAULT_AAA_YIELD
    pe = _ratio(price, eps_ttm)
    peg = _ratio(pe, growth_rate)
    pb = _ratio(price, book_value)
    ps = _ratio(market_cap, revenue)
    growth = None
    if growth_rate is not None:
        growth = (
            round(min(growth_rate * ONE_YEAR_HAIRCUT, ONE_YEAR_CAP), 2)
            if one_year_growth
            else min(growth_rate, GROWTH_CAP)
        )
    method: Method = (
        "price_to_book" if (industry or "").startswith(BOOK_VALUED_INDUSTRIES) else "graham"
    )
    per_share = _ratio(eps_ttm, book_value)
    roe = None if per_share is None else round(per_share * 100, 1)

    intrinsic = None
    if method == "graham" and eps_ttm is not None and eps_ttm > 0 and growth is not None:
        value = eps_ttm * (8.5 + 2 * growth) * (DEFAULT_AAA_YIELD / bond)
        intrinsic = value if value > 0 else None  # steeply falling earnings give no value

    gap = None
    status: Status = "not_available"
    if intrinsic is not None:
        gap = round((intrinsic - price) / price * 100, 1)
        if gap >= GAP_THRESHOLD:
            status = "undervalued"
        elif gap <= -GAP_THRESHOLD:
            status = "overvalued"
        else:
            status = "fairly_valued"
    elif method == "price_to_book" and pb is not None and eps_ttm is not None and eps_ttm > 0:
        if pb < PB_CHEAP:
            status = "undervalued"
        elif pb > PB_EXPENSIVE:
            status = "overvalued"
        else:
            status = "fairly_valued"

    cheap = expensive = False
    if eps_ttm is not None and eps_ttm <= 0:
        cheap = ps is not None and ps < PS_CHEAP
        expensive = ps is not None and ps > PS_EXPENSIVE
    elif peg is not None and pe is not None and sector_pe is not None:
        cheap = peg < PEG_CHEAP and pe < sector_pe
        expensive = peg > PEG_EXPENSIVE and pe > sector_pe

    return Valuation(
        status, intrinsic, gap, pe, peg, pb, ps, growth, bond, cheap, expensive, method, roe
    )
