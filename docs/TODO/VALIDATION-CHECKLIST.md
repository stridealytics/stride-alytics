# Validation checklist

Run the relevant checks before deleting an item from [PENDING-WORK.md](PENDING-WORK.md).
Delete a check once the thing it covers is permanently automated in CI.

## Automated (run after any code change)

```bash
# Backend (cd backend)
uv run pytest tests -q          # last known: 382 passed
# Same suite on real PostgreSQL built from database/migrations (throwaway database only; it empties every table):
#   TEST_PG_URL=postgresql://postgres:<pw>@localhost:55432/<db> uv run pytest tests -q
# It refuses a URL equal to DATABASE_URL. last known: 373 passed on PostgreSQL 16 (before the 2026-11-14 live-data fixes)
uv run ruff check .
uv run black --check .
uv run mypy app                 # blocked on this machine (Application Control); run elsewhere

# Frontend (cd frontend)
npm run type-check
npm run lint
npm run build

# Alpha (cd alpha)
uv run pytest tests -q          # last known: 21 passed
uv run ruff check . && uv run black --check .
```

## Manual checks

### V1. Dev-token bypass is closed (Pending 1)
- With `ENVIRONMENT=production` (or unset), `GET /api/v1/auth/me` with `Authorization: Bearer dev-admin-token` returns **401**.
- With `ENVIRONMENT=development` it returns 200.
- A production build (`npm run build`, then preview) shows **no** "Continue as Admin (dev)" button.

### V2. Trades (Pending 3)
- Add two trades, close the second: only the second shows as closed, with the exit price you typed.
- Restart the backend (with `DATABASE_URL` set): the trades are still there. (Without `DATABASE_URL` the backend uses in-memory SQLite and loses them.)

### V3. Migrations 006 and 007 (Pending 2)
- Apply `006_drop_subscription_plan.sql` on a copy or the dev project first.
- `\d users` no longer lists `subscription_plan`; login, portfolios and trades still work.
- Apply `006_drop_subscription_plan_down.sql` once to confirm it restores the column, then re-apply the up migration.

### V4. Real login (Pending 5)
- Sign up and log in through the frontend against the deployed API.
- `GET /api/v1/auth/me` returns 200 with your user id and email; a token with a different audience or a bad signature returns 401.

### V5. Daily workflow (Pending 4)
- Actions → "Daily Option System Run" → Run workflow: the job finishes green and the log shows `Supabase updated: {...}`.
- Temporarily break `SUPABASE_KEY`: the job turns red and a Slack/Discord alert arrives.
- Remove the CSV and the day's rows with `ALLOW_SAMPLE_DATA` unset: the run fails with "No input data" instead of writing demo rows.

### V6. Alpha data in Supabase (Pending 6, 7)
- After a run, each of `daily_metrics`, `option_scores`, `bands` and `weekly_watchlist` has rows for today only once (no duplicates), and `date` looks like `2026-11-14` (no time part).
- Run the pipeline twice in a row: row counts stay the same.

### V7. Streamlit (Pending 8)
- The dashboard shows only the latest day, with the full row count (not capped at 1000).
- Opening the app URL in a private window does not expose the data.

### V8. Data labelling
- Disconnect the network or block Yahoo: the header and Dashboard show "Sample data — not live", and the Screener and Regime pages show the same badge.
- With the network on, the badge is absent and screener rows have non-zero delta/gamma/theta/vega.

### V9. No demo pages
- No page shows a "Demo data" banner or static sample content (all pages are built on real data).
- The sidebar has no link to a deleted page and `/admin` redirects to the home page.

### V10. Frontend session (Pending 10)
- Reload the browser: the sidebar still shows your email and Settings shows your account.
- Leave the app open past token expiry: you are not silently logged out (or you are sent to login cleanly).

