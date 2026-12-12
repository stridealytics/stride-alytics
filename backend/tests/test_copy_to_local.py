"""The local copy must show the owner's rows to the dev login and leave the source alone."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, insert, make_url, select

from app.database import Base, sanitize_for_sqlite
from app.models.portfolio import Portfolio
from app.models.user import User
from app.models.user_settings import UserSettings
from scripts.copy_to_local import DEV_USER_ID, _encode_password, copy


def test_copy_moves_owner_rows_to_dev_user_only_in_the_copy(tmp_path: Path) -> None:
    sanitize_for_sqlite(Base.metadata)
    source_url = f"sqlite:///{(tmp_path / 'source.db').as_posix()}"
    source = create_engine(source_url)
    Base.metadata.create_all(source)
    owner = uuid4()
    with source.begin() as conn:
        conn.execute(insert(User).values(id=owner, email="owner@example.com"))
        conn.execute(insert(Portfolio).values(user_id=owner, name="Main"))
        # The source can already hold the dev user, with settings of its own.
        conn.execute(insert(User).values(id=DEV_USER_ID, email="admin@example.com"))
        conn.execute(insert(UserSettings).values(user_id=DEV_USER_ID, default_symbol="QQQ"))
        conn.execute(insert(UserSettings).values(user_id=owner, default_symbol="IWM"))

    counts, _ = copy(source_url, tmp_path / "local.db", limit=100)

    local = create_engine(f"sqlite:///{(tmp_path / 'local.db').as_posix()}")
    with local.connect() as conn:
        assert conn.scalar(select(Portfolio.user_id)) == DEV_USER_ID
        assert conn.scalars(select(User.id)).all() == [DEV_USER_ID]
        assert conn.scalars(select(UserSettings.default_symbol)).all() == ["IWM"]
    with source.connect() as conn:
        assert conn.scalar(select(Portfolio.user_id)) == owner
    assert counts["portfolios"] == 1
    source.dispose()
    local.dispose()


def test_pasted_password_with_url_characters_is_encoded() -> None:
    url = make_url(
        _encode_password("postgresql://postgres.ref:a@b#c/d@db.example.com:5432/postgres")
    )
    assert (url.password, url.host, url.port) == ("a@b#c/d", "db.example.com", 5432)
    encoded = "postgresql://postgres:a%40b@db.example.com/postgres"
    assert _encode_password(encoded) == encoded
