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
  others: [],
  top_symbols: ["NVDA"],
  comparison: null,
  unreviewed: [],
  reviewable: 1,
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
    expect(link.compareDocumentPosition(summary)).toBe(Node.DOCUMENT_POSITION_PRECEDING); // summary on top
    expect(summary.closest("details")).not.toBeNull(); // behind Show Full Review
  });
});

describe("AI review on the Analyze page", () => {
  it("keeps the news visible inside the one section, without repeating it", async () => {
    vi.clearAllMocks();
    vi.mocked(aiApi.topPicks).mockResolvedValue(data() as never);
    const { container } = renderWithRouter(<AiPickNote symbol="NVDA" detail />);
    const link = await screen.findByRole("link", { name: "A headline" });
    expect(container.querySelector("details")).not.toContainElement(link);
    expect(screen.getByText("Earnings are too close.").closest("details")).toBeNull(); // on show
    expect(screen.getAllByRole("link", { name: "A headline", hidden: true })).toHaveLength(1);
  });
});

describe("your rules beside the AI view", () => {
  const two = {
    ...opinion,
    suggestion: { strategy: "Bear Put Debit Spread", reason: "Premium is cheap.", change_my_view: "A higher close." },
    your_rules: {
      paused: false,
      strategy: "Call Credit Spread",
      score: 76,
      ranked: [{ strategy: "Call Credit Spread", score: 76 }],
      as_of: "2026-12-29",
    },
  };
  const review = { symbol: "NVDA", verdict: "avoid", error: null, opinion: two, news: [] };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(aiApi.topPicks).mockResolvedValue(data({ reviews: [review] }) as never);
  });

  it("shows both, and how they differ", async () => {
    renderWithRouter(<AiPickNote symbol="NVDA" />);
    expect(await screen.findByText("Call Credit Spread")).toBeInTheDocument();
    expect(screen.getByText("Bear Put Debit Spread")).toBeInTheDocument();
    expect(screen.getByText("Not In Your Ranking")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See Live Trade" })).toHaveAttribute(
      "href",
      "/strategies/call-credit-spread?symbol=NVDA",
    );
  });

  it("says Wait when new trades are paused", async () => {
    renderWithRouter(<AiPickNote symbol="NVDA" paused />);
    expect(await screen.findByText("Wait (New Trades Are Paused)")).toBeInTheDocument();
    expect(screen.getByText("Wait")).toBeInTheDocument();
    expect(screen.queryByText("Bear Put Debit Spread")).not.toBeInTheDocument();
  });
});

describe("a review without Your Rules", () => {
  const withRules = (your_rules?: null) => {
    const review = { symbol: "NVDA", verdict: "avoid", error: null, opinion: { ...opinion, your_rules }, news: [] };
    vi.mocked(aiApi.topPicks).mockResolvedValue(data({ reviews: [review] }) as never);
    renderWithRouter(<AiPickNote symbol="NVDA" />);
  };

  it("asks for another run when it is an older review", async () => {
    withRules(undefined);
    expect(await screen.findByText("Run the review again to see Your Rules and AI View.")).toBeInTheDocument();
  });

  it("says so when the ranking could not be worked out", async () => {
    withRules(null);
    expect(
      await screen.findByText("No suggestion: the strategy ranking could not be worked out."),
    ).toBeInTheDocument();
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

  it("marks a review of a contract that has since changed", async () => {
    const scored = { ...opinion, score: 3, risk_tags: ["balance_sheet"] };
    const review = { symbol: "NVDA", verdict: "avoid", error: null, opinion: scored, news: [], outdated: true };
    vi.mocked(aiApi.topPicks).mockResolvedValue(data({ reviews: [review], unreviewed: ["NVDA"] }) as never);
    renderWithRouter(<AiPickNote symbol="NVDA" />);
    expect(await screen.findByText("Contract Changed Since This Review")).toBeInTheDocument();
    expect(screen.getByText("Score 3/10")).toBeInTheDocument();
    expect(screen.getByText("Balance Sheet", { exact: false })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run AI Review for NVDA" })).toBeInTheDocument();
  });

  it("offers no review when the AI is off", async () => {
    vi.mocked(aiApi.topPicks).mockResolvedValue(data({ enabled: false, reviews: [], reviewed_at: null }) as never);
    renderWithRouter(<AiTopPicksPanel />);
    expect(await screen.findByText(/AI review is off/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Review Top 10 Now" })).not.toBeInTheDocument();
  });
});

describe("a daily review", () => {
  const daily = {
    ...opinion,
    score: 4,
    entry: { timing: "enter_today", reason: "A quiet day." },
    carried_from: "2026-12-29",
  };
  const changes = {
    since: "2026-12-29",
    verdict_was: "support",
    score_was: 7,
    new_risks: ["news"],
    cleared_risks: [],
  };
  const review = { symbol: "NVDA", verdict: "avoid", error: null, opinion: daily, news: [], changes };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(aiApi.topPicks).mockResolvedValue(data({ reviews: [review] }) as never);
  });

  it("shows when to enter, what changed and when it was reviewed", async () => {
    renderWithRouter(<AiPickNote symbol="NVDA" list="daily" />);
    expect(await screen.findByText("Enter Today")).toBeInTheDocument();
    expect(screen.getByText("A quiet day.")).toBeInTheDocument();
    expect(screen.getByText("Support → Avoid · Score 7 → 4 · New Risks: News", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("Reviewed Dec 29")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run AI Review for NVDA" })).toBeInTheDocument();
  });

  it("says Wait when new trades are paused today", async () => {
    renderWithRouter(<AiPickNote symbol="NVDA" list="daily" paused />);
    expect(await screen.findByText("New trades are paused.")).toBeInTheDocument();
    expect(screen.queryByText("Enter Today")).not.toBeInTheDocument();
  });

  it("counts the trades to enter in the top 10", async () => {
    renderWithRouter(<AiTopPicksPanel list="daily" />);
    expect(await screen.findByText("1 Enter Today")).toBeInTheDocument();
    expect(screen.getByText("Daily review", { exact: false })).toBeInTheDocument();
  });
});

describe("a pick card without a review", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(aiApi.topPicks).mockResolvedValue(data({ reviews: [], top_symbols: ["NVDA"] }) as never);
    vi.mocked(aiApi.reviewPick).mockResolvedValue({ total: 1 } as never);
  });

  it("says there is no contract, and offers no review", async () => {
    renderWithRouter(<AiPickNote symbol="BAC" contract={false} />);
    expect(await screen.findByText("No AI Review: No Contract")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("offers a review of a pick outside the top 10", async () => {
    renderWithRouter(<AiPickNote symbol="ORCL" contract />);
    expect(await screen.findByText("Not In The Top 10")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Run AI Review for ORCL" }));
    expect(aiApi.reviewPick).toHaveBeenCalledWith("ORCL");
  });

  it("says when one of the ten has not been reviewed yet", async () => {
    renderWithRouter(<AiPickNote symbol="NVDA" contract />);
    expect(await screen.findByText("No AI Review: Not Reviewed Yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run AI Review for NVDA" })).toBeInTheDocument();
  });

  it("shows a review asked for outside the top 10", async () => {
    const review = { symbol: "ORCL", verdict: "avoid", error: null, opinion, news: [] };
    vi.mocked(aiApi.topPicks).mockResolvedValue(data({ reviews: [], others: [review] }) as never);
    renderWithRouter(<AiPickNote symbol="ORCL" contract />);
    expect(await screen.findByText("Earnings are too close.")).toBeInTheDocument();
  });
});
