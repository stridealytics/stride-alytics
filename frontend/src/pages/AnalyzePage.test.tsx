import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithRouter } from "../test/utils";
import type { DataStatus, TickerAnalysis } from "../types";
import { AnalyzePage } from "./AnalyzePage";

vi.mock("../api/endpoints", () => ({
  analysisApi: { get: vi.fn() },
  watchlistApi: { list: vi.fn().mockResolvedValue([]) },
  analyticsApi: { chain: vi.fn() },
  picksApi: { list: vi.fn().mockResolvedValue({ success: true, data: [], week_of: null }) },
  marketApi: { tickers: vi.fn() },
}));

import { analysisApi, analyticsApi, marketApi, picksApi } from "../api/endpoints";

const liveQuote = (price: string, change_percent: string, source: "live" | "fallback" = "live") => ({
  success: true,
  source,
  data: { ACME: { symbol: "ACME", price, change: "0", change_percent } },
});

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
  valuation: {
    status: "undervalued", intrinsic_value: 180.5, gap_pct: 26.8, pe: 14.2, peg: 0.9, pb: 2.1, ps: 3.4,
    sector_pe: 22.5, sector_etf: "XLK", eps_ttm: 10, growth_rate: 31, growth_used: 25, growth_basis: "next_year",
    aaa_yield: 4.4, aaa_yield_is_default: true, is_relatively_cheap: true, is_relatively_expensive: false, method: "graham",
    roe_pct: 18.2, analyst_target: 165, analyst_target_gap_pct: 16, analyst_count: 24, data: ok,
  },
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
  recommendations_context: [],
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
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(marketApi.tickers).mockRejectedValue(new Error("no live quote"));
  });

  it("replaces the header price with the live one, without a warning for a small move", async () => {
    vi.mocked(analysisApi.get).mockResolvedValue(analysis);
    vi.mocked(marketApi.tickers).mockResolvedValue(liveQuote("143.10", "1.8") as never);
    open("/analyze/ACME");
    expect(await screen.findByText("143.10")).toBeInTheDocument();
    expect(screen.getByText("+1.80%")).toBeInTheDocument();
    expect(marketApi.tickers).toHaveBeenCalledWith(["ACME"]);
    expect(screen.getByText(/^Latest price · .+ ET/)).toBeInTheDocument();
    expect(screen.queryByText(/since this analysis/)).not.toBeInTheDocument();
  });

  it("warns when the live price has moved far from the analysis price", async () => {
    vi.mocked(analysisApi.get).mockResolvedValue(analysis);
    vi.mocked(marketApi.tickers).mockResolvedValue(liveQuote("148.00", "5.0") as never);
    open("/analyze/ACME");
    expect(await screen.findByText(/Price moved \+4\.0% since this analysis/)).toBeInTheDocument();
    expect(screen.getByText(/do not reflect this move/)).toBeInTheDocument();
  });

  it("keeps the analysis price when the quote is placeholder data or fails", async () => {
    vi.mocked(analysisApi.get).mockResolvedValue(analysis);
    vi.mocked(marketApi.tickers).mockResolvedValue(liveQuote("999.00", "9.9", "fallback") as never);
    open("/analyze/ACME");
    expect(await screen.findByText("142.30")).toBeInTheDocument();
    expect(screen.queryByText("999.00")).not.toBeInTheDocument();
    expect(screen.queryByText(/^(Latest|Stale) price · /)).not.toBeInTheDocument();
    expect(screen.getByText(/^as of /)).toBeInTheDocument();
    expect(screen.queryByText(/since this analysis/)).not.toBeInTheDocument();
  });

  it("shows the market state and its score as two items", async () => {
    vi.mocked(analysisApi.get).mockResolvedValue(analysis);
    open("/analyze/ACME");
    const score = await screen.findByText("Score", { selector: "dt" });
    expect(score.nextElementSibling).toHaveTextContent("31");
    expect(screen.getByText("State", { selector: "dt" }).nextElementSibling).toHaveTextContent(/^DEFENSIVE$/);
  });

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
    expect(screen.getByText("Undervalued")).toBeInTheDocument();
    expect(screen.getByText("Analyst target")).toBeInTheDocument();
    expect(screen.getByText("$165.00")).toBeInTheDocument();
    expect(screen.getByText("Relatively cheap on PEG and sector P/E.")).toBeInTheDocument();
    expect(screen.getByText(/next-year estimate 31\.0%, cut back.*default, live yield unavailable/)).toBeInTheDocument();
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

  it("shows a real trade with its expiry for each recommended strategy", async () => {
    const day = new Date();
    day.setDate(day.getDate() + 52);
    const expiry = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
    const side = (mid: number, delta: number) => ({ bid: mid - 0.05, ask: mid + 0.05, last: mid, delta, open_interest: 900 });
    vi.mocked(analysisApi.get).mockResolvedValue({
      ...analysis,
      catalysts: [{ kind: "earnings", event_date: "2099-01-01", label: "Earnings" }],
    });
    vi.mocked(analyticsApi.chain).mockResolvedValue({
      symbol: "ACME", spot: 142, source: "live", expiry, dte: 52, expiries: [expiry],
      strikes: [
        { strike: 125, call: null, put: side(0.8, -0.07) },
        { strike: 130, call: null, put: side(1.8, -0.14) },
        { strike: 155, call: side(1.7, 0.14), put: null },
        { strike: 160, call: side(0.7, 0.07), put: null },
      ],
    } as never);
    open("/analyze/ACME");
    // Ranked Iron Condor, then the other three as unranked examples.
    expect(await screen.findAllByText("ACME 130P")).toHaveLength(3);
    expect(screen.getAllByText("ACME 160C")).toHaveLength(2);
    expect(screen.getAllByText("Not ranked for this ticker.")).toHaveLength(3);
    // Only the ranked one has a place; scores stay hidden while trades are paused.
    expect(screen.getByText("#1 of 1")).toBeInTheDocument();
    expect(screen.queryByText(/^Overall /)).not.toBeInTheDocument();
    expect(screen.getByText("$200.00")).toBeInTheDocument(); // net credit
    expect(screen.getByText("$300.00")).toBeInTheDocument(); // max loss
    expect(screen.getAllByText(/\(52d\)/)).toHaveLength(4);
    expect(analyticsApi.chain).toHaveBeenLastCalledWith("ACME", expiry);
  });

  it("moves the expiry to end before earnings and says so", async () => {
    const ahead = (n: number) => {
      const d = new Date();
      d.setDate(d.getDate() + n);
      return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    };
    vi.mocked(analysisApi.get).mockResolvedValue({
      ...analysis,
      catalysts: [{ kind: "earnings", event_date: ahead(43), label: "Earnings" }],
    });
    const side = (mid: number, delta: number) => ({ bid: mid - 0.05, ask: mid + 0.05, last: mid, delta, open_interest: 900 });
    vi.mocked(analyticsApi.chain).mockResolvedValue({
      symbol: "ACME", spot: 142, source: "live", expiry: ahead(38), dte: 38, expiries: [ahead(17), ahead(38), ahead(59)],
      strikes: [
        { strike: 125, call: null, put: side(0.8, -0.07) },
        { strike: 130, call: null, put: side(1.8, -0.14) },
        { strike: 155, call: side(1.7, 0.14), put: null },
        { strike: 160, call: side(0.7, 0.07), put: null },
      ],
    } as never);
    open("/analyze/ACME");
    expect(await screen.findByText(/Expiry moved to end 5 days or more before earnings/)).toBeInTheDocument();
    expect(analyticsApi.chain).toHaveBeenLastCalledWith("ACME", ahead(38));
  });

  it("shows this week's pick for the ticker with its contract", async () => {
    vi.mocked(analysisApi.get).mockResolvedValue({
      ...analysis,
      catalysts: [{ kind: "earnings", event_date: "2099-01-01", label: "Earnings" }],
    });
    vi.mocked(picksApi.list).mockResolvedValue({
      success: true,
      week_of: "2026-12-14",
      data: [
        {
          id: "p1", symbol: "ACME", side: "call", strike: 155, expiry: "2027-01-15", entry_price: 1.7,
          rationale: "Bear Call Spread / Iron Condor; option score 7/9", week_of: "2026-12-14",
        },
      ],
    } as never);
    const side = (mid: number, delta: number) => ({ bid: mid - 0.05, ask: mid + 0.05, last: mid, delta, open_interest: 900 });
    vi.mocked(analyticsApi.chain).mockResolvedValue({
      symbol: "ACME", spot: 142, source: "live", expiry: "2027-01-15", dte: 27, expiries: ["2027-01-15"],
      strikes: [
        { strike: 125, call: null, put: side(0.8, -0.07) },
        { strike: 130, call: null, put: side(1.8, -0.14) },
        { strike: 155, call: side(1.7, 0.14), put: null },
        { strike: 160, call: side(0.7, 0.07), put: null },
      ],
    } as never);
    open("/analyze/ACME");
    expect(await screen.findByRole("link", { name: "Bear Call Spread" })).toHaveAttribute(
      "href",
      "/strategies/call-credit-spread?pick=p1",
    );
    expect(screen.getByText(/Sell the 155 call expiring Jan 15, 2027/)).toBeInTheDocument();
    // Both of the pick's strategies show their own legs and expiry.
    expect(screen.getAllByText("Expires 2027-01-15")).toHaveLength(2);
    expect(await screen.findAllByText("ACME 155C")).toHaveLength(2);
    expect(screen.getAllByText("ACME 160C")).toHaveLength(2);
    expect(screen.getByText("ACME 130P")).toBeInTheDocument();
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
