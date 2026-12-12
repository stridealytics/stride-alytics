/** Small formatting helpers (numbers, currency, IV, dates). */

const USD = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 2,
});

const NUM = new Intl.NumberFormat("en-US", { maximumFractionDigits: 4 });

export const fmtUsd = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : USD.format(v);

/** P&L: "+" on a gain, "-" on a loss, no sign on zero. */
export const fmtSignedUsd = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${USD.format(v)}`;

/** Text colour for a P&L. Zero and unknown stay neutral. */
export const pnlClass = (v: number | null | undefined) => (!v ? "text-gray-900" : v > 0 ? "text-green-700" : "text-red-700");

const COMPACT_USD = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumFractionDigits: 1,
});

/** "$4.9T", "$84B". */
export const fmtCompactUsd = (v: number) => COMPACT_USD.format(v);

export const fmtNum = (v: number | null | undefined, digits = 4) =>
  v === null || v === undefined ? "—" : NUM.format(Number(v.toFixed(digits)));

export const fmtPct = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined ? "—" : `${(v * 100).toFixed(digits)}%`;

export const fmtIv = (v: number | null | undefined) => fmtPct(v, 1);

export const fmtDate = (iso: string | null | undefined) =>
  !iso ? "—" : new Date(iso).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });

/** "Dec 11". For dates without a time zone: formatted as UTC to keep the same calendar day. */
export const fmtDay = (iso: string) =>
  new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

export const classNames = (...c: (string | false | null | undefined)[]) =>
  c.filter(Boolean).join(" ");
