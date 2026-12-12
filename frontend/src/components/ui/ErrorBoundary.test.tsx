import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ErrorBoundary } from "./ErrorBoundary";

function Broken(): never {
  throw new Error("Failed to fetch dynamically imported module");
}

describe("ErrorBoundary", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows a message instead of a blank screen, and recovers when the route changes", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const view = render(
      <ErrorBoundary resetKey="/a">
        <Broken />
      </ErrorBoundary>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("This page could not be loaded");

    view.rerender(
      <ErrorBoundary resetKey="/b">
        <p>Other page</p>
      </ErrorBoundary>,
    );
    expect(screen.getByText("Other page")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
