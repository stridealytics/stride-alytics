import { describe, expect, it } from "vitest";

import type { OptionChain, WeeklyPick } from "../types";
import { buildPickTrade } from "./pickTrade";

const quote = (price: number) => ({ bid: price - 0.02, ask: price + 0.02, last: price });
const chain = {
  spot: 100,
  strikes: [
    { strike: 80, call: null, put: quote(0.2) },
    { strike: 85, call: null, put: quote(0.4) },
    { strike: 90, call: null, put: quote(1.2) },
  ],
} as unknown as OptionChain;

describe("a weekly pick that is a put spread", () => {
  it("prices the bought put the pick chose, not one about $5 lower", () => {
    const pick = { side: "put", strike: 90, long_strike: 80 } as WeeklyPick;
    const trade = buildPickTrade("put-credit-spread", pick, chain);
    expect(trade?.legs.map((l) => `${l.action} ${l.strike}`)).toEqual(["Sell 90", "Buy 80"]);
    expect(trade?.maxLoss).toBeCloseTo(900);
  });
});
