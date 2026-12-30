# StrideAlytics: System Overview

> **Scope:** personal use on free tiers. The mobile app, PRO plan and billing are deferred or removed.
> Last checked against the code: 2026-12-29.

## 1. What it is

A rules-based system for analysing stocks and selling options: it screens a ticker universe, publishes
weekly picks with a chosen contract, analyses single tickers, gates new trades with Do-Not-Trade rules,
watches open positions and paper-tracks its own picks. An optional AI layer gives a second opinion and
changes nothing ([AI documentation](../AI/README.md)). No orders are sent to a broker.

## 2. Parts

| Part | Folder | Technology | Runs on |
|---|---|---|---|
| Web app | `frontend/` | React 19, Vite, TailwindCSS 4, React Query, Zustand | Vercel |
| API | `backend/` | FastAPI, SQLAlchemy, Python 3.12 | Render |
| Screener pipeline and dashboard | `alpha/` | Python, pandas, Streamlit | GitHub Actions; dashboard separately |
| Scheduled jobs | `scheduler/` | Python scripts | GitHub Actions |
| Database and sign-in | `database/` | Supabase PostgreSQL, Auth, RLS, pg_cron | Supabase |
| Second web app | `next-app/` | Next.js | See `next-app/AGENTS.md` |
| Mobile (deferred) | `mobile/` | Expo, React Native | Not deployed |

Source: [system-architecture.mmd](diagrams/system-architecture.mmd)

```mermaid
flowchart TB
    user(["User"])
    subgraph web["Frontend (Vercel)"]
        spa["React + Vite app"]
    end
    subgraph api["Backend (Render)"]
        routes["FastAPI /api/v1"]
    end
    subgraph db["Supabase"]
        pg[("PostgreSQL")]
        auth["Auth"]
        cron["pg_cron"]
    end
    subgraph gha["GitHub Actions"]
        alpha["Alpha screener"]
        jobs["Scheduler jobs"]
    end
    yahoo["Yahoo Finance"]
    gemini["Gemini (optional)"]
    chat["Slack or Discord alerts"]
    dash["Streamlit dashboard"]

    user --> spa
    spa -- "REST with JWT" --> routes
    spa -. "sign in" .-> auth
    routes -- "sign in, verify token" --> auth
    routes --> pg
    routes -- "live prices and chains" --> yahoo
    routes -. "AI review" .-> gemini
    routes -- "run a job" --> gha
    cron -- "starts daily run" --> alpha
    alpha --> yahoo
    alpha --> pg
    jobs --> yahoo
    jobs --> pg
    jobs -. "AI review" .-> gemini
    jobs --> chat
    alpha --> chat
    dash --> pg
```

## 3. Functionality

Source: [functional-map.mmd](diagrams/functional-map.mmd)

```mermaid
flowchart LR
    home["Home dashboard"]
    subgraph find["Find ideas"]
        picks["Weekly Picks"]
        today["Daily Picks"]
        analyze["Analyze Ticker"]
        screener["Screener"]
        matrix["Strategy Matrix and Guide"]
        watch["Watchlist"]
        chain["Option Chain and Greeks"]
    end
    subgraph decide["Decide and enter"]
        regime["Regime"]
        sizing["Position Sizing"]
        scen["Scenarios"]
        gate["Do-Not-Trade gate"]
    end
    subgraph manage["Manage"]
        port["Portfolio and trades"]
        exits["Exit Alerts"]
        heat["Heat Dashboard"]
    end
    subgraph learn["Review"]
        history["Recommendation History"]
        paper["Paper Results"]
        log["Signal Log"]
    end
    ai["AI view (advisory)"]
    settings["Settings"]

    home --> picks
    home --> exits
    home --> port
    picks --> analyze
    watch --> analyze
    screener --> analyze
    matrix --> screener
    analyze --> sizing
    sizing --> gate
    regime --> gate
    gate --> port
    port --> exits
    port --> heat
    picks -. "tracked" .-> paper
    paper --> history
    gate -. "decisions" .-> log
    picks -. "second opinion" .-> ai
    settings -. "limits" .-> gate
```

