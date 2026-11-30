from datetime import date

from fastapi.testclient import TestClient

from econpulse.api.app import create_app
from econpulse.config import Settings
from econpulse.pipeline import EconPulsePipeline


def test_event_api_batch_statistics_and_filters(tmp_path):
    settings = Settings(
        news_provider="mock",
        market_provider="mock",
        database_path=tmp_path / "econpulse.db",
    )
    pipeline = EconPulsePipeline(settings)
    pipeline.collect(["AAPL"], date(2026, 1, 1), date(2026, 1, 2))

    client = TestClient(create_app(settings))
    health = client.get("/api/health")
    assert health.status_code == 200

    batch = client.post("/api/events/analyze/batch")
    assert batch.status_code == 200

    listed = client.get("/api/events")
    assert listed.status_code == 200
    assert listed.json()["total"] >= 0

    stats = client.get("/api/events/statistics")
    assert stats.status_code == 200
    assert set(stats.json()) >= {"total", "high", "categories", "companies"}

    timeline = client.get("/api/events/timeline")
    assert timeline.status_code == 200
    assert "items" in timeline.json()
