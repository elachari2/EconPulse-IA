from datetime import date

from fastapi.testclient import TestClient

from econpulse.api.app import create_app
from econpulse.config import Settings


def test_intelligence_api_empty_local_database(tmp_path):
    settings = Settings(
        news_provider="mock",
        market_provider="mock",
        database_path=tmp_path / "econpulse.db",
    )
    client = TestClient(create_app(settings))

    symbols = client.get("/api/intelligence/sectors/compare")
    assert symbols.status_code == 200

    company = client.get("/api/intelligence/company/AAPL")
    assert company.status_code == 200
    assert set(company.json()) >= {"profile", "news_count", "sentiment", "events", "technical", "summary"}
