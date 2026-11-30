from datetime import date

from fastapi.testclient import TestClient

from econpulse.api.app import create_app
from econpulse.config import Settings
from econpulse.pipeline import EconPulsePipeline


def test_market_api_symbols_prices_and_indicators(tmp_path):
    settings = Settings(
        news_provider="mock",
        market_provider="mock",
        database_path=tmp_path / "econpulse.db",
    )
    pipeline = EconPulsePipeline(settings)
    pipeline.collect(["AAPL"], date(2026, 1, 1), date(2026, 3, 31))

    client = TestClient(create_app(settings))

    symbols = client.get("/api/market/symbols")
    assert symbols.status_code == 200
    assert any(item["symbol"] == "AAPL" for item in symbols.json()["items"])

    prices = client.get("/api/market/prices/AAPL")
    assert prices.status_code == 200
    assert prices.json()["total"] == 90

    calculated = client.post("/api/market/indicators/AAPL/calculate")
    assert calculated.status_code == 200
    assert calculated.json()["calculated"] == 90

    indicator_history = client.get("/api/market/indicators/AAPL")
    assert indicator_history.status_code == 200
    assert indicator_history.json()["total"] == 90

    combined = client.get("/api/market/combined/AAPL")
    assert combined.status_code == 200
    assert combined.json()["total"] == 90
