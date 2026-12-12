import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

const run = vi.fn();
vi.mock("../api/endpoints", () => ({
  screenerApi: {
    run: (...args: unknown[]) => run(...args),
    limits: vi.fn().mockResolvedValue({ data: { max_results_per_call: 500 } }),
  },
  symbolsApi: { names: vi.fn().mockResolvedValue({}) },
}));

import { renderWithRouter } from "../test/utils";
import { ScreenerPage } from "./ScreenerPage";

describe("ScreenerPage", () => {
  afterEach(cleanup);

  it("asks for a search before saying anything about matches, and reports a failed one", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    run.mockRejectedValue(new Error("Service unavailable"));
    renderWithRouter(<ScreenerPage />, "/screener");

    expect(screen.getByText("Set your filters, then press Run search.")).toBeInTheDocument();
    expect(await screen.findByText("Up to 500")).toBeInTheDocument();
    expect(screen.queryByText("No contracts match the current filters.")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Run search" }));
    expect(await screen.findByText("Service unavailable")).toBeInTheDocument();
  });
});
