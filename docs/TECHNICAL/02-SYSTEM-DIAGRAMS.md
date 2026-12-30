# StrideAlytics: System Diagrams

Drawn from the code on 2026-12-29. Edit the `.mmd` file in [diagrams/](diagrams/) and copy it here.

The AI review has its own diagrams in [docs/AI/DESIGN.md](../AI/DESIGN.md).

## 1. System architecture

Who talks to what.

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

## 2. Functional map

How a user moves from idea to trade to review.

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
    home --> today
    today --> analyze
    today -. "tracked apart" .-> paper
    today -. "second opinion" .-> ai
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

## 3. Backend layers

Dependencies point down: endpoints use services and domain rules; domain code is pure.

Source: [backend-layers.mmd](diagrams/backend-layers.mmd)

```mermaid
flowchart TB
    req["HTTP request"] --> mw["Middleware: auth, errors"]
    mw --> ep["api/v1/endpoints + schemas"]
    ep --> svc["services: orchestration and external data"]
    ep --> dom["domain: pure rules and formulas"]
    svc --> dom
    ep --> repo["repositories"]
    svc --> repo
    repo --> models["models"]
    models --> db[("PostgreSQL, or SQLite in tests")]
    svc --> ext["Yahoo, Supabase Auth, Gemini"]
    shared["scheduler scripts"] -. "reuse the same rules" .-> dom
```

## 4. Scheduled data pipeline

All times UTC. The alpha run is started by Supabase pg_cron because GitHub schedules ran late.

Source: [data-pipeline.mmd](diagrams/data-pipeline.mmd)

```mermaid
flowchart TB
    subgraph daily["Weekdays"]
        a["15:30 UTC alpha run"]
        p["17:30 UTC paper tracking"]
        s["15:15 to 20:15 UTC hourly option snapshots"]
        c["22:00 UTC market close: chains, Greeks, regime, IV"]
    end
    subgraph weekly["Friday 22:00 and Saturday 12:00 UTC"]
        g["generate_picks"]
        r["review_picks (AI)"]
        x["prune_data"]
    end
    subgraph dailypicks["After the alpha run"]
        dg["generate_daily_picks"]
        dr["review_picks --daily (AI)"]
        dp["paper_track --daily"]
    end
    alphaT[("daily_metrics, option_scores, bands, weekly_watchlist")]
    picks[("weekly_picks")]
    paperT[("paper_trades, paper_marks, stock_closes")]
    snap[("option_snapshots")]
    market[("options, market_regime, iv_history")]
    ai[("ai_reviews")]

    a --> alphaT
    alphaT --> g --> picks
    picks --> r --> ai
    alphaT --> p --> paperT
    picks --> p
    picks --> s --> snap
    c --> market
    a --> dg
    alphaT --> dg --> dailyT[("daily_picks, daily_dropped")]
    dailyT --> dr --> dailyAi[("daily_ai_reviews")]
    dailyT --> dp --> dailyPaper[("daily_paper_trades, daily_paper_marks")]
    dailyT --> s
    x -.-> dailyT
    x -.-> dailyAi
    x -. "removes old rows" .-> alphaT
    x -.-> picks
    x -.-> market
    x -.-> ai
```

## 5. Alpha screener pipeline

`alpha/app/main.py`. It never invents data.

Source: [alpha-pipeline.mmd](diagrams/alpha-pipeline.mmd)

```mermaid
flowchart TB
    start["Check settings"] --> load["Load data: Yahoo, else stored rows, else local CSV"]
    load --> ok{"Real data?"}
    ok -- "no" --> fail["Stop and alert. Nothing written"]
    ok -- "yes" --> score["Score options"]
    score --> bands["Assign bands"]
    bands --> strat["Tag strategies"]
    strat --> filt["Daily filters"]
    filt --> watch["Weekly watchlist"]
    watch --> write["Write changes to Supabase"]
    write --> contracts["Choose contracts (live data only)"]
    contracts --> sheets["Google Sheets (only if configured)"]
```

## 6. Ticker analysis

`services/analysis.py`.

Source: [ticker-analysis.mmd](diagrams/ticker-analysis.mmd)

```mermaid
flowchart LR
    req["GET /analysis/{symbol}"] --> data["Price history, profile, events, implied volatility"]
    req --> acct["Settings, equity, regime, open positions"]
    data --> tech["Technicals and relative strength"]
    data --> val["Valuation"]
    data --> vol["Volatility and IV rank"]
    data --> cat["Catalysts"]
    acct --> gate["Gate result"]
    tech --> rec["Strategy recommendations"]
    vol --> rec
    cat --> rec
    acct --> rec
    rec --> out["Analyze page"]
    val --> out
    gate --> out
    out --> legs["Trade legs and ranking, worked out in the browser from the option chain"]
```

## 7. Recording a trade

Every new entry passes the Do-Not-Trade gate unless switched off.

Source: [trade-entry.mmd](diagrams/trade-entry.mmd)

