"""
Record each tracked ticker's at-the-money implied volatility, so IV Rank can be worked out later.

Scheduled: Mon-Fri after the US close (see .github/workflows/market-close.yml).

Tracked tickers: the ticker universe, everything on a watchlist and every open trade. Uses the same
fetch as the backend's ticker analysis, so stored and live values are comparable. A ticker without a
two-sided option quote is skipped, never estimated; the job FAILS if fewer than half are recorded.
"""

import os
import sys
import time

import httpx
from dotenv import load_dotenv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "backend"))
from app.services.analysis_data import YahooAnalysisData  # noqa: E402

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
PAUSE_SECONDS = 0.3  # Yahoo is unofficial and rate-limits
SOURCES = (
    ("ticker_universe", "ticker", {}),
    ("watchlist_items", "symbol", {}),
    ("trades", "symbol", {"exit_price": "is.null"}),
)


def _headers(prefer: str | None = None) -> dict[str, str]:
    headers = {"apikey": SUPABASE_KEY or "", "Authorization": f"Bearer {SUPABASE_KEY}"}
    if prefer:
        headers["Prefer"] = prefer
    return headers


def normalize(symbols: list[str]) -> list[str]:
    """The form the analysis uses: upper-case, hyphen for share classes, no duplicates."""
    return sorted({s.strip().upper().replace(".", "-") for s in symbols if s and s.strip()})


def tracked_tickers() -> list[str]:
    found: list[str] = []
    for table, column, filters in SOURCES:
        resp = httpx.get(
            f"{SUPABASE_URL}/rest/v1/{table}",
            params={"select": column, **filters},
            headers=_headers(),
            timeout=30,
        )
        resp.raise_for_status()
        found += [row[column] for row in resp.json()]
    return normalize(found)


def collect(tickers: list[str], data: YahooAnalysisData, pause: float = PAUSE_SECONDS) -> list[dict]:
    rows: list[dict] = []
    for ticker in tickers:
        try:
            bars = data.history(ticker)
            iv = data.atm_iv(ticker, bars.closes[-1]) if bars else None
        except Exception as exc:  # one bad ticker must not stop the rest
            print(f"{ticker}: {exc}")
            iv = None
        if iv is not None:
            rows.append(
                {
                    "ticker": ticker,
                    # The last trading day, so a holiday run rewrites that day's row.
                    "as_of": bars.last_date.isoformat(),
                    "atm_iv": round(iv.implied_vol, 4),
                    "dte": iv.dte,
                }
            )
        time.sleep(pause)
    return rows


def store(rows: list[dict]) -> None:
    resp = httpx.post(
        f"{SUPABASE_URL}/rest/v1/iv_history",
        params={"on_conflict": "ticker,as_of"},
        headers=_headers("resolution=merge-duplicates"),
        json=rows,
        timeout=30,
    )
    resp.raise_for_status()


def main() -> int:
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("SUPABASE_URL and SUPABASE_KEY are required", file=sys.stderr)
        return 1
    tickers = tracked_tickers()
    rows = collect(tickers, YahooAnalysisData())
    if rows:
        store(rows)
    print(f"Recorded implied volatility for {len(rows)} of {len(tickers)} tickers.")
    if tickers and len(rows) < len(tickers) / 2:
        print("Fewer than half had a usable option quote.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
