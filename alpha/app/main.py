"""
Alpha — StrideAlytics Stock and Options Screening Pipeline.

Orchestrates: load data (DB or CSV) → score options → compute bands → apply filters →
generate watchlist → insert into Supabase → push to Google Sheets.

Failure policy
--------------
* No real data (Supabase empty for today AND no CSV): the run FAILS. Built-in demo
  rows are used only if explicitly allowed (``ALLOW_SAMPLE_DATA=1``) and are never
  written to Supabase or Google Sheets.
* A Supabase write failure FAILS the run (non-zero exit + alert).
* A Google Sheets failure is reported as an alert but does not fail the run.
* ``SLACK_WEBHOOK_URL`` / ``DISCORD_WEBHOOK_URL`` receive failure/warning alerts.
"""

import os
import sys
import time

import pandas as pd

from app.utils.load_data import load_from_supabase, load_local_csv
from app.preflight import check_environment
from app.utils.notify import send_alert
from app.screener.compute_option_score import compute_option_score
from app.screener.apply_filters import apply_daily_filters
from app.screener.weekly_watchlist import weekly_watchlist, compute_strategy_for_all
from app.screener.band_pipeline import compute_bands
from app.screener.pick_contract import select_contracts
from app.database.insert_daily import save_contracts, sync_day
from app.database.safety import dry_run
from app.sheets.push_to_sheets import push_to_sheet

# Warn when the CSV fallback is older than this many days (its values would be
# stamped with today's date even though they are old).
MAX_CSV_AGE_DAYS = int(os.getenv("MAX_CSV_AGE_DAYS", "3"))
# Alert when more than this percent of live-fetched tickers came back without option data.
MAX_MISSING_OPTIONS_PCT = 20

CSV_COLUMNS = [
    "Ticker",
    "Price",
    "Avg Volume (Shares)",
    "Option Volume",
    "Max OI (Near Exp)",
    "Bid-Ask Spread %",
    "IV 30d",
    "IV Rank (1y)",
    "HV 30d",
    "ATR",
    "Next Earnings Date",
    "Short Interest %",
    "Revenue Growth (YoY)",
    "Debt/Equity",
    "Quality Score (1-5)",
    "Trend (Above/Below 20/50/200 EMA)",
    "Sector",
]


class NoDataError(RuntimeError):
    """No real input data was available for today's run."""


def _sample_data() -> pd.DataFrame:
    """Demo rows for local experiments. NOT market data; earnings dates are relative to today."""

    def soon(days: int) -> str:
        return (pd.Timestamp.today() + pd.Timedelta(days=days)).strftime("%Y-%m-%d")

    rows = [
        ["AAPL", 190.50, 45000000, 5000, 1200, 3.5, 0.35, 65, 0.25, 2.5, soon(40), 1.2, 0.12, 1.3, 5,
         "Above 20, 50, 200 (Bullish)", "Technology"],
        ["MSFT", 330.25, 25000000, 3500, 800, 2.0, 0.28, 45, 0.22, 4.2, soon(50), 0.8, 0.18, 0.4, 5,
         "Above 20, 50, 200 (Bullish)", "Technology"],
        ["GOOGL", 140.80, 18000000, 4200, 600, 4.5, 0.32, 55, 0.30, 3.8, soon(60), 1.0, 0.08, 0.2, 4,
         "Above 20, Below 50, Above 200", "Technology"],
        ["TSLA", 250.40, 90000000, 15000, 2500, 6.0, 0.65, 80, 0.55, 12.0, soon(35), 2.5, -0.05, 0.8, 3,
         "Below 20, 50, 200 (Bearish)", "Consumer Cyclical"],
        ["NVDA", 850.30, 45000000, 8500, 1800, 3.0, 0.45, 70, 0.38, 15.0, soon(45), 1.5, 0.55, 0.1, 5,
         "Above 20, 50, 200 (Bullish)", "Technology"],
    ]  # fmt: skip
    df = pd.DataFrame(rows, columns=CSV_COLUMNS)
    df["Next Earnings Date"] = pd.to_datetime(df["Next Earnings Date"])
    return df


