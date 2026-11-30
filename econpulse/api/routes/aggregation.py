from __future__ import annotations

from datetime import date
import json

import pandas as pd
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, validator
import uuid
from datetime import datetime

from ...intelligence.aggregation import FinancialIntelligenceAggregator

router = APIRouter()

# ---------------------------------------------------------------------
# POST /generate – déclenche la génération d'intelligence financière
# ---------------------------------------------------------------------
from pydantic import BaseModel, Field, validator
import uuid
from datetime import datetime

class GeneratePayload(BaseModel):
    """Payload attendu pour déclencher une génération d'insights.

    - ``scope_type``: ``company`` | ``sector`` | ``market``
    - ``symbol``: ticker (requis si ``scope_type`` == ``company``)
    - ``sector``: nom du secteur (requis si ``scope_type`` == ``sector``)
    - ``start_date`` / ``end_date``: dates ISO (optionnelles)
    - ``options``: dict libre pour paramètres supplémentaires
    """
    scope_type: str = Field(..., description="Type de portée : company, sector ou market")
    symbol: str | None = Field(default=None, description="Ticker de la société (si scope_type=company)")
    sector: str | None = Field(default=None, description="Nom du secteur (si scope_type=sector)")
    start_date: str | None = Field(default=None, description="Date de début ISO")
    end_date: str | None = Field(default=None, description="Date de fin ISO")
    options: dict | None = Field(default=None, description="Options supplémentaires")

    @validator("scope_type")
    def _validate_scope(cls, v: str) -> str:
        allowed = {"company", "sector", "market"}
        if v not in allowed:
            raise ValueError(f"scope_type must be one of {allowed}")
        return v

    @validator("symbol", always=True)
    def _require_symbol(cls, v, values):
        if values.get("scope_type") == "company" and not v:
            raise ValueError("symbol is required when scope_type is 'company'")
        return v

    @validator("sector", always=True)
    def _require_sector(cls, v, values):
        if values.get("scope_type") == "sector" and not v:
            raise ValueError("sector is required when scope_type is 'sector'")
        return v

@router.post("/generate")
def generate_intelligence(
    request: Request,
    payload: GeneratePayload,
):
    """Déclenche la génération d'intelligence.

    Retourne immédiatement un ``job_id`` et le statut ``completed`` (la génération
    est synchrone mais le job est historisé dans la table ``executions``).
    """
    # Convertir les dates si elles sont fournies
    start_date = None
    end_date = None
    if payload.start_date:
        try:
            start_date = datetime.fromisoformat(payload.start_date).date()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid start_date: {exc}")
    if payload.end_date:
        try:
            end_date = datetime.fromisoformat(payload.end_date).date()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid end_date: {exc}")

    aggregator = _aggregator(request)
    # Générer les insights selon le scope demandé
    if payload.scope_type == "company":
        insights = aggregator.company_insights(payload.symbol, start_date, end_date)
    elif payload.scope_type == "sector":
        insights = aggregator.sector_insights(payload.sector, start_date, end_date)
    else:  # market / overview
        insights = aggregator.overview(
            sector=None,
            symbol=None,
            start_date=start_date,
            end_date=end_date,
        )["key_insights"]

    # Persister les insights (UPSERT) – la méthode existe déjà sur le store
    try:
        request.app.state.store.upsert_financial_insights(insights)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to persist insights: {exc}")

    # Créer un identifiant de job et enregistrer l'exécution
    job_id = str(uuid.uuid4())
    try:
        with request.app.state.store._connect() as conn:
            conn.execute(
                "INSERT INTO executions (execution_id, executed_at, news_source, market_source) VALUES (%s, %s, %s, %s)",
                (job_id, datetime.utcnow().isoformat(), payload.scope_type, payload.scope_type),
            )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to log execution: {exc}")

    return {"job_id": job_id, "status": "completed", "insights_count": len(insights)}


def _aggregator(request: Request) -> FinancialIntelligenceAggregator:
    if not hasattr(request.app.state, "aggregator"):
        request.app.state.aggregator = FinancialIntelligenceAggregator(request.app.state.store)
    return request.app.state.aggregator


def _clean_records(frame: pd.DataFrame) -> list[dict]:
    records = []
    for raw in frame.to_dict("records"):
        record = {}
        for key, value in raw.items():
            if pd.isna(value):
                record[key] = None
            elif key == "evidence" and isinstance(value, str):
                try:
                    record["metrics"] = json.loads(value)
                except json.JSONDecodeError:
                    record["metrics"] = {}
                record[key] = record["metrics"]
            elif key == "sources" and isinstance(value, str):
                try:
                    record[key] = json.loads(value)
                except json.JSONDecodeError:
                    record[key] = []
            else:
                record[key] = value
        records.append(record)
    return records


@router.get("/overview")
def financial_overview(
    request: Request,
    sector: str | None = None,
    symbol: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
):
    overview = _aggregator(request).overview(sector, symbol, start_date, end_date)
    store = request.app.state.store
    if hasattr(store, "upsert_financial_insights"):
        store.upsert_financial_insights(overview["key_insights"])
    return overview


@router.get("/company/{symbol}")
def company_insights(
    symbol: str,
    request: Request,
    start_date: date | None = None,
    end_date: date | None = None,
):
    insights = _aggregator(request).company_insights(symbol, start_date, end_date)
    request.app.state.store.upsert_financial_insights(insights)
    return {
        "symbol": symbol.upper(),
        "period": {
            "start": start_date.isoformat() if start_date else None,
            "end": end_date.isoformat() if end_date else None,
        },
        "generated_at": insights[0]["generated_at"] if insights else None,
        "items": insights,
    }


@router.get("/sector/{sector}")
def sector_insights(
    sector: str,
    request: Request,
    start_date: date | None = None,
    end_date: date | None = None,
):
    insights = _aggregator(request).sector_insights(sector, start_date, end_date)
    request.app.state.store.upsert_financial_insights(insights)
    return {"sector": sector, "items": insights}


@router.get("/insights")
def insights(
    request: Request,
    category: str | None = None,
    importance: str | None = None,
    scope_type: str | None = None,
    scope: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
):
    frame = request.app.state.store.read_financial_insights(
        category=category,
        importance=importance,
        scope_type=scope_type,
        scope=scope,
        start_date=start_date.isoformat() if start_date else None,
        end_date=end_date.isoformat() if end_date else None,
    )
    items = _clean_records(frame)
    return {"total": len(items), "items": items}


@router.get("/insights/important")
def important_insights(request: Request):
    frame = request.app.state.store.read_financial_insights(importance="High")
    return {"total": len(frame), "items": _clean_records(frame)}


@router.get("/insights/{insight_id}/sources")
def insight_sources(insight_id: str, request: Request):
    frame = request.app.state.store.read_financial_insights()
    matches = frame.loc[frame["insight_id"].astype("string") == insight_id]
    if matches.empty:
        raise HTTPException(status_code=404, detail="Insight not found")
    record = _clean_records(matches.head(1))[0]
    return {
        "insight_id": insight_id,
        "title": record["title"],
        "sources": record["sources"],
    }


@router.get("/summary")
def intelligence_summary(request: Request, start_date: date | None = None, end_date: date | None = None):
    overview = _aggregator(request).overview(start_date=start_date, end_date=end_date)
    return {
        "kpis": overview["kpis"],
        "period": overview["period"],
        "generated_at": overview["generated_at"],
        "top_insights": overview["key_insights"][:10],
    }
