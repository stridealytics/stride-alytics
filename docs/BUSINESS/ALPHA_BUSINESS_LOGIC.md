# Alpha_Business_Logic.md
### Complete Business Logic Specification for the Alpha Stock and Options Screening Pipeline  
### Includes Mermaid Architecture & Logic Diagrams

---

# 0. Mermaid System Architecture Diagram

```mermaid
flowchart TD
    A[Data APIs<br/>Polygon / yfinance / FMP] --> B[Python Engine<br/>app/main.py]
    B --> C[Option Score Logic]
    B --> D[Band Classification]
    B --> E[Daily Filters]
    B --> F[Weekly Watchlist]
    B --> G[Supabase DB]

    G --> H[Streamlit Dashboard]
    B --> I[Google Sheets<br/>Screener / Watchlist]

    J[GitHub Actions<br/>Daily Automation] --> B
    J --> G
    J --> I
```

---

# 1. Overview

Alpha is a fully automated, rules‑driven stock and options screening pipeline that:

- Scores tickers  
- Classifies risk  
- Filters daily candidates  
- Builds weekly watchlists  
- Generates strategy tags  
- Selects trades  
- Logs trades  
- Stores historical data  
- Visualizes everything in Streamlit  
- Automates daily updates via GitHub Actions  

This document defines the business logic layer — the rules and decisions that govern Alpha.

---

# 2. Data Ingestion Logic

Alpha ingests market, options, and fundamentals data from:

- Polygon (options chain, OI, bid/ask)  
- yfinance (IV, HV, earnings, price)  
- FMP (fundamentals)  

### Required Fields

```
Price
Avg Volume (Shares)
Option Volume
Max OI (Near Exp)
Bid-Ask Spread %
IV 30d
IV Rank (1y)
HV 30d
ATR
Trend (20/50/200 EMA)
Next Earnings Date
Short Interest %
Sector
Revenue Growth (YoY)
Debt/Equity
Quality Score (1–5)
```

### Business Rules

- All numeric fields must be validated and coerced to numeric.  
- Earnings date must be parsed into a real date.  
- Missing values → excluded from scoring.  
- Data stored daily in Supabase (`daily_metrics`).

---

# 3. Option Score Logic (0–9)

Alpha computes a 9‑point score based on liquidity, volatility, fundamentals, and risk.

### Scoring Rules

| Condition | Points |
|----------|--------|
| Option Volume > 2000 | +1 |
| Max OI > 500 | +1 |
| Bid‑Ask Spread < 8% | +1 |
| IV 30d > 0.25 | +1 |
| IV Rank ≥ 40 | +1 |
| ATR/Price < 4% | +1 |
| Earnings > 14 days away | +1 |
| Short Interest < 15% | +1 |
| Quality Score ≥ 3 | +1 |

### Non-scoring Flags (Flags column)
In addition to the score, `compute_option_score` outputs a **Flags** column with informational signals that do not affect the score but are visible in the dashboard and pipeline output:

| Flag | Condition | Meaning |
|------|-----------|---------|
| High Vol/OI | Option Volume / Max OI > 2× | Unusual buying activity — not a blocker, but signals elevated market interest |

Missing scoring inputs are listed in the **Data Gaps** column.

### Purpose
Higher score = safer, more liquid, more predictable underlying.

---

# 4. Band Classification Logic (A–E)

| Band | Score | Meaning |
|------|--------|---------|
| A | 8–9 | Safest, most liquid, best for premium selling |
| B | 6–7 | Good candidates, stable |
| C | 4–5 | Medium risk |
| D | 2–3 | High risk |
| E | 0–1 | Avoid |

### Market Cap Gate (BR-019 extension)
When the data source provides a **Market Cap** column, bands are capped to prevent small-cap volatility from reaching the premium-selling tier:

| Market Cap | Maximum band allowed |
|-----------|---------------------|
| > $10 B | A (unrestricted) |
| $5 B – $10 B | C (scores that earn A/B are capped at C) |
| < $5 B | D (scores that earn A/B/C are capped at D) |

