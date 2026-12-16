# Ticker Analysis & Strategy Recommendation — Review and Plan

## Problem and approach

Add a protected ticker-analysis experience reached from the existing global `Search Active Ticker` field. Build on the current API and UI patterns rather than duplicating regime, DNT, portfolio, option-chain, or watchlist logic. The first release is provider-neutral and review-only: reuse yfinance where available, expose provenance and data gaps, and do not create an active trade or place broker orders.

## Agreed scope

| Decision | Agreed |
| --- | --- |
| Delivery | Phase 1: the analysis page without ranking. Phase 2: ranked strategies |
| Strategies (phase 2) | Put Credit Spread, Call Credit Spread, Iron Condor |
| Score weights (phase 2) | 35 / 30 / 20 / 15, reviewed after a few weeks of use |
| News, social and sentiment | Removed until a source is chosen |
| VIX term structure | Not in v1; test Yahoo's `^VIX3M` later |
| Daily IV history | Start saving it, as a separate task |
| Data providers | Free only, no paid provider |

## Blocker decisions for v1

These four rules override anything else in this plan.

### 1. IV Rank is not verified

The Base and Growth profiles require IV Rank above 30 and 50 (business rules §4.1), and there is no per-ticker IV history. The alpha `iv_rank_1y` column does not fill the gap, because its source (`massive.py`) is a placeholder.

- `iv_rank` and `iv_percentile` stay `null`.
- Every setup carries `iv_rank_check: "not_verified"` and the UI shows "IV Rank not verified" beside it. No setup is described as meeting a layer profile.
- The market-wide VIX percentile is never used as a stand-in.

### 2. No spread contracts and no "Stage Trade"

A trade holds one `strike` and the entry gate checks one contract, so a spread's long leg would go unchecked.

- v1 names a strategy with indicative DTE and delta ranges only. It selects no contracts, and `strike_width`, `max_loss`, `max_gain` and `pop_estimate` are `null`.
- "Stage Trade" is out of v1. "Add to Watchlist" stays.
- Two-leg storage, a two-leg liquidity check and a prefilled form come first in any later release.

### 3. Unknown symbols and fallback data

`normalize_symbol` only upper-cases, and the chain loader invents a spot price and chain when Yahoo returns nothing.

- Reject a badly formed symbol with 422.
- Require live price history before any other work. Without it, return 404 saying the symbol is unknown or its data is unavailable.
- The analysis service never computes from `synthetic` or `fallback` values. It checks the `source` returned by `load_chain`, and treats anything other than `live` as unavailable.
- Tests cover a made-up symbol and a provider that returns only fallback data.

### 4. Behavior while the gate is blocked

Analysis and ranked strategies are still shown, as review-only, under the gate banner.

| Market gate | `enforce_gate` | `entry_status` | What the page says |
| --- | --- | --- | --- |
| blocked | on | `paused` | New trades are paused; strategies are for review only |
| blocked | off | `review_only` | Enforcement is off; the rules are failing |
| unknown | either | `review_only` | The gate could not be verified |
| clear | either | `contract_check_required` | Nothing is cleared until a specific contract passes the full gate |

There is deliberately no `clear` entry status, because v1 checks no contract.

## Current-state review

### Existing foundations

- Frontend has a protected React Router layout, an inert `Search Active Ticker` input in `Header`, a typed Axios client, React Query hooks, and reusable dashboard components.
- `GET /api/v1/market/tickers` fetches yfinance quotes, accepts up to 25 symbols, and labels static fallback data as `fallback`.
- `GET /api/v1/options/chain` supplies live or synthetic option-chain data, including IV, OI, volume, and delta-derived short-option PoP. The UI labels synthetic data.
- Regime score and history already exist; the score includes SPY trend, VIX, and a VIX-history percentile proxy. Per-symbol `/regime/{symbol}` is a separate bull/bear/ranging classifier and may return synthetic history.
- DNT logic already implements BR-010 and BR-013 through the master and entry gates. BR-013 requires a candidate and holdings; the master gate alone reports it as not evaluated. Gate checks fail closed on missing required data.
- Correlation calculations, cached daily-return retrieval, active trades, user settings, watchlists, company-name lookup, a manual NewsFlag, position sizing, and strategy-matrix data already exist.
- The alpha pipeline has a separate option score with explicit data-gap reporting, but it is not the backend's live ticker-analysis API.