### V11. Backup workflow
- Add repo secrets `BACKUP_DATABASE_URL` and `BACKUP_PASSPHRASE`, then Actions → "Database Backup" → Run workflow.
- The job is green and a `db-backup` artifact with a `.sql.gz.gpg` file appears.
- **Restore test (once):** download it, then `gpg --decrypt <file> | gunzip | psql "<throwaway database URL>"` recreates your tables and rows.
- If the install step fails on the runner (PGDG repo, `postgresql-client-17`), adjust the step; the workflow has not been run yet.

### V12. Health endpoint and schedule
- `GET https://<your-api>/health` returns 200 without a token; Render shows the service as healthy.
- `health-check.yml` is scheduled every 6 hours (Actions → Health Checks → Run workflow works).

### V13. Phase 1 on real PostgreSQL
- **Done on local PostgreSQL 16 (2026-11-14):** migrations 001-010 apply, down files 010-006 roll back and re-apply, smoke test 11/11, full backend suite passes. **Still to do on Supabase itself** (below), where `auth.uid()`, roles and RLS are real.
- Throwaway Supabase project: apply migrations 001–007 (and the 007 down file once, then 007 again).
- `cd backend && SMOKE_DB_URL=<throwaway url> uv run python scripts/smoke_db.py --disposable` prints all checks as PASS, including "UPDATE/DELETE/TRUNCATE on audit_events and signal_log is rejected". (Not yet run: SQLite cannot test the triggers.)
- Deployed API: `DATABASE_URL` is set on Render; add a portfolio and a trade, restart the service, and confirm they are still there.
- A second account cannot see the first account's portfolios, trades, watchlists, settings or logs.
- The Watchlist, Settings and Signal & Audit Log pages work with a real login; Export CSV downloads open correctly in a spreadsheet (a cell starting with `=` shows as text).

### V14. CI
- Push a branch: all jobs (backend, alpha, frontend, database, scheduler) are green. Introduce a failing backend test on a scratch branch to confirm the job now turns red.

### V15. Phase 2: gate, regime and sizing with real data
- Apply migration 008, then open the Regime page: a score appears (not "unavailable"), the history table gains today's row, and a second refresh does not duplicate it.
- Dashboard shows CLEAR TO TRADE or BLOCKED with reasons that match the market (SPY above or below its 200-day average).
- "Check gate" on 10–15 real symbols (for example AAPL, MSFT, SPY, a small cap with weak options): each result's reasons match what you see on the broker (spread, open interest, earnings date, market cap). Note any symbol where data is "could not verify".
- Add a trade dated today that the gate blocks: you get a 409, every reason is shown, no trade appears, and the Signal log has one "blocked" row per reason. Fix the cause (or clear a news flag) and add it again: it saves and the log shows "allowed".
- Tick "News flag" on a symbol, then try to add it: blocked with BR-021; untick: allowed.
- Settings: change band caps / risk % / regime weights; the Sizing page and your live regime score follow.
- Sizing: a Growth trade while the regime is DEFENSIVE is refused; Base is allowed with a halved budget.
- GitHub: run "Generate Market Regime" manually with `SUPABASE_URL`, `SUPABASE_KEY` and `SLACK_WEBHOOK` set: it writes today's row, and a state change posts to Slack.
- Run "Check gate" once **during** market hours and once **after hours**: after hours, bid/ask and open interest are often 0 or missing, which blocks option trades with "could not verify". Note which behaviour you get.
- `GET /portfolio/bands` (the account-wide band usage on the Sizing page) shows exposure rising after you add an open trade with a band and capital at risk.

