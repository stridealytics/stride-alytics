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

### Purpose
- Band A/B → weekly watchlist  
- Band C → conditional trades (blocked in a DEFENSIVE regime by the backend gate)  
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

---

# 8. Weekly Watchlist Logic

### Inclusion Rules
- Option Score ≥ 6  
- Earnings > 14 days  
- Band A/B preferred  
- Trend + Volatility must align  

### Strategy Tag Logic

| IV Rank | Trend | Strategy |
|--------|--------|----------|
| ≥ 50 | Bullish | Short Put / Bull Put Spread |
| ≥ 50 | Bearish | Bear Call Spread / Iron Condor |
| ≥ 50 | Range | Iron Condor / Short Strangle |
| ≤ 30 | Bullish | Call Debit Spread / Calendar |
| ≤ 30 | Bearish | Put Debit Spread / Calendar |
| ≤ 30 | Range | Straddle / Strangle |
| 30–50 | Range | Iron Condor / Butterfly |
| 30–50 | Trend | Directional Spread |

---

# 9. Trade Selection Logic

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
Picks tagged as premium selling get one short contract, using the Base layer:

| Item | Rule |
|------|------|
| Contract | Short put ("Short Put / Bull Put Spread") or short call ("Bear Call Spread / Iron Condor") |
| Delta and expiry | Delta 0.10 to 0.18. Expiry 45 to 60 days preferred; when no contract passes there, 28 to 65 days is allowed (monthly expiries are 28 to 35 days apart). Delta closest to 0.14 wins |
| Liquidity | Bid/ask spread 10% or less, open interest 500 or more |
| Entry | Credit at the mid price |
| Target | Buy back at 50% of the credit |
| Stop | Loss of 100% of the credit (buy back at twice the credit) |
| Expected value | Chance of profit = 1 - delta |
| Publishing | `generate_picks.py` publishes up to 30 picks: a chosen contract first, then liquid before thin, then option score, then IV rank. A spread above 15% is left out; above 10% or option volume under 2,000 is marked "thin liquidity" |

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