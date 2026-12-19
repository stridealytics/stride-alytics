/** Links a weekly pick's strategy tag to the Strategy Guide and prices that strategy's legs. */

import type { ChainSide, OptionChain, WeeklyPick } from "../types";

/** Strategy tag names (alpha's weekly_watchlist) that have a Strategy Guide page. */
const SLUGS: Record<string, string> = {
  "short put": "cash-secured-put",
  "bull put spread": "put-credit-spread",
  "bull put spread only": "put-credit-spread",
  "bear call spread": "call-credit-spread",
  "iron condor": "iron-condor",
  butterfly: "butterfly",
  straddle: "straddle-strangle",
  strangle: "straddle-strangle",
  "short strangle": "straddle-strangle",
};

/** Splits "Bear Call Spread / Iron Condor; option score 7/9" into its strategies and the rest. */
export function splitStrategies(rationale: string): {
  parts: { name: string; slug: string | null }[];
  rest: string;
} {
  const end = rationale.indexOf(";");
  const tag = end === -1 ? rationale : rationale.slice(0, end);
  return {
    parts: tag.split(" / ").map((name) => ({ name, slug: SLUGS[name.trim().toLowerCase()] ?? null })),
    rest: end === -1 ? "" : rationale.slice(end),
  };
}

const DETAIL_LABELS = ["Option Score", "IV Rank", "Next Earnings"];

/** The "; " details after the strategy tag, as label and value pairs ("IV rank 65"). */
export function pickDetails(rest: string): { label: string; value: string }[] {
  return rest
    .split(";")
    .map((text) => text.trim())
    .filter(Boolean)
    .map((text) => {
      const label = DETAIL_LABELS.find((l) => text.toLowerCase().startsWith(`${l.toLowerCase()} `));
      return label
        ? { label, value: text.slice(label.length).trim() }
        : { label: "", value: text.charAt(0).toUpperCase() + text.slice(1) };
    });
}

export interface TradeLeg {
  action: "Sell" | "Buy";
  type: "put" | "call";
  strike: number;
  price: number;
}

export interface PickTrade {
  legs: TradeLeg[];
  /** Net credit per share; negative when the legs cost more than they pay. */
  credit: number;
  /** Dollars per one contract of each leg. */
  maxProfit: number;
  maxLoss: number;
  breakevens: number[];
}

/** Distance to the long leg, as in the guide's examples. */
const WIDTH = 5;
/** Short put delta for a condor when the pick has none: middle of alpha's 0.10 to 0.18 range. */
const DEFAULT_DELTA = 0.14;

/** Mid of bid and ask, else the last trade (quotes are often empty outside market hours). */
function priceOf(side: ChainSide | null | undefined): number | null {
  if (!side) return null;
  if (side.bid > 0 && side.ask >= side.bid) return (side.bid + side.ask) / 2;
  return side.last > 0 ? side.last : null;
}

function leg(chain: OptionChain, action: TradeLeg["action"], type: TradeLeg["type"], strike: number) {
  const price = priceOf(chain.strikes.find((s) => s.strike === strike)?.[type]);
  return price === null ? null : { action, type, strike, price };
}

/** The bought leg: the priced strike closest to WIDTH further out of the money than the short one. */
function wing(chain: OptionChain, type: TradeLeg["type"], short: number) {
  const target = type === "call" ? short + WIDTH : short - WIDTH;
  const strikes = chain.strikes
    .filter((s) => (type === "call" ? s.strike > short : s.strike < short) && priceOf(s[type]) !== null)
    .map((s) => s.strike)
    .sort((a, b) => Math.abs(a - target) - Math.abs(b - target));
  return strikes.length ? leg(chain, "Buy", type, strikes[0]) : null;
}

/** A condor's short put: below the price, delta closest to the pick's short call. */
function condorPut(chain: OptionChain, call: number, delta: number) {
  const distance = (side: ChainSide | null) => Math.abs(Math.abs(side?.delta ?? 0) - delta);
  const rows = chain.strikes
    .filter((s) => s.strike < chain.spot && s.strike < call && s.put?.delta != null && priceOf(s.put) !== null)
    .sort((a, b) => distance(a.put) - distance(b.put));
  return rows.length ? leg(chain, "Sell", "put", rows[0].strike) : null;
}

/** The pick's own bought call when it has one, else a wing about WIDTH out. */
function callWing(chain: OptionChain, pick: WeeklyPick, strike: number) {
  return pick.long_strike ? leg(chain, "Buy", "call", pick.long_strike) : wing(chain, "call", strike);
}

/**
 * The strategy's legs around the pick's short strike, priced from the chain. Null when the pick has
 * no contract, the strategy does not fit its option type, or a leg has no price.
 */
