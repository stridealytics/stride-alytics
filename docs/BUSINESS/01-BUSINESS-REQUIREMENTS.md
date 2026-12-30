# StrideAlytics — Business Requirements

**Product:** StrideAlytics: Stock and Options Trading System. Rules-based analysis and decision support; it does not place orders.

> **SCOPE (2026-11-14):** Personal use only. There is no PRO plan, pricing, billing, multi-user or RIA support. Free tiers are the default, and paid APIs or services may be added later if needed. The **mobile** app is deferred until further confirmation.

## 1. Document Purpose

This document translates the StrideAlytics Stock and Options Trading System (SOTS) Build Guide (`requirements/Business/stock-and-options-trading-system-build-guide.docx`) into formal business requirements, product vision, user personas, platform phases, and high-level acceptance criteria. It is the authoritative reference for developers, product managers, and stakeholders building the web app, mobile app, backend API, and platform operations.

## 2. Important Disclaimer

StrideAlytics is an analytics and decision-support tool. It does not constitute financial advice. All rules and thresholds are configurable defaults. Users must paper-trade and backtest before deploying real capital. Consult a licensed financial professional before trading.

## 3. Product Vision

StrideAlytics is a stock and options trading system (analysis and decision support, with options selling as the primary strategy) for personal use by an individual trader managing $50K–$150K+ in capital. It provides a systematic, rules-driven decision framework that replaces discretionary judgment with quantitative risk gates, regime-aware allocation, and automated trade scoring.

The platform operationalizes the Adaptive Dual-Layer Engine — a Conservative/Base layer and a Growth layer — across all market regimes, enforcing hard capital gates that prevent emotional or impulsive trade decisions.

The user interface follows a **hub-and-spoke architecture**: the Home screen serves as a command center featuring four core sections — Exit Alerts & Recommendations, Top Weekly Picks, Active Holdings & Trade Alerts, and Strategy Design Matrix. Each core section provides a summary view on the Home screen with a "View Full Screen" link that navigates to a dedicated, in-depth analysis page. All other tools, analytics, and dashboards are accessible via a collapsible "Tools & Analytics" sidebar section, keeping the Home screen clean and focused.

## 4. Strategic Objectives

- Codify the full SOTS rule set into production software: settings, DNT filters, regime scoring, sizing, exit logic.
- Provide real-time portfolio Greeks monitoring with hard gate enforcement.
- Surface regime-aware weekly trade picks ranked by Expected Value (EV).
- Replace manual spreadsheet workflows with a scalable, API-driven web and mobile platform.
- Target an annual return objective of 40–75% with controlled risk and regime-aware exposure.
- Support complete audit trail: all trades, blocked signals, and settings changes are logged.
- Run on free-tier services by default ($0 per month). Paid APIs or services may be added later, only when a free tier can't meet a real need.

## 5. Primary Users

- **Individual Trader**
  - Self-directed options seller, $50K–$150K capital.
  - Key needs: regime dashboard, weekly picks, position sizing, exit alerts.
- **Paper Trader**
  - The same user, learning the system before deploying real capital.
  - Key needs: full platform access, simulated P&L, explicitly no broker integration required.

## 6. Platform Phases

- **Phase 0 — Skeleton**
  - Watchlist, option chain, active/closed trades, signal log, change log.
  - Timeline: Days 1–5.
- **Phase 1 — Core Risk Layer**
  - Regime score, heat dashboard, position sizing calculator.
  - Timeline: Weeks 1–2.
- **Phase 2 — Scenario & Assignment**
  - Scenario stress testing, assignment risk model.
  - Timeline: Weeks 3–6.
- **Phase 3 — Signal Quality**
  - EV scoring, correlation matrix, backtesting analytics.
  - Timeline: Months 1–3.
- **Phase 4 — Automation & Scale**
  - Broker API, streaming data, smart rolling engine.
  - Timeline: Months 3–6.

## 7. Core Platform Capabilities

### 7.1 Home Screen — Core Sections