def _load_data(allow_sample: bool) -> tuple[str, pd.DataFrame]:
    """Return ``(source, df)`` with source in {'live', 'supabase', 'csv', 'sample'}."""
    if os.getenv("INGEST_LIVE") == "1":
        print("Fetching fresh data from yfinance (INGEST_LIVE=1)...")
        try:
            from app.ingest import run_ingestion_pipeline

            df = run_ingestion_pipeline()
            if not df.empty:
                return "live", df
            print("[WARNING] Live fetch returned no rows; falling back.")
        except Exception as e:
            print(f"[WARNING] Live fetch failed ({e}); falling back.")
            send_alert(f"Alpha: live fetch failed ({e}); using stored data instead.")

    print("Loading data from Supabase...")
    df = load_from_supabase()
    if not df.empty:
        return "supabase", df

    print("No data in Supabase for today, trying local CSV...")
    df = load_local_csv()
    if not df.empty:
        path = df.attrs.get("source_path")
        if path and os.path.exists(path):
            age_days = (time.time() - os.path.getmtime(path)) / 86400
            if age_days > MAX_CSV_AGE_DAYS and os.getenv("INGEST_LIVE") == "1":
                # Live ingestion is the real source. An old file stamped as today's data would
                # silently replace it, so fail the run instead (the alert comes from main()).
                raise NoDataError(
                    f"Live fetch failed and {path} is {age_days:.0f} days old (limit "
                    f"{MAX_CSV_AGE_DAYS}); refusing to store it as today's data."
                )
            if age_days > MAX_CSV_AGE_DAYS:
                msg = (
                    f"[WARNING] {path} is {age_days:.0f} days old; today's run will stamp its "
                    "values with today's date. Refresh the CSV or wire up ingestion."
                )
                print(msg)
                send_alert(f"Alpha: CSV fallback is stale ({age_days:.0f} days old).")
        return "csv", df

    if allow_sample:
        print("[WARNING] No real data found; using built-in SAMPLE data (will not be saved).")
        return "sample", _sample_data()

    raise NoDataError(
        "No input data: Supabase has no rows for today and no raw_screener.csv was found. "
        "Refusing to fabricate data. (Set ALLOW_SAMPLE_DATA=1 for a local demo run.)"
    )


def _warn_missing_options(df: pd.DataFrame) -> None:
    """Alert when Yahoo gave prices but no option data for many tickers (e.g. partial throttling).

    The run goes on: the rows are real, but their liquidity is unknown.
    """
    missing = int(df["Option Volume"].isna().sum())
    missing_pct = missing / len(df) * 100
    if missing_pct <= MAX_MISSING_OPTIONS_PCT:
        return
    msg = f"{missing} of {len(df)} tickers ({missing_pct:.0f}%) have no option data."
    print(f"[WARNING] {msg}")
    send_alert(f"Alpha: {msg}")


def _after_load(df: pd.DataFrame) -> None:
    """Bookkeeping after a successful write: fill each ticker's sector once, then protect the
    data. Failures here are warnings; the data itself is already written."""
    try:
        from app.database import safety, universe

        if safety.dry_run():
            print("[INFO] Dry run: sectors and the protection flag were not touched.")
            return
        if "Sector" in df.columns:
            sectors = dict(zip(df["Ticker"].astype(str).str.upper(), df["Sector"]))
            filled = universe.fill_sectors({t: s for t, s in sectors.items() if isinstance(s, str)})
            if filled:
                print(f"Stored the sector for {filled} new ticker(s).")
        if "Company Name" in df.columns:
            names = dict(zip(df["Ticker"].astype(str).str.upper(), df["Company Name"]))
            named = universe.fill_company_names(
                {t: n for t, n in names.items() if isinstance(n, str)}
            )
            if named:
                print(f"Stored the company name for {named} ticker(s).")
        if universe.active_tickers() and safety.mark_loaded():
            print("[INFO] Initial load complete: bulk deletes are now blocked.")
    except Exception as e:  # noqa: BLE001
        print(f"[WARNING] Could not update the universe bookkeeping ({e}). Is the schema applied?")


