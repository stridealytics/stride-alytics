import { useScreenerStore } from "../../store";
import { Badge, Card, SampleDataBadge, Table } from "../ui";
import { CompanyName } from "../ui/CompanyName";
import { fmtIv, fmtNum, fmtUsd } from "../../utils";
import type { ScreenerRow } from "../../types";

const columns = [
  { key: "symbol", header: "Symbol" },
  { key: "strike", header: "Strike", align: "right" as const, render: (r: ScreenerRow) => fmtUsd(r.strike) },
  { key: "expiry", header: "Expiry" },
  {
    key: "option_type",
    header: "Type",
    render: (r: ScreenerRow) => (
      <Badge tone={r.option_type === "call" ? "indigo" : "purple"}>{r.option_type.toUpperCase()}</Badge>
    ),
  },
  { key: "last_price", header: "Last", align: "right" as const, render: (r: ScreenerRow) => fmtUsd(r.last_price) },
  { key: "bid", header: "Bid", align: "right" as const, render: (r: ScreenerRow) => fmtUsd(r.bid) },
  { key: "ask", header: "Ask", align: "right" as const, render: (r: ScreenerRow) => fmtUsd(r.ask) },
  { key: "implied_vol", header: "IV", align: "right" as const, render: (r: ScreenerRow) => fmtIv(r.implied_vol) },
  { key: "delta", header: "Δ", align: "right" as const, render: (r: ScreenerRow) => fmtNum(r.delta, 3) },
  { key: "volume", header: "Vol", align: "right" as const, render: (r: ScreenerRow) => r.volume.toLocaleString() },
  { key: "open_interest", header: "OI", align: "right" as const, render: (r: ScreenerRow) => r.open_interest.toLocaleString() },
];

export function ResultsTable({ error }: { error: string | false }) {
  const results = useScreenerStore((s) => s.results);
  const spot = useScreenerStore((s) => s.spot);
  const source = useScreenerStore((s) => s.source);
  const loading = useScreenerStore((s) => s.loading);
  const filters = useScreenerStore((s) => s.filters);
  // The spot price arrives with a response, so without it nothing has been searched yet.
  const searched = spot !== null;

  return (
    <Card
      title={spot ? <>{`${filters.symbol} (spot $${spot.toFixed(2)})`}<CompanyName symbol={filters.symbol} /></> : "Results"}
      subtitle={searched ? `${results.length} contracts` : "Nothing searched yet"}
      actions={<SampleDataBadge source={source ?? undefined} />}
    >
      <Table<ScreenerRow>
        columns={columns}
        rows={results}
        rowKey={(r) => `${r.symbol}-${r.strike}-${r.expiry}-${r.option_type}`}
        loading={loading}
        error={error}
        empty={searched ? "No contracts match the current filters." : "Set your filters, then press Run search."}
      />
    </Card>
  );
}
