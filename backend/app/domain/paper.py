"""Paper tracking of the screener's contracts (BR-121): pricing, exit rules and results.

Pure functions, shared by ``scheduler/scripts/paper_track.py`` and the report endpoint.

Cash is per share from the trader's side: positive is money received, negative is money paid.
Fills are the unfavourable side of the quote (sell at the bid, buy at the ask).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

CONTRACT_SIZE = 100
TIME_EXIT_DTE = 21
CREDIT_TARGET = 0.5  # buy back at half the credit
CREDIT_STOP = 2.0  # buy back at twice the credit: a loss equal to the credit
DEBIT_STOP = 0.5  # half the amount paid is left
DEBIT_VARIANTS = {"A": 0.5, "B": 0.75}  # share of the maximum profit
CREDIT_STRATEGIES = ("short_put", "call_spread", "iron_condor")
DEBIT_STRATEGIES = ("bull_call_debit", "bear_put_debit")
MIN_CLOSED_TRADES = 30


@dataclass(frozen=True)
class Quote:
    bid: float
    ask: float


def contract_from_watchlist(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """``{strategy, expiry, legs}`` for a ``weekly_watchlist`` row, or None without a contract.

    A call without its bought leg is not a contract (BR-111).
    """
    spread = row.get("contract_spread")
    if spread:
        legs = [{k: leg[k] for k in ("action", "type", "strike")} for leg in spread["legs"]]
        return {
            "strategy": spread["kind"],
            "expiry": str(spread["expiry"])[:10],
            "legs": legs,
        }
    strike, expiry = row.get("contract_strike"), row.get("contract_expiry")
    if strike is None or not expiry:
        return None
    text = str(row.get("strategy") or "").lower()
    long_strike = row.get("contract_long_strike")
    if "bear call" in text:
        if long_strike is None:
            return None
        strategy = "call_spread"
        legs = [_leg("Sell", "call", strike), _leg("Buy", "call", long_strike)]
    elif "short put" in text or "bull put" in text:
        strategy = "short_put"
        legs = [_leg("Sell", "put", strike)]
        if long_strike is not None:
            legs.append(_leg("Buy", "put", long_strike))
    else:
        return None
    return {"strategy": strategy, "expiry": str(expiry)[:10], "legs": legs}


def _leg(action: str, side: str, strike: Any) -> dict[str, Any]:
    return {"action": action, "type": side, "strike": float(strike)}


def fill(legs: list[dict[str, Any]], quotes: list[Quote | None], *, opening: bool) -> float | None:
    """Net cash of trading every leg at the bid or ask, or None when a needed price is missing.

    Opening does each leg's action; closing does the opposite. A zero bid is a real price when
    closing a bought leg, but nothing can be opened by selling at zero.
    """
    total = 0.0
    for leg, quote in zip(legs, quotes, strict=True):
        if quote is None or quote.ask <= 0 or not 0 <= quote.bid <= quote.ask:
            return None
        selling = (leg["action"] == "Sell") == opening
        if opening and selling and quote.bid <= 0:
            return None
        total += quote.bid if selling else -quote.ask
    return round(total, 4)


def mid_fill(legs: list[dict[str, Any]], quotes: list[Quote], *, opening: bool) -> float:
    total = 0.0
    for leg, quote in zip(legs, quotes, strict=True):
        selling = (leg["action"] == "Sell") == opening
        total += (quote.bid + quote.ask) / 2 * (1 if selling else -1)
    return round(total, 4)


def width(legs: list[dict[str, Any]]) -> float:
    """The widest gap between a sold and a bought strike of the same type (0 without a pair)."""
    gaps = [0.0]
    for side in ("put", "call"):
        strikes = [leg["strike"] for leg in legs if leg["type"] == side]
        if len(strikes) == 2:
            gaps.append(abs(strikes[0] - strikes[1]))
    return max(gaps)


def max_loss(strategy: str, legs: list[dict[str, Any]], open_cash: float) -> float | None:
    """Dollars at risk for one contract, or None when the fill makes no sense (no credit where one
    is expected, or a debit at least as large as the spread is wide)."""
    wide = width(legs)
    if strategy in DEBIT_STRATEGIES:
        paid = -open_cash
        return round(paid * CONTRACT_SIZE, 2) if 0 < paid < wide else None
    if open_cash <= 0:
        return None
    base = wide or legs[0]["strike"]
    return round((base - open_cash) * CONTRACT_SIZE, 2) if open_cash < base else None


def exit_reason(
    strategy: str,
    variant: str,
    legs: list[dict[str, Any]],
    open_cash: float,
    close_cash: float,
    expiry: date,
    today: date,
) -> str | None:
    """'target', 'stop', 'time' or None. Price exits are judged first."""
    if strategy in DEBIT_STRATEGIES:
        paid, value = -open_cash, close_cash
        profit = width(legs) - paid
        if value >= paid + DEBIT_VARIANTS[variant] * profit:
            return "target"
        if value <= DEBIT_STOP * paid:
            return "stop"
    else:
        cost = -close_cash
        if cost <= CREDIT_TARGET * open_cash:
            return "target"
        if cost >= CREDIT_STOP * open_cash:
            return "stop"
    return "time" if (expiry - today).days <= TIME_EXIT_DTE else None


def net_pnl(open_cash: float, close_cash: float, legs: int, fee_per_contract: float) -> float:
    """Dollars for one contract, after a fee on every leg at entry and at exit."""
    fees = fee_per_contract * legs * 2
    return round((open_cash + close_cash) * CONTRACT_SIZE - fees, 2)


def breakeven(strategy: str, legs: list[dict[str, Any]], open_cash: float) -> list[float]:
    """Share prices where the trade neither makes nor loses money at expiry (fees ignored)."""
    strike = {(leg["action"], leg["type"]): leg["strike"] for leg in legs}
    if strategy == "bull_call_debit":
        return [round(strike["Buy", "call"] - open_cash, 2)]
    if strategy == "bear_put_debit":
        return [round(strike["Buy", "put"] + open_cash, 2)]
    prices = []
    if ("Sell", "put") in strike:
        prices.append(round(strike["Sell", "put"] - open_cash, 2))
    if ("Sell", "call") in strike:
        prices.append(round(strike["Sell", "call"] + open_cash, 2))
    return prices


def expiry_cash(legs: list[dict[str, Any]], price: float) -> float:
    """Net cash of settling every leg at its intrinsic value with the share at ``price``."""
    total = 0.0
    for leg in legs:
        gap = price - leg["strike"] if leg["type"] == "call" else leg["strike"] - price
        total += max(gap, 0.0) * (-1 if leg["action"] == "Sell" else 1)
    return round(total, 4)


def open_status(strategy: str, open_cash: float, pnl: float) -> str:
    """'in_profit', 'behind' or 'at_risk' (at least half of the way to the stop loss)."""
    if pnl > 0:
        return "in_profit"
    stop = (DEBIT_STOP * -open_cash if strategy in DEBIT_STRATEGIES else open_cash) * CONTRACT_SIZE
    return "at_risk" if -pnl >= stop / 2 else "behind"


def _average(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def summarize(trades: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Results per strategy, debit variant and published flag, from trade records.

    Each record has ``strategy``, ``variant``, ``published``, ``status``, ``closed_on``,
    ``realized_pnl`` and ``max_loss`` (dollars).
    """
    groups: dict[tuple[str, str, bool], list[Mapping[str, Any]]] = {}
    for trade in trades:
        key = (trade["strategy"], trade["variant"], bool(trade["published"]))
        groups.setdefault(key, []).append(trade)
    results = []
    for (strategy, variant, published), rows in sorted(groups.items()):
        closed = sorted(
            (r for r in rows if r["status"] == "closed"),
            key=lambda r: str(r["closed_on"]),
        )
        pnls = [float(r["realized_pnl"]) for r in closed]
        risk = sum(float(r["max_loss"]) for r in closed)
        streak = worst = 0
        streak_loss = worst_loss = 0.0
        for pnl in pnls:
            streak = streak + 1 if pnl < 0 else 0
            streak_loss = streak_loss + pnl if pnl < 0 else 0
            worst = max(worst, streak)
            worst_loss = min(worst_loss, streak_loss)
        wins = [p for p in pnls if p > 0]
        results.append(
            {
                "strategy": strategy,
                "variant": variant,
                "published": published,
                "open": len(rows) - len(closed),
                "closed": len(closed),
                "win_rate": round(len(wins) / len(pnls) * 100, 1) if pnls else None,
                "average_win": _average(wins),
                "average_loss": _average([p for p in pnls if p < 0]),
                "profit_per_trade": _average(pnls),
                "total_profit": round(sum(pnls), 2),
                "return_on_risk": round(sum(pnls) / risk * 100, 1) if risk else None,
                "worst_losing_run": worst,
                "worst_losing_run_amount": round(worst_loss, 2),
                "too_early": len(closed) < MIN_CLOSED_TRADES,
            }
        )
    return results


