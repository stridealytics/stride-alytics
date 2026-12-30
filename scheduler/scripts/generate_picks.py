"""
Publish next week's picks. Scheduled: Fridays 22:00 UTC, after the market close, with a second run
Saturdays 12:00 UTC in case Friday's failed (a re-run adds no duplicates).

Alpha (``alpha/app/main.py``) is the single place that decides what a pick is: its option score,
14-day earnings buffer and band rules produce the ``weekly_watchlist`` table every weekday. This
script only copies the latest day of that list into ``weekly_picks`` (the table the app reads), so
the app can never show a pick that alpha's rules would reject. It computes nothing itself. The only
market-data call is a best-effort company-name lookup (yfinance) for display; a failed lookup leaves
the name empty and never blocks publishing.

Liquidity: alpha's daily metrics carry each ticker's bid/ask spread and option volume. A pick with a
spread above 15% is left out; one above 10% (or under 2,000 contracts of volume) is kept but marked
"thin liquidity" in its rationale and ranked below the liquid ones. Missing metrics are never a
reason to drop a pick.

That spread is measured near the current price on an expiry about 30 days out, not on the contract
alpha chose. A pick with a chosen contract already passed the 10% spread and 500 open interest limits
on the legs it would trade, so the ticker-level spread neither drops it nor marks it thin.

Alpha chooses the short contract (``alpha/app/screener/pick_contract.py``), and for a call also the
bought leg: a call is never published without one. A pick with one gets its
strike, expiry and credit, plus exit levels: buy back at 50% of the credit, stop at a loss of 100%
of the credit. Without one those columns are left empty rather than invented. The run fails (non-zero exit, so the workflow alerts) when alpha's list is missing, empty
or stale, instead of publishing an empty or outdated week.
"""

import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

import httpx
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
SENDGRID_API_KEY = os.getenv("SENDGRID_API_KEY", "")

PICKS_LIMIT = int(os.getenv("PICKS_LIMIT", "30"))
# A weekend run publishes Friday's list (1 or 2 days old); allow a long weekend or a missed day on top.
MAX_LIST_AGE_DAYS = int(os.getenv("PICKS_MAX_LIST_AGE_DAYS", "5"))
TARGET_OF_CREDIT = 0.5  # buy back at half the credit
STOP_OF_CREDIT = 2.0  # buy back at twice the credit: a loss of 100% of it
SPREAD_HARD_MAX = float(os.getenv("PICKS_SPREAD_HARD_MAX", "15"))  # percent: wider is left out
SPREAD_THIN = float(os.getenv("PICKS_SPREAD_THIN", "10"))  # percent: wider is marked thin
VOLUME_THIN = float(os.getenv("PICKS_VOLUME_THIN", "2000"))  # contracts: fewer is marked thin
MAX_OPTION_SCORE = 9  # number of scoring rules in alpha/app/screener/compute_option_score.py


def side_for(strategy: str | None) -> str:
    """Option type of the tag's lead structure: 'call' or 'put', otherwise 'stock' (neutral).

    Direction words alone mislead ("Bull Put Spread" is a put, "Bear Call Spread" is a call), so
    read the option type that follows them.
    """
    text = (strategy or "").lower()
    match = re.search(r"\b(?:bull|bear)\s+(put|call)\b", text)
    if match:
        return match.group(1)
    if "short put" in text:
        return "put"
    return "stock"


def _number(value) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def thin_reason(liquidity: dict | None) -> str | None:
    """Why a ticker's option liquidity is thin, or None when it is fine or not known."""
    spread = _number((liquidity or {}).get("spread"))
    volume = _number((liquidity or {}).get("volume"))
    if spread is not None and spread > SPREAD_THIN:
        return f"spread {spread:.0f}%"
    if volume is not None and volume < VOLUME_THIN:
        return f"volume {volume:,.0f}"
    return None


