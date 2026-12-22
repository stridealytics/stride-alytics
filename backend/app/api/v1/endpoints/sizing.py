"""Position sizing endpoint (FR-600–670)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import Ctx, get_ctx
from app.api.v1.schemas.trading import SizingRequest
from app.domain import downtrend as dt
from app.domain.allocation import layer_split
from app.domain.sizing import SizingResult, calculate_sizing
from app.services.trading import load_account, open_bearish_risk

router = APIRouter()


def _block(result: SizingResult, rule_id: str, message: str) -> None:
    result.blocked, result.quantity, result.risk_amount = True, 0, None
    result.reasons.append({"rule_id": rule_id, "message": message})


def _apply_downtrend(
    result: SizingResult,
    payload: SizingRequest,
    *,
    equity: float,
    base_risk_pct: float,
    open_risk: float,
) -> None:
    if payload.layer == "growth":
        _block(result, "BR-113", "The Growth layer is closed in a downtrend.")
        return
    per_contract = payload.max_loss_per_contract
    if not per_contract:
        _block(result, "BR-115", "Enter the spread's max loss per contract to size it.")
        return
    limit = min(dt.max_trade_risk(equity, base_risk_pct), equity * dt.TOTAL_BEARISH_CAP - open_risk)
    quantity = min(result.quantity, max(0, int((limit + 0.005) // per_contract)))
    if quantity < 1:
        _block(result, "BR-115", f"One contract risks more than the ${max(limit, 0):,.0f} left.")
        return
    result.quantity = quantity
    result.risk_amount = round(quantity * per_contract, 2)


@router.post("/calculate")
async def calculate(payload: SizingRequest, ctx: Ctx = Depends(get_ctx)) -> dict[str, Any]:
    """Quantity and risk for a candidate trade, using your settings, the regime and band usage."""
    account = await load_account(ctx)
    s = account.settings
    risk_pct = payload.risk_pct or (
        s["base_risk_pct"] if payload.layer == "base" else s["growth_risk_pct"]
    )
    exposure = await ctx.repo.open_band_exposure(ctx.user_id)
    mode = account.regime.mode
    regime_state = account.regime.state
    if mode == dt.DOWNTREND:
        # BR-115 halves the Base risk itself, so the DEFENSIVE halving is not applied twice.
        risk_pct = min(risk_pct, s["base_risk_pct"]) * dt.SIZE_FACTOR
        regime_state = "NORMAL"
    result = calculate_sizing(
        account_size=s["account_size"],
        layer=payload.layer,
        risk_pct=risk_pct,
        regime_state=regime_state,
        credit=payload.credit,
        max_loss_per_contract=payload.max_loss_per_contract,
        band=payload.band,
        band_caps=s["band_caps"],
        band_exposure_dollars=exposure.get(payload.band, 0.0) if payload.band else 0.0,
    )
    if mode == dt.CAUTION:
        _block(result, "BR-010", "The market block is on: nothing new may be opened.")
    elif mode == dt.DOWNTREND:
        _apply_downtrend(
            result,
            payload,
            equity=account.equity,
            base_risk_pct=s["base_risk_pct"],
            open_risk=await open_bearish_risk(ctx),
        )
    return {
        "success": True,
        "data": {
            **result.to_dict(),
            "account_size": s["account_size"],
            "regime_state": account.regime.state,
            "layer_split": layer_split(account.regime.state),
        },
    }
