import { useState } from "react";

import { Badge, Button, Card, Input, PageHeader, Select, Table } from "../components/ui";
import { ListSwitch } from "../components/picks/ListSwitch";
import { usePaperHistory } from "../hooks/queries";
import type { PickList, RecommendationRow } from "../types";
import { STATUS, money, statusMeaning, statusTone, strategyName, toCsv, totals } from "../utils/paper";

const TEXT_TONES = {
  green: "text-green-700",
  amber: "text-amber-600",
  red: "text-red-700",
  gray: "text-gray-700",
} as const;

const signTone = (value: number | null) =>
  value === null || value === 0 ? TEXT_TONES.gray : TEXT_TONES[value > 0 ? "green" : "red"];

function saveCsv(rows: RecommendationRow[]) {
  const url = URL.createObjectURL(new Blob([toCsv(rows)], { type: "text/csv" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "recommendation-history.csv";
  link.click();
  URL.revokeObjectURL(url);
}

function StatusBadge({ row }: { row: RecommendationRow }) {
  const meaning = statusMeaning(row);
  return (
    <span tabIndex={0} title={meaning} aria-label={`${STATUS[row.status].label}. ${meaning}`} className="cursor-help">
      <Badge tone={statusTone(row)}>{STATUS[row.status].label}</Badge>
    </span>
  );
}

function ExpiryResult({ row }: { row: RecommendationRow }) {
  if (row.split) return <span className="text-gray-500">Split: not calculated</span>;
  if (row.expiry_pnl === null) return <>—</>;
  const won = row.expiry_pnl > 0;
  return (
    <>
      <Badge tone={won ? "green" : "red"}>{won ? "Success" : "Loss"}</Badge>{" "}
      <span className={signTone(row.expiry_pnl)}>{money(row.expiry_pnl)}</span>
    </>
  );
}

function Total({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div>
      <div className="text-xs uppercase tracking-wider text-gray-500">{label}</div>
      <div className={`text-lg font-semibold ${tone ?? "text-gray-900"}`}>{value}</div>
    </div>
  );
}

const PAGE_SIZE = 50;

export function RecommendationHistoryPage() {
  const [pickList, setPickList] = useState<PickList>("weekly");
  const daily = pickList === "daily";
  const [days, setDays] = useState(30);
  const [page, setPage] = useState(1);
  const history = usePaperHistory(pickList, days);
  const [symbol, setSymbol] = useState("");
  const [strategy, setStrategy] = useState("");
  const [status, setStatus] = useState("");
  const [list, setList] = useState("");

  const all = history.data?.data ?? [];
  const rows = all.filter(
    (r) =>
      r.symbol.includes(symbol) &&
      (!strategy || strategyName(r) === strategy) &&
      (!status || r.status === status) &&
      (!list || r.published === (list === "published")),
  );
  const sum = totals(rows);
  // Only the daily list is paged: the weekly one is already capped by the server.
  const pages = daily ? Math.max(1, Math.ceil(rows.length / PAGE_SIZE)) : 1;
  const current = Math.min(page, pages);
  const visible = daily ? rows.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE) : rows;
  const strategies = [...new Set(all.map(strategyName))].sort();

  return (
    <div className="space-y-4">
      <PageHeader
        title="Recommendation History"
        subtitle={`${daily ? "One row per daily recommendation" : "The last 200 recommendations"}, newest first. Profit and loss are from simulated trades, one contract each, after fees. No real money is involved.`}
      />
      <ListSwitch
        value={pickList}
        onChange={(value) => {
          setPickList(value);
          setPage(1);
        }}
      />
      <Card>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
          <Total label="Open" value={String(sum.open)} />
          <Total label="Closed" value={String(sum.closed)} />
          <Total label="Win rate" value={sum.winRate === null ? "—" : `${sum.winRate}%`} />
          <Total label="Closed profit/loss" value={money(sum.closedProfit)} tone={signTone(sum.closedProfit)} />
          <Total label="Open profit/loss" value={money(sum.openProfit)} tone={signTone(sum.openProfit)} />
        </div>
      </Card>
      <Card
        title="Recommendations"
        actions={
          <div className="flex flex-wrap items-end gap-2">
            {daily && (
              <Select label="Date Range" value={String(days)} onChange={(e) => setDays(Number(e.target.value))}>
                <option value="30">Last 30 Days</option>
                <option value="90">Last 90 Days</option>
                <option value="365">Last Year</option>
              </Select>
            )}
            <Input label="Ticker" value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} className="w-24" />
            <Select label="Strategy" value={strategy} onChange={(e) => setStrategy(e.target.value)}>
              <option value="">All</option>
              {strategies.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </Select>
            <Select label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">All</option>
              {Object.entries(STATUS).map(([value, meta]) => (
                <option key={value} value={value}>
                  {meta.label}
                </option>
              ))}
            </Select>
            <Select label="List" value={list} onChange={(e) => setList(e.target.value)}>
              <option value="">All</option>
              <option value="published">Published</option>
              <option value="filtered">Filtered out</option>
            </Select>
            <Button variant="secondary" size="sm" disabled={rows.length === 0} onClick={() => saveCsv(rows)}>
              Download CSV
            </Button>
          </div>
        }
      >
        <Table<RecommendationRow>
          loading={history.isLoading}
          error={history.isError && "Could not load the history. Try refreshing."}
          onRetry={() => void history.refetch()}
          rows={visible}
          rowKey={(r) => `${r.week_of}-${r.symbol}-${r.strategy}-${r.variant}`}
          empty="No recommendations to show."
          columns={[
            ...(daily
              ? [
                  { key: "week_of", header: "First Picked" },
                  { key: "days_listed", header: "Days Listed", align: "right" as const },
                ]
              : [{ key: "week_of", header: "Week of" }]),
            {
              key: "symbol",
              header: "Ticker",
              render: (r) => (
                <>
                  <span className="font-semibold">{r.symbol}</span>
                  {r.company_name && <div className="text-xs text-gray-500">{r.company_name}</div>}
                </>
              ),
            },
            {
              key: "strategy",
              header: "Strategy",
              render: (r) => (
                <>
                  {strategyName(r)}
                  {!r.published && <div className="text-xs text-gray-500">Filtered out</div>}
                </>
              ),
            },
            {
              key: "price",
              header: "Stock then / now",
              align: "right",
              render: (r) => (
                <>
                  {money(r.price_then)} /{" "}
                  <span className={TEXT_TONES[r.price_tone]}>
                    {money(r.price_now)}
                    {r.price_change !== null && ` (${r.price_change > 0 ? "+" : ""}${r.price_change}%)`}
                  </span>
                </>
              ),
            },
            {
              key: "breakeven",
              header: "Breakeven",
              align: "right",
              render: (r) => (
                <>
                  {r.breakevens.length ? r.breakevens.map(money).join(" / ") : "—"}
                  {r.short_strikes.length > 0 && (
                    <div className="text-xs text-gray-500">Sold strike {r.short_strikes.join(" / ")}</div>
                  )}
                </>
              ),
            },
            {
              key: "target_date",
              header: "Target date",
              render: (r) =>
                r.expiry ? (
                  <>
                    {r.time_exit}
                    <div className="text-xs text-gray-500">Expires {r.expiry}</div>
                  </>
                ) : (
                  "—"
                ),
            },
            { key: "status", header: "Status", render: (r) => <StatusBadge row={r} /> },
            {
              key: "pnl",
              header: "Profit / loss",
              align: "right",
              render: (r) => (
                <span className={signTone(r.pnl)}>
                  {money(r.pnl)}
                  {r.pnl_percent !== null && ` (${r.pnl_percent}%)`}
                </span>
              ),
            },
            {
              key: "result",
              header: "Result (exit rules)",
              render: (r) =>
                r.result ? (
                  <Badge tone={r.result === "success" ? "green" : "red"}>
                    {r.result === "success" ? "Success" : "Loss"}
                  </Badge>
                ) : (
                  "—"
                ),
            },
            { key: "expiry_pnl", header: "If held to expiry", render: (r) => <ExpiryResult row={r} /> },
          ]}
        />
        {pages > 1 && (
          <div className="flex items-center justify-end gap-2 pt-3 text-sm">
            <Button variant="secondary" size="sm" disabled={current === 1} onClick={() => setPage(current - 1)}>
              Previous
            </Button>
            <span>
              Page {current} of {pages}
            </span>
            <Button variant="secondary" size="sm" disabled={current === pages} onClick={() => setPage(current + 1)}>
              Next
            </Button>
          </div>
        )}
        <p className="pt-3 text-xs text-gray-500">
          Hover over a status to see what it means. Percentages of profit and loss are of the amount at risk. Stock prices
          are from the last weekday run, not live. Totals count a debit spread once, at its 50% target.
        </p>
      </Card>
    </div>
  );
}