### V16. Phase 3: alerts, Home hub and pages
- Apply migration 009. Open Exit Alerts with at least one open option trade: P&L, delta, theta and DTE are shown and match your broker (options P&L is now x100; compare one trade by hand).
- Add a short put near the money or deep in the money: a Critical "assignment alarm" appears, the sidebar badge shows the count, and **Acknowledge** clears the badge and the banner. Reload: it stays acknowledged. Close the trade: the history row shows Resolved.
- Open a trade for a symbol with no quote (or run with the data provider down): the position shows a "no market data" warning, and the master gate blocks new trades (BR-011 fail-safe).
- Home shows three cards that agree with Portfolio and Sizing (Portfolio Value = account + realised + unrealised; Options Buying Power = equity - capital at risk) and a 2x2 grid whose "View full screen" links go to the four pages.
- Sidebar: Tools & Analytics starts open, can be collapsed, and is keyboard operable.
- Disclaimer modal: shown on a new account until "I understand"; it does not return after a reload. Settings failing to load does not block the app.
- Weekly Picks: empty until the "Generate Weekly Picks" workflow has run; then each pick's "Check gate" matches Home's gate.
- Daily Picks: empty until the `daily-picks` workflow has run; a second run the same day adds nothing; Weekly Picks are unchanged; "Check Current Price" loads only when pressed.
- Tune check: the alert thresholds are constants (see the Phase 3 assumptions); confirm they fit how you trade.

### V17. Phase 4: risk, scenarios, matrix, chain and charts
- Apply migration 010. With a few open trades in different sectors, open the Heat Dashboard: margin %, net delta, sector bars and band usage agree with Portfolio and Sizing (check one sum by hand). A sector over 25% of equity shows a red bar and a breach line.
- Push capital at risk above 50% of equity (one large `risk_amount`): the master gate turns BLOCKED with BR-081 and a new trade is refused (409); close it and the gate clears.
- Scenarios: run "Market -10%" on a short put. The change is a loss, "Two weeks pass" is a gain, and a zero shock shows no change. Compare one position with your broker's risk tool. A position with no price is listed as "Not priced", not in the total. Save a scenario, reload, run it from the saved list, delete it.
- Strategy Matrix: the current regime column is highlighted and matches the Regime page; with a blocked gate (for example a falling market) every cell in that column is Blocked; the layer and band filters grey out cells.
- Option Chain: load AAPL and one other symbol; strikes, IV and delta look right against your broker; a delta of -0.25 shows about 75% PoP for the put. After hours, check bid/ask. A synthetic chain shows "Sample data — not live".
- Weekly Picks are ordered by expected value; a pick without a contract shows the share price and the reason instead of target and stop.
- Regime page: the history chart has one point per day with 40 and 70 lines (needs at least two stored days).
- Charts have text alternatives (screen reader: "Regime score over N days, latest ...").

### Live-data results so far (2026-11-14, Saturday, real yfinance, no database)
- Regime: score 72.6 GROWTH (VIX 19.3, IV rank 74.8) in 0.4 s. Gate on 14 symbols: AAPL, MSFT, SPY, QQQ, TSLA, AMD, JPM, XOM, PLTR, SOFI and GME clear; NVDA blocked for earnings on 2026-11-17 (correct); Ford blocked because only a past earnings date was available; an unknown ticker blocked with "could not verify". ETFs skip the market-cap and earnings rules as intended.
- Option liquidity (30-day weekly ATM puts): bid/ask were present (not 0), spreads 1-12%; the OI rule blocked AAPL, SPY and MSFT (see Pending 25).
- Scenarios on real quotes: a short SOFI put and a long AAPL call; signs are right (long call gains with price and vol and loses to time; short put the reverse) and a zero shock changes nothing.
- Sectors: Technology, Financial Services, Energy, "ETF / Index"; an unknown symbol gives None (shown as Unknown).
- Chain: 4 symbols load live with 8 expiries and valid JSON after the fixes in Pending 25.
- Still to do: repeat on a weekday during market hours and pre-market.

### V18. Alpha Sheets push and ingestion (needs your keys)
- Set `GOOGLE_SERVICE_ACCOUNT_JSON` and `GOOGLE_SHEETS_SPREADSHEET_ID` (use a spare spreadsheet), run the alpha pipeline, and check: more than 26 columns and more than 500 rows fit; a cell starting with `=` shows as text; a second, shorter push leaves no old rows.
- Free ingestion: after running the `alter table` lines from `alpha/app/supabase_schema.sql`, run `INGEST_LIVE=1 uv run python app/main.py` with `INGEST_MAX_TICKERS=5` and check `daily_metrics` has `hv_30d`, `iv_30d`, `market_cap` filled and no `nan` text. Test on a market day for option volume and open interest.

