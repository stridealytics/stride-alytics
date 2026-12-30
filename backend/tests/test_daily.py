"""Daily picks: scoring and flags (BR-140 to BR-143), the API and the daily history rows."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app import database
from app.domain import daily, history, paper
from app.models import DailyDropped, DailyPick, WeeklyPick
from app.utils.asyncio_utils import psycopg_loop_factory

TODAY = {"price": 97.0, "iv_30d": 0.32, "trend": "Above 20", "strategy": "Short Put"}
BEFORE = {"price": 100.0, "iv_30d": 0.30, "trend": "Above 20", "strategy": "Short Put"}


def _assess(today=None, before=BEFORE, listed=None):
    return daily.assess({**TODAY, "option_score": 9, **(today or {})}, before, listed)


def test_a_moderate_dip_with_rising_iv_scores_highest_for_a_sold_put():
    result = _assess()
    # 50 quality + 25 move + 15 IV + 10 new
    assert result["daily_score"] == 100
    assert result["price_change_pct"] == -3.0
    assert result["day_status"] == "new"
    assert result["wait_reason"] is None


def test_a_sharp_move_against_the_trade_waits():
    result = _assess({"price": 90.0})
    assert result["wait_reason"] == "Sharp move against this trade (-10.0%)."
    # The same fall helps a sold call.
    bear = {"strategy": "Bear Call Spread"}
    assert _assess({"price": 90.0, **bear}, {**BEFORE, **bear})["wait_reason"] is None


def test_a_changed_strategy_or_trend_waits_a_day():
    assert _assess(before={**BEFORE, "strategy": "Iron Condor"})["wait_reason"] == daily.CHANGED
    assert _assess(before={**BEFORE, "trend": "Below 20"})["wait_reason"] == daily.CHANGED


def test_a_repeat_counts_the_days_and_gets_no_freshness_points():
    result = _assess(listed={"days_listed": 2})
    assert (result["day_status"], result["days_listed"], result["daily_score"]) == ("repeat", 3, 90)


def test_without_a_previous_day_the_move_is_neutral():
    result = _assess(before=None)
    assert result["price_change_pct"] is None and result["iv_change"] is None
    assert result["daily_score"] == 80  # 50 + 12 + 7.5 + 10, rounded


def test_one_sector_holds_at_most_three_of_the_first_ten():
    def pick(i, sector, **extra):
        return {
            "symbol": f"S{i:02}",
            "sector": sector,
            "strike": 1.0,
            "daily_score": 100 - i,
            "confidence": 0.8,
            "wait_reason": None,
            **extra,
        }

    picks = [pick(i, "Tech") for i in range(5)] + [pick(i, f"Other{i}") for i in range(5, 12)]
    picks.append(pick(12, "Energy", wait_reason="Sharp move"))
    ordered = daily.order(picks)
    assert [p["sector"] for p in ordered[:10]].count("Tech") == 3
    assert [p["symbol"] for p in ordered[10:]] == ["S03", "S04", "S12"]
    assert [p["daily_rank"] for p in ordered] == list(range(1, 14))


# --------------------------------------------------------------------------------- the API


def _add(*rows) -> None:
    async def add() -> None:
        async with database.get_session() as session:
            session.add_all(rows)
            await session.commit()

    asyncio.run(add(), loop_factory=psycopg_loop_factory())


def _values(symbol: str) -> dict:
    return {
        "id": uuid4(),
        "symbol": symbol,
        "side": "put",
        "strike": 100,
        "expiry": date(2027, 2, 19),
        "entry_price": 1.5,
        "target_price": 0.75,
        "stop_loss": 3.0,
        "rationale": "Short Put",
        "confidence": 0.8,
        "generated_at": datetime.now(timezone.utc),
    }


def _daily(symbol: str, rank: int, day: date = date(2026, 12, 30)) -> DailyPick:
    return DailyPick(
        **_values(symbol),
        pick_date=day,
        day_status="new",
        days_listed=1,
        daily_score=90 - rank,
        daily_rank=rank,
    )


def test_daily_picks_are_listed_in_order_and_leave_weekly_alone(client: TestClient, dev_headers):
    _add(
        _daily("MSFT", 2),
        _daily("AAPL", 1),
        _daily("OLD", 1, date(2026, 12, 29)),
        DailyDropped(pick_date=date(2026, 12, 30), symbol="OLD", reason="screen"),
        WeeklyPick(**_values("MSFT"), week_of=date(2026, 12, 28)),
    )
    body = client.get("/api/v1/daily-picks", headers=dev_headers).json()
    assert body["pick_date"] == "2026-12-30"
    assert [p["symbol"] for p in body["data"]] == ["AAPL", "MSFT"]
    assert [p["in_weekly"] for p in body["data"]] == [False, True]
    assert body["dropped"] == [{"symbol": "OLD", "reason": "screen"}]

    one = client.get(f"/api/v1/daily-picks/{body['data'][0]['id']}", headers=dev_headers)
    assert one.json()["data"]["symbol"] == "AAPL"
    weekly = client.get("/api/v1/picks", headers=dev_headers).json()
    assert [p["symbol"] for p in weekly["data"]] == ["MSFT"]


def test_no_daily_picks_yet(client: TestClient, dev_headers):
    body = client.get("/api/v1/daily-picks", headers=dev_headers).json()
    assert (body["data"], body["pick_date"]) == ([], None)
    history_rows = client.get("/api/v1/paper/history?list=daily", headers=dev_headers)
    assert history_rows.json()["data"] == []
    report = client.get("/api/v1/paper/report?list=daily", headers=dev_headers).json()
    assert report["breakdown"] == []


# ------------------------------------------------------------------------- history and results


def _listed(symbol: str, day: str) -> dict:
    return {
        "week_of": day,
        "symbol": symbol,
        "strategy": "Short Put",
        "strike": 100.0,
        "expiry": "2027-02-19",
        "entry_price": 1.5,
        "confidence": 0.8,
        "spread": None,
        "long_strike": None,
    }


def test_history_has_one_row_per_recommendation_not_per_day():
    # AAA is listed Monday to Wednesday, BBB Monday, then again Wednesday after dropping off.
    picks = [_listed("AAA", f"2026-12-{d}") for d in (28, 29, 30)]
    picks += [_listed("BBB", "2026-12-28"), _listed("BBB", "2026-12-30")]
    rows = history.build_daily(picks, [], {}, [], date(2026, 12, 30))
    assert [(r["symbol"], r["week_of"], r["days_listed"]) for r in rows] == [
        ("BBB", "2026-12-30", 1),
        ("AAA", "2026-12-28", 3),
        ("BBB", "2026-12-28", 1),
    ]
    recent = history.build_daily(picks, [], {}, [], date(2026, 12, 30), date(2026, 12, 30))
    assert [r["week_of"] for r in recent] == ["2026-12-30", "2026-12-28"]  # AAA is still listed


def test_breakdown_groups_published_daily_trades():
    def trade(score, status, pnl, published=True, wait=None):
        return {
            "published": published,
            "variant": "",
            "daily_score": score,
            "day_status": "new",
            "wait_reason": wait,
            "status": status,
            "realized_pnl": pnl,
        }

    rows = paper.breakdown(
        [trade(80, "closed", 50.0), trade(40, "open", None), trade(90, "closed", -10.0, False)]
    )
    by_label = {(r["group"], r["label"]): r for r in rows}
    assert by_label["Daily Score", "70 and above"]["win_rate"] == 100.0
    assert by_label["Daily Score", "Under 50"]["open"] == 1
    assert by_label["Wait Flag", "No Flag"]["closed"] == 1
