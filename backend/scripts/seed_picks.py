"""Seed test weekly picks into the local SQLite for UI development.

Inserts a realistic set of option and stock picks for the current week so the
Picks page shows a full list locally without needing to run the full alpha pipeline.
Skips any symbol already in the local DB for this week to avoid duplicates.

    uv run python scripts/seed_picks.py
    uv run python scripts/seed_picks.py --week 2026-12-14
    uv run python scripts/seed_picks.py --db ~/.stridealytics/local.db
    uv run python scripts/seed_picks.py --clear   # remove all picks for this week first
"""

from __future__ import annotations

import argparse
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, text

DEFAULT_DB = Path.home() / ".stridealytics" / "local.db"


def current_week_of() -> date:
    today = date.today()
    return today - timedelta(days=today.weekday())


# ---------------------------------------------------------------------------
# Test picks — varied mix of options and stock picks
# ---------------------------------------------------------------------------
def _test_picks(week_of: date) -> list[dict]:
    # Next Friday and the Friday after (realistic expiries for weekly options)
    days_to_friday = (4 - week_of.weekday()) % 7 or 7
    exp1 = week_of + timedelta(days=days_to_friday)  # this Friday
    exp2 = week_of + timedelta(days=days_to_friday + 7)  # next Friday
    exp4 = week_of + timedelta(days=days_to_friday + 21)  # 4 weeks out

    def pick(
        symbol: str,
        company: str,
        side: str,
        entry: float,
        confidence: float,
        rationale: str,
        strike: float | None = None,
        expiry: date | None = None,
        target: float | None = None,
        stop: float | None = None,
        underlying: float | None = None,
        delta: float | None = None,
        contract_note: str | None = None,
    ) -> dict:
        return {
            "id": str(uuid.uuid4()),
            "symbol": symbol,
            "company_name": company,
            "side": side,
            "strike": strike,
            "expiry": expiry.isoformat() if expiry else None,
            "entry_price": entry,
            "target_price": target,
            "stop_loss": stop,
            "underlying_price": underlying,
            "delta": delta,
            "contract_note": contract_note,
            "rationale": rationale,
            "confidence": confidence,
            "week_of": week_of.isoformat(),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "closed_at": None,
            "realized_pnl": None,
        }

    return [
        pick(
            "AAPL",
            "Apple Inc.",
            "put",
            3.20,
            0.89,
            "Short Put / Bull Put Spread; option score 8/9; IV rank 62",
            strike=185.0,
            expiry=exp2,
            target=1.60,
            stop=6.40,
            underlying=192.50,
            delta=-0.28,
            contract_note="AAPL 185P — liquid, tight spread",
        ),
        pick(
            "MSFT",
            "Microsoft Corp.",
            "put",
            2.85,
            0.78,
            "Short Put / Bull Put Spread; option score 7/9; IV rank 55",
            strike=410.0,
            expiry=exp2,
            target=1.43,
            stop=5.70,
            underlying=421.30,
            delta=-0.25,
            contract_note="MSFT 410P — IV rank elevated post-earnings",
        ),
        pick(
            "NVDA",
            "NVIDIA Corp.",
            "put",
            4.10,
            0.89,
            "Short Put / Bull Put Spread; option score 8/9; IV rank 71",
            strike=130.0,
            expiry=exp1,
            target=2.05,
            stop=8.20,
            underlying=141.80,
            delta=-0.22,
            contract_note="NVDA 130P — high IV rank, strong trend",
        ),
        pick(
            "AMZN",
            "Amazon.com Inc.",
            "put",
            2.60,
            0.78,
            "Short Put / Bull Put Spread; option score 7/9; IV rank 58",
            strike=200.0,
            expiry=exp2,
            target=1.30,
            stop=5.20,
            underlying=211.40,
            delta=-0.24,
            contract_note="AMZN 200P — above all EMAs, elevated IV",
        ),
        pick(
            "META",
            "Meta Platforms Inc.",
            "call",
            3.50,
            0.78,
            "Bear Call Spread / Iron Condor; option score 7/9; IV rank 60",
            strike=620.0,
            expiry=exp2,
            target=1.75,
            stop=7.00,
            underlying=598.20,
            delta=0.21,
            contract_note="META 620C — bearish trend, IV elevated",
        ),
        pick(
            "GOOGL",
            "Alphabet Inc.",
            "put",
            2.20,
            0.67,
            "Short Put / Bull Put Spread; option score 6/9; IV rank 48; thin liquidity (spread 9%)",
            strike=175.0,
            expiry=exp4,
            target=1.10,
            stop=4.40,
            underlying=183.60,
            delta=-0.26,
            contract_note="GOOGL 175P — spread slightly wide, flagged thin",
        ),
        pick(
            "JPM",
            "JPMorgan Chase & Co.",
            "put",
            1.95,
            0.78,
            "Short Put / Bull Put Spread; option score 7/9; IV rank 52",
            strike=235.0,
            expiry=exp2,
            target=0.98,
            stop=3.90,
            underlying=246.70,
            delta=-0.23,
            contract_note="JPM 235P — financial sector strength",
        ),
        pick(
            "GS",
            "Goldman Sachs Group Inc.",
            "put",
            2.40,
            0.67,
            "Short Put / Bull Put Spread; option score 6/9; IV rank 45",
            strike=490.0,
            expiry=exp4,
            target=1.20,
            stop=4.80,
            underlying=512.30,
            delta=-0.27,
            contract_note="GS 490P — above 20/50/200 EMAs",
        ),
        pick(
            "V",
            "Visa Inc.",
            "put",
            1.70,
            0.78,
            "Short Put / Bull Put Spread; option score 7/9; IV rank 50",
            strike=270.0,
            expiry=exp2,
            target=0.85,
            stop=3.40,
            underlying=281.90,
            delta=-0.22,
            contract_note="V 270P — low ATR, stable trend",
        ),
        pick(
            "UNH",
            "UnitedHealth Group Inc.",
            "put",
            3.80,
            0.67,
            "Short Put / Bull Put Spread; option score 6/9; IV rank 44",
            strike=510.0,
            expiry=exp4,
            target=1.90,
            stop=7.60,
            underlying=528.40,
            delta=-0.25,
            contract_note="UNH 510P — healthcare premium elevated",
        ),
        pick(
            "HD",
            "Home Depot Inc.",
            "put",
            2.10,
            0.67,
            "Short Put / Bull Put Spread; option score 6/9; IV rank 46; thin liquidity (volume 1,450)",
            strike=385.0,
            expiry=exp4,
            target=1.05,
            stop=4.20,
            underlying=398.20,
            delta=-0.24,
            contract_note="HD 385P — option volume below 2k, flagged thin",
        ),
        pick(
            "CAT",
            "Caterpillar Inc.",
            "put",
            2.90,
            0.67,
            "Short Put / Bull Put Spread; option score 6/9; IV rank 43",
            strike=350.0,
            expiry=exp4,
            target=1.45,
            stop=5.80,
            underlying=364.80,
            delta=-0.26,
            contract_note="CAT 350P — industrial sector momentum",
        ),
        pick(
            "XOM",
            "Exxon Mobil Corp.",
            "put",
            1.60,
            0.56,
            "Short Put / Bull Put Spread; option score 5/9; IV rank 41; thin liquidity (spread 9%)",
            strike=108.0,
            expiry=exp4,
            target=0.80,
            stop=3.20,
            underlying=114.60,
            delta=-0.23,
            contract_note="XOM 108P — energy sector, spread wide",
        ),
        pick(
            "LLY",
            "Eli Lilly and Co.",
            "put",
            5.40,
            0.78,
            "Short Put / Bull Put Spread; option score 7/9; IV rank 56",
            strike=740.0,
            expiry=exp2,
            target=2.70,
            stop=10.80,
            underlying=772.30,
            delta=-0.24,
            contract_note="LLY 740P — pharma premium, strong uptrend",
        ),
        pick(
            "COST",
            "Costco Wholesale Corp.",
            "put",
            2.30,
            0.67,
            "Short Put / Bull Put Spread; option score 6/9; IV rank 44",
            strike=870.0,
            expiry=exp4,
            target=1.15,
            stop=4.60,
            underlying=902.10,
            delta=-0.22,
            contract_note="COST 870P — consistent trend, low volatility",
        ),
        pick(
            "WMT",
            "Walmart Inc.",
            "stock",
            88.40,
            0.56,
            "Directional Spread; option score 5/9; IV rank 38; thin liquidity (volume 1,200)",
        ),
        pick(
            "PG",
            "Procter & Gamble Co.",
            "stock",
            165.20,
            0.56,
            "Directional Spread; option score 5/9; IV rank 36; thin liquidity (volume 1,100)",
        ),
        pick(
            "KO",
            "Coca-Cola Co.",
            "stock",
            62.80,
            0.56,
            "Directional Spread; option score 5/9; IV rank 35; thin liquidity (spread 9%)",
        ),
        pick(
            "MRK",
            "Merck & Co. Inc.",
            "put",
            1.45,
            0.56,
            "Short Put / Bull Put Spread; option score 5/9; IV rank 42; thin liquidity (spread 10%)",
            strike=95.0,
            expiry=exp4,
            target=0.73,
            stop=2.90,
            underlying=102.30,
            delta=-0.26,
            contract_note="MRK 95P — spread at thin threshold",
        ),
        pick(
            "ABBV",
            "AbbVie Inc.",
            "put",
            2.15,
            0.67,
            "Short Put / Bull Put Spread; option score 6/9; IV rank 47",
            strike=170.0,
            expiry=exp4,
            target=1.08,
            stop=4.30,
            underlying=179.60,
            delta=-0.25,
            contract_note="ABBV 170P — healthcare, above 200 EMA",
        ),
        pick(
            "TXN",
            "Texas Instruments Inc.",
            "put",
            1.90,
            0.67,
            "Short Put / Bull Put Spread; option score 6/9; IV rank 45",
            strike=190.0,
            expiry=exp4,
            target=0.95,
            stop=3.80,
            underlying=201.40,
            delta=-0.24,
            contract_note="TXN 190P — semiconductors, IV rank rising",
        ),
        pick(
            "BMY",
            "Bristol-Myers Squibb Co.",
            "put",
            1.25,
            0.56,
            "Short Put / Bull Put Spread; option score 5/9; IV rank 40; thin liquidity (volume 1,600)",
            strike=46.0,
            expiry=exp4,
            target=0.63,
            stop=2.50,
            underlying=50.80,
            delta=-0.27,
            contract_note="BMY 46P — lower volume, flagged thin",
        ),
        pick(
            "CVX",
            "Chevron Corp.",
            "stock",
            152.30,
            0.56,
            "Directional Spread; option score 5/9; IV rank 37; thin liquidity (volume 1,350)",
        ),
    ]