def _fetch_regime_state() -> str | None:
    """Return the latest regime state string (e.g. ``"DEFENSIVE"``) from Supabase, or None.

    Queries the market_regime_scores table if present. Failures are non-fatal so the pipeline
    still runs without regime data when the table is missing or the query fails.
    """
    try:
        from app.database.supabase_client import get_supabase_client

        client = get_supabase_client()
        result = (
            client.table("market_regime_scores")
            .select("state")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        rows = result.data or []
        if rows and isinstance(rows[0], dict):
            return str(rows[0].get("state") or "").upper() or None
    except Exception as e:  # noqa: BLE001
        print(f"[INFO] Could not fetch regime state ({e}); strategy tags won't be regime-adjusted.")
    return None


def _add_contracts(weekly: pd.DataFrame) -> None:
    """Choose each pick's contract. Failures are warnings; the day's data is already written."""
    try:
        contracts = select_contracts(weekly)
        chosen = sum(
            c["contract_strike"] is not None or c.get("contract_spread") is not None
            for c in contracts.values()
        )
        print(f"Chose a contract for {chosen} of {len(contracts)} watchlist ticker(s).")
        if not dry_run():
            save_contracts(contracts)
    except Exception as e:  # noqa: BLE001
        print(
            f"[WARNING] Could not store the pick contracts ({e}). Are migrations 019 and 021 applied?"
        )
        send_alert(f"Alpha: pick contracts not stored: {e}")


def run_system(allow_sample: bool | None = None) -> None:
    """Run the full daily option screening pipeline. Raises on failure."""
    if allow_sample is None:
        allow_sample = os.getenv("ALLOW_SAMPLE_DATA") == "1"

    check = check_environment(allow_sample=allow_sample)
    for note in check.notes:
        print(f"[INFO] {note}")
    if not check.ok:
        raise RuntimeError("Setup incomplete:\n  - " + "\n  - ".join(check.errors))

    # 1. Load raw data — Supabase first, then CSV, then (opt-in only) sample data
    source, df = _load_data(allow_sample)
    print(f"Loaded {len(df)} rows from {source}")
    # Yahoo can refuse every option request while prices still load. Storing that day would
    # publish rows with no liquidity data, so stop here and leave the previous day in place.
    if source == "live" and ("Option Volume" not in df.columns or df["Option Volume"].isna().all()):
        raise NoDataError(
            f"Yahoo returned no option data for any of {len(df)} tickers; nothing was written. "
            "Re-run the workflow later."
        )
    if source == "live":
        _warn_missing_options(df)

    # 2. Score options
    print("\nScoring options...")
    df_scored = compute_option_score(df)

    # 3. Compute bands
    print("Computing bands...")
    df_bands = compute_bands(df_scored)

    # 4. Compute strategy for all tickers (needed for option_scores table)
    print("Computing strategy tags...")
    regime_state = _fetch_regime_state()
    if regime_state:
        print(f"[INFO] Regime state: {regime_state} — strategy tags adjusted for regime.")
    df_bands = compute_strategy_for_all(df_bands, regime_state)

    # 5. Apply daily filters
    print("Applying daily filters...")
    daily = apply_daily_filters(df_bands)

    # 6. Generate weekly watchlist
    print("Generating weekly watchlist...")
    weekly = weekly_watchlist(df_bands, regime_state)

    if df_bands.empty:
        raise NoDataError("Pipeline produced no rows after scoring.")

    if source == "sample":
        print("Sample data: skipping Supabase and Google Sheets writes.")
        return

    # 7. Add and update only what is new or changed. Errors propagate (non-zero exit + alert).
    print("Writing data to Supabase...")
    report = sync_day(df_bands, weekly)
    print(f"Supabase updated: {report}")
    _after_load(df_bands)
    # Live runs only: stored or CSV prices are too old to pick a strike from.
    if source == "live" and not weekly.empty:
        _add_contracts(weekly)

    # 8. Push to Google Sheets (only if configured). Failures alert but don't fail the run.
    if dry_run():
        print("Dry run: Google Sheets not pushed.")
    elif check.skip_sheets:
        print("Google Sheets skipped (placeholder credentials).")
    elif not os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID"):
        print("Google Sheets not configured (GOOGLE_SHEETS_SPREADSHEET_ID unset) — skipping.")
    elif daily.empty:
        print("No candidates passed the daily filters — skipping Google Sheets.")
    else:
        print("Pushing to Google Sheets...")
        try:
            push_to_sheet(df_bands, "Screener")
            push_to_sheet(daily, "Daily Candidates")
            push_to_sheet(weekly, "Weekly Watchlist")
        except Exception as e:
            print(f"[WARNING] Google Sheets push failed: {e}")
            send_alert(f"Alpha: Google Sheets push failed: {e}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: returns a non-zero exit code (and alerts) on failure.

    ``--dry-run`` fetches and computes everything but writes nothing (no Supabase, no Sheets).
    """
    argv = sys.argv[1:] if argv is None else argv
    # A print of a character the console cannot encode (emoji on Windows) must never fail a run.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    if "--dry-run" in argv:
        os.environ["ALPHA_DRY_RUN"] = "1"
        print("[INFO] DRY RUN: nothing will be written to Supabase or Google Sheets.")
    try:
        run_system()
    except Exception as e:  # noqa: BLE001 - top-level handler: report everything
        print(f"[ERROR] Alpha daily run failed: {e}")
        send_alert(f"Alpha daily run FAILED: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
