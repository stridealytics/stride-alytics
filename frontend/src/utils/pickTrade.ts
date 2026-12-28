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

/** True outside US stock market hours (9:30–16:00 Eastern, weekdays; holidays are not tracked). */
export function isMarketClosed(now: Date = new Date()): boolean {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    weekday: "short",
    hour: "numeric",
    minute: "numeric",
    hourCycle: "h23",
  }).formatToParts(now);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  const minutes = Number(get("hour")) * 60 + Number(get("minute"));
  return ["Sat", "Sun"].includes(get("weekday")) || minutes < 9 * 60 + 30 || minutes >= 16 * 60;
}

/** What is wrong with one option's quote against the limits, in plain words; empty when it passes. */
export function legIssues(side: ChainSide | null | undefined, closed = false): string[] {
  if (!side) return ["no quote"];
  const issues: string[] = [];
  if (side.bid > 0 && side.ask >= side.bid) {
    const spread = (side.ask - side.bid) / ((side.bid + side.ask) / 2);
    if (spread > MAX_SPREAD) {
      issues.push(`spread ${Math.round(spread * 100)}% (limit ${Math.round(MAX_SPREAD * 100)}%)`);
    }
  } else if (!closed) {
    // With the market shut a missing bid or ask is expected, so it is not called a liquidity problem.
    issues.push("no live bid or ask");
  }
  if (side.open_interest < MIN_OPEN_INTEREST) {
    issues.push(`open interest ${side.open_interest} (minimum ${MIN_OPEN_INTEREST})`);
  }
  return issues;
}

/** The out-of-the-money short strike in the delta range, a liquid one first, closest to the middle. */
function shortLeg(chain: OptionChain, type: TradeLeg["type"], min: number, max: number, closed: boolean) {
  const distance = (side: ChainSide) => Math.abs(Math.abs(side.delta ?? 0) - (min + max) / 2);
  const clean = (side: ChainSide) => legIssues(side, closed).length === 0;
  const rows = chain.strikes.flatMap((s) => {
    const side = s[type];
    const otm = type === "call" ? s.strike > chain.spot : s.strike < chain.spot;
    const delta = Math.abs(side?.delta ?? 0);
    return side && otm && delta >= min && delta <= max && priceOf(side) !== null ? [{ strike: s.strike, side }] : [];
  });
  rows.sort((a, b) => Number(clean(b.side)) - Number(clean(a.side)) || distance(a.side) - distance(b.side));
  const best = rows[0];
  const chosen = best && leg(chain, "Sell", type, best.strike);
  return chosen ? { leg: chosen } : null;
}

/** Which short options each recommended strategy sells. */
const SHORT_SIDES: Record<string, TradeLeg["type"][]> = {
  "Cash-Secured Put": ["put"],
  "Put Credit Spread": ["put"],
  "Call Credit Spread": ["call"],
  "Iron Condor": ["put", "call"],
};

/** The liquidity result of one leg of an example trade. */
export interface LegCheck {
  label: string;
  role: "sold" | "bought";
  issues: string[];
}

/**
 * A trade for one recommended strategy from a chain, inside the layer's delta range. `checks` holds
 * the liquidity result of every leg, sold and bought; `liquid` is true when none has an issue.
 * `closed` is true when the market is shut and a leg had no bid or ask. Null when no sound trade exists.
 */
export function buildIdeaTrade(
  strategy: string,
  chain: OptionChain,
  delta: { min: number; max: number },
  now: Date = new Date(),
): (PickTrade & { liquid: boolean; checks: LegCheck[]; closed: boolean }) | null {
  const sides = SHORT_SIDES[strategy];
  if (!sides) return null;
  const marketClosed = isMarketClosed(now);
  const legs = sides.flatMap((type) => {
    const short = shortLeg(chain, type, delta.min, delta.max, marketClosed);
    if (!short) return [null];
    if (strategy === "Cash-Secured Put") return [short.leg];
    const long = wing(chain, type, short.leg.strike);
    return type === "put" ? [long, short.leg] : [short.leg, long];
  });
  const trade = summarize(legs);
  // No credit, or more credit than the width, means the quotes are stale or wrong.
  if (!trade || trade.credit <= 0 || trade.maxLoss <= 0) return null;
  const quoteOf = (l: TradeLeg) => chain.strikes.find((s) => s.strike === l.strike)?.[l.type];
  const checks = trade.legs.map((l) => ({
    label: `${chain.symbol} ${l.strike}${l.type === "call" ? "C" : "P"}`,
    role: l.action === "Sell" ? ("sold" as const) : ("bought" as const),
    issues: legIssues(quoteOf(l), marketClosed),
  }));
  const unquoted = trade.legs.some((l) => {
    const q = quoteOf(l);
    return !q || !(q.bid > 0 && q.ask >= q.bid);
  });
  return {
    ...trade,
    liquid: checks.every((c) => c.issues.length === 0),
    checks,
    closed: marketClosed && unquoted,
  };
}

