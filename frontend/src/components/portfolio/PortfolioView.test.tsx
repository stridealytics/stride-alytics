import { cleanup, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { alert, SUMMARY_COUNTS } from "../../test/fixtures";
import { renderWithRouter } from "../../test/utils";
import { PortfolioView } from "./PortfolioView";

vi.mock("../../api/endpoints", () => ({
  portfolioApi: { list: vi.fn(), summary: vi.fn(), create: vi.fn() },
  tradesApi: { list: vi.fn(), listAll: vi.fn(), create: vi.fn(), close: vi.fn() },
  alertsApi: { exits: vi.fn() },
  gateApi: { master: vi.fn(), check: vi.fn() },
  sizingApi: { calculate: vi.fn() },
  symbolsApi: { names: vi.fn().mockResolvedValue({}) },
}));
vi.mock("../../api/download", () => ({ downloadFile: vi.fn().mockResolvedValue(undefined) }));

import { alertsApi, gateApi, portfolioApi, tradesApi } from "../../api/endpoints";

const trade = (over = {}) => ({
  trade_id: "t1",
  portfolio_id: "p1",
  symbol: "AAPL",
  trade_type: "put" as const,
  direction: "short" as const,
  quantity: 1,
  entry_price: 2,
  exit_price: null,
  entry_date: "2026-01-05",
  exit_date: null,
  pnl: 0,
  open: true,
  ...over,
});

const page = (data: ReturnType<typeof trade>[]) => ({ success: true, data, total: data.length, limit: 200, offset: 0 });

const positions = [alert({ trade_id: "t1", symbol: "AAPL" }), alert({ trade_id: "t2", symbol: "MSFT" })];

function localToday(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

describe("Portfolio", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(portfolioApi.list).mockResolvedValue({
      success: true,
      data: [
        { id: "p1", name: "Main", description: null },
        { id: "p2", name: "Spare", description: null },
      ],
    });
    vi.mocked(portfolioApi.summary).mockRejectedValue(new Error("not needed"));
    vi.mocked(gateApi.master).mockRejectedValue(new Error("not needed"));
    vi.mocked(alertsApi.exits).mockResolvedValue({
      alerts: positions,
      summary: SUMMARY_COUNTS,
      unacknowledged_critical: 0,
      open_positions: 2,
    } as never);
    const open = [trade(), trade({ trade_id: "t2", symbol: "MSFT", portfolio_id: "p2" })];
    vi.mocked(tradesApi.listAll).mockResolvedValue(page(open));
    vi.mocked(tradesApi.close).mockResolvedValue(trade({ exit_price: 3.25, open: false }));
  });

  afterEach(cleanup);

  const row = async (symbol: string) => (await screen.findByText(symbol)).closest("tr")!;

  it("shows every open position, or only the chosen portfolio's", async () => {
    renderWithRouter(<PortfolioView />);
    await row("AAPL");
    expect(screen.getByText("MSFT")).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Portfolio"), "p2");
    await waitFor(() => expect(screen.queryByText("AAPL")).not.toBeInTheDocument());
    expect(screen.getByText("MSFT")).toBeInTheDocument();
  });

  it("closes at the price the user typed, and only when it is positive", async () => {
    const user = userEvent.setup();
    renderWithRouter(<PortfolioView />);
    const aapl = await row("AAPL");

    await user.click(within(aapl).getByRole("button", { name: "Close" }));
    const confirm = within(aapl).getByRole("button", { name: "Confirm" });
    expect(confirm).toBeDisabled();

    await user.type(within(aapl).getByLabelText("Exit price for AAPL"), "3.25");
    await user.click(confirm);
    await waitFor(() =>
      expect(tradesApi.close).toHaveBeenCalledWith("t1", { exit_price: 3.25, exit_date: localToday() }),
    );
    // The positions are fetched again so the closed one can drop off.
    await waitFor(() => expect(alertsApi.exits).toHaveBeenCalledTimes(2));
  });

  it("supports Escape to cancel without recording anything", async () => {
    const user = userEvent.setup();
    renderWithRouter(<PortfolioView />);
    const aapl = await row("AAPL");

    await user.click(within(aapl).getByRole("button", { name: "Close" }));
    await user.type(within(aapl).getByLabelText("Exit price for AAPL"), "{Escape}");
    expect(within(aapl).getByRole("button", { name: "Close" })).toBeInTheDocument();
    expect(tradesApi.close).not.toHaveBeenCalled();
  });

  it("opens on the tab named in the address", async () => {
    vi.mocked(tradesApi.listAll).mockResolvedValue(page([trade({ symbol: "XOM", open: false, pnl: 40 })]));
    renderWithRouter(<PortfolioView />, "/portfolio?tab=history");
    const xom = await row("XOM");
    expect(within(xom).getByText("Closed")).toBeInTheDocument();
    expect(within(xom).getByText("+$40.00")).toHaveClass("text-green-700");
  });

  it("says when positions cannot be loaded", async () => {
    vi.mocked(alertsApi.exits).mockRejectedValue(new Error("boom"));
    renderWithRouter(<PortfolioView />);
    expect(await screen.findByText("Could not load your positions. Try refreshing.")).toBeInTheDocument();
  });
});
