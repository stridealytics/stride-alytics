import { fireEvent, screen } from "@testing-library/react";
import { Route, Routes, useParams } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { renderWithRouter } from "../../test/utils";
import { TickerSearch } from "./TickerSearch";

function Opened() {
  return <p>opened {useParams().symbol}</p>;
}

function setup() {
  renderWithRouter(
    <>
      <TickerSearch label="Search ticker" placeholder="Search" />
      <Routes>
        <Route path="/analyze/:symbol" element={<Opened />} />
        <Route path="/" element={null} />
      </Routes>
    </>,
  );
  const input = screen.getByRole("combobox", { name: "Search ticker" });
  fireEvent.focus(input);
  return input;
}

describe("TickerSearch", () => {
  it("suggests from the list and opens the chosen ticker with Enter", async () => {
    const input = setup();
    fireEvent.change(input, { target: { value: "aapl" } });
    expect(await screen.findByText("Apple Inc.", {}, { timeout: 4000 })).toBeInTheDocument();
    fireEvent.keyDown(input, { key: "Enter" });
    expect(screen.getByText("opened AAPL")).toBeInTheDocument();
  });

  it("lets an unlisted ticker be submitted", () => {
    const input = setup();
    fireEvent.change(input, { target: { value: "zzzzq" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(screen.getByText("opened ZZZZQ")).toBeInTheDocument();
  });

  it("closes on Escape and does not navigate on text that is not a ticker", () => {
    const input = setup();
    fireEvent.change(input, { target: { value: "zz not a ticker" } });
    fireEvent.keyDown(input, { key: "Enter" });
    fireEvent.keyDown(input, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(screen.queryByText(/opened/)).not.toBeInTheDocument();
  });
});
