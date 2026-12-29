import { describe, expect, it } from "vitest";

import { overallScore, tradeScore } from "./rankTrades";

const context = { spot: 100, dte: 365, realizedVol: 0.1, support: [90], resistance: [110] };
const clean = { label: "x", role: "sold" as const, issues: [] };
const trade = {
  legs: [{ action: "Sell" as const, type: "put" as const, strike: 85, price: 2 }],
  credit: 2,
  maxProfit: 200,
  maxLoss: 800,
  breakevens: [83],
  checks: [clean],
};

describe("tradeScore", () => {
  it("gives full marks to a paid, liquid trade far under support", () => {
    expect(tradeScore(trade, context)).toBe(100);
  });

  it("scores less for thin liquidity, a near breakeven and a strike above support", () => {
    const weak = {
      ...trade,
      legs: [{ ...trade.legs[0], strike: 95 }],
      breakevens: [100],
      checks: [{ ...clean, issues: ["spread 22%"] }],
    };
    expect(tradeScore(weak, context)).toBeCloseTo(35);
  });

  it("leaves out what is unknown", () => {
    expect(tradeScore(trade, { ...context, realizedVol: null, support: [] })).toBe(100);
  });
});

it("weights conditions 60% and the trade 40%", () => {
  expect(overallScore(100, 50)).toBe(80);
});
