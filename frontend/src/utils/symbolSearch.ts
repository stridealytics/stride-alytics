/** Matching for the ticker typeahead. The list is filtered in the browser. */

export interface SymbolEntry {
  symbol: string;
  name: string;
}

export const MAX_SUGGESTIONS = 8;

/** The shape the API accepts, after `toSymbol`. */
const SYMBOL_PATTERN = /^[A-Z][A-Z0-9]{0,5}(-[A-Z]{1,2})?$/;

/** Upper-case, with a hyphen for share classes (BRK.B -> BRK-B). */
export const toSymbol = (text: string) => text.trim().toUpperCase().replace(/\./g, "-");

export const isSymbolShaped = (text: string) => SYMBOL_PATTERN.test(toSymbol(text));

export const parseSymbolList = (text: string): SymbolEntry[] =>
  text
    .split("\n")
    .filter(Boolean)
    .map((line) => {
      const [symbol, name = ""] = line.split("|");
      return { symbol, name: name.trim() };
    });

/** Exact symbol first, then symbols starting with the text, then company names with such a word. */
export function searchSymbols(entries: SymbolEntry[], query: string): SymbolEntry[] {
  const symbol = toSymbol(query);
  const word = query.trim().toLowerCase();
  if (!word) return [];
  const exact: SymbolEntry[] = [];
  const prefix: SymbolEntry[] = [];
  const named: SymbolEntry[] = [];
  for (const entry of entries) {
    if (entry.symbol === symbol) exact.push(entry);
    else if (entry.symbol.startsWith(symbol)) prefix.push(entry);
    else {
      const name = entry.name.toLowerCase();
      if (name.startsWith(word) || name.includes(` ${word}`)) named.push(entry);
    }
  }
  prefix.sort((a, b) => a.symbol.length - b.symbol.length);
  // A company whose name starts with the text beats one that merely mentions it.
  named.sort(
    (a, b) =>
      Number(!a.name.toLowerCase().startsWith(word)) -
        Number(!b.name.toLowerCase().startsWith(word)) || a.symbol.length - b.symbol.length,
  );
  return [...exact, ...prefix, ...named].slice(0, MAX_SUGGESTIONS);
}
