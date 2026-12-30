# StrideAlytics — Business Rules

> **SCOPE (2026-11-14):** Personal use only. There is a single user, with no PRO plan, billing or multi-role administration. Free tiers are the default; paid APIs or services may be added later.

## 1. Rule Framework

StrideAlytics centers around executable business rules that enforce safe stock and options trading behavior, gate risk, and support decision transparency. Rules are grouped into:

- Access and security
- Strategy and trade decision rules
- Market regime and risk gating
- Portfolio allocation and position sizing
- Exit and assignment rules
- Audit, logging, and escalation

## 2. Access

- There is a single user, who has full access to every feature. There are no roles, tiers or feature gating by subscription.
- Enforce JWT authentication and session expiration.
- Keep Row-Level Security (RLS) enabled on all tables, even with one user.
- Use a strong password and MFA on the account.

## 3. Secrets

- Service-role keys and API keys stay in environment variables or GitHub secrets, never in client code or the repo.

## 4. Core Decision Rules

### 4.1 Trading Layers

- **Conservative/Base Layer**
  - Core account protection.
  - Primary focus is low drawdown, defined risk, and capital preservation.
  - Typical trade profile: delta 0.10–0.18, DTE 45–60 preferred (28–65 allowed when no contract passes in 45–60), IV Rank > 30, market cap > $10B, margin < 40%.
- **Growth Layer**
  - Discretionary alpha capture.
  - Built with higher allocation tolerance and more aggressive entry criteria.
  - Typical trade profile: delta 0.20–0.30, DTE 30–45, IV Rank > 50, trend strong only.

### 4.2 Rule Sets

- **Base strategy rules** are always enforced for all trades.
- **Growth strategy rules** are enabled only when broader risk gates are satisfied.
- **DNT** (Do Not Trade) rules block trade execution when any disqualifying condition exists.
- **Regime-based rules** adjust allocations and trade eligibility by market state.

## 5. DNT (Do Not Trade) Rules

- **BR-010**: DNT is triggered when the broader market is defined as "down" or risk-on signals are not aligned. When the market is down, §5.1 decides what, if anything, may still be opened.
- **BR-011**: Do not add new positions if any open trade has an active assignment alarm.
- **BR-012**: Halt new trade entry if account equity is below hard guardrail thresholds.
- **BR-013**: DNT is active if key correlations exceed configured risk thresholds.
- **BR-014**: DNT is active while premium decay and underlying volatility misalign with trade objectives.
- **BR-015**: DNT is active when weekly or monthly regime scores deteriorate below baseline.
- **BR-016**: If DNT is active, the platform only permits review mode and closed/existing trade monitoring.
- **BR-017**: Do not trade if spread > 10%.
- **BR-018**: Do not trade if open interest < 500.
- **BR-019**: Do not trade if market cap < $2B. This is the hard floor for all trades. The Conservative/Base layer is stricter and also requires market cap > $10B (§4.1), so a $2B–$10B name can only be a Growth-layer candidate.
- **BR-020**: Do not trade if earnings event is within 14 days.
- **BR-021**: Do not trade if a NewsFlag is present.
- **BR-024**: Risk-tier rule by band (when a band is set on the trade). A (safest) and B (low-risk growth) pass. C (moderate) is blocked in a DEFENSIVE regime. D (speculative) is blocked unless the user sets `allow_band_d` in Settings. E (high risk) is always rejected, with no override. The alpha pipeline applies the same rule: its daily filter keeps only bands A–C.

## 5.1 Downtrend Mode

SPY against its 200-day average puts the market in one of three modes. The numbers below are chosen defaults that have not been backtested. The code is `backend/app/domain/downtrend.py`.

