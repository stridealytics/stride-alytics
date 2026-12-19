import { useState } from "react";
import { AlertTriangle } from "lucide-react";

import { useCloseTrade, useExitAlerts, useOpenTrades } from "../../hooks/queries";
import type { PositionAlert, SuggestedAction } from "../../types";
import { fmtSignedUsd, fmtUsd, pnlClass } from "../../utils";
import { todayLocal } from "../../utils/date";
import { Badge, Button, Card, SeverityBadge, Table } from "../ui";
import { CompanyName } from "../ui/CompanyName";

const ACTION_TONE: Record<SuggestedAction, "gray" | "green" | "yellow" | "blue"> = {
  hold: "gray",
  close: "green",
  roll: "yellow",
  hedge: "blue",
};

function contract(a: PositionAlert): string {
  if (a.trade_type === "stock") return "stock";
  const d = a.strategy_detail;
  const bought = d.long_strike ? `/${d.long_strike}` : "";
  return `${a.trade_type} ${d.strike ?? ""}${bought}${d.expiry ? ` · ${d.expiry}` : ""}`;
}

/** Close button that asks for the exit price before recording anything. */
function CloseControl({ tradeId, symbol }: { tradeId: string; symbol: string }) {
  const close = useCloseTrade();
  const [open, setOpen] = useState(false);
  const [price, setPrice] = useState("");

  const cancel = () => {
    setOpen(false);
    setPrice("");
  };
  const confirm = () => {
    const exit = Number(price);
    if (!Number.isFinite(exit) || exit <= 0) return;
    close.mutate({ tradeId, body: { exit_price: exit, exit_date: todayLocal() } }, { onSuccess: cancel });
  };

  if (!open) {
    return (
      <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>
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
        aria-label={`Exit price for ${symbol}`}
        placeholder="Exit price"
        value={price}
        onChange={(e) => setPrice(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") confirm();
          if (e.key === "Escape") cancel();
        }}
        className="w-24 rounded-md border border-gray-300 px-2 py-1 text-sm"
      />
      <Button size="sm" loading={close.isPending} disabled={!(Number(price) > 0)} onClick={confirm}>
        Confirm
      </Button>
      <Button size="sm" variant="ghost" onClick={cancel}>
        Cancel
      </Button>
    </div>
  );
}

/** Every open position with its alert, P&L, Greeks and a Close action. No portfolio means all of them. */
export function OpenPositions({ portfolioId }: { portfolioId?: string }) {
  const alerts = useExitAlerts("normal");
  // Alerts do not say which portfolio a position is in; the open trades do.
  const trades = useOpenTrades();
  const owner = new Map((trades.data?.data ?? []).map((t) => [t.trade_id, t.portfolio_id]));
  const all = alerts.data?.alerts ?? [];
  const rows = portfolioId ? all.filter((r) => owner.get(r.trade_id) === portfolioId) : all;
  const failed = alerts.isError || (!!portfolioId && trades.isError);
  const loading = alerts.isLoading || (!!portfolioId && trades.isLoading);

  const priced = rows.filter((r) => r.pnl !== null);
  const totalPnl = priced.reduce((sum, r) => sum + (r.pnl ?? 0), 0);
  const atRisk = rows.reduce((sum, r) => sum + (r.strategy_detail.risk_amount ?? 0), 0);

  return (
    <div className="space-y-2">
      {!failed && !loading && (
        <p className="text-sm text-gray-600">
          {rows.length} open · total P&L {fmtUsd(totalPnl)} · {fmtUsd(atRisk)} capital at risk
          {priced.length < rows.length ? " (some positions could not be priced)" : ""}
        </p>
      )}
      <Card bodyClassName="p-0">
        <Table<PositionAlert>
          loading={loading}
          error={failed && "Could not load your positions. Try refreshing."}
          onRetry={() => {
            void alerts.refetch();
            if (portfolioId) void trades.refetch();
          }}
          rows={rows}
          rowKey={(r) => r.trade_id}
          empty="No open positions. Add a trade on the Add tab."
          columns={[
            { key: "symbol", header: "Symbol", render: (r) => <><span className="font-semibold text-blue-600">{r.symbol}</span><CompanyName symbol={r.symbol} /></> },
            { key: "contract", header: "Position", render: (r) => `${r.direction} ${r.quantity} × ${contract(r)}` },
            {
              key: "alert",
              header: "Alert",
              render: (r) => (
                <div className="flex items-center gap-1.5">
                  {r.severity !== "normal" && <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />}
                  <SeverityBadge severity={r.severity} />
                  <span className="text-xs text-gray-600">{r.reasons[0]?.message ?? "Within limits"}</span>
                </div>
              ),
            },
            { key: "pnl", header: "P&L", align: "right", render: (r) => <span className={pnlClass(r.pnl)}>{fmtSignedUsd(r.pnl)}</span> },
            { key: "pct", header: "P&L %", align: "right", render: (r) => (r.pnl_pct === null ? "—" : `${(r.pnl_pct * 100).toFixed(1)}%`) },
            { key: "entry", header: "Entry", align: "right", render: (r) => fmtUsd(r.strategy_detail.entry_price) },
            { key: "dte", header: "DTE", align: "right", render: (r) => r.dte ?? "—" },
            { key: "delta", header: "Delta", align: "right", render: (r) => (r.delta === null ? "—" : r.delta.toFixed(2)) },
            { key: "theta", header: "Theta", align: "right", render: (r) => (r.theta === null ? "—" : r.theta.toFixed(2)) },
            { key: "layer", header: "Layer", render: (r) => r.strategy_detail.layer ?? "—" },
            { key: "band", header: "Band", render: (r) => r.strategy_detail.band ?? "—" },
            { key: "risk", header: "At risk", align: "right", render: (r) => fmtUsd(r.strategy_detail.risk_amount) },
            { key: "action", header: "Suggested", render: (r) => <Badge tone={ACTION_TONE[r.action]}>{r.action}</Badge> },
            { key: "close", header: "", render: (r) => <CloseControl tradeId={r.trade_id} symbol={r.symbol} /> },
          ]}
        />
      </Card>
    </div>
  );
}
