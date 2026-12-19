import toast from "react-hot-toast";

import { downloadFile } from "../../api/download";
import { TITLES } from "../../constants/titles";
import { useAllTrades, useTrades } from "../../hooks/queries";
import type { TradeOut } from "../../types";
import { fmtDate, fmtSignedUsd, fmtUsd, pnlClass } from "../../utils";
import { Badge, Button, Card, Table } from "../ui";
import { CompanyName } from "../ui/CompanyName";

/** Open and closed trades. No portfolio means all of them. */
export function TradeHistory({ portfolioId }: { portfolioId?: string }) {
  const one = useTrades(portfolioId);
  const all = useAllTrades(!portfolioId);
  const query = portfolioId ? one : all;
  const trades = (portfolioId ? one.data : all.data?.data) ?? [];
  const total = portfolioId ? trades.length : (all.data?.total ?? 0);

  return (
    <Card
      title={TITLES.PORTFOLIO.TRADES}
      subtitle={trades.length < total ? `Showing ${trades.length} of ${total}. Export CSV for all of them.` : `${total} total`}
      actions={
        <Button
          size="sm"
          variant="secondary"
          onClick={() =>
            downloadFile(`/trades/export.csv${portfolioId ? `?portfolio_id=${portfolioId}` : ""}`, "trades.csv").catch(() =>
              toast.error("Could not export trades"),
            )
          }
        >
          Export CSV
        </Button>
      }
      bodyClassName="p-0"
    >
      <Table<TradeOut>
        loading={query.isLoading}
        error={query.isError && "Could not load trades. Try refreshing."}
          onRetry={() => void query.refetch()}
        rows={trades}
        rowKey={(t) => t.trade_id}
        empty="No trades yet. Add one on the Add tab."
        columns={[
          { key: "symbol", header: "Symbol", render: (t) => <><span className="font-semibold">{t.symbol}</span><CompanyName symbol={t.symbol} /></> },
          { key: "type", header: "Type", render: (t) => <Badge tone={t.trade_type === "call" ? "indigo" : t.trade_type === "put" ? "purple" : "gray"}>{t.trade_type}</Badge> },
          { key: "direction", header: "Dir" },
          { key: "quantity", header: "Qty", align: "right" },
          { key: "strike", header: "Strike", align: "right", render: (t) => (t.long_strike ? `${t.strike}/${t.long_strike}` : t.strike ?? "—") },
          { key: "expiry", header: "Expiry", render: (t) => t.expiry ?? "—" },
          { key: "entry", header: "Entry", align: "right", render: (t) => fmtUsd(t.entry_price) },
          { key: "exit", header: "Exit", align: "right", render: (t) => fmtUsd(t.exit_price) },
          { key: "pnl", header: "P&L", align: "right", render: (t) => <span className={pnlClass(t.pnl)}>{fmtSignedUsd(t.pnl)}</span> },
          { key: "opened", header: "Opened", render: (t) => fmtDate(t.entry_date) },
          { key: "status", header: "Status", render: (t) => <Badge tone={t.open ? "green" : "gray"}>{t.open ? "Open" : "Closed"}</Badge> },
        ]}
      />
    </Card>
  );
}
