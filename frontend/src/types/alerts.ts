/** Mirrors the alerts, picks and dashboard endpoints (Phase 3). */

import type { RegimeState } from "./trading";

export type Severity = "normal" | "watch" | "warning" | "critical";
export type SuggestedAction = "hold" | "roll" | "close" | "hedge";

export interface AlertReason {
  code: string;
  severity: Severity;
  message: string;
  action: SuggestedAction;
  rule_id: string | null;
  /** null for watch-level reasons (only warning and critical can be acknowledged). */
  acknowledged: boolean | null;
}

export interface PositionAlert {
  trade_id: string;
  symbol: string;
  trade_type: "call" | "put" | "stock";
  direction: "long" | "short";
  quantity: number;
  strategy_detail: {
    strike: number | null;
    long_strike?: number | null;
    expiry: string | null;
    layer: string | null;
    band: string | null;
    entry_price: number;
    risk_amount: number | null;
  };
  severity: Severity;
  action: SuggestedAction;
  reasons: AlertReason[];
  dte: number | null;
  pnl: number | null;
  pnl_pct: number | null;
  delta: number | null;
  position_delta: number | null;
  theta: number | null;
  spot: number | null;
  mark: number | null;
  itm: boolean | null;
  assignment_risk: boolean;
  data_available: boolean;
  unacknowledged_critical: boolean;
}

export interface ExitAlertsData {
  alerts: PositionAlert[];
  summary: Record<Severity, number>;
  unacknowledged_critical: number;
  open_positions: number;
  regime: { score: number | null; state: RegimeState };
}

export interface AckRequest {
  trade_id: string;
  code: string;
  note?: string | null;
}

export interface AckRecord {
  id: string;
  trade_id: string;
  code: string;
  severity: Severity;
  note: string | null;
  acknowledged_at: string;
  resolved_at: string | null;
}

/** An iron condor or debit spread chosen for a pick; amounts are per share. */
export interface PickSpread {
  kind: "iron_condor" | "bull_call_debit" | "bear_put_debit";
  expiry: string;
  legs: { action: "Sell" | "Buy"; type: "put" | "call"; strike: number; price: number; delta: number | null }[];
  /** Credit received for a condor, cost paid for a debit spread. */
  net: number;
  max_profit: number;
  max_loss: number;
  /** Price of the whole spread to take profit at; a debit spread has two. */
  targets: number[];
  stop: number;
}

/** Which list a pick is on. */
export type PickList = "weekly" | "daily";

/** What a weekly and a daily pick share. */
export interface BasePick {
  id: string;
  symbol: string;
  /** Company name shown beside the ticker; null for older picks or a failed lookup. */
  company_name?: string | null;
  /** GICS sector from the weekly_watchlist row; null for older picks (migration 020). */
  sector?: string | null;
  side: "call" | "put" | "stock";
  strike: number | null;
  /** Bought call of a call credit spread; entry_price is then the net credit. */
  long_strike?: number | null;
  /** Why the market block rules this pick out; null or absent when it does not. */
  blocked_reason?: string | null;
  /** Short labels for the failed rules; ``banned`` marks a never-allowed kind. */
  blocked_tags?: { label: string; banned: boolean; rule?: string }[];
  expiry: string | null;
  entry_price: number;
  target_price: number | null;
  stop_loss: number | null;
  /** Share price when the contract was chosen; entry_price is then the option credit. */
  underlying_price?: number | null;
  delta?: number | null;
  /** Why no contract could be chosen. */
  contract_note?: string | null;
  /** Set instead of strike for an iron condor or debit spread. */
  spread?: PickSpread | null;
  rationale: string;
  confidence: number;
  /** ISO timestamp when the scheduler built this pick. */
  generated_at?: string | null;
  /** Expected value per contract in dollars, from delta (else confidence) and target/stop; null if missing. */
  ev?: number | null;
}

export interface WeeklyPick extends BasePick {
  week_of: string;
}

export interface DailyPick extends BasePick {
  pick_date: string;
  /** Share price change since ``compared_to``, in percent. */
  price_change_pct: number | null;
  iv_change?: number | null;
  /** The previous published day; null for the first list. */
  compared_to: string | null;
  day_status: "new" | "repeat";
  days_listed: number;
  daily_score: number;
  daily_rank: number;
  wait_reason: string | null;
  in_weekly?: boolean;
  open_trade?: boolean;
}

/** Closed daily paper results for one score band, New or Repeat, or Wait flag. */
export interface PaperBreakdown {
  group: string;
  label: string;
  closed: number;
  open: number;
  win_rate: number | null;
  profit_per_trade: number | null;
}

export interface DroppedPick {
  symbol: string;
  reason: "screen" | "ranked_out";
}

export interface DashboardSummary {
  metrics: {
    portfolio_value: number;
    cash_available: number;
    realized_pnl: number;
    unrealized_pnl: number;
    unrealized_complete: boolean;
    open_trades: number;
    options_buying_power: number;
    capital_at_risk: number;
    utilization_pct: number | null;
    account_size: number;
  };
  alerts: {
    summary: Record<Severity, number>;
    unacknowledged_critical: number;
    top: PositionAlert[];
  };
  holdings: PositionAlert[];
  picks: { week_of: string | null; top: WeeklyPick[] };
  daily_picks?: { pick_date: string | null; top: DailyPick[] };
  regime: {
    score: number | null;
    state: RegimeState;
    layer_split: { base: number; growth: number };
    growth_locked: boolean;
  };
}
