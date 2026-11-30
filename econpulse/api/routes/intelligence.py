from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Request

from ...intelligence.intelligence import CompanySectorIntelligenceService

router = APIRouter()


def _service(request: Request) -> CompanySectorIntelligenceService:
    if not hasattr(request.app.state, "intelligence_service"):
        request.app.state.intelligence_service = CompanySectorIntelligenceService(request.app.state.store)
    return request.app.state.intelligence_service


@router.get("/company/{symbol}")
def company_overview(symbol: str, request: Request, start_date: date | None = None, end_date: date | None = None):
    return _service(request).company_overview(symbol, start_date, end_date)


@router.get("/company/{symbol}/sentiment")
def company_sentiment(symbol: str, request: Request, start_date: date | None = None, end_date: date | None = None):
    result = _service(request).company_overview(symbol, start_date, end_date)
    return {"symbol": symbol.upper(), "sentiment": result["sentiment"], "news_count": result["news_count"]}


@router.get("/company/{symbol}/events")
def company_events(symbol: str, request: Request, start_date: date | None = None, end_date: date | None = None):
    result = _service(request).company_overview(symbol, start_date, end_date)
    return {"symbol": symbol.upper(), "events": result["events"]}


@router.get("/company/{symbol}/indicators")
def company_indicators(symbol: str, request: Request, start_date: date | None = None, end_date: date | None = None):
    result = _service(request).company_overview(symbol, start_date, end_date)
    return {"symbol": symbol.upper(), "technical": result["technical"]}


@router.get("/companies/compare")
def company_comparison(request: Request, symbols: str, start_date: date | None = None, end_date: date | None = None):
    selected = [item.strip().upper() for item in symbols.split(",") if item.strip()]
    if not selected:
        raise HTTPException(status_code=400, detail="At least one symbol is required")
    return _service(request).company_comparison(selected, start_date, end_date)


@router.get("/sector/{sector}")
def sector_overview(sector: str, request: Request, start_date: date | None = None, end_date: date | None = None):
    return _service(request).sector_overview(sector, start_date, end_date)


@router.get("/sector/{sector}/sentiment")
def sector_sentiment(sector: str, request: Request, start_date: date | None = None, end_date: date | None = None):
    result = _service(request).sector_overview(sector, start_date, end_date)
    return {"sector": sector, "sentiment": result["sentiment"], "news_count": result["news_count"]}


@router.get("/sector/{sector}/events")
def sector_events(sector: str, request: Request, start_date: date | None = None, end_date: date | None = None):
    result = _service(request).sector_overview(sector, start_date, end_date)
    return {"sector": sector, "events": result["events"]}


@router.get("/sectors/compare")
def sector_comparison(request: Request, start_date: date | None = None, end_date: date | None = None):
    return _service(request).sector_comparison(start_date, end_date)


@router.get("/sectors/trends")
def sector_trends(request: Request, start_date: date | None = None, end_date: date | None = None):
    comparison = _service(request).sector_comparison(start_date, end_date)
    return {
        "items": [
            {
                "sector": item["sector"],
                "news_count": item["news_count"],
                "average_sentiment": item["sentiment"]["average_score"],
                "trend": item["sentiment"]["trend"],
            }
            for item in comparison["items"]
        ]
    }