export function buildPickTrade(slug: string, pick: WeeklyPick, chain: OptionChain): PickTrade | null {
  const { side, strike } = pick;
  if (side === "stock" || strike === null) return null;

  let legs: (TradeLeg | null)[];
  if (slug === "cash-secured-put" && side === "put") {
    legs = [leg(chain, "Sell", "put", strike)];
  } else if ((slug === "put-credit-spread" && side === "put") || (slug === "call-credit-spread" && side === "call")) {
    const bought = side === "call" ? callWing(chain, pick, strike) : wing(chain, side, strike);
    legs = [leg(chain, "Sell", side, strike), bought];
  } else if (slug === "iron-condor" && side === "call") {
    const put = condorPut(chain, strike, Math.abs(pick.delta ?? DEFAULT_DELTA));
    legs = [put && wing(chain, "put", put.strike), put, leg(chain, "Sell", "call", strike), callWing(chain, pick, strike)];
  } else {
    return null;
  }
  return summarize(legs);
}

/** Totals for a set of legs; null when one is missing. */
function summarize(candidates: (TradeLeg | null)[]): PickTrade | null {
  if (!candidates.every((l): l is TradeLeg => l !== null)) return null;
  const legs: TradeLeg[] = candidates;

  const credit = legs.reduce((sum, l) => sum + (l.action === "Sell" ? l.price : -l.price), 0);
  const shortPut = legs.find((l) => l.action === "Sell" && l.type === "put");
  const shortCall = legs.find((l) => l.action === "Sell" && l.type === "call");
  const width = (type: TradeLeg["type"]) => {
    const [a, b] = legs.filter((l) => l.type === type);
    return a && b ? Math.abs(a.strike - b.strike) : 0;
  };
  // A single short put can lose down to a zero share price. Spreads: only one side can finish in the money.
  const risk = legs.length === 1 ? legs[0].strike : Math.max(width("put"), width("call"));

  return {
    legs,
    credit,
    maxProfit: credit * 100,
    maxLoss: (risk - credit) * 100,
    breakevens: [
      ...(shortPut ? [shortPut.strike - credit] : []),
      ...(shortCall ? [shortCall.strike + credit] : []),
    ],
  };
}

/** Limits alpha uses for a contract (BR-017, BR-018): spread at most 10%, open interest at least 500. */
const MAX_SPREAD = 0.1;
const MIN_OPEN_INTEREST = 500;

function isLiquid(side: ChainSide): boolean {
  const mid = (side.bid + side.ask) / 2;
  return side.bid > 0 && side.ask >= side.bid && (side.ask - side.bid) / mid <= MAX_SPREAD
    && side.open_interest >= MIN_OPEN_INTEREST;
}

/** The out-of-the-money short strike in the delta range, a liquid one first, closest to the middle. */
function shortLeg(chain: OptionChain, type: TradeLeg["type"], min: number, max: number) {
  const distance = (side: ChainSide) => Math.abs(Math.abs(side.delta ?? 0) - (min + max) / 2);
  const rows = chain.strikes.flatMap((s) => {
    const side = s[type];
    const otm = type === "call" ? s.strike > chain.spot : s.strike < chain.spot;
    const delta = Math.abs(side?.delta ?? 0);
    return side && otm && delta >= min && delta <= max && priceOf(side) !== null ? [{ strike: s.strike, side }] : [];
  });
  rows.sort((a, b) => Number(isLiquid(b.side)) - Number(isLiquid(a.side)) || distance(a.side) - distance(b.side));
  const best = rows[0];
  const chosen = best && leg(chain, "Sell", type, best.strike);
  return chosen ? { leg: chosen, liquid: isLiquid(best.side) } : null;
}

/** Which short options each recommended strategy sells. */
const SHORT_SIDES: Record<string, TradeLeg["type"][]> = {
  "Cash-Secured Put": ["put"],
  "Put Credit Spread": ["put"],
  "Call Credit Spread": ["call"],
  "Iron Condor": ["put", "call"],
};

/**
 * A trade for one recommended strategy from a chain, inside the layer's delta range. `liquid` is
 * false when a short leg misses the spread or open-interest limit. Null when no sound trade exists.
 */
export function buildIdeaTrade(
  strategy: string,
  chain: OptionChain,
  delta: { min: number; max: number },
): (PickTrade & { liquid: boolean }) | null {
  const sides = SHORT_SIDES[strategy];
  if (!sides) return null;
  let liquid = true;
  const legs = sides.flatMap((type) => {
    const short = shortLeg(chain, type, delta.min, delta.max);
    if (!short) return [null];
    liquid &&= short.liquid;
    if (strategy === "Cash-Secured Put") return [short.leg];
    const long = wing(chain, type, short.leg.strike);
    return type === "put" ? [long, short.leg] : [short.leg, long];
  });
  const trade = summarize(legs);
  // No credit, or more credit than the width, means the quotes are stale or wrong.
  return trade && trade.credit > 0 && trade.maxLoss > 0 ? { ...trade, liquid } : null;
}

/** The listed expiry inside the DTE window that is closest to its middle. */
export function chooseExpiry(expiries: string[], dteMin: number, dteMax: number): string | null {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const dated = expiries
    .map((e) => ({ e, days: Math.round((new Date(`${e}T00:00:00`).getTime() - today.getTime()) / 86_400_000) }))
    .filter((x) => x.days >= dteMin && x.days <= dteMax)
    .sort((a, b) => Math.abs(a.days - (dteMin + dteMax) / 2) - Math.abs(b.days - (dteMin + dteMax) / 2));
  return dated[0]?.e ?? null;
}