_SCORE_BANDS = ((70, "70 and above"), (50, "50 to 69"), (0, "Under 50"))


def breakdown(trades: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Closed results of the published daily trades by score, New or Repeat, and Wait, to test
    the daily rules (BR-140, BR-141). Both debit versions are counted once, as version A."""
    rows = [t for t in trades if t["published"] and t["variant"] != "B"]
    groups: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for trade in rows:
        score = trade.get("daily_score")
        if score is not None:
            band = next(name for floor, name in _SCORE_BANDS if score >= floor)
            groups.setdefault(("Daily Score", band), []).append(trade)
        if trade.get("day_status"):
            label = "New" if trade["day_status"] == "new" else "Repeat"
            groups.setdefault(("New Or Repeat", label), []).append(trade)
            flag = "Wait" if trade.get("wait_reason") else "No Flag"
            groups.setdefault(("Wait Flag", flag), []).append(trade)
    results = []
    for (group, label), members in sorted(groups.items()):
        pnls = [float(t["realized_pnl"]) for t in members if t["status"] == "closed"]
        results.append(
            {
                "group": group,
                "label": label,
                "closed": len(pnls),
                "open": len(members) - len(pnls),
                "win_rate": round(sum(p > 0 for p in pnls) / len(pnls) * 100, 1) if pnls else None,
                "profit_per_trade": _average(pnls),
            }
        )
    return results
