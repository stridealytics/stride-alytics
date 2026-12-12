import { Link, useLocation } from "react-router-dom";

import { Card, PageHeader } from "../components/ui";

export function NotFoundPage() {
  const { pathname } = useLocation();
  return (
    <div className="space-y-4">
      <PageHeader title="Page not found" subtitle="This address does not match any page." />
      <Card>
        <p className="text-sm text-gray-700">
          Nothing is available at <code className="font-mono">{pathname}</code>.
        </p>
        <Link to="/" className="mt-3 inline-block text-sm text-indigo-600 hover:underline">
          Go to Home →
        </Link>
      </Card>
    </div>
  );
}
