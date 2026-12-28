import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ChainSide, OptionChain } from "../types";
import {
  buildIdeaTrade,
  hasRealPrices,
  isMarketClosed,
  legIssues,
  nearbyExpiries,
  priceSourceNote,
  savedPriceNote,
} from "./pickTrade";

const side = (bid: number, ask: number, delta: number, openInterest: number): ChainSide =>
  ({ bid, ask, last: (bid + ask) / 2, delta, open_interest: openInterest }) as ChainSide;

const chain = (shortPut: ChainSide): OptionChain =>
  ({
    symbol: "ACME",
    spot: 142,
    source: "live",
    expiry: "2027-01-29",
    dte: 38,
    expiries: [],
    strikes: [
      { strike: 125, call: null, put: side(0.78, 0.82, -0.07, 900) },
      { strike: 130, call: null, put: shortPut },
    ],
  }) as OptionChain;

const OPEN = new Date("2026-12-22T17:00:00Z"); // Tuesday 12:00 Eastern
const SATURDAY = new Date("2026-12-26T17:00:00Z");

describe("market hours", () => {
  it("is closed at night, before the open and at weekends", () => {
    expect(isMarketClosed(OPEN)).toBe(false);
    expect(isMarketClosed(new Date("2026-12-23T01:00:00Z"))).toBe(true); // 20:00 Eastern
    expect(isMarketClosed(new Date("2026-12-22T14:00:00Z"))).toBe(true); // 09:00 Eastern
    expect(isMarketClosed(SATURDAY)).toBe(true);
  });
});

describe("legIssues", () => {
  it("names each failed limit with its number", () => {
    expect(legIssues(side(1.4, 1.8, -0.14, 180))).toEqual([
      "spread 25% (limit 10%)",
      "open interest 180 (minimum 500)",
    ]);
    expect(legIssues(side(1.38, 1.42, -0.14, 900))).toEqual([]);
    expect(legIssues(null)).toEqual(["no quote"]);
  });

  it("does not call a missing bid a liquidity problem while the market is closed", () => {
    expect(legIssues(side(0, 0, -0.14, 900))).toEqual(["no live bid or ask"]);
    expect(legIssues(side(0, 0, -0.14, 900), true)).toEqual([]);
  });
});

describe("buildIdeaTrade checks", () => {
  it("checks the sold and the bought leg", () => {
    const trade = buildIdeaTrade("Put Credit Spread", chain(side(1.4, 1.8, -0.14, 180)), { min: 0.1, max: 0.18 }, OPEN);
    expect(trade?.liquid).toBe(false);
    expect(trade?.checks).toEqual([
      { label: "ACME 125P", role: "bought", issues: [] },
      { label: "ACME 130P", role: "sold", issues: ["spread 25% (limit 10%)", "open interest 180 (minimum 500)"] },
    ]);
    const bad = buildIdeaTrade("Put Credit Spread", chain(side(1.38, 1.42, -0.14, 900)), { min: 0.1, max: 0.18 }, OPEN);
    expect(bad?.liquid).toBe(true);
  });

  it("flags a closed market instead of a quote problem", () => {
    const empty = chain({ ...side(0, 0, -0.14, 900), last: 1.5 });
    const open = buildIdeaTrade("Put Credit Spread", empty, { min: 0.1, max: 0.18 }, OPEN);
    expect(open?.checks[1].issues).toEqual(["no live bid or ask"]);
    const closed = buildIdeaTrade("Put Credit Spread", empty, { min: 0.1, max: 0.18 }, SATURDAY);
    expect(closed?.liquid).toBe(true);
    expect(closed?.closed).toBe(true);
  });
});

describe("price source and nearby expiries", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-22T12:00:00"));
  });
  afterEach(() => vi.useRealTimers());

  it("says where the prices come from, and when the market is closed", () => {
    expect(priceSourceNote(OPEN.getTime(), OPEN)).toMatch(/Yahoo Finance, usually delayed up to 15 minutes\. Loaded Dec 22, 2026, 12:00 PM ET\.$/);
    expect(priceSourceNote(SATURDAY.getTime(), SATURDAY)).toContain("last session's prices");
  });

  it("offers the nearest expiries that still end before earnings", () => {
    const list = ["2027-01-08", "2027-01-15", "2027-01-29", "2027-02-19"];
    // Earnings Feb 3: only Jan 15 and Jan 29 end 5 days before and have 21 days or more left.
    expect(nearbyExpiries(list, "2027-02-19", 60, "2027-02-03")).toEqual(["2027-01-29", "2027-01-15"]);
    expect(nearbyExpiries(list, "2027-01-29", 60, null, 1)).toEqual(["2027-01-15"]);
  });
});

describe("saved prices", () => {
  const at = (source: string) => ({ source, as_of: "2026-12-28T17:30:00+00:00" }) as OptionChain;

  it("are used like live ones and say when they are from", () => {
    expect(hasRealPrices(at("saved"))).toBe(true);
    expect(hasRealPrices(at("synthetic"))).toBe(false);
    expect(savedPriceNote(at("saved"))).toContain("Last price, Dec 28, 12:30 PM ET");
    expect(savedPriceNote(at("live"))).toBeNull();
  });
});
