"""
Paper-track the screener's contracts (BR-121). Scheduled: Mon-Fri 17:30 UTC, while New York is open
(see .github/workflows/paper-tracking.yml).

1. Check: price every open paper trade and close it by its exit rules.
2. Enter: open one paper trade for each contract on the watchlist of the last day before this week
   (debit spreads get two, one per profit target). Contracts not in the weekly picks are tracked too,
   marked as not published. A contract whose quotes are missing is tried again on the next run.

``--daily`` does the same for the daily list, in its own tables: entry is today's watchlist, right
after it is published, and a stock and strategy is not re-entered for a few days after a close.

Sell at the bid, buy at the ask. A missing quote is recorded and nothing is closed; prices are never
estimated. Outside market hours and on holidays the run does nothing.
"""

import os
import sys
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "backend"))
from app.domain import paper  # noqa: E402

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
FEE_PER_CONTRACT = float(os.getenv("PAPER_FEE_PER_CONTRACT") or "0.65")
NEW_YORK = ZoneInfo("America/New_York")
OPEN_FROM, OPEN_UNTIL = time(9, 45), time(16, 0)
MAX_LIST_AGE_DAYS = 5
HISTORY_DAYS = 90  # keep pricing picks this long; the history page shows the last 200
COOLDOWN_DAYS = 5  # weekdays after a close before the daily list may re-enter (BR-143)
# The daily list has its own tables, so neither list can block or change the other's trades.
DAILY_TABLES = {"paper_trades": "daily_paper_trades", "paper_marks": "daily_paper_marks"}


class YahooQuotes:
    """Option quotes from yfinance. One chain request per ticker and expiry."""

    def __init__(self):
        self._chains: dict[tuple[str, str], object] = {}

    def traded_on(self, day: date) -> bool:
        """True when SPY has a price bar for ``day``, so the market is not on holiday."""
        import yfinance as yf

        bars = yf.Ticker("SPY").history(period="5d")
        return len(bars) > 0 and bars.index[-1].date() == day

    def closes(self, symbol: str, start: date | None = None) -> list[tuple[date, float, float]]:
        """``(day, close, split ratio)`` for the last month, or for the one day ``start``."""
        import yfinance as yf

        span = {"start": start, "end": start + timedelta(days=1)} if start else {"period": "1mo"}
        try:
            bars = yf.Ticker(symbol).history(auto_adjust=False, **span)
        except Exception as exc:  # one bad ticker must not stop the rest
            print(f"[INFO] no prices for {symbol}: {exc}")
            return []
        splits = bars.get("Stock Splits")
        return [
            (stamp.date(), float(close), 0.0 if splits is None else float(splits[stamp]))
            for stamp, close in bars["Close"].items()
            if close == close and close > 0
        ]

    def quotes(self, symbol: str, expiry: str, legs: list[dict]) -> list[paper.Quote | None]:
        import yfinance as yf

        try:
            key = (symbol, expiry)
            if key not in self._chains:
                self._chains[key] = yf.Ticker(symbol).option_chain(expiry)
            chain = self._chains[key]
        except Exception as exc:  # one bad ticker must not stop the rest
            print(f"[INFO] no option chain for {symbol} {expiry}: {exc}")
            return [None] * len(legs)
        found: list[paper.Quote | None] = []
        for leg in legs:
            table = chain.puts if leg["type"] == "put" else chain.calls
            rows = table[(table["strike"] - leg["strike"]).abs() < 0.001]
            quote = None
            if len(rows) == 1:
                bid, ask = float(rows.iloc[0]["bid"]), float(rows.iloc[0]["ask"])
                if bid == bid and ask == ask:  # not NaN
                    quote = paper.Quote(bid, ask)
            found.append(quote)
        return found


