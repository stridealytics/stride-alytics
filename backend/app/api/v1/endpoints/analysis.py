"""Ticker analysis endpoint — GET /api/v1/analysis/{symbol}."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import Ctx, get_ctx
from app.api.v1.schemas.analysis import Layer, TickerAnalysisEnvelope
from app.services import analysis
from app.services.analysis_data import AnalysisData, get_analysis_data_provider
from app.services.position_data import PositionDataProvider, get_position_data_provider
from app.services.returns_data import ReturnsProvider, get_returns_provider

router = APIRouter()


@router.get("/{symbol}", response_model=TickerAnalysisEnvelope)
async def analyze(
    symbol: str,
    layer: Layer | None = Query(default=None),
    ctx: Ctx = Depends(get_ctx),
    data: AnalysisData = Depends(get_analysis_data_provider),
    returns: ReturnsProvider = Depends(get_returns_provider),
    positions: PositionDataProvider = Depends(get_position_data_provider),
) -> TickerAnalysisEnvelope:
    """Review-only analysis of one ticker. Nothing is stored and no trade is created."""
    try:
        result = await analysis.analyze_ticker(
            ctx, symbol, layer=layer, data=data, returns=returns, positions=positions
        )
    except analysis.InvalidSymbolError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except analysis.UnknownSymbolError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return TickerAnalysisEnvelope(data=result)