| Page | What it does |
|---|---|
| Home | Portfolio value, P&L, alerts, top picks |
| Weekly Picks | The screener's picks with contract, rank and news flag; advisory AI view of the top 10 |
| Daily Picks | Each trading day's picks with Daily Score and Wait flags, kept apart from the weekly list |
| Analyze Ticker | Technicals, valuation, volatility, catalysts, gate result and suggested trades |
| Screener, Option Chain, Greeks | Filter option contracts, view chains, calculate Greeks |
| Strategy Matrix, Strategy Guide | Strategies by market regime, and how each works |
| Regime | 0 to 100 market score and state |
| Position Sizing, Scenarios | Contracts that fit the risk limits; stress tests |
| Portfolio | Trades, holdings, band usage, export |
| Exit Alerts, Heat Dashboard | What needs action; concentration of risk |
| Watchlist | Saved symbols with news flags |
| Paper Results, Recommendation History | How the screener's picks would have done |
| Signal Log | Gate and regime decisions, audit trail |
| Settings | Account size, limits, regime weights, gate on or off |

Requirements are in [04-APPLICATION-REQUIREMENTS](../BUSINESS/04-APPLICATION-REQUIREMENTS.md), their status
in [05-IMPLEMENTATION-STATUS](../BUSINESS/05-IMPLEMENTATION-STATUS.md).

## 4. API

| Area | Endpoints (under `/api/v1`) |
|---|---|
| auth | `POST /auth/login`, `POST /auth/signup`, `POST /auth/refresh`, `GET /auth/me` |
| market | `GET /market/tickers` |
| screener | `POST /screener/run`, `GET /screener/limits` |
| greeks | `POST /greeks/calculate` |
| regime | `GET /regime/score`, `GET /regime/history`, `GET /regime/{symbol}` |
| portfolio | `GET /portfolio`, `POST /portfolio`, `GET /portfolio/bands`, `GET /portfolio/risk`, `GET /portfolio/{portfolio_id}`, `PATCH /portfolio/{portfolio_id}`, `DELETE /portfolio/{portfolio_id}` |
| trades | `GET /trades`, `GET /trades/export.csv`, `GET /trades/{portfolio_id}`, `POST /trades`, `PATCH /trades/{trade_id}`, `POST /trades/{trade_id}/close` |
| watchlists | `GET /watchlists`, `POST /watchlists`, `GET /watchlists/{watchlist_id}`, `DELETE /watchlists/{watchlist_id}`, `POST /watchlists/{watchlist_id}/symbols`, `DELETE /watchlists/{watchlist_id}/symbols/{symbol}`, `GET /watchlists/{watchlist_id}/export.csv` |
| settings | `GET /settings/thresholds`, `GET /settings`, `PUT /settings`, `POST /settings/disclaimer` |
| logs | `GET /logs/signals`, `GET /logs/audit`, `GET /logs/audit.csv` |
| gate | `GET /gate`, `POST /gate/check` |
| sizing | `POST /sizing/calculate` |
| symbols | `GET /symbols/names`, `GET /symbols/flags`, `PUT /symbols/{symbol}/flag` |
| alerts | `GET /alerts/exits`, `POST /alerts/ack`, `GET /alerts/acks` |
| picks | `GET /picks`, `GET /picks/{pick_id}` |
| paper | `GET /paper/report`, `GET /paper/history` |
| pipeline | `POST /pipeline/trigger/{job}` |
| dashboard | `GET /dashboard/summary` |
| scenarios | `POST /scenarios/run`, `GET /scenarios`, `POST /scenarios`, `DELETE /scenarios/{scenario_id}` |
| strategy-matrix | `GET /strategy-matrix` |
| options | `GET /options/chain` |
| analytics | `GET /analytics/ev-calibration` |
| analysis | `GET /analysis/{symbol}` |
| ai | `GET /ai/top-picks`, `POST /ai/top-picks` |

## 5. Where rules live

| Decision | Single place |
|---|---|
| What becomes a pick | `alpha/app/screener/`; `generate_picks.py` only copies it |
| Entry gate, downtrend rules, sizing, alerts, paper exits | `backend/app/domain/` |
| Strategy recommendation | `backend/app/domain/recommend.py` |
| Trade legs and their ranking on Analyze | `frontend/src/utils/pickTrade.ts`, `rankTrades.ts` |
| AI opinion (advisory) | `backend/app/ai/` |

## 6. Security

Supabase Auth tokens verified by the backend; row-level security in the database; secrets only in
environment variables and GitHub secrets. There is no API rate limiting.

## 7. Read next

[System diagrams](02-SYSTEM-DIAGRAMS.md), [folder structure](03-FOLDER-STRUCTURE.md), [layers](LAYERS/),
[AI layer](../AI/README.md), [local setup](../../LOCAL-DEV-SETUP.md).
