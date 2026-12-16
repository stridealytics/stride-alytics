import { PageHeader } from "../components/ui";
import { PortfolioView } from "../components/portfolio";

export function PortfolioPage() {
  return (
    <div className="space-y-4">
      <PageHeader title="Portfolio" subtitle="Open positions, trade history and new trades." />
      <PortfolioView />
    </div>
  );
}