/** True when a chain holds market prices, live or saved earlier; synthetic ones are never shown. */
export function hasRealPrices(chain: OptionChain | null | undefined): chain is OptionChain {
  return chain?.source === "live" || chain?.source === "saved";
}

/** The warning for saved prices, with when they were fetched; null for any other chain. */
export function savedPriceNote(chain: OptionChain | null | undefined): string | null {
  if (chain?.source !== "saved" || !chain.as_of) return null;
  const when = new Date(chain.as_of).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "America/New_York",
  });
  return `Last price, ${when} ET. Live prices are not available, so check your broker before trading.`;
}

/** Where the prices come from and how old they may be, for one line above the examples. */
export function priceSourceNote(fetchedAt: number, now: Date = new Date()): string {
  const when = new Date(fetchedAt).toLocaleString("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "America/New_York",
  });
  return (
    `Prices from Yahoo Finance, usually delayed up to 15 minutes. Loaded ${when} ET.` +
    (isMarketClosed(now) ? " The market is closed, so these are the last session's prices." : "")
  );
}

/**
 * Other expiries to try when the usual one has no liquid contracts: the nearest ones to it that
 * still end before earnings (with `EARNINGS_GAP_DAYS` to spare), have `MIN_DTE` days or more, and
 * stay inside the strategy's longest window.
 */
export function nearbyExpiries(
  expiries: string[],
  usual: string,
  dteMax: number,
  earnings: string | null | undefined,
  count = 2,
): string[] {
  const latest = earnings ? dayCount(earnings) - EARNINGS_GAP_DAYS : Infinity;
  const base = dayCount(usual);
  return expiries
    .filter((e) => e !== usual)
    .map((e) => ({ e, d: dayCount(e) }))
    .filter((x) => x.d >= MIN_DTE && x.d <= Math.min(dteMax, latest))
    .sort((x, y) => Math.abs(x.d - base) - Math.abs(y.d - base))
    .slice(0, count)
    .map((x) => x.e);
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

/** An option must expire at least this many days before earnings, with at least `MIN_DTE` days left. */
export const EARNINGS_GAP_DAYS = 5;
export const MIN_DTE = 21;
/** The shortest expiry offered as a "Short-term" example when nothing longer fits. */
const SHORT_TERM_MIN_DTE = 7;

export interface ExpiryPlan {
  expiry: string | null;
  /** True for a 7–20 day expiry, used only because nothing longer ends before the event. */
  shortTerm: boolean;
  /** Why the expiry moved, or why none fits; null when the event changes nothing. */
  note: string | null;
}

const dayCount = (iso: string) => {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return Math.round((new Date(`${iso}T00:00:00`).getTime() - today.getTime()) / 86_400_000);
};

const shortDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-US", { dateStyle: "medium" });

/**
 * The expiry for an example trade. Without an earnings date, or when earnings are far off, it is
 * the usual one. Otherwise it is the latest expiry ending `EARNINGS_GAP_DAYS` before earnings with
 * at least `MIN_DTE` days left, then a short-term one if allowed, else none.
 */
export function planExpiry(
  expiries: string[],
  dteMin: number,
  dteMax: number,
  earnings: string | null | undefined,
  allowShortTerm: boolean,
): ExpiryPlan {
  const usual = chooseExpiry(expiries, dteMin, dteMax);
  if (!earnings) return { expiry: usual, shortTerm: false, note: null };
  const latest = dayCount(earnings) - EARNINGS_GAP_DAYS;
  // Earnings beyond the whole window, or an expiry that already ends in time, change nothing.
  if (latest >= dteMax || (usual && dayCount(usual) <= latest)) {
    return { expiry: usual, shortTerm: false, note: null };
  }
  const days = expiries.map((e) => ({ e, d: dayCount(e) }));
  const pick = (lo: number, hi: number) =>
    days.filter((x) => x.d >= lo && x.d <= hi).sort((a, b) => b.d - a.d)[0]?.e ?? null;
  const moved = pick(MIN_DTE, latest);
  if (moved) {
    return {
      expiry: moved,
      shortTerm: false,
      note: `Expiry moved to end ${EARNINGS_GAP_DAYS} days or more before earnings on ${shortDate(earnings)}.`,
    };
  }
  const short = allowShortTerm ? pick(SHORT_TERM_MIN_DTE, Math.min(latest, MIN_DTE - 1)) : null;
  if (short) {
    return {
      expiry: short,
      shortTerm: true,
      note: `Short-term: no longer expiry ends before earnings on ${shortDate(earnings)}.`,
    };
  }
  return {
    expiry: null,
    shortTerm: false,
    note: `Earnings are on ${shortDate(earnings)}. No expiry with ${MIN_DTE} or more days left ends ${EARNINGS_GAP_DAYS} days before them. Check again after ${shortDate(earnings)}.`,
  };
}