```mermaid
sequenceDiagram
    actor User
    participant App as Web app
    participant API as POST /trades
    participant Gate as Gate rules
    participant DB as Database

    User->>App: Record a trade
    App->>API: Trade details
    API->>DB: Settings, open trades, realized P&L
    alt Back-dated entry
        API->>DB: Note that the gate was skipped
    else New entry
        API->>Gate: Regime, limits, symbol data, correlation
        Note over Gate: Downtrend rules apply even with the gate off
        Gate-->>API: Pass, or reasons
    end
    alt Blocked
        API->>DB: Signal log
        API-->>App: 409 with every reason
    else Allowed
        API->>DB: Save the trade
        API-->>App: 201
    end
```

## 8. Paper tracking

BR-121: `domain/paper.py` and `paper_track.py`. Daily picks use the same rules in their own tables (BR-144).

Source: [paper-tracking.mmd](diagrams/paper-tracking.mmd)

```mermaid
flowchart TB
    run["Weekday run while New York is open"] --> check["Price every open paper trade"]
    check --> rule{"Exit rule met?"}
    rule -- "credit: target half the credit, stop at twice" --> close["Close and record"]
    rule -- "debit: target 50% or 75% of max profit, stop at half" --> close
    rule -- "21 days to expiry" --> close
    rule -- "no" --> keep["Keep open"]
    run --> enter["Open trades for the last watchlist before this week"]
    enter --> quotes{"Quotes available?"}
    quotes -- "yes" --> open["Sell at bid, buy at ask"]
    quotes -- "no" --> later["Try again next run"]
    close --> report["Recommendation History and Paper Results"]
```

## 9. Sign-in

Development also accepts stub `dev:` tokens.

Source: [auth-flow.mmd](diagrams/auth-flow.mmd)

```mermaid
sequenceDiagram
    actor User
    participant App as Web app
    participant API as Backend
    participant SB as Supabase Auth

    User->>App: Email and password
    App->>API: POST /auth/login
    API->>SB: Sign in
    SB-->>API: Access and refresh tokens
    API-->>App: Tokens
    App->>API: Request with the access token
    API->>API: Verify signature (shared secret or published keys)
    API-->>App: Data for that user
    App->>API: POST /auth/refresh when the token expires
```

## 10. Data model

Main relations of the application tables. Market, alpha and log tables stand alone; `ai_reviews` keeps a pick id without a foreign key.

Source: [data-model.mmd](diagrams/data-model.mmd)

```mermaid
erDiagram
    users ||--o{ portfolios : owns
    portfolios ||--o{ trades : holds
    users ||--o{ trades : records
    users ||--|| user_settings : has
    users ||--o{ watchlists : has
    watchlists ||--o{ watchlist_items : contains
    users ||--o{ symbol_flags : sets
    users ||--o{ scenarios : saves
    users ||--o{ alert_acks : acknowledges
    trades ||--o{ alert_acks : "raised for"
    paper_trades ||--o{ paper_marks : "priced by"
    weekly_picks ||--o{ ai_reviews : "reviewed in"
    daily_paper_trades ||--o{ daily_paper_marks : "priced by"
    daily_picks ||--o{ daily_ai_reviews : "reviewed in"
```

## 11. Build, deploy and operations

`.github/workflows/`.

Source: [deployment.mmd](diagrams/deployment.mmd)

```mermaid
flowchart LR
    dev["Push or pull request to develop or main"] --> ci["CI: backend, frontend, alpha, database, scheduler"]
    dev --> be["backend-ci-cd (backend changes)"]
    dev --> fe["frontend-ci-cd (frontend changes)"]
    be --> render["Render deploy hook"]
    fe --> vercel["Vercel deploy"]
    main["Push to main with database changes, or manual run"] --> mig["database-migrate"]
    mig --> supa[("Supabase")]
    sun["Sunday 06:00 UTC"] --> backup["database-backup"]
    supa --> backup
    six["Every 6 hours"] --> health["health-check"]
    health --> render
```

## 12. Daily picks

BR-140 to BR-145: `domain/daily.py` and `generate_daily_picks.py`, run by `daily-picks.yml`.

Source: [daily-picks.mmd](diagrams/daily-picks.mmd)

```mermaid
flowchart TB
    alpha["Alpha daily screen"] --> fresh{"Trading day and today's data?"}
    fresh -- "no" --> stop["Publish nothing"]
    fresh -- "yes" --> build["Contracts for every screened ticker"]
    prev["Previous published day"] --> score
    build --> score["Daily Score and Wait flags"]
    score --> rank["Top 30, at most 3 per sector in the top 10"]
    rank --> save[("daily_picks, daily_dropped")]
    save --> slack["Slack: top 5 new picks"]
    save --> ai["AI review of the top 10 (advisory)"]
    save --> paper["Paper tracking"]
    save --> page["Daily Picks page and Home card"]
    paper --> report["History and Paper Results: Daily"]
```