class Store:
    """The Supabase tables this job reads and writes (service-role key)."""

    def __init__(self, client: httpx.Client, tables: dict[str, str] | None = None):
        self.client = client
        self.tables = tables or {}

    def _request(self, method: str, table: str, prefer: str | None = None, **kwargs):
        headers = {
            "apikey": SUPABASE_KEY or "",
            "Authorization": f"Bearer {SUPABASE_KEY}",
        }
        if prefer:
            headers["Prefer"] = prefer
        resp = self.client.request(
            method, f"{SUPABASE_URL}/rest/v1/{self.tables.get(table, table)}", headers=headers, **kwargs
        )
        resp.raise_for_status()
        return resp.json() if method == "GET" else None

    def get(self, table: str, **params) -> list[dict]:
        rows: list[dict] = []
        while True:  # the API returns at most 1,000 rows per request
            page = self._request(
                "GET", table, params={**params, "offset": len(rows), "limit": 1000}
            )
            rows += page
            if len(page) < 1000:
                return rows

    def newest_day(self, before: date) -> str | None:
        """The latest watchlist day before ``before``, as YYYY-MM-DD."""
        rows = self._request(
            "GET",
            "weekly_watchlist",
            params={
                "select": "date",
                "date": f"lt.{before.isoformat()}",
                "order": "date.desc",
                "limit": 1,
            },
        )
        return str(rows[0]["date"])[:10] if rows else None

    def add_trade(self, trade: dict) -> None:
        self._request("POST", "paper_trades", json=trade)

    def close_trade(self, trade_id: str, fields: dict) -> None:
        self._request(
            "PATCH",
            "paper_trades",
            params={"id": f"eq.{trade_id}", "status": "eq.open"},
            json=fields,
        )

    def add_closes(self, rows: list[dict]) -> None:
        self._request(
            "POST",
            "stock_closes",
            prefer="resolution=merge-duplicates",
            params={"on_conflict": "symbol,as_of"},
            json=rows,
        )

    def add_mark(self, mark: dict) -> None:
        self._request(
            "POST",
            "paper_marks",
            prefer="resolution=merge-duplicates",
            params={"on_conflict": "trade_id,as_of"},
            json=mark,
        )


def check_open(store, quotes, today: date, fee: float = FEE_PER_CONTRACT) -> tuple[int, int]:
    """Value every trade opened before today and close those that hit an exit.

    Returns ``(closed, unpriced)``.
    """
    closed = unpriced = 0
    for trade in store.get("paper_trades", select="*", status="eq.open", order="id"):
        if str(trade["opened_on"]) >= today.isoformat():
            continue
        legs = trade["legs"]
        prices = quotes.quotes(trade["symbol"], str(trade["expiry"]), legs)
        close_cash = paper.fill(legs, prices, opening=False)
        mark = {"trade_id": trade["id"], "as_of": today.isoformat()}
        if close_cash is None:
            unpriced += 1
            print(f"[WARNING] {trade['symbol']} {trade['strategy']}: quote missing, left open")
            store.add_mark({**mark, "close_cash": None, "close_mid": None, "note": "quote missing"})
            continue
        mid = paper.mid_fill(legs, prices, opening=False)
        store.add_mark({**mark, "close_cash": close_cash, "close_mid": mid, "note": None})
        open_cash = float(trade["open_cash"])
        reason = paper.exit_reason(
            trade["strategy"],
            trade["variant"],
            legs,
            open_cash,
            close_cash,
            date.fromisoformat(str(trade["expiry"])),
            today,
        )
        if reason is None:
            continue
        store.close_trade(
            trade["id"],
            {
                "status": "closed",
                "closed_on": today.isoformat(),
                "close_cash": close_cash,
                "exit_reason": reason,
                "realized_pnl": paper.net_pnl(open_cash, close_cash, len(legs), fee),
            },
        )
        closed += 1
        print(f"  closed {trade['symbol']} {trade['strategy']}{trade['variant']}: {reason}")
    return closed, unpriced


