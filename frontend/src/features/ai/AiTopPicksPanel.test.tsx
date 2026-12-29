import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithRouter } from "../../test/utils";
import { AiTopPicksPanel } from "./AiTopPicksPanel";

vi.mock("./api", () => ({
  aiApi: { topPicks: vi.fn(), reviewTopPicks: vi.fn() },
}));

import { aiApi } from "./api";

const opinion = {
  verdict: "avoid",
  summary: "Earnings are too close.",
  business: "",
  contract: "",
  bull_case: [],
  bear_case: ["Weak margins"],
  risks: [],
  data_gaps: [],
  news_ids: [1],
  unverified_figures: [],
};

const data = (over = {}) => ({
  enabled: true,
  running: false,
  done: 0,
  total: 0,
  week_of: "2026-12-28",
  source: "auto",
  model: "test-model",
  reviewed_at: "2026-12-26T22:10:00Z",
  reviews: [
    {
      symbol: "NVDA",
      verdict: "avoid",
      error: null,
      opinion,
      news: [{ id: 1, title: "A headline", url: "https://example.com/a", publisher: "Wire", published: "2026-12-24" }],
    },
  ],
  comparison: null,
  unreviewed: [],
  ...over,
});

describe("AI view of the top 10", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(aiApi.topPicks).mockResolvedValue(data() as never);
    vi.mocked(aiApi.reviewTopPicks).mockResolvedValue({ total: 10 } as never);
  });

  it("stays closed until opened", async () => {
    renderWithRouter(<AiTopPicksPanel />);
    const show = await screen.findByRole("button", { name: "Show" });
    expect(screen.queryByText("Earnings are too close.")).not.toBeInTheDocument();
    await userEvent.click(show);
    expect(screen.getByText("Earnings are too close.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "A headline" })).toHaveAttribute("href", "https://example.com/a");
  });

  it("starts a review when asked", async () => {
    renderWithRouter(<AiTopPicksPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "Review top 10 now" }));
    expect(aiApi.reviewTopPicks).toHaveBeenCalledOnce();
  });

  it("offers no review when the AI is off", async () => {
    vi.mocked(aiApi.topPicks).mockResolvedValue(data({ enabled: false, reviews: [], reviewed_at: null }) as never);
    renderWithRouter(<AiTopPicksPanel />);
    expect(await screen.findByText(/AI review is off/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Review top 10 now" })).not.toBeInTheDocument();
  });
});
