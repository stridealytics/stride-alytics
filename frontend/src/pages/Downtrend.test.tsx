import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { GateBanner } from "../components/gate/GateBanner";
import { renderWithClient, renderWithRouter } from "../test/utils";
import { PicksPage } from "./PicksPage";

vi.mock("../api/endpoints", () => ({
  picksApi: { list: vi.fn() },
  gateApi: { master: vi.fn(), check: vi.fn() },
}));

import { gateApi, picksApi } from "../api/endpoints";

describe("Downtrend mode (BR-110–117)", () => {
  beforeEach(() => vi.clearAllMocks());

  it("says only call credit spreads are allowed instead of clear to trade", async () => {
    vi.mocked(gateApi.master).mockResolvedValue({
      clear: true,
      status: "CLEAR TO TRADE",
      reasons: [],
      checked: [],
      not_evaluated: [],
      regime: { state: "DEFENSIVE", score: 30 },
      equity: 100000,
      min_equity: 0,
      enforce_gate: true,
      layer_split: { base: 80, growth: 20 },
      growth_locked: true,
      market_mode: "downtrend",
    } as never);
    renderWithClient(<GateBanner />);
    expect(await screen.findByText("Downtrend mode: only call credit spreads")).toBeInTheDocument();
    expect(screen.getByText(/Naked calls, leveraged inverse ETFs/)).toBeInTheDocument();
    expect(screen.queryByText("Clear to Trade")).not.toBeInTheDocument();
  });

  it("keeps a blocked pick visible, marked watch only", async () => {
    vi.mocked(picksApi.list).mockResolvedValue({
      success: true,
      week_of: "2026-12-14",
      data: [
        {
          id: "p1",
          symbol: "NVDA",
          side: "put",
          strike: 130,
          expiry: "2027-01-15",
          entry_price: 1.8,
          target_price: 0.9,
          stop_loss: 3.6,
          rationale: "Bull Put Spread",
          confidence: 0.8,
          week_of: "2026-12-14",
          blocked_reason: "New bullish trades are not allowed while the market block is on.",
          blocked_tags: [{ label: "Needs Stock to Hold Up", banned: true, rule: "No new bullish trades. (BR-113)" }],
        },
      ],
    } as never);
    renderWithRouter(<PicksPage />);
    expect(await screen.findByText(/New bullish trades are not allowed/)).toBeInTheDocument();
    const notice = screen.getByText("Watch only · not tradable now");
    // Before the strategy, so it is read first.
    const strategy = screen.getByText("Bull Put Spread");
    expect(notice.compareDocumentPosition(strategy)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(screen.getByText("80% confidence")).toBeInTheDocument();
    expect(screen.getByText("Buy back at")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Check Gate" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "More information" })).toHaveAccessibleDescription(
      /will not let you record it/,
    );
    expect(screen.getByRole("button", { name: "Needs Stock to Hold Up" })).toHaveAccessibleDescription(/BR-113/);
  });
});
