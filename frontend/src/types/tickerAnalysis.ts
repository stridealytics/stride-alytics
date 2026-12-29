/** Mirrors `backend/app/api/v1/schemas/analysis.py`. Unavailable values are null. */

import type { Layer } from "./trades";
import type { MarketMode } from "./trading";
import type { RegimeState } from "./trading";

export interface DataStatus {
  status: "available" | "partial" | "unavailable";
  source: "live" | "stored" | "unavailable";
  as_of: string | null;
  missing_fields: string[];
}

export interface AnalysisQuote {
  price: number | null;
  change_percent: number | null;
  market_cap: number | null;
  sector: string | null;
  data: DataStatus;
}

export interface MovingAverages {
  sma_20: number | null;
  sma_50: number | null;
  sma_200: number | null;
  ema_20: number | null;
  ema_50: number | null;
  ema_200: number | null;
}

export interface TechnicalAnalysis {
  trend: "bullish" | "bearish" | "mixed" | "unavailable";
  moving_averages: MovingAverages;
  rsi_14: number | null;
  macd: { line: number; signal: number; histogram: number } | null;
  adx_14: number | null;
  atr_14: number | null;
  atr_percent: number | null;
  /** 0 = lower band, 1 = upper band; can be outside. */
  bollinger_position: number | null;
  /** Annualised; 0.25 = 25%. */
  realized_vol_30d: number | null;
  support: number[];
  resistance: number[];
  data: DataStatus;
}

export interface VolatilityAnalysis {
  /** At the money; 0.30 = 30%. */
  current_iv: number | null;
  iv_reference: "atm_nearest_30d" | null;
  iv_reference_dte: number | null;
  /** 0-100; null until there is enough history. */
  iv_rank: number | null;
  iv_percentile: number | null;
  iv_history_days: number;
  iv_history_needed: number;
  data: DataStatus;
}

export interface RegimeContext {
  score: number | null;
  state: RegimeState;
  market_down: boolean | null;
  market_mode?: MarketMode | null;
  vix: number | null;
  vix_percentile: number | null;
  spy_price: number | null;
  spy_ma200: number | null;
  spy_date: string | null;
  components: Record<string, number | null>;
  layer_split: Record<string, number> | null;
  data: DataStatus;
}

export interface RelativeReturn {
  period: "1m" | "3m" | "6m";
  ticker_return_pct: number | null;
  spy_return_pct: number | null;
  qqq_return_pct: number | null;
  sector_etf: string | null;
  sector_return_pct: number | null;
}

/** Information only; no trade rule uses it. */
export interface ValuationAnalysis {
  status: "undervalued" | "fairly_valued" | "overvalued" | "not_available";
  intrinsic_value: number | null;
  gap_pct: number | null;
  pe: number | null;
  peg: number | null;
  pb: number | null;
  ps: number | null;
  sector_pe: number | null;
  sector_etf: string | null;
  eps_ttm: number | null;
  /** Whole number: 12.5 = 12.5%. */
  growth_rate: number | null;
  growth_used: number | null;
  growth_basis: "long_term" | "next_year" | null;
  aaa_yield: number;
  aaa_yield_is_default: boolean;
  is_relatively_cheap: boolean;
  is_relatively_expensive: boolean;
  /** Banks and insurers are judged on price to book, with no fair value. */
  method: "graham" | "price_to_book";
  roe_pct: number | null;
  analyst_target: number | null;
  analyst_target_gap_pct: number | null;
  analyst_count: number | null;
  data: DataStatus;
}

export interface CorrelationItem {
  held_symbol: string;
  correlation: number | null;
  status: "clear" | "blocked" | "unavailable";
}

export interface PortfolioCorrelation {
  existing_exposure: {
    open_trades: number;
    capital_at_risk: number | null;
    equity_pct: number | null;
    bands: string[];
  };
  threshold: number;
  relationships: CorrelationItem[];
  data: DataStatus;
}

export interface Catalyst {
  kind: "earnings" | "ex_dividend";
  event_date: string;
  label: string;
}

export interface RuleStatus {
  rule_id: string;
  status: "clear" | "blocked" | "not_evaluated";
  message: string | null;
}

export interface GateSummary {
  market_status: "clear" | "blocked" | "unknown";
  entry_status: "review_only" | "paused" | "contract_check_required";
  enforce_gate: boolean;
  rules: RuleStatus[];
}

/** Indicative ranges only: no contract is selected. */
export interface StrategySetup {
  layer: Layer;
  target_dte_min: number;
  target_dte_max: number;
  target_delta_min: number;
  target_delta_max: number;
  iv_rank_minimum: number;
  iv_rank_check: "met" | "not_met" | "not_verified";
}

export interface StrategyRecommendation {
  strategy: string;
  rank: number;
  /** 0-100. Not a win probability. */
  match_score: number;
  score_coverage: number;
  availability: "available" | "limited";
  rationale: string[];
  setup: StrategySetup;
}

export interface TickerAnalysis {
  symbol: string;
  company_name: string | null;
  analyzed_at: string;
  layer: Layer;
  quote: AnalysisQuote;
  regime: RegimeContext;
  technicals: TechnicalAnalysis;
  volatility: VolatilityAnalysis;
  relative_strength: { periods: RelativeReturn[]; data: DataStatus };
  /** Companies only. */
  valuation?: ValuationAnalysis | null;
  portfolio_correlation: PortfolioCorrelation;
  catalysts: Catalyst[];
  catalysts_data: DataStatus;
  gate: GateSummary;
  recommendations: StrategyRecommendation[];
  recommendations_status: "ranked" | "none_suitable" | "insufficient_data";
  recommendations_reason: string | null;
  recommendations_context: string[];
}
