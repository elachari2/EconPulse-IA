from datetime import date

import pandas as pd

from econpulse.config import Settings
from econpulse.pipeline import EconPulsePipeline
from econpulse.processing.cleaner import clean_market


def test_mock_pipeline_end_to_end(tmp_path):
    settings = Settings(
        news_provider="mock",
        market_provider="mock",
        database_path=tmp_path / "econpulse.db",
    )
    pipeline = EconPulsePipeline(settings)

    news, market, metadata = pipeline.collect(
        ["AAPL", "MSFT"],
        date(2026, 1, 1),
        date(2026, 1, 3),
    )

    assert len(news) == 2
    assert len(market) == 6
    assert set(metadata["symbol"]) == {"AAPL", "MSFT"}
    assert pipeline.store.read_news().shape[0] == 2
    assert set(pipeline.store.read_market()["symbol"]) == {"AAPL", "MSFT"}


def test_pipeline_rejects_empty_universe(tmp_path):
    pipeline = EconPulsePipeline(
        Settings(
            news_provider="mock",
            market_provider="mock",
            database_path=tmp_path / "econpulse.db",
        )
    )

    try:
        pipeline.collect([], date(2026, 1, 1), date(2026, 1, 2))
        assert False, "empty universe should raise"
    except ValueError:
        pass


def test_pipeline_summary_and_rerun(tmp_path):
    settings = Settings(
        news_provider="mock",
        market_provider="mock",
        database_path=tmp_path / "econpulse.db",
    )
    pipeline = EconPulsePipeline(settings)
    arguments = (["AAPL"], date(2026, 1, 1), date(2026, 1, 2))

    pipeline.collect(*arguments)
    first_summary = pipeline.last_summary.copy()
    pipeline.collect(*arguments)
    second_summary = pipeline.last_summary.copy()

    assert first_summary["stored"] == 3
    assert second_summary["stored"] == 3
    assert pipeline.store.read_news().shape[0] == 1
    assert pipeline.store.read_market("AAPL").shape[0] == 2


def test_sqlite_quarantines_unknown_market_symbol(tmp_path):
    settings = Settings(
        news_provider="mock",
        market_provider="mock",
        database_path=tmp_path / "econpulse.db",
    )
    pipeline = EconPulsePipeline(settings)
    market = pd.DataFrame([{
        "symbol": "UNKNOWN",
        "date": pd.Timestamp("2026-01-01", tz="UTC"),
        "open": 100,
        "high": 101,
        "low": 99,
        "close": 100,
        "adj_close": 100,
        "volume": 1000,
        "interval": "1d",
    }])
    cleaned = clean_market(market)

    cleaned.loc[cleaned["symbol"] == "UNKNOWN", "invalid_fields"] = "unknown_symbol"
    cleaned.loc[cleaned["symbol"] == "UNKNOWN", "quality_status"] = "invalid"
    quarantined = pipeline.store.upsert_quarantine(
        cleaned,
        "market",
        "test",
    )

    assert quarantined == 1
