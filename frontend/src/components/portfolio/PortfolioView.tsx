import { useState } from "react";
import { useSearchParams } from "react-router-dom";

import { TITLES } from "../../constants/titles";
import { useCreatePortfolio, usePortfolios, usePortfolioSummary } from "../../hooks/queries";
import { fmtPct, fmtSignedUsd } from "../../utils";
import { GateBanner } from "../gate";
import { Button, Card, Input, Select, Textarea } from "../ui";
import { NewTradeCard } from "./NewTradeCard";
import { OpenPositions } from "./OpenPositions";
import { TradeHistory } from "./TradeHistory";
import { ErrorState } from "../ui/ErrorState";

const TABS = [
  { id: "open", label: "Open positions" },
  { id: "history", label: "History" },
  { id: "add", label: "Add" },
] as const;

/** The tab and portfolio live in the address, so Back and reload keep your place. */
export function PortfolioView() {
  const [params, setParams] = useSearchParams();
  const list = usePortfolios();
  const portfolios = list.data?.data ?? [];
  const selectedId = params.get("portfolio") ?? undefined;
  const tab = TABS.find((t) => t.id === params.get("tab"))?.id ?? "open";
  const summary = usePortfolioSummary(selectedId);
  // A new trade needs one portfolio; with "All" selected it goes to the first.
  const addTo = portfolios.find((p) => p.id === selectedId) ?? portfolios[0];

  const set = (key: "tab" | "portfolio", value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next);
  };

  return (
    <div className="space-y-4">
      <GateBanner />
      {(list.isError || summary.isError) && (
        <ErrorState
          onRetry={() => {
            void list.refetch();
            void summary.refetch();
          }}
        >
          Could not load your portfolio data.
        </ErrorState>
      )}

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex gap-2">
          {TABS.map((t) => (
            <Button
              key={t.id}
              size="sm"
              variant={tab === t.id ? "primary" : "secondary"}
              aria-pressed={tab === t.id}
              onClick={() => set("tab", t.id)}
            >
              {t.label}
            </Button>
          ))}
        </div>
        <Select label="Portfolio" value={selectedId ?? ""} onChange={(e) => set("portfolio", e.target.value)}>
          <option value="">All portfolios</option>
          {portfolios.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
      </div>

      {selectedId && summary.data && (
        <Card title={TITLES.PORTFOLIO.SUMMARY} subtitle={summary.data.name}>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <Stat label="Total trades" value={summary.data.total_trades} />
            <Stat label="Open" value={summary.data.open_trades} />
            <Stat label="Closed" value={summary.data.closed_trades} />
            <Stat
              label="Total P&L"
              value={fmtSignedUsd(summary.data.total_pnl)}
              tone={summary.data.total_pnl > 0 ? "green" : summary.data.total_pnl < 0 ? "red" : undefined}
            />
            <Stat label="Win rate" value={fmtPct(summary.data.win_rate, 1)} />
            <Stat label="Winners" value={summary.data.winners} />
            <Stat label="Losers" value={summary.data.losers} />
          </div>
        </Card>
      )}

      {tab === "open" && <OpenPositions portfolioId={selectedId} />}
      {tab === "history" && <TradeHistory portfolioId={selectedId} />}
      {tab === "add" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {addTo ? (
            <div className="space-y-2">
              <p className="text-sm text-gray-600">
                Adding to <strong>{addTo.name}</strong>. Choose another portfolio above.
              </p>
              <NewTradeCard key={addTo.id} portfolioId={addTo.id} />
            </div>
          ) : (
            <p className="text-sm text-gray-600">Create a portfolio first, then add trades to it.</p>
          )}
          <NewPortfolioCard />
        </div>
      )}
    </div>
  );
}

function Stat({ label, value, tone }: { label: string; value: React.ReactNode; tone?: "green" | "red" }) {
  return (
    <div className="rounded-md bg-gray-50 p-3">
      <p className="text-xs text-gray-500">{label}</p>
      <p className={`text-lg font-semibold ${tone === "green" ? "text-green-700" : tone === "red" ? "text-red-700" : "text-gray-900"}`}>
        {value}
      </p>
    </div>
  );
}

function NewPortfolioCard() {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const create = useCreatePortfolio();
  return (
    <Card title={TITLES.PORTFOLIO.NEW_PORTFOLIO}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate(
            { name, description: description || null },
            {
              onSuccess: () => {
                setName("");
                setDescription("");
              },
            },
          );
        }}
        className="space-y-3"
      >
        <Input label="Name" value={name} onChange={(e) => setName(e.target.value)} required />
        <Textarea label="Description" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
        <Button type="submit" loading={create.isPending} className="w-full">
          Create portfolio
        </Button>
      </form>
    </Card>
  );
}
