from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
import pandas as pd

router = APIRouter()


def _events_frame(request: Request) -> pd.DataFrame:
    store = request.app.state.store
    if hasattr(store, "read_financial_events"):
        return store.read_financial_events()
    return pd.DataFrame()


@router.post("/analyze/batch")
def analyze_batch(
    request: Request,
    reanalyze: bool = False,
    limit: int = Query(default=600, ge=1, le=10000),
):
    store = request.app.state.store
    news = store.read_news().head(limit)
    detected = request.app.state.event_service.analyze_news(news, reanalyze=reanalyze)
    return {"analyzed_articles": int(len(news)), "detected_events": len(detected), "events": [event.__dict__ for event in detected]}


@router.post("/analyze/run")
def analyze_run(request: Request, reanalyze: bool = False):
    store = request.app.state.store
    news = store.read_news().head(600)
    detected = request.app.state.event_service.analyze_news(news, reanalyze=reanalyze)
    return {
        "analyzed_articles": int(len(news)),
        "detected_events": len(detected),
        "events": [event.__dict__ for event in detected],
    }


@router.post("/analyze/{article_id}")
def analyze_article(request: Request, article_id: str, reanalyze: bool = False):
    store = request.app.state.store
    news = store.read_news()
    matches = news.loc[news["fingerprint"].astype("string") == article_id]
    if matches.empty:
        raise HTTPException(status_code=404, detail="Article not found")
    detected = request.app.state.event_service.analyze_article(
        matches.iloc[0].to_dict(),
        reanalyze=reanalyze,
    )
    return {"article_id": article_id, "reanalyze": reanalyze, "events": [event.__dict__ for event in detected]}


@router.get("")
def list_events(
    request: Request,
    category: str | None = None,
    symbol: str | None = None,
    sector: str | None = None,
    importance: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    search: str | None = None,
):
    frame = request.app.state.store.read_financial_events(
        category=category,
        symbol=symbol,
        sector=sector,
        importance=importance,
        start_date=start_date,
        end_date=end_date,
        search=search,
    )
    records = frame.where(pd.notna(frame), None).to_dict("records")
    for record in records:
        entities = record.get("extracted_entities")
        if isinstance(entities, str):
            import json
            try:
                record["extracted_entities"] = json.loads(entities)
            except json.JSONDecodeError:
                record["extracted_entities"] = {}
    return {"total": len(records), "items": records}


@router.get("/statistics")
def event_statistics(request: Request):
    frame = _events_frame(request)
    if frame.empty:
        return {"total": 0, "high": 0, "categories": {}, "companies": {}}
    categories = frame["event_type"].fillna("Other").value_counts().to_dict()
    companies = frame["company"].dropna().value_counts().to_dict() if "company" in frame else {}
    return {
        "total": int(len(frame)),
        "high": int(frame["importance"].fillna("").eq("High").sum()),
        "categories": categories,
        "companies": companies,
    }


@router.get("/timeline")
def event_timeline(request: Request):
    frame = _events_frame(request)
    if frame.empty:
        return {"items": []}
    if "event_date" not in frame:
        return {"items": []}
    events = frame.copy()
    events["date"] = events["event_date"].fillna("").astype("string").str[:10]
    result = events.groupby("date", dropna=False).size().sort_index()
    return {"items": [{"date": str(date), "count": int(count)} for date, count in result.items() if date]}


@router.get("/{event_id}")
def event_detail(event_id: int, request: Request):
    frame = _events_frame(request)
    matches = frame.loc[frame["event_id"].astype("string") == str(event_id)]
    if matches.empty:
        raise HTTPException(status_code=404, detail="Event not found")
    record = matches.iloc[0].where(pd.notna(matches.iloc[0]), None).to_dict()
    article = request.app.state.store.read_financial_event_article(str(record["article_id"]))
    record["article"] = article
    return record
