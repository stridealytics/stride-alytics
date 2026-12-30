"""
Publish today's picks (BR-140 to BR-143). Runs right after alpha's daily run
(.github/workflows/daily-picks.yml).

It copies alpha's watchlist of today into ``daily_picks``, using the same pick builder as the weekly
job, and adds the daily layer: the move since the previous published day, a score, wait flags and
the list order (backend/app/domain/daily.py). It reads and writes no weekly table.

A published day is never changed: a re-run only fills in a contract that was missing. Days without
trading are skipped. ``--dry-run`` prints the list and writes nothing.
"""

import os
import sys
from datetime import date, datetime, timezone

import httpx
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "backend"))
import generate_picks as weekly  # noqa: E402
from app.domain import daily, downtrend  # noqa: E402
from paper_track import NEW_YORK, YahooQuotes  # noqa: E402

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
SLACK_WEBHOOK = os.getenv("SLACK_WEBHOOK", "")
SLACK_TOP = 5


class Store:
    """The Supabase tables this job reads and writes (service-role key)."""

    def __init__(self, client: httpx.Client):
        self.client = client

    def _request(self, method: str, table: str, **kwargs):
        headers = {"apikey": SUPABASE_KEY or "", "Authorization": f"Bearer {SUPABASE_KEY}"}
        resp = self.client.request(
            method, f"{SUPABASE_URL}/rest/v1/{table}", headers=headers, **kwargs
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

    def published(self, day: str) -> list[dict]:
        return self.get("daily_picks", select="*", pick_date=f"eq.{day}", order="daily_rank")

    def previous_day(self, day: str) -> str | None:
        rows = self._request(
            "GET",
            "daily_picks",
            params={
                "select": "pick_date",
                "pick_date": f"lt.{day}",
                "order": "pick_date.desc",
                "limit": 1,
            },
        )
        return str(rows[0]["pick_date"])[:10] if rows else None

    def metrics(self, day: str) -> dict[str, dict]:
        """``{SYMBOL: metrics}`` alpha stored for ``day``."""
        rows = self.get(
            "daily_metrics",
            select="ticker,price,iv_30d,trend,strategy",
            date=f"like.{day}*",
            order="ticker",
        )
        return {str(r["ticker"]).upper(): r for r in rows}

    def add(self, table: str, rows: list[dict]) -> None:
        self._request("POST", table, json=rows)

    def fill_contract(self, day: str, symbol: str, fields: dict) -> None:
        self._request(
            "PATCH",
            "daily_picks",
            params={
                "pick_date": f"eq.{day}",
                "symbol": f"eq.{symbol}",
                "strike": "is.null",
                "spread": "is.null",
            },
            json=fields,
        )


def has_contract(pick: dict) -> bool:
    return pick.get("strike") is not None or bool(pick.get("spread"))


def build(
    rows: list[dict],
    day: str,
    liquidity: dict[str, dict],
    previous_day: str | None = None,
    previous_metrics: dict[str, dict] | None = None,
    previous_picks: list[dict] | None = None,
    top_n: int = daily.TOP_N,
) -> tuple[list[dict], list[dict]]:
    """``(picks, dropped)`` for ``day`` from alpha's watchlist rows."""
    previous_metrics = previous_metrics or {}
    listed = {str(p["symbol"]).upper(): p for p in previous_picks or []}
    by_symbol = {str(r["ticker"]).upper(): r for r in rows if r.get("ticker")}
    # Every usable row is built first, so today's score decides which are kept.
    candidates = []
    for pick in weekly.build_picks(rows, day, limit=len(rows), liquidity=liquidity):
        symbol = pick["symbol"]
        del pick["week_of"]
        candidates.append(
            {
                **pick,
                "pick_date": day,
                "compared_to": previous_day,
                **daily.assess(
                    by_symbol[symbol], previous_metrics.get(symbol), listed.get(symbol)
                ),
            }
        )
    picks = daily.order(candidates, top_n)
    kept = {p["symbol"] for p in picks}
    usable = {p["symbol"] for p in candidates}
    dropped = [
        {
            "pick_date": day,
            "symbol": symbol,
            "reason": "ranked_out" if symbol in usable else "screen",
        }
        for symbol in sorted(listed)
        if symbol not in kept
    ]
    # A bulk insert needs the same keys on every row.
    keys = {key for pick in picks for key in pick}
    return [{key: pick.get(key) for key in keys} for pick in picks], dropped


def backfill_contracts(store, day: str, have: list[dict], picks: list[dict]) -> int:
    """Add a contract to published picks that have none. Never replaces one."""
    empty = {str(p["symbol"]).upper() for p in have if not has_contract(p)}
    updated = 0
    for pick in picks:
        if pick["symbol"] not in empty or not has_contract(pick):
            continue
        store.fill_contract(
            day, pick["symbol"], {k: pick[k] for k in weekly.CONTRACT_COLUMNS if k in pick}
        )
        updated += 1
    return updated


def market_block(closes: list[float] | None) -> str | None:
    """The market mode, or None when SPY's history could not be read."""
    return downtrend.market_mode(closes)


def tradable(pick: dict, mode: str | None, today: date) -> bool:
    """False when the market block rules the pick out (BR-117)."""
    if mode == downtrend.NORMAL:
        return True
    if mode != downtrend.DOWNTREND or pick.get("spread"):
        return False
    candidate = downtrend.Candidate(
        symbol=pick["symbol"],
        trade_type=pick["side"],
        direction="long" if pick["side"] == "stock" else "short",
        strike=pick.get("strike"),
        long_strike=pick.get("long_strike"),
        expiry=date.fromisoformat(pick["expiry"]) if pick.get("expiry") else None,
        credit=pick.get("entry_price"),
        delta=pick.get("delta"),
        strategy=str(pick.get("rationale") or "").split(";")[0],
    )
    return not downtrend.entry_reasons(mode, candidate, today)


def summary(picks: list[dict], mode: str | None, day: str) -> str:
    """The Slack message: the best new picks that may be traded."""
    new = [p for p in picks if p["day_status"] == "new"]
    best = [p for p in new if not p["wait_reason"] and tradable(p, mode, date.fromisoformat(day))]
    lines = [f"Daily Picks, {day}: {len(picks)} picks, {len(new)} new."]
    if mode != downtrend.NORMAL:
        lines.append("The market block is on, so picks it rules out are not listed.")
    for i, pick in enumerate(best[:SLACK_TOP], 1):
        strategy = str(pick["rationale"]).split(";")[0]
        line = f"{i}. {pick['symbol']}  {strategy}  Score {pick['daily_score']}"
        spread = pick.get("spread")
        if spread:
            line += f"  Net {spread['net']:.2f}  Expires {spread['expiry']}"
        elif pick.get("strike") is not None:
            line += f"  Credit {pick['entry_price']:.2f}  Expires {pick['expiry']}"
        lines.append(line)
    if not best:
        lines.append("No new pick to enter today.")
    return "\n".join(lines)


def notify(client: httpx.Client, text: str) -> None:
    """Best effort: a Slack failure never fails publishing."""
    if not SLACK_WEBHOOK:
        return
    try:
        client.post(SLACK_WEBHOOK, json={"text": text}).raise_for_status()
    except httpx.HTTPError as exc:
        print(f"[WARNING] Slack summary not sent: {type(exc).__name__}")


def run(store, client, quotes, now: datetime, dry_run: bool = False) -> int:
    today = now.astimezone(NEW_YORK).date()
    if not quotes.traded_on(today):
        print("No trading today; no daily picks.")
        return 0
    day, rows = weekly.fetch_latest_watchlist(client)
    weekly.check_fresh(day, today, max_age_days=0)

    previous = store.previous_day(day)
    picks, dropped = build(
        rows,
        day,
        weekly.fetch_liquidity(client, day),
        previous,
        store.metrics(previous) if previous else {},
        store.published(previous) if previous else [],
    )
    if not picks:
        print("alpha's list has no usable rows (needs a ticker and a price)")
        return 1
    if not any(has_contract(p) for p in picks):
        print("No pick has a contract; did alpha's contract step fail? Nothing published.")
        return 1

    have = store.published(day)
    if dry_run:
        print(f"Dry run for {day}: {len(picks)} picks, {len(dropped)} dropped, {len(have)} stored.")
        for pick in picks:
            print(
                f"  {pick['daily_rank']:>2}. {pick['symbol']:<6} score {pick['daily_score']:>3} "
                f"{pick['day_status']:<6} {pick['wait_reason'] or ''}"
            )
        return 0
    if have:
        filled = backfill_contracts(store, day, have, picks)
        print(f"{day} is already published; added a contract to {filled} picks.")
        return 0

    names = weekly.lookup_company_names([p["symbol"] for p in picks])
    for pick in picks:
        pick["company_name"] = names.get(pick["symbol"])
    store.add("daily_picks", picks)
    if dropped:
        store.add("daily_dropped", dropped)
    print(f"Published {len(picks)} daily picks for {day}; {len(dropped)} dropped.")
    spy = [close for _, close, _ in quotes.closes_for_trend("SPY")]
    notify(client, summary(picks, market_block(spy), day))
    return 0


class Quotes(YahooQuotes):
    def closes_for_trend(self, symbol: str) -> list[tuple[date, float, float]]:
        """Two years of closes, enough for the 200-day average; [] when Yahoo refuses."""
        import yfinance as yf

        try:
            bars = yf.Ticker(symbol).history(period="2y", auto_adjust=False)
        except Exception as exc:  # the summary then treats the market as blocked
            print(f"[INFO] no prices for {symbol}: {exc}")
            return []
        return [(stamp.date(), float(c), 0.0) for stamp, c in bars["Close"].items() if c == c]


def main() -> int:
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("SUPABASE_URL and SUPABASE_KEY are required", file=sys.stderr)
        return 1
    with httpx.Client(timeout=30) as client:
        return run(
            Store(client),
            client,
            Quotes(),
            datetime.now(timezone.utc),
            dry_run="--dry-run" in sys.argv[1:],
        )


if __name__ == "__main__":
    raise SystemExit(main())