### Material gaps and safeguards

- There is no ticker-analysis route, recommendation engine, technical-indicator suite, news/sentiment feed, or social-mention integration.
- Per-ticker historical IVR/IVP is not available. Current option-chain IV is not sufficient to calculate a historical rank or percentile. Do not mislabel the market-wide VIX percentile as ticker IVR.
- VIX spot exists in regime inputs; VIX term structure does not.
- Earnings data is fetched for the trade gate, but a general catalyst feed, dividend calendar, and macro-event calendar are not present.
- Current strategy matrix is static suitability by regime, not a ranked recommendation engine or multi-leg payoff/pricing model. `PoP` in the chain is only a delta approximation, not calibrated strategy win probability.
- Quote/option endpoints can return fallback or synthetic values. Recommendations and risk figures must not treat those values as live; critical missing/stale inputs must reduce coverage or prevent ranking.
- DNT status needs clear granularity: show the market gate (including BR-010), separately evaluate ticker-vs-holdings correlation for BR-013, and avoid declaring a new trade clear until specific contract details pass the existing full gate. BR-016 keeps blocked cases in review mode.
- Product docs define StrideAlytics as personal-use decision support that does not place orders; current trade creation creates an active record. “Stage Trade” is therefore left out of this release (blocker decision 2). “Add to Watchlist” can use existing watchlist APIs.
- Follow `docs/TECHNICAL/RULES/api-flow/API-FLOW.md`: thin endpoint, service-owned business logic/provider calls, matching Pydantic and TypeScript wire models, the shared client, and the standard `{success, data}` envelope.

## Proposed API contract

`GET /api/v1/analysis/{symbol}?layer=base|growth` (authenticated, on-demand; no analysis-history table in the initial release). The successful wire shape is an envelope. Every data group carries status/provenance; unavailable values are `null`, never fabricated.