def enter_new(store, quotes, today: date, fee: float = FEE_PER_CONTRACT) -> tuple[int, int]:
    """Open a paper trade for each contract of last week's final list. Returns ``(opened, missed)``."""
    monday = today - timedelta(days=today.weekday())
    latest = store.newest_day(monday)
    if latest is None or (monday - date.fromisoformat(latest)).days > MAX_LIST_AGE_DAYS:
        print("[INFO] no recent watchlist from before this week; nothing to enter")
        return 0, 0
    watchlist = store.get("weekly_watchlist", select="*", date=f"like.{latest}*", order="ticker")
    picked = {
        str(r["symbol"]).upper()
        for r in store.get(
            "weekly_picks",
            select="symbol",
            week_of=f"eq.{monday.isoformat()}",
            order="symbol",
        )
    }
    have = store.get(
        "paper_trades", select="source_date,symbol,strategy,variant,status", order="id"
    )
    entered = {
        (r["symbol"], r["strategy"], r["variant"])
        for r in have
        if r["status"] == "open" or str(r["source_date"]) == latest
    }
    opened = missed = 0
    for row in watchlist:
        contract = paper.contract_from_watchlist(row)
        if contract is None or contract["expiry"] <= today.isoformat():
            continue
        symbol = str(row["ticker"]).upper()
        strategy, legs = contract["strategy"], contract["legs"]
        variants = paper.DEBIT_VARIANTS if strategy in paper.DEBIT_STRATEGIES else ("",)
        wanted = [v for v in variants if (symbol, strategy, v) not in entered]
        if not wanted:
            continue
        prices = quotes.quotes(symbol, contract["expiry"], legs)
        open_cash = paper.fill(legs, prices, opening=True)
        risk = None if open_cash is None else paper.max_loss(strategy, legs, open_cash)
        if risk is None:
            missed += 1
            print(f"[INFO] {symbol} {strategy}: no usable quote, not entered")
            continue
        for variant in wanted:
            store.add_trade(
                {
                    "source_date": latest,
                    "week_of": monday.isoformat(),
                    "underlying_price": row.get("price"),
                    "fee": fee,
                    "symbol": symbol,
                    "strategy": strategy,
                    "variant": variant,
                    "published": symbol in picked,
                    "expiry": contract["expiry"],
                    "legs": legs,
                    "opened_on": today.isoformat(),
                    "open_cash": open_cash,
                    "open_mid": paper.mid_fill(legs, prices, opening=True),
                    "max_loss": risk,
                }
            )
            entered.add((symbol, strategy, variant))
            opened += 1
    return opened, missed


def weekdays_between(start: date, end: date) -> int:
    """Weekdays after ``start`` up to and including ``end`` (holidays are counted)."""
    days = (start + timedelta(days=i) for i in range(1, (end - start).days + 1))
    return sum(1 for day in days if day.weekday() < 5)


def blocked(trade: dict, today: date) -> bool:
    """True when this earlier daily trade stops a new one for its stock and strategy."""
    if trade["status"] == "open" or str(trade["source_date"]) == today.isoformat():
        return True
    closed_on = trade.get("closed_on")
    if not closed_on:
        return False
    return weekdays_between(date.fromisoformat(str(closed_on)[:10]), today) <= COOLDOWN_DAYS


def enter_daily(store, quotes, today: date, fee: float = FEE_PER_CONTRACT) -> tuple[int, int]:
    """Open a daily paper trade for each contract of today's list. Returns ``(opened, missed)``."""
    day = today.isoformat()
    watchlist = store.get("weekly_watchlist", select="*", date=f"like.{day}*", order="ticker")
    picks = {
        str(r["symbol"]).upper(): r
        for r in store.get(
            "daily_picks",
            select="symbol,daily_score,day_status,wait_reason",
            pick_date=f"eq.{day}",
            order="symbol",
        )
    }
    if not picks:
        print("[INFO] no daily picks for today; nothing to enter")
        return 0, 0
    have = store.get(
        "paper_trades",
        select="source_date,symbol,strategy,variant,status,closed_on",
        order="id",
    )
    entered = {(r["symbol"], r["strategy"], r["variant"]) for r in have if blocked(r, today)}
    opened = missed = 0
    for row in watchlist:
        contract = paper.contract_from_watchlist(row)
        if contract is None or contract["expiry"] <= day:
            continue
        symbol = str(row["ticker"]).upper()
        strategy, legs = contract["strategy"], contract["legs"]
        variants = paper.DEBIT_VARIANTS if strategy in paper.DEBIT_STRATEGIES else ("",)
        wanted = [v for v in variants if (symbol, strategy, v) not in entered]
        if not wanted:
            continue
        prices = quotes.quotes(symbol, contract["expiry"], legs)
        open_cash = paper.fill(legs, prices, opening=True)
        risk = None if open_cash is None else paper.max_loss(strategy, legs, open_cash)
        if risk is None:
            missed += 1
            print(f"[INFO] {symbol} {strategy}: no usable quote, not entered")
            continue
        pick = picks.get(symbol, {})
        for variant in wanted:
            store.add_trade(
                {
                    "source_date": day,
                    "pick_date": day,
                    "underlying_price": row.get("price"),
                    "fee": fee,
                    "symbol": symbol,
                    "strategy": strategy,
                    "variant": variant,
                    "published": symbol in picks,
                    "expiry": contract["expiry"],
                    "legs": legs,
                    "opened_on": day,
                    "open_cash": open_cash,
                    "open_mid": paper.mid_fill(legs, prices, opening=True),
                    "max_loss": risk,
                    "daily_score": pick.get("daily_score"),
                    "day_status": pick.get("day_status"),
                    "wait_reason": pick.get("wait_reason"),
                }
            )
            entered.add((symbol, strategy, variant))
            opened += 1
    return opened, missed