def has_contract(row: dict) -> bool:
    """True when alpha chose a contract for this row that will be published."""
    if row.get("contract_spread") is not None:
        return True
    if _number(row.get("contract_strike")) is None:
        return False
    return not needs_long_leg(side_for(row.get("strategy")), row.get("strategy")) or (
        _number(row.get("contract_long_strike")) is not None
    )


def needs_long_leg(side: str, strategy: str | None) -> bool:
    """True when the sold option is only published with its bought leg: any call (BR-111), and a
    "spread only" put."""
    return side == "call" or "spread only" in str(strategy or "").lower()


def build_rationale(row: dict, liquidity: dict | None = None) -> str:
    """One readable line from alpha's own fields."""
    parts = [str(row.get("strategy") or "Screened candidate")]
    score = _number(row.get("option_score"))
    if score is not None:
        parts.append(f"option score {score:.0f}/{MAX_OPTION_SCORE}")
    iv_rank = _number(row.get("iv_rank_1y"))
    if iv_rank is not None:
        parts.append(f"IV rank {iv_rank:.0f}")
    if row.get("next_earnings_date"):
        parts.append(f"next earnings {str(row['next_earnings_date'])[:10]}")
    thin = thin_reason(liquidity)
    if thin:
        parts.append(f"thin liquidity ({thin})")
    return "; ".join(parts)


def lookup_company_names(symbols: list[str]) -> dict[str, str]:
    """Best-effort ``{symbol: company name}`` from yfinance; symbols that fail are left out."""
    import yfinance as yf

    names: dict[str, str] = {}
    for symbol in symbols:
        try:
            info = yf.Ticker(symbol).info or {}
        except Exception as exc:  # Yahoo hiccup or unknown symbol: publish without a name
            print(f"[INFO] no company name for {symbol}: {exc}")
            continue
        name = info.get("longName") or info.get("shortName")
        if name:
            names[symbol] = str(name).strip()
    return names


def contract_fields(row: dict, side: str) -> dict:
    """The pick columns that come from alpha's chosen contract.

    Empty when the watchlist has no contract columns (migration 019 not applied), so publishing
    keeps working against the older table.
    """
    if "contract_note" not in row:
        return {}
    price = round(_number(row["price"]), 2)
    fields = {
        "underlying_price": price,
        "delta": None,
        "contract_note": row.get("contract_note"),
    }
    # Only when the watchlist has the column, so publishing works before migration 021. Every pick
    # then carries the key: a bulk insert needs the same keys on every row.
    has_long_leg = "contract_long_strike" in row
    if has_long_leg:
        fields["long_strike"] = None
    # Iron condors and debit spreads travel whole in ``spread`` (migration 022); the single-contract
    # columns stay empty for them.
    if "contract_spread" in row:
        fields["spread"] = row.get("contract_spread")
    strike, credit = _number(row.get("contract_strike")), _number(row.get("contract_credit"))
    if side == "stock" or strike is None or not credit or not row.get("contract_expiry"):
        return fields
    long_strike = _number(row.get("contract_long_strike"))
    if long_strike is None and needs_long_leg(side, row.get("strategy")):
        return fields  # never publish a naked call (BR-111) or half of a spread
    if long_strike is not None:
        fields["long_strike"] = long_strike
    return {
        **fields,
        "delta": _number(row.get("contract_delta")),
        "strike": strike,
        "expiry": str(row["contract_expiry"])[:10],
        "entry_price": credit,
        "target_price": round(credit * TARGET_OF_CREDIT, 4),
        "stop_loss": round(credit * STOP_OF_CREDIT, 4),
    }


