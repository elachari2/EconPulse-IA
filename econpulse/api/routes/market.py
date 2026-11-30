from __future__ import annotations

from datetime import date
import math

import pandas as pd
from fastapi import APIRouter, HTTPException, Query, Request

from ...intelligence.indicators import (
    calculate_technical_indicators,
    filter_market_dates,
)

router = APIRouter()


def _clean_records(frame: pd.DataFrame) -> list[dict]:
    records = []
    for raw in frame.to_dict("records"):
        record = {}
        for key, value in raw.items():
            if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
                record[key] = None
            elif pd.isna(value):
                record[key] = None
            else:
                record[key] = value
        records.append(record)
    return records


@router.get("/symbols")
def market_symbols(request: Request):
    store = request.app.state.store
    frame = store.read_metadata()
    return {
        "total": len(frame),
        "items": _clean_records(frame[["symbol", "name", "sector", "industry"]]),
    }


@router.get("/prices/{symbol}")
def historical_prices(
    request: Request,
    symbol: str,
    start_date: date | None = None,
    end_date: date | None = None,
):
    frame = request.app.state.store.read_market(symbol.upper())
    if frame.empty:
        raise HTTPException(status_code=404, detail="No market data found for symbol")
    frame = filter_market_dates(frame, start_date, end_date)
    return {"symbol": symbol.upper(), "total": len(frame), "items": _clean_records(frame)}


@router.post("/indicators/{symbol}/calculate")
def calculate_indicators(
    request: Request,
    symbol: str,
    start_date: date | None = None,
    end_date: date | None = None,
    reanalyze: bool = False,
):
    del reanalyze
    store = request.app.state.store
    market = store.read_market(symbol.upper())
    if market.empty:
        raise HTTPException(status_code=404, detail="No market data found for symbol")
    indicators = calculate_technical_indicators(market)
    stored = store.upsert_market_indicators(indicators)
    if start_date or end_date:
        indicators = filter_market_dates(indicators, start_date, end_date)
    return {
        "symbol": symbol.upper(),
        "calculated": len(indicators),
        "stored": stored,
        "parameters": {
            "sma": [20, 50],
            "ema": [20],
            "rsi": 14,
            "macd": [12, 26, 9],
            "historical_volatility_window": 20,
            "trading_days": 252,
            "daily_return": "close.pct_change()",
        },
    }


@router.get("/indicators/{symbol}")
def indicator_history(
    request: Request,
    symbol: str,
    start_date: date | None = None,
    end_date: date | None = None,
):
    frame = request.app.state.store.read_market_indicators(
        symbol.upper(),
        start_date.isoformat() if start_date else None,
        end_date.isoformat() if end_date else None,
    )
    if frame.empty:
        raise HTTPException(
            status_code=404,
            detail="No indicators found. Recalculate indicators for this symbol.",
        )
    return {"symbol": symbol.upper(), "total": len(frame), "items": _clean_records(frame)}


@router.get("/combined/{symbol}")
def combined_market_analysis(
    request: Request,
    symbol: str,
    start_date: date | None = None,
    end_date: date | None = None,
):
    store = request.app.state.store
    market = store.read_market(symbol.upper())
    if market.empty:
        raise HTTPException(status_code=404, detail="No market data found for symbol")
    indicators = calculate_technical_indicators(market)
    indicators = filter_market_dates(indicators, start_date, end_date)
    return {
        "symbol": symbol.upper(),
        "total": len(indicators),
        "items": _clean_records(indicators),
    }