- **BR-110**: Market mode. A close below the average starts **caution**: nothing new may be opened. Three consecutive closes more than 1% below the average confirm a **downtrend**. Three consecutive closes above the average return the market to **normal**. In a confirmed downtrend, a close back above the average counts as caution until the third one.
- **BR-111**: While the block is on (caution or downtrend), no naked calls: a call may be sold only with a higher call bought.
- **BR-112**: While the block is on, no leveraged inverse ETFs.
- **BR-113**: While the block is on, no new bullish trades: short puts (including put credit spreads and cash-secured puts), long calls, long stock, PMCC. The Growth layer is closed in a downtrend.
- **BR-114**: In a downtrend the only new trade allowed is a call credit spread on SPY, QQQ or IWM, 30 to 45 days to expiry, short call delta 0.15 to 0.20, with a net credit below the spread width. A value that cannot be verified blocks the trade.
- **BR-115**: Size in a downtrend. The maximum loss of one trade is at most half the Base layer risk (0.625% of equity by default), and all open call credit spreads together are at most 5% of equity.
- **BR-116**: Call credit spread exits: take profit at 50% of the credit, close when the loss equals the credit, close at 21 days to expiry.
- **BR-117**: Weekly picks, daily picks and analysis ideas that the block rules out stay visible, with their confidence and strategy, marked watch only with the reason. Entering such a trade is still refused.
- **BR-118**: Example trades on the Analyze page and the weekly and daily picks' contracts expire at least 5 calendar days before the next earnings date, with at least 21 days left (alpha: 28). If no expiry fits, no trade is shown and the message says when to check again. A 7–20 day "Short-term" example is allowed instead, but never in a downtrend. An ex-dividend date before expiry adds a warning on sold calls, and a sold call that is already in the money is not shown. BR-020 still applies at entry.

- **BR-119**: Weekly pick iron condor (tags that start "Iron Condor"): both sold legs at delta 0.10–0.18 with a wing about $5 further out, one expiry. Take profit at 50% of the credit, stop at a loss equal to the credit, close at 21 days to expiry. Treated as bullish for BR-113, because it holds a put spread.
- **BR-120**: Weekly pick debit spread (bull call or bear put debit tags): buy near delta 0.60 (0.50–0.70), sell near 0.30 (0.20–0.40). Two profit targets, +50% and +75% of the maximum profit; stop when half the cost is lost; close at 21 days to expiry. Calendar spreads are not chosen.
- BR-017, BR-018 and BR-118 apply to the main legs of BR-119 and BR-120 (wings need only a quote). These picks are not yet covered by the gate check or the trade log.
- **BR-121**: Paper tracking. Every contract the screener chooses is tracked with one simulated contract, marked as published or filtered out. Entry is on the next trading day, selling at the bid and buying at the ask, with the broker fee on each leg at entry and exit (default $0.65). One open trade per stock, strategy and debit version. Exits are checked once each trading day while the market is open: short puts, call spreads and condors take profit at 50% of the credit and stop at a loss equal to the credit; debit spreads are tracked twice (target 50% and 75% of the maximum profit) and stop when half the cost is lost; all close at 21 days to expiry. A missing quote closes nothing. A strategy with fewer than 30 closed trades is too early to judge. The Recommendation History page lists the last 200 recommendations. An open trade is **in profit** (net of fees), **slightly behind** (loss under half of the stop loss) or **at risk** (half or more). The result if held to expiry uses the share's closing price on the expiry date and ignores early assignment; a stock split during the trade leaves it uncalculated.

BR-111, BR-112 and BR-113 have no override: they apply even when gate enforcement is switched off in Settings, and also when the market mode cannot be determined. All other Do-Not-Trade rules still apply in a downtrend; in particular a regime score below 25 (BR-015) still blocks everything, including call credit spreads. Back-dated entries are record-keeping and are not checked. Closing and managing open positions is never blocked.

## 5.2 AI Advisory Rules

BR-130 to BR-137 are in [AI business rules and requirements](../AI/BUSINESS.md). In short: AI output is
advisory and never changes a score, rank, pick, trade, gate result or setting.

## 5.3 Daily Picks Rules

The Daily Picks list is separate from the weekly one: its own tables, page, history and results. The screen and every entry rule above are the same; these rules only decide what is best to enter today. The numbers are starting defaults and are not backtested.

