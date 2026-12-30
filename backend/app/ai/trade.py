"""The contract of a pick, and the figures that follow from it. Pure functions.

Worked out here so the model is given them and does not have to do arithmetic. Everything is per
share: no account size or position size is involved.
"""

from __future__ import annotations

from datetime import date
from typing import Any

Leg = dict[str, Any]  # {"action": "Sell" | "Buy", "type": "put" | "call", "strike": float}


def has_contract(pick: dict[str, Any]) -> bool:
    return pick.get("strike") is not None or bool(pick.get("spread"))


def legs(pick: dict[str, Any]) -> list[Leg]:
    spread = pick.get("spread")
    if spread:
        return [
            {"action": leg["action"], "type": leg["type"], "strike": float(leg["strike"])}
            for leg in spread.get("legs", [])
        ]
    if pick.get("strike") is None:
        return []
    side = str(pick.get("side") or "put")
    found = [{"action": "Sell", "type": side, "strike": float(pick["strike"])}]
    if pick.get("long_strike") is not None:
        found.append({"action": "Buy", "type": side, "strike": float(pick["long_strike"])})
    return found


def expiry_of(pick: dict[str, Any]) -> str | None:
    value = (pick.get("spread") or {}).get("expiry") or pick.get("expiry")
    return str(value)[:10] if value else None


def contract_key(pick: dict[str, Any]) -> tuple[Any, ...] | None:
    """What identifies the pick's contract; None without one. Prices are left out."""
    if not has_contract(pick):
        return None
    parts = sorted((leg["action"], leg["type"], leg["strike"]) for leg in legs(pick))
    return (expiry_of(pick), *parts)


def is_current(review_input: dict[str, Any] | None, pick: dict[str, Any]) -> bool:
    """Whether a review was made of the contract the pick has now."""
    reviewed = (review_input or {}).get("pick") or {}
    return contract_key(reviewed) == contract_key(pick)


def _pct(part: float, whole: float) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def _before(day: str | None, expiry: date, today: date) -> bool | None:
    """Whether an event falls between now and expiry; None when its date is not known."""
    if not day:
        return None
    when = date.fromisoformat(day[:10])
    return None if when < today else when <= expiry


def _risk(pick: dict[str, Any]) -> dict[str, Any]:
    """Net premium, maximum profit and loss, and breakevens."""
    spread = pick.get("spread")
    parts = legs(pick)
    sold = {leg["type"]: leg["strike"] for leg in parts if leg["action"] == "Sell"}
    bought = {leg["type"]: leg["strike"] for leg in parts if leg["action"] == "Buy"}
    if spread:
        net, profit, loss = (spread.get("net"), spread.get("max_profit"), spread.get("max_loss"))
        kind = str(spread.get("kind") or "")
        if net is None:
            return {}
        if kind.endswith("_debit"):
            side = "call" if "call" in bought else "put"
            even = [bought[side] + net if side == "call" else bought[side] - net]
            premium = {"net_debit": net}
        else:
            even = [sold[s] + (net if s == "call" else -net) for s in ("put", "call") if s in sold]
            premium = {"net_credit": net}
    else:
        credit = pick.get("entry_price")
        side = parts[0]["type"]
        if credit is None:
            return {}
        even = [sold[side] + credit if side == "call" else sold[side] - credit]
        premium = {"net_credit": credit}
        profit = credit
        if side in bought:
            loss = abs(bought[side] - sold[side]) - credit
        else:  # a short put held to a share price of zero; a short call is never published
            loss = sold[side] - credit if side == "put" else None
    return {
        **premium,
        "max_profit_per_share": None if profit is None else round(profit, 2),
        "max_loss_per_share": None if loss is None else round(loss, 2),
        "return_on_risk_pct": (_pct(profit, loss) if profit is not None and loss else None),
        "breakevens": [round(v, 2) for v in even],
    }


def numbers(
    pick: dict[str, Any], price: float | None, events: dict[str, Any] | None, today: date
) -> dict[str, Any] | None:
    """Days to expiry, cushion, risk and reward, and events before expiry; None without them."""
    expiry_text = expiry_of(pick)
    if not has_contract(pick) or not expiry_text:
        return None
    expiry = date.fromisoformat(expiry_text)
    price = price or pick.get("underlying_price")
    result: dict[str, Any] = {"days_to_expiry": (expiry - today).days, **_risk(pick)}
    if price:
        # Positive: the price can move that far before it reaches the sold strike.
        cushions = {}
        for leg in legs(pick):
            if leg["action"] != "Sell":
                continue
            gap = price - leg["strike"] if leg["type"] == "put" else leg["strike"] - price
            cushions[f"short_{leg['type']}_cushion_pct"] = _pct(gap, price)
        if not str((pick.get("spread") or {}).get("kind") or "").endswith("_debit"):
            result.update(cushions)
        result["breakeven_distance_pct"] = [
            _pct(even - price, price) for even in result.get("breakevens", [])
        ]
    events = events or {}
    result["earnings_before_expiry"] = _before(events.get("next_earnings"), expiry, today)
    result["ex_dividend_before_expiry"] = _before(events.get("ex_dividend"), expiry, today)
    return result