def build_picks(
    rows: list[dict],
    week_of: str,
    limit: int = PICKS_LIMIT,
    names: dict[str, str] | None = None,
    liquidity: dict[str, dict] | None = None,
) -> list[dict]:
    """Top ``limit`` ``weekly_picks`` rows from alpha's watchlist rows.

    Rows without a ticker or a price are skipped (``entry_price`` is required), and so are rows
    whose spread is above ``SPREAD_HARD_MAX``. Order: a chosen contract first, then liquid before
    thin, then option score, then IV rank. ``names`` maps a symbol to its company name (None when
    unknown); ``liquidity`` maps a symbol to ``{"spread": %, "volume": contracts}``.
    """
    names = names or {}
    liquidity = liquidity or {}

    def liq(row: dict) -> dict:
        found = liquidity.get(str(row["ticker"]).upper(), {})
        if has_contract(row):
            return {k: v for k, v in found.items() if k != "spread"}
        return found

    def too_wide(row: dict) -> bool:
        spread = _number(liq(row).get("spread"))
        return spread is not None and spread > SPREAD_HARD_MAX

    usable = [
        r
        for r in rows
        if r.get("ticker") and _number(r.get("price")) is not None and not too_wide(r)
    ]
    usable.sort(
        key=lambda r: (
            _number(r.get("contract_strike")) is not None or r.get("contract_spread") is not None,
            thin_reason(liq(r)) is None,
            _number(r.get("option_score")) or 0,
            _number(r.get("iv_rank_1y")) or 0,
        ),
        reverse=True,
    )
    picks = []
    for row in usable[:limit]:
        score = _number(row.get("option_score")) or 0
        symbol = str(row["ticker"]).upper()
        side = side_for(row.get("strategy"))
        picks.append(
            {
                "symbol": symbol,
                "company_name": names.get(symbol),
                "sector": row.get("sector"),
                "side": side,
                "strike": None,
                "expiry": None,
                "entry_price": round(_number(row["price"]), 2),
                "target_price": None,
                "stop_loss": None,
                "rationale": build_rationale(row, liq(row)),
                "confidence": round(min(1.0, max(0.0, score / MAX_OPTION_SCORE)), 2),
                "week_of": week_of,
                **contract_fields(row, side),
            }
        )
    return picks


def check_fresh(day: str, today: date, max_age_days: int = MAX_LIST_AGE_DAYS) -> None:
    """Raise if alpha's latest list is older than ``max_age_days`` (alpha stopped running)."""
    age = (today - date.fromisoformat(day[:10])).days
    if age > max_age_days:
        raise RuntimeError(
            f"alpha's latest weekly_watchlist is from {day[:10]} ({age} days old, "
            f"limit {max_age_days}); not publishing stale picks"
        )


# 21:00 UTC on Friday is at or after the 4 PM New York close, in summer and in winter.
FRIDAY_CLOSE_HOUR_UTC = 21


def week_start(now: datetime) -> date:
    """Monday of the week the picks are for: next week once Friday's market has closed."""
    today = now.date()
    monday = today - timedelta(days=today.weekday())
    closed = today.weekday() > 4 or (today.weekday() == 4 and now.hour >= FRIDAY_CLOSE_HOUR_UTC)
    return monday + timedelta(days=7) if closed else monday


def _headers() -> dict:
    return {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}


def fetch_latest_watchlist(client: httpx.Client) -> tuple[str, list[dict]]:
    """``(day, rows)`` for the newest day in alpha's ``weekly_watchlist`` table."""
    url = f"{SUPABASE_URL}/rest/v1/weekly_watchlist"
    latest = client.get(
        url, headers=_headers(), params={"select": "date", "order": "date.desc", "limit": "1"}
    )
    latest.raise_for_status()
    found = latest.json()
    if not found:
        raise RuntimeError("alpha's weekly_watchlist is empty; nothing to publish")
    day = str(found[0]["date"])[:10]
    rows = client.get(url, headers=_headers(), params={"select": "*", "date": f"like.{day}*"})
    rows.raise_for_status()
    return day, rows.json()