- **BR-140**: A daily list of at most 30 picks is published once on each trading day, from that day's screen, with the same 28–65 day contracts as the weekly picks. Nothing is published on a holiday or from older data. A second run adds nothing; it may fill a missing contract but never replaces one.
- **BR-141**: Daily Score (0–100) orders the list: option score 50 (5 to 9 rescaled), today's move 25, change in 30 day implied volatility 15, freshness 10 (new ticker or new strategy). A move is best when it improves the entry: a moderate fall for sold puts and bullish debits, a moderate rise for sold calls and bearish debits, a quiet day for condors. Sellers prefer rising volatility, debit buyers falling. "Today" means since the previous published day, which the card names when it is not the previous trading day.
- **BR-142**: A pick is flagged **Wait**, and ranked below the unflagged ones, when the price moved against the trade by more than twice the expected daily move (IV 30d ÷ √252), or the strategy or trend changed since the previous list.
- **BR-143**: The first ten hold at most three picks of one sector.
- **BR-144**: Paper tracking follows BR-121 in separate tables, and does not open the same stock and strategy again within five weekdays of a close. History shows one row per recommendation (30 days by default); Paper Results also groups daily trades by score band, New or Repeat, and Wait flag.
- **BR-145**: A Slack message lists the five best new picks without a Wait flag, leaving out those the market block rules out. It is sent only when picks were published, and a failure to send it does not fail the run.

## 6. Market Regime Rules

- **BR-100**: Market regime score (0–100) is computed from multiple inputs, including volatility (VIX), trend (SPY 50/200 MA), IV Rank, breadth, and macro sentiment.
- **BR-101**: Regime score is categorized into DEFENSIVE (0–40), NORMAL (40–70), or GROWTH (70–100) states.
- **BR-102**: The platform displays the current regime state and suggested layer exposure.
- **BR-103**: A DEFENSIVE regime score locks the Growth layer and tightens sizing.
- **BR-104**: A GROWTH regime score enables higher allocation and broader strategy choice.

(The regime rules were previously numbered BR-020 to BR-024, which clashed with the DNT rules above.)

## 7. Allocation and Position Sizing Rules

- **BR-025**: Target allocation is based on regime mode, current exposure, and risk budget.
- **BR-030**: Maximum allocation per trade is capped by the active strategy layer: Base layer receives the lowest cap, Growth layer receives a higher but bounded cap.
- **BR-031**: Account stop-loss and total exposure are monitored continuously.
- **BR-032**: Use the position sizing calculator to confirm contract quantity before trade creation.
- **BR-033**: Sizing is reduced if any existing trade is within a close-to-assignment or stop-loss trigger range.
- **BR-034**: Maintain band-level capital allocation limits for portfolio diversification.

### 7.1 Capital Band Limits

| Band | Description | Cap % |
|------|-------------|-------|
| Band A | Blue chip / Low volatility / Core holdings | 30 |
| Band B | Conservative growth / Quality midcaps | 25 |
| Band C | Core growth / Mid-risk names | 20 |
| Band D | Speculative / Event-driven names | 15 |
| Band E | High-risk / Small caps / Deep OTM plays | 10 |

## 7.2 Regime Allocation Rules

- **BR-035**: In DEFENSIVE regime, allocate 80% to Base and 20% to Growth.
- **BR-036**: In NORMAL regime, allocate 60% to Base and 40% to Growth.
- **BR-037**: In GROWTH regime, allocate 40% to Base and 60% to Growth.

## 7.3 Strategy Design Matrix Rules

- **BR-090**: The Strategy Design Matrix displays option strategies as rows and regime states (Defensive, Normal, Growth) as columns in a grid layout.
- **BR-091**: Each matrix cell shows the strategy's suitability for that regime including: availability status (Available / Limited / Blocked), compatible trading layers (Base, Growth), recommended capital bands (A–E), and current gate status.
- **BR-092**: Strategies are visually grayed out or blocked when DNT (Do Not Trade) is active or when the strategy is incompatible with the current regime.
- **BR-093**: Clicking a strategy cell navigates to the strategy's detailed configuration and analysis page.
- **BR-094**: The matrix updates in real-time as regime scores, market data, and portfolio state change.

