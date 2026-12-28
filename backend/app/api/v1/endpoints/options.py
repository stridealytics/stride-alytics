"""Option chain for the chain page (FR-300–320)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from app.api.deps import get_repo
from app.api.middleware.auth import CurrentUser, get_current_user
from app.repositories.sql import Repo
from app.services.screener import ChainProvider, get_chain_provider
from app.utils.validators import normalize_symbol

router = APIRouter()

# A saved price older than this is not shown; it spans a long weekend.
MAX_SNAPSHOT_AGE = timedelta(days=5)


def _side(row: dict[str, Any]) -> dict[str, Any]:
    delta = row.get("delta")
    return {
        "bid": row["bid"],
        "ask": row["ask"],
        "last": row["last_price"],
        "iv": row["implied_vol"],
        "delta": delta,
        "gamma": row.get("gamma"),
        "theta": row.get("theta"),
        "vega": row.get("vega"),
        "open_interest": row["open_interest"],
        "volume": row["volume"],
        # Probability a short option expires worthless (delta approximation, FR-300).
        "pop_short": None if delta is None else round(1 - min(abs(delta), 1.0), 4),
    }


@router.get("/chain")
async def chain(
    symbol: str = Query(min_length=1, max_length=12),
    expiry: date | None = Query(default=None, description="Default: the nearest expiry"),
    _user: CurrentUser = Depends(get_current_user),
    provider: ChainProvider = Depends(get_chain_provider),
    repo: Repo = Depends(get_repo),
) -> dict[str, Any]:
    """Calls and puts per strike for one expiry.

    ``source`` is ``live``, ``saved`` (the live request failed, so the last saved prices are
    returned with their ``as_of`` time) or ``synthetic``.
    """
    sym = normalize_symbol(symbol)
    wanted = (expiry.isoformat(),) if expiry else ()
    spot, rows, source = await run_in_threadpool(provider, sym, *wanted)
    saved = None
    if source != "live":
        since = datetime.now(timezone.utc) - MAX_SNAPSHOT_AGE
        saved = await repo.option_snapshot(sym, expiry, since)
    if saved:
        spot, rows, source = saved["spot"], saved["rows"], "saved"
    if not rows:
        raise HTTPException(status_code=404, detail=f"No option chain found for {sym}")

    expiries = saved["expiries"] if saved else sorted({r["expiry"] for r in rows})
    chosen = saved["expiry"] if saved else expiry.isoformat() if expiry else expiries[0]
    if chosen not in expiries:
        raise HTTPException(status_code=404, detail=f"No chain for {sym} expiring {chosen}")

    strikes: dict[float, dict[str, Any]] = {}
    for r in rows:
        if r["expiry"] != chosen:
            continue
        slot = strikes.setdefault(r["strike"], {"strike": r["strike"], "call": None, "put": None})
        slot[r["option_type"]] = _side(r)

    return {
        "success": True,
        "data": {
            "symbol": sym,
            "spot": spot,
            "source": source,
            "as_of": saved["as_of"].isoformat() if saved else None,
            "expiry": chosen,
            "dte": (date.fromisoformat(chosen) - date.today()).days,
            "expiries": expiries,
            "strikes": [strikes[k] for k in sorted(strikes)],
        },
    }