def fetch_liquidity(client: httpx.Client, day: str) -> dict[str, dict]:
    """``{SYMBOL: {"spread": %, "volume": contracts}}`` from alpha's metrics for ``day``.

    Best effort: any failure returns ``{}`` so picks are still published, just without the flag.
    """
    try:
        resp = client.get(
            f"{SUPABASE_URL}/rest/v1/daily_metrics",
            headers=_headers(),
            params={
                "select": "ticker,bid_ask_spread_pct,option_volume",
                "date": f"like.{day}*",
            },
        )
        resp.raise_for_status()
        return {
            str(r["ticker"]).upper(): {
                "spread": r.get("bid_ask_spread_pct"),
                "volume": r.get("option_volume"),
            }
            for r in resp.json()
        }
    except Exception as exc:  # noqa: BLE001 - liquidity is a flag, never a reason to not publish
        print(f"[INFO] no liquidity data, publishing without the thin-liquidity flag: {exc}")
        return {}


def existing_picks(client: httpx.Client, week_of: str) -> dict[str, str | None]:
    """``{symbol: company_name}`` already published for the week. ``strike`` and ``expiry`` are
    NULL, so the table's unique key cannot stop a re-run from adding duplicates; this check does."""
    resp = client.get(
        f"{SUPABASE_URL}/rest/v1/weekly_picks",
        headers=_headers(),
        params={"select": "symbol,company_name", "week_of": f"eq.{week_of}"},
    )
    resp.raise_for_status()
    return {str(r["symbol"]).upper(): r.get("company_name") for r in resp.json()}


def backfill_names(
    client: httpx.Client, week_of: str, have: dict[str, str | None], names: dict[str, str]
) -> int:
    """Fill ``company_name`` on this week's rows published without one. Returns rows updated."""
    updated = 0
    for symbol, current in have.items():
        name = names.get(symbol)
        if current or not name:
            continue
        resp = client.patch(
            f"{SUPABASE_URL}/rest/v1/weekly_picks",
            headers={**_headers(), "Content-Type": "application/json"},
            params={"symbol": f"eq.{symbol}", "week_of": f"eq.{week_of}"},
            json={"company_name": name},
        )
        resp.raise_for_status()
        updated += 1
    return updated


CONTRACT_COLUMNS = (
    "strike",
    "expiry",
    "entry_price",
    "target_price",
    "stop_loss",
    "delta",
    "underlying_price",
    "contract_note",
    "long_strike",
    "spread",
)


def without_contract(client: httpx.Client, week_of: str) -> set[str]:
    """Symbols already published this week with no strike (published before a contract existed)."""
    resp = client.get(
        f"{SUPABASE_URL}/rest/v1/weekly_picks",
        headers=_headers(),
        params={"select": "symbol", "week_of": f"eq.{week_of}", "strike": "is.null"},
    )
    resp.raise_for_status()
    return {str(r["symbol"]).upper() for r in resp.json()}


def backfill_contracts(client: httpx.Client, week_of: str, picks: list[dict]) -> int:
    """Add the chosen contract to this week's picks that have none. Never changes a set strike."""
    empty = without_contract(client, week_of)
    updated = 0
    for pick in picks:
        spread = pick.get("spread")
        if pick["symbol"] not in empty or (pick.get("strike") is None and not spread):
            continue
        resp = client.patch(
            f"{SUPABASE_URL}/rest/v1/weekly_picks",
            headers={**_headers(), "Content-Type": "application/json"},
            params={
                "symbol": f"eq.{pick['symbol']}",
                "week_of": f"eq.{week_of}",
                "strike": "is.null",
                # A published spread is never replaced, like a published strike.
                **({"spread": "is.null"} if spread else {}),
            },
            # long_strike is sent only when the pick has it (migration 021 applied).
            json={k: pick.get(k) for k in CONTRACT_COLUMNS if k in pick},
        )
        resp.raise_for_status()
        updated += 1
    return updated