## 7.4 Active Holdings & Trade Alerts Rules

- **BR-095**: Every active position displays a trade alert status: Normal (no action needed), Watch (monitor closely), Warning (consider action), or Critical (immediate action required).
- **BR-096**: Critical alerts are triggered by assignment risk exceeding thresholds, stop-loss breaches, or imminent regime deterioration. They are highlighted in red and require explicit user acknowledgment.
- **BR-097**: Each active position shows a suggested action: Hold, Roll, Close, or Hedge, based on current market conditions and position P&L.
- **BR-098**: Trade alerts persist until the position is closed or the alert condition is resolved and acknowledged by the user.

## 7.5 Active Holdings Page — Trade Alert Integration

- In the web app this page is the open-positions tab of `/portfolio`.
- The Active Holdings & Trade Alerts page displays all active positions enriched with per-position alert data from BR-095–BR-098.
- Alert severity is visually indicated with color-coded badges and border highlights.
- Suggested action buttons (Roll, Close, Hedge) are rendered inline per position for one-click workflow.
- Greeks warnings (Delta, Theta, Vega breaches) are displayed per position alongside the alert.

## 8. Entry and Strategy Rules

- **BR-040**: Option strategy selection is driven by screen conditions and signal quality.
- **BR-041**: Limit new trade entries to candidate symbols that satisfy both technical marker and regime filters.
- **BR-042**: Base layer trades require stricter entry thresholds and smaller notional exposure.
- **BR-043**: Growth layer trades may use wider strike selection when regime conditions permit.
- **BR-044**: If any candidate violates a hard guardrail, it is removed from the active trade list.

## 8.5 Portfolio Dashboard and Trade Flow

- **BR-080**: Track Net Delta, Margin %, Sector Exposure, Total Risk, and current Regime State in the Portfolio Dashboard.
- **BR-081**: Block new trade entry if portfolio risk exceeds configured limits.
- **BR-082**: Trade flow must follow Market Data → Regime Engine → Allocation → Screening → Base/Growth Picks → TradeMaster → ActiveTrades.

## 9. Exit and Assignment Rules

Call credit spreads follow BR-116 (§5.1).

- **BR-050**: Exit logic is based on realized/unrealized profit, time decay, assigned risk, and regime drift.
- **BR-051**: Close trades early when market regime deteriorates sharply.
- **BR-052**: If assignment risk rises above defined limits, notify user and recommend hedging or rolling.
- **BR-053**: System may auto-suggest exits when Greek exposures exceed configurable tolerances.
- **BR-054**: Existing trade management remains active even while DNT prohibits new entries.

## 10. Audit, Logging, and Change Control

- **BR-060**: Log all settings changes and feature toggles.
- **BR-061**: Log all trade decisions, including blocked signals and rule triggers.
- **BR-062**: Record every active trade addition and exit action with timestamp, user, and rule context.
- **BR-063**: Store a full immutable change log of regime score updates and gate rule modifications.
- **BR-064**: Provide audit exports for authorized reviewers.

## 11. Operational Escalation Rules

- **BR-070**: Send a Slack or Discord alert if a scheduled pipeline run fails or data is stale.
- **BR-071**: Send an alert if usage reaches 90% of a free-tier quota (database size, Actions minutes, data API calls).
- **BR-073**: If a security event is detected, rotate keys and review access immediately.

## 12. Settings Screen

- The Settings screen surfaces strategy thresholds, watchlists, notification preferences, the audit log and scheduler status.
- Settings changes are logged and show a warning for high-risk changes.

## 13. Data Handling

- Use standard encryption practices for all sensitive data at rest and in transit.
- Apply a retention policy to logs and old market data to stay within the free-tier database size.
