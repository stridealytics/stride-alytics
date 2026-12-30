import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";

import { GateBanner } from "../components/gate";
import { Badge, Card, PageHeader, SeverityBadge } from "../components/ui";
import { CompanyName } from "../components/ui/CompanyName";
import { useDashboardSummary } from "../hooks/queries";
import type { BasePick, DashboardSummary } from "../types";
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
/** The score takes the colour of its regime's badge. */
const REGIME_TEXT: Record<RegimeState, string> = {
  DEFENSIVE: "text-red-700",
  NORMAL: "text-blue-700",
  GROWTH: "text-green-700",
  UNKNOWN: "text-gray-700",
};
const SEVERITIES: Severity[] = ["critical", "warning", "watch"];

/** A card's title is its link to the full page; the chevron shows that on touch screens too. */
function TitleLink({ to, children }: { to: string; children: string }) {
  return (
    <Link to={to} className="inline-flex items-center gap-0.5 hover:text-indigo-600 hover:underline">
      {children}
      <ChevronRight aria-hidden className="h-3.5 w-3.5 text-gray-400" />
    </Link>
  );
}

function MetricCard({ label, value, note, tone }: { label: string; value: string; note: string; tone?: "green" | "red" }) {
  return (
    <div className="rounded-lg border border-gray-200 bg-white px-3 py-2">
      <p className="text-xs text-gray-500">{label}</p>
      <p className={`text-xl font-semibold ${tone === "green" ? "text-green-700" : tone === "red" ? "text-red-700" : "text-gray-900"}`}>
        {value}
      </p>
      <p className="text-xs text-gray-500">{note}</p>
    </div>
  );
}

function RegimeCard({ regime }: { regime: DashboardSummary["regime"] }) {
  return (
    <div className="rounded-lg border border-gray-200 bg-white px-3 py-2">
      <p className="text-xs text-gray-500">
        <TitleLink to="/strategy-matrix">Strategy Design Matrix</TitleLink>
      </p>
      <div className="flex h-7 items-center gap-2">
        {regime.score !== null && (
          <span className="text-sm text-gray-500">
            Score <strong className={`font-bold ${REGIME_TEXT[regime.state]}`}>{regime.score}</strong>
          </span>
        )}
        <Badge tone={REGIME_TONE[regime.state]}>{regime.state}</Badge>
      </div>
      {regime.growth_locked && <p className="text-xs text-red-700">The Growth layer is locked in this regime.</p>}
      <p className="text-xs text-gray-500">
        Base/Growth Split{" "}
        <strong className="font-bold text-gray-900">
          {regime.layer_split.base}/{regime.layer_split.growth}
        </strong>
      </p>
    </div>
  );
}

function TopPicksCard<T extends BasePick>({ title, period, to, empty, picks, badge }: {
  title: string;
  period: string | null;
  to: string;
  empty: string;
  picks: T[];
  badge: (pick: T) => React.ReactNode;
}) {
  return (
    <Card
      title={
        <>
          <TitleLink to={to}>{title}</TitleLink>
          {period && <span className="ml-2 text-sm font-normal text-gray-500">{period}</span>}
        </>
      }
    >
      {picks.length === 0 ? (
        <p className="text-sm text-gray-500">{empty}</p>
      ) : (
        <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
          {picks.map((p) => (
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
                  <Link to={`/analyze/${p.symbol}`} className="block truncate text-xs text-indigo-600 hover:underline">
                    {p.company_name}
                  </Link>
                )}
              </span>
              <span className="flex shrink-0 items-center gap-1">
                {p.blocked_reason && <Badge tone="yellow">Watch only</Badge>}
                {badge(p)}
              </span>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

export function DashboardPage() {
  const summary = useDashboardSummary();
  const d = summary.data;

  return (
    <div className="space-y-4">
      <PageHeader title="Home" subtitle="Your command center: gate, risk and what needs attention." />
      {/* The top cards already show the regime, split and portfolio value. */}
      <GateBanner showSummary={false} />

      {summary.isLoading ? (
        <Spinner page label="Loading your summary…" />
      ) : summary.isError || !d ? (
        <ErrorState page onRetry={() => void summary.refetch()}>Could not load your summary.</ErrorState>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            <RegimeCard regime={d.regime} />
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
            <TopPicksCard
              title="Top Weekly Picks"
              period={d.picks.week_of ? `Week of ${d.picks.week_of}` : null}
              to="/picks"
              empty="No picks yet. They are generated weekly."
              picks={d.picks.top}
              badge={(p) => <Badge tone={pickBadgeTone(p.confidence)}>{Math.round(p.confidence * 100)}%</Badge>}
            />

            <TopPicksCard
              title="Top Daily Picks"
              period={d.daily_picks?.pick_date ?? null}
              to="/daily-picks"
              empty="No daily picks yet. They are generated each trading day."
              picks={d.daily_picks?.top ?? []}
              badge={(p) => (
                <>
                  {p.day_status === "new" && <Badge tone="green">New</Badge>}
                  <Badge tone={pickBadgeTone(p.confidence)}>{Math.round(p.confidence * 100)}%</Badge>
                </>
              )}
            />

            <Card title={<TitleLink to="/exit-alerts">Exit Alerts & Recommendations</TitleLink>}>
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

            <Card title={<TitleLink to="/portfolio">Open Positions</TitleLink>}>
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

          </div>
        </>
      )}
    </div>
  );
}
