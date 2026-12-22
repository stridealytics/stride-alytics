import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ErrorState } from "./ErrorState";

describe("ErrorState", () => {
  it("stacks page errors in one screen slot and retries", async () => {
    const retry = vi.fn();
    render(
      <>
        <ErrorState page onRetry={retry}>First failed.</ErrorState>
        <ErrorState page>Second failed.</ErrorState>
      </>,
    );
    const slot = document.getElementById("screen-errors");
    expect(slot).toHaveTextContent("First failed.");
    expect(slot).toHaveTextContent("Second failed.");
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(retry).toHaveBeenCalledOnce();
  });
});