def refresh_notes(client: httpx.Client) -> int:
    """Show today's reason on this week's picks that have no contract. Returns rows updated.

    Only ``contract_note`` changes: no contract is added and nothing is reordered.
    """
    resp = client.get(
        f"{SUPABASE_URL}/rest/v1/weekly_picks",
        headers=_headers(),
        params={"select": "week_of", "order": "week_of.desc", "limit": 1},
    )
    resp.raise_for_status()
    newest = resp.json()
    if not newest:
        return 0
    week_of = newest[0]["week_of"]
    resp = client.get(
        f"{SUPABASE_URL}/rest/v1/weekly_picks",
        headers=_headers(),
        params={
            "select": "symbol,contract_note",
            "week_of": f"eq.{week_of}",
            "strike": "is.null",
            "spread": "is.null",
        },
    )
    resp.raise_for_status()
    shown = {str(r["symbol"]).upper(): r.get("contract_note") for r in resp.json()}
    _, rows = fetch_latest_watchlist(client)
    updated = 0
    for row in rows:
        symbol, note = str(row.get("ticker")).upper(), row.get("contract_note")
        if symbol not in shown or not note or note == shown[symbol]:
            continue
        resp = client.patch(
            f"{SUPABASE_URL}/rest/v1/weekly_picks",
            headers={**_headers(), "Content-Type": "application/json"},
            params={"symbol": f"eq.{symbol}", "week_of": f"eq.{week_of}", "strike": "is.null"},
            json={"contract_note": note},
        )
        resp.raise_for_status()
        updated += 1
    return updated


def main() -> None:
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("✗ SUPABASE_URL and SUPABASE_KEY must be set")
        sys.exit(1)

    if "--notes-only" in sys.argv[1:]:
        with httpx.Client(timeout=15) as client:
            print(f"✓ Updated the reason on {refresh_notes(client)} picks without a contract")
        return

    now = datetime.now(timezone.utc)
    today = now.date()
    week_of = week_start(now).isoformat()

    with httpx.Client(timeout=15) as client:
        day, rows = fetch_latest_watchlist(client)
        check_fresh(day, today)
        picks = build_picks(rows, week_of, liquidity=fetch_liquidity(client, day))
        names = lookup_company_names([p["symbol"] for p in picks])
        for pick in picks:
            pick["company_name"] = names.get(pick["symbol"])
        print(f"📊 alpha list of {day}: {len(rows)} rows → top {len(picks)} for week of {week_of}")
        if not picks:
            print("✗ alpha's list has no usable rows (needs a ticker and a price)")
            sys.exit(1)

        have = existing_picks(client, week_of)
        filled = backfill_names(client, week_of, have, names)
        if filled:
            print(f"  ✎ added a company name to {filled} existing picks")
        added = backfill_contracts(client, week_of, picks)
        if added:
            print(f"  ✎ added a contract to {added} existing picks")
        new = [p for p in picks if p["symbol"] not in have]
        for i, pick in enumerate(picks, 1):
            mark = "already published" if pick["symbol"] in have else "new"
            print(f"  {i}. {pick['symbol']} ({pick['side']}) confidence {pick['confidence']} [{mark}]")

        if new:
            resp = client.post(
                f"{SUPABASE_URL}/rest/v1/weekly_picks",
                headers={**_headers(), "Content-Type": "application/json"},
                json=new,
            )
            if resp.status_code >= 400:
                print(f"✗ Supabase insert failed: {resp.status_code} {resp.text[:200]}")
                sys.exit(1)

    print(f"\n✓ Done. Published {len(new)} new weekly picks ({len(picks) - len(new)} already there)")
    print(f"  Week of: {week_of}")

    if SENDGRID_API_KEY:
        print("  📧 Email notification ready (SendGrid configured)")
    else:
        print("  📧 Email notification skipped (SENDGRID_API_KEY not set)")


if __name__ == "__main__":
    main()
