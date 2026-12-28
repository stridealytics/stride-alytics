import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderWithClient } from "../test/utils";
import { PaperResultsPage } from "./PaperResultsPage";

vi.mock("../api/endpoints", () => ({ paperApi: { report: vi.fn() } }));

import { paperApi } from "../api/endpoints";

const row = {
  strategy: "bull_call_debit",
  variant: "B",
  published: false,
  open: 2,
  closed: 4,
  win_rate: 50,
  average_win: 80,
  average_loss: -60,
  profit_per_trade: 10,
  total_profit: 40,
  return_on_risk: 2.5,
  worst_losing_run: 2,
  worst_losing_run_amount: -120,
  too_early: true,
};

describe("Paper results page", () => {
  it("shows each strategy and flags a small sample", async () => {
    vi.mocked(paperApi.report).mockResolvedValue({ success: true, data: [row], minimum_trades: 30 });
    renderWithClient(<PaperResultsPage />);
    expect(await screen.findByText(/Bull call debit spread/)).toBeInTheDocument();
    expect(screen.getByText("Too early to judge")).toBeInTheDocument();
    expect(screen.getByText("Filtered out")).toBeInTheDocument();
    expect(screen.getByText("4 of 30")).toBeInTheDocument();
    expect(screen.getByText("2 (-$120.00)")).toBeInTheDocument();
  });
});