```python
class DataStatus(BaseModel):
    status: Literal["available", "partial", "unavailable"]
    source: Literal["live", "stored", "synthetic", "not_configured", "unavailable"]
    as_of: datetime | None
    missing_fields: list[str]

class AnalysisQuote(BaseModel):
    price: float | None
    change_percent: float | None
    market_cap: float | None
    sector: str | None
    data: DataStatus

class MovingAverages(BaseModel):
    sma_20: float | None
    sma_50: float | None
    sma_200: float | None
    ema_20: float | None
    ema_50: float | None
    ema_200: float | None

class Macd(BaseModel):
    line: float
    signal: float
    histogram: float

class TechnicalAnalysis(BaseModel):
    trend: Literal["bullish", "bearish", "mixed", "unavailable"]
    moving_averages: MovingAverages
    rsi_14: float | None
    macd: Macd | None
    adx_14: float | None
    atr_14: float | None
    atr_percent: float | None
    bollinger_position: float | None
    realized_vol_30d: float | None
    support: list[float]
    resistance: list[float]
    data: DataStatus

class VolatilityAnalysis(BaseModel):
    current_iv: float | None
    iv_reference: Literal["atm_nearest_30d"] | None
    iv_rank: float | None
    iv_percentile: float | None
    iv_reference_dte: int | None
    data: DataStatus

class RegimeContext(BaseModel):
    score: float | None
    state: Literal["DEFENSIVE", "NORMAL", "GROWTH", "UNKNOWN"]
    market_down: bool | None
    vix: float | None
    vix_percentile: float | None
    spy_price: float | None
    spy_ma200: float | None
    spy_date: date | None
    components: dict[str, float | None]
    layer_split: dict[str, int] | None
    data: DataStatus

class RelativeReturn(BaseModel):
    period: Literal["1m", "3m", "6m"]
    ticker_return_pct: float | None
    spy_return_pct: float | None
    qqq_return_pct: float | None
    sector_etf: str | None
    sector_return_pct: float | None

class RelativeStrength(BaseModel):
    periods: list[RelativeReturn]
    data: DataStatus

class CorrelationItem(BaseModel):
    held_symbol: str
    correlation: float | None
    status: Literal["clear", "blocked", "unavailable"]

class Exposure(BaseModel):
    """What is already held in this ticker."""
    open_trades: int
    capital_at_risk: float | None
    equity_pct: float | None
    bands: list[str]

class PortfolioCorrelation(BaseModel):
    existing_exposure: Exposure
    threshold: float
    relationships: list[CorrelationItem]
    data: DataStatus

class Catalyst(BaseModel):
    kind: Literal["earnings", "ex_dividend", "macro"]
    event_date: date
    label: str

class RuleStatus(BaseModel):
    rule_id: str
    status: Literal["clear", "blocked", "not_evaluated"]
    message: str | None

class GateSummary(BaseModel):
    market_status: Literal["clear", "blocked", "unknown"]
    entry_status: Literal["review_only", "paused", "contract_check_required"]
    enforce_gate: bool
    rules: list[RuleStatus]

class StrategySetup(BaseModel):
    layer: Literal["base", "growth"] | None
    target_dte_min: int | None
    target_dte_max: int | None
    target_delta_min: float | None
    target_delta_max: float | None
    strike_width: float | None
    max_loss: float | None
    max_gain: float | None
    pop_estimate: float | None
    pop_method: Literal["delta_approximation"] | None
    iv_rank_check: Literal["met", "not_met", "not_verified"]

class StrategyRecommendation(BaseModel):
    strategy: str
    rank: int
    match_score: float = Field(ge=0, le=100)
    score_coverage: float = Field(ge=0, le=100)
    rationale: list[str]
    setup: StrategySetup

class TickerAnalysis(BaseModel):
    symbol: str
    company_name: str | None
    analyzed_at: datetime
    layer: Literal["base", "growth"]
    quote: AnalysisQuote
    regime: RegimeContext
    technicals: TechnicalAnalysis
    volatility: VolatilityAnalysis
    relative_strength: RelativeStrength
    portfolio_correlation: PortfolioCorrelation
    catalysts: list[Catalyst]
    catalysts_data: DataStatus
    gate: GateSummary
    recommendations: list[StrategyRecommendation]
    recommendations_status: Literal["ranked", "none_suitable", "insufficient_data", "not_enabled"]
    recommendations_reason: str | None

class TickerAnalysisEnvelope(BaseModel):
    success: bool = True
    data: TickerAnalysis
```

Matching TypeScript wire interfaces:

```typescript
export type DataStatus = {
  status: "available" | "partial" | "unavailable";
  source: "live" | "stored" | "synthetic" | "not_configured" | "unavailable";
  as_of: string | null;
  missing_fields: string[];
};
export interface AnalysisQuote {
  price: number | null; change_percent: number | null; market_cap: number | null;
  sector: string | null; data: DataStatus;
}
export interface MovingAverages {
  sma_20: number | null; sma_50: number | null; sma_200: number | null;
  ema_20: number | null; ema_50: number | null; ema_200: number | null;
}
export interface Macd { line: number; signal: number; histogram: number }
export interface TechnicalAnalysis {
  trend: "bullish" | "bearish" | "mixed" | "unavailable";
  moving_averages: MovingAverages; rsi_14: number | null; macd: Macd | null;
  adx_14: number | null; atr_14: number | null; atr_percent: number | null;
  bollinger_position: number | null; realized_vol_30d: number | null; support: number[]; resistance: number[];
  data: DataStatus;
}
export interface VolatilityAnalysis {
  current_iv: number | null; iv_reference: "atm_nearest_30d" | null;
  iv_rank: number | null; iv_percentile: number | null;
  iv_reference_dte: number | null;
  data: DataStatus;
}
export interface RegimeContext {
  score: number | null; state: "DEFENSIVE" | "NORMAL" | "GROWTH" | "UNKNOWN";
  market_down: boolean | null; vix: number | null; vix_percentile: number | null;
  spy_price: number | null; spy_ma200: number | null; spy_date: string | null;
  components: Record<string, number | null>; layer_split: Record<string, number> | null;
  data: DataStatus;
}
export interface RelativeReturn {
  period: "1m" | "3m" | "6m"; ticker_return_pct: number | null;
  spy_return_pct: number | null; qqq_return_pct: number | null;
  sector_etf: string | null; sector_return_pct: number | null;
}
export interface RelativeStrength { periods: RelativeReturn[]; data: DataStatus }
export interface CorrelationItem {
  held_symbol: string; correlation: number | null;
  status: "clear" | "blocked" | "unavailable";
}
export interface Exposure {
  open_trades: number; capital_at_risk: number | null;
  equity_pct: number | null; bands: string[];
}
export interface PortfolioCorrelation {
  existing_exposure: Exposure; threshold: number; relationships: CorrelationItem[]; data: DataStatus;
}
export interface Catalyst {
  kind: "earnings" | "ex_dividend" | "macro"; event_date: string; label: string;
}
export interface RuleStatus {
  rule_id: string; status: "clear" | "blocked" | "not_evaluated"; message: string | null;
}
export interface GateSummary {
  market_status: "clear" | "blocked" | "unknown";
  entry_status: "review_only" | "paused" | "contract_check_required";
  enforce_gate: boolean;
  rules: RuleStatus[];
}
export interface StrategySetup {
  layer: "base" | "growth" | null; target_dte_min: number | null;
  target_dte_max: number | null; target_delta_min: number | null;
  target_delta_max: number | null; strike_width: number | null;
  max_loss: number | null; max_gain: number | null; pop_estimate: number | null;
  pop_method: "delta_approximation" | null;
  iv_rank_check: "met" | "not_met" | "not_verified";
}
export interface StrategyRecommendation {
  strategy: string; rank: number; match_score: number; score_coverage: number;
  rationale: string[]; setup: StrategySetup;
}
export interface TickerAnalysis {
  symbol: string; company_name: string | null; analyzed_at: string; layer: "base" | "growth";
  quote: AnalysisQuote; regime: RegimeContext; technicals: TechnicalAnalysis;
  volatility: VolatilityAnalysis; relative_strength: RelativeStrength;
  portfolio_correlation: PortfolioCorrelation; catalysts: Catalyst[]; catalysts_data: DataStatus;
  gate: GateSummary; recommendations: StrategyRecommendation[];
  recommendations_status: "ranked" | "none_suitable" | "insufficient_data" | "not_enabled";
  recommendations_reason: string | null;
}
export interface TickerAnalysisEnvelope { success: boolean; data: TickerAnalysis }
```

In the implementation, place these in `frontend/src/types/tickerAnalysis.ts` and export them from `types/index.ts`; add an `analysisApi` wrapper in `api/endpoints.ts`, and use a React Query hook with the symbol in its query key. `RelativeStrength` contains period returns vs SPY/QQQ/sector benchmark; `PortfolioCorrelation` contains per-held-symbol correlation/status/threshold. Unknown sector benchmark or correlation inputs remain unavailable.

## Field sources and definitions

### Layer and band

- `layer` comes from the optional query parameter. Without it, use Base when market cap is above $10B and Growth otherwise (BR-042). The response reports the layer used. A locked Growth layer (BR-023) is shown as blocked.
- A risk band (A–E) exists only on a trade, so there is no band for a ticker being researched. BR-024 is `not_evaluated`. Bands of trades already held in the ticker appear in `existing_exposure.bands`.

### Technical indicators

All use completed daily bars, so today's partial bar is dropped while the market is open. RSI, ATR and ADX use Wilder smoothing over 14 days; MACD is 12/26/9.

| Field | Definition |
| --- | --- |
| `trend` | `bullish` if price > SMA 50 > SMA 200; `bearish` if price < SMA 50 < SMA 200; otherwise `mixed`; `unavailable` with fewer than 200 closes |
| `support` / `resistance` | Swing lows / highs over the last 126 days (lower or higher than the 5 days on each side). Merge levels within 1%, then keep up to 3 nearest below / above the price |
| `bollinger_position` | (price − lower band) / (upper − lower), with a 20-day SMA and 2 standard deviations. Can be below 0 or above 1; `null` if the bands have no width |
| `realized_vol_30d` | Annualized standard deviation of the last 30 daily log returns |