def record_closes(
    store, quotes, today: date, picks_table: str = "weekly_picks", period: str = "week_of"
) -> int:
    """Save recent share closes for every recommended symbol, and the close on each passed expiry
    of a paper trade. Returns the number of rows saved."""
    trades = store.get("paper_trades", select="symbol,expiry", order="id")
    picks = store.get(
        picks_table,
        select="symbol",
        order="symbol",
        **{period: f"gte.{(today - timedelta(days=HISTORY_DAYS)).isoformat()}"},
    )
    symbols = {str(r["symbol"]).upper() for r in [*trades, *picks]}
    expired: dict[str, set[date]] = {}
    for trade in trades:
        day = date.fromisoformat(str(trade["expiry"])[:10])
        if day < today:
            expired.setdefault(trade["symbol"], set()).add(day)
    saved = 0
    for symbol in sorted(symbols):
        bars = quotes.closes(symbol)
        keep = {bar[0]: bar for bar in bars[-5:]}
        keep.update({bar[0]: bar for bar in bars if bar[2]})
        for day in expired.get(symbol, ()):
            found = [bar for bar in bars if bar[0] == day] or quotes.closes(symbol, day)
            keep.update({bar[0]: bar for bar in found})
        rows = [
            {
                "symbol": symbol,
                "as_of": day.isoformat(),
                "close": round(close, 4),
                "split_ratio": split or None,
            }
            for day, close, split in keep.values()
        ]
        if rows:
            store.add_closes(rows)
            saved += len(rows)
    return saved


def market_open(now: datetime) -> bool:
    local = now.astimezone(NEW_YORK)
    return local.weekday() < 5 and OPEN_FROM <= local.time() <= OPEN_UNTIL


def run(store, quotes, now: datetime, daily: bool = False) -> int:
    if not market_open(now):
        print("The market is closed; nothing to do.")
        return 0
    today = now.astimezone(NEW_YORK).date()
    if not quotes.traded_on(today):
        print("No trading today (holiday); nothing to do.")
        return 0
    closed, unpriced = check_open(store, quotes, today)
    if daily:
        opened, missed = enter_daily(store, quotes, today)
        saved = record_closes(store, quotes, today, "daily_picks", "pick_date")
    else:
        opened, missed = enter_new(store, quotes, today)
        saved = record_closes(store, quotes, today)
    print(f"Saved {saved} share prices.")
    print(f"Closed {closed}, unpriced {unpriced}, opened {opened}, not entered {missed}.")
    return 0


def main() -> int:
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("SUPABASE_URL and SUPABASE_KEY are required", file=sys.stderr)
        return 1
    daily = "--daily" in sys.argv[1:]
    with httpx.Client(timeout=30) as client:
        store = Store(client, DAILY_TABLES if daily else None)
        return run(store, YahooQuotes(), datetime.now(timezone.utc), daily)


if __name__ == "__main__":
    raise SystemExit(main())