### V19. Rule thresholds (migration 011, needs your database)
- Apply `database/migrations/011_rule_thresholds.sql` to a throwaway Postgres first (and its `_down` once), then to Supabase.
- In Settings, set "Widest bid/ask spread" to 5 and save: the gate on a candidate with a 7% spread must now block it; "Reset to defaults" must allow it again.
- Set "Minimum open interest" to 100: the page shows "Looser than the default" and the save returns a warning.
- Open the Signal/Audit log: each save appears as a `settings.update` row with the before and after values.
- Try a value outside its range through the API: it must answer 422 and change nothing.

### V20. Correlation rule and entry EV (migration 012, needs your database and market hours)
- Apply `database/migrations/012_trade_entry_ev.sql` to a throwaway Postgres first (and its `_down` once), then to Supabase.
- Open a short put on one stock, then run the gate check for a close peer (for example two big chip makers, or SPY and QQQ). It should block with BR-013 and name the held symbol; a stock from another sector should pass.
- Turn the internet off for the history source (or use a made-up symbol): a candidate with an open position elsewhere must block with "Data unavailable" (fail-safe).
- Add a short put with a credit, a risk amount, a strike and an expiry: the trade shows an `entry_ev`. Close it; Analytics, EV calibration shows the average expected value and how many trades carry one.

### V21. Load once, then only changes (alpha, needs your Supabase and `INGEST_LIVE=1`)
- First run `uv run python -m app.inspect_target` (read-only) to see which project this is, then `uv run python app/main.py --dry-run` with `INGEST_LIVE=1` to see what would be written.
- Run the `ticker_universe` and `alpha_state` blocks of `alpha/app/supabase_schema.sql` in Supabase (use a throwaway project first).
- First run (`INGEST_LIVE=1 uv run python app/main.py`): `ticker_universe` fills with one row per ticker, the day's four tables fill, and `alpha_state` gets `initial_load_complete = true`.
- Run it again straight away: the log says `Universe sync: {'added': 0, ...}` and every table reports `inserted: 0`; only rows whose values moved show `updated`.
- Remove one ticker from `alpha/universe/*.csv` (or add a new one) and run again: the new ticker gets one row; the dropped one stays in `ticker_universe` with `status = 'removed'`, and its old rows remain.
- Run `uv run python reset_and_run.py`: it must refuse with "the data has been loaded and is protected" and delete nothing.
- Check the next day: new `daily_metrics` rows for the new date, yesterday's rows untouched.

### V22. Downtrend mode (migration 021, needs your database and market hours)
- With SPY below its 200-day average, the Home banner shows either the block (caution) or "Downtrend mode: only call credit spreads".
- Adding a short put, a call with no long strike, or a leveraged inverse ETF is refused, also with gate enforcement off.
- In a confirmed downtrend, a conforming SPY call credit spread is accepted; its capital at risk equals (width - credit) x 100 x quantity.
- The open spread shows net P&L, and alerts at 50% profit, a loss equal to the credit, and 21 days to expiry.

### V23. Expiry before earnings (BR-118, needs live option data)
- Analyze a stock whose earnings are 30–60 days away: the example trades expire at least 5 days before the report, and an amber line says the expiry moved.
- Analyze one with earnings under about 26 days away: no trade is shown, and the message names the date to check again.
- Outside a downtrend, a 7–20 day example may appear with a "Short-term" label; in a downtrend it never does.
- A stock with an ex-dividend date before expiry shows a warning on sold calls.
- After the next weekly run, no contract expires within 5 days of the pick's next earnings date.
- Open an example whose option is thin: the card lists each leg with its numbers, such as "ACME 130P (sold): spread 25% (limit 10%); open interest 180 (minimum 500)".
- When the usual expiry has nothing liquid, the card shows the nearest expiry that does, and says so.
- Open the page when the market is closed: no "liquidity" warning for empty bids; the card says the market is closed.
- A line above the examples names the price source (Yahoo Finance), the delay and the load time.