### Sector benchmark

Map Yahoo's `sector` to its SPDR ETF. With no sector or no match, `sector_etf` and `sector_return_pct` are `null`.

| Yahoo sector | ETF | Yahoo sector | ETF |
| --- | --- | --- | --- |
| Technology | XLK | Energy | XLE |
| Financial Services | XLF | Industrials | XLI |
| Healthcare | XLV | Basic Materials | XLB |
| Consumer Cyclical | XLY | Real Estate | XLRE |
| Consumer Defensive | XLP | Utilities | XLU |
| Communication Services | XLC | | |

### Existing exposure

Correlation skips the ticker itself, so `existing_exposure` reports open trades, capital at risk and share of equity for this ticker. The page shows it above the correlation list.

### Status of lists

- `catalysts_data` is `partial` with `missing_fields: ["macro"]` when earnings and dividends loaded. An empty list with `available` or `partial` status means none were found for the sources that loaded.
- `recommendations_status` says why the list is empty, with a sentence in `recommendations_reason`.

## Recommendation policy proposal

v1 ranks three defined-risk strategies: Put Credit Spread, Call Credit Spread and Iron Condor. A strategy the strategy matrix marks as blocked for the current regime is left out.

| Factor | Weight | Put credit spread | Call credit spread | Iron condor |
| --- | --- | --- | --- | --- |
| Ticker trend | 35 | bullish 100, mixed 50, bearish 0 | bearish 100, mixed 50, bullish 0 | mixed 100, otherwise 30 |
| Regime (matrix cell) | 30 | available 100, limited 50 | same | same |
| Option premium: ATM IV / realized volatility | 20 | 1.2 or more 100, 1.0 to 1.2 60, below 1.0 20 | same | same |
| 3-month return minus SPY, percentage points | 15 | above +5 100, within ±5 50, below −5 0 | below −5 100, within ±5 50, above +5 0 | within ±5 100, otherwise 30 |

- `match_score` is the weighted average of the factors that have data. It is not a win probability.
- `score_coverage` is the total weight of those factors. Trend and regime are required, and coverage below 70 gives `insufficient_data`.
- Ties keep the order of the columns above.
- Earnings are not scored, because an event inside the window is a hard block (BR-020). A blocking ticker rule (BR-013, BR-019, BR-020 or BR-021) sets `entry_status` as a blocked market gate does; one that cannot be checked sets `review_only`.
- Each setup gives the layer's DTE and delta ranges as indicative guidance, with IV Rank marked not verified. Spread and open-interest rules and the full entry gate need a specific contract, so v1 reports them as not evaluated. No max loss, max gain or PoP is shown.

## Performance and market hours

- Check live price history first, so an unknown symbol fails before other calls.
- Fetch the remaining sections concurrently, each with a 10-second wait and an overall deadline of 20 seconds. A section that misses it returns `unavailable`; the request still succeeds. The underlying call may keep running, so bound the number of worker threads.
- Cache in memory: price history and option chain 15 minutes, returns 6 hours, company info and earnings 24 hours. Never cache failures.
- The page shows a loading state and a Retry button. A sleeping Render instance can still use much of the 60-second client timeout.
- Outside market hours Yahoo may return no IV. The premium factor is then left out, coverage drops to 80, and the page says "Option data is unavailable, often the case outside market hours". Ranking still works.

## Free-tier check and data rules

Checked on 2026-12-12 from a local machine with yfinance 1.8.0: price history (2 years, with highs and lows), sector, market cap, earnings and ex-dividend dates all returned, and ten concurrent history calls took 1.3 s. Phase 1 needs no paid service and no database migration. Yahoo access from Render's servers was not tested.

The check added these rules:

