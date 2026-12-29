import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithRouter } from "../test/utils";
import { PicksPage } from "./PicksPage";
import { StrategyDetailPage } from "./StrategyGuidePage";

vi.mock("../api/endpoints", () => ({
  picksApi: { list: vi.fn() },
  gateApi: { check: vi.fn() },
  analyticsApi: { chain: vi.fn() },
  analysisApi: { get: vi.fn() },
  marketApi: { tickers: vi.fn().mockResolvedValue({ success: true, data: {} }) },
}));

import { analysisApi, analyticsApi, picksApi } from "../api/endpoints";

const pick = {
  id: "p1",
  symbol: "NVDA",
  side: "call",
  strike: 500,
  expiry: "2027-01-15",
  delta: 0.15,
  entry_price: 3.4,
  target_price: 1.7,
  stop_loss: 6.8,
  rationale: "Bear Call Spread / Iron Condor; option score 7/9",
  confidence: 0.8,
  week_of: "2026-12-14",
};

const side = (mid: number, delta: number) => ({ bid: mid - 0.1, ask: mid + 0.1, last: mid, delta });
const chain = (source: string) => ({
  symbol: "NVDA",
  spot: 468,
  source,
  strikes: [
    { strike: 430, call: null, put: side(1, -0.08) },
    { strike: 435, call: null, put: side(2, -0.15) },
    { strike: 500, call: side(3.5, 0.15), put: null },
    { strike: 505, call: side(2, 0.1), put: null },
  ],
});

const app = (
  <Routes>
    <Route path="/" element={<PicksPage />} />
    <Route path="/strategies/:strategy" element={<StrategyDetailPage />} />
  </Routes>
);

describe("Weekly pick strategy links", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(picksApi.list).mockResolvedValue({ success: true, data: [pick], week_of: "2026-12-14" } as never);
    vi.mocked(analyticsApi.chain).mockResolvedValue(chain("live") as never);
    vi.mocked(analysisApi.get).mockRejectedValue(new Error("offline"));
  });

  it("links each strategy of a pick", async () => {
    renderWithRouter(app);
    expect(await screen.findByRole("link", { name: "Bear Call Spread" })).toHaveAttribute(
      "href",
      "/strategies/call-credit-spread?pick=p1",
    );
    expect(screen.getByRole("link", { name: "Iron Condor" })).toHaveAttribute("href", "/strategies/iron-condor?pick=p1");
  });

  it("opens the strategy with the example and the pick's own trade", async () => {
    renderWithRouter(app);
    await userEvent.click(await screen.findByRole("link", { name: "Bear Call Spread" }));
    expect(await screen.findByText("NVDA 505C")).toBeInTheDocument();
    expect(screen.getAllByText("$150.00")).toHaveLength(2); // net credit and max profit
    expect(screen.getByText("$350.00")).toBeInTheDocument(); // max loss
    expect(screen.getByText("$501.50")).toBeInTheDocument(); // breakeven
  });

  it("marks the example as sample data when the live data cannot be loaded", async () => {
    renderWithRouter(app);
    await userEvent.click(await screen.findByRole("link", { name: "Bear Call Spread" }));
    expect(await screen.findByRole("note", {}, { timeout: 3000 })).toHaveTextContent(
      "Sample Data, Not Live Prices. Live data for NVDA could not be loaded.",
    );
  });

  it("shows the ticker's live trade instead of the sample", async () => {
    const expiry = new Date(Date.now() + 50 * 86_400_000).toISOString().slice(0, 10);
    vi.mocked(analyticsApi.chain).mockResolvedValue({ ...chain("live"), expiry, expiries: [expiry], dte: 50 } as never);
    vi.mocked(analysisApi.get).mockResolvedValue({
      symbol: "NVDA",
      catalysts: [],
      regime: { market_mode: "normal" },
      gate: { entry_status: "contract_check_required" },
      technicals: { realized_vol_30d: 0.3, support: [], resistance: [] },
      recommendations: [
        {
          strategy: "Call Credit Spread",
          match_score: 70,
          setup: { target_dte_min: 45, target_dte_max: 60, target_delta_min: 0.1, target_delta_max: 0.18 },
        },
      ],
    } as never);
    renderWithRouter(app);
    await userEvent.click(await screen.findByRole("link", { name: "Bear Call Spread" }));
    expect(await screen.findByRole("heading", { name: "Live Trade: NVDA" })).toBeInTheDocument();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
  });
});
