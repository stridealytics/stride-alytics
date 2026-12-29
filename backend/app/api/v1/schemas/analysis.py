"""Wire shape of ``GET /api/v1/analysis/{symbol}``. Unavailable values are ``null``."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

Layer = Literal["base", "growth"]


class DataStatus(BaseModel):
    status: Literal["available", "partial", "unavailable"]
    source: Literal["live", "stored", "unavailable"]
    as_of: date | None = None
    missing_fields: list[str] = Field(default_factory=list)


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
    bollinger_position: float | None = Field(description="0 = lower band, 1 = upper band")
    realized_vol_30d: float | None = Field(description="Annualised; 0.25 = 25%")
    support: list[float]
    resistance: list[float]
    data: DataStatus


class VolatilityAnalysis(BaseModel):
    current_iv: float | None = Field(description="At the money; 0.30 = 30%")
    iv_reference: Literal["atm_nearest_30d"] | None
    iv_reference_dte: int | None
    iv_rank: float | None = Field(description="0-100; null until there is enough history")
    iv_percentile: float | None
    iv_history_days: int = Field(description="Stored days in the past year")
    iv_history_needed: int
    data: DataStatus


class RegimeContext(BaseModel):
    score: float | None
    state: Literal["DEFENSIVE", "NORMAL", "GROWTH", "UNKNOWN"]
    market_down: bool | None
    market_mode: Literal["normal", "caution", "downtrend"] | None = None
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
    kind: Literal["earnings", "ex_dividend"]
    event_date: date
    label: str


class RuleStatus(BaseModel):
    rule_id: str
    status: Literal["clear", "blocked", "not_evaluated"]
    message: str | None = None


class GateSummary(BaseModel):
    market_status: Literal["clear", "blocked", "unknown"]
    entry_status: Literal["review_only", "paused", "contract_check_required"]
    enforce_gate: bool
    rules: list[RuleStatus]


class StrategySetup(BaseModel):
    """Indicative ranges only: no contract is selected, so there is no max loss or gain."""

    layer: Layer
    target_dte_min: int
    target_dte_max: int
    target_delta_min: float
    target_delta_max: float
    iv_rank_minimum: int
    iv_rank_check: Literal["met", "not_met", "not_verified"]


class StrategyRecommendation(BaseModel):
    strategy: str
    rank: int
    match_score: float = Field(ge=0, le=100, description="Not a win probability")
    score_coverage: float = Field(ge=0, le=100)
    availability: Literal["available", "limited"]
    rationale: list[str]
    setup: StrategySetup


class ValuationAnalysis(BaseModel):
    """Information only; not used by any trade rule. Ratios are null when the base is not positive."""

    status: Literal["undervalued", "fairly_valued", "overvalued", "not_available"]
    intrinsic_value: float | None
    gap_pct: float | None
    pe: float | None
    peg: float | None
    pb: float | None
    ps: float | None
    sector_pe: float | None
    sector_etf: str | None
    eps_ttm: float | None
    growth_rate: float | None
    growth_used: float | None
    growth_basis: Literal["long_term", "next_year"] | None
    aaa_yield: float
    aaa_yield_is_default: bool
    is_relatively_cheap: bool
    is_relatively_expensive: bool
    method: Literal["graham", "price_to_book"]
    roe_pct: float | None
    analyst_target: float | None
    analyst_target_gap_pct: float | None
    analyst_count: int | None
    data: DataStatus


class TickerAnalysis(BaseModel):
    symbol: str
    company_name: str | None
    analyzed_at: datetime
    layer: Layer
    quote: AnalysisQuote
    regime: RegimeContext
    technicals: TechnicalAnalysis
    volatility: VolatilityAnalysis
    relative_strength: RelativeStrength
    valuation: ValuationAnalysis | None = None  # companies only
    portfolio_correlation: PortfolioCorrelation
    catalysts: list[Catalyst]
    catalysts_data: DataStatus
    gate: GateSummary
    recommendations: list[StrategyRecommendation]
    recommendations_status: Literal["ranked", "none_suitable", "insufficient_data"]
    recommendations_reason: str | None
    recommendations_context: list[str] = []  # facts shared by every idea, stated once


class TickerAnalysisEnvelope(BaseModel):
    success: bool = True
    data: TickerAnalysis