def seed_daily(conn, day: date, clear: bool) -> None:
    """The same test picks as today's daily list, with made-up daily values."""
    if (
        clear
        or conn.execute(
            text("SELECT count(*) FROM daily_picks WHERE pick_date = :d"), {"d": day.isoformat()}
        ).scalar()
    ):
        conn.execute(text("DELETE FROM daily_picks WHERE pick_date = :d"), {"d": day.isoformat()})
    previous = day - timedelta(days=3 if day.weekday() == 0 else 1)
    columns = (
        "id symbol company_name side strike expiry entry_price target_price stop_loss "
        "underlying_price delta contract_note rationale confidence generated_at"
    ).split()
    picks = _test_picks(day)
    for rank, pick in enumerate(picks, 1):
        repeat = rank % 3 == 0
        row = {name: pick.get(name) for name in columns}
        row.update(
            id=uuid.uuid4().hex,
            pick_date=day.isoformat(),
            compared_to=previous.isoformat(),
            price_change_pct=(rank % 5 - 2) * 1.3,
            day_status="repeat" if repeat else "new",
            days_listed=3 if repeat else 1,
            daily_score=max(20, 92 - rank * 3),
            daily_rank=rank,
            wait_reason="Sharp move against this trade (-6.4%)." if rank % 7 == 0 else None,
        )
        names = ", ".join(row)
        values = ", ".join(f":{name}" for name in row)
        conn.execute(text(f"INSERT INTO daily_picks ({names}) VALUES ({values})"), row)
    print(f"  ✓ Seeded {len(picks)} daily picks for {day}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed test weekly picks into local SQLite")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Path to local SQLite database")
    parser.add_argument("--week", help="week_of date (YYYY-MM-DD, default: this Monday)")
    parser.add_argument("--clear", action="store_true", help="Delete all picks for this week first")
    parser.add_argument("--daily", action="store_true", help="Seed today's daily picks instead")
    args = parser.parse_args()

    db_path = Path(args.db).expanduser()
    if not db_path.exists():
        print(f"✗ Database not found: {db_path}")
        print("  Run '.\\dev' or '.\\dev --copy-prod' first to create the local database.")
        sys.exit(1)

    week_of = date.fromisoformat(args.week) if args.week else current_week_of()
    print(f"Seeding picks for week of {week_of} into {db_path}")

    engine = create_engine(f"sqlite:///{db_path}")
    if args.daily:
        with engine.begin() as conn:
            seed_daily(conn, date.today(), args.clear)
        return
    with engine.begin() as conn:
        if args.clear:
            deleted = conn.execute(
                text("DELETE FROM weekly_picks WHERE week_of = :w"), {"w": week_of.isoformat()}
            ).rowcount
            print(f"  Cleared {deleted} existing picks for this week.")

        existing = {
            row[0]
            for row in conn.execute(
                text("SELECT symbol FROM weekly_picks WHERE week_of = :w"),
                {"w": week_of.isoformat()},
            )
        }
        print(
            f"  Found {len(existing)} picks already in the DB for this week: {sorted(existing) or 'none'}"
        )

        picks = _test_picks(week_of)
        new = [p for p in picks if p["symbol"] not in existing]

        if not new:
            print("  Nothing to add — all test symbols already present.")
            return

        for pick in new:
            conn.execute(
                text("""
                    INSERT INTO weekly_picks
                        (id, symbol, company_name, side, strike, expiry, entry_price,
                         target_price, stop_loss, underlying_price, delta, contract_note,
                         rationale, confidence, week_of, generated_at, closed_at, realized_pnl)
                    VALUES
                        (:id, :symbol, :company_name, :side, :strike, :expiry, :entry_price,
                         :target_price, :stop_loss, :underlying_price, :delta, :contract_note,
                         :rationale, :confidence, :week_of, :generated_at, :closed_at, :realized_pnl)
                """),
                pick,
            )

        print(f"  ✓ Inserted {len(new)} new picks  ({len(picks) - len(new)} already there)")
        print(f"  Total picks for week of {week_of}: {len(existing) + len(new)}")


if __name__ == "__main__":
    main()
