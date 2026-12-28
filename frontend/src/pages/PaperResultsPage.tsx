import { Badge, Card, PageHeader, Table } from "../components/ui";
import { usePaperReport } from "../hooks/queries";
import type { PaperResult } from "../types";
import { STRATEGY_NAMES, VARIANT_NAMES, money } from "../utils/paper";

const percent = (value: number | null) => (value === null ? "—" : `${value}%`);

export function PaperResultsPage() {
  const report = usePaperReport();
  const minimum = report.data?.minimum_trades ?? 30;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Paper Results"
        subtitle="Simulated trades of the screener's contracts, one contract each, filled at the bid and ask with fees. No real money is involved."
      />
      <Card title="Results by strategy">
        <Table<PaperResult>
          loading={report.isLoading}
          error={report.isError && "Could not load the paper results. Try refreshing."}
          onRetry={() => void report.refetch()}
          rows={report.data?.data ?? []}
          rowKey={(r) => `${r.strategy}-${r.variant}-${r.published}`}
          empty="No paper trades yet. They are recorded once the daily tracking job has run."
          columns={[
            {
              key: "strategy",
              header: "Strategy",
              render: (r) => (
                <>
                  {STRATEGY_NAMES[r.strategy] ?? r.strategy}
                  {r.variant && ` (${VARIANT_NAMES[r.variant] ?? r.variant})`}
                  {r.too_early && (
                    <span className="ml-2">
                      <Badge tone="blue">Too early to judge</Badge>
                    </span>
                  )}
                </>
              ),
            },
            { key: "list", header: "List", render: (r) => (r.published ? "Published" : "Filtered out") },
            { key: "closed", header: "Closed", align: "right", render: (r) => `${r.closed} of ${minimum}` },
            { key: "open", header: "Open", align: "right" },
            { key: "win_rate", header: "Win rate", align: "right", render: (r) => percent(r.win_rate) },
            { key: "average_win", header: "Average win", align: "right", render: (r) => money(r.average_win) },
            { key: "average_loss", header: "Average loss", align: "right", render: (r) => money(r.average_loss) },
            { key: "profit_per_trade", header: "Per trade", align: "right", render: (r) => money(r.profit_per_trade) },
            { key: "total_profit", header: "Total", align: "right", render: (r) => money(r.total_profit) },
            { key: "return_on_risk", header: "Return on risk", align: "right", render: (r) => percent(r.return_on_risk) },
            {
              key: "worst",
              header: "Worst losing run",
              align: "right",
              render: (r) =>
                r.worst_losing_run ? `${r.worst_losing_run} (${money(r.worst_losing_run_amount)})` : "—",
            },
          ]}
        />
      </Card>
    </div>
  );
}
