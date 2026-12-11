import { useCompanyNames } from "../../hooks/queries";

/** The company name under a ticker; renders nothing when the name is unknown. */
export function CompanyName({ symbol }: { symbol: string | null | undefined }) {
  const names = useCompanyNames();
  const name = symbol ? names.data?.[symbol.toUpperCase()] : undefined;
  return name ? <span className="block truncate text-xs font-normal text-gray-600">{name}</span> : null;
}
