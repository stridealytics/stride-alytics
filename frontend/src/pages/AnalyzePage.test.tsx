import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithRouter } from "../test/utils";
import type { DataStatus, TickerAnalysis } from "../types";
import { AnalyzePage } from "./AnalyzePage";

vi.mock("../api/endpoints", () => ({
  analysisApi: { get: vi.fn() },
  watchlistApi: { list: vi.fn().mockResolvedValue([]) },
}));

import { analysisApi } from "../api/endpoints";

const ok: DataStatus = { status: "available", source: "live", as_of: "2026-12-11", missing_fields: [] };
const gone: DataStatus = { status: "unavailable", source: "unavailable", as_of: null, missing_fields: [] };

const analysis: TickerAnalysis = {
  symbol: "ACME",
  company_name: "Acme Corporation",
  analyzed_at: "2026-12-12T12:00:00Z",
  layer: "base",
  quote: { price: 142.3, change_percent: 1.2, market_cap: 84e9, sector: "Technology", data: ok },
  regime: {
    score: 31, state: "DEFENSIVE", market_down: true, vix: 24.5, vix_percentile: 70,
    spy_price: 705.29, spy_ma200: 733.24, spy_date: "2026-12-11",
    components: {}, layer_split: { base: 80, growth: 20 }, data: ok,
  },
  technicals: {
    trend: "mixed",
    moving_averages: { sma_20: 139.8, sma_50: 144.1, sma_200: null, ema_20: 140, ema_50: 143, ema_200: null },
    rsi_14: 52, macd: null, adx_14: 18, atr_14: 3.1, atr_percent: 2.2,
    bollinger_position: 0.61, realized_vol_30d: 0.25, support: [137.2], resistance: [],
    data: { ...ok, status: "partial" },
  },
  volatility: {
    current_iv: 0.3, iv_reference: "atm_nearest_30d", iv_reference_dte: 27,
    iv_rank: null, iv_percentile: null, iv_history_days: 3, iv_history_needed: 200, data: ok,
  },
  relative_strength: { periods: [], data: gone },
  portfolio_correlation: {
    existing_exposure: { open_trades: 1, capital_at_risk: 4200, equity_pct: 4.3, bands: ["B"] },
    threshold: 0.85,
    relationships: [{ held_symbol: "MSFT", correlation: 0.88, status: "blocked" }],
    data: ok,
  },
  catalysts: [{ kind: "earnings", event_date: "2027-01-28", label: "Earnings" }],
  catalysts_data: { ...ok, status: "partial", missing_fields: ["macro"] },
  gate: {
    market_status: "blocked",
    entry_status: "paused",
    enforce_gate: true,
    rules: [{ rule_id: "BR-010", status: "blocked", message: "The broader market is down." }],
  },
  recommendations: [
    {
      strategy: "Iron Condor", rank: 1, match_score: 72.4, score_coverage: 80,
      availability: "limited", rationale: ["Ticker trend is mixed."],
      setup: {
        layer: "base", target_dte_min: 45, target_dte_max: 60, target_delta_min: 0.1,
        target_delta_max: 0.18, iv_rank_minimum: 30, iv_rank_check: "not_verified",
      },
    },
  ],
  recommendations_status: "ranked",
  recommendations_reason: null,
};

const open = (route: string) =>
  renderWithRouter(
    <Routes>
      <Route path="/analyze" element={<AnalyzePage />} />
      <Route path="/analyze/:symbol" element={<AnalyzePage />} />
    </Routes>,
    route,
  );

describe("AnalyzePage", () => {
  beforeEach(() => vi.clearAllMocks());

  it("shows only the search without a ticker", () => {
    open("/analyze");
    expect(screen.getByRole("heading", { name: "Analyze a ticker" })).toBeInTheDocument();
    expect(analysisApi.get).not.toHaveBeenCalled();
  });

  it("shows the analysis with the paused gate, exposure and unavailable sections", async () => {
    vi.mocked(analysisApi.get).mockResolvedValue(analysis);
    open("/analyze/acme");
    expect(await screen.findByText(/market is in a downtrend/)).toBeInTheDocument();
    expect(analysisApi.get).toHaveBeenCalledWith("ACME");
    expect(screen.getByText(/3.8% below its 200-day/)).toBeInTheDocument();
    expect(screen.getByText(/You already hold ACME/)).toBeInTheDocument();
    expect(screen.getByText("Blocked")).toBeInTheDocument();
    expect(screen.getByText("Unavailable right now.")).toBeInTheDocument();
    expect(screen.getByText((_, el) => el?.tagName === "SPAN" && el.textContent === "Earnings: Jan 28")).toBeInTheDocument();
  });

  it("ranks strategies for review only while the gate is blocked", async () => {
    vi.mocked(analysisApi.get).mockResolvedValue(analysis);
    open("/analyze/ACME");
    expect(await screen.findByText("1. Iron Condor")).toBeInTheDocument();
    expect(screen.queryByText("72 / 100")).not.toBeInTheDocument();
    expect(screen.getByText(/review only and scores are hidden/)).toBeInTheDocument();
    expect(screen.getByText(/IV Rank above\s+30\./)).toBeInTheDocument();
    expect(screen.getByText(/not verified: 3 of 200 days/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /stage/i })).not.toBeInTheDocument();
  });

  it("shows scores and the IV Rank result when trading is not paused", async () => {
    vi.mocked(analysisApi.get).mockResolvedValue({
      ...analysis,
      gate: { ...analysis.gate, entry_status: "contract_check_required", rules: [] },
      volatility: { ...analysis.volatility, iv_rank: 42, iv_history_days: 240 },
      recommendations: analysis.recommendations.map((r) => ({
        ...r,
        setup: { ...r.setup, iv_rank_check: "met" },
      })),
    });
    open("/analyze/ACME");
    expect(await screen.findByText("72/100")).toBeInTheDocument();
    expect(screen.getByText(/IV Rank 42, which meets the minimum/)).toBeInTheDocument();
  });

  it("explains a failure and offers a retry", async () => {
    vi.mocked(analysisApi.get).mockRejectedValue(
      Object.assign(new Error("ZZZZ is unknown, or its price data is unavailable."), {
        response: { status: 404 },
      }),
    );
    open("/analyze/ZZZZ");
    expect(await screen.findByRole("alert")).toHaveTextContent("ZZZZ is unknown");
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
    expect(analysisApi.get).toHaveBeenCalledTimes(1);
  });
});
