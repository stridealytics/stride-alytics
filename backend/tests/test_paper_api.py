"""GET /api/v1/paper/report (BR-121)."""

from __future__ import annotations

import asyncio
from datetime import date

from app import database
from app import models as m
from app.utils.asyncio_utils import psycopg_loop_factory


def test_report_needs_a_signed_in_user(client):
    assert client.get("/api/v1/paper/report").status_code in (401, 403)


def test_report_is_empty_before_the_job_has_run(client, dev_headers):
    body = client.get("/api/v1/paper/report", headers=dev_headers).json()
    assert body["data"] == [] and body["minimum_trades"] == 30


def _seed() -> None:
    async def go() -> None:
        async with database.get_session() as s:
            for symbol, status, pnl in (("AAA", "closed", 40), ("BBB", "open", None)):
                s.add(
                    m.PaperTrade(
                        source_date=date(2026, 1, 2),
                        week_of=date(2026, 1, 5),
                        fee=0.65,
                        symbol=symbol,
                        strategy="short_put",
                        published=True,
                        expiry=date(2026, 3, 20),
                        legs=[{"action": "Sell", "type": "put", "strike": 90}],
                        opened_on=date(2026, 1, 5),
                        open_cash=1.5,
                        open_mid=1.55,
                        max_loss=8850,
                        status=status,
                        closed_on=date(2026, 1, 9) if pnl else None,
                        realized_pnl=pnl,
                        exit_reason="target" if pnl else None,
                    )
                )
            await s.commit()

    asyncio.run(go(), loop_factory=psycopg_loop_factory())


def test_report_sums_up_each_strategy(client, dev_headers):
    _seed()
    [row] = client.get("/api/v1/paper/report", headers=dev_headers).json()["data"]
    assert (row["strategy"], row["closed"], row["open"]) == ("short_put", 1, 1)
    assert row["total_profit"] == 40 and row["too_early"] is True


def test_history_lists_tracked_contracts(client, dev_headers):
    _seed()
    rows = client.get("/api/v1/paper/history", headers=dev_headers).json()["data"]
    assert [r["symbol"] for r in rows] == ["AAA", "BBB"]
    assert rows[1]["status"] == "waiting" and rows[1]["breakevens"] == [88.5]
    assert client.get("/api/v1/paper/history?limit=201", headers=dev_headers).status_code == 422
