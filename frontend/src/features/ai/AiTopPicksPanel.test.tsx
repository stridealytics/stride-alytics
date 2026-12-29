import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithRouter } from "../../test/utils";
import { AiPickNote } from "./AiPickNote";
import { AiTopPicksPanel } from "./AiTopPicksPanel";

vi.mock("./api", () => ({
  aiApi: { topPicks: vi.fn(), reviewTopPicks: vi.fn(), reviewPick: vi.fn() },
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

describe("AI review on a pick card", () => {
  beforeEach(() => vi.mocked(aiApi.topPicks).mockResolvedValue(data() as never));

  it("shows that ticker's review, and nothing for another", async () => {
    renderWithRouter(
      <>
        <AiPickNote symbol="NVDA" />
        <AiPickNote symbol="MSFT" />
      </>,
    );
    expect(await screen.findByText("Earnings are too close.")).toBeInTheDocument();
    expect(screen.getAllByText("AI Review")).toHaveLength(1);
    const link = screen.getByRole("link", { name: "A headline" });
    const summary = screen.getByText("Earnings are too close.");
    expect(link.compareDocumentPosition(summary)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });
});

describe("AI review on the Analyze page", () => {
  it("keeps the news visible inside the one section, without repeating it", async () => {
    vi.clearAllMocks();
    vi.mocked(aiApi.topPicks).mockResolvedValue(data() as never);
    const { container } = renderWithRouter(<AiPickNote symbol="NVDA" newsVisible />);
    const link = await screen.findByRole("link", { name: "A headline" });
    expect(container.querySelector("details")).not.toContainElement(link);
    expect(screen.getAllByRole("link", { name: "A headline", hidden: true })).toHaveLength(1);
  });
});

describe("a failed review on a pick card", () => {
  it("can be run again for that ticker alone", async () => {
    vi.clearAllMocks();
    const failed = { symbol: "AMZN", verdict: null, error: "The AI request failed (503).", opinion: null, news: [] };
    vi.mocked(aiApi.topPicks).mockResolvedValue(data({ reviews: [failed] }) as never);
    vi.mocked(aiApi.reviewPick).mockResolvedValue({ total: 1 } as never);
    renderWithRouter(<AiPickNote symbol="AMZN" />);
    await userEvent.click(await screen.findByRole("button", { name: "Run AI Review for AMZN" }));
    expect(aiApi.reviewPick).toHaveBeenCalledWith("AMZN");
    expect(aiApi.reviewTopPicks).not.toHaveBeenCalled();
    expect(screen.getByText("Failed")).toBeInTheDocument();
  });
});

describe("AI Review: Top 10", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(aiApi.topPicks).mockResolvedValue(data() as never);
    vi.mocked(aiApi.reviewTopPicks).mockResolvedValue({ total: 10 } as never);
  });

  it("stays collapsed until expanded, then lists every ticker", async () => {
    renderWithRouter(<AiTopPicksPanel />);
    const header = await screen.findByRole("button", { name: "AI Review: Top 10" });
    expect(header).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByText("1 Avoid")).toBeInTheDocument();
    expect(screen.queryByText("Earnings are too close.")).not.toBeInTheDocument();
    await userEvent.click(header);
    expect(header).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Earnings are too close.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "A headline" })).toHaveAttribute("href", "https://example.com/a");
  });

  it("starts a review when asked", async () => {
    renderWithRouter(<AiTopPicksPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "Review Top 10 Now" }));
    expect(aiApi.reviewTopPicks).toHaveBeenCalledOnce();
  });

  it("offers to review only the missing picks", async () => {
    vi.mocked(aiApi.topPicks).mockResolvedValue(data({ unreviewed: ["AMZN", "GOOGL"] }) as never);
    renderWithRouter(<AiTopPicksPanel />);
    expect(await screen.findByRole("button", { name: "Review 2 Missing" })).toBeInTheDocument();
  });

  it("offers no review when the AI is off", async () => {
    vi.mocked(aiApi.topPicks).mockResolvedValue(data({ enabled: false, reviews: [], reviewed_at: null }) as never);
    renderWithRouter(<AiTopPicksPanel />);
    expect(await screen.findByText(/AI review is off/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Review Top 10 Now" })).not.toBeInTheDocument();
  });
});
