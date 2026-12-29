import { Link } from "react-router-dom";

import { GateBanner } from "../components/gate";
import { Badge, Card, PageHeader, SeverityBadge } from "../components/ui";
import { CompanyName } from "../components/ui/CompanyName";
import { useDashboardSummary } from "../hooks/queries";
import { fmtSignedUsd, fmtUsd, pickBadgeTone, pnlClass } from "../utils";
import type { RegimeState, Severity } from "../types";
import { Spinner } from "../components/ui/Spinner";
import { ErrorState } from "../components/ui/ErrorState";

const REGIME_TONE: Record<RegimeState, "red" | "blue" | "green" | "gray"> = {
  DEFENSIVE: "red",
  NORMAL: "blue",
  GROWTH: "green",
  UNKNOWN: "gray",
};
const SEVERITIES: Severity[] = ["critical", "warning", "watch"];

function FullScreenLink({ to }: { to: string }) {
  return (
    <Link to={to} className="text-sm text-indigo-600 hover:underline">
      View full screen →
    </Link>
  );
}

function MetricCard({ label, value, note, tone }: { label: string; value: string; note: string; tone?: "green" | "red" }) {
  return (
    <div className="rounded-lg border border-gray-200 bg-white p-4">
      <p className="text-xs text-gray-500">{label}</p>
      <p className={`mt-1 text-2xl font-bold ${tone === "green" ? "text-green-700" : tone === "red" ? "text-red-700" : "text-gray-900"}`}>
        {value}
      </p>
      <p className="mt-1 text-xs text-gray-500">{note}</p>
    </div>
  );
}

export function DashboardPage() {
  const summary = useDashboardSummary();
  const d = summary.data;

  return (
    <div className="space-y-4">
      <PageHeader title="Home" subtitle="Your command center: gate, risk and what needs attention." />
      <GateBanner />

      {summary.isLoading ? (
        <Spinner page label="Loading your summary…" />
      ) : summary.isError || !d ? (
        <ErrorState page onRetry={() => void summary.refetch()}>Could not load your summary.</ErrorState>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <MetricCard
              label="Portfolio Value"
              value={fmtUsd(d.metrics.portfolio_value)}
              note={`Cash available ${fmtUsd(d.metrics.cash_available)}${d.metrics.unrealized_complete ? "" : " · some positions could not be priced"}`}
            />
            <MetricCard
              label="Total P&L (Active)"
              value={fmtSignedUsd(d.metrics.unrealized_pnl)}
              note={`${d.metrics.open_trades} open trade${d.metrics.open_trades === 1 ? "" : "s"} · realised ${fmtSignedUsd(d.metrics.realized_pnl)}`}
              tone={d.metrics.unrealized_pnl > 0 ? "green" : d.metrics.unrealized_pnl < 0 ? "red" : undefined}
            />
            <MetricCard
              label="Options Buying Power"
              value={fmtUsd(d.metrics.options_buying_power)}
              note={
                d.metrics.utilization_pct === null
                  ? "Utilisation unavailable"
                  : `${d.metrics.utilization_pct}% utilised · ${fmtUsd(d.metrics.capital_at_risk)} at risk`
              }
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card
              title={
                <>
                  Top Weekly Picks
                  {d.picks.week_of && (
                    <span className="ml-2 text-sm font-normal text-gray-500">Week of {d.picks.week_of}</span>
                  )}
                </>
              }
              actions={<FullScreenLink to="/picks" />}
            >
              {d.picks.top.length === 0 ? (
                <p className="text-sm text-gray-500">No picks yet. They are generated weekly.</p>
              ) : (
                <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                  {d.picks.top.map((p) => (
                    <div key={p.id} className="flex items-center justify-between gap-1 min-w-0">
                      <span className="min-w-0 truncate">
                        {p.company_name ? (
                          <strong>{p.symbol}</strong>
                        ) : (
                          <Link to={`/analyze/${p.symbol}`} className="font-bold text-indigo-600 hover:underline">
                            {p.symbol}
                          </Link>
                        )}{" "}
                        {p.side.toUpperCase()}
                        {p.strike ? ` ${p.strike}` : ""}
                        {p.company_name && (
                          <Link
                            to={`/analyze/${p.symbol}`}
                            className="block truncate text-xs text-indigo-600 hover:underline"
                          >
                            {p.company_name}
                          </Link>
                        )}
                      </span>
                      <span className="flex shrink-0 items-center gap-1">
                        {p.blocked_reason && <Badge tone="yellow">Watch only</Badge>}
                        <Badge tone={pickBadgeTone(p.confidence)}>{Math.round(p.confidence * 100)}%</Badge>
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card title="Exit Alerts & Recommendations" actions={<FullScreenLink to="/exit-alerts" />}>
              <div className="flex flex-wrap gap-2 mb-3">
                {SEVERITIES.map((s) => (
                  <span key={s} className="inline-flex items-center gap-1 text-sm">
                    <SeverityBadge severity={s} /> {d.alerts.summary[s]}
                  </span>
                ))}
              </div>
              {d.alerts.unacknowledged_critical > 0 && (
                <p role="alert" className="mb-2 text-sm font-medium text-red-700">
                  {d.alerts.unacknowledged_critical} critical alert(s) need acknowledgement.
                </p>
              )}
              {d.alerts.top.length === 0 ? (
                <p className="text-sm text-gray-500">No alerts right now.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {d.alerts.top.map((a) => (
                    <li key={a.trade_id} className="flex items-start gap-2">
                      <SeverityBadge severity={a.severity} />
                      <span>
                        <strong>{a.symbol}</strong> — {a.reasons[0]?.message}
                        <CompanyName symbol={a.symbol} />
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card title="Open Positions" actions={<FullScreenLink to="/portfolio" />}>
              {d.holdings.length === 0 ? (
                <p className="text-sm text-gray-500">No open positions.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {d.holdings.map((h) => (
                    <li key={h.trade_id} className="flex items-center justify-between gap-2">
                      <span>
                        <strong>{h.symbol}</strong> {h.trade_type === "stock" ? "stock" : `${h.trade_type} ${h.strategy_detail.strike ?? ""}`}
                        <CompanyName symbol={h.symbol} />
                      </span>
                      <span className="flex items-center gap-2">
                        <span className={pnlClass(h.pnl)}>
                          {fmtSignedUsd(h.pnl)}
                        </span>
                        <SeverityBadge severity={h.severity} />
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              {d.metrics.open_trades > d.holdings.length && (
                <p className="mt-2 text-xs text-gray-500">+ {d.metrics.open_trades - d.holdings.length} more</p>
              )}
            </Card>

            <Card title="Strategy Design Matrix" actions={<FullScreenLink to="/strategy-matrix" />}>
              <div className="flex items-center gap-2 text-sm">
                <span>Regime</span>
                <Badge tone={REGIME_TONE[d.regime.state]}>{d.regime.state}</Badge>
                {d.regime.score !== null && <span className="text-gray-500">score {d.regime.score}</span>}
              </div>
              <p className="mt-3 text-sm">
                Base / Growth split <strong>{d.regime.layer_split.base}</strong> / <strong>{d.regime.layer_split.growth}</strong>
              </p>
              {d.regime.growth_locked && (
                <p className="mt-1 text-sm text-red-700">The Growth layer is locked in this regime.</p>
              )}
              <p className="mt-3 text-xs text-gray-500">
                The full strategy × regime grid is on its own page.
              </p>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
