import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api/endpoints", () => ({
  dailyPicksApi: { list: vi.fn() },
  gateApi: { check: vi.fn() },
  analyticsApi: { chain: vi.fn() },
}));

import { analyticsApi, dailyPicksApi } from "../api/endpoints";
import { renderWithRouter } from "../test/utils";
import { DailyPicksPage } from "./DailyPicksPage";

const pick = (symbol: string, over: Record<string, unknown> = {}) => ({
  id: symbol,
  symbol,
  side: "put",
  strike: 90,
  expiry: "2027-02-19",
  entry_price: 1.2,
  target_price: 0.6,
  stop_loss: 2.4,
  rationale: "Short Put",
  confidence: 0.8,
  pick_date: "2026-12-30",
  price_change_pct: -1.8,
  compared_to: "2026-12-29",
  day_status: "new",
  days_listed: 1,
  daily_score: 86,
  daily_rank: 1,
  wait_reason: null,
  ...over,
});

describe("Daily picks page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(dailyPicksApi.list).mockResolvedValue({
      success: true,
      pick_date: "2026-12-30",
      data: [
        pick("AAA"),
        pick("BBB", { day_status: "repeat", days_listed: 3, wait_reason: "Sharp move.", daily_rank: 2 }),
      ],
      dropped: [{ symbol: "DDD", reason: "screen" }],
    } as never);
  });

  it("shows the daily labels and what was dropped", async () => {
    renderWithRouter(<DailyPicksPage />);
    expect(await screen.findByText("Day 3")).toBeInTheDocument();
    expect(screen.getAllByText("Daily Score 86")).toHaveLength(2);
    expect(screen.getByText("Sharp move.")).toBeInTheDocument();
    expect(screen.getByText("Dropped Today (1)")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Short Put" })[0]).toHaveAttribute(
      "href",
      "/strategies/cash-secured-put?pick=AAA&list=daily",
    );
  });

  it("filters out the picks to wait on", async () => {
    renderWithRouter(<DailyPicksPage />);
    await userEvent.click(await screen.findByLabelText("Hide Wait"));
    expect(screen.queryByText("Sharp move.")).not.toBeInTheDocument();
  });

  it("asks for a current price only when pressed", async () => {
    vi.mocked(analyticsApi.chain).mockResolvedValue({
      source: "live",
      expiry: "2027-02-19",
      strikes: [{ strike: 90, put: { bid: 0.8, ask: 1.0, last: 0 }, call: null }],
    } as never);
    renderWithRouter(<DailyPicksPage />);
    const [button] = await screen.findAllByRole("button", { name: "Check Current Price" });
    expect(analyticsApi.chain).not.toHaveBeenCalled();
    await userEvent.click(button!);
    expect(await screen.findByText("$0.90")).toBeInTheDocument();
    expect(screen.getByText(/\(-25%\)/)).toBeInTheDocument();
  });

  it("says so when there is no current price", async () => {
    vi.mocked(analyticsApi.chain).mockResolvedValue({
      source: "synthetic",
      expiry: "2027-02-19",
      strikes: [],
    } as never);
    renderWithRouter(<DailyPicksPage />);
    const [button] = await screen.findAllByRole("button", { name: "Check Current Price" });
    await userEvent.click(button!);
    expect(await screen.findByText(/current price is not available/i)).toBeInTheDocument();
  });
});

describe("a watch only pick card", () => {
  it("shows Waiting for Recovery once, under the confidence and outside the notice", async () => {
    const tag = (label: string, banned: boolean) => ({ label, banned, rule: `${label} rule` });
    vi.mocked(dailyPicksApi.list).mockResolvedValue({
      success: true,
      pick_date: "2026-12-30",
      data: [
        pick("AAA", {
          blocked_reason: "Market is below its 200-day average, so no new trades yet.",
          blocked_tags: [tag("Unlimited Loss Risk", true), tag("Waiting for Recovery", false)],
        }),
      ],
      dropped: [],
    } as never);

    renderWithRouter(<DailyPicksPage />);
    const waiting = await screen.findByRole("button", { name: "Waiting for Recovery" });
    const notice = screen.getByText("Watch only · not tradable now").closest("div.border-l-4");
    expect(waiting.closest("header")).toHaveTextContent("80% confidence");
    expect(notice).not.toContainElement(waiting);
    expect(notice).toContainElement(screen.getByRole("button", { name: "Unlimited Loss Risk" }));
  });
});
