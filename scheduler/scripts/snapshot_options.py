"""
Save option prices for this week's picks, so the app can show the last ones when its own live
request fails. Scheduled: Mon-Fri, hourly while New York is open
(see .github/workflows/option-snapshots.yml).

Only real Yahoo prices are saved. Outside market hours and on holidays the run does nothing, so the
last prices of the session are kept.
"""

import os
import sys
from datetime import date, datetime, timedelta, timezone

import httpx
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "backend"))
from paper_track import NEW_YORK, YahooQuotes, market_open  # noqa: E402

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
KEEP_DAYS = 7


class Store:
    """The Supabase tables this job reads and writes (service-role key)."""

    def __init__(self, client: httpx.Client):
        self.client = client

    def _request(self, method: str, table: str, prefer: str | None = None, **kwargs):
        headers = {"apikey": SUPABASE_KEY or "", "Authorization": f"Bearer {SUPABASE_KEY}"}
        if prefer:
            headers["Prefer"] = prefer
        resp = self.client.request(
            method, f"{SUPABASE_URL}/rest/v1/{table}", headers=headers, **kwargs
        )
        resp.raise_for_status()
        return resp.json() if method == "GET" else None

    def picks(self, since: date) -> list[dict]:
        return self._request(
            "GET",
            "weekly_picks",
            params={"select": "symbol,expiry,week_of", "week_of": f"gte.{since.isoformat()}"},
        )

    def daily_picks(self, since: date) -> list[dict]:
        return self._request(
            "GET",
            "daily_picks",
            params={"select": "symbol,expiry,pick_date", "pick_date": f"gte.{since.isoformat()}"},
        )

    def save(self, rows: list[dict]) -> None:
        self._request(
            "POST",
            "option_snapshots",
            prefer="resolution=merge-duplicates",
            params={"on_conflict": "symbol,expiry"},
            json=rows,
        )

    def prune(self, today: date, cutoff: datetime) -> None:
        for column, value in (("expiry", today.isoformat()), ("fetched_at", cutoff.isoformat())):
            self._request("DELETE", "option_snapshots", params={column: f"lt.{value}"})


def load_chain(symbol: str, expiry: str | None):
    from app.services.screener import load_chain as live_chain

    return live_chain(symbol, expiry)


def latest_picks(store, today: date) -> dict[str, str | None]:
    """``{symbol: expiry}`` of the newest week's picks."""
    rows = store.picks(today - timedelta(days=14))
    if not rows:
        return {}
    week = max(str(r["week_of"]) for r in rows)
    return {
        str(r["symbol"]).upper(): str(r["expiry"])[:10] if r.get("expiry") else None
        for r in rows
        if str(r["week_of"]) == week
    }


def latest_daily_picks(store, today: date) -> dict[str, str | None]:
    """``{symbol: expiry}`` of the newest day's picks; {} when they cannot be read."""
    try:
        rows = store.daily_picks(today - timedelta(days=7))
    except httpx.HTTPError as exc:  # for example, migration 026 is not applied yet
        print(f"[INFO] no daily picks read: {type(exc).__name__}")
        return {}
    if not rows:
        return {}
    day = max(str(r["pick_date"]) for r in rows)
    return {
        str(r["symbol"]).upper(): str(r["expiry"])[:10] if r.get("expiry") else None
        for r in rows
        if str(r["pick_date"]) == day
    }


def run(store, quotes, now: datetime, load=load_chain) -> int:
    if not market_open(now):
        print("The market is closed; the last saved prices are kept.")
        return 0
    today = now.astimezone(NEW_YORK).date()
    if not quotes.traded_on(today):
        print("No trading today (holiday); the last saved prices are kept.")
        return 0

    weekly = latest_picks(store, today)
    # Weekly tickers first. A ticker on both lists is loaded once unless the expiries differ.
    wanted = [(s, e) for s, e in sorted(weekly.items())]
    wanted += [
        (s, e)
        for s, e in sorted(latest_daily_picks(store, today).items())
        if weekly.get(s, "") != e
    ]
    saved = 0
    for symbol, expiry in wanted:
        try:
            spot, contracts, source = load(symbol, expiry)
            if source != "live":
                print(f"[INFO] {symbol}: no live prices, kept what was saved")
                continue
            by_expiry: dict[str, list[dict]] = {}
            for contract in contracts:
                by_expiry.setdefault(contract["expiry"], []).append(contract)
            store.save(
                [
                    {
                        "symbol": symbol,
                        "expiry": day,
                        "spot": round(spot, 4),
                        "contracts": rows,
                        "fetched_at": now.isoformat(),
                    }
                    for day, rows in by_expiry.items()
                ]
            )
            saved += 1
        except Exception as exc:  # one bad ticker must not stop the rest
            print(f"[WARNING] {symbol}: not saved: {exc}")

    store.prune(today, now - timedelta(days=KEEP_DAYS))
    print(f"Saved prices for {saved} of {len(wanted)} picked tickers.")
    return 1 if wanted and not saved else 0


def main() -> int:
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("SUPABASE_URL and SUPABASE_KEY are required", file=sys.stderr)
        return 1
    with httpx.Client(timeout=60) as client:
        return run(Store(client), YahooQuotes(), datetime.now(timezone.utc))


if __name__ == "__main__":
    raise SystemExit(main())