- **Exit Alerts & Recommendations** — Real-time alerts for positions approaching assignment risk, profit targets, or regime-triggered exits. Includes severity filtering, action buttons (Roll, Close, Hedge), and history.
- **Top Weekly Picks** — Regime-aware weekly trade recommendations ranked by Expected Value (EV). Shows strategy, strike, credit, PoP, and DNT status.
- **Top Daily Picks** — A fifth card, shown when daily picks exist: the best trades to enter today, from the same screen (BR-140 to BR-145).
- **Active Holdings & Trade Alerts** — Enriched active positions view with per-position alert status (Normal, Watch, Warning, Critical), suggested actions, Greeks monitoring, and margin health.
- **Strategy Design Matrix** — Interactive grid of option strategies × regime states (Defensive, Normal, Growth) showing availability, layer compatibility, band fit, and gate status for each cell.

### 7.2 Additional Tools & Analytics

- Options screener with multi-dimensional filters and DNT gating.
- Greeks calculator and risk analytics engine.
- Portfolio and trade tracking with P&L and exit alerts.
- Regime scoring engine with manual override.
- Weekly picks recommendations and EV ranking.
- Immutable signal and change logs for audit.
- Position sizing calculator with configurable risk budgets.
- Scenario simulation and stress-testing engine.
- Heat Dashboard with market health, risk gauges, and trend indicators.
- Signal log for immutable rule-based decision records.
- Watchlist management with symbol groups and quick search.
- Option chain viewer with strike, bid/ask, Greeks, and probability metrics.

## 8. Business Metrics

- Free-tier usage against limits (database size, Actions minutes, data API calls)
- Pipeline success rate and data freshness
- Realized P&L against the rules-based picks (monthly EV calibration)

## 9. Offering

A single free personal-use offering with all features available to the one user:

- Options screener with DNT gating
- Greeks calculator
- Portfolio and trade tracking
- Market regime summary
- Weekly picks and alerts (delivered in-app and via Slack or Discord webhook)
- Web access

## 10. User Experience Requirements

- Analytics-first design with data density and actionable insight.
- Dark mode default with optional light mode.
- Gate-forward interface: CLEAR TO TRADE / BLOCKED status prominent.
- Mobile-first workflows for dashboard review, alerts, and trade entry.
- No ambiguous states: every metric shows current value, limit, and status.
- Consistent UI across web and mobile.
- Fast and intuitive onboarding.
- **Home screen displays exactly 4 core sections** — Exit Alerts & Recommendations, Top Weekly Picks, Active Holdings & Trade Alerts, and Strategy Design Matrix — arranged in a 2×2 grid below a row of three summary metric cards (Portfolio Value, Total P&L, Options Buying Power). Each core section card shows summary data with a "View Full Screen" link. All other features are accessed via a collapsible "Tools & Analytics" sidebar section that is open by default.

## 11. Compliance and Security Requirements

- JWT-based authentication for protected resources.
- Row-Level Security (RLS) in database for user isolation.
- Secure token storage in frontend and mobile.
- HTTPS/TLS for all API communications.
- Audit logging for settings changes and blocked trades.
- Disclaimer display on first login and in settings.

## 12. Weekly and Monthly Workflows

### Daily Pre-market Workflow

- Verify Master Gate status.
- Review Regime Score and mode.
- Review exit alerts and take action.
- Refresh watchlist data and regime inputs.
- Confirm heat dashboard metrics are within gates.

### Trade Entry Workflow

- Review Weekly Picks and select candidates.
- Pre-fill sizing calculator with symbol and layer.
- Confirm strategy parameters and gate checks.
- Verify final approved contracts.
- Add trade and confirm active trade updates.
- Validate Heat Dashboard refresh.

### Weekly Review Workflow

- Run scenario simulations.
- Review recommended actions and weekly picks.
- Inspect performance analytics.
- Log change rationale and gate performance.

### Monthly Review Workflow

- Export closed trades for audit.
- Calibrate EV score against realized P&L.
- Review and tune risk settings.
- Analyze signal log frequency and rule effectiveness.
