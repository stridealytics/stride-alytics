"""Refresh the ticker typeahead list from the Nasdaq Trader symbol directory (stocks and ETFs).

Run from the repository root when the list needs updating, then commit the result:

    uv run --project backend python scripts/generate_symbols.py
"""

from __future__ import annotations

import re
import urllib.request
from pathlib import Path

BASE_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/"
# file name -> index of the "Test Issue" column
FILES = {"nasdaqlisted.txt": 3, "otherlisted.txt": 6}
OUTPUT = Path(__file__).resolve().parents[1] / "frontend" / "src" / "assets" / "symbols.txt"
# The same shape the API accepts; preferred shares, warrants and units with "$" or "=" are skipped.
SYMBOL = re.compile(r"^[A-Z][A-Z0-9]{0,5}(-[A-Z]{1,2})?$")
# Boilerplate at the end of a security name.
SUFFIX = re.compile(r"\s*(- |New )?(Class [A-Z] )?(Common Stock|Ordinary Shares?)\s*$", re.I)
MINIMUM_SYMBOLS = 5000  # fewer means a broken download: keep the old list


def parse(text: str, test_column: int) -> dict[str, str]:
    symbols: dict[str, str] = {}
    for line in text.splitlines()[1:]:
        fields = line.split("|")
        if len(fields) <= test_column or fields[test_column] != "N":
            continue  # test issues and the "File Creation Time" footer
        symbol = fields[0].strip().replace(".", "-")
        if SYMBOL.match(symbol):
            symbols[symbol] = SUFFIX.sub("", fields[1].strip())
    return symbols


def main() -> None:
    symbols: dict[str, str] = {}
    for name, test_column in FILES.items():
        with urllib.request.urlopen(BASE_URL + name, timeout=60) as response:  # noqa: S310
            symbols.update(parse(response.read().decode("utf-8"), test_column))
    if len(symbols) < MINIMUM_SYMBOLS:
        raise SystemExit(f"Only {len(symbols)} symbols downloaded; {OUTPUT.name} was not changed.")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{symbol}|{symbols[symbol]}" for symbol in sorted(symbols)]
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {len(lines)} symbols to {OUTPUT}")


if __name__ == "__main__":
    main()
