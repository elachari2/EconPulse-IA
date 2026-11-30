from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ..config import Settings
from ..intelligence.events import EventDetectionService
from ..storage import create_store


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    store = create_store(settings)
    events = EventDetectionService(store)

    app = FastAPI(title="EconPulse AI API", version="0.3.2")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.store = store
    app.state.event_service = events

    from .routes.events import router
    from .routes.market import router as market_router
    from .routes.intelligence import router as intelligence_router
    from .routes.aggregation import router as aggregation_router

    app.include_router(router, prefix="/api/events", tags=["financial-events"])
    app.include_router(market_router, prefix="/api/market", tags=["market-indicators"])
    app.include_router(intelligence_router, prefix="/api/intelligence", tags=["company-sector-intelligence"])
    app.include_router(aggregation_router, prefix="/api/financial-intelligence", tags=["financial-intelligence"])

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "econpulse-api"}

    return app
