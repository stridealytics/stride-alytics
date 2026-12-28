import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { PickSpread } from "../types";
import { SpreadSummary } from "./SpreadSummary";

const debit: PickSpread = {
  kind: "bull_call_debit",
  expiry: "2027-02-19",
  legs: [
    { action: "Buy", type: "call", strike: 100, price: 6, delta: 0.6 },
    { action: "Sell", type: "call", strike: 110, price: 2, delta: 0.3 },
  ],
  net: 4,
  max_profit: 6,
  max_loss: 4,
  targets: [7, 8.5],
  stop: 2,
};

describe("SpreadSummary", () => {
  it("shows both profit targets and the stop of a debit spread", () => {
    render(<SpreadSummary spread={debit} />);
    expect(screen.getByText(/Target 1: sell at \$7\.00/)).toBeTruthy();
    expect(screen.getByText(/Target 2: sell at \$8\.50/)).toBeTruthy();
    expect(screen.getByText(/Stop: sell at \$2\.00/)).toBeTruthy();
    expect(screen.getByText(/Net cost \$400\.00/)).toBeTruthy();
  });

  it("shows one buy-back target for an iron condor", () => {
    render(<SpreadSummary spread={{ ...debit, kind: "iron_condor", net: 1, targets: [0.5], stop: 2 }} />);
    expect(screen.getByText(/Take profit: buy back at \$0\.50/)).toBeTruthy();
    expect(screen.queryByText(/Target 2/)).toBeNull();
  });
});