When market cap data is absent the score-only band is kept (graceful degradation).

### Layer Assignment (Base / Growth)
- **Base layer** (bands A/B, score ≥ 6): larger, more liquid names. DTE preferred window: 45–60 days.
- **Growth layer** (bands C/D, score 4–5): smaller or higher-volatility names. DTE preferred window: 30–45 days.

### Purpose
- Band A/B → weekly watchlist (Base layer)
- Band C → conditional trades (blocked in a DEFENSIVE regime by the backend gate); Growth layer
- Band D/E → excluded from selling premium  
- Enforcement: `apply_daily_filters` keeps only bands A–C; the backend gate (BR-024) rejects band E always and band D unless `allow_band_d` is set  

---

# 5. Daily Filter Logic

Daily candidates must pass all filters:

### Liquidity Filters
- Option Volume ≥ 2000  
- Max OI ≥ 500  
- Bid‑Ask Spread ≤ 8%  

### Risk Filters
- Earnings > 14 days away  
- Short Interest < 15%  

---

# 6. Volatility Logic

### Volatility Bias
```
IV Rank ≥ 50 → Sell premium
IV Rank ≤ 30 → Buy premium
Else → Neutral
```

### IV vs HV Logic
```
IV > HV → Options expensive → Selling better
IV < HV → Options cheap → Buying better
IV ≈ HV → Neutral
```

---

# 7. Trend Logic (20/50/200 EMA)

Trend categories:

```
Bullish → Price above 20, 50, 200 EMA
Bearish → Price below 20, 50, 200 EMA
Range → Mixed signals
```

"Range" means the price is above some of the 20/50/200 EMAs and below others.

---

# 8. Weekly Watchlist Logic

A call pick is always a **call credit spread** (BR-111): alpha buys a call about $5 above the short strike, and the credit is net of it. With no quoted higher call the pick has no contract. A "Bull Put Spread only" pick is a **put credit spread** in the same way: alpha buys a put about $5 below the short strike, and with no quoted lower put there is no contract. During a market block the backend marks picks that break BR-110–117; strategy tags themselves are unchanged.

### Inclusion Rules
- Option Score ≥ 5  
- Earnings > 14 days  
- Band A/B preferred (Base layer); Band C conditional (Growth layer)
- Trend + Volatility must align  

### Strategy Tag Logic

Tags are assigned at run time and are **regime-aware**. When the market regime is `DEFENSIVE`, aggressive undefined-risk strategies are replaced with defined-risk alternatives or a hold signal (BR-103/BR-104).

| IV Rank | Trend | Normal Tag | DEFENSIVE Tag |
|--------|--------|-----------|---------------|
| ≥ 50 | Bullish | Short Put / Bull Put Spread | Short Put / Bull Put Spread |
| ≥ 50 | Bearish | Bear Call Spread / Iron Condor | Bear Call Spread |
| ≥ 50 | Range | Iron Condor | Bull Put Spread only |
| ≤ 30 | Bullish | Bull Call Debit Spread / Call Calendar | Bull Call Debit Spread / Call Calendar |
| ≤ 30 | Bearish | Bear Put Debit Spread / Put Calendar | Bear Put Debit Spread / Put Calendar |
| ≤ 30 | Range | Straddle / Strangle / Calendar | Wait — market is DEFENSIVE |
| 30–50 | Range | Iron Condor / Butterfly | Bull Put Spread only |
| 30–50 | Trend | No Clear Setup (no trade) | Wait — market is DEFENSIVE |
| Any | Any | (IV Rank unknown) | Wait — market is DEFENSIVE |

---

# 9. Trade Selection Logic

When no option passes the delta, spread and open-interest limits, the pick has no contract and its note
names the closest option and the limits it failed (for example "open interest 420 (needs 500)"). The limits
are not relaxed: it is information for the reader, not a pick. A sold call is named only if a higher call
is quoted to limit its loss (BR-111). Nothing is named when no allowed expiry ends before earnings.

