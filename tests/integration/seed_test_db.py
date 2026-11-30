import os
import psycopg
from datetime import datetime

def get_connection():
    db_url = os.getenv(
        "ECONPULSE_DATABASE_URL",
        "postgresql://econpulse:testpassword@localhost:5433/econpulse_test",
    )
    return psycopg.connect(db_url)

def seed():
    conn = get_connection()
    with conn.cursor() as cur:
        # news_sentiment sample
        cur.execute(
            """
            INSERT INTO news (fingerprint, title, sentiment_label, sentiment_confidence, data_type)
            VALUES ('fp1', 'Test article', 'positive', 0.92, 'news')
            ON CONFLICT (fingerprint) DO NOTHING;
            """
        )
        # financial_events sample
        cur.execute(
            """
            INSERT INTO financial_events (article_id, fingerprint, event_type, importance, confidence, status, provider, model, extracted_entities)
            VALUES ('a1', 'ev1', 'earnings', 'high', 0.85, 'processed', 'test', 'v1', '{}'::jsonb)
            ON CONFLICT (fingerprint, event_type) DO NOTHING;
            """
        )
        # market_indicators sample
        cur.execute(
            """
            INSERT INTO market_indicators (symbol, date, interval, close, sma_20, rsi_14, macd, historical_volatility)
            VALUES ('AAPL', '2024-01-01', '1d', 150.0, 148.0, 55.0, 0.5, 0.2)
            ON CONFLICT (symbol, date, interval) DO NOTHING;
            """
        )
        # company_intelligence sample (stored in metadata and other tables if needed)
        cur.execute(
            """
            INSERT INTO metadata (symbol, name, sector, industry, exchange, country)
            VALUES ('AAPL', 'Apple Inc.', 'Technology', 'Hardware', 'NASDAQ', 'US')
            ON CONFLICT (symbol) DO NOTHING;
            """
        )
        conn.commit()
    conn.close()

if __name__ == "__main__":
    seed()
