/** Ranks the example trades: the market conditions score blended with each trade's own numbers. */

import type { PickTrade, LegCheck } from "./pickTrade";

/** Untested judgement, not business rules. */
const CONDITIONS_SHARE = 0.6;
const TRADE_WEIGHTS = { reward: 35, liquidity: 35, cushion: 20, levels: 10 };
/** Credit at this share of the max loss, or more, scores full marks. */
const FULL_REWARD = 0.25;
/** A breakeven this many expected moves from the price, or more, scores full marks. */
const FULL_CUSHION = 1.5;

export interface TradeContext {
  spot: number;
  dte: number;
  /** Annualised; 0.25 = 25%. */
  realizedVol: number | null;
  support: number[];
  resistance: number[];
}

type ScoredTrade = PickTrade & { checks: LegCheck[] };

/** 0-100 from credit against risk, liquidity, breakeven distance and support or resistance. */
export function tradeScore(trade: ScoredTrade, c: TradeContext): number {
  const parts: [number, number][] = [
    [TRADE_WEIGHTS.reward, Math.min((trade.credit * 100) / trade.maxLoss / FULL_REWARD, 1)],
    [TRADE_WEIGHTS.liquidity, trade.checks.filter((x) => x.issues.length === 0).length / trade.checks.length],
  ];
  const move = c.realizedVol ? c.spot * c.realizedVol * Math.sqrt(c.dte / 365) : 0;
  if (move > 0) {
    const nearest = Math.min(...trade.breakevens.map((b) => Math.abs(b - c.spot)));
    parts.push([TRADE_WEIGHTS.cushion, Math.min(nearest / move / FULL_CUSHION, 1)]);
  }
  // A sold put is better under support, a sold call above resistance.
  const guarded = trade.legs.flatMap((l) => {
    if (l.action !== "Sell") return [];
    const levels = l.type === "put" ? c.support : c.resistance;
    if (!levels.length) return [];
    return [l.type === "put" ? l.strike <= Math.max(...levels) : l.strike >= Math.min(...levels)];
  });
  if (guarded.length) parts.push([TRADE_WEIGHTS.levels, guarded.filter(Boolean).length / guarded.length]);
  const total = parts.reduce((sum, [weight]) => sum + weight, 0);
  return (parts.reduce((sum, [weight, score]) => sum + weight * score, 0) / total) * 100;
}

export function overallScore(conditions: number, trade: number): number {
  return CONDITIONS_SHARE * conditions + (1 - CONDITIONS_SHARE) * trade;
}
