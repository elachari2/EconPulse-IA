import os
from datetime import date
from pathlib import Path

import pandas as pd
import psycopg
import pytest

from econpulse.config import Settings
from econpulse.pipeline import EconPulsePipeline


DATABASE_URL = os.getenv("ECONPULSE_TEST_DATABASE_URL")
DATASET_DIR = Path(__file__).resolve().parents[1] / "data" / "EconPulse_AI_Dataset"


pytestmark = pytest.mark.skipif(
    os.getenv("ECONPULSE_RUN_POSTGRES_TESTS") != "1" or not DATABASE_URL,
    reason=(
        "Set ECONPULSE_RUN_POSTGRES_TESTS=1 and "
        "ECONPULSE_TEST_DATABASE_URL to run PostgreSQL integration tests"
    ),
)


def test_postgres_full_csv_load_and_rerun():
    settings = Settings(
        news_provider="dataset",
        market_provider="dataset",
        dataset_dir=DATASET_DIR,
        dataset_mode="FULL",
        database_url=DATABASE_URL,
    )
    pipeline = EconPulsePipeline(settings)

    news, market, metadata = pipeline.collect(
        ["ALL"],
        date(2025, 11, 24),
        date(2026, 11, 20),
    )

    assert pipeline.last_summary["articles_retrieved"] == 600
    assert len(news) == 598
    assert len(market) == 2600
    assert len(metadata) == 10
    assert pipeline.last_summary["articles_retrieved"] == 600
    assert pipeline.last_summary["market_rows_retrieved"] == 2600

    pipeline.collect(
        ["ALL"],
        date(2025, 11, 24),
        date(2026, 11, 20),
    )
    with psycopg.connect(DATABASE_URL) as connection:
        news_count = connection.execute("SELECT COUNT(*) FROM news").fetchone()[0]
        market_count = connection.execute("SELECT count(*) FROM market").fetchone()[0]
        unique_news = connection.execute(
            "SELECT COUNT(DISTINCT fingerprint) FROM news"
        ).fetchone()[0]
        unique_market = connection.execute(
            "SELECT COUNT(DISTINCT (symbol, date, interval)) FROM market"
        ).fetchone()[0]

    assert news_count == unique_news
    assert market_count == unique_market


def test_postgres_foreign_keys_and_unique_constraints():
    with psycopg.connect(DATABASE_URL) as connection:
        constraints = connection.execute(
            """
            SELECT conname
            FROM pg_constraint
            WHERE connamespace = 'public'::regnamespace
            """
        ).fetchall()

    names = {row[0] for row in constraints}
    assert "fk_news_symbol" in names
    assert "fk_market_symbol" in names
    assert "news_pkey" in names
    assert "market_pkey" in names


def test_postgres_invalid_market_row_is_quarantined():
    invalid = pd.DataFrame([{
        "symbol": "AAPL",
        "date": pd.Timestamp("2026-01-01", tz="UTC"),
        "open": 100,
        "high": 99,
        "low": 98,
        "close": 100,
        "adj_close": 100,
        "volume": 1000,
        "interval": "1d",
        "quality_status": "invalid",
        "invalid_fields": "high_below_open,high_below_close",
    }])

    from econpulse.storage.postgres import PostgresStore

    store = PostgresStore(DATABASE_URL)
    quarantined = store.upsert_quarantine(invalid, "market", "integration-test")

    assert quarantined == 1


def test_postgres_financial_events_persistence():
    from econpulse.storage.postgres import PostgresStore
    from econpulse.intelligence.events import DetectedEvent

    store = PostgresStore(DATABASE_URL)
    event = DetectedEvent(
        article_id="postgres-test-article",
        fingerprint="postgres-test-article",
        company="Apple",
        symbol="AAPL",
        sector="Technology",
        event_type="Earnings",
        event_description="Detected earnings reference",
        summary="Apple announced quarterly earnings.",
        importance="High",
        extracted_entities={"amounts": ["$1 billion"], "percentages": [], "dates": []},
        source="Synthetic test",
        event_date="2026-01-01T00:00:00Z",
        analysis_timestamp="2026-01-01T00:01:00Z",
        provider="heuristic",
        model="econpulse-rule-v1",
        confidence=0.75,
    )

    assert store.upsert_financial_events([event]) == 1
    frame = store.read_financial_events(category="Earnings", symbol="AAPL")
    assert len(frame) >= 1


def test_postgres_market_indicators_persistence():
    from econpulse.storage.postgres import PostgresStore

    store = PostgresStore(DATABASE_URL)
    indicators = pd.DataFrame([{
        "symbol": "AAPL",
        "date": "2026-01-01T00:00:00Z",
        "interval": "1d",
        "close": 100.0,
        "daily_return": None,
        "sma_20": None,
        "sma_50": None,
        "ema_20": None,
        "rsi_14": None,
        "macd": None,
        "macd_signal": None,
        "macd_histogram": None,
        "historical_volatility": None,
    }])

    assert store.upsert_market_indicators(indicators) == 1
    frame = store.read_market_indicators("AAPL")
    assert len(frame) >= 1
