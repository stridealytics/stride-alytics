import { useSearchParams } from "react-router-dom";

import { extractErrorMessage } from "../api/errors";
import { PageHeader } from "../components/ui";
import { FilterPanel, ResultsTable } from "../components/screener";
import { useRunScreener } from "../hooks/queries";
import { useScreenerStore } from "../store";

export function ScreenerPage() {
  // The Strategy Matrix links here with ?strategy=; the screener cannot filter on it yet.
  const strategy = useSearchParams()[0].get("strategy");
  const filters = useScreenerStore((s) => s.filters);
  const loading = useScreenerStore((s) => s.loading);
  const setResults = useScreenerStore((s) => s.setResults);
  const setLoading = useScreenerStore((s) => s.setLoading);
  const search = useRunScreener();

  const run = async () => {
    setLoading(true);
    try {
      const data = await search.mutateAsync(filters);
      setResults(data.results, data.spot, data.source);
    } catch {
      // Shown in the results table from search.isError.
    } finally {
      setLoading(false);
    }
  };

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
          <FilterPanel onRun={() => void run()} running={loading} />
        </div>
        <div className="lg:col-span-3">
          <ResultsTable
            error={search.isError && extractErrorMessage(search.error, "The screener request failed")}
          />
        </div>
      </div>
    </div>
  );
}
