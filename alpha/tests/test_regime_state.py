"""The screener reads the latest market regime from the table the scheduler writes."""

from fake_supabase import FakeSupabase

from app import main
from app.database import supabase_client


def _use(monkeypatch, client):
    monkeypatch.setattr(supabase_client, "get_supabase_client", lambda: client)


def test_reads_the_newest_day(monkeypatch):
    client = FakeSupabase()
    client.table("market_regime").insert(
        [{"as_of": "2026-12-24", "state": "GROWTH"}, {"as_of": "2026-12-28", "state": "DEFENSIVE"}]
    ).execute()
    _use(monkeypatch, client)

    assert main._fetch_regime_state() == "DEFENSIVE"


def test_no_rows_or_a_failed_read_means_no_adjustment(monkeypatch):
    _use(monkeypatch, FakeSupabase())
    assert main._fetch_regime_state() is None

    _use(monkeypatch, FakeSupabase(fail_on="market_regime"))
    assert main._fetch_regime_state() is None
