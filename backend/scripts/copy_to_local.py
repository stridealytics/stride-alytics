"""Copy the app's tables into a local SQLite file, to test against real data.

The source is only read (Postgres: in a read-only transaction). It is ``SOURCE_DB_URL``, or else
``DATABASE_URL`` from the backend settings. The target is always a local file, replaced each run.

    uv run python scripts/copy_to_local.py [--target FILE] [--limit ROWS_PER_TABLE]

The copy holds your real trades: keep it out of the repository.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import Engine, create_engine, insert, inspect, select  # noqa: E402

import app.models  # noqa: E402, F401  (registers every table on Base.metadata)
from app.config import settings  # noqa: E402
from app.database import Base, normalize_url, sanitize_for_sqlite  # noqa: E402

DEFAULT_TARGET = Path(tempfile.gettempdir()) / "stride_prod_copy.db"


def _source_engine(url: str) -> Engine:
    url = normalize_url(url.replace("+aiosqlite", ""))
    if not url.startswith("postgresql"):
        return create_engine(url)
    # Sync psycopg avoids the Windows event-loop limit; the pooler has no prepared statements.
    return create_engine(url, connect_args={"prepare_threshold": None}).execution_options(
        postgresql_readonly=True
    )


def copy(source_url: str, target: Path, limit: int) -> dict[str, int | None]:
    """Replace ``target`` with the source's rows. Returns rows per table (None: not in source)."""
    source = _source_engine(source_url)
    existing = set(inspect(source).get_table_names())
    tables = Base.metadata.sorted_tables
    rows: dict[str, list[dict[str, Any]]] = {}
    for table in tables:
        if table.name in existing:
            with source.connect() as conn:
                result = conn.execute(select(table).limit(limit))
                rows[table.name] = [dict(r) for r in result.mappings()]
    source.dispose()

    sanitize_for_sqlite(Base.metadata)
    local = create_engine(f"sqlite:///{target.as_posix()}")
    Base.metadata.drop_all(local)
    Base.metadata.create_all(local)
    with local.begin() as conn:
        for table in tables:
            if rows.get(table.name):
                conn.execute(insert(table), rows[table.name])
    local.dispose()
    return {t.name: len(rows[t.name]) if t.name in rows else None for t in tables}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    parser.add_argument("--limit", type=int, default=5000, help="most rows copied per table")
    parser.add_argument("--ask", action="store_true", help="prompt for the source URL (hidden)")
    args = parser.parse_args()

    if args.ask:
        source_url = getpass.getpass("Source database URL (input is hidden): ").strip()
        if not source_url.startswith(("postgresql://", "postgresql+psycopg://")):
            sys.exit("That is not a postgresql:// address. Nothing was copied.")
    else:
        source_url = os.environ.get("SOURCE_DB_URL") or settings.DATABASE_URL
    if not source_url:
        sys.exit("Set SOURCE_DB_URL, or DATABASE_URL in the backend settings.")
    if source_url.endswith(args.target.as_posix()):
        sys.exit("The source and the target are the same file.")

    for name, count in copy(source_url, args.target.resolve(), args.limit).items():
        note = "not in the source" if count is None else f"{count} rows"
        capped = " (limit reached)" if count == args.limit else ""
        print(f"{name:20} {note}{capped}")
    print(f"\nLocal copy: {args.target.resolve().as_posix()}")


if __name__ == "__main__":
    main()
