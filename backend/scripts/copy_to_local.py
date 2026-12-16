"""Copy the app's tables into a local SQLite file, to test against real data.

The source is only read (Postgres: in a read-only transaction). It is ``SOURCE_DB_URL``, or else
``DATABASE_URL`` from the backend settings. The target is always a local file, replaced each run.

    uv run python scripts/copy_to_local.py [--target FILE] [--limit ROWS_PER_TABLE]

The local dev login is a fixed user, so in the copy your rows are moved to it (otherwise the
app would not show them). The source keeps its own ids.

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
from urllib.parse import quote
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import Engine, Table, UniqueConstraint, create_engine  # noqa: E402
from sqlalchemy import PrimaryKeyConstraint, insert, inspect, select  # noqa: E402

import app.models  # noqa: E402, F401  (registers every table on Base.metadata)
from app.config import settings  # noqa: E402
from app.database import Base, normalize_url, sanitize_for_sqlite  # noqa: E402

DEFAULT_TARGET = Path(tempfile.gettempdir()) / "stride_prod_copy.db"
DEV_USER_ID = UUID(int=0)  # the user behind the app's dev-admin-token


def _drop_clashes(table: Table, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the first row for each per-user unique key (e.g. one settings row per user)."""
    keys = [
        [column.name for column in constraint.columns]
        for constraint in table.constraints
        if isinstance(constraint, (PrimaryKeyConstraint, UniqueConstraint))
    ]
    keys += [[column.name for column in index.columns] for index in table.indexes if index.unique]
    for key in (k for k in keys if "user_id" in k):
        first: dict[tuple[Any, ...], dict[str, Any]] = {}
        for row in rows:
            first.setdefault(tuple(row[name] for name in key), row)
        rows = list(first.values())
    return rows


def _move_to_dev_user(rows: dict[str, list[dict[str, Any]]], owner: UUID | None) -> str:
    """Give ``owner``'s rows (default: the only real user's) to the dev login, in memory."""
    users = [u["id"] for u in rows.get("users", []) if u["id"] != DEV_USER_ID]
    if owner is None and len(users) == 1:
        owner = users[0]
    if owner not in users:
        if not users:
            return "No real user to move to the dev login."
        ids = ", ".join(str(u) for u in users)
        return f"Rows not moved to the dev login. Run again with --user and one of: {ids}"
    rows["users"] = [u for u in rows["users"] if u["id"] != DEV_USER_ID]
    for name, table_rows in rows.items():
        column = "id" if name == "users" else "user_id"
        # Your rows go first, so they win over any the source already holds for the dev login.
        table_rows.sort(key=lambda row: row.get(column) != owner)
        for row in table_rows:
            if row.get(column) == owner:
                row[column] = DEV_USER_ID
        rows[name] = _drop_clashes(Base.metadata.tables[name], table_rows)
    return "Your rows now belong to the local dev login."


def _encode_password(url: str) -> str:
    """Percent-encode a pasted password, so "@", "#" or "/" in it do not break the address."""
    scheme, _, rest = url.partition("://")
    login, at, server = rest.rpartition("@")
    user, colon, password = login.partition(":")
    if not (at and colon):
        return url
    # "%" is kept, so an already encoded password is not encoded twice.
    return f"{scheme}://{user}:{quote(password, safe='%')}@{server}"


def _source_engine(url: str) -> Engine:
    url = normalize_url(url.replace("+aiosqlite", ""))
    if not url.startswith("postgresql"):
        return create_engine(url)
    # Sync psycopg avoids the Windows event-loop limit; the pooler has no prepared statements.
    return create_engine(url, connect_args={"prepare_threshold": None}).execution_options(
        postgresql_readonly=True
    )


def copy(
    source_url: str, target: Path, limit: int, owner: UUID | None = None
) -> tuple[dict[str, int | None], str]:
    """Replace ``target`` with the source's rows.

    Returns rows per table (None: not in source) and what happened to the user's rows.
    """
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
    moved = _move_to_dev_user(rows, owner)

    sanitize_for_sqlite(Base.metadata)
    local = create_engine(f"sqlite:///{target.as_posix()}")
    Base.metadata.drop_all(local)
    Base.metadata.create_all(local)
    with local.begin() as conn:
        for table in tables:
            if rows.get(table.name):
                conn.execute(insert(table), rows[table.name])
    local.dispose()
    counts = {t.name: len(rows[t.name]) if t.name in rows else None for t in tables}
    return counts, moved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    parser.add_argument("--limit", type=int, default=5000, help="most rows copied per table")
    parser.add_argument("--ask", action="store_true", help="prompt for the source URL (hidden)")
    parser.add_argument("--user", type=UUID, help="source user id to move to the dev login")
    args = parser.parse_args()

    source_url: str | None
    if args.ask:
        source_url = getpass.getpass("Source database URL (input is hidden): ").strip()
        if not source_url.startswith(("postgresql://", "postgresql+psycopg://")):
            sys.exit("That is not a postgresql:// address. Nothing was copied.")
        source_url = _encode_password(source_url)
        host = source_url.rpartition("@")[2].partition("/")[0]
        print(f"Received. Connecting to {host} (this can take a minute)...", flush=True)
    else:
        source_url = os.environ.get("SOURCE_DB_URL") or settings.DATABASE_URL
    if not source_url:
        sys.exit("Set SOURCE_DB_URL, or DATABASE_URL in the backend settings.")
    if source_url.endswith(args.target.as_posix()):
        sys.exit("The source and the target are the same file.")

    counts, moved = copy(source_url, args.target.resolve(), args.limit, args.user)
    for name, count in counts.items():
        note = "not in the source" if count is None else f"{count} rows"
        capped = " (limit reached)" if count == args.limit else ""
        print(f"{name:20} {note}{capped}")
    print(f"\n{moved}\nLocal copy: {args.target.resolve().as_posix()}")


if __name__ == "__main__":
    main()