- Convert a dot to a hyphen before calling Yahoo (`BRK.B` returns nothing, `BRK-B` works).
- An unknown symbol has empty history and no `quoteType`.
- ETFs have no sector, market cap or earnings: `sector_etf` is `null`, the layer defaults to Base, and the company rules (BR-019, BR-020, BR-042) do not apply.
- Yahoo can return a past ex-dividend or earnings date. Show only today or later; a past earnings date leaves BR-020 `not_evaluated`.
- `ticker_universe` holds 102 tickers and lacks most common symbols tried, so it cannot drive the typeahead alone. Generate a static symbol list from the Nasdaq Trader symbol directory (`nasdaqlisted.txt` and `otherlisted.txt`, stocks and ETFs), skip test issues, and load it in the browser only when the search box gets focus.

## Implementation plan

**Phases 1 and 2 are built.** The symbol list is `frontend/src/assets/symbols.txt`, loaded as its own chunk. Phase 2 choices not set by the plan: implied volatility is used only from contracts with a two-sided quote (so it is often unavailable outside market hours), the expiry is the one nearest 30 days and at least 7, and a weak trend (ADX under 25) adds a note in the Growth layer without changing the score. The daily IV task is built: migration 018, `scheduler/scripts/record_iv.py` in the market close workflow, tracking the ticker universe, watchlists and open trades. IV Rank appears once a ticker has 200 stored days in the past year, so until then it is still shown as not verified.

**Changed after review:** while `entry_status` is `paused` the page lists the strategies without match scores.

### Phase 1: analysis page

The page shows quote, gate, regime, technicals, relative strength, portfolio correlation and exposure, and earnings and dividend dates. It makes no option-chain call: `volatility` is `unavailable` with source `not_configured`, `recommendations` is empty and `recommendations_status` is `not_enabled`.

1. **Mockup** — show the page layout and agree it before writing app code.
2. **Backend** — add schema, service, endpoint, exports and router registration. Reuse regime, market, symbol metadata, settings, active trades, returns/correlation and gate logic. Add the technical indicators, symbol validation, concurrent fetches and caching described above.
3. **Frontend** — the feature is its own page with two protected routes: `/analyze` (search only) and `/analyze/:symbol` (results), plus an "Analyze Ticker" entry under Primary sections in the sidebar. Add the typeahead, used on `/analyze` and in the header: turn the `Header` input into one that opens `/analyze/:symbol`, suggesting from the static symbol list described above, matching symbol or company name, exact symbol first, at most 8 results. Filtering happens in the browser. Navigate only on a chosen suggestion or Enter; an unlisted symbol can still be submitted and is validated by the server. Support arrow keys, Enter and Escape. Add the page with unavailable/source badges and the existing watchlist action.
4. **Tests and docs** — provider-free unit tests for indicator definitions, unknown symbols, fallback-only data, timeouts, existing exposure, list statuses and gate mapping; API tests with injected providers; frontend tests for the typeahead, loading, error, unavailable and blocked states. Run the layer checks and update the feature/API docs.

### Phase 2: ranked strategies

1. Add option-chain reuse, ATM IV and the volatility section.
2. Implement the score table, coverage minimum and `iv_rank_check`.
3. Add recommendation cards with the "IV Rank not verified" label.
4. Test each score row, coverage below 70, blocked and unknown gates, and missing IV.

### Separate task: save daily IV

Store each tracked ticker's ATM IV once a day so IV Rank can be calculated later (about a year of history). It needs a migration and a scheduled job, and can start before either phase. Decide which tickers to track when planning it.

## Notes and considerations

- Yahoo is free and unofficial. It can rate-limit or change without notice, so every section handles missing data.
- The analysis page stores nothing; the IV history task is the only new persistence. Existing watchlists hold saved symbols, and no active trades are written.
- The score weights and thresholds are untested judgement, not documented business rules. Version them in the rationale and tests.
- Later releases need two-leg trade storage and a two-leg liquidity check before "Stage Trade" or max loss and gain.
- The existing option-chain screen still falls back to synthetic data; applying the live-only rule there is separate work.
- Existing docs differ in places from current source; follow the code and active rules.
