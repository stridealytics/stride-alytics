"""Rows of the recommendation history (BR-121): weekly picks merged with their paper trades.

Pure functions over plain dicts; ``GET /api/v1/paper/history`` feeds them from the database.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Any

from app.domain import paper

NEAR_BREAKEVEN = 0.03  # a share price within 3% of breakeven is a warning
_CLOSED_STATUS = {"target": "target_hit", "stop": "stopped_out", "time": "time_exit"}


def _pick_contract(pick: Mapping[str, Any]) -> tuple[dict[str, Any] | None, float | None]:
    """``(contract, open_cash)`` as published on the pick."""
    contract = paper.contract_from_watchlist(
        {
            "contract_spread": pick.get("spread"),
            "contract_strike": pick.get("strike"),
            "contract_expiry": pick.get("expiry"),
            "contract_long_strike": pick.get("long_strike"),
            "strategy": pick.get("strategy"),
        }
    )
    if contract is None:
        return None, None
    spread = pick.get("spread")
    if not spread:
        return contract, pick.get("entry_price")
    debit = contract["strategy"] in paper.DEBIT_STRATEGIES
    return contract, -spread["net"] if debit else spread["net"]


def price_tone(
    breakevens: list[float], strategy: str | None, then: float | None, now: float | None
) -> str:
    """'green' when the share price helps the trade, 'amber' near breakeven, 'red' against it."""
    if now is None:
        return "gray"
    if not breakevens or strategy is None:
        if then is None or now == then:
            return "gray"
        return "green" if now > then else "red"
    if any(abs(now - price) <= price * NEAR_BREAKEVEN for price in breakevens):
        return "amber"
    if strategy == "iron_condor":
        good = breakevens[0] < now < breakevens[-1]
    elif strategy in ("call_spread", "bear_put_debit"):
        good = now < breakevens[0]
    else:
        good = now > breakevens[0]
    return "green" if good else "red"


class _Prices:
    def __init__(self, closes: Sequence[Mapping[str, Any]]):
        self.by_day: dict[tuple[str, str], float] = {}
        self.latest: dict[str, tuple[str, float]] = {}
        self.splits: dict[str, list[str]] = {}
        for row in closes:
            symbol, day, close = row["symbol"], row["as_of"], row["close"]
            self.by_day[symbol, day] = close
            if symbol not in self.latest or day > self.latest[symbol][0]:
                self.latest[symbol] = (day, close)
            if row.get("split_ratio"):
                self.splits.setdefault(symbol, []).append(day)

    def split_between(self, symbol: str, start: str, end: str) -> bool:
        return any(start < day <= end for day in self.splits.get(symbol, []))


def _row(
    pick: Mapping[str, Any] | None,
    trade: Mapping[str, Any] | None,
    mark: Mapping[str, Any] | None,
    trades: Sequence[Mapping[str, Any]],
    prices: _Prices,
    today: date,
) -> dict[str, Any]:
    source: Mapping[str, Any] = trade or pick or {}
    symbol, week_of = source["symbol"], source["week_of"]
    contract, open_cash = _pick_contract(pick) if pick else (None, None)
    if trade:
        contract = {k: trade[k] for k in ("strategy", "expiry", "legs")}
        open_cash = trade["open_cash"]
    strategy: str | None = contract["strategy"] if contract else None
    expiry: str | None = contract["expiry"] if contract else None
    then = trade.get("underlying_price") if trade else None
    if then is None and pick:
        then = pick.get("underlying_price")
        if then is None and pick.get("strike") is None:
            then = pick.get("entry_price")  # without a contract the entry price is the share's
    now = prices.latest.get(symbol, (None, None))[1]
    start = trade["opened_on"] if trade else week_of
    split = prices.split_between(symbol, start, expiry or today.isoformat())
    breakevens = []
    if contract and strategy and open_cash is not None:
        breakevens = paper.breakeven(strategy, contract["legs"], open_cash)

    status, result, earlier = "no_contract", None, None
    pnl: float | None = None
    expiry_pnl: float | None = None
    if trade:
        strategy, expiry = str(trade["strategy"]), str(trade["expiry"])
        open_cash = float(trade["open_cash"])
        legs, fee = len(trade["legs"]), trade["fee"]
        if trade["status"] == "closed":
            status = _CLOSED_STATUS[trade["exit_reason"]]
            pnl = trade["realized_pnl"]
            result = "success" if trade["realized_pnl"] > 0 else "loss"
        elif mark is None:
            status = "waiting"
        elif mark["close_cash"] is None or expiry < today.isoformat():
            status = "quote_missing"
        else:
            pnl = paper.net_pnl(open_cash, mark["close_cash"], legs, fee)
            status = paper.open_status(strategy, open_cash, pnl)
        close = prices.by_day.get((symbol, expiry))
        if expiry < today.isoformat() and close is not None and not split:
            settled = paper.expiry_cash(trade["legs"], close)
            expiry_pnl = paper.net_pnl(open_cash, settled, legs, fee)
    elif contract and expiry:
        week_end = (date.fromisoformat(week_of) + timedelta(days=6)).isoformat()
        for other in trades:
            if (
                other["symbol"] == symbol
                and other["strategy"] == strategy
                and other["opened_on"] <= week_end
                and (other["closed_on"] is None or other["closed_on"] >= week_of)
            ):
                status, earlier = "already_tracked", other["opened_on"]
                break
        else:
            current = (today - timedelta(days=today.weekday())).isoformat()
            status = (
                "waiting" if week_of >= current and expiry >= today.isoformat() else "not_tracked"
            )

    risk = trade["max_loss"] if trade else None
    change = None if split or not then or now is None else round((now - then) / then * 100, 2)
    return {
        "week_of": week_of,
        "symbol": symbol,
        "company_name": pick.get("company_name") if pick else None,
        "strategy": strategy,
        "strategy_name": pick.get("strategy") if pick else None,
        "variant": trade["variant"] if trade else "",
        "published": pick is not None or bool(trade and trade["published"]),
        "price_then": then,
        "price_now": now,
        "price_change": change,
        "price_tone": "gray" if split else price_tone(breakevens, strategy, then, now),
        "breakevens": breakevens,
        "short_strikes": (
            [leg["strike"] for leg in contract["legs"] if leg["action"] == "Sell"]
            if contract
            else []
        ),
        "expiry": expiry,
        "time_exit": (
            (date.fromisoformat(expiry) - timedelta(days=paper.TIME_EXIT_DTE)).isoformat()
            if expiry
            else None
        ),
        "status": status,
        "tracked_since": earlier,
        "closed_on": trade["closed_on"] if trade else None,
        "pnl": pnl,
        "pnl_percent": round(pnl / risk * 100, 1) if pnl is not None and risk else None,
        "result": result,
        "expiry_pnl": expiry_pnl,
        "split": split,
    }


def build(
    picks: Sequence[Mapping[str, Any]],
    trades: Sequence[Mapping[str, Any]],
    marks: Mapping[str, Mapping[str, Any]],
    closes: Sequence[Mapping[str, Any]],
    today: date,
    limit: int,
) -> list[dict[str, Any]]:
    """The newest ``limit`` rows. A pick has one row per paper trade (two for a debit spread);
    tracked contracts that were left out of the picks have rows of their own.

    ``marks`` maps a trade id to its latest daily mark.
    """
    prices = _Prices(closes)
    by_key: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for trade in trades:
        by_key.setdefault((trade["week_of"], trade["symbol"]), []).append(trade)
    rows: list[tuple[float, dict[str, Any]]] = []
    used: set[str] = set()
    for pick in picks:
        contract, _ = _pick_contract(pick)
        matched = [
            t
            for t in by_key.get((pick["week_of"], pick["symbol"]), [])
            if contract is None or t["strategy"] == contract["strategy"]
        ]
        rank = pick.get("confidence") or 0
        if not matched:
            rows.append((rank, _row(pick, None, None, trades, prices, today)))
        for match in matched:
            used.add(match["id"])
            rows.append((rank, _row(pick, match, marks.get(match["id"]), trades, prices, today)))
    for trade in trades:
        if trade["id"] not in used:
            rows.append((0, _row(None, trade, marks.get(trade["id"]), trades, prices, today)))
    rows.sort(key=lambda item: (item[1]["symbol"], item[1]["variant"]))
    rows.sort(key=lambda item: (item[1]["week_of"], item[1]["published"], item[0]), reverse=True)
    return [row for _, row in rows[:limit]]
