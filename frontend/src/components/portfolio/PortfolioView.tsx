import { useState } from "react";
import toast from "react-hot-toast";
import { downloadFile } from "../../api/download";
import { Card, Input, Button, Table, Textarea, Badge } from "../ui";
import { CompanyName } from "../ui/CompanyName";
import {
  usePortfolios,
  useCreatePortfolio,
  usePortfolioSummary,
  useTrades,
  useCloseTrade,
} from "../../hooks/queries";
import { fmtDate, fmtUsd, fmtPct } from "../../utils";
import { todayLocal } from "../../utils/date";
import { GateBanner } from "../gate";
import { NewTradeCard } from "./NewTradeCard";
import type { TradeOut } from "../../types";

export function PortfolioView() {
  const { data: portfoliosData, isError: portfoliosFailed } = usePortfolios();
  const portfolios = portfoliosData?.data ?? [];
  const [selectedId, setSelectedId] = useState<string | undefined>(undefined);
  const activeId = selectedId ?? portfolios[0]?.id;
  const summary = usePortfolioSummary(activeId);
  const trades = useTrades(activeId);

  return (
    <div className="space-y-4">
      <GateBanner />
      {(portfoliosFailed || summary.isError) && (
        <p role="alert" className="text-sm text-red-600">
          Could not load your portfolio data. Try refreshing.
        </p>
      )}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <PortfoliosList
          portfolios={portfolios.map((p) => ({ id: p.id, name: p.name }))}
          selectedId={activeId}
          onSelect={setSelectedId}
        />
        <NewPortfolioCard />
      </div>

      {activeId && summary.data && (
        <Card title="Summary" subtitle={summary.data.name}>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <Stat label="Total trades" value={summary.data.total_trades} />
            <Stat label="Open" value={summary.data.open_trades} />
            <Stat label="Closed" value={summary.data.closed_trades} />
            <Stat
              label="Total P&L"
              value={fmtUsd(summary.data.total_pnl)}
              tone={summary.data.total_pnl >= 0 ? "green" : "red"}
            />
            <Stat label="Win rate" value={fmtPct(summary.data.win_rate, 1)} />
            <Stat label="Winners" value={summary.data.winners} />
            <Stat label="Losers" value={summary.data.losers} />
          </div>
        </Card>
      )}

      {activeId && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <NewTradeCard portfolioId={activeId} />
          <TradesList trades={trades.data ?? []} failed={trades.isError} portfolioId={activeId} />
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

function PortfoliosList({
  portfolios,
  selectedId,
  onSelect,
}: {
  portfolios: { id: string; name: string }[];
  selectedId?: string;
  onSelect: (id: string) => void;
}) {
  return (
    <Card title="Portfolios" subtitle="Select a portfolio to view">
      {portfolios.length === 0 ? (
        <p className="text-sm text-gray-500">No portfolios yet — create one →</p>
      ) : (
        <ul className="divide-y divide-gray-100">
          {portfolios.map((p) => (
            <li
              key={p.id}
              className={`px-3 py-2 cursor-pointer rounded-md text-sm ${selectedId === p.id ? "bg-indigo-50 text-indigo-700" : "hover:bg-gray-50"}`}
              onClick={() => onSelect(p.id)}
            >
              {p.name}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function NewPortfolioCard() {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const create = useCreatePortfolio();
  return (
    <Card title="New portfolio">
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

function TradesList({ trades, failed, portfolioId }: { trades: TradeOut[]; failed: boolean; portfolioId: string }) {
  const close = useCloseTrade(portfolioId);
  const [closingId, setClosingId] = useState<string | null>(null);
  const [exitPrice, setExitPrice] = useState("");

  const cancelClose = () => {
    setClosingId(null);
    setExitPrice("");
  };
  const confirmClose = (tradeId: string) => {
    const price = Number(exitPrice);
    if (!Number.isFinite(price) || price <= 0) return;
    close.mutate(
      { tradeId, body: { exit_price: price, exit_date: todayLocal() } },
      { onSuccess: cancelClose },
    );
  };

  return (
    <Card
      title="Trades"
      subtitle={`${trades.length} total`}
      actions={
        <Button
          size="sm"
          variant="secondary"
          onClick={() =>
            downloadFile(`/trades/export.csv?portfolio_id=${portfolioId}`, "trades.csv").catch(() =>
              toast.error("Could not export trades"),
            )
          }
        >
          Export CSV
        </Button>
      }
    >
      <Table
        columns={[
          { key: "symbol", header: "Symbol", render: (t) => <>{t.symbol}<CompanyName symbol={t.symbol} /></> },
          {
            key: "type",
            header: "Type",
            render: (t) => <Badge tone={t.trade_type === "call" ? "indigo" : "purple"}>{t.trade_type}</Badge>,
          },
          { key: "dir", header: "Dir" },
          { key: "qty", header: "Qty", align: "right" },
          { key: "entry", header: "Entry", align: "right", render: (t) => fmtUsd(t.entry_price) },
          { key: "exit", header: "Exit", align: "right", render: (t) => fmtUsd(t.exit_price) },
          {
            key: "pnl",
            header: "P&L",
            align: "right",
            render: (t) => (
              <span className={t.pnl >= 0 ? "text-green-700" : "text-red-700"}>{fmtUsd(t.pnl)}</span>
            ),
          },
          { key: "entry_date", header: "Opened", render: (t) => fmtDate(t.entry_date) },
          {
            key: "action",
            header: "",
            render: (t) => {
              if (!t.open) return <Badge tone="gray">Closed</Badge>;
              if (closingId !== t.trade_id) {
                return (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => {
                      setClosingId(t.trade_id);
                      setExitPrice("");
                    }}
                  >
                    Close
                  </Button>
                );
              }
              return (
                <div className="flex items-center gap-1">
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    autoFocus
                    aria-label="Exit price"
                    placeholder="Exit price"
                    value={exitPrice}
                    onChange={(e) => setExitPrice(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") confirmClose(t.trade_id);
                      if (e.key === "Escape") cancelClose();
                    }}
                    className="w-24 rounded-md border border-gray-300 px-2 py-1 text-sm"
                  />
                  <Button
                    size="sm"
                    loading={close.isPending}
                    disabled={!(Number(exitPrice) > 0)}
                    onClick={() => confirmClose(t.trade_id)}
                  >
                    Confirm
                  </Button>
                  <Button size="sm" variant="ghost" onClick={cancelClose}>
                    Cancel
                  </Button>
                </div>
              );
            },
          },
        ]}
        rows={trades}
        error={failed && "Could not load trades. Try refreshing."}
        rowKey={(t) => t.trade_id}
        empty="No trades yet — add the first one →"
      />
    </Card>
  );
}
