import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithClient } from "../test/utils";
import type { RecommendationRow } from "../types";
import { toCsv, totals } from "../utils/paper";
import { RecommendationHistoryPage } from "./RecommendationHistoryPage";

vi.mock("../api/endpoints", () => ({ paperApi: { history: vi.fn() } }));

import { paperApi } from "../api/endpoints";

const row = (over: Partial<RecommendationRow> = {}): RecommendationRow => ({
  week_of: "2026-01-05",
  symbol: "AAA",
  company_name: null,
  strategy: "short_put",
  strategy_name: "Short Put",
  variant: "",
  published: true,
  price_then: 100,
  price_now: 95,
  price_change: -5,
  price_tone: "green",
  breakevens: [88.5],
  short_strikes: [90],
  expiry: "2026-03-20",
  time_exit: "2026-02-27",
  status: "stopped_out",
  tracked_since: null,
  closed_on: "2026-01-09",
  pnl: -151.3,
  pnl_percent: -1.7,
  result: "loss",
  expiry_pnl: 148.7,
  split: false,
  ...over,
});

describe("Recommendation history page", () => {
  it("shows results with colour and the status meaning as a tooltip", async () => {
    vi.mocked(paperApi.history).mockResolvedValue({
      success: true,
      data: [row(), row({ symbol: "BBB", status: "no_contract", pnl: null, result: null, expiry_pnl: null })],
    });
    renderWithClient(<RecommendationHistoryPage />);
    expect(await screen.findByTitle("Closed at the stop loss.")).toHaveTextContent("Stopped out");
    expect(screen.getByText("-$151.30 (-1.7%)")).toHaveClass("text-red-700");
    expect(screen.getByText("$148.70")).toHaveClass("text-green-700");
    await userEvent.type(screen.getByLabelText("Ticker"), "bbb");
    expect(screen.queryByTitle("Closed at the stop loss.")).not.toBeInTheDocument();
  });

  it("counts a debit spread once and keeps text out of spreadsheet formulas", () => {
    expect(totals([row({ variant: "A" }), row({ variant: "B" })]).closed).toBe(1);
    const csv = toCsv([row({ company_name: "=cmd" })]);
    expect(csv).toContain('"\'=cmd"');
    expect(csv).toContain('"-151.3"');
  });
});
