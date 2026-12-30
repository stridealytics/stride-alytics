/**
 * Barrel for shared TypeScript types.
 *
 * Types live in per‑domain files (auth.ts, greeks.ts, screener.ts, …) so they
 * can be imported directly when you only need a slice:
 *
 *   import type { GreeksInputs } from "../types/greeks";
 *
 * This file re‑exports everything for callers that prefer a single import:
 *
 *   import type { LoginRequest, ScreenerFilters } from "../types";
 *
 * These types mirror `backend/app/api/v1/schemas/*` and (where applicable)
 * `shared/types/index.ts`.
 */

export * from "./common";
export * from "./auth";
export * from "./greeks";
export * from "./screener";
export * from "./regime";
export * from "./portfolio";
export * from "./trades";
export * from "./market";
export * from "./watchlist";
export * from "./settings";
export * from "./logs";
export * from "./trading";
export * from "./alerts";
export * from "./analytics";
export * from "./tickerAnalysis";

/** One row of GET /paper/report (BR-121). Money is in dollars for one contract. */
export interface PaperResult {
  strategy: string;
  variant: string;
  published: boolean;
  open: number;
  closed: number;
  win_rate: number | null;
  average_win: number | null;
  average_loss: number | null;
  profit_per_trade: number | null;
  total_profit: number;
  return_on_risk: number | null;
  worst_losing_run: number;
  worst_losing_run_amount: number;
  too_early: boolean;
}

export type RecommendationStatus =
  | "waiting"
  | "in_profit"
  | "behind"
  | "at_risk"
  | "quote_missing"
  | "target_hit"
  | "stopped_out"
  | "time_exit"
  | "no_contract"
  | "already_tracked"
  | "not_tracked";

/** One row of GET /paper/history (BR-121). Profit is in dollars for one contract. */
export interface RecommendationRow {
  /** Daily history only: how many days the recommendation was listed. */
  days_listed?: number;
  week_of: string;
  symbol: string;
  company_name: string | null;
  strategy: string | null;
  strategy_name: string | null;
  variant: string;
  published: boolean;
  price_then: number | null;
  price_now: number | null;
  price_change: number | null;
  price_tone: "green" | "amber" | "red" | "gray";
  breakevens: number[];
  short_strikes: number[];
  expiry: string | null;
  time_exit: string | null;
  status: RecommendationStatus;
  tracked_since: string | null;
  closed_on: string | null;
  pnl: number | null;
  pnl_percent: number | null;
  result: "success" | "loss" | null;
  expiry_pnl: number | null;
  split: boolean;
}
