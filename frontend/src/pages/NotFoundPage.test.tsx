import { cleanup, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { renderWithRouter } from "../test/utils";
import { NotFoundPage } from "./NotFoundPage";

describe("NotFoundPage", () => {
  afterEach(cleanup);

  it("names the missing address and links home", () => {
    renderWithRouter(<NotFoundPage />, "/nope");
    expect(screen.getByText("/nope")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Go to Home/ })).toHaveAttribute("href", "/");
  });
});
