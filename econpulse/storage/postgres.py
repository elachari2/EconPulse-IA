from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

import pandas as pd
import psycopg


class PostgresStore:
    def __init__(self, database_url: str):
        self.database_url = database_url.replace(
            "postgresql+psycopg://",
            "postgresql://",
        )
        with psycopg.connect(database_url) as connection:
            connection.execute("SELECT 1")
        self._create_schema()

    def _connect(self):
        return psycopg.connect(self.database_url)

    def _create_schema(self) -> None:
        statements = [
            """CREATE TABLE IF NOT EXISTS executions (
                execution_id BIGSERIAL PRIMARY KEY, executed_at TEXT,
                news_source TEXT, market_source TEXT, universe TEXT,
                articles_retrieved INTEGER, market_rows_retrieved INTEGER,
                news_cleaned INTEGER, market_cleaned INTEGER, duplicates INTEGER,
                rejected INTEGER, stored INTEGER, errors TEXT,
                news_read INTEGER, market_read INTEGER,
                news_rejected INTEGER, market_rejected INTEGER,
                dataset_mode TEXT, quarantined INTEGER
            )""",
            """CREATE TABLE IF NOT EXISTS raw_news (
                raw_key TEXT PRIMARY KEY, payload JSONB NOT NULL, collected_at TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS raw_market (
                raw_key TEXT PRIMARY KEY, payload JSONB NOT NULL, collected_at TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS metadata (
                symbol TEXT PRIMARY KEY, name TEXT, sector TEXT, industry TEXT,
                exchange TEXT, country TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS news (
                fingerprint TEXT PRIMARY KEY, provider_id TEXT, title TEXT,
                description TEXT, content TEXT, url TEXT, image_url TEXT,
                source TEXT, author TEXT, published_at TEXT, query TEXT,
                symbol TEXT, sector TEXT, industry TEXT, market TEXT,
                article_id TEXT, collected_at TEXT, quality_status TEXT,
                invalid_fields TEXT, sentiment_label TEXT,
                sentiment_confidence DOUBLE PRECISION, data_type TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS market (
                symbol TEXT, date TEXT, interval TEXT,
                open DOUBLE PRECISION, high DOUBLE PRECISION,
                low DOUBLE PRECISION, close DOUBLE PRECISION,
                adj_close DOUBLE PRECISION, volume DOUBLE PRECISION,
                source TEXT, collected_at TEXT, price_adjusted INTEGER,
                quality_status TEXT, invalid_fields TEXT,
                PRIMARY KEY (symbol, date, interval)
            )""",
            """CREATE TABLE IF NOT EXISTS quarantine (
                quarantine_id BIGSERIAL PRIMARY KEY, dataset_type TEXT,
                source TEXT, row_payload JSONB NOT NULL, invalid_fields TEXT,
                collected_at TEXT
            )""",
        ]
        with self._connect() as connection:
            for statement in statements:
                connection.execute(statement)
            self._migrate_columns(connection)
            self._migrate_foreign_keys(connection)

    def _migrate_columns(self, connection) -> None:
        connection.execute(
            "ALTER TABLE metadata ADD COLUMN IF NOT EXISTS exchange TEXT"
        )
        connection.execute(
            "ALTER TABLE metadata ADD COLUMN IF NOT EXISTS country TEXT"
        )
        connection.execute(
            "ALTER TABLE news ADD COLUMN IF NOT EXISTS sentiment_label TEXT"
        )
        connection.execute(
            "ALTER TABLE news ADD COLUMN IF NOT EXISTS sentiment_confidence DOUBLE PRECISION"
        )
        connection.execute(
            "ALTER TABLE news ADD COLUMN IF NOT EXISTS data_type TEXT"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS news_read INTEGER"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS market_read INTEGER"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS news_rejected INTEGER"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS market_rejected INTEGER"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS dataset_mode TEXT"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS quarantined INTEGER"
        )

    def _migrate_foreign_keys(self, connection) -> None:
        orphan_news = connection.execute(
            """
            SELECT COUNT(*) FROM news n
            LEFT JOIN metadata m ON m.symbol = n.symbol
            WHERE n.symbol IS NOT NULL AND m.symbol IS NULL
            """
        ).fetchone()[0]
        orphan_market = connection.execute(
            """
            SELECT COUNT(*) FROM market mkt
            LEFT JOIN metadata m ON m.symbol = mkt.symbol
            WHERE mkt.symbol IS NOT NULL AND m.symbol IS NULL
            """
        ).fetchone()[0]
        if orphan_news or orphan_market:
            return
        connection.execute(
            """
            DO $$
            BEGIN
              IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_news_symbol'
              ) THEN
                ALTER TABLE news ADD CONSTRAINT fk_news_symbol
                FOREIGN KEY (symbol) REFERENCES metadata(symbol);
              END IF;
              IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_market_symbol'
              ) THEN
                ALTER TABLE market ADD CONSTRAINT fk_market_symbol
                FOREIGN KEY (symbol) REFERENCES metadata(symbol);
              END IF;
            END $$;
            """
        )

    def upsert_raw_news(self, frame: pd.DataFrame) -> None:
        self._upsert_raw("raw_news", frame)

    def upsert_raw_market(self, frame: pd.DataFrame) -> None:
        self._upsert_raw("raw_market", frame)

    def upsert_quarantine(
        self,
        frame: pd.DataFrame,
        dataset_type: str,
        source: str,
    ) -> int:
        if frame.empty:
            return 0
        collected_at = datetime.now(timezone.utc).isoformat()
        records = 0
        with self._connect() as connection:
            for row in frame.to_dict("records"):
                payload = json.dumps(row, sort_keys=True, default=str)
                connection.execute(
                    """
                    INSERT INTO quarantine(
                        dataset_type, source, row_payload, invalid_fields, collected_at
                    ) VALUES(%s, %s, %s::JSONB, %s, %s)
                    """,
                    (
                        dataset_type,
                        source,
                        payload,
                        row.get("invalid_fields"),
                        collected_at,
                    ),
                )
                records += 1
        return records

    def _upsert_raw(self, table: str, frame: pd.DataFrame) -> None:
        if frame.empty:
            return
        collected_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            for row in frame.to_dict("records"):
                payload = json.dumps(row, sort_keys=True, default=str)
                raw_key = hashlib.sha256(payload.encode("utf-8")).hexdigest()
                connection.execute(
                    f"""
                    INSERT INTO {table}(raw_key, payload, collected_at)
                    VALUES(%s, %s::JSONB, %s)
                    ON CONFLICT(raw_key) DO NOTHING
                    """,
                    (raw_key, payload, collected_at),
                )

    def upsert_metadata(self, frame: pd.DataFrame) -> None:
        with self._connect() as connection:
            for row in frame.to_dict("records"):
                row = dict(row)
                row.setdefault("exchange", None)
                row.setdefault("country", None)
                connection.execute(
                    """
                    INSERT INTO metadata(symbol, name, sector, industry, exchange, country)
                    VALUES(
                        %(symbol)s, %(name)s, %(sector)s, %(industry)s,
                        %(exchange)s, %(country)s
                    )
                    ON CONFLICT(symbol) DO UPDATE SET
                        name = EXCLUDED.name, sector = EXCLUDED.sector,
                        industry = EXCLUDED.industry,
                        exchange = EXCLUDED.exchange,
                        country = EXCLUDED.country
                    """,
                    row,
                )

    def upsert_news(self, frame: pd.DataFrame) -> int:
        if frame.empty:
            return 0
        records = []
        for row in frame.to_dict("records"):
            row = dict(row)
            for column in ("published_at", "collected_at"):
                value = row.get(column)
                if hasattr(value, "isoformat"):
                    row[column] = value.isoformat()
            row.setdefault("sentiment_label", None)
            row.setdefault("sentiment_confidence", None)
            row.setdefault("data_type", None)
            records.append(row)
        with self._connect() as connection:
            for row in records:
                connection.execute(
                    """
                    INSERT INTO news(
                        fingerprint,provider_id,title,description,content,url,
                        image_url,source,author,published_at,query,symbol,
                        sector,industry,market,article_id,collected_at,
                        quality_status,invalid_fields,sentiment_label,
                        sentiment_confidence,data_type
                    ) VALUES(
                        %(fingerprint)s,%(provider_id)s,%(title)s,%(description)s,
                        %(content)s,%(url)s,%(image_url)s,%(source)s,%(author)s,
                        %(published_at)s,%(query)s,%(symbol)s,%(sector)s,%(industry)s,
                        %(market)s,%(article_id)s,%(collected_at)s,
                        %(quality_status)s,%(invalid_fields)s,%(sentiment_label)s,
                        %(sentiment_confidence)s,%(data_type)s
                    )
                    ON CONFLICT(fingerprint) DO UPDATE SET
                        title=EXCLUDED.title, description=EXCLUDED.description,
                        content=EXCLUDED.content,
                        quality_status=EXCLUDED.quality_status,
                        invalid_fields=EXCLUDED.invalid_fields,
                        sentiment_label=EXCLUDED.sentiment_label,
                        sentiment_confidence=EXCLUDED.sentiment_confidence,
                        data_type=EXCLUDED.data_type
                    """,
                    row,
                )
        return len(records)

    def upsert_market(self, frame: pd.DataFrame) -> int:
        if frame.empty:
            return 0
        records = []
        for row in frame.to_dict("records"):
            row = dict(row)
            date_value = row["date"]
            collected = row.get("collected_at")
            row["date"] = date_value.isoformat() if hasattr(date_value, "isoformat") else date_value
            row["collected_at"] = collected.isoformat() if hasattr(collected, "isoformat") else collected
            row["price_adjusted"] = int(bool(row.get("price_adjusted")))
            records.append(row)
        with self._connect() as connection:
            for row in records:
                connection.execute(
                    """
                    INSERT INTO market(
                        symbol,date,interval,open,high,low,close,adj_close,
                        volume,source,collected_at,price_adjusted,
                        quality_status,invalid_fields
                    ) VALUES(
                        %(symbol)s,%(date)s,%(interval)s,%(open)s,%(high)s,%(low)s,
                        %(close)s,%(adj_close)s,%(volume)s,%(source)s,%(collected_at)s,
                        %(price_adjusted)s,%(quality_status)s,%(invalid_fields)s
                    )
                    ON CONFLICT(symbol,date,interval) DO UPDATE SET
                        open=EXCLUDED.open, high=EXCLUDED.high, low=EXCLUDED.low,
                        close=EXCLUDED.close, adj_close=EXCLUDED.adj_close,
                        volume=EXCLUDED.volume, source=EXCLUDED.source,
                        collected_at=EXCLUDED.collected_at,
                        price_adjusted=EXCLUDED.price_adjusted,
                        quality_status=EXCLUDED.quality_status,
                        invalid_fields=EXCLUDED.invalid_fields
                    """,
                    row,
                )
        return len(records)

    def upsert_execution(self, summary: dict[str, object]) -> None:
        universe = ",".join(str(symbol) for symbol in summary.get("universe", []))
        errors = summary.get("errors", [])
        error_text = "; ".join(errors) if isinstance(errors, list) else str(errors)
        record = {
            "executed_at": summary.get("executed_at"),
            "news_source": summary.get("news_source"),
            "market_source": summary.get("market_source"),
            "universe": universe,
            "articles_retrieved": summary.get("articles_retrieved", 0),
            "market_rows_retrieved": summary.get("market_rows_retrieved", 0),
            "news_cleaned": summary.get("news_cleaned", 0),
            "market_cleaned": summary.get("market_cleaned", 0),
            "duplicates": summary.get("duplicates", 0),
            "rejected": summary.get("rejected", 0),
            "stored": summary.get("stored", 0),
            "errors": error_text,
            "news_read": summary.get("news_read", 0),
            "market_read": summary.get("market_read", 0),
            "news_rejected": summary.get("news_rejected", 0),
            "market_rejected": summary.get("market_rejected", 0),
            "dataset_mode": summary.get("dataset_mode"),
            "quarantined": summary.get("quarantined", 0),
        }
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO executions(
                    executed_at,news_source,market_source,universe,
                    articles_retrieved,market_rows_retrieved,news_cleaned,
                    market_cleaned,duplicates,rejected,stored,errors,
                    news_read,market_read,news_rejected,market_rejected,
                    dataset_mode,quarantined
                ) VALUES(
                    %(executed_at)s,%(news_source)s,%(market_source)s,%(universe)s,
                    %(articles_retrieved)s,%(market_rows_retrieved)s,%(news_cleaned)s,
                    %(market_cleaned)s,%(duplicates)s,%(rejected)s,%(stored)s,%(errors)s,
                    %(news_read)s,%(market_read)s,%(news_rejected)s,%(market_rejected)s,
                    %(dataset_mode)s,%(quarantined)s
                )
                """,
                record,
            )

    def read_news(self) -> pd.DataFrame:
        with self._connect() as connection:
            return pd.read_sql("SELECT * FROM news ORDER BY published_at DESC", connection)

    def read_market(self, symbol: str | None = None) -> pd.DataFrame:
        with self._connect() as connection:
            if symbol:
                return pd.read_sql(
                    "SELECT * FROM market WHERE symbol = %s ORDER BY date",
                    connection,
                    params=(symbol.upper(),),
                )
            return pd.read_sql("SELECT * FROM market ORDER BY date", connection)

    def read_executions(self) -> pd.DataFrame:
        with self._connect() as connection:
            return pd.read_sql(
                "SELECT * FROM executions ORDER BY executed_at DESC",
                connection,
            )
