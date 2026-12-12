import { useSearchParams } from "react-router-dom";

import { PageHeader } from "../components/ui";
import { FilterPanel, ResultsTable } from "../components/screener";

export function ScreenerPage() {
  // The Strategy Matrix links here with ?strategy=; the screener cannot filter on it yet.
  const strategy = useSearchParams()[0].get("strategy");

  return (
    <div className="space-y-4">
      <PageHeader title="Options Screener" subtitle="Filter the chain by strike, expiry, IV, volume, and Greeks." />
      {strategy && (
        <p role="status" className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Filtering by strategy is under construction, so “{strategy}” is not applied. Set the filters below yourself.
        </p>
      )}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        <div className="lg:col-span-1">
          <FilterPanel />
        </div>
        <div className="lg:col-span-3">
          <ResultsTable />
        </div>
      </div>
    </div>
  );
}