### Trade Selection Rules
- Choose 1–3 trades per day  
- Only from Daily Candidates  
- Prefer Band A/B  
- Avoid tickers with:
  - News  
  - Earnings  
  - High ATR  
  - High Short Interest  

### Trade Entry Requirements
- Spread width appropriate  
- Credit/debit meets minimum threshold  
- Probability of profit acceptable  
- Risk/reward balanced  

---

### Weekly Pick Contract (`app/screener/pick_contract.py`)
Picks tagged as premium selling get one short contract. The preferred DTE window is **layer-aware**:

| Item | Base layer (score ≥ 6, bands A/B) | Growth layer (score 4–5, bands C/D) |
|------|-----------------------------------|--------------------------------------|
| Contract | Short put or short call | Short put or short call |
| Delta | 0.10 to 0.18 (closest to 0.14 wins) | 0.10 to 0.18 (same) |
| Preferred expiry | 45–60 DTE | 30–45 DTE |
| Allowed fallback | 28–65 DTE | 28–65 DTE |
| Liquidity | Spread ≤ 10%, OI ≥ 500 | Spread ≤ 10%, OI ≥ 500 |
| Entry | Credit at mid price | Credit at mid price |
| Target | Buy back at 50% of the credit | Buy back at 50% of the credit |
| Stop | Loss of 100% of the credit | Loss of 100% of the credit |

Layer is derived at pick time from Option Score when no explicit Layer column is present (score ≥ 6 → base; < 6 → growth).

| Publishing | `generate_picks.py` publishes up to 30 picks: a chosen contract first, then liquid before thin, then option score, then IV rank. Sector label is included from the watchlist row. A spread above 15% is left out; above 10% or option volume under 2,000 is marked "thin liquidity" |

Debit and neutral tags, stock picks, and tickers with no passing contract stay blank with a reason.
A short call has no defined maximum loss; the stop does not protect against an overnight gap.

---

# 10. Trade Logging Logic

Each trade must include:

```
Date
Ticker
Strategy
Entry strikes
Expiry
Credit/debit
Reason (IV Rank, trend, earnings distance)
Exit plan (profit target, max loss, time stop)
```

---

# 11. Supabase Backend Logic

| Table | Purpose |
|-------|---------|
| daily_metrics | Raw daily data |
| option_scores | Score history |
| bands | Band history |
| signals | Buy/sell premium signals |
| trades | Trade log |
| audit_log | System events |

---

# 12. Streamlit Dashboard Logic

Streamlit displays:

- Screener  
- Bands  
- IV vs HV charts  
- Trend charts  
- Trade log  
- P&L curves  
- Weekly Watchlist  

---

# 13. Automation Logic (GitHub Actions)

Runs on weekdays during the options session, scheduled for 15:30 UTC (10:30 AM EST / 11:30 AM EDT):

1. Pull fresh data  
2. Compute scores  
3. Compute bands  
4. Apply filters  
5. Update Supabase  
6. Update Sheets  
7. Refresh Streamlit  

---

# 14. Mermaid Business Logic Flow Diagram

```mermaid
flowchart LR
    A[Raw Market Data] --> B[Data Validation]
    B --> C[Option Score Calculation]
    C --> D[Band Assignment]
    D --> E[Daily Filters]
    E --> F[Daily Candidates]

    D --> G[Weekly Watchlist Logic]
    G --> H[Weekly Watchlist]

    F --> I[Trade Selection]
    I --> J[Trade Logging]

    C --> K[Supabase Storage]
    D --> K
    E --> K
    J --> K

    K --> L[Streamlit Dashboard]
```

---

# Final Summary

Alpha is a rules‑driven, automated stock and options screening pipeline that:

- Scores tickers  
- Classifies risk  
- Filters daily candidates  
- Builds weekly watchlists  
- Selects trades  
- Logs trades  
- Stores history  
- Visualizes everything  
- Automates daily updates  

This file is the complete business logic layer powering the entire Alpha platform.